"""What changed since you last caught up.

Facts only. The model is not asked to narrate this. A plain run remembers
the day in a local file. `--since` and `--sprint` are a read and do not
move that memory.

The first run uses `comments.report_days` and does not treat the open
sprint, or the whole backlog, as new.
"""

from core import artifacts, locations, next_steps
from core import resources
from core.diagnostics import explain
import datetime as dt
import hashlib
import json
import sys

from core import comments, metrics, output, page_summaries, pages, paths, progress
from core import registers, report_render, render as markdown, sources, state, terminal, window as periods, workstreams


_RECORD_TYPES = ("decision", "risk", "adr")
_PAGE_KINDS = ("requirement", "decision", "adr")


def _date(value):
    return periods.parse_date(value)


def _link(label, url):
    label = (label or "item").replace("[", "(").replace("]", ")")
    if url and label:
        return f"[{label}]({url})"
    return label


def _issue_line(issue):
    key = issue.get("key") or ""
    summary = issue.get("summary") or ""
    shown = markdown.markdown_link(key, issue.get("url"))
    if summary:
        return f"{shown} {summary}".rstrip()
    return shown or key


def _prefix(item):
    if item.get("workstream"):
        return f"{item['workstream']}: "
    return ""


def commitment_changes(issues, sprint, start, end, open_keys):
    """Created, pulled, and left. Issues already in the sprint stay out.

    An issue created inside the window and still in the sprint counts as
    created even when Jira recorded no sprint-field row for it. An older
    issue is created only when the changelog shows the sprint being added.
    """
    start = _date(start)
    end = _date(end)
    found = metrics.sprint_window_changes(issues, sprint, start, end)
    by_key = {issue.get("key"): issue for issue in issues or [] if issue.get("key")}
    created_keys = list(found["created"])
    known = set(created_keys) | set(found["pulled"]) | set(found["left"])
    for key in open_keys or []:
        if key in known:
            continue
        issue = by_key.get(key)
        if not issue:
            continue
        born = _date(issue.get("created"))
        if born and start and born >= start and (not end or born <= end):
            created_keys.append(key)
            known.add(key)

    def rows(keys):
        out = []
        seen = set()
        for key in keys:
            if not key or key in seen:
                continue
            seen.add(key)
            issue = by_key.get(key) or {"key": key}
            out.append(issue)
        return out

    return {
        "created": rows(created_keys),
        "pulled": rows(found["pulled"]),
        "left": rows(found["left"]),
    }


def classify_record(entry):
    """`waiting`, `record`, or None.

    A reword, with the same status as last time, is neither. A decision
    with no readable status is a record line, not something waiting.
    """
    kind = (entry.get("type") or "").lower()
    if kind not in _RECORD_TYPES:
        return None
    if entry.get("change") == "removed":
        return "record"
    new = entry.get("change") == "new" or bool(entry.get("is_new"))
    status = (entry.get("status") or "").strip()
    was = (entry.get("status_was") or "").strip()
    status_changed = bool(was) and was.lower() != status.lower()
    became_high = bool(entry.get("high")) and entry.get("was_high") is False
    if not new and not status_changed and not became_high:
        return None
    if kind == "risk":
        if (entry.get("high") and (new or entry.get("was_high") is False)
                and registers.disposition(kind, status) == "outstanding"):
            return "waiting"
        if new or status_changed:
            return "record"
        return None
    if kind == "decision":
        if (new or status_changed) and registers.disposition(kind, status) == "outstanding":
            return "waiting"
        if new or status_changed:
            return "record"
        return None
    if new or status_changed:
        return "record"
    return None


