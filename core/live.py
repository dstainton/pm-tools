"""Immediate, private source extracts. No cached authority or inferred scope."""
import re
from urllib.parse import urlsplit, parse_qs

from core import file_sources, http, jira_refresh, knowledge, knowledge_sources, live_checks, queries, sources, workstreams
from core.diagnostics import Fault, InputError, classify


def link(cfg, value):
    url = urlsplit(value)
    if url.scheme != "https" or url.username is not None or url.password is not None or not url.hostname:
        raise InputError("Use a full HTTPS resource link from your configured site.")
    site = "https://" + url.netloc.lower()
    jira = (cfg.get("jira") or {}).get("base_url", "").rstrip("/").lower()
    wiki = (cfg.get("confluence") or {}).get("base_url", "").rstrip("/").lower()
    if site == jira and url.path.startswith("/browse/"):
        key = url.path[8:].rstrip("/").upper()
        if jira_refresh.KEY.fullmatch(key):
            return "issue", key, None
    if site + "/wiki" == wiki:
        match = re.fullmatch(r"/wiki/spaces/([\w~-]+)/pages/([1-9]\d*)(?:/.*)?", url.path)
        if match:
            return "page", match[2], match[1]
        if url.path == "/wiki/pages/viewpage.action":
            values = parse_qs(url.query).get("pageId", [])
            if len(values) == 1 and re.fullmatch("[1-9][0-9]*", values[0]):
                return "page", values[0], None
    raise InputError("Use a Jira issue or Confluence page link on the configured site.")


def _jira(cfg, kind, value, seen, note, budget, failures, recovering):
    feed = knowledge_sources.Feed(cfg, "jira", note)
    projects = {p.upper(): p for p in feed.plan}
    keys = []
    if kind in ("product", "workstream"):
        selected = [w for w in feed.streams.values()
                    if (w["abbrev"] if kind == "workstream" else w.get("product")) == value]
        if not selected:
            raise InputError("No configured workstream defines this scope. Choose an issue instead.")
        feed.streams = {w["abbrev"]: w for w in selected}
        for ws in selected:
            project = workstreams.project_of(cfg, ws)
            members = feed._memberships(project)
            if ws["abbrev"] not in members:
                raise Fault("scope", "Workstream membership unavailable")
            keys.extend(sorted(members[ws["abbrev"]]))
    else:
        keys = [key.strip().upper() for key in (value if isinstance(value, list) else [value])]
    keys = list(dict.fromkeys(keys))
    if len(keys) > budget:
        raise InputError("Live read budget exceeded. Choose a smaller scope or run full sync.")
    def project_for(key):
        if not jira_refresh.KEY.fullmatch(key) or key.rsplit("-", 1)[0] not in projects:
            raise InputError("Choose an issue in an approved Jira project.")
        return projects[key.rsplit("-", 1)[0]]
    for key in keys:
        project_for(key)
    if kind == "epic":
        project = project_for(keys[0])
        seen[keys[0]] = []
        related = sources.fetch_jira_keys(feed.block, "project = " + queries.quote(project)
                                          + " AND parent = " + queries.quote(keys[0]))
        if any(project_for(key) != project for key in related):
            raise Fault("scope")
        keys += sorted(set(related) - set(keys))
        if len(keys) > budget:
            raise InputError("Live read budget exceeded. Choose a smaller scope.")
    # A project-scoped direct read makes no claim of workstream membership.
    if kind in ("issue", "epic"):
        feed.members = {p: {} for p in feed.plan}
    seen.update({key: [] for key in keys})
    failures.update(dict.fromkeys(keys, "unreached"))
    ids = set()
    for start in range(0, len(keys), jira_refresh.BATCH):
        portion = keys[start:start + jira_refresh.BATCH]
        failures.update(dict.fromkeys(portion, "batch" if len(portion) > 1 else "parent"))
        if len(portion) == 1:
            rows = [(jira_refresh.issue(feed.block, portion[0]), {})]
        else:
            rows = jira_refresh.bulk(feed.block, [{"key": key} for key in portion], by_key=True, recovering=recovering,
                                     unsupported=feed.unsupported, note=note)
        received = {row["key"] for row, _ in rows}
        for key in portion:
            failures[key] = "unreached" if key in received else "omitted"
        for row, children in rows:
            key = row["key"]
            failures[key] = "child"
            jira_refresh.check(row, key)
            if str(row["id"]) in ids:
                raise Fault("pagination")
            ids.add(str(row["id"]))
            try:
                seen[key] = [r for r in feed._issue(row, project_for(key), children) if r]
            except Exception as exc:
                if not recovering or classify(exc) not in ("denied", "missing", "record", "pagination"):
                    raise
                failures[key] = "denied" if classify(exc) == "denied" else "record"
        if not recovering and len(received) != len(portion):
            raise Fault("record", "Jira batch incomplete")


