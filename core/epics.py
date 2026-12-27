"""Epic facts for a workstream: parent walk, child counts, and the signal rule."""

import datetime as dt

from core import audience, blocked, queries, sources, workstreams, window as periods


def parent_map(cfg, items, epic_types, max_depth=3):
    """{key: parent_key} plus {key: raw fields} for fetched ancestors."""
    parents = {}
    fields_by_key = {}
    for item in items:
        key = item.get("key") or item.get("uid")
        if not key:
            continue
        parents[key] = item.get("parent")
        fields_by_key[key] = {
            "issuetype": item.get("issuetype"),
            "summary": item.get("summary"),
            "status": item.get("status"),
            "status_category": item.get("status_category"),
            "duedate": item.get("due"),
            "updated": item.get("updated"),
        }
    missing = sorted({parent for parent in parents.values() if parent and parent not in parents})
    depth = 0
    while missing and depth < max_depth:
        depth += 1
        raws = sources.fetch_issues_by_key(cfg.get("jira") or cfg, missing, [
            "summary", "status", "issuetype", "parent", "duedate", "updated", "labels"])
        missing = []
        for raw in raws:
            key = raw.get("key")
            f = raw.get("fields") or {}
            if (audience.restriction_flag(raw)
                    or audience.excluded(f, (cfg.get("jira") or {}).get("_report_opts") or {})):
                continue
            parent = (f.get("parent") or {}).get("key")
            parents[key] = parent
            status = f.get("status") or {}
            fields_by_key[key] = {
                "issuetype": (f.get("issuetype") or {}).get("name") or "",
                "summary": f.get("summary") or "",
                "status": status.get("name") or "",
                "status_category": (status.get("statusCategory") or {}).get("key") or "",
                "duedate": f.get("duedate") or "",
                "updated": f.get("updated") or "",
            }
            if parent and parent not in parents:
                missing.append(parent)
    return parents, fields_by_key


def epic_of(key, parents, types_by_key, epic_types):
    """Walk up until an issue whose type is in epic_types. None if none."""
    names = {str(t).lower() for t in epic_types}
    seen = set()
    current = key
    while current and current not in seen:
        seen.add(current)
        if str(types_by_key.get(current) or "").lower() in names:
            return current
        current = parents.get(current)
    return None


def planning_ancestry(cfg, candidates):
    """Use only confirmed types and same-project parent links in the selected scope."""
    from core import citations
    import requests

    projects = {workstreams.project_of(cfg, ws) for ws in cfg["_workstreams"]}
    jira = cfg["jira"]
    opts = jira.get("_report_opts") or {}
    nodes = {}
    unknown = "Epic unverified"

    def observe(issue):
        key = issue["key"]
        parent = issue.get("epic")
        node = None
        if (issue.get("issuetype") and (parent is None or isinstance(parent, str))
                and not audience.excluded(issue, opts)
                and (workstreams.is_epic(cfg, issue) or issue.get("_parent_known"))):
            node = (issue["issuetype"], parent)
        nodes[key] = node if nodes.get(key, node) == node else None

    for issue in candidates:
        observe(issue)
    for _ in range(3):
        missing = {node[1] for node in nodes.values() if node and isinstance(node[1], str) and node[1] and node[1] not in nodes
                   and not workstreams.is_epic(cfg, {"issuetype": node[0]})
                   and citations.is_issue_key(node[1])
                   and node[1].rsplit("-", 1)[0] in projects}
        if not missing:
            break
        fields = ["issuetype", "parent", "labels"]
        link = jira.get("epic_link_field")
        if link and link not in fields:
            fields.append(link)
        limits = set()
        try:
            check = dict(jira, _report_limits=limits, _readiness=True)
            check.pop("_fetch_cache", None)
            raw = sources.fetch_issues_by_key(check, sorted(missing), fields)
            if limits:
                break
            for row in sources.fetch_jira_detailed(check, None, raw_issues=raw):
                if row["key"] in missing:
                    observe(row)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
            break
        for key in missing:
            nodes.setdefault(key, None)
    parents = {k: v[1] for k, v in nodes.items() if v}
    types = {k: v[0] for k, v in nodes.items() if v}
    epic_types = workstreams.membership_settings(cfg)["epic_types"]

    def resolve(key):
        epic = epic_of(key, parents, types, epic_types)
        if epic:
            return epic
        seen = set()
        while key and key in parents and key not in seen:
            seen.add(key)
            key = parents[key]
        return unknown if key else "No Epic"

    return {item["key"]: resolve(item["key"]) for item in candidates}