def record_sentence(entry, bucket):
    """One line. The caller adds the workstream prefix."""
    title = _link(entry.get("title") or entry.get("key") or "entry", entry.get("url"))
    kind = (entry.get("type") or "record").lower()
    summary = f" {entry['summary']}" if entry.get("summary") else ""
    if entry.get("change") == "removed":
        return f"Previously listed {kind} unavailable. Status unknown."
    status = (entry.get("status") or "").strip()
    was = (entry.get("status_was") or "").strip()
    if bucket == "waiting" and kind == "risk":
        if entry.get("was_high") is False and not (entry.get("change") == "new" or entry.get("is_new")):
            return f"Risk: {title}. {status}. High. Was not high.{summary}"
        return f"Risk: {title}. {status}. High.{summary}"
    if bucket == "waiting":
        state = status or "Open"
        return f"Decision: {title}. {state}.{summary}"
    new = entry.get("change") == "new" or bool(entry.get("is_new"))
    kind = "architecture decision" if kind == "adr" else kind
    name = f"New {kind}" if new else kind.capitalize()
    if not status:
        state = "Status not recorded"
    elif was and was.lower() != status.lower():
        state = f"Was {was}, now {status}"
    else:
        state = status
    return f"{name}: {title}. {state}.{summary}"


def _page_kind(page):
    labels = [str(label).lower() for label in (page.get("labels") or [])]
    for name in ("decision", "risk", "adr", "requirement"):
        if name in labels:
            return name
    cached = (page.get("_summary_kind") or "").lower()
    if cached in ("decision", "risk", "adr", "requirement"):
        return cached
    kind = (page.get("kind") or "").lower()
    if kind in ("decision", "risk", "adr", "requirement"):
        return kind
    return ""


def _cached_summary(cfg, page):
    """A sentence already stored by `pm report` or `pm warm`. No model call."""
    if not page.get("page_id"):
        return
    stored = page_summaries.load(cfg, page)
    if not stored:
        return
    page["summary"] = stored.get("summary") or page.get("summary") or ""
    page["_summary_kind"] = stored.get("kind") or ""


def _no_estimate(issue, known):
    if not known:
        return False
    points = issue.get("story_points")
    if isinstance(points, bool) or not isinstance(points, (int, float)):
        return True
    return points <= 0


def _created_clause(start, end=None):
    clause = f'created >= "{_date(start).isoformat()}"'
    if end:
        clause += f' AND created < "{end + dt.timedelta(days=1)}"'
    return clause


def _updated_clause(start):
    return f'updated >= "{_date(start).isoformat()}"'


def _scope(cfg, ws, name, start, **overrides):
    clause = overrides.pop("when", "updated")
    end = overrides.pop("end", None)
    extra = _created_clause(start, end) if clause == "created" else _updated_clause(start)
    options = dict(overrides)
    options["extra_jql"] = extra
    query = workstreams.scope_jql(cfg, ws, name, overrides=options)
    if query and end and not workstreams.uses_component_scope(cfg, ws):
        query = f"({query}) AND {extra}"
    return query


def _stamp(issue, ws):
    issue = dict(issue)
    issue["workstream"] = ws.get("abbrev") or ""
    return issue


def _sprint_for(cfg, project, window):
    wanted = window.get("sprint_id")
    states = ("active", "closed", "future") if wanted else ("active",)
    found = sources.fetch_sprints(cfg.get("jira") or {}, project, states=states)
    if wanted:
        for sprint in found:
            if str(sprint.get("id")) == str(wanted):
                return sprint
        return None
    return found[0] if found else None


def _take_record(entry, ws_name, prev_high, high_out, status_out, waiting, records, pages, seen):
    page_id = str(entry.get("page_id") or "")
    if page_id and page_id in prev_high:
        entry["was_high"] = bool(prev_high[page_id])
    else:
        entry["was_high"] = None
    if page_id:
        high_out[page_id] = bool(entry.get("high"))
        if entry.get("status"):
            status_out[page_id] = entry.get("status")
    bucket = classify_record(entry)
    marker = page_id or entry.get("url") or entry.get("title")
    if bucket == "waiting":
        waiting.append({"workstream": ws_name, "text": record_sentence(entry, "waiting"), "id": marker})
        seen.add(marker)
        return
    if bucket == "record":
        records.append({"workstream": ws_name, "text": record_sentence(entry, "record"), "id": marker})
        seen.add(marker)
        return
    kind = (entry.get("type") or "").lower()
    if kind in _PAGE_KINDS and entry.get("change") in ("new", "changed"):
        title = _link(entry.get("title") or "page", entry.get("url"))
        word = "New" if entry.get("change") == "new" or entry.get("is_new") else "Changed"
        summary = f" {entry['summary']}" if entry.get("summary") else ""
        pages.append({
            "workstream": ws_name,
            "text": f"{word} {kind}: {title}.{summary}",
            "id": marker,
        })
        seen.add(marker)


