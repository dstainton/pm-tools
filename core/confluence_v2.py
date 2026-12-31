"""Read Confluence Cloud resources and adapt them to the existing evidence fields.

Only the configured site can receive credentials. Pagination links supply an
opaque cursor, never a URL to visit. Space and ancestor lookups are local to
one reader and never substitute for permission to read a document.
"""
import re
from urllib.parse import parse_qs, urlsplit

from requests import HTTPError
from requests.utils import parse_header_links

from core import audience
from core.diagnostics import Fault


_ROUTES = {"page": "pages", "folder": "folders", "blogpost": "blogposts"}
_ANCESTORS = dict(_ROUTES, database="databases", whiteboard="whiteboards", embed="embeds")


def cloud(block):
    site = urlsplit(block.get("base_url") or "")
    return site.scheme == "https" and ((site.hostname or "").endswith(".atlassian.net")
                                       or site.hostname == "api.atlassian.com")


def needs_titles(cfg):
    """Some exclusions are saved as titles instead of IDs."""
    publish = (cfg.get("publish") or {}).get("confluence") or {}
    return bool((cfg.get("confluence") or {}).get("skip") or publish.get("parent_page")
                or any(r.get("title") and not r.get("page_id") for r in cfg.get("registers") or []))


def _id(value):
    if not re.fullmatch(r"[1-9][0-9]*", str(value)):
        raise Fault("record")
    return str(value)


def next_cursor(response, payload):
    """Cloud may return a Link header, a JSON link or both."""
    urls = [(payload.get("_links") or {}).get("next")]
    header = (getattr(response, "headers", None) or {}).get("Link")
    if isinstance(header, str):
        urls.extend(item.get("url") for item in parse_header_links(header) if item.get("rel") == "next")
    cursors = set()
    for url in filter(None, urls):
        values = parse_qs(urlsplit(url).query, keep_blank_values=True).get("cursor", [])
        if len(values) != 1 or not values[0]:
            raise ValueError("Confluence v2 continuation lacks cursor or has multiple cursors")
        cursors.add(values[0])
    if len(cursors) > 1:
        raise Fault("pagination")
    return next(iter(cursors), None)


def _storage(item):
    storage = (item.get("body") or {}).get("storage") or {}
    if not isinstance(storage.get("value"), str):
        raise Fault("record")
    version = item.get("version") or {}
    created = item.get("createdAt") or (version.get("createdAt") if version.get("number") == 1 else None)
    return dict(body={"storage": storage}, version=dict(version, when=version.get("createdAt")),
                history={"createdDate": created})


