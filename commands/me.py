"""`pm me` — one person's work, ignoring role.

No window is a snapshot of open issues as they stand today. A window
(`--sprint`, `--since`, `--days`, or `--summary`) is what finished and what
is still open in that stretch. Neither run moves the weekly-report memory.
"""

import datetime as dt
import sys

from core import artifacts
from core import blocked, citations, comments, output, queries, render, sources, terminal, workstreams
from core import window as window_core


_OUTSIDE = "No direct component match"
_OPEN = "open assignments"
_FINISHED = "completed work"


def _projects(cfg):
    scoped = cfg.get("_person_scope")
    projects = [] if scoped else [(cfg.get("jira") or {}).get("project")]
    streams = cfg.get("_workstreams" if scoped else "workstreams") or []
    projects.extend(workstreams.project_of(cfg, ws) for ws in streams)
    return list(dict.fromkeys(p for p in projects if p))


def _person(cfg, args):
    """The signed-in user, or someone else when a product manager asks."""
    from core import audience
    who = (getattr(args, "who", None) or "").strip()
    if not who:
        return None
    if audience.resolve_shape(cfg, args) != "pm":
        sys.exit("A report about someone else is for the product manager. "
                 "pm me shows your own work.")
    jira = cfg.get("jira") or cfg
    person = sources.resolve_assignee(jira, who)
    if not person or not person.get("accountId"):
        sys.exit(f"No Jira user matches {who}.")
    return person


def _assignee_clause(cfg, person):
    if person and person.get("accountId"):
        account = str(person["accountId"]).replace('"', "")
        return f'assignee = "{account}"'
    return queries.render(cfg, "assignee.me")


def _project_clause(cfg):
    if cfg.get("_person_scope"):
        return workstreams.selected_membership(cfg)
    projects = _projects(cfg)
    if not projects:
        sys.exit("No Jira project is configured.")
    joined = ", ".join(projects)
    return f"project in ({joined})"


def _failure_guidance(failures):
    lines = [f"Search for {name} failed. {message}" for name, message in failures.items()]
    lines.append("Retry with --refresh when Jira is available and you have access.")
    return lines


def _no_report(failures):
    sys.exit("\n".join(["No report written. Any existing report is unchanged.", *_failure_guidance(failures)]))


def _coverage(limits, failures=None):
    if not limits:
        return []
    lines = ["Incomplete evidence for " + ", ".join(sorted(limits)) + "."]
    if failures:
        lines.extend(_failure_guidance(failures))
    remaining = set(limits).difference(failures or {})
    if _OPEN in remaining or _FINISHED in remaining:
        lines.append("A search limit may hide assignments.")
    if remaining:
        lines.append("Check Jira for missing work or narrow the scope and run again with --refresh.")
    return lines


def _in_open_sprint(cfg, clause, project_clause):
    sprint = queries.render(cfg, "sprint.open")
    jql = f"{clause} AND {project_clause} AND {sprint}"
    try:
        return set(sources.fetch_jira_keys(cfg.get("jira") or cfg, jql))
    except Exception:                              # noqa: BLE001
        return set()


def _bucket(cfg, issue):
    components = {str(name).strip().lower()
                  for name in (issue.get("components") or []) if str(name).strip()}
    streams = cfg.get("_workstreams") or cfg.get("workstreams") or []
    for ws in streams:
        names = {str(name).strip().lower() for name in workstreams.components_of(ws)}
        if components & names:
            return ws
    return None


def _days_since(issue, today):
    updated = sources.parse_timestamp(issue.get("updated"))
    if updated is None:
        return None
    return max(0, (today - updated.astimezone().date()).days)


def _overdue(issue, today):
    due = str(issue.get("due_date") or "")[:10]
    try:
        day = dt.date.fromisoformat(due)
    except ValueError:
        return False
    return day < today


def _key(issue):
    return render.markdown_link(issue.get("key"), issue.get("url"))