def gather(cfg, window, previous):
    """The catch-up. Network happens only after a progress line."""
    start = _date(window.get("start"))
    end = _date(window.get("end")) or dt.date.today()
    explicit = bool(window.get("explicit"))
    through = end if explicit else None
    previous = {} if explicit else previous or {}
    streams = list(cfg.get("_workstreams") or [])
    limits = set()
    cfg = dict(cfg, jira=dict(cfg.get("jira") or {}, _report_limits=limits))
    jira = cfg["jira"]
    estimates_known = bool(jira.get("story_points_field"))
    prev_goals = previous.get("_sprint_goals") or {}
    prev_high = previous.get("_high") or {}
    if not isinstance(prev_high, dict):
        prev_high = {}
    goals = dict(prev_goals) if isinstance(prev_goals, dict) else {}
    high_out = dict(prev_high)
    status_out = dict(previous.get("_page_status") or {})
    sprint_keys = dict(previous.get("_sprint_keys") or {})
    if not isinstance(sprint_keys, dict):
        sprint_keys = {}
    epic_keys = set(previous.get("_epics") or [])

    created, pulled, left = [], [], []
    goal_changes = []
    epics, demand = [], []
    others = no_epic = no_estimate = 0
    claimed = set()
    projects = []

    total = len(streams)
    for index, ws in enumerate(streams, 1):
        target = "selected Sprint" if window.get("sprint_id") else "open sprint"
        name = progress.numbered(index, total, f"Reading the {target}: {ws.get('name') or ws.get('abbrev')}")
        progress.start(name)
        project = workstreams.project_of(cfg, ws)
        if project and project not in projects:
            projects.append(project)
        sprint = _sprint_for(cfg, project, window) if project else None
        history_jql = _scope(cfg, ws, "lint", start, status="any", when="updated")
        history = sources.fetch_jira_history(jira, history_jql) if history_jql else []
        progress.note(f"{len(history)} updated")
        if sprint:
            # Current membership alone cannot date a past Sprint addition.
            open_keys = []
            if not explicit:
                open_jql = workstreams.scope_jql(
                    cfg, ws, "lint", overrides={"status": "any", "sprint": "open"})
                open_keys = sources.fetch_jira_keys(jira, open_jql) if open_jql else []
                sprint_keys[ws.get("abbrev") or project or ""] = list(open_keys)
            goal = (sprint.get("goal") or "").strip()
            sid = str(sprint.get("id") or sprint.get("name") or "")
            if sid and sid in prev_goals and (prev_goals.get(sid) or "") != goal:
                goal_changes.append({
                    "workstream": ws.get("abbrev") or "",
                    "name": locations.sprint(cfg, sprint, markdown=True),
                    "goal": goal,
                })
            if sid:
                goals[sid] = goal
            grouped = commitment_changes(history, sprint, start, end, open_keys)
            for bucket, target in (
                    (grouped["created"], created),
                    (grouped["pulled"], pulled),
                    (grouped["left"], left)):
                target.extend(_stamp(issue, ws) for issue in bucket)
        elif window.get("sprint_id"):
            limits.add("Sprint membership")
            progress.note("Sprint unavailable")
        else:
            progress.note("no open sprint")

        progress.start(progress.numbered(
            index, total, f"Reading the backlog: {ws.get('name') or ws.get('abbrev')}"))
        created_jql = _scope(cfg, ws, "lint", start, status="any", when="created", end=through)
        fresh = sources.fetch_jira_detailed(jira, created_jql) if created_jql else []
        if explicit:
            if any(not _date(i.get("created")) for i in fresh):
                limits.add("undated Jira demand")
            fresh = [i for i in fresh if periods.contains(window, i.get("created"))]
        progress.note(f"{len(fresh)} new")
        backlog_jql = _scope(cfg, ws, "lint", start, status="open", sprint="none", when="created", end=through)
        future_jql = _scope(cfg, ws, "lint", start, status="open", sprint="future", when="created", end=through)
        backlog_keys = set(sources.fetch_jira_keys(jira, backlog_jql) if backlog_jql else [])
        future_keys = set(sources.fetch_jira_keys(jira, future_jql) if future_jql else [])
        for issue in fresh:
            claimed.add(issue.get("key"))
            if workstreams.is_epic(cfg, issue):
                epic_keys.add(issue.get("key"))
                epics.append(_stamp(issue, ws))
                continue
            if issue.get("key") not in backlog_keys and issue.get("key") not in future_keys:
                continue
            others += 1
            row = _stamp(issue, ws)
            row["future"] = issue.get("key") in future_keys
            missing_epic = not issue.get("epic")
            missing_points = _no_estimate(issue, estimates_known)
            row["missing_epic"] = missing_epic
            row["missing_points"] = missing_points
            if missing_epic:
                no_epic += 1
            if missing_points:
                no_estimate += 1
            if missing_epic or missing_points:
                demand.append(row)

    progress.start("Checking issues with no workstream")
    unclaimed = _unclaimed(cfg, projects, start, claimed, through)
    progress.note(f"{unclaimed} unclaimed")

    progress.start("Reading registers")
    errors = []
    try:
        found, skip_ids = registers.gather(cfg, window, previous, tolerate_errors=True)
    except Exception as exc:
        errors.append(f"Reading registers failed: {explain(exc)}")
        found, skip_ids = [], set()
    if cfg.get("_register_incomplete"):
        errors.append("Register coverage incomplete. Check access and search limits.")
    progress.note(f"{len(found)} registers")
    waiting, records, page_rows = [], [], []
    seen = set()
    for record in found:
        ws_name = (record.get("scope") or {}).get("workstream") or ""
        reg = record.get("reg") or {}
        for entry in record.get("entries") or []:
            _cached_summary(cfg, entry)
            entry = dict(entry)
            entry["type"] = record.get("type")
            entry["high"] = bool(entry.get("high")) or registers._high(entry, reg)
            _take_record(entry, ws_name, prev_high, high_out, status_out,
                         waiting, records, page_rows, seen)
        for removed in record.get("removed") or []:
            entry = dict(removed)
            entry["type"] = record.get("type")
            entry["change"] = "removed"
            _take_record(entry, ws_name, prev_high, high_out, status_out,
                         waiting, records, page_rows, seen)

    for index, ws in enumerate(streams, 1):
        progress.start(progress.numbered(
            index, total, f"Reading Confluence: {ws.get('name') or ws.get('abbrev')}"))
        try:
            got = pages.gather(cfg, ws, window=window, skip_ids=skip_ids, limited=limits)
        except Exception as exc:
            errors.append(
                f"Reading Confluence for {ws.get('abbrev') or ws.get('name')} failed: {explain(exc)}")
            got = []
        progress.note(f"{len(got)} pages")
        for page in got:
            _cached_summary(cfg, page)
            kind = _page_kind(page)
            if not kind:
                continue
            entry = dict(page)
            entry["type"] = kind
            entry["change"] = "new" if page.get("is_new") else "changed"
            entry["status"] = registers.status_of(page, {"status_field": "Status"})
            entry["status_was"] = status_out.get(str(page.get("page_id") or ""), "")
            # status_was was the value before this run. A brand-new page has
            # no previous status. A page we have never stored is not a
            # status change, even if it was edited.
            if str(page.get("page_id") or "") not in (previous.get("_page_status") or {}):
                entry["status_was"] = ""
            labels = [str(label).lower() for label in (page.get("labels") or [])]
            entry["high"] = "high" in labels or "high" in (entry.get("status") or "").lower()
            if page.get("is_new"):
                entry["status_was"] = ""
            _take_record(entry, ws.get("abbrev") or "", prev_high, high_out, status_out,
                         waiting, records, page_rows, seen)

    label = window.get("label") or ""
    if not window.get("explicit") and previous.get("_through"):
        label = f"since {previous.get('_through')}"
    return {
        "explicit": explicit,
        "label": label,
        "generated": dt.date.today().isoformat(),
        "period": f"{start} to {end}",
        "scope": ", ".join("/".join(filter(None, (ws.get("product"), ws.get("abbrev")))) for ws in streams),
        "coverage": ", ".join((markdown.count_phrase(len(streams), "workstream"),
                               markdown.count_phrase(len(found), "register section"))),
        "created": created,
        "pulled": pulled,
        "left": left,
        "goal_changes": goal_changes,
        "epics": epics,
        "demand": demand,
        "demand_count": others,
        "no_epic": no_epic,
        "no_estimate": no_estimate,
        "unclaimed": unclaimed,
        "current_registers": [_current_line(record, line) for record in found
                              for line in report_render.current_register_lines(record, "pm")],
        "waiting": waiting,
        "records": records,
        "pages": page_rows,
        "sprint_goals": goals,
        "sprint_keys": sprint_keys,
        "epics_seen": sorted(key for key in epic_keys if key),
        "high": high_out,
        "page_status": status_out,
        "registers": registers.saved_memory(cfg, found),
        "errors": errors + (["Incomplete Jira or Confluence results. Some results may be missing."]
                            if limits or cfg.get("_dropped_content_types") else []),
    }