class Reader:
    def __init__(self, block, *, ancestor_titles=False):
        self.base = block["base_url"].rstrip("/") + "/api/v2/"
        self.auth = (block["email"], block["api_token"])
        self.spaces = {}
        self.space_ids = {}
        self.ancestor_titles = ancestor_titles
        self.titles = {}

    def _read(self, path, params=None, *, missing=False):
        from core import sources
        response = sources.send("GET", self.base + path, params=params or {}, auth=self.auth,
                                headers={"Accept": "application/json"}, timeout=60)
        if missing and response.status_code == 404:
            return None, None
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise Fault("record")
        return data, response

    def batch(self, path, params, cursor=None):
        data, response = self._read(path, dict(params, cursor=cursor) if cursor else params)
        rows = data.get("results")
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise Fault("record")
        following = next_cursor(response, data)
        if following and (not rows or following == cursor):
            raise Fault("pagination")
        return rows, following

    def _all(self, path, params, *, budget=None):
        cursor = None
        seen = set()
        while True:
            if budget is not None:
                if not budget:
                    return
                params = dict(params, limit=min(params["limit"], budget))
            rows, cursor = self.batch(path, params, cursor)
            if budget is not None:
                if len(rows) > budget:
                    raise Fault("pagination")
                budget -= len(rows)
            yield from rows
            if not cursor:
                return
            if cursor in seen:
                raise Fault("pagination")
            seen.add(cursor)

    def space(self, sid):
        sid = _id(sid)
        if sid not in self.spaces:
            data, _ = self._read("spaces/" + sid)
            if _id(data.get("id")) != sid or not data.get("key") or data.get("status", "current") != "current":
                raise Fault("scope")
            self.spaces[sid] = {"id": sid, "key": data["key"]}
        return self.spaces[sid]

    def space_id(self, key):
        if key not in self.space_ids:
            spaces, more = self.batch("spaces", {"keys": key, "limit": 2})
            if (len(spaces) != 1 or more or spaces[0].get("key") != key
                    or spaces[0].get("status", "current") != "current"):
                raise Fault("scope")
            sid = _id(spaces[0].get("id"))
            self.space_ids[key] = sid
            self.spaces[sid] = {"id": sid, "key": key}
        return self.space_ids[key]

    def inventory(self, key, token, limit):
        """Keep page and blog cursors separate, including across a resumed run."""
        sid = self.space_id(key)
        kind, cursor = "page", None
        if token is not None:
            if token["space"] != sid or token["kind"] not in ("page", "blogpost"):
                raise Fault("scope")
            kind, cursor = token["kind"], token["cursor"]
        params = {"status": "current", "limit": limit}
        if kind == "page":
            params["depth"] = "all"
        rows, following = self.batch(f"spaces/{sid}/{_ROUTES[kind]}", params, cursor)
        for row in rows:
            if (_id(row.get("spaceId")) != sid or row.get("type", kind) != kind
                    or row.get("status") != "current"):
                raise Fault("scope")
            row.update(id=_id(row.get("id")), type=kind)
        if following:
            return rows, dict(space=sid, kind=kind, cursor=following)
        if kind == "page":
            blogs = dict(space=sid, kind="blogpost", cursor=None)
            return (rows, blogs) if rows else self.inventory(key, blogs, limit)
        return rows, None

    def _ancestors(self, route, item, sid):
        """An ancestor batch is ordered from highest to nearest parent."""
        parent = item.get("parentId")
        if parent is None:
            return []
        parent = _id(parent)
        result = []
        seen = {str(item["id"])}
        limit = 100
        while True:
            rows, more = self.batch(route + "/ancestors", {"limit": limit})
            if more or (not rows and not result):
                raise Fault("scope")
            batch = []
            for row in rows:
                aid = _id(row.get("id"))
                kind = row.get("type")
                if aid in seen or kind not in _ANCESTORS or kind == "blogpost":
                    raise Fault("scope")
                seen.add(aid)
                ancestor = dict(id=aid, type=kind, **audience.restriction_flag(row))
                # v2 ancestors omit titles. Preserve exclusions by title as well as ID.
                if self.ancestor_titles:
                    if (sid, aid) not in self.titles:
                        detail, _ = self._read(f"{_ANCESTORS[kind]}/{aid}")
                        if (_id(detail.get("id")) != aid or _id(detail.get("spaceId")) != sid
                                or not detail.get("title")):
                            raise Fault("scope")
                        self.titles[sid, aid] = dict(title=detail["title"], **audience.restriction_flag(detail))
                    ancestor.update(self.titles[sid, aid])
                batch.append(ancestor)
            result = batch + result
            if len(rows) < limit:
                break
            route = _ANCESTORS[result[0]["type"]] + "/" + result[0]["id"]
        if result[-1]["id"] != parent or item.get("parentType") not in (None, result[-1]["type"]):
            raise Fault("scope")
        return result

    def _labels(self, route, data):
        labels = data.get("labels") or {}
        if ("results" not in labels or (labels.get("meta") or {}).get("hasMore")
                or (labels.get("_links") or {}).get("next")):
            rows = list(self._all(route + "/labels", {"limit": 100}))
        else:
            rows = labels["results"]
        if not isinstance(rows, list) or not all(isinstance(row, dict) and isinstance(row.get("name"), str)
                                                 for row in rows):
            raise Fault("record")
        return {"results": rows}

    def content(self, pid, kind=None, *, metadata_only=False, raise_on_missing=False, inventory=False, prior=None):
        """Verify a link, a saved root or a typed inventory item. Only the last may exclude a draft."""
        pid = _id(pid)
        # A saved root from earlier versions can be a page or a folder.
        # Only an untyped ID returning 404 warrants trying the other route.
        target = kind or "page"
        route = _ROUTES[target] + "/" + pid
        params = {} if metadata_only or target == "folder" else {"body-format": "storage", "include-labels": "true"}
        if prior:
            params.pop("body-format")
        try:
            data, _ = self._read(route, params, missing=not (raise_on_missing or inventory))
        except HTTPError as error:
            # Only a scoped inventory can classify a missing page as a draft.
            # A missing space, ancestor or label must never trigger this probe.
            if not inventory or kind != "page" or getattr(error.response, "status_code", None) != 404:
                raise
            draft, _ = self._read(route, {"get-draft": "true"}, missing=True)
            if draft and str(draft.get("id")) == pid and draft.get("status") == "draft":
                return None
            raise
        if data is None and kind is None:
            return self.content(pid, "folder", metadata_only=metadata_only)
        if data is None:
            return None
        if (_id(data.get("id")) != pid or data.get("type", target) != target
                or data.get("status") != "current"):
            raise Fault("missing")
        sid = _id(data.get("spaceId"))
        space = self.space(sid)
        if prior:
            # The page may have changed between listing and verification.
            if (prior["version"]["number"] != (data.get("version") or {}).get("number")
                    or prior["space"]["key"] != space["key"]):
                return self.content(pid, kind, inventory=inventory)
            data = dict(data, body={"storage": prior["body"]["storage"]})
        ancestors = self._ancestors(route, data, sid)
        raw = dict(id=pid, title=data.get("title"), type=target, status="current", space=space,
                   ancestors=ancestors, **audience.restriction_flag(data, data.get("metadata"), *ancestors))
        webui = (data.get("_links") or {}).get("webui")
        if isinstance(webui, str) and webui.startswith("/") and not webui.startswith("//"):
            raw["_links"] = {"webui": webui.split("?")[0]}
        if not metadata_only and target != "folder":
            raw.update(_storage(data), metadata={"labels": self._labels(route, data)})
        return raw

    def comments(self, pid, kind, limit, *, budget=None):
        """Only direct discussions on the verified parent, never reply threads."""
        pid = _id(pid)
        parent = "blogPostId" if kind == "blogpost" else "pageId"
        seen = set()
        for category in ("footer", "inline"):
            path = f"{_ROUTES[kind]}/{pid}/{category}-comments"
            params = {"body-format": "storage", "limit": limit, "status": "current"}
            for row in self._all(path, params, budget=budget):
                cid = _id(row.get("id"))
                if _id(row.get(parent)) != pid or row.get("status") != "current":
                    raise Fault("scope")
                if cid in seen:
                    raise Fault("pagination")
                seen.add(cid)
                if budget is not None:
                    budget -= 1
                yield dict(id=cid, type="comment", status="current", **_storage(row))