def assign(items, parents, types_by_key, epic_types):
    """Set item['epic'] on every Jira item (None when not under an Epic)."""
    for item in items:
        if item.get("source") != "Jira":
            continue
        key = item.get("key") or item.get("uid")
        item["epic"] = epic_of(key, parents, types_by_key, epic_types)
    return items


def _child_row(raw):
    f = raw.get("fields") or {}
    status = f.get("status") or {}
    return {
        "key": raw.get("key"),
        "parent": (f.get("parent") or {}).get("key"),
        "issuetype": (f.get("issuetype") or {}).get("name") or "",
        "status": status.get("name") or "",
        "status_category": (status.get("statusCategory") or {}).get("key") or "",
        **audience.restriction_flag(raw, f),
        "labels": list(f.get("labels") or []),
    }


def child_counts(cfg, epic_keys, blocked_cfg):
    """Direct children only. {epic_key: {total, done, in_progress, blocked}}."""
    counts = {key: {"total": 0, "done": 0, "in_progress": 0, "blocked": 0}
              for key in epic_keys}
    keys = [key for key in epic_keys if key]
    jira = cfg.get("jira") or cfg
    for start in range(0, len(keys), 100):
        chunk = keys[start:start + 100]
        jql = queries.render(cfg, "epics.children", keys=chunk)
        for raw in sources.search_issues(
                jira, jql, fields=["status", "issuetype", "parent", "labels"],
                max_items=0):
            row = _child_row(raw)
            if audience.excluded(row, jira.get("_report_opts") or {}):
                continue
            if "_partner_stream" in cfg and not audience.partner_visible_epic(
                    row, cfg["_partner_stream"], audience.settings(cfg)["partner"]):
                continue
            if str(row["issuetype"]).lower() == "sub-task":
                continue
            parent = row["parent"]
            if parent not in counts:
                continue
            bucket = counts[parent]
            bucket["total"] += 1
            if row["status_category"] == "done":
                bucket["done"] += 1
            elif row["status_category"] == "indeterminate":
                bucket["in_progress"] += 1
            if blocked.is_blocked(row, blocked_cfg):
                bucket["blocked"] += 1
    return counts


def signal(epic, counts, window_start, today, at_risk_due_days, updated_in_window):
    """(word, reason). First match wins: Done, At risk, No movement, Not started, On track."""
    category = (epic.get("status_category") or "").lower()
    due = epic.get("due") or ""
    due_date = None
    if due:
        try:
            due_date = dt.date.fromisoformat(str(due)[:10])
        except ValueError:
            due_date = None
    total = counts.get("total") or 0
    done = counts.get("done") or 0
    in_progress = counts.get("in_progress") or 0
    blocked_n = counts.get("blocked") or 0
    if category == "done":
        return "Done", "status category is done"
    reasons = []
    if blocked_n:
        reasons.append(f"{blocked_n} blocked")
    if due_date and due_date < today:
        reasons.append("due date has passed")
    if due_date and today <= due_date <= today + dt.timedelta(days=int(at_risk_due_days or 14)):
        if total and done * 2 < total:
            reasons.append("under half done within the due window")
    if reasons:
        return "At risk", "; ".join(reasons)
    if not updated_in_window:
        return "No movement", "nothing updated in the window"
    if in_progress == 0 and done == 0 and category == "new":
        return "Not started", "no child has started"
    return "On track", "work is moving"


def _parse_day(value):
    return periods.parse_date(value)