def _unclaimed(cfg, projects, start, claimed, through=None):
    """New open issues in the project that no workstream's created query returned.

    Issues claimed by a workstream that this run did not select are subtracted
    too, so a `--workstream` filter does not call them unclaimed.
    """
    extra = set(claimed or [])
    selected = {ws.get("abbrev") for ws in (cfg.get("_workstreams") or [])}
    for ws in cfg.get("workstreams") or []:
        if not isinstance(ws, dict):
            continue
        project = workstreams.project_of(cfg, ws)
        if projects and project not in projects:
            continue
        if ws.get("abbrev") in selected:
            continue
        jql = _scope(cfg, ws, "lint", start, status="any", when="created", end=through)
        if jql:
            extra.update(sources.fetch_jira_keys(cfg.get("jira") or {}, jql))
    count = 0
    clause = _created_clause(start, through)
    for project in projects:
        jql = f'project = {project} AND {clause} AND statusCategory != Done'
        keys = sources.fetch_jira_keys(cfg.get("jira") or {}, jql)
        count += sum(1 for key in keys if key not in extra)
    return count


def _current_line(record, line):
    scope = record.get("scope") or {}
    where = scope.get("workstream") or scope.get("product") or "Team"
    return "- " + where + " | " + line[2:]


def _sorted_issues(items):
    return sorted(items, key=lambda item: (
        item.get("workstream") or "", item.get("key") or item.get("text") or ""))