def _wiki(cfg, kind, value, seen, note, space):
    if kind != "register":
        if not re.fullmatch("[1-9][0-9]*", value):
            raise InputError("Use the numeric page ID or paste the full page link.")
        seen[value] = []
    feed = knowledge_sources.Feed(cfg, "confluence", note)
    depth = "descendants"
    if kind == "register":
        matches = [(pid, reg) for pid, reg in feed.logs if reg["name"].casefold() == value.casefold()]
        if len(matches) != 1:
            raise InputError("Choose one configured register by name.")
        value, reg = matches[0]
        depth, space = reg["depth"], reg.get("space")
    def read(pid):
        seen[pid] = []
        raw = feed.roots.get(pid) or sources.fetch_confluence_page(cfg, pid)
        if raw is None:
            raise Fault("missing")
        if (not raw or str(raw["id"]) != pid or raw.get("type") != "page"
                or raw.get("status", "current") != "current" or "ancestors" not in raw
                or (space and raw["space"]["key"] != space)):
            raise Fault("scope")
        ancestors = [str(a["id"]) for a in raw["ancestors"]]
        if pid != value and (value not in ancestors or depth == "children" and ancestors[-1:] != [value]):
            raise Fault("scope")
        for scope in feed.plan:
            if scope["space"] != raw["space"]["key"]:
                continue
            rows = list(feed._document(raw, scope))
            if rows and rows[0]:
                seen[pid] = [r for r in rows if r]
                return
        raise Fault("scope")
    read(value)
    if kind == "page":
        return
    cursor = None
    visited = set()
    while True:
        rows, cursor = sources.list_confluence_page_descendants(cfg, value, cursor=cursor, limit=100,
                                                               content_type="page")
        for row in rows:
            if row.get("type") != "page" or depth == "children" and str(row.get("parentId")) != value:
                continue
            pid = str(row["id"])
            if not pid.isdecimal() or pid in seen or len(seen) >= 1000:
                raise Fault("pagination")
            read(pid)
        if not cursor:
            break
        if not rows or cursor in visited:
            raise Fault("pagination")
        visited.add(cursor)


@http.bounded_reads
def read(db, cfg, kind, value, *, question=None, space=None, note=lambda message: None, root=None, pages=20, recovering=False):
    if not 1 <= pages <= 100:
        raise InputError("Choose 1 to 100 live batches.")
    cfg = knowledge._uncached(cfg)
    if kind == "url":
        kind, value, space = link(cfg, value)
    if kind == "tree" and value.startswith("https://"):
        target, value, space = link(cfg, value)
        if target != "page":
            raise InputError("Choose a Confluence page.")
    source = root if kind == "document" else "confluence" if kind in ("page", "tree", "register") else "jira"
    if source not in knowledge_sources.configured(cfg) or not knowledge._unchanged(cfg):
        raise InputError("Check the active settings and approved source before reading.")
    seen = {}
    before = live_checks.sequence(db)
    held = 0
    failures = {}
    error = None
    if live_checks.wait_until(db, cfg, source) or knowledge.recovery(knowledge._scan(db, cfg, source)) == "wait":
        raise InputError("Service wait in effect. See pm knowledge status for the retry time.")
    try:
        if source == "jira":
            _jira(cfg, kind, value, seen, note, pages * jira_refresh.BATCH, failures, recovering)
        elif source == "confluence":
            _wiki(cfg, kind, value, seen, note, space)
        else:
            seen[value.replace(chr(92), "/")] = []
            feed = file_sources.Feed(cfg, root, note, None, only=value)
            records, _, excluded = feed.page(None)
            if excluded or len(records) != 1:
                raise Fault("record")
            seen[records[0]["key"]] = records
    except (Exception, KeyboardInterrupt) as exc:
        error = exc
        raise
    finally:
        if seen or error and classify(error) in ("rate", "server"):
            direct = source != "jira" or kind == "issue" and len(seen) == 1
            held = live_checks.observe(db, cfg, source, seen, before=before, direct=direct,
                                       failures=failures, error=error, recovering=recovering)
    if recovering:
        return
    if not knowledge._unchanged(cfg):
        raise Fault("changed")
    items = [r for rows in seen.values() for r in rows]
    # Prioritize matching passages. Never infer a decision from a keyword.
    from core.answers import _terms
    words = set(_terms(question or ""))
    def score(r):
        return len(words.intersection(_terms(r["title"] + " " + r["text"])))
    matches = sorted((r for r in items if score(r)), key=score, reverse=True) if words else items
    extracts = [dict(title=r["title"], kind=r["kind"], url=r["url"], text=r["text"],
                     revision=r["metadata"].get("revision"), retrieved=r["retrieved"]) for r in matches]
    return dict(mode="targeted", source=source, indexed=False, checked=len(seen), records=len(items),
                results=extracts, question=question, held=held,
                message="Live extracts only. No source writes. Broader coverage unverified. "
                        + (f"{held} selected resources need verification. Conflicting copies withheld. "
                           "Open guided Doctor before reopening saved work. " if held else "")
                        + "A missing match does not establish absence.")