def build(cfg, ws, items, window, prev_changes):
    """Epic dicts for this workstream, At risk first, then by key."""
    epic_types = workstreams.membership_settings(cfg)["epic_types"]
    jira_items = [it for it in items if it.get("source") == "Jira"]
    parents, fields_by_key = parent_map(cfg, jira_items, epic_types)
    types = {key: (fields.get("issuetype") or "") for key, fields in fields_by_key.items()}
    assign(jira_items, parents, types, epic_types)

    owned = set(workstreams.get_epic_keys(cfg, ws) or [])
    keys = set()
    for item in jira_items:
        if item.get("epic"):
            keys.add(item["epic"])
        if str(item.get("issuetype") or "").lower() in {t.lower() for t in epic_types}:
            keys.add(item.get("key"))
    explicit = (window or {}).get("explicit")
    window_start = (window or {}).get("start")
    if window_start and owned:
        base = workstreams.membership_jql(cfg, ws, "epics")
        if base:
            jql = queries.render(cfg, "epics.resolved", base=base, since=window_start.isoformat())
            if periods.bounded(window):
                jql = f'({jql}) AND resolved < "{periods.after_end(window)}"'
            jira = cfg.get("jira") or cfg
            fields = ["summary", "status", "issuetype", "duedate", "updated"]
            if jira.get("_report_opts"):
                fields.append("labels")
            for raw in sources.search_issues(jira, jql, fields=fields, max_items=0):
                if (audience.restriction_flag(raw)
                        or audience.excluded(raw.get("fields") or {}, jira.get("_report_opts") or {})):
                    continue
                keys.add(raw.get("key"))
                if raw.get("key") not in fields_by_key:
                    f = raw.get("fields") or {}
                    status = f.get("status") or {}
                    fields_by_key[raw["key"]] = {
                        "issuetype": (f.get("issuetype") or {}).get("name") or "",
                        "summary": f.get("summary") or "",
                        "status": status.get("name") or "",
                        "status_category": (status.get("statusCategory") or {}).get("key") or "",
                        "duedate": f.get("duedate") or "",
                        "updated": f.get("updated") or "",
                    }

    count_cfg = dict(cfg, _partner_stream=ws) if cfg.get("_draft_audience") == "partner" else cfg
    counts = child_counts(count_cfg, sorted(k for k in keys if k), cfg)
    today = dt.date.today()
    days = ((cfg.get("audiences") or {}).get("leadership") or {}).get("at_risk_due_days", 14)
    changed_keys = {it.get("key") for it, _old in (prev_changes or ([], []))[1]} if False else set()
    _new, changed, _dropped = prev_changes or ([], [], [])
    changed_keys = {it.get("key") for it, _old in changed}
    new_keys = {it.get("key") for it in _new}

    rows = []
    for key in keys:
        if not key:
            continue
        facts = fields_by_key.get(key) or {}
        own = next((it for it in jira_items if it.get("key") == key), {})
        updates = [facts.get("updated")] + [item.get("updated") for item in jira_items if item.get("epic") == key]
        observed = any(day and window_start and day >= window_start
                       and (not periods.bounded(window) or day <= window["end"]) for day in map(_parse_day, updates))
        bucket = counts.get(key) or {"total": 0, "done": 0, "in_progress": 0, "blocked": 0}
        epic = {
            "key": key,
            "summary": facts.get("summary") or key,
            "status": facts.get("status") or "",
            "status_category": facts.get("status_category") or "",
            "due": facts.get("duedate") or "",
            "children_total": bucket["total"],
            "children_done": bucket["done"],
            "children_in_progress": bucket["in_progress"],
            "blocked": bucket["blocked"],
            "in_scope": key in owned,
            **audience.restriction_flag(own),
            "labels": list(own.get("labels") or []),
            "items": [it for it in jira_items if it.get("epic") == key],
            "moved": [it for it in jira_items if it.get("epic") == key and it.get("key") in changed_keys],
            "new": [it for it in jira_items if it.get("epic") == key and it.get("key") in new_keys],
            "pages": [],
        }
        word, reason = signal(
            epic, bucket, window_start, today, days,
            observed or bool(epic["moved"]))
        if explicit and word == "No movement":
            word, reason = "Movement unverified", "Latest updates cannot establish earlier activity"
        epic["signal"] = word
        epic["signal_reason"] = reason
        rows.append(epic)

    order = {"At risk": 0, "Done": 1, "No movement": 2, "Not started": 3, "On track": 4}
    rows.sort(key=lambda row: (order.get(row["signal"], 9), row["key"] or ""))
    loose = [it for it in jira_items if not it.get("epic")
             and str(it.get("issuetype") or "").lower() not in {t.lower() for t in epic_types}]
    if loose:
        rows.append({"key": None, "summary": "No confirmed Epic", "items": loose,
                     "moved": [], "pages": [], "in_scope": True, "signal": ""})
    return rows