def counts(payload):
    sprint_n = (len(payload.get("created") or [])
                + len(payload.get("pulled") or [])
                + len(payload.get("left") or []))
    demand_n = (len(payload.get("epics") or [])
                + int(payload.get("demand_count") or 0)
                + int(payload.get("unclaimed") or 0))
    return {
        "waiting": len(payload.get("waiting") or []),
        "sprint": sprint_n,
        "goals": len(payload.get("goal_changes") or []),
        "demand": demand_n,
        "records": len(payload.get("records") or []),
        "pages": len(payload.get("pages") or []),
    }


def _notes(issue):
    notes = []
    if issue.get("future"):
        notes.append("Future sprint")
    if issue.get("missing_epic"):
        notes.append("No Epic")
    if issue.get("missing_points"):
        notes.append("No estimate")
    return notes


def _status(payload):
    label = payload.get("label") or "Since the last run"
    lines = [f"Generated {payload.get('generated') or dt.date.today().isoformat()} | {label}"]
    for key, title in (("period", "Comparison period"), ("scope", "Selected work"), ("coverage", "Checked")):
        if payload.get(key):
            lines.append(f"{title} | {payload[key]}")
    if payload.get("cache"):
        lines.append(payload["cache"])
    return lines


def _limitations(payload):
    lines = []
    if payload.get("explicit"):
        lines.extend(["Activity uses dated sprint changes, issue creation, and latest document edits.",
                      "Backlog placement, estimates, and outstanding matters reflect current records.",
                      "Earlier revisions and historical status are unverified."])
    if payload.get("errors"):
        lines.append("Partial results. Other matters may still need attention.")
        lines.extend(dict.fromkeys(payload["errors"]))
    return lines


