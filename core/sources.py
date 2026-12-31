"""Data sources: Jira, Confluence, SharePoint.

Two flavours of Jira fetch live here:
  * fetch_jira          - light items (title, status, link) used by the report.
  * fetch_jira_detailed - richer records (components, epic, dates, estimate,
                          acceptance criteria) used by the lint command.

All of them go through `search_issues`, which talks to Jira Cloud's current
search endpoint (`/rest/api/3/search/jql`) and follows `nextPageToken` until the
query is exhausted or the configured cap is reached. The endpoint this tool used
to call, `/rest/api/3/search`, has been removed from Jira Cloud.

Nothing here reaches the public internet except your own tenants.
"""

from core.diagnostics import explain
import datetime as dt
import re
import time
from urllib.parse import quote

import requests

from core import audience, confluence_v2, jira_time, queries
from core.cache import cache_key
from core import http


def send(method, url, **kwargs):
    """Read requests may retry once. Pass mutation=True to prohibit replay.

    Uses requests.get/post/put so tests can patch those on this module.
    A stand-in response with no status_code is returned as-is.
    """
    kwargs.setdefault("timeout", 60)
    func = {"GET": requests.get, "POST": requests.post,
            "PUT": requests.put}[method.upper()]
    return http.request(func, method.upper(), url, **kwargs)


# ---------------------------------------------------------------------------
#  Text helpers
# ---------------------------------------------------------------------------

def short(text, limit=280):
    """Shorten free text so we feed the model signal, not noise."""
    if not text:
        return ""
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def strip_html(html, limit=400):
    """Confluence returns HTML; reduce it to readable plain text."""
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"&[a-z]+;", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return short(text, limit)


