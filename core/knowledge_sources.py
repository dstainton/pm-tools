"""Authorized page reads and deterministic conversion to organizational evidence."""
from contextlib import nullcontext
from urllib.parse import quote, urlsplit

from core import (confluence_v2, jira_time, discovery_confluence_index, discovery_evidence, discovery_fts,
                  discovery_inventory,
                  discovery_jira_checkpoint, discovery_jira_history, discovery_jira_inventory,
                  discovery_records, knowledge, queries, registers, sources, workstreams)

from core.diagnostics import Fault
from core import jira_refresh

PAGE = 25


def projects(cfg):
    keys = [(cfg.get("jira") or {}).get("project")]
    keys.extend(p.get("project") for p in cfg.get("products") or [])
    keys.extend(workstreams.project_of(cfg, w) for w in cfg.get("workstreams") or [])
    return sorted(set(k for k in keys if k))


def configured(cfg):
    result = ["jira"] if projects(cfg) else []
    if discovery_inventory._scopes(cfg) or cfg.get("registers"):
        result.append("confluence")
    from core.file_sources import roots
    return result + list(roots(cfg))


def relevant(cfg, names, scope):
    """Only independently scoped roots can be excluded by their assignment."""
    from core.file_sources import roots
    folders = roots(cfg)
    return [s for s in names if s not in folders or all(
        not scope.get(key) or str(folders[s].get(key) or "").casefold() == scope[key].strip().casefold()
        for key in ("product", "workstream", "project"))]


def _jira_children(jira, key, kind, reading=nullcontext):
    endpoint, field = ("comment", "comments") if kind == "comment" else ("changelog", "values")
    start = 0
    seen = set()
    while True:
        with reading("jira_comments" if kind == "comment" else "jira_history"):
            response = sources.send("GET", sources._api(jira, f"issue/{quote(key, safe='')}/{endpoint}"),
                                    params={"startAt": start, "maxResults": 100}, auth=sources._auth(jira),
                                    headers={"Accept": "application/json"}, timeout=60)
            response.raise_for_status()
            data = response.json()
        rows = data[field]
        if not isinstance(rows, list) or data.get("startAt", start) != start:
            raise ValueError("Invalid child response")
        ids = {_id(row) for row in rows}
        if len(ids) != len(rows) or ids.intersection(seen):
            raise Fault("pagination", "child records")
        seen.update(ids)
        yield from rows
        start += len(rows)
        total = data.get("total")
        if total is not None and start > int(total):
            raise Fault("pagination", "Jira children")
        if total is not None and start == int(total) and data.get("isLast") is not False:
            return
        if total is None and data.get("isLast") is True:
            return
        if not rows or data.get("isLast") is True or (total is None and "isLast" not in data):
            raise Fault("pagination", "Jira children")


def _wiki_comments(cfg, parent, reading=nullcontext, *, wiki=None, kind="page"):
    if wiki:
        with reading("confluence_comments"):
            yield from wiki.comments(parent, kind, PAGE)
        return
    start = 0
    seen = set()
    while True:
        with reading("confluence_comments"):
            rows, more = sources.list_confluence_comments(cfg, parent, start=start, limit=PAGE)
        ids = {_id(row) for row in rows}
        if len(ids) != len(rows) or ids.intersection(seen):
            raise Fault("pagination", "child records")
        seen.update(ids)
        yield from rows
        if not more:
            return
        if not rows:
            raise Fault("pagination", "comments")
        start += len(rows)


def _blocks(raw):
    fmt, blocks = discovery_evidence.readable_blocks(raw.get("body"))
    return fmt, blocks, "\n".join(text for tag, text in blocks)


def _id(raw):
    if not raw.get("id"):
        raise ValueError("Missing source identifier")
    return str(raw["id"])


def _lines(fields):
    return "\n".join(f"{k}: {v}" for k, v in fields.items() if v)