def _comparison(payload):
    if payload.get("errors") or payload.get("explicit"):
        return "The comparison date stays unchanged."
    return "The comparison date advances only after a successful save."


def render(payload):
    """Recipient Markdown. Confirm local persistence separately, after commit."""
    lines = ["# Changes", "", "## Catch-up status", "", *_status(payload)]
    limits = _limitations(payload)
    if limits:
        lines.extend(["", *("- " + line for line in limits), ""])
    lines.extend([_comparison(payload), "", *_body(payload)])
    return "\n".join(lines)


def _issue_rows(rows, caps, exceptions=False):
    """Keep the key with its summary. Put plain addresses below it, as in Today."""
    rows = _sorted_issues(rows)
    if caps is None:
        for item in rows:
            notes = _notes(item) if exceptions else []
            yield "- " + _prefix(item) + ". ".join([_issue_line(item), *notes])
        return

    scopes = [terminal.safe_text(item.get("workstream") or "") for item in rows]
    scope_width = max(map(terminal._width, scopes), default=0)
    key_width = max([8] + [len(item.get("key") or "") for item in rows])
    for item, scope in zip(rows, scopes):
        key = terminal.safe_text(item.get("key") or "")
        url = terminal.safe_text(item.get("url") or "")
        prefix = "    " + markdown.issue_cell(key, url, key_width, caps.links) + " "
        if scope_width and (not caps.width or key_width + scope_width + 20 <= caps.width):
            prefix += scope + " " * (scope_width - terminal._width(scope)) + " | "
            scope = ""
        indent = " " * terminal._width(prefix)
        summary = terminal.safe_text(item.get("summary") or "")
        yield terminal.display(prefix + summary, caps.width, len(indent)).rstrip()
        details = ([scope] if scope else []) + (_notes(item) if exceptions else [])
        if details:
            yield terminal.display(indent + " | ".join(details), caps.width)
        if url and not caps.links:
            yield indent + url