def adf_to_text(node):
    """Flatten Jira Cloud's rich description (ADF JSON) to plain text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    texts = []

    def walk(n):
        if isinstance(n, dict):
            if n.get("type") == "text" and "text" in n:
                texts.append(n["text"])
            for child in n.get("content", []) or []:
                walk(child)
        elif isinstance(n, list):
            for child in n:
                walk(child)

    walk(node)
    return " ".join(texts)


# A gathered item is a plain dict. We build a reference tag for each so the
# model can cite it and we can list it in the reference table at the end.
def make_item(ref, source, title, detail, url, meta="", uid=None, watch=""):
    return {
        "ref": ref,          # e.g. "SDX-J1" — a per-run tag for citing
        "source": source,    # "Jira" | "Confluence" | "SharePoint"
        "title": title,
        "detail": detail,
        "url": url,
        "meta": meta,        # e.g. "Status: In Progress | Assignee: A. Lee"
        "uid": uid or url,   # STABLE identity across weeks (Jira key, page url)
        "watch": watch,      # the value we compare week-to-week (e.g. status)
    }




# ---------------------------------------------------------------------------
#  Jira — the search call every fetch is built on
# ---------------------------------------------------------------------------

def _auth(cfg):
    return (cfg["email"], cfg["api_token"])


def _api(cfg, path):
    return f"{cfg['base_url'].rstrip('/')}/rest/api/3/{path.lstrip('/')}"


def _field_list(fields):
    """Accept a list or a comma-separated string; the API wants a list."""
    if not fields:
        return ["key"]
    if isinstance(fields, str):
        return [f.strip() for f in fields.split(",") if f.strip()]
    return list(fields)


def search_issues(cfg, jql, fields=None, expand=None, max_items=None,
                  page_size=None, with_metadata=False):
    """Search Jira using continuation tokens.

    The normal list-returning API retains its configured cap and exception
    behaviour. with_metadata=True opts into explicit completeness reporting;
    max_items=0 requests all matching records rather than the configured cap.
    """
    if not jql:
        result = {"issues": [], "complete": False, "reason": "empty JQL",
                  "pages": 0, "count": 0}
        return result if with_metadata else []

    if max_items is None:
        max_items = int(cfg.get("max_results", 100) or 100)
    page_size = int(page_size or cfg.get("page_size", 100) or 100)
    if max_items:
        page_size = min(page_size, max_items)

    report_limits = cfg.get("_report_limits")
    # Named report searches keep the coverage of each bounded result, including
    # a valid page stopped at the configured cap. Other readers retain their keys.
    label = cfg.get("_search_label") if report_limits is not None else None
    cache = cfg.get("_fetch_cache")
    key = None
    if cache is not None and not with_metadata:
        # Older list-only cache entries carry no proof of complete pagination.
        kind = "verified-search-v2" if report_limits is not None else "search"
        if label:
            kind = "bounded-search-v1"
        key = cache_key(kind, jql, _field_list(fields), expand, max_items)
        hit = cache.get(key)
        if label:
            # Earlier partial entries did not check for a repeated token at the cap.
            if (isinstance(hit, dict) and type(hit.get("complete")) is bool
                    and isinstance(hit.get("issues"), list)
                    and (not max_items or len(hit["issues"]) <= max_items)
                    and (hit["complete"] or (hit.get("capped") is True and len(hit["issues"]) == max_items))):
                if not hit["complete"]:
                    report_limits.add(label)
                return hit["issues"]
        elif hit is not None:
            return hit

    url = _api(cfg, "search/jql")
    issues, token, seen_tokens, pages = [], None, set(), 0
    seen_keys = set()
    membership_keys = set() if cfg.get("_require_complete_keys") and fields == ["key"] else None
    complete, reason = False, ""
    capped = False
    failure = None
    while True:
        size = min(page_size, max_items - len(issues)) if label and max_items else page_size
        body = {"jql": jql, "fields": _field_list(fields), "maxResults": size}
        if expand:
            body["expand"] = expand
        if token:
            body["nextPageToken"] = token
        try:
            resp = send("POST", url, json=body, auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
                raise ValueError("Jira search response has no issues list")
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            if cfg.get("_require_complete_keys") and isinstance(exc, requests.RequestException):
                raise
            if not with_metadata and report_limits is None:
                raise
            failure = explain(exc)
            reason = f"Jira search failed: {type(exc).__name__}: {failure}"
            break

        pages += 1
        page = data["issues"]
        if report_limits is not None:
            keys = [row.get("key") for row in page if isinstance(row, dict)]
            if (len(keys) != len(page) or not all(isinstance(k, str) and k for k in keys)
                    or (label and any(not isinstance(row.get("fields"), dict) for row in page))
                    or len(set(keys)) != len(keys) or seen_keys.intersection(keys)):
                reason = "Invalid or repeated Jira page"
                break
            seen_keys.update(keys)
        issues.extend(page)
        next_token = data.get("nextPageToken")
        if membership_keys is not None:
            # Reject repeated pages even if the service keeps issuing fresh tokens.
            for row in page:
                key = row.get("key") if isinstance(row, dict) else None
                if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-[0-9]+", key)
                        or key.upper() in membership_keys):
                    raise IncompleteMembership("Invalid or repeated Jira membership records. Retry sync.")
                membership_keys.add(key.upper())
        if cfg.get("_require_complete_keys") or report_limits is not None:
            last = data.get("isLast")
            if ((next_token is not None and (not isinstance(next_token, str) or not next_token.strip()))
                    or (next_token and last is not False and "isLast" in data)
                    or (not next_token and last is not True)):
                reason = ("Invalid Jira membership continuation" if membership_keys is not None
                          else "Invalid Jira report continuation")
                break
        if len(issues) > len(page):
            from core import progress
            progress.note(f"{len(issues)} issues")
        if next_token and next_token in seen_tokens:
            reason = "Jira repeated a continuation token"
            break
        if max_items and len(issues) >= max_items:
            complete = not bool(next_token) and len(issues) == max_items
            if not complete:
                capped = bool(next_token) and len(issues) == max_items
                reason = "configured item limit reached"
            break
        if not next_token:
            complete = True
            break
        if not page:
            reason = "Jira returned an empty page with a continuation token"
            break
        seen_tokens.add(next_token)
        token = next_token

    result = issues[:max_items] if max_items else issues
    if with_metadata:
        return {"issues": result, "complete": complete, "reason": reason,
                "pages": pages, "count": len(result)}
    if report_limits is not None and not complete:
        report_limits.add(label or "Jira")
        if label and not capped and "_search_failures" in cfg:
            cfg["_search_failures"][label] = failure or "Jira returned inconsistent search pages."
    if cache is not None and key is not None:
        if label:
            # An interrupted refresh must not leave a previous all-clear reusable.
            # None is a cache miss. Never store error responses or continuation tokens.
            cache.put(key, {"issues": audience.report_cache_record(result), "complete": complete, "capped": capped}
                      if complete or capped else None)
        elif report_limits is None or complete:
            cache.put(key, audience.report_cache_record(result) if report_limits is not None else result)
    return result


def approximate_count(cfg, jql):
    """How many issues a query matches, without pulling them all back."""
    if not jql:
        return 0
    cache = cfg.get("_fetch_cache")
    key = None
    if cache is not None:
        key = cache_key("count", jql)
        hit = cache.get(key)
        if hit is not None:
            return int(hit)
    resp = send("POST",_api(cfg, "search/approximate-count"),
                         json={"jql": jql}, auth=_auth(cfg),
                         headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    count = int(resp.json().get("count", 0))
    if cache is not None and key is not None:
        cache.put(key, count)
    return count


def fetch_myself(cfg):
    """Who the configured credentials belong to — used as a connection check."""
    resp = send("GET",_api(cfg, "myself"), auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return resp.json()


def fetch_fields(cfg):
    """Every field the site knows about — used by `pm doctor --discover-fields`."""
    resp = send("GET",_api(cfg, "field"), auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return resp.json() or []


def fetch_project(cfg, project):
    """One project's metadata, or raise if the key does not exist."""
    resp = send("GET",_api(cfg, f"project/{project}"), auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return resp.json()


def fetch_project_components(cfg, project):
    """Component names defined on a project, so config typos can be caught."""
    resp = send("GET",_api(cfg, f"project/{project}/components"),
                        auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return [c.get("name") for c in resp.json() if c.get("name")]


def fetch_project_statuses(cfg, project):
    """Every status on a project, with its statusCategory key.

    Jira returns one entry per issue type, each with its own status list.
    The same status id can appear under several types; callers de-duplicate.
    """
    resp = send("GET", _api(cfg, f"project/{project}/statuses"),
                auth=_auth(cfg),
                headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    rows = []
    for issue_type in resp.json() or []:
        for status in issue_type.get("statuses") or []:
            category = ((status.get("statusCategory") or {}).get("key") or "")
            rows.append({
                "id": str(status.get("id") or ""),
                "name": status.get("name") or "",
                "category": category,
            })
    return rows


def parse_timestamp(value):
    """Jira's ISO timestamp, or a YYYY-MM-DD date at UTC midnight."""
    if isinstance(value, dt.datetime):
        return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day,
                           tzinfo=dt.timezone.utc)
    if not value:
        return None
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        text = text + "T00:00:00+00:00"
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text.replace("Z", "+00:00"))
    for candidate in (text, text.split(".")[0]):
        try:
            parsed = dt.datetime.fromisoformat(candidate)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    return None


def fetch_comments(cfg, key, cutoff=None, limit=None, *, before=None):
    """Comments on one issue.

    With no cutoff and no limit, every comment is returned in the order
    Jira sends. The exclusive upper bound applies before counting matches.
    With a window, comments are read newest-first and the result
    is the kept ones, oldest first. Reading stops at `cutoff` or once
    `limit` comments are kept, so a long thread is not downloaded whole.
    """
    cache = cfg.get("_fetch_cache")
    cache_id = None
    if cache is not None:
        stamp = cutoff.isoformat() if cutoff is not None else None
        cache_id = cache_key("comments", key, stamp, limit)
        if before is not None:
            cache_id = cache_key("comments", key, stamp, limit, before.isoformat())
        hit = cache.get(cache_id)
        if hit is not None:
            return hit

    kept = []
    start = 0
    page_size = 50
    windowed = cutoff is not None or limit is not None or before is not None
    for _page in range(40):
        params = {"startAt": start, "maxResults": page_size}
        if windowed:
            params["orderBy"] = "-created"
        resp = send("GET", _api(cfg, f"issue/{key}/comment"),
                    params=params, auth=_auth(cfg),
                    headers={"Accept": "application/json"}, timeout=60)
        resp.raise_for_status()
        data = resp.json() or {}
        comments = data.get("comments") or []
        if cfg.get("_report_limits") is not None and (
                not isinstance(data.get("comments"), list) or data.get("startAt", start) != start
                or (not comments and data.get("total", start) != start)):
            raise ValueError("Incomplete Jira comments")
        stop = False
        for comment in comments:
            created = parse_timestamp(comment.get("created"))
            if before is not None:
                if created is None:
                    if cfg.get("_report_limits") is None:
                        raise ValueError("Undated Jira comment")
                    cfg["_report_limits"].add("Jira comments")
                    cache_id = None  # A partial thread must not become a trusted hit.
                    continue
                if created >= before:
                    continue
            if cutoff is not None and created is not None and created < cutoff:
                stop = True
                break
            kept.append(comment)
            if limit is not None and len(kept) >= limit:
                stop = True
                break
        if stop or not comments:
            break
        total = data.get("total")
        start += len(comments)
        if total is not None and start >= int(total):
            break
        if total is None and len(comments) < page_size:
            break
    else:
        if cfg.get("_report_limits") is not None:
            raise ValueError("Jira comment page limit reached")
    if windowed:
        kept.reverse()
    if cache is not None and cache_id is not None:
        cache.put(cache_id, kept)
    return kept


def fetch_issue_links(cfg, key):
    """issuelinks for one issue: [{type, inward, outward, key, summary}]."""
    resp = send("GET",_api(cfg, f"issue/{key}"),
                        params={"fields": "issuelinks,summary"},
                        auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return issue_links((resp.json().get("fields") or {}).get("issuelinks") or [])


def issue_links(raw):
    links = []
    for link in raw:
        rel = link.get("type") or {}
        other = link.get("outwardIssue") or link.get("inwardIssue") or {}
        direction = "outward" if link.get("outwardIssue") else "inward"
        name = rel.get("outward") if direction == "outward" else rel.get("inward")
        status = (other.get("fields") or {}).get("status") or {}
        links.append({
            "type": rel.get("name") or "",
            "relation": (name or "").lower(),
            **audience.restriction_flag(link, other, other.get("fields")),
            "direction": direction,
            "key": other.get("key"),
            "status_category": (status.get("statusCategory") or {}).get("key"),
            "summary": ((other.get("fields") or {}).get("summary") or ""),
        })
    return links


def search_users(cfg, query):
    """People whose name or email matches `query`."""
    if not query:
        return []
    resp = send("GET",_api(cfg, "user/search"),
                        params={"query": query},
                        auth=_auth(cfg),
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return resp.json() or []


def resolve_assignee(cfg, name):
    """Pick the first user search hit. Returns {accountId, displayName} or None."""
    hits = search_users(cfg, name)
    if not hits:
        return None
    person = hits[0]
    return {
        "accountId": person.get("accountId"),
        "displayName": person.get("displayName") or name,
    }


def _sprint_identity(sprint):
    """The sprint id when Jira sent one, otherwise the text we would print.

    The board search returns every board whose filter mentions the project,
    and the same sprint is active on each of them.
    """
    sprint_id = sprint.get("id")
    if sprint_id is not None:
        return ("id", sprint_id)
    return ("text", sprint.get("project"), sprint.get("name"),
            sprint.get("goal"), sprint.get("end"))


def dedupe_sprints(sprints):
    """Keep the first copy of each sprint."""
    seen = set()
    unique = []
    for sprint in sprints:
        key = _sprint_identity(sprint)
        if key in seen:
            continue
        seen.add(key)
        unique.append(sprint)
    return unique


# Agile list endpoints return 50 rows unless startAt/maxResults are sent.
# A board on Sprint 139 keeps the open sprint off that first page.
_AGILE_PAGE = 50
_AGILE_PAGE_CAP = 40


def _paged_values(url, params, auth, headers, limited=None):
    """Every `values` row from a paged Agile GET.

    Stop on the last page, a short page, or a page that repeats ids already
    seen. Some Jira sites ignore startAt and would otherwise loop.
    A later page that fails keeps the rows already read. The first page
    still raises, so the caller can skip a board with no sprint endpoint.
    """
    collected = []
    seen = set()
    start = 0
    for _page in range(_AGILE_PAGE_CAP):
        query = dict(params)
        query["startAt"] = start
        query["maxResults"] = _AGILE_PAGE
        try:
            resp = send("GET", url, params=query, auth=auth, headers=headers,
                        timeout=30)
            resp.raise_for_status()
        except requests.RequestException:
            if limited is not None:
                limited.add("Jira sprints")
            if collected:
                break
            raise
        body = resp.json() or {}
        values = body.get("values") or []
        if limited is not None and (not isinstance(body.get("values"), list)
                                   or body.get("startAt", start) != start):
            limited.add("Jira sprints")
            break
        fresh = []
        for item in values:
            key = item.get("id")
            if key is None:
                key = ("row", start, len(fresh))
            if key in seen:
                continue
            seen.add(key)
            fresh.append(item)
        collected.extend(fresh)
        if limited is not None:
            last = body.get("isLast")
            total = body.get("total")
            at_end = total is not None and start + len(values) == total
            if (len(fresh) != len(values) or (last is True and total is not None and not at_end)
                    or (not values and last is not True and not at_end)
                    or (last is False and (not values or at_end))
                    or (last is None and total is None and len(values) < _AGILE_PAGE)):
                limited.add("Jira sprints")
                break
            if last is True or at_end:
                break
            start += len(values)
            continue
        if not values or not fresh or body.get("isLast") is True:
            break
        total = body.get("total")
        start += len(values)
        if total is not None and start >= int(total):
            break
        if len(values) < _AGILE_PAGE:
            break
    else:
        if limited is not None:
            limited.add("Jira sprints")
    return collected


def _sprint_record(sprint, board, project):
    return {
        "id": sprint.get("id"),
        "name": sprint.get("name") or "",
        "goal": (sprint.get("goal") or "").strip(),
        "board": board.get("name") or "",
        "project": project,
        "start": (sprint.get("startDate") or "")[:10] or None,
        "end": (sprint.get("endDate") or sprint.get("end") or "")[:10] or None,
        "state": sprint.get("state") or "unknown",
    }


def fetch_sprints(cfg, project, states=("active",)):
    """Sprints for a project, if Agile is on.

    `states` is passed to the Agile API (`active`, `closed`, `future`).
    Every page is read. Jira sends 50 sprints at a time, oldest first, so
    the open sprint on a long-lived board is not on the first page.
    A sprint on more than one board is returned once. Returns [] when the
    endpoint is missing or the project has no board.
    """
    if not project:
        return []
    state = ",".join(states) if not isinstance(states, str) else states
    base = cfg["base_url"].rstrip("/")
    auth = _auth(cfg)
    headers = {"Accept": "application/json"}
    try:
        boards = _paged_values(
            f"{base}/rest/agile/1.0/board",
            {"projectKeyOrId": project}, auth, headers, cfg.get("_report_limits"))
    except requests.RequestException:
        return []

    sprints = []
    for board in boards:
        board_id = board.get("id")
        if board_id is None:
            continue
        try:
            raw = _paged_values(
                f"{base}/rest/agile/1.0/board/{board_id}/sprint",
                {"state": state}, auth, headers, cfg.get("_report_limits"))
        except requests.RequestException:
            continue
        for sprint in raw:
            record = _sprint_record(sprint, board, project)
            if cfg.get("_utc_sprints"):
                for field in ("start", "end"):
                    raw_date = sprint.get(field + "Date") or sprint.get(field)
                    record[field] = (jira_time.normalized(raw_date) or "")[:10] or None
            sprints.append(record)
    if cfg.get("_report_limits") is not None:
        observed = {}
        for row in sprints:
            evidence = (row["name"], row["state"], row["start"], row["end"])
            if observed.setdefault(row["id"], evidence) != evidence:
                cfg["_report_limits"].add("conflicting Sprint records")
    return dedupe_sprints(sprints)


def fetch_active_sprints(cfg, project):
    """Active sprints only. `pm today` wants the Sprint that is open now."""
    return fetch_sprints(cfg, project, states=("active",))


def fetch_projects(cfg):
    """Projects the token can see. `pm setup` offers these instead of a blank."""
    base = cfg["base_url"].rstrip("/")
    resp = send(
        "GET", f"{base}/rest/api/3/project/search",
        params={"maxResults": 50},
        auth=_auth(cfg), headers={"Accept": "application/json"}, timeout=30)
    resp.raise_for_status()
    out = []
    for project in resp.json().get("values") or []:
        out.append({
            "key": project.get("key") or "",
            "name": project.get("name") or "",
        })
    return out


def fetch_confluence_myself(cfg):
    """Use the authenticated identity, since listing public spaces can succeed anonymously."""
    response = send("GET", cfg["base_url"].rstrip("/") + "/rest/api/user/current",
                    auth=_auth(cfg), headers={"Accept": "application/json"}, timeout=30)
    response.raise_for_status()
    return response.json()


def fetch_confluence_spaces(cfg):
    """Spaces on the Confluence site. Empty when Confluence is not configured."""
    base = (cfg.get("base_url") or "").rstrip("/")
    if not base:
        return []
    if confluence_v2.cloud(cfg):
        rows, _ = confluence_v2.Reader(cfg).batch("spaces", {"limit": 50})
        return [{"key": row.get("key") or "", "name": row.get("name") or ""} for row in rows]
    resp = send(
        "GET", f"{base}/rest/api/space",
        params={"limit": 50},
        auth=(cfg.get("email"), cfg.get("api_token")),
        headers={"Accept": "application/json"}, timeout=30)
    resp.raise_for_status()
    out = []
    for space in resp.json().get("results") or []:
        out.append({
            "key": space.get("key") or "",
            "name": space.get("name") or "",
        })
    return out


def find_confluence_space(cfg, wanted):
    """`{key, name}` for a space given its key or its name, or None.

    Reads every page of the space list, so a site with hundreds of spaces
    still finds the one you named. The name match ignores capitals.
    """
    block = _confluence_block(cfg)
    base = (block.get("base_url") or "").rstrip("/")
    text = str(wanted or "").strip()
    if not base or not text:
        return None

    def fetch():
        found = []
        if confluence_v2.cloud(block):
            reader = confluence_v2.Reader(block)
            cursor = None
            for _page in range(40):
                rows, cursor = reader.batch("spaces", {"limit": 100}, cursor)
                found.extend({"key": row.get("key") or "", "name": row.get("name") or ""} for row in rows)
                if not cursor:
                    return found
            raise ValueError("Incomplete Confluence space list")
        start = 0
        for _page in range(40):
            resp = send(
                "GET", f"{base}/rest/api/space",
                params={"limit": 100, "start": start},
                auth=(block.get("email"), block.get("api_token")),
                headers={"Accept": "application/json"}, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            batch = payload.get("results") or []
            for space in batch:
                found.append({"key": space.get("key") or "",
                              "name": space.get("name") or ""})
            if not batch or not (payload.get("_links") or {}).get("next"):
                break
            start += len(batch)
        return found

    from core import pages as page_core
    spaces = page_core.cache_fetch(cfg, "confluence-spaces", (base,), fetch) or []
    for space in spaces:
        if space["key"] == text:
            return space
    folded = text.casefold()
    named = [space for space in spaces if space["name"].casefold() == folded]
    if len(named) == 1:
        return named[0]
    keyed = [space for space in spaces if space["key"].casefold() == folded]
    return keyed[0] if len(keyed) == 1 else None


def list_confluence_children(cfg, space, parent_id):
    """Pages and folders directly under one page, whatever their age."""
    if not space or not parent_id:
        return []

    def run(types):
        cql = " AND ".join([
            queries.render(cfg, "confluence.space", space=space),
            queries.render(cfg, "confluence.parent", page_id=str(parent_id)),
            queries.render(cfg, "confluence.types", types=list(types)),
        ])
        return fetch_confluence_results(cfg, cql, since="1970-01-01", limit=100)

    try:
        return run(("page", "folder"))
    except Exception as err:  # noqa: BLE001 — Cloud names the rejected type in a 400
        if "400" not in str(err):
            raise
        return run(("page",))


def models_url(endpoint):
    """`/v1/models` for a base URL or a chat-completions URL."""
    url = (endpoint or "").rstrip("/")
    for suffix in ("/chat/completions", "/completions"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
            break
    if url.endswith("/models"):
        return url
    if url.endswith("/v1"):
        return url + "/models"
    return url + "/v1/models"


def fetch_model_ids(endpoint, api_key="", timeout=15, *, direct=False):
    """Model ids from an OpenAI-compatible `/v1/models` (llama.cpp, Lemonade).

    `api_key`, when set, is sent as `Authorization: Bearer`. A chat URL
    such as `.../v1/chat/completions` is rewritten to `.../v1/models`.
    """
    url = models_url(endpoint)
    headers = {"Accept": "application/json"}
    key = (api_key or "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if direct:
        # Never route loopback verification through a proxy or use .netrc.
        with requests.Session() as client:
            client.trust_env = False
            resp = http.request(client.get, "GET", url, headers=headers, timeout=timeout)
    else:
        resp = send("GET", url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    rows = data.get("data") if isinstance(data, dict) else data
    ids = []
    for row in rows or []:
        if isinstance(row, dict) and row.get("id"):
            ids.append(row["id"])
        elif isinstance(row, str):
            ids.append(row)
    return ids


# ---------------------------------------------------------------------------
#  Jira — workstream discovery
# ---------------------------------------------------------------------------

class IncompleteMembership(ValueError):
    """A partial key set cannot establish scoped evidence membership."""


def fetch_jira_keys(cfg, jql):
    """Return every Jira issue key matching JQL, paging until exhausted.

    Used to discover the Epics (and directly tagged issues) that define a
    workstream, so it deliberately ignores the item cap and fetches only keys.
    """
    if cfg.get("_require_complete_keys"):
        result = search_issues(cfg, jql, fields=["key"], max_items=0, with_metadata=True)
        if not result["complete"]:
            raise IncompleteMembership("Incomplete Jira membership. Check access and retry sync.")
        return [row["key"] for row in result["issues"]]
    return [iss["key"] for iss in
            search_issues(cfg, jql, fields=["key"], max_items=0)
            if iss.get("key")]


# ---------------------------------------------------------------------------
#  Jira — light fetch for the report
# ---------------------------------------------------------------------------

DEFAULT_REPORT_FIELDS = ("summary,status,assignee,updated,duedate,priority,"
                         "issuetype,labels")


def _report_fields(cfg):
    """Report fields, always including parent even when config lists its own."""
    raw = cfg.get("fields") or DEFAULT_REPORT_FIELDS
    names = _field_list(raw)
    story_points_field = cfg.get("story_points_field") or ""
    for extra in ("parent", story_points_field, "labels" if cfg.get("_report_opts") else ""):
        if not extra:
            continue
        if extra not in names:
            names.append(extra)
    epic_link = (cfg.get("epic_link_field") or "parent").strip()
    if epic_link and epic_link not in names:
        names.append(epic_link)
    return names


def fetch_issues_by_key(cfg, keys, fields):
    """Raw issues for these keys, in chunks of 100."""
    found = []
    wanted = [key for key in keys if key]
    for start in range(0, len(wanted), 100):
        chunk = wanted[start:start + 100]
        jql = "key IN (" + ", ".join(chunk) + ")"
        found.extend(search_issues(cfg, jql, fields=fields, max_items=0))
    return found


def fetch_jira(cfg, jql, tag_prefix, start_index):
    """Return (items, next_index) for a Jira JQL query."""
    if not jql:
        return [], start_index

    fields = _report_fields(cfg)
    if cfg.get("_report_links") and "issuelinks" not in fields:
        fields.append("issuelinks")
    issues = search_issues(cfg, jql, fields=fields)

    items, idx = [], start_index
    for iss in issues:
        f = iss.get("fields", {})
        status = (f.get("status") or {}).get("name", "Unknown")
        assignee = (f.get("assignee") or {}).get("displayName", "Unassigned")
        due = f.get("duedate") or "no due date"
        priority = (f.get("priority") or {}).get("name", "")
        meta = f"Status: {status} | Assignee: {assignee} | Due: {due}"
        if priority:
            meta += f" | Priority: {priority}"
        summary = f.get("summary") or ""
        category = ((f.get("status") or {}).get("statusCategory") or {}).get("key", "")
        item = make_item(
            ref=iss["key"],
            source="Jira",
            title=f"{iss['key']}: {short(summary, 140)}",
            detail=meta,
            url=f"{cfg['base_url'].rstrip('/')}/browse/{iss['key']}",
            meta=meta,
            uid=iss["key"],
            watch=status,
        )
        item["key"] = iss["key"]
        item["summary"] = summary
        item["status"] = status
        item["status_category"] = category
        sp_field = cfg.get("story_points_field") or ""
        item["story_points"] = f.get(sp_field) if sp_field else None
        item["estimate_unverified"] = not sp_field or sp_field not in f
        item["assignee"] = assignee
        item["issuetype"] = (f.get("issuetype") or {}).get("name") or ""
        item.update(audience.restriction_flag(iss, f))
        item["labels"] = list(f.get("labels") or [])
        item["due"] = f.get("duedate") or ""
        if cfg.get("_report_links") and isinstance(f.get("issuelinks"), list):
            item["links"] = issue_links(f["issuelinks"])
            for link, raw in zip(item["links"], f["issuelinks"]):
                other = raw.get("outwardIssue") or raw.get("inwardIssue") or {}
                link["labels"] = (other.get("fields") or {}).get("labels") or []
                link.pop("summary", None)
        item["updated"] = f.get("updated")
        parent = f.get("parent") or {}
        if not parent and cfg.get("epic_link_field") and cfg.get("epic_link_field") != "parent":
            parent = f.get(cfg["epic_link_field"]) or {}
        if isinstance(parent, dict):
            item["parent"] = (None if audience.restriction_flag(parent, parent.get("fields"))
                              else parent.get("key"))
        else:
            item["parent"] = str(parent) if parent else None
        items.append(item)
        idx += 1
    return items, idx


# ---------------------------------------------------------------------------
#  Jira — detailed fetch for lint
# ---------------------------------------------------------------------------

def latest_status_change(issue):
    """ISO timestamp of the newest status transition, or None."""
    histories = ((issue.get("changelog") or {}).get("histories") or [])
    latest = None
    for history in histories:
        created = history.get("created")
        if not created:
            continue
        for item in history.get("items") or []:
            if (item.get("field") or "").lower() != "status":
                continue
            if latest is None or str(created) > str(latest):
                latest = created
    return latest


def sharepoint_search_url(site_id, query):
    """Graph drive search URL with quotes in the query escaped."""
    escaped = str(query).replace("'", "''")
    encoded = quote(escaped, safe="")
    return (f"https://graph.microsoft.com/v1.0/sites/{site_id}"
            f"/drive/root/search(q='{encoded}')")


def fetch_jira_detailed(cfg, jql, max_results=None, raw_issues=None, *, include_links=False,
                        include_resolution=False):
    """Fetch issues with the extra fields lint needs. Returns list of dicts.

    Custom-field IDs (story points, start date, acceptance criteria, epic link)
    vary by Jira instance, so they are read from config and skipped if blank.
    """
    if not jql and raw_issues is None:
        return []

    sp = cfg.get("story_points_field") or ""
    sd = cfg.get("start_date_field") or ""
    ac = cfg.get("acceptance_criteria_field") or ""
    epic = cfg.get("epic_link_field") or "parent"

    fields = ["summary", "status", "issuetype", "components",
              "assignee", "labels", "duedate", "updated", "created",
              "description", "parent"]
    if include_links:
        fields.append("issuelinks")
    if include_resolution:
        fields.append("resolutiondate")
    for extra in (sp, sd, ac, epic):
        if extra and extra not in fields:
            fields.append(extra)

    out = []
    if raw_issues is None:
        raw_issues = search_issues(cfg, jql, fields=fields, expand="changelog",
                                   max_items=max_results)
    for iss in raw_issues:
        f = iss.get("fields", {})
        person = f.get("assignee")
        display = person.get("displayName") if isinstance(person, dict) else None

        # Epic / parent link — team-managed uses "parent", classic a customfield.
        if epic == "parent":
            epic_key = (f.get("parent") or {}).get("key")
        else:
            val = f.get(epic)
            if isinstance(val, dict):
                epic_key = val.get("key")
            else:
                epic_key = val

        out.append({
            "key": iss["key"],
            "url": f"{cfg['base_url'].rstrip('/')}/browse/{iss['key']}",
            "summary": f.get("summary") or "",
            "status": (f.get("status") or {}).get("name", "Unknown"),
            "status_category": ((f.get("status") or {}).get(
                "statusCategory") or {}).get("key", ""),
            "issuetype": (f.get("issuetype") or {}).get("name", ""),
            "components": [c.get("name") for c in (f.get("components") or [])],
            "assignee": display or ("Unassigned" if "assignee" in f and person is None else "Assignment unknown"),
            **audience.restriction_flag(iss, f),
            "labels": f.get("labels") or [],
            "_labels_unavailable": not isinstance(f.get("labels"), list),
            "epic": epic_key,
            "story_points": f.get(sp) if sp else None,
            "estimate_unverified": not sp or sp not in f,
            "start_date": f.get(sd) if sd else None,
            "due_date": f.get("duedate"),
            "updated": f.get("updated"),
            "status_changed": latest_status_change(iss),
            "created": f.get("created"),
            "description": adf_to_text(f.get("description")),
            "acceptance_criteria": adf_to_text(f.get(ac)) if ac else "",
        })
        if cfg.get("_readiness") or cfg.get("_proposal_fields"):
            out[-1]["_parent_known"] = epic in f and (f[epic] is None or bool(epic_key))
            if epic != "parent" and not epic_key and f.get("parent"):
                out[-1]["epic"] = f["parent"].get("key")
                out[-1]["_parent_known"] = bool(out[-1]["epic"])
            if (audience.restriction_flag(f.get("parent") or {})
                    or isinstance(f.get(epic), dict) and audience.restriction_flag(f[epic])):
                out[-1]["_parent_known"] = False
                out[-1]["epic"] = None
            out[-1]["criteria_unverified"] = ("description" not in f or bool(ac and ac not in f))
        if cfg.get("_proposal_fields"):
            out[-1]["_original_description"] = f.get("description")
            out[-1]["_record_id"] = iss.get("id")
            if cfg.get("_readiness"):
                from core import actions
                out[-1]["_assignment"] = (
                    "unassigned" if "assignee" in f and person is None
                    else actions.account(person.get("accountId")) if isinstance(person, dict) else None)
                out[-1]["_daily_fields"] = bool(
                    all(k in f for k in ("summary", "updated", "status", "assignee", "issuetype",
                                         "duedate", "labels", "components"))
                    and isinstance(f["labels"], list) and isinstance(f["components"], list)
                    and (person is None or display)
                    and (f["status"] or {}).get("name") and f["summary"])
            out[-1]["_original_criteria"] = f.get(ac) if ac else None
            out[-1]["_missing"] = [k for k in ("description", "summary", "updated", ac, sp)
                                    if k and k not in f]
        if include_resolution:
            out[-1]["resolutiondate"] = f.get("resolutiondate")
        if include_links and isinstance(f.get("issuelinks"), list):
            out[-1]["links"] = issue_links(f["issuelinks"])
    return out


# ---------------------------------------------------------------------------
#  Jira — daily movement helpers
# ---------------------------------------------------------------------------

def fetch_jira_cards(cfg, jql, max_results=None):
    """Light fetch returning key/summary/status/assignee for grouping.

    Used by `pm daily` for the "in progress now" list, where we want the
    owner but none of the heavier lint fields. Returns a list of dicts.
    """
    if not jql:
        return []

    fields = ["summary", "status", "assignee", "issuetype", "updated", "labels"]

    out = []
    for iss in search_issues(cfg, jql, fields=fields, max_items=max_results):
        f = iss.get("fields", {})
        out.append({
            "key": iss["key"],
            "url": f"{cfg['base_url'].rstrip('/')}/browse/{iss['key']}",
            "summary": f.get("summary") or "",
            "labels": f.get("labels") or [],
            "_labels_unavailable": not isinstance(f.get("labels"), list),
            "status": (f.get("status") or {}).get("name", "Unknown"),
            "assignee": (f.get("assignee") or {}).get("displayName",
                                                      "Unassigned"),
            "issuetype": (f.get("issuetype") or {}).get("name", ""),
            "updated": f.get("updated"),
        })
    return out


def fetch_issue_changelog(cfg, key):
    """One issue's change history, for sites that don't expand it on search."""
    resp = send("GET",_api(cfg, f"issue/{key}/changelog"), auth=_auth(cfg),
                        params={"maxResults": 100},
                        headers={"Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    return resp.json().get("values") or []


def _history(cfg, issue):
    change = issue.get("changelog") or {}
    rows = change.get("histories")
    if cfg.get("_report_limits") is None:
        return rows if rows is not None else fetch_issue_changelog(cfg, issue["key"])
    if rows is not None and not change.get("startAt") and change.get("total", len(rows)) == len(rows):
        return rows
    from core.knowledge_sources import _jira_children
    try:
        return list(_jira_children(cfg, issue["key"], "event"))
    except (requests.RequestException, KeyError, TypeError, ValueError):
        cfg["_report_limits"].add("Jira history")
        return rows or []


def fetch_jira_changelog(cfg, jql, since_days, max_results=None):
    """Fetch issues and pull their recent STATUS transitions from the changelog.

    Returns a list of dicts, each with a `transitions` list of
    {from, to, when, who} that happened within the last `since_days` days.
    Issues with no recent status transition are omitted, so the caller gets
    exactly "what moved" for the Daily Scrum.
    """
    if not jql:
        return []

    import datetime as _dt
    cutoff = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=since_days)

    fields = ["summary", "status", "assignee", "issuetype"]
    issues = search_issues(cfg, jql, fields=fields, expand="changelog",
                           max_items=max_results)

    def _parse(ts):
        if not ts:
            return None
        text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2",
                      str(ts).replace("Z", "+00:00"))
        for cand in (text, text.split(".")[0]):
            try:
                p = _dt.datetime.fromisoformat(cand)
                return p if p.tzinfo else p.replace(tzinfo=_dt.timezone.utc)
            except ValueError:
                continue
        return None

    out = []
    for iss in issues:
        f = iss.get("fields", {})
        histories = _history(cfg, iss)
        transitions = []
        for hist in histories or []:
            when = _parse(hist.get("created"))
            if when is None or when < cutoff:
                continue
            for it in hist.get("items", []):
                if (it.get("field") or "").lower() != "status":
                    continue
                transitions.append({
                    "field": "status",
                    "from": it.get("fromString") or "?",
                    "to": it.get("toString") or "?",
                    "from_id": it.get("from") or "",
                    "to_id": it.get("to") or "",
                    "when": when,
                    "who": (hist.get("author") or {}).get("displayName", ""),
                })
        if not transitions:
            continue
        transitions.sort(key=lambda t: t["when"])
        out.append({
            "key": iss["key"],
            "url": f"{cfg['base_url'].rstrip('/')}/browse/{iss['key']}",
            "summary": f.get("summary") or "",
            "status": (f.get("status") or {}).get("name", "Unknown"),
            "assignee": (f.get("assignee") or {}).get("displayName",
                                                      "Unassigned"),
            "issuetype": (f.get("issuetype") or {}).get("name", ""),
            "transitions": transitions,
        })
    return out


def parse_jira_datetime(value):
    """Parse a Jira ISO timestamp into an aware UTC datetime, or None."""
    if not value:
        return None
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2",
                  str(value).replace("Z", "+00:00"))
    for cand in (text, text.split(".")[0]):
        try:
            parsed = dt.datetime.fromisoformat(cand)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
    return None


def fetch_jira_history(cfg, jql, max_results=None):
    """Issues plus their full status and sprint changelog (no recency cutoff).

    Used by `pm metrics`. Each record has the lint-style fields plus
    `transitions`: [{field, from, to, when, who}, ...].
    """
    if not jql:
        return []

    sp = cfg.get("story_points_field") or ""
    fields = ["summary", "status", "assignee", "issuetype", "updated",
              "created", "duedate"]
    if sp:
        fields.append(sp)

    opts = cfg.get("_report_opts")
    if opts:
        fields.append("labels")
    issues = search_issues(cfg, jql, fields=fields, expand="changelog",
                           max_items=max_results)
    out = []
    for iss in issues:
        f = iss.get("fields", {})
        if opts and (audience.restriction_flag(iss) or audience.excluded(f, opts)):
            continue
        histories = _history(cfg, iss)
        transitions = []
        for hist in histories or []:
            when = parse_jira_datetime(hist.get("created"))
            if when is None:
                if cfg.get("_report_limits") is not None:
                    cfg["_report_limits"].add("undated Jira history")
                continue
            for it in hist.get("items", []):
                field = (it.get("field") or "").lower()
                if field not in ("status", "sprint"):
                    continue
                transitions.append({
                    "field": field,
                    "from": it.get("fromString") or "",
                    "to": it.get("toString") or "",
                    "from_id": it.get("from") or "",
                    "to_id": it.get("to") or "",
                    "when": when,
                    "who": (hist.get("author") or {}).get("displayName", ""),
                })
        transitions.sort(key=lambda t: t["when"])
        category = ((f.get("status") or {}).get("statusCategory") or {}).get("key", "")
        out.append({
            "key": iss["key"],
            "url": f"{cfg['base_url'].rstrip('/')}/browse/{iss['key']}",
            "summary": f.get("summary") or "",
            "status": (f.get("status") or {}).get("name", "Unknown"),
            "status_category": category,
            "assignee": (f.get("assignee") or {}).get("displayName", "Unassigned"),
            "issuetype": (f.get("issuetype") or {}).get("name", ""),
            "story_points": f.get(sp) if sp else None,
            "estimate_unverified": not sp or sp not in f,
            "updated": f.get("updated"),
            "created": f.get("created"),
            "due_date": f.get("duedate"),
            "transitions": transitions,
        })
    return out


# ---------------------------------------------------------------------------
#  Confluence
# ---------------------------------------------------------------------------

def _confluence_block(cfg):
    if isinstance(cfg, dict) and cfg.get("confluence") and not cfg.get("email"):
        return cfg["confluence"]
    if isinstance(cfg, dict) and "confluence" in cfg and "workstreams" in cfg:
        return cfg["confluence"]
    return cfg or {}


def list_confluence_page_descendants(cfg, page_id, cursor=None, limit=100, content_type="page"):
    """One Confluence Cloud v2 cursor-paginated tree page.

    The v2 descendants endpoints are content-type-specific (page, folder,
    database, whiteboard, embed), and include all descendant depths. Follow only
    the opaque cursor embedded in Atlassian's next link, never an arbitrary
    server-supplied URL. It also returns folders and other content types;
    callers should index only type=page.
    """
    block = _confluence_block(cfg)
    if not block.get("base_url"):
        raise ValueError("Confluence connection missing")
    if not str(page_id).isdigit():
        raise ValueError("Confluence root content ID must be numeric")
    endpoints = {"page": "pages", "folder": "folders",
                 "whiteboard": "whiteboards", "database": "databases",
                 "embed": "embeds"}
    if content_type not in endpoints:
        raise ValueError("Unsupported Confluence descendant root type: " + str(content_type))
    params = {"limit": limit}
    if cursor:
        params["cursor"] = cursor
    url = "{}/api/v2/{}/{}/descendants".format(
        block["base_url"].rstrip("/"), endpoints[content_type], page_id)
    response = send(
        "GET", url, params=params,
        auth=(block["email"], block["api_token"]),
        headers={"Accept": "application/json"}, timeout=60)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Invalid Confluence v2 descendants response")
    return payload["results"], confluence_v2.next_cursor(response, payload)


def list_confluence_inventory(cfg, space, start=0, limit=25, ancestor_id=None, content_types=None):
    """One cached page of Confluence metadata plus server continuation flag.

    No lookback window: discovery needs historical as well as current pages.
    """
    block = _confluence_block(cfg)
    if not block.get("base_url"):
        raise ValueError("Confluence connection missing")
    cql = queries.render(cfg, "confluence.space", space=space)
    cql += " AND " + queries.render(cfg, "confluence.types",
                                    types=list(content_types or ["page"]))
    if ancestor_id is not None:
        cql += " AND " + queries.render(
            cfg, "confluence.ancestor", page_id=str(ancestor_id))
    cql += " ORDER BY title ASC"
    def fetch():
        url = "{}/rest/api/content/search".format(block["base_url"].rstrip("/"))
        response = send(
            "GET", url,
            params={"cql": cql, "start": start, "limit": limit,
                    "expand": "version,space,ancestors,metadata.labels"},
            auth=(block["email"], block["api_token"]),
            headers={"Accept": "application/json"}, timeout=60)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload.get("results"), list):
            raise ValueError("Invalid Confluence inventory response")
        return {"results": payload["results"],
                "has_more": bool((payload.get("_links") or {}).get("next"))}
    from core import pages
    data = pages.cache_fetch(cfg, "confluence-inventory-v2",
                             (space, str(ancestor_id) if ancestor_id is not None else None, cql, start, limit), fetch)
    return data["results"], data["has_more"]


def search_confluence_by_title(cfg, space, title, ancestor_id=None, parent_id=None):
    """Pages and folders with this exact title.

    The lookback window is not applied: a folder that nobody edited this week
    is still the folder. A site that rejects the folder content type is
    retried with pages only. `parent_id` is the direct parent; `ancestor_id`
    is any page above it.
    """
    if not space or not title:
        return []
    block = _confluence_block(cfg)
    if not block.get("base_url"):
        return []

    def run(types):
        clauses = [
            queries.render(cfg, "confluence.space", space=space),
            queries.render(cfg, "confluence.title", title=title),
            queries.render(cfg, "confluence.types", types=list(types)),
        ]
        if parent_id:
            clauses.append(queries.render(
                cfg, "confluence.parent", page_id=str(parent_id)))
        elif ancestor_id:
            clauses.append(queries.render(
                cfg, "confluence.ancestor", page_id=str(ancestor_id)))
        cql = " AND ".join(clauses)
        return fetch_confluence_results(cfg, cql, since="1970-01-01", limit=5)

    try:
        return run(("page", "folder"))
    except Exception as err:  # noqa: BLE001 — Cloud names the rejected type in a 400
        if "400" not in str(err):
            raise
        return run(("page",))


def fetch_confluence_results(cfg, cql, since=None, limit=None):
    """Raw Confluence search results, newest first. Cached when a store is attached."""
    block = _confluence_block(cfg)
    if not cql or not block.get("base_url"):
        return []
    if since is None:
        since = (dt.date.today() - dt.timedelta(days=block.get("lookback_days") or 7)).isoformat()
    elif hasattr(since, "isoformat"):
        since = since.isoformat()
    full_cql = queries.render(cfg, "confluence.window", cql=cql, since=str(since)[:10])
    full_cql = full_cql + " order by lastmodified desc"
    cap = int(limit if limit is not None else block.get("max_results") or 25)

    def fetch():
        url = f"{block['base_url'].rstrip('/')}/rest/api/content/search"
        found = []
        seen, links = set(), set()
        start = 0
        while len(found) < cap:
            page_size = min(25, cap - len(found))
            resp = send(
                "GET", url,
                params={
                    "cql": full_cql,
                    "limit": page_size,
                    "start": start,
                    "expand": "body.view,body.storage,version,space,history,metadata.labels,ancestors",
                },
                auth=(block["email"], block["api_token"]),
                headers={"Accept": "application/json"},
                timeout=60,
            )
            resp.raise_for_status()
            payload = resp.json()
            batch = payload.get("results")
            if (not isinstance(batch, list) or payload.get("start", start) != start
                    or payload.get("size", len(batch)) != len(batch)):
                raise ValueError("Incomplete Confluence page. Retry with --refresh.")
            for row in batch:
                key = str(row.get("id") or "")
                if not key or key in seen:
                    raise ValueError("Invalid or repeated Confluence page. Retry with --refresh.")
                seen.add(key)
            found.extend(batch)
            following = (payload.get("_links") or {}).get("next")
            if not following:
                if int(payload.get("totalSize", len(found))) > len(found):
                    raise ValueError("Missing Confluence continuation. Retry with --refresh.")
                break
            if not batch or not isinstance(following, str) or following in links:
                raise ValueError("Invalid Confluence continuation. Retry with --refresh.")
            links.add(following)
            start += len(batch)
            from core import progress
            progress.note(f"Confluence: {start} pages read (limit {cap})")
        return found[:cap]

    from core import pages as page_core
    return page_core.cache_fetch(cfg, "confluence-verified-v2", (full_cql, cap), fetch)


def confluence_read_unrestricted(cfg, page_id):
    """Require explicit empty read restrictions. Never cache or retain principals."""
    block = _confluence_block(cfg)
    if not str(page_id).isdecimal():
        return False
    url = f"{block['base_url'].rstrip('/')}/rest/api/content/{page_id}/restriction/byOperation/read"
    response = send("GET", url, params={"expand": "restrictions.user,restrictions.group",
                                        "start": 0, "limit": 1},
                    auth=(block["email"], block["api_token"]),
                    headers={"Accept": "application/json"}, timeout=60)
    response.raise_for_status()
    data = response.json()
    if data.get("operation") != "read" or data.get("_links", {}).get("next"):
        return False
    for kind in ("user", "group"):
        batch = data.get("restrictions", {}).get(kind, {})
        if (batch.get("results") != [] or batch.get("size") != 0
                or batch.get("start") != 0 or batch.get("totalSize", 0) != 0
                or batch.get("_links", {}).get("next")):
            return False
    return True


def fetch_confluence_page(cfg, page_id, *, raise_on_missing=False, content_type=None, metadata_only=False):
    """Read a page or folder by ID. Always verify setup links against the current site."""
    block = _confluence_block(cfg)
    if not page_id or not block.get("base_url"):
        return None
    from core import pages as page_core
    if confluence_v2.cloud(block):
        titles = not metadata_only and confluence_v2.needs_titles(cfg)

        def read_cloud():
            return confluence_v2.Reader(block, ancestor_titles=titles).content(
                page_id, content_type, metadata_only=metadata_only, raise_on_missing=raise_on_missing)

        if metadata_only or raise_on_missing:
            return read_cloud()
        return page_core.cache_fetch(cfg, "confluence-page-v2", (str(page_id), content_type, titles), read_cloud)

    def fetch():
        url = f"{block['base_url'].rstrip('/')}/rest/api/content/{page_id}"
        resp = send(
            "GET", url,
            params={"expand": "version,space,history,body.storage,body.view,metadata.labels,ancestors"},
            auth=(block["email"], block["api_token"]),
            headers={"Accept": "application/json"},
            timeout=60,
        )
        if resp.status_code == 404 and not raise_on_missing:
            return None
        resp.raise_for_status()
        return resp.json()

    return page_core.cache_fetch(cfg, "confluence-page", (str(page_id),), fetch)


def fetch_confluence_page_v2(cfg, page_id, get_draft=False, body_format=None):
    """Read a Confluence Cloud v2 page without publishing or modifying it.

    Called only when the older v1 content endpoint returns 404. An explicit
    get-draft request is metadata-only and must never be indexed as evidence.
    Do not cache 404 responses or status checks: page status may change.
    """
    block = _confluence_block(cfg)
    if not page_id or not block.get("base_url"):
        raise ValueError("Confluence connection missing")
    if not str(page_id).isdigit():
        raise ValueError("Confluence page ID must be numeric")
    params = {}
    if get_draft:
        params["get-draft"] = "true"
    if body_format is not None:
        if body_format != "storage":
            raise ValueError("Unsupported v2 page body format")
        params["body-format"] = "storage"
    url = "{}/api/v2/pages/{}".format(block["base_url"].rstrip("/"), page_id)
    response = send(
        "GET", url, params=params,
        auth=(block["email"], block["api_token"]),
        headers={"Accept": "application/json"}, timeout=60)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or str(payload.get("id") or "") != str(page_id):
        raise ValueError("Confluence v2 page response has missing or mismatched ID")
    return payload


def list_confluence_comments(cfg, content_id, start=0, limit=25):
    """Read direct comments attached to one already-authorized content ID.

    The caller is responsible for establishing the parent page/blog scope.
    The continuation flag is retained so incomplete collection is visible.
    """
    block = _confluence_block(cfg)
    if not block.get("base_url"):
        raise ValueError("Confluence connection missing")
    url = "{}/rest/api/content/{}/child/comment".format(
        block["base_url"].rstrip("/"), content_id)
    response = send(
        "GET", url, params={
            "start": start, "limit": limit,
            "expand": "body.storage,version,history,ancestors"},
        auth=(block["email"], block["api_token"]),
        headers={"Accept": "application/json"}, timeout=60)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload.get("results"), list):
        raise ValueError("Invalid Confluence comment response")
    return payload["results"], bool((payload.get("_links") or {}).get("next"))


def fetch_remote_links(cfg, key):
    """Jira remote links for one issue."""
    jira = cfg.get("jira") if isinstance(cfg, dict) and cfg.get("jira") else cfg
    if not key or not (jira or {}).get("base_url"):
        return []

    def fetch():
        resp = send(
            "GET", _api(jira, f"issue/{key}/remotelink"),
            auth=_auth(jira),
            headers={"Accept": "application/json"},
            timeout=60,
        )
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        payload = resp.json()
        return payload if isinstance(payload, list) else []

    from core import pages as page_core
    return page_core.cache_fetch(cfg, "remotelink", (key,), fetch)


def fetch_confluence(cfg, cql, tag_prefix, start_index, since=None, full_cfg=None):
    """Return (items, next_index) for a Confluence CQL query.

    `cfg` is the `confluence:` block; `full_cfg` carries query overrides.
    """
    if not cql:
        return [], start_index

    # Add a date filter so we only get material since the last report.
    if since is None:
        since = (dt.date.today()
                 - dt.timedelta(days=cfg["lookback_days"])).isoformat()
    elif hasattr(since, "isoformat"):
        since = since.isoformat()
    full_cql = queries.render(full_cfg, "confluence.window", cql=cql, since=since)

    url = f"{cfg['base_url'].rstrip('/')}/rest/api/content/search"
    resp = send("GET",
        url,
        params={"cql": full_cql,
                "limit": cfg["max_results"],
                "expand": "body.view,version,space"},
        auth=(cfg["email"], cfg["api_token"]),
        headers={"Accept": "application/json"},
        timeout=60,
    )
    resp.raise_for_status()
    results = resp.json().get("results", [])

    items, idx = [], start_index
    for page in results:
        body = (page.get("body", {}).get("view", {}) or {}).get("value", "")
        when = (page.get("version", {}) or {}).get("when", "")[:10]
        link = cfg["base_url"].rstrip("/") + page.get("_links", {}).get("webui", "")
        items.append(make_item(
            ref="",
            source="Confluence",
            title=short(page.get("title"), 140),
            detail=strip_html(body),
            url=link,
            meta=f"Updated: {when}",
            uid=f"confluence:{page.get('id', link)}",  # stable page id
            watch=when,            # a new "updated" date means it changed
        ))
        items[-1].update(audience.restriction_flag(page, page.get("metadata")))
        idx += 1
    return items, idx


# ---------------------------------------------------------------------------
#  SharePoint (via Microsoft Graph)
# ---------------------------------------------------------------------------

def get_graph_token(cfg):
    """Get a Microsoft Graph app-only token for SharePoint."""
    url = f"https://login.microsoftonline.com/{cfg['tenant_id']}/oauth2/v2.0/token"
    resp = send("POST",url, data={
        "grant_type": "client_credentials",
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "scope": "https://graph.microsoft.com/.default",
    }, timeout=60)
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_sharepoint(cfg, query, tag_prefix, start_index):
    """Return (items, next_index) for tracked SharePoint documents."""
    if not cfg.get("enabled") or not query:
        return [], start_index

    token = get_graph_token(cfg)
    headers = {"Authorization": f"Bearer {token}"}

    # Resolve the site id from its path, then search its drive for the query.
    host = "graph.microsoft.com"
    site_resp = send("GET",
        f"https://{host}/v1.0/sites/root:/{cfg['site_path']}",
        headers=headers, timeout=60)
    site_resp.raise_for_status()
    site_id = site_resp.json()["id"]

    search_resp = send("GET",
        sharepoint_search_url(site_id, query),
        headers=headers, timeout=60)
    search_resp.raise_for_status()
    payload = search_resp.json()
    if not isinstance(payload.get("value"), list):
        raise ValueError("Missing SharePoint search results")
    if cfg.get("_report_limits") is not None and (
            payload.get("@odata.nextLink") or len(payload["value"]) > cfg["max_results"]):
        cfg["_report_limits"].add("SharePoint")
    files = payload["value"][: cfg["max_results"]]

    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=cfg["lookback_days"])
    items, idx = [], start_index
    for f in files:
        modified = f.get("lastModifiedDateTime", "")
        try:
            mod_dt = dt.datetime.fromisoformat(modified.replace("Z", "+00:00"))
            if not cfg.get("_explicit_period") and mod_dt < cutoff:
                continue
        except ValueError:
            pass
        item = make_item(
            ref="",
            source="SharePoint",
            title=short(f.get("name"), 140),
            detail="",
            url=f.get("webUrl", ""),
            meta=f"Modified: {modified[:10]}",
            uid=f"sharepoint:{f.get('id', f.get('webUrl', ''))}",  # stable id
            watch=modified[:10],   # a newer modified date means it changed
        )
        item["type"] = "file"
        item.update(audience.restriction_flag(f))
        if "labels" in f:
            item["labels"] = f["labels"]
        item["title_only"] = True
        item["summary"] = ""
        if cfg.get("_explicit_period"):
            from core import window
            item["updated"] = str(window.parse_date(modified) or "")
            item["watch"] = item["updated"]
            item["meta"] = "Modified: " + item["updated"]
        else:
            item["updated"] = modified[:10]
        items.append(item)
        idx += 1
    return items, idx