class Feed:
    def __init__(self, cfg, source, note, previous=None, *, reading=nullcontext):
        self.reading = reading
        if source == "jira":
            # Applies to inherited epic/parent lookups as well as the final JQL.
            cfg = dict(cfg, jira=dict(cfg["jira"], _require_complete_keys=True))
        self.incremental = False
        self.unsupported = set()
        self.previous = previous
        self.reused = {}
        self.limitations = []
        self.cfg, self.source, self.note = cfg, source, note
        self.block = cfg[source]
        self.base = self.block["base_url"].rstrip("/")
        site = urlsplit(self.base)
        if (site.scheme not in ("http", "https") or not site.hostname or site.username
                or site.query or site.fragment or not self.block["email"] or not self.block["api_token"]):
            raise ValueError("Check source settings")
        self.streams = {w["abbrev"]: w for w in cfg.get("workstreams") or []}
        self.products = {p["abbrev"]: p for p in cfg.get("products") or []}
        self.members = {}
        self.roots = {}
        self.logs = []
        self.seen = {}
        self.issue_ids = set()
        self.issue_keys = set()
        if source == "jira":
            self.limitations.append("History covers configured evidence fields only.")
            self.plan = projects(cfg)
        else:
            self.limitations.append("Direct comments only. Blog posts require a space scope.")
            self.wiki = (confluence_v2.Reader(self.block, ancestor_titles=confluence_v2.needs_titles(cfg))
                         if confluence_v2.cloud(self.block) else None)
            # Native space listings cannot express owner-supplied CQL restrictions.
            self.custom_space = any(queries.source(cfg, key) != "built-in"
                                    for key in ("confluence.space", "confluence.types"))
            if any(w.get("confluence_cql") for w in self.streams.values()):
                self.limitations.append("Custom CQL does not establish workstream membership.")
            self.plan = self._wiki_plan()
        if not self.plan:
            raise ValueError("No configured scope")
        self.signature = knowledge.digest([self.plan, self.logs])

    def _record(self, kind, key, raw, title, url, metadata, scopes, structure, text):
        metadata.setdefault("body_empty", not text.strip())
        metadata.update(instance=self.base, revision=metadata.get("revision") or metadata.get("updated_at"),
                        content_digest=knowledge.digest(jira_time.semantic(raw) if kind == "event" else raw))
        return dict(source=self.source, instance=self.base, kind=kind, key=key, raw=raw,
                    title=title, url=url, metadata=metadata, scopes=scopes, structure=structure,
                    text=text.strip(), retrieved=knowledge.now(),
                    reused=self.reused.get((kind, key)))

    def _scope(self, product="", stream=""):
        if stream:
            ws = self.streams[stream]
            return (workstreams.project_of(self.cfg, ws) or "", ws.get("product") or "", stream)
        project = self.products[product].get("project") if product else None
        return (project or "", product, "")

    def _memberships(self, project):
        if project not in self.members:
            self.members[project] = {}
            for code, ws in self.streams.items():
                if workstreams.project_of(self.cfg, ws) != project:
                    continue
                self.note(f"Checking membership in {code}")
                local = {k: v for k, v in ws.items() if not k.startswith("_resolved_")}
                # Building the query can read parent and epic keys too.
                with self.reading("jira_membership"):
                    if workstreams.uses_component_scope(self.cfg, local):
                        jql = workstreams.membership_jql(self.cfg, local, "everything")
                    else:
                        jql = local.get("jira_jql") or local.get("lint_jql")
                    if jql:
                        keys = sources.fetch_jira_keys(self.block, jql)
                        self.members[project][code] = set(keys)
        return self.members[project]

    def _issues(self, project, token):
        # Visibility must be rescanned, even when no issue has been edited.
        fields = discovery_jira_inventory.FIELDS + ["description"]
        clause = f"project = {queries.quote(project)}"
        try:
            with self.reading("jira_search"):
                rows, following = discovery_jira_checkpoint.issue_page(
                    self.block, clause + " ORDER BY key ASC",
                    ["key"] if self.incremental else discovery_jira_inventory.FIELDS if self.previous else fields,
                    token, jira_refresh.BATCH if self.incremental else PAGE)
        except ValueError as exc:
            raise Fault("pagination", "Jira inventory") from exc
        for row in rows:
            key = row["key"].casefold()
            uid = str(row.get("id") or key)
            if not key or key in self.issue_keys or uid in self.issue_ids:
                raise Fault("pagination", "Jira identity")
            self.issue_keys.add(key)
            self.issue_ids.add(uid)
        if self.incremental or not self.previous:
            return rows, following
        hydrated = {}
        changed = []
        for row in rows:
            key = row["key"]
            old = self.previous("issue", str(row.get("id") or key))
            stamp = row["fields"].get("updated")
            if "description" in row["fields"]:
                hydrated[key] = row
            elif (old and old["key"] == key and isinstance(stamp, str) and stamp.strip()
                  and stamp == old["fields"].get("updated") and "description" in old["fields"]):
                hydrated[key] = dict(row, fields=dict(row["fields"], description=old["fields"]["description"]))
                self.reused[("issue", str(row.get("id") or key))] = "description by updated timestamp"
            else:
                changed.append(queries.quote(key))
        if changed:
            jql = clause + " AND key IN (" + ", ".join(changed) + ")"
            with self.reading("jira_details"):
                result = sources.search_issues(self.block, jql, fields=fields, max_items=0, with_metadata=True)
            if not result["complete"]:
                raise ValueError("Incomplete issue refresh")
            expected = {r["key"]: r.get("id") for r in rows if r["key"] not in hydrated}
            for r in result["issues"]:
                if r["key"] not in expected or r.get("id") != expected.pop(r["key"]):
                    raise Fault("pagination", "Jira details")
                hydrated[r["key"]] = r
            if expected:
                raise Fault("pagination", "Jira details")
        return [hydrated[row["key"]] for row in rows], following

    def _issue(self, raw, project, children=None):
        key = raw["key"]
        fields = raw["fields"]
        actual = (fields.get("project") or {}).get("key") or key.rsplit("-", 1)[0]
        if actual.casefold() != project.casefold():
            raise ValueError("Unexpected project")
        scopes = [(project, "", "")]
        for code, keys in self._memberships(project).items():
            if key in keys:
                scopes.append(self._scope(stream=code))
        meta = discovery_records.jira_issue(raw, project)
        meta.update(labels=meta["labels_direct"], links=fields.get("issuelinks") or [])
        url = self.base + "/browse/" + quote(key, safe="")
        title = key + " " + meta["summary"]
        body = _lines({"Summary": meta["summary"], "Description": discovery_fts._plain(fields.get("description")),
                       "Status": meta["status"], "Type": meta["issue_type"], "Parent": meta["parent_key"],
                       "Labels": " ".join(meta["labels"]), "Components": " ".join(
                           c["name"] for c in meta["components_direct"])})
        yield self._record("issue", meta["source_id"], raw, title, url, meta, scopes, fields, body)
        for kind in ("comment", "event"):
            self.note(f"Reading {project} {kind} records")
            rows = (children or {}).get(kind)
            route = "individual" if rows is None else children.get("history_route", "expanded")
            if kind == "event" and rows and any(jira_time.normalized(r.get("created")) is None for r in rows):
                self.note("Checking uncertain history dates against the individual Jira history")
                route = "individual after " + route
                expected = {_id(r) for r in rows}
                rows = list(_jira_children(self.block, key, kind, self.reading))
                if {_id(r) for r in rows} != expected:
                    raise Fault("pagination", "Jira history fallback disagreed")
            if rows is None:
                rows = _jira_children(self.block, key, kind, self.reading)
            for item in rows:
                cid = _id(item)
                data = dict(project=project, parent=key, source_id=cid, created_at=item.get("created"),
                            updated_at=item.get("updated"))
                if kind == "comment":
                    text = discovery_fts._plain(item.get("body"))
                    link = url + "?focusedCommentId=" + quote(cid, safe="")
                    structure = item.get("body")
                else:
                    changes = [c for c in item["items"]
                               if c["field"].casefold() in discovery_jira_history.INTEREST]
                    if not changes:
                        yield None
                        continue
                    item = dict(id=cid, created=item.get("created"), items=changes)
                    stamp = jira_time.normalized(item["created"])
                    data.update(event_at=stamp, created_at=stamp, historical=True,
                                updated_at=jira_time.normalized(data["updated_at"]))
                    text = "\n".join("{}: {} -> {}".format(c["field"], c.get("fromString") or "?",
                                                           c.get("toString") or "?") for c in changes)
                    structure, link = changes, url
                record = self._record(kind, meta["source_id"] + "/" + cid, item, f"{key} {kind} {cid}", link,
                                      data, scopes, structure, text)
                if kind == "event":
                    record["history_route"] = route
                yield record

    def _wiki_plan(self):
        plan = []
        explicit = self.block.get("scopes") is not None
        for number, scope in enumerate(discovery_inventory._scopes(self.cfg), 1):
            try:
                with self.reading("confluence_root"):
                    resolved = discovery_inventory._resolve(self.cfg, scope)
            except ValueError as exc:
                raise Fault("scope", f"Confluence root {number}") from exc
            if isinstance(resolved, tuple):
                scope, root = resolved
                if _id(root) != scope["root_id"] or root.get("status", "current") != "current":
                    raise ValueError("Wrong root")
                if (not (root.get("space") or {}).get("key")
                        or root.get("type", "page") not in ("page", "folder")
                        or (scope.get("root_title") and not explicit and root.get("title") != scope["root_title"])):
                    raise Fault("scope", f"Confluence root {number}")
                self.roots[_id(root)] = root
                scope = dict(scope, root_type=root.get("type") or "page")
            plan.append(scope)
        if not explicit:
            self._verify_parents(plan)
        from core import health
        for number, row in enumerate(plan, 1):
            if row.get("root_title") and not health.same_binding(
                    self.cfg, ["tree", row["space"], row["root_title"]], row["root_id"]):
                raise Fault("scope", f"Confluence root {number} changed identity")
        for number, reg in enumerate(registers.settings(self.cfg), 1):
            if explicit and reg.get("page_id") and not (reg.get("under_id") or reg.get("under")):
                # Membership only. The independent inventory must itself prove
                # current identity, space and ancestry. Never add a register root.
                self.logs.append((str(reg["page_id"]), reg))
                continue
            with self.reading("confluence_register"):
                root = registers.resolve_root(self.cfg, reg)
                if not root:
                    raise Fault("scope", f"Confluence register {number}")
            pid = str(root["page_id"])
            self.logs.append((pid, reg))
            if not explicit and not any(s.get("root_id") == pid or (
                    s["type"] == "space" and s["space"] == root["space"]) for s in plan):
                plan.append(dict(type="page_tree", space=root["space"], root_id=pid,
                                 root_type=root.get("type") or "page", depth=reg["depth"]))
        if explicit:
            from core import confluence_tree as tree
            if tree.has_team_page(self.cfg):
                for rows, locate in ((self.products, tree.locate_product), (self.streams, tree.locate_workstream)):
                    for row in rows.values():
                        with self.reading("confluence_membership"):
                            if row.get("confluence_page_id") and locate(self.cfg, row)["missing"]:
                                raise Fault("scope", "Confluence membership")
        return plan

    def _verify_parents(self, plan):
        """Independent spaces are intentional. Same-space children must prove lineage."""
        from core import confluence_tree as tree
        team = plan[0] if tree.has_team_page(self.cfg) else {}
        products = {}
        for entries in (self.products, self.streams):
            for code, entry in entries.items():
                pid, title = entry.get("confluence_page_id"), entry.get("confluence_page")
                if not (pid or title):
                    continue
                space = entry.get("confluence_space") or self.block.get("space")
                matches = [row for row in plan if (not space or row["space"] == space)
                           and (row.get("root_id") == str(pid) if pid else row.get("root_title") == title)]
                if len(matches) != 1:
                    raise Fault("scope", "Confluence hierarchy")
                row, = matches
                ancestors = {str(a["id"]) for a in self.roots[row["root_id"]].get("ancestors", [])}
                for parent in (team, products.get(entry.get("product")) or {}):
                    if (parent and parent["space"] == row["space"]
                            and parent["root_id"] != row["root_id"] and parent["root_id"] not in ancestors):
                        raise Fault("scope", f"Confluence hierarchy at root {plan.index(row)+1}")
                if entries is self.products:
                    products[code] = row

    def _context(self, raw, meta):
        from core import confluence_tree
        path = meta["ancestor_ids"] + [_id(raw)]
        tree = meta.get("tree_root")
        scopes = []
        for kind, entries in (("product", self.products), ("stream", self.streams)):
            for code, entry in entries.items():
                root = entry.get("confluence_page_id")
                if not root and entry.get("confluence_page"):
                    root = next((s["root_id"] for s in self.plan if s.get("root_title") ==
                                 entry["confluence_page"] and s["space"] == meta["space"]), None)
                space = entry.get("confluence_space")
                if space and space != meta["space"]:
                    continue
                if entry.get("confluence_cql"):
                    continue
                labels = entry.get("confluence_labels") or []
                if isinstance(labels, str):
                    labels = [value.strip() for value in labels.split(",")]
                if labels and not set(labels).intersection(meta["labels"]):
                    continue
                if kind == "stream" and not labels and confluence_tree.shared_location(self.cfg, entry):
                    continue
                if root and (str(root) in path or str(root) == tree):
                    scopes.append(self._scope(**{kind: code}))
                elif not root and space and not entry.get("confluence_page") and not entry.get("confluence_cql"):
                    scopes.append(self._scope(**{kind: code}))
        matches = []
        for pid, reg in self.logs:
            if reg.get("space") and reg["space"] != meta["space"]:
                continue
            if (pid not in path and pid != tree) or (reg["depth"] == "children" and pid not in path[-2:]):
                continue
            matches.append({"name": reg["name"], "type": reg["type"], "root": pid})
            scopes.append(self._scope(reg.get("product") or "", reg.get("workstream") or ""))
        meta["registers"] = matches
        return scopes

    def _document(self, raw, scope, recovered=False):
        pid = _id(raw)
        meta = discovery_records.confluence_page(raw)
        from core import confluence_tree as tree
        if tree.skipped(self.cfg, raw.get("title"), pid,
                        [a.get("title") for a in raw.get("ancestors", [])], meta["ancestor_ids"]):
            yield None
            return
        if (raw.get("status", "current") != "current" or
                not meta["space"] or (scope.get("space") and meta["space"] != scope["space"])):
            yield None
            return
        root = scope.get("root_id")
        if root and pid != root and root not in meta["ancestor_ids"] and not recovered:
            yield None
            return
        if scope.get("depth") == "children" and pid != root and meta["ancestor_ids"][-1:] != [root]:
            yield None
            return
        labels = ((raw.get("metadata") or {}).get("labels") or {}).get("results") or []
        meta["labels"] = [label["name"] for label in labels]
        if recovered:
            meta["recovered_v2"] = True
            meta["tree_root"] = root
        scopes = self._context(raw, meta)
        title = meta["title"]
        fmt, blocks, text = _blocks(raw)
        wanted = ["Status", "Authority", "Effective", "Effective date", "Supersedes", "Superseded by"]
        for rid, reg in self.logs:
            if any(m["root"] == rid for m in meta["registers"]):
                wanted.extend(registers._entry_fields(reg))
        props = registers.properties(((raw.get("body") or {}).get("storage") or {}).get("value"), wanted)
        meta.update(properties=props, revision=(raw.get("version") or {}).get("number"),
                    body_format=fmt, status=raw.get("status"), parent=next(iter(meta["ancestor_ids"][-1:]), None))
        meta["body_empty"] = not text.strip()
        text = "\n".join([text, _lines(props), " ".join(meta["labels"])])
        url = self.base + "/pages/viewpage.action?pageId=" + quote(pid, safe="")
        yield self._record(raw.get("type") or "page", pid, raw, title, url, meta, scopes, blocks, text)
        for item in _wiki_comments(self.cfg, pid, self.reading, wiki=self.wiki, kind=raw.get("type", "page")):
            if item.get("status", "current") != "current":
                yield None
                continue
            cid = _id(item)
            fmt, blocks, text = _blocks(item)
            version = item.get("version") or {}
            data = dict(parent=pid, source_id=cid, space=meta["space"], revision=version.get("number"),
                        created_at=(item.get("history") or {}).get("createdDate"),
                        updated_at=version.get("when"), body_format=fmt)
            yield self._record("comment", pid + "/" + cid, item, f"Page {pid} comment {cid}",
                               url + "&focusedCommentId=" + quote(cid, safe=""), data, scopes, blocks, text)

    def _recover_page(self, row, scope):
        """A scoped inventory observation is required before trying the v2 page API."""
        with self.reading("confluence_page_v2"):
            raw, status = discovery_confluence_index._published_v2_fallback(self.cfg, _id(row))
        if status == "draft":
            return None
        root = scope.get("root_id")
        space = row.get("space") or (self.roots.get(root) or {}).get("space") or {}
        if not space.get("key") or (scope.get("space") and scope["space"] != space["key"]):
            raise ValueError("Unverified inventory space")
        if raw.get("spaceId") and space.get("id") and str(raw["spaceId"]) != str(space["id"]):
            raise ValueError("Page moved between spaces")
        ancestors = row.get("ancestors") or []
        parent = row.get("parentId") or (ancestors[-1]["id"] if ancestors else None)
        if parent and raw.get("parentId") and str(parent) != str(raw["parentId"]):
            raise ValueError("Page moved between parents")
        if root and ancestors and root not in {str(a["id"]) for a in ancestors}:
            raise ValueError("Page outside tree")
        if not ancestors and (parent or raw.get("parentId")):
            ancestors = [{"id": str(parent or raw["parentId"])}]
        return dict(raw, space=space, ancestors=ancestors)

    def _wiki_page(self, scope, token):
        root = scope.get("root_id")
        if root:
            with self.reading("confluence_descendants"):
                rows, following = sources.list_confluence_page_descendants(
                    self.cfg, root, cursor=token, limit=PAGE, content_type=scope["root_type"])
            if following and not rows:
                raise ValueError("Empty tree continuation")
            if token is None:
                rows = [self.roots.get(root) or {"id": root, "type": scope["root_type"]}] + rows
        elif self.wiki and not self.custom_space and not isinstance(token, int):
            # A numeric offset belongs to an in-progress CQL scan. Finish that
            # scope in its original order, then use v2 cursors for new scopes.
            with self.reading("confluence_space"):
                rows, following = self.wiki.inventory(scope["space"], token, PAGE)
        else:
            with self.reading("confluence_space"):
                rows, more = sources.list_confluence_inventory(
                    self.cfg, scope["space"], start=token or 0, limit=PAGE, content_types=["page", "blogpost"])
            following = (token or 0) + len(rows) if more else None
        if following is not None and (not rows or following == token):
            raise ValueError("Confluence pagination stalled")
        records = []
        for row in rows:
            if (row.get("type") not in ("page", "blogpost") or (root and row["type"] == "blogpost")
                    or row.get("status", "current") != "current"):
                records.append(None)
                continue
            pid = _id(row)
            if scope.get("depth") == "children" and pid != root and row.get("parentId") and str(row["parentId"]) != root:
                records.append(None)
                continue
            self.note(f"Reading {scope.get('space') or 'page tree'} documents and comments")
            if pid not in self.seen:
                raw = self.roots.get(pid)
                version = (row.get("version") or {}).get("number")
                prior = None
                if (not raw and self.previous and type(version) is int and version > 0
                        and not root and "body" not in row and (self.wiki or (row.get("space") or {}).get("key"))):
                    old = self.previous(row["type"], pid)
                    if (old and version == (old.get("version") or {}).get("number")
                            and _blocks(old)[0] == "storage"):
                        # Rendered macros and permissions can change without a page edit.
                        prior = old
                        if not self.wiki:
                            raw = dict(row, body={"storage": old["body"]["storage"]})
                if not raw:
                    with self.reading("confluence_page"):
                        raw = (self.wiki.content(pid, row["type"], inventory=True, prior=prior) if self.wiki
                               else sources.fetch_confluence_page(self.cfg, pid))
                recovered = not self.wiki and raw is None and row["type"] == "page"
                if recovered:
                    raw = self._recover_page(row, scope)
                if raw is None and row["type"] == "page":
                    records.append(None)
                    continue
                if not raw or _id(raw) != pid or raw.get("type") != row["type"]:
                    raise ValueError("Cannot verify page")
                if prior and version == (raw.get("version") or {}).get("number"):
                    self.reused[(row["type"], pid)] = "storage by page version"
                if self.wiki:
                    ancestors = [a["id"] for a in raw["ancestors"]]
                    if (raw["space"]["key"] != scope["space"]
                            or (root and pid != root and root not in ancestors)
                            or (row.get("parentId") and ancestors[-1:] != [str(row["parentId"])])):
                        raise Fault("scope")
                items = list(self._document(raw, scope, recovered))
                if not items[0]:
                    records.append(None)
                    continue
                self.seen[pid] = items
            records.extend(self.seen[pid])
        return records, following

    def page(self, cursor):
        index, token = cursor or (0, None)
        scope = self.plan[index]
        if self.source == "jira":
            self.note(f"Reading Jira project {scope}")
            rows, following = self._issues(scope, token)
            if self.incremental:
                self.note("Verifying current Jira issues, comments and history in batches")
                with self.reading("jira_batch"):
                    batch = jira_refresh.bulk(self.block, rows, unsupported=self.unsupported, note=self.note)
                records = [record for row, children in batch for record in self._issue(row, scope, children)]
            else:
                records = [record for row in rows for record in self._issue(row, scope)]
        else:
            records, following = self._wiki_page(scope, token)
        next_page = ([index, following] if following is not None else
                     [index+1, None] if index+1 < len(self.plan) else None)
        return [item for item in records if item], next_page, records.count(None)