def _body(payload, caps=None):
    """Keep the same sections, counts, and entries on screen and in Markdown."""
    nums = counts(payload)
    lines = []

    def heading(title, level=2):
        if lines and lines[-1] and (caps is None or level == 2):
            lines.append("")
        if caps is None:
            lines.extend(["#" * level + " " + title, ""])
        else:
            lines.append(terminal.display("  " * (level - 2) + title.upper(), caps.width))

    def paragraph(text, indent="  "):
        lines.append(text if caps is None else terminal.wrap_line(terminal.safe_text(text), caps, indent))

    def bullet(text):
        if caps is None:
            lines.append("- " + text)
        else:
            shown = terminal.render_line(terminal.safe_text(text), caps)
            lines.extend(markdown.hanging("- ", shown, "    ", caps.width))

    def group(title, rows, issues=False):
        if not rows:
            return
        heading(f"{title} ({len(rows)})", 3)
        if issues:
            lines.extend(_issue_rows(rows, caps))
        else:
            for item in _sorted_issues(rows):
                bullet(_prefix(item) + (item.get("text") or ""))
        lines.append("")

    if payload.get("current_registers") or nums["waiting"] or nums["records"] or nums["pages"]:
        heading("Decisions and risks")
    if payload.get("current_registers"):
        heading("Current register status across all dates", 3)
        for row in payload["current_registers"]:
            bullet(row.removeprefix("- "))
        lines.append("")
    if not any(nums.values()):
        if payload.get("errors"):
            paragraph("No period entries retrieved. Coverage incomplete.")
        elif payload.get("explicit"):
            paragraph("No matching activity observed.")
        else:
            paragraph("Nothing changed in the checked period.")
        return lines + [""]

    group("Waiting on you in this period", payload.get("waiting"))
    group("Decisions and risks in this period", payload.get("records"))
    group("Additional document changes", payload.get("pages"))

    if nums["goals"] or nums["sprint"]:
        heading("Sprint changes")
        if nums["sprint"]:
            entries = markdown.count_phrase(nums["sprint"], "sprint entry", "sprint entries")
            paragraph(f"{entries}. An issue can appear in several groups or workstreams.")
            lines.append("")
        for change in payload.get("goal_changes") or []:
            goal = change.get("goal") or "(empty)"
            name = change.get("name") or "the sprint"
            if caps is None:
                bullet(f'{_prefix(change)}Sprint Goal changed for {name}: "{goal}".')
            else:
                paragraph(f"{_prefix(change)}Sprint goal changed for {name}")
                clean = "\n".join(terminal.safe_text(line) for line in goal.splitlines())
                lines.extend(markdown.goal_lines(clean, caps.width))
        if nums["goals"]:
            lines.append("")
        group("Created in the sprint", payload.get("created"), issues=True)
        group("Added from existing work", payload.get("pulled"), issues=True)
        group("Removed from the sprint", payload.get("left"), issues=True)

    if nums["demand"]:
        heading("New work")
        group("New Epics", payload.get("epics"), issues=True)
        count = int(payload.get("demand_count") or 0)
        if count:
            heading("Backlog or future sprint", 3)
            noun = "issue" if count == 1 else "issues"
            sentence = f"{count} new {noun} in the backlog or a future sprint."
            if payload.get("no_epic"):
                n = payload["no_epic"]
                sentence += f" {n} {'has' if n == 1 else 'have'} no Epic."
            if payload.get("no_estimate"):
                n = payload["no_estimate"]
                sentence += f" {n} {'has' if n == 1 else 'have'} no estimate."
            paragraph(sentence, "    ")
            paragraph("Only issues missing an estimate or Epic are listed below. An issue can lack both.", "    ")
            lines.append("")
            lines.extend(_issue_rows(payload.get("demand") or [], caps, exceptions=True))
            if lines[-1]:
                lines.append("")
        if payload.get("unclaimed"):
            n = payload["unclaimed"]
            heading("Without a matching workstream", 3)
            paragraph(f"{n} new issues match no workstream." if n != 1 else
                      "One new issue has no matching workstream.", "    ")
    if lines and lines[-1]:
        lines.append("")
    return lines


def _show(cfg, args, payload):
    """Keep local recovery inside the status section, before any findings."""
    status = ["## Catch-up status", *("  " + terminal.safe_text(line) for line in _status(payload)),
              "  " + _comparison(payload)]
    terminal.show("\n".join(status), args)
    caps = terminal.capabilities(args)
    limits = _limitations(payload)
    if limits:
        print("\n  LIMITATIONS")
        for line in limits:
            print(*markdown.hanging("- ", terminal.safe_text(line), "    ", caps.width), sep="\n")
    if payload.get("errors"):
        print("\n  RECOVERY OPTIONS")
        retry = next_steps.scoped(args, "changes", retry=True, period=True)
        steps = next_steps.recovery(cfg, "Check access and source limits.", "doctor")
        steps += next_steps.recovery(cfg, "Refresh this comparison after checking access.", retry)
        for line in dict.fromkeys(steps):
            print(terminal.display("    " + line, caps.width))
    print("\n" + "\n".join(_body(payload, caps)).rstrip(), flush=True)


def _memory(payload, previous):
    registers_mem = dict((previous or {}).get("_registers") or {})
    registers_mem.update(payload.get("registers") or {})
    return {
        "_through": dt.date.today().isoformat(),
        "_sprint_goals": payload.get("sprint_goals") or {},
        "_sprint_keys": payload.get("sprint_keys") or {},
        "_epics": payload.get("epics_seen") or [],
        "_registers": registers_mem,
        "_high": payload.get("high") or {},
        "_page_status": payload.get("page_status") or {},
    }


def _checkpoint(cfg):
    """Seed a new subset from the full catch-up, then compare it independently."""
    primary = paths.changes_path(cfg)

    def scope(streams):
        return sorted((ws.get("product") or "", ws["abbrev"]) for ws in streams)

    selected = scope(cfg.get("_workstreams") or [])
    if selected == scope(cfg.get("workstreams") or []):
        return primary, state.load_checkpoint(primary)
    key = hashlib.sha256(json.dumps(selected).encode()).hexdigest()[:20]
    path = primary + "." + key
    return path, state.load_checkpoint(path) or state.load_checkpoint(primary)