def _epic_heading(cfg, epic, rows):
    """An Epic key links to the Epic. The placeholder heading stays text."""
    if not citations.is_issue_key(epic):
        return epic
    sample = next((row.get("url") for row in rows if row.get("url")), "")
    return render.markdown_link(epic, render.browse_url(cfg, epic, sample))


def _line(issue, today, sprint_name, in_sprint, cfg=None):
    bits = [_key(issue), issue.get("summary") or ""]
    detail = [issue.get("issuetype") or "", issue.get("status") or ""]
    if in_sprint and sprint_name:
        detail.append(sprint_name)
    due = str(issue.get("due_date") or "")[:10]
    if due:
        detail.append(f"due {due}")
    age = _days_since(issue, today)
    if age is not None:
        detail.append(f"updated {age}d ago")
    if blocked.is_blocked(issue, cfg):
        detail.append("blocked")
    elif blocked.unavailable(issue, cfg):
        detail.append("blocker check unavailable")
    return "- " + " — ".join(part for part in bits if part) + " (" + ", ".join(
        part for part in detail if part) + ")"


def _group(cfg, issues):
    """{workstream abbrev or outside: {epic key: [issues]}}."""
    grouped = {}
    order = []
    for issue in issues:
        ws = _bucket(cfg, issue)
        label = ws["abbrev"] if ws else _OUTSIDE
        title = ws.get("name") if ws else _OUTSIDE
        if label not in grouped:
            grouped[label] = {"title": title, "epics": {}}
            order.append(label)
        epic = issue.get("epic") or "Not under an Epic"
        grouped[label]["epics"].setdefault(epic, []).append(issue)
    return [(label, grouped[label]) for label in order]


def _write(cfg, args, name, text):
    path = output.place(cfg, name, getattr(args, "out", None))
    path = artifacts.personal(cfg, args, path, text)
    terminal.show(text, args)
    print()
    from core import locations
    print("Written to " + locations.file(path, getattr(args, "plain", False)))


def _subject(person):
    if person and person.get("displayName"):
        return person["displayName"]
    return "Your"


def render_snapshot(cfg, issues, person, today, sprint, *, limits=(), failures=None):
    in_sprint = set()
    sprint_name = ""
    sprint_goal = ""
    if sprint:
        sprint_name = sprint.get("name") or ""
        sprint_goal = (sprint.get("goal") or "").strip()
        in_sprint = set(sprint.get("keys") or [])
    title = _subject(person)
    possessive = title if title != "Your" else "Your"
    heading = f"# {title}'s work" if title != "Your" else "# Your work"
    lines = [
        heading,
        f"_{today.isoformat()}_",
        "",
        "Snapshot. This is where the work stands, not what changed since last time.",
        *_coverage(limits, failures),
        "",
    ]
    if sprint_name and any((issue.get("key") in in_sprint) for issue in issues):
        lines.append(f"Open Sprint: {sprint_name}")
        lines.append(window_core.currency(sprint, today))
        if sprint_goal:
            lines.append("")
            lines.append(sprint_goal)
        lines.append("")
    open_n = len(issues)
    progressing = sum(1 for issue in issues
                      if (issue.get("status_category") or "") == "indeterminate")
    blocked_n = sum(1 for issue in issues if blocked.is_blocked(issue, cfg))
    unknown = sum(blocked.unavailable(issue, cfg) for issue in issues)
    if unknown:
        lines.append(f"Blocker check unavailable for {unknown} issues. Counts cover confirmed markers only.")
    elif not any(blocked.names(cfg)):
        lines.append("Blocker markers disabled.")
    overdue_n = sum(1 for issue in issues if _overdue(issue, today))
    if not issues and _OPEN in limits:
        return "\n".join(lines + ["_Open assignments could not be verified._", ""])
    prefix = "Retrieved subset. " if _OPEN in limits else ""
    lines.append(
        f"{prefix}{open_n} open, {progressing} in progress, {blocked_n} blocked, "
        f"{overdue_n} overdue.")
    lines.append("")
    if not issues:
        lines.append("_No open issues._")
        lines.append("")
        return "\n".join(lines)
    for label, block in _group(cfg, issues):
        lines.append(f"## {block['title']}")
        lines.append("")
        for epic, rows in block["epics"].items():
            lines.append(f"### {_epic_heading(cfg, epic, rows)}")
            lines.append("")
            for issue in rows:
                lines.append(_line(issue, today, sprint_name, issue.get("key") in in_sprint, cfg))
            lines.append("")
    return "\n".join(lines)


def _summary_default(cfg, args):
    """Fill a window from `me.summary` only when `--summary` was passed alone."""
    if getattr(args, "since", None) or getattr(args, "days", None) or getattr(args, "sprint", None):
        return
    if not getattr(args, "summary", False):
        return
    choice = (cfg.get("me") or {}).get("summary", "sprint")
    if choice == "sprint" or choice is None:
        args.sprint = "open"
    else:
        args.days = int(choice)


def _wants_summary(args):
    return bool(getattr(args, "since", None) or getattr(args, "days", None)
                or getattr(args, "sprint", None) or getattr(args, "summary", False))


def render_summary(cfg, open_issues, finished, person, window, today):
    start = window.get("start")
    start_day = start if isinstance(start, dt.date) else today
    end_day = window.get("end") or today
    limits = window.get("limitations") or set()
    title = _subject(person)
    heading = f"# {title}'s work" if title != "Your" else "# Your work"
    lines = [
        heading,
        f"_{window.get('label') or 'window'} · {today.isoformat()}_",
        f"Activity from {start_day} through {end_day} inclusive (UTC).",
        *_coverage(limits, window.get("failures")),
        "",
        "## Finished",
        "",
    ]
    if finished:
        for _label, block in _group(cfg, finished):
            lines.append(f"### {block['title']}")
            lines.append("")
            for epic, rows in block["epics"].items():
                lines.append(f"#### {_epic_heading(cfg, epic, rows)}")
                lines.append("")
                for issue in rows:
                    lines.append(f"- {_key(issue)} — {issue.get('summary') or ''}")
                lines.append("")
    else:
        if _FINISHED in limits or "resolution dates" in limits:
            lines.append("_No completions found in the available records. Others may be missing._")
        else:
            lines.append("_No confirmed completions in this window._")
        lines.append("")
    updated = []
    for issue in open_issues:
        stamp = sources.parse_timestamp(issue.get("updated"))
        if stamp is not None and start_day <= stamp.astimezone(dt.timezone.utc).date() <= end_day:
            updated.append(issue)
    lines.append("## Updated and still open")
    lines.append("")
    if updated:
        for issue in updated:
            lines.append(f"- {_key(issue)} — {issue.get('summary') or ''} "
                         f"({issue.get('status') or ''})")
    else:
        if _OPEN in limits or "update and comment dates" in limits:
            lines.append("_No updates found in the available records._")
        else:
            lines.append("_Nothing still open was updated in this window._")
    lines.append("")
    lines.append("## Still open (current assignments, regardless of activity date)")
    lines.append("")
    if not open_issues:
        lines.append("_Open assignments could not be verified._" if _OPEN in limits else "_Nothing open._")
    else:
        for issue in open_issues:
            lines.append(f"- {_key(issue)} — {issue.get('summary') or ''} "
                         f"({issue.get('status') or ''})")
    lines.append("")
    notes = []
    for issue in list(finished) + list(open_issues):
        for line in issue.get("comments") or []:
            notes.append(f"- {_key(issue)} — {line}")
    if notes:
        lines.append("## Comments")
        lines.append("")
        lines.extend(notes)
        lines.append("")
    return "\n".join(lines)


def _utc_today():
    return dt.datetime.now(dt.timezone.utc).date()