def run(cfg, args):
    path, _ = _checkpoint(cfg)
    expected = resources.revision(path)
    path, previous = _checkpoint(cfg)
    if not isinstance(previous, dict):
        previous = {}
    last = _date(previous.get("_through"))
    days = int(comments.settings(cfg).get("report_days") or 7)
    projects = []
    for ws in cfg.get("_workstreams") or []:
        project = workstreams.project_of(cfg, ws)
        if project and project not in projects:
            projects.append(project)
    try:
        progress.start("Checking the comparison period", hold=True)
        resolved = periods.resolve(
            cfg, args, default_start=last, default_days=days, projects=projects)
    except periods.WindowError as exc:
        progress.finish()
        sys.exit(str(exc))
    try:
        if resolved.get("sprint_id"):
            sprint = dict(id=resolved["sprint_id"], name=resolved["label"])
            resolved["label"] = periods.describe(dict(resolved, label=locations.sprint(cfg, sprint, markdown=True)))
        payload = gather(cfg, resolved, previous)
        cache = cfg.get("_fetch_cache")
        if cache and cache.mode == "cached":
            payload["cache"] = "Cached operational results may be stale."
        elif cache and cache.mode == "default":
            payload["cache"] = f"Operational results may be up to {cache.ttl_seconds} seconds old."
    except Exception as exc:
        progress.finish()
        print("Read failed. Previous comparison unchanged.", explain(exc), file=sys.stderr)
        retry = next_steps.scoped(args, "changes", retry=True, period=True)
        for purpose, op in (("Check access and limits.", "doctor"), ("Retry this comparison.", retry)):
            print(*next_steps.recovery(cfg, purpose, op), sep="\n", file=sys.stderr)
        sys.exit("No new catch-up report.")
    finally:
        progress.finish()
    text = render(payload)
    try:
        return _save(cfg, args, payload, resolved, previous, path, expected, text)
    except (KeyboardInterrupt, SystemExit, OSError):
        progress.finish()
        print("Check the report folder and comparison date before retrying this selection.", file=sys.stderr)
        retry = next_steps.scoped(args, "changes", retry=True, period=True)
        print(*next_steps.recovery(cfg, "After checking for a retained copy, retry if needed.", retry),
              sep="\n", file=sys.stderr)
        raise


def _save(cfg, args, payload, resolved, previous, path, expected, text):
    progress.start("Preparing the catch-up file", hold=True)
    try:
        out_path = output.place(
            cfg, f"changes_{dt.date.today().isoformat()}.md",
            getattr(args, "out", None))
    except (OSError, KeyboardInterrupt, SystemExit):
        progress.finish()
        print("Could not prepare the folder. No new report. Comparison date unchanged.", file=sys.stderr)
        raise
    advance = not resolved.get("explicit") and not payload.get("errors")
    token = dt.datetime.now(dt.timezone.utc).isoformat()
    snapshot = dict(_memory(payload, previous), _comparison_id=token) if advance else None
    with artifacts.draft(cfg, args, out_path, "changes" if advance else None, "", payload.get("label"),
                         path, expected, snapshot, comparisons={"changes": token}) as out_path:
        with output.required_file(out_path, path) as fh:
            fh.write(text)
        progress.finish()
        _show(cfg, args, payload)
    print("\nSAVED REPORT")
    label = "Partial report" if payload.get("errors") else "Report"
    width = terminal.capabilities(args).width
    saved = label + " saved | " + locations.file(out_path, getattr(args, "plain", False))
    print(terminal.display("  " + saved, width))
    if advance:
        result = "Catch-up comparison saved for this scope. Comparison date " + snapshot["_through"] + "."
    else:
        reason = "Partial coverage." if payload.get("errors") else "You selected an explicit period."
        result = "Previous catch-up comparison unchanged. " + reason
    print(terminal.display("  " + result, width))