def run(cfg, args):
    from core import progress
    progress.start("Checking assigned Jira work and scope")
    cfg = dict(cfg, _person_scope=bool(getattr(args, "product", None) or getattr(args, "workstream", None)))
    print("Jira assignments. Cached results and search limits can omit changes.")
    person = _person(cfg, args)
    clause = _assignee_clause(cfg, person)
    project_clause = _project_clause(cfg)
    today = dt.date.today()
    jira = cfg.get("jira") or cfg
    _summary_default(cfg, args)
    limits = set()
    failures = {}
    open_jira = dict(jira, _report_limits=limits, _search_failures=failures, _search_label=_OPEN)
    open_jql = f"{clause} AND {queries.render(cfg, 'status.open')} AND {project_clause}"
    if not _wants_summary(args):
        issues = sources.fetch_jira_detailed(open_jira, open_jql)
        if _OPEN in failures and not issues:
            _no_report(failures)
        keys = _in_open_sprint(cfg, clause, project_clause)
        sprints = []
        try:
            projects = _projects(cfg)
            if len(projects) != 1:
                raise ValueError
            sprint_limits = set()
            sprints = sources.fetch_active_sprints(dict(jira, _report_limits=sprint_limits), projects[0])
            if sprint_limits or len(sprints) != 1:
                raise ValueError
        except Exception:                              # noqa: BLE001
            print("A single active sprint could not be verified for this selection.")
            sprints = []
        current = dict(sprints[0]) if sprints else {}
        if current:
            current["keys"] = keys
        text = render_snapshot(cfg, issues, person, today, current or None, limits=limits, failures=failures)
        _write(cfg, args, f"me_snapshot_{today.isoformat()}.md", text)
        return issues

    today = _utc_today()
    try:
        window = window_core.resolve(
            cfg, args, default_start=None, projects=_projects(cfg), today=today, strict_sprint=True)
    except window_core.WindowError as exc:
        sys.exit(str(exc))
    if window.get("sprint_id"):
        window["label"] = window_core.describe(window)
    window["limitations"] = limits
    window["failures"] = failures
    open_issues = sources.fetch_jira_detailed(open_jira, open_jql)
    start = window["start"].isoformat()
    done = queries.render(cfg, "status.done")
    # JQL date literals use the account zone. Include a day of margin at
    # each edge, then require the actual resolution instant to be in UTC range.
    day = dt.timedelta(days=1)
    cutoff = dt.datetime.combine(window["start"], dt.time.min, tzinfo=dt.timezone.utc)
    before = dt.datetime.combine(window["end"] + day, dt.time.min, tzinfo=dt.timezone.utc)
    since = queries.render(cfg, "release_notes.since", since=(window["start"] - day).isoformat())
    finished_jql = (f'{clause} AND {done} AND ({since}) AND {project_clause}'
                    f' AND resolved < "{before.date() + day}"')
    finished_jira = dict(open_jira, _search_label=_FINISHED)
    finished = []
    for issue in sources.fetch_jira_detailed(finished_jira, finished_jql, include_resolution=True):
        resolved = sources.parse_timestamp(issue.get("resolutiondate"))
        if resolved is None:
            limits.add("resolution dates")
        elif cutoff <= resolved < before:
            finished.append(issue)
    if _OPEN in failures and _FINISHED in failures and not open_issues and not finished:
        _no_report(failures)
    if any(sources.parse_timestamp(row.get("updated")) is None for row in open_issues + finished):
        limits.add("update and comment dates")
    comments.attach(cfg, dict(jira, _report_limits=limits), open_issues + finished,
                    cutoff, author=True, before=before)
    text = render_summary(cfg, open_issues, finished, person, window, today)
    if window.get("sprint_id"):
        stamp = str(window["sprint_id"])
    else:
        stamp = start
    _write(cfg, args, f"me_summary_{stamp}_{today.isoformat()}.md", text)
