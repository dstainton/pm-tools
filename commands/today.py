"""`pm today` — one bounded daily screen, and `pm do N` to act on it.

`pm today` is the habit command: a short list of things that need you, what
moved, what is aging, and the refinement gaps, grouped by product. Numbered
actions are written to `today.state_file` (default `~/.pm-tools/today.json`) so
`pm do 3` still means what it meant when you walked away.

`pm do N` previews the payload, asks once (or honours `--yes` / `--dry-run`),
writes to Jira, and appends a line to the write log.
"""

import requests

from core import actions as history, artifacts, citations, progress, proposals, resources, window
import contextlib
import datetime as dt
import json
import os
import re
import sqlite3
import sys
from core import terminal, render, locations, next_steps

from commands import lint, ready
from core.paths import HOME
from core import blocked as blocked_core
from core import filters
from core import queries
from core import products as product_core
from core import sources, state, workstreams, writes


DEFAULT_STATE = HOME + "/today.json"
DEFAULT_MAX_NEEDS = 5
DEFAULT_MAX_MOVED = 8
DEFAULT_MAX_AGING = 3
DEFAULT_UNTOUCHED = 3


# ---------------------------------------------------------------------------
#  Config + state
# ---------------------------------------------------------------------------

def settings(cfg):
    block = cfg.get("today") if isinstance(cfg.get("today"), dict) else {}
    return {
        "state_file": os.path.expanduser(block.get("state_file") or DEFAULT_STATE),
        "max_needs_you": int(block.get("max_needs_you", DEFAULT_MAX_NEEDS) or DEFAULT_MAX_NEEDS),
        "max_moved": int(block.get("max_moved", DEFAULT_MAX_MOVED) or DEFAULT_MAX_MOVED),
        "max_aging": int(block.get("max_aging", DEFAULT_MAX_AGING) or DEFAULT_MAX_AGING),
        "untouched_days": int(block.get("untouched_days", DEFAULT_UNTOUCHED)
                              or DEFAULT_UNTOUCHED),
    }


def load_actions(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (ValueError, OSError):
        return None


def save_actions(path, payload, *, expected=None):
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with resources.guard(path, "daily actions"):
            prior = state.load_checkpoint(path)
            if expected is not None and prior != expected:
                sys.exit("Actions changed during review.")
            if prior.get("generated_at", "") > payload.get("generated_at", ""):
                sys.exit("A newer daily list has been saved.")
            state.save_state(path, payload, default=str)
    except (OSError, SystemExit):
        sys.exit(f"Could not save numbered actions to {path}. Previous selections unchanged. "
                 "Do not use the new numbers with pm do. Check permissions and free space, "
                 "then rerun the command.")


# ---------------------------------------------------------------------------
#  Classification
# ---------------------------------------------------------------------------

def _parse_date(value):
    return window.parse_date(value)


def _parse_datetime(value):
    return lint.parse_datetime(value)


def _age_days(issue):
    updated = _parse_datetime(issue.get("updated"))
    if not updated:
        return None
    return (dt.datetime.now(dt.timezone.utc) - updated).days


def _is_done(issue):
    return (issue.get("status_category") or "").lower() == "done"


def _is_in_progress(issue):
    return (issue.get("status_category") or "").lower() == "indeterminate"


def _is_unassigned(issue):
    if "_assignment" in issue:
        return issue["_assignment"] == "unassigned"
    name = (issue.get("assignee") or "").strip()
    return (not name) or name.lower() == "unassigned"


def _is_blocked(issue, cfg=None):
    return blocked_core.is_blocked(issue, cfg)


def _is_not_started(issue):
    return (issue.get("status_category") or "").lower() == "new"


def sprint_risk_sentence(sprint, issues, today=None, cfg=None):
    """Days left, not-started count, and blocked count. No goal-path claim.

    Jira does not link an issue to the Sprint Goal text, so this sentence
    never names an issue. Returns None when the sprint has no end date.
    """
    today = today or dt.date.today()
    end = _parse_date((sprint or {}).get("end"))
    if not end:
        return None
    not_started = 0
    blocked = 0
    for issue in issues or []:
        if _is_done(issue):
            continue
        if workstreams.is_epic(cfg, issue):
            continue
        if _is_not_started(issue):
            not_started += 1
        if _is_blocked(issue, cfg):
            blocked += 1
    days = (end - today).days
    if days < 0:
        ago = -days
        when = f"Planned end {end} was {ago} day{'s' if ago != 1 else ''} ago."
    elif days == 0:
        when = "Planned end today."
    elif days == 1:
        when = "Planned end in 1 day."
    else:
        when = f"Planned end in {days} days."
    return f"{when} Not started: {not_started}. Blocked: {blocked}."


def _is_overdue(issue, today=None):
    today = today or dt.date.today()
    due = _parse_date(issue.get("due_date"))
    return bool(due and due < today and not _is_done(issue))


def classify_need(issue, untouched_days, today=None, cfg=None):
    """Return the highest-priority need kind, or None.

    Priority: overdue, blocked, unassigned, untouched. Only open items
    qualify. `untouched` and `unassigned` apply to anything still open;
    the sprint filter is applied by the ready/today fetch scope.
    """
    if _is_done(issue):
        return None
    # Epics are containers, not a daily action. The child work is what needs you.
    if workstreams.is_epic(cfg, issue):
        return None
    if _is_overdue(issue, today=today):
        return "overdue"
    if _is_blocked(issue, cfg):
        return "blocked"
    if _is_unassigned(issue):
        return "unassigned"
    age = _age_days(issue)
    if age is not None and age >= untouched_days:
        return "untouched"
    return None


def cleared_conditions(issue, cfg):
    # Missing rows, disabled checks and lower priority suggestions do not prove resolution.
    return [name for name, present in (("overdue", _is_overdue(issue)),
                                       ("unassigned", _is_unassigned(issue)),
                                       ("blocked", _is_blocked(issue, cfg) or blocked_core.unavailable(issue, cfg)
                                        or "links" not in issue or bool(issue["links"])))
            if not present]


def suggested_due(today=None, sprint_end=None):
    """Prefer the Sprint end. Today + 14 is only the fallback."""
    today = today or dt.date.today()
    if isinstance(sprint_end, str):
        sprint_end = window.parse_date(sprint_end)
    if sprint_end and sprint_end >= today:
        return sprint_end
    return today + dt.timedelta(days=14)


def describe_action(kind, issue, today=None, sprint_end=None):
    advice = history.follow_up(kind, issue)
    if advice:
        return advice
    if kind == "overdue":
        when = suggested_due(today, sprint_end=sprint_end)
        return f"set a realistic due date (suggests {when.day} {when.strftime('%b')})"
    if kind == "blocked":
        who = issue.get("assignee")
        if who and who != "Unassigned":
            return f"ask {who} for an ETA"
        return "ask whoever is closest to the work for an ETA"
    if kind == "unassigned":
        return "assign to yourself"
    if kind == "untouched":
        who = issue.get("assignee")
        if who and who != "Unassigned":
            return f"check in with {who}"
        return "check in on this item"
    return "review this item"


def preview_payload(kind, issue, today=None, sprint_end=None):
    if history.follow_up(kind, issue):
        return None
    key = issue["key"]
    path = f"/rest/api/3/issue/{key}"
    if kind == "overdue":
        return {
            "method": "PUT",
            "path": path,
            "body": {"fields": {"duedate": suggested_due(today, sprint_end=sprint_end).isoformat()}},
        }
    if kind == "unassigned":
        return {
            "method": "PUT",
            "path": path,
            "body": {"fields": {"assignee": {"accountId": "(current user)"}}},
        }
    if kind == "blocked":
        return writes.action_comment(
            key, "Checking in — can we get an ETA on the blocker?",
            kind="blocked-nudge", summary=issue.get("summary") or key)
    if kind == "untouched":
        return writes.action_comment(
            key, "Checking in — still the plan for this Sprint?",
            kind="untouched-nudge", summary=issue.get("summary") or key)
    return {"method": "GET", "path": path, "body": None}


def need_tags(issue, kind, cfg=None):
    bits = [issue.get("issuetype") or "item"]
    if kind == "unassigned" or _is_unassigned(issue):
        bits.append("unassigned")
    if kind == "overdue" or _is_overdue(issue):
        due = _parse_date(issue.get("due_date"))
        if due:
            days = (dt.date.today() - due).days
            bits.append(f"due {days} day{'s' if days != 1 else ''} ago")
        else:
            bits.append("overdue")
    if issue.get("due_date"):
        bits.append(f"target {issue['due_date']}")
    if kind == "blocked" or _is_blocked(issue, cfg):
        bits.append("blocked")
    if kind == "untouched":
        age = _age_days(issue)
        if age is not None:
            bits.append(f"last updated {age} days ago")
    return ", ".join(bits)


KIND_RANK = {"overdue": 0, "blocked": 1, "unassigned": 2, "untouched": 3}


# ---------------------------------------------------------------------------
#  Gathering
# ---------------------------------------------------------------------------

def _tag_issue(issue, ws, product):
    issue = dict(issue)
    issue["workstream"] = ws.get("abbrev")
    issue["workstream_name"] = ws.get("name")
    issue["product"] = product.get("abbrev")
    issue["product_name"] = product.get("name")
    return issue


def gather(cfg):
    """Fetch the facts `pm today` needs. Deterministic; no model."""
    opts = settings(cfg)
    lint_cfg = cfg.get("lint", {})
    stale_days = int(lint_cfg.get("stale_days", 14) or 14)
    days = int((cfg.get("daily") or {}).get("lookback_days", 1) or 1)

    streams = cfg.get("_workstreams", cfg.get("workstreams") or [])
    groups = product_core.group_workstreams(cfg, streams)

    limits = set()
    cfg = dict(cfg, jira=dict(cfg["jira"], _report_limits=limits, _readiness=True))
    open_items = []
    moved = []
    ready_gaps = []
    projects = []
    seen_projects = set()

    seen = 0
    for product, group in groups:
        product_ready = {"ready": 0, "total": 0, "streams": []}
        for ws in group:
            seen += 1
            progress.start(progress.numbered(
                seen, len(streams),
                f"{ws.get('name')} ({ws.get('abbrev')})"))
            project = workstreams.project_of(cfg, ws)
            if project and project not in seen_projects:
                seen_projects.add(project)
                projects.append(project)

            lint_jql = workstreams.scope_jql(cfg, ws, "lint")
            issues = (sources.fetch_jira_detailed(cfg["jira"], lint_jql, include_links=True)
                      if lint_jql else [])
            if not lint_jql:
                limits.add(ws["abbrev"] + " scope")
            inherited = workstreams.uses_component_scope(cfg, ws)
            not_ready = 0
            unverified = 0
            for issue in issues:
                tagged = _tag_issue(issue, ws, product)
                open_items.append(tagged)
                verdict = ready.agreement(cfg, issue, inherited)
                if not verdict["ready"]:
                    not_ready += 1
                    if issue.get("estimate_unverified") and any(
                            f["criterion"] in ("has-estimate", "too-big-for-a-sprint") for f in verdict["failed"]):
                        unverified += 1
            product_ready["ready"] += len(issues) - not_ready
            product_ready["total"] += len(issues)
            product_ready["streams"].append({
                "abbrev": ws.get("abbrev"),
                "name": ws.get("name"),
                "not_ready": not_ready,
                "unverified": unverified,
                "total": len(issues),
            })

            moved_jql = workstreams.scope_jql(cfg, ws, "daily_moved", days=days)
            for card in (sources.fetch_jira_changelog(cfg["jira"], moved_jql, days)
                         if moved_jql else []):
                moved.append(_tag_issue(card, ws, product))

        ready_gaps.append((product, product_ready))

    sprints = []
    sprint_items = {}
    if projects:
        progress.start("Reading the open sprint")
    for project in projects:
        sprints.extend(sources.fetch_active_sprints(cfg["jira"], project))
        jql = queries.render(cfg, "today.in_sprint_open", project=project)
        allowed = {i["key"] for i in open_items}
        sprint_items[project] = [i for i in sources.fetch_jira_detailed(cfg["jira"], jql)
                                 if i["key"] in allowed]

    def distinct(rows):
        return list({i["key"]: i for i in reversed(rows)}.values())[::-1]
    history.reconcile_assignments(open_items)
    gathered = {
        "jira_limited": bool(limits),
        "open_items": distinct(open_items),
        "memberships": history.memberships(open_items),
        "moved": distinct(moved),
        "ready_gaps": ready_gaps,
        "sprints": sprints,
        "sprint_items": sprint_items,
        "stale_days": stale_days,
        "days": days,
        "opts": opts,
        "products": len(groups),
        "streams": len(streams),
    }
    progress.finish()
    return gathered


def _open_sprint_end(sprints, today=None):
    today = today or dt.date.today()
    ends = []
    for sprint in sprints or []:
        raw = sprint.get("end")
        if not raw:
            continue
        end = window.parse_date(raw)
        if end and end >= today:
            ends.append(end)
    return min(ends) if ends else None


def build_needs(open_items, opts, today=None, cfg=None, sprint_end=None,
                include_triage=False):
    """Rank and cap the NEEDS YOU list; one number per issue key."""
    candidates = []
    for issue in open_items:
        kind = classify_need(issue, opts["untouched_days"], today=today, cfg=cfg)
        if not kind and include_triage:
            from commands import triage as triage_cmd
            kind = triage_cmd.classify(
                issue, triage_cmd.settings(cfg or {}), {},
                (cfg or {}).get("jira") or {}, cfg=cfg)
        if not kind:
            continue
        age = _age_days(issue) or 0
        rank = KIND_RANK.get(kind, 9)
        due = issue.get("due_date") or ""
        now = today or dt.date.today()
        imminent = due and due <= (now + dt.timedelta(days=3)).isoformat()
        priority = (0, due, rank) if imminent else (1, "", rank)
        candidates.append((priority, -age, issue, kind))
    candidates.sort(key=lambda row: (row[0], row[1], row[2].get("key") or ""))

    seen = set()
    chosen = []
    for row in candidates:
        key = row[2].get("key")
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        chosen.append(row)

    actions = []
    for n, (_rank, _age, issue, kind) in enumerate(
            chosen if include_triage else chosen[: opts["max_needs_you"]], start=1):
        if kind in ("mention", "new-bug"):
            from commands import triage as triage_cmd
            description = triage_cmd.describe(kind, issue)
            preview = triage_cmd.preview_for(kind, issue)
        else:
            description = describe_action(
                kind, issue, today=today, sprint_end=sprint_end)
            preview = preview_payload(
                kind, issue, today=today, sprint_end=sprint_end)
        actions.append({
            "n": n,
            "source": history.source(issue, kind),
            "revision": artifacts.digest([issue.get("_record_id"), issue.get("updated")]),
            "verified": bool(issue.get("_record_id") and _parse_datetime(issue.get("updated"))
                             and (kind not in history.FOLLOW_UPS or issue.get("_assignment"))
                             and issue.get("_daily_fields") and issue.get("status_category") in ("new", "indeterminate")
                             and issue.get("issuetype") and not issue.get("restricted")),
            "key": issue["key"],
            "summary": issue.get("summary") or "",
            "kind": kind,
            "product": issue.get("product"),
            "workstream": issue.get("workstream"),
            "url": issue.get("url"),
            "tags": need_tags(issue, kind, cfg=cfg),
            "description": description,
            "preview": preview,
        })
    return actions, len(chosen)


def build_aging(open_items, stale_days, limit):
    aging = []
    for issue in open_items:
        if not _is_in_progress(issue):
            continue
        age = _age_days(issue)
        if age is None or age <= stale_days:
            continue
        aging.append((age, issue))
    aging.sort(key=lambda row: (-row[0], row[1].get("key") or ""))
    return [{"age": age, "issue": issue} for age, issue in aging[:limit]], len(aging)


# ---------------------------------------------------------------------------
#  Rendering
# ---------------------------------------------------------------------------

_GOAL_ITEM = re.compile(r"^(\d+)\.\s+(.*)$")
_GOAL_INDENT = "    "


def terminal_links(stream=None):
    """True when this terminal can turn an OSC 8 sequence into a click."""
    from core import render
    return render.terminal_links(stream)


def terminal_width(stream=None):
    """Column count when stdout is a terminal. None means do not reflow."""
    from core import render
    return render.terminal_width(stream)


def _goal_lines(goal, width):
    """One line per numbered goal, under the sprint name."""
    lines = []
    for raw in (goal or "").splitlines():
        text = raw.strip()
        if not text:
            continue
        match = _GOAL_ITEM.match(text)
        if match:
            lines.extend(render.hanging(
                f"{match.group(1)}. ", match.group(2), _GOAL_INDENT, width))
        else:
            lines.extend(render.hanging("", text, _GOAL_INDENT, width))
    return lines


def render_screen(bundle, actions, aging, today=None, cfg=None,
                  links=False, width=None, dependencies=None):
    today = today or dt.date.today()
    open_n = len(bundle["open_items"])
    counts = (f"{bundle['products']} product{'' if bundle['products'] == 1 else 's'} · "
              f"{open_n} open item{'' if open_n == 1 else 's'} retrieved")
    date = f"  {today} ({today:%A})"
    summary = f"{date} · {counts}"
    lines = ["STATUS TODAY"]
    lines.extend([date, "  " + counts] if width and terminal._width(summary) > width else [summary])
    limited = bundle.get("jira_limited")
    if bundle.get("scope"):
        lines.append("  Scope | " + terminal.safe_text(bundle["scope"]))
    lines.extend(bundle.get("status", ["  Jira incomplete. Check access and limits."] if limited else []))
    lines.append("")
    if bundle.get("priorities"):
        lines.extend(["MY FOLLOW-UPS", *bundle["priorities"], ""])
    visible = bundle["sprints"]
    if not visible or any(window.calendar_state(s, today) == "current" and
                          sum(other.get("project") == s.get("project") for other in visible) == 1 for s in visible):
        lines.append("SPRINT GOAL")
    if not visible:
        lines.append("  No active Sprint verified.")
    elif len(visible) > 1:
        lines.append("  Multiple Sprint records. Check your team's dates.")
    for sprint in visible:
        project = sprint.get("project") or ""
        label = sprint.get("name") or "Sprint"
        if cfg and str(sprint.get("id", "")).isdigit():
            label = locations.sprint(cfg, dict(sprint, name=label))
        state = window.calendar_state(sprint, today)
        unique = sum((s.get("project") or "") == project for s in visible) == 1
        current = unique and state == "current"
        if not current:
            lines.append("SPRINT RECORD")
        lines.append("  " + (f"{project} / {label}" if project else label))
        if sprint.get("goal"):
            lines.extend(_goal_lines(sprint["goal"], width))
        if sprint.get("start") and sprint.get("end"):
            lines.append(f"  {sprint['start']} to {sprint['end']}")
        lines.append("  " + window.currency(sprint, today))
        if not current:
            lines.append("  Confirm the current goal with the team.")
        if unique and state in ("current", "overdue"):
            items = (bundle.get("sprint_items") or {}).get(project) or []
            lines.append("  Retrieved open sprint work. " + sprint_risk_sentence(sprint, items, today=today, cfg=cfg))
        elif sprint.get("end"):
            lines.append(f"  Planned end: {sprint['end']}")
        lines.append("")

    if lines[-1]:
        lines.append("")
    lines.extend(bundle.get("current") or ["CURRENT MATTERS", "  No current checks available."])
    lines.append("")
    if dependencies is not None:
        lines.append("DEPENDENCIES")
        if not dependencies:
            lines.append("  No blocker links on the blocked items in this list.")
        caps = terminal.Caps(links=links)
        for line in dependencies:
            lines.append(f"  {terminal.render_line(line, caps)}")
        lines.append("")
    moved = bundle["moved"][: bundle["opts"]["max_moved"]]
    extra = f" of {len(bundle['moved'])}" if len(bundle["moved"]) > len(moved) else ""
    count = f" ({len(moved)}{extra})"
    lines.append("MOVED SINCE YESTERDAY" + ("" if limited and not moved else count))
    if bundle.get("days", 1) != 1:
        lines.append(f"  Configured lookback | {bundle['days']} days.")
    if not moved:
        lines.append("  Status changes unconfirmed." if limited else "  No status changes.")
    for card in moved:
        last = (card.get("transitions") or [{}])[-1]
        arrow = f"{last.get('from', '?')} → {last.get('to', '?')}"
        who = f" by {last['who']}" if last.get("who") else ""
        when = last.get("when")
        stamp = ""
        if when:
            local = when.astimezone() if getattr(when, "tzinfo", None) else when
            try:
                stamp = f" ({local:%Y-%m-%d %H:%M})"
            except (TypeError, ValueError):
                stamp = ""
        key = render.issue_cell(card.get("key"), card.get("url"), 8, links)
        lines.extend(terminal.display(f"  {key} {arrow}{who}{stamp}  {card.get('summary') or ''}",
                                      width, terminal._width(key) + 3).splitlines())
        if card.get("url") and not links:
            lines.append("  " + card["url"])
    lines.append("")

    shown, total = len(actions), bundle.get("needs_total", len(actions))
    extra = f" of {total}" if total > shown else ""
    lines.append(f"NEEDS YOU ({shown}{extra})")
    if not actions:
        lines.append("  No numbered actions in the retrieved work.")
    review = bundle.get("review_only")
    if review and actions:
        lines.extend(["  Review only. No previews or Jira changes.", ""])
    digits = max([2] + [len(str(a["n"])) for a in actions])
    for index, action in enumerate(actions):
        if index:
            lines.append("")
        key = render.issue_cell(action.get("key"), action.get("url"), 8, links)
        prefix = f"  {action['n']:<{digits}} {key} "
        indent = " " * terminal._width(prefix)
        lines.extend(render.hanging(prefix, action["summary"], "", width))
        details = [action["tags"]]
        if action.get("product") or action.get("workstream"):
            details.append(f"{action.get('product') or '-'}/{action.get('workstream') or '-'}")
        if not action.get("preview"):
            details.append("No Jira change" if review else "Review only. No Jira change.")
        elif not review and not action.get("verified"):
            details.append("Evidence incomplete. Review only.")
        lines.append(indent + " | ".join(details))
        lines.append(indent + action["description"])
        choice = bundle.get("choices", {}).get(action["key"])
        if choice and choice != "outstanding":
            lines.append(indent + "Personal choice | " + choice)
        if action.get("url") and not links:
            lines.append(indent + action["url"])
        if bundle.get("changes", {}).get(action["key"]):
            lines.append(indent + bundle["changes"][action["key"]])
    for key, change in bundle.get("changes", {}).items():
        if change.startswith("Closed"):
            url = next((r.get("url") for r in bundle.get("open_items", []) if r["key"] == key), None)
            lines.append("  " + locations.link(key, url, plain=not links) + " | " + change)
    lines.append("")

    lines.extend(["REFINEMENT GAPS", "  Based on issues retrieved per workstream. Planning may check a different selection."])
    any_gaps = False
    for product, stats in bundle["ready_gaps"]:
        if not stats["total"]:
            continue
        for stream in stats["streams"]:
            if not stream["not_ready"]:
                continue
            any_gaps = True
            if stream.get("unverified"):
                lines.append(f"  {stream['abbrev']} {stream['not_ready']} of {stream['total']} items "
                             f"did not pass all checks, including {stream['unverified']} with "
                             "readiness unconfirmed because estimates could not be checked. "
                             "Check Jira field access or choose More options in this profile’s guided setup.")
                continue
            lines.append(
                f"  {stream['abbrev']:<6} {stream['not_ready']} of "
                f"{stream['total']} items do not meet the team's readiness "
                "criteria.")
    if not any(stats["total"] for _, stats in bundle["ready_gaps"]):
        lines.append("  No retrieved issues to assess. Readiness unconfirmed.")
    elif not any_gaps:
        lines.append("  Readiness unconfirmed." if limited else
                     "  Every retrieved item meets the team's ready agreement.")
    lines.append("")
    aging_rows, aging_total = aging
    extra = f" of {aging_total}" if aging_total > len(aging_rows) else ""
    lines.append(f"AGING ({len(aging_rows)}{extra})")
    if not aging_rows:
        lines.append("  Aging unconfirmed." if limited else "  Nothing in progress past the stale threshold.")
    for row in aging_rows:
        issue = row["issue"]
        loc = issue.get("product_name") or issue.get("workstream") or ""
        key = render.issue_cell(issue.get("key"), issue.get("url"), 8, links)
        prefix = f"  {key} "
        unit = "day" if row["age"] == 1 else "days"
        context = f" | {loc}" if loc else ""
        lines.extend(render.hanging(prefix, f"{issue.get('status')}{context} | Last updated {row['age']} {unit} ago.",
                                    "", width))
        if issue.get("summary"):
            lines.append(" " * terminal._width(prefix) + issue["summary"])
        if issue.get("url") and not links:
            lines.append("  " + issue["url"])

    return "\n".join(terminal.display(line, width, 6 if line.startswith("    - ") else None) for line in lines)


def _reserve_numbers(path, actions):
    """Reserve before display. Even interrupted and concurrent runs cannot reuse a number."""
    if not actions:
        return
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with contextlib.closing(sqlite3.connect(path + ".numbers")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS counter(last INTEGER)")
            prior = state.load_checkpoint(path)
            highest = max([a["n"] for a in prior.get("actions", [])] +
                          [int(k) for k in prior.get("retained", {})], default=0)
            last = max(highest, db.execute("SELECT max(last) FROM counter").fetchone()[0] or 0)
            for index, action in enumerate(actions, last + 1):
                action["n"] = index
            db.execute("DELETE FROM counter")
            db.execute("INSERT INTO counter VALUES (?)", (last + len(actions),))
    except (OSError, sqlite3.Error, TypeError, KeyError):
        sys.exit("Cannot reserve daily numbers. Check local storage and retry pm today.")


def _retain(cfg, args, bundle, actions, started):
    path = bundle["opts"]["state_file"]
    record = {
        "scope": [w["abbrev"] for w in cfg["_workstreams"]],
        "binding": proposals.identity(cfg),
        "actor": bundle["actor"],
        "complete": not bundle["jira_limited"] and not getattr(args, "cached", False),
        "expanded": bool(getattr(args, "all", False)),
        "sprints": artifacts.digest(bundle["sprints"]),
        "sprint_checks": {project: artifacts.digest([s for s in bundle["sprints"] if s.get("project") == project])
                          for project in {s.get("project") for s in bundle["sprints"]} if project},
        "memberships": bundle.get("memberships", {}),
        "signals": {}, "cleared": {},
        "owner": artifacts.profile(cfg),
        "date": dt.date.today().isoformat(),
        "jira_site": cfg["jira"].get("base_url"),
        "generated_at": started,
        "actions": actions,
    }
    previous = state.load_checkpoint(path)
    observations = {}
    kinds = {row["key"]: row["kind"] for row in actions}
    for issue in bundle["open_items"]:
        if issue["key"] in kinds:
            record["signals"][issue["key"]] = history.condition(issue, kinds[issue["key"]])
        if (issue.get("_daily_fields") and issue.get("_record_id") and _parse_datetime(issue.get("updated"))
                and not issue.get("restricted") and issue.get("status_category") and issue.get("issuetype")):
            kind = classify_need(issue, bundle["opts"]["untouched_days"], cfg=cfg)
            observations[issue["key"]] = kind or "clear"
            record["cleared"][issue["key"]] = cleared_conditions(issue, cfg)
    changes = history.reconcile(previous, record, observations, lambda rows: _reserve_numbers(path, rows))
    bundle["observations"] = observations
    bundle["previous_actions"] = previous
    bundle["changes"] = changes
    bundle["choices"] = {a["key"]: history.disposition(
        cfg, bundle["actor"], a, record["signals"].get(a["key"])) for a in actions}
    return record


def _source_label(source):
    if source.startswith("files:"):
        return "Folder " + source.removeprefix("files:")
    return {"jira": "Jira", "confluence": "Confluence"}.get(source, source)


def _local_status(coverage, incidents, status, warnings):
    lines = []
    if status:
        lines.append("    " + status)
    stale = {}
    for item in incidents:
        scan = coverage.get(item.source, {})
        reminder = f" Reminder deferred to {item.until}." if item.until else ""
        if scan.get("status") != "stale" or item.kind not in ("expired", "access", "verification"):
            warnings.append(item.message + reminder)
            continue
        cause = scan.get("cause")
        problem = {"connection": "Connection failed", "denied": "Access denied"}.get(cause, cause)
        stage = scan.get("stage")
        check = {"inventory": "inventory check", "project": "project check"}.get(stage, stage)
        detail = f" during the {check}" if check else ""
        stalls = scan.get("stalls", 0)
        repeat = f" ({stalls} attempts without progress)" if stalls > 1 else ""
        stale[item.source] = f"{problem or 'Verification failed'}{detail}{repeat}.{reminder}"

    if stale:
        lines.append("    Stale results excluded from this report.")
    for source, scan in coverage.items():
        if scan.get("status") == "not collected" and not scan.get("last_complete"):
            continue
        verified = scan.get("last_complete") or (scan.get("status") == "complete" and scan.get("started"))
        stamp = ("Last verified " + str(verified)[:16].replace("T", " ") + " UTC"
                 if verified else "No verified scan date")
        lines.append(f"    {_source_label(source)} | {stamp}")
        if source in stale:
            lines.append("      " + stale[source])
    if not lines:
        lines.append("    No verified scan date.")
    return ["", "  LOCAL KNOWLEDGE", *lines]


def _status(cfg, args, bundle, status):
    from core import health, file_sources
    streams = cfg["_workstreams"]
    products = [p.get("abbrev") or p["name"] for p, _ in product_core.group_workstreams(cfg, streams)]
    cached = getattr(args, "cached", False)
    lines = ["  Products | " + (", ".join(products) or "None"),
             "  Workstreams | " + (", ".join(w["abbrev"] for w in streams) or "None"),
             "  Jira | " + ("Cached results may be stale." if cached else "Read directly this run.")]
    warnings = []
    if bundle["jira_limited"]:
        warnings.append("Jira incomplete. Actions or moves may be missing.")
    warnings.extend(line.strip() for line in bundle["limitations"])
    if bundle["review_only"]:
        if not bundle["actor"]:
            warnings.append("Could not verify the signed-in Jira account.")
        warnings.append("Review only. No Jira previews or changes.")
    try:
        coverage = bundle["coverage"] or health.inspect(cfg)
        incidents = health.concerns(cfg, coverage)
    except (OSError, ValueError, KeyError, TypeError):
        incidents, coverage = [], bundle["coverage"]
        warnings.append("Knowledge health unknown. Check private storage.")

    lines.extend(_local_status(coverage, incidents, status, warnings))
    if warnings:
        lines.extend(["", "  LIMITATIONS"])
        lines.extend("    - " + warning for warning in dict.fromkeys(warnings))
    lines = [terminal.safe_text(line) for line in lines]

    steps = []
    operational = bundle["jira_limited"] or cfg.get("_register_incomplete") or bundle["review_only"]
    if operational or bundle["limitations"]:
        steps.append(("Check connections, permissions, and search limits.", "doctor"))
    if operational or cached:
        retry = next_steps.scoped(args, "today --all" if getattr(args, "all", False) else "today", retry=True)
        steps.append(("Retry Today without refreshing local knowledge.", retry))
    if not coverage or any(health.limitation(v) for v in coverage.values()) or incidents:
        steps.append(("Check local knowledge before refreshing it separately.", "knowledge status"))
    folders = file_sources.roots(cfg)
    for item in incidents:
        if item.action == "diagnose" and item.source in folders:
            name = folders[item.source]["name"]
            op = f"knowledge diagnose --folder '{name}'" if re.fullmatch(r"[\w .-]+", name) else None
            steps.append(("Check access and skipped documents in " + terminal.safe_text(name) + ".", op))
    if any(not item.until for item in incidents):
        steps.append(("Review outstanding checks in guided Doctor.", "doctor --guided"))
    if steps:
        lines.extend(["", "  RECOVERY OPTIONS"])
        for purpose, operation in dict.fromkeys(steps):
            for line in next_steps.recovery(cfg, purpose, operation):
                if "    " + line not in lines:
                    lines.append("    " + line)
    return lines


def run_today(cfg, args):
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    machine = getattr(args, "json", False)
    if machine:
        # Progress and warnings go to stderr so stdout is only the JSON.
        with contextlib.redirect_stdout(sys.stderr):
            bundle, actions, aging = _prepare_today(cfg, args)
            record = _retain(cfg, args, bundle, actions, started)
        if bundle.get("jira_limited"):
            print("Jira incomplete. Check access and limits, then retry with --refresh.", file=sys.stderr)
        if bundle["review_only"]:
            print("List for review only. Check Jira access and refresh Today.", file=sys.stderr)
        public = [dict(a, preview=None, verified=False) if bundle["review_only"] or not a["verified"] else a
                  for a in actions]
        text = json.dumps({"actions": public}, indent=2, default=str)
    else:
        from commands import awareness
        coverage = {}
        status = awareness.snapshot(cfg, args, daily_coverage=coverage)
        bundle, actions, aging = _prepare_today(cfg, args)
        record = _retain(cfg, args, bundle, actions, started)
        if not getattr(args, "all", False):
            actions = [a for a in actions if bundle["choices"][a["key"]] == "outstanding"]
        actions.sort(key=lambda a: bundle["changes"].get(a["key"]) == "Rechecked"
                     and a["kind"] not in ("blocked", "overdue"))
        bundle["scope"] = " | ".join(filter(None, (getattr(args, "product", None),
                                                     getattr(args, "workstream", None)))) or "All configured workstreams"
        bundle["coverage"] = coverage
        bundle["limitations"] = []
        bundle["priorities"] = []
        bundle["current"] = awareness.daily(cfg, args, bundle, actions, status)
        bundle["status"] = _status(cfg, args, bundle, status)
        text = render_screen(bundle, actions, aging, cfg=cfg,
                             links=terminal.capabilities(args).links,
                             width=terminal_width())
    print(text, flush=True)
    path = bundle["opts"]["state_file"]
    save_actions(path, record, expected=bundle["previous_actions"])
    from commands import triage
    history.settle(cfg, record, bundle["observations"], triage.settings(cfg)["state_file"])
    if not machine:
        label = "List saved for review only" if bundle["review_only"] else "Actions saved"
        print("\n" + label + " | " + locations.file(path, getattr(args, "plain", False)))
        _next_actions(cfg, args, bundle, actions)
        return [dict(a, route="today", choice=bundle["choices"][a["key"]]) for a in actions] if bundle["actor"] else []


def _next_actions(cfg, args, bundle, actions):
    from core.next_steps import scoped, suggest
    eligible = next((a for a in actions if a.get("verified") and a.get("preview")
                     and bundle.get("choices", {}).get(a.get("key"), "outstanding") == "outstanding"), None)
    if bundle.get("review_only") or bundle.get("jira_limited") or getattr(args, "cached", False):
        eligible = None
    if eligible and not cfg.get("_journey") and cfg.get("learn_commands", True):
        from core import paths
        if paths.depends_on_folder(cfg):
            print("Help with action previews\n  pm do --help")
    if eligible:
        suggest(cfg, "Preview the first available change without sending",
                scoped(args, f"do {eligible['n']} --dry-run", policy=False))
    if bundle.get("more_matters") or (bundle.get("needs_total", 0) > len(actions) and not getattr(args, "all", False)):
        suggest(cfg, "Show all current matters and recheck actions", scoped(args, "today --all"))
    elif any(s["not_ready"] for _, group in bundle["ready_gaps"] for s in group["streams"]):
        suggest(cfg, "Prepare a factual worksheet", scoped(args, "refine --facts"))
    if not bundle.get("jira_limited"):
        suggest(cfg, "Compare this scope and save catch-up history", scoped(args, "changes"))


def _prepare_today(cfg, args):
    progress.start("Gathering today's picture ...")
    cfg = dict(cfg, jira=dict(cfg["jira"], _proposal_fields=True))
    if not getattr(args, "cached", False):
        cfg["jira"].pop("_fetch_cache", None)
    bundle = gather(cfg)
    sprint_end = _open_sprint_end(bundle["sprints"])
    if getattr(args, "all", False):
        bundle["opts"].update(max_aging=len(bundle["open_items"]), max_moved=len(bundle["moved"]))
    bundle["actor"] = daily_actor(cfg) if bundle["open_items"] else None
    for issue in bundle["open_items"]:
        issue["_actor"] = bundle["actor"]
    actions, needs_total = build_needs(
        bundle["open_items"], bundle["opts"], cfg=cfg,
        sprint_end=sprint_end,
        include_triage=bool(getattr(args, "all", False)))
    bundle["review_only"] = bool(actions and (not bundle["actor"] or bundle["jira_limited"]
                                              or getattr(args, "cached", False)))
    bundle["needs_total"] = needs_total
    aging = build_aging(bundle["open_items"], bundle["stale_days"],
                        bundle["opts"]["max_aging"])
    return bundle, actions, aging


def daily_actor(cfg):
    progress.start("Checking Jira identity for daily actions")
    try:
        account = sources.fetch_myself(cfg["jira"]).get("accountId")
        return history.account(account)
    except (requests.RequestException, ValueError, AttributeError):
        return None
    finally:
        progress.finish()


def _attempt(path, token, reserve=False):
    # A newly numbered list is not reconciliation. Keep the reservation until
    # Jira evidence changes, even after an interruption or uncertain response.
    try:
        with contextlib.closing(sqlite3.connect(path + ".numbers")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT last FROM counter").fetchone():
                sys.exit("Daily number history is missing. Check the write log and restore local state.")
            db.execute("CREATE TABLE IF NOT EXISTS attempts(token TEXT PRIMARY KEY)")
            if db.execute("SELECT 1 FROM attempts WHERE token=?", (token,)).fetchone():
                sys.exit("Already attempted. Check Jira and the write log before reconciling this change.")
            if reserve:
                db.execute("INSERT INTO attempts VALUES (?)", (token,))
    except sqlite3.Error:
        sys.exit("Cannot verify prior attempts. Check daily storage and the write log.")


def daily_scope(cfg, args, saved):
    if not isinstance(saved, dict) or not saved.get("actions"):
        sys.exit("No numbered list. Review pm today first.")
    scope = saved.get("scope") or []
    if not isinstance(scope, list) or not all(isinstance(k, str) for k in scope):
        sys.exit("Daily scope unavailable. Review pm today again.")
    available = {ws["abbrev"]: ws for ws in cfg["workstreams"]}
    selected = [available[k] for k in scope if k in available]
    scoped = dict(cfg, _workstreams=selected, jira=dict(cfg["jira"], _proposal_fields=True))
    explicit = getattr(args, "workstream", None) or getattr(args, "product", None)
    if (not scope or len(set(scope)) != len(scope) or scope != [ws["abbrev"] for ws in selected]
            or saved.get("generation") != artifacts.digest({k: v for k, v in saved.items() if k != "generation"})
            or saved.get("owner") != artifacts.profile(cfg)
            or saved.get("binding") != proposals.identity(scoped)
            or saved.get("jira_site") != cfg["jira"]["base_url"]
            or not saved.get("generated_at") or not saved.get("complete") or not saved.get("actor")
            or saved.get("date") != dt.date.today().isoformat()):
        sys.exit("Stale or incomplete list, different profile or scope. Review a fresh pm today list.")
    if explicit:
        row = next((r for r in saved["actions"] if r["n"] == args.number), None)
        if row:
            return history.compatible(dict(cfg, jira=scoped["jira"]), saved, row)
    return scoped


def _daily_target(cfg, args, saved):
    scoped = daily_scope(cfg, args, saved)
    rows = [row for row in saved["actions"] if row.get("n") == args.number]
    if len(rows) != 1 or not rows[0].get("verified") or not citations.is_issue_key(rows[0]["key"]):
        sys.exit("Unknown, replaced, ambiguous or unverified action. Review pm today.")
    return scoped, rows[0]


def _verified_daily(cfg, saved, action):
    live = proposals.fresh(cfg)
    if daily_actor(live) != saved["actor"]:
        sys.exit("Cannot verify the original Jira account. Check access and review pm today.")
    try:
        bundle = gather(live)
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        sys.exit("Incomplete Jira evidence. Check access and refresh Today.")
    issues = [i for i in bundle["open_items"] if i["key"] == action["key"]]
    matches = artifacts.digest(bundle["sprints"]) == saved["sprints"]
    if saved.get("sprint_checks") and len(live["_workstreams"]) < len(saved["scope"]):
        projects = {workstreams.project_of(live, ws) for ws in live["_workstreams"]}
        matches = all(saved["sprint_checks"].get(p, artifacts.digest([])) ==
                      artifacts.digest([s for s in bundle["sprints"] if s.get("project") == p]) for p in projects)
    if (bundle["jira_limited"] or len(issues) != 1 or not matches):
        sys.exit("Incomplete, missing, ambiguous or changed evidence. Check Jira and refresh Today.")
    if "_action_members" in live:
        actual = set(bundle.get("memberships", {}).get(action["key"], [issues[0]["workstream"]]))
        if actual != live["_action_members"]:
            sys.exit("Issue membership changed. Review the selected scope again.")
        original = live["_original_stream"]
        issues = [_tag_issue(issues[0], original, product_core.resolve_product(live, original.get("product")))]
    issues[0]["_actor"] = saved["actor"]
    history.check_request(action, issues[0])
    actions, _ = build_needs(issues, bundle["opts"], cfg=live, sprint_end=_open_sprint_end(bundle["sprints"]),
                             include_triage=saved["expanded"])
    if not actions or dict(actions[0], n=action["n"]) != action:
        sys.exit("Daily action changed or no longer eligible. Review pm today again.")
    if not action.get("preview"):
        sys.exit("Review only. No Jira change prepared.")
    preview = dict(action["preview"])
    for key in ("key", "summary", "description", "kind"):
        preview.setdefault(key, action[key])
    preview = writes._fill_current_user(live, preview)
    if action["kind"] == "unassigned":
        if artifacts.digest(preview["body"]["fields"]["assignee"]["accountId"]) != saved["actor"]:
            sys.exit("Jira account changed. Review pm today again.")
    proposals.check(live)
    if saved["date"] != dt.date.today().isoformat():
        sys.exit("Day changed. Review pm today again.")
    return preview


def run_do(cfg, args, *, expected=None):
    expected = expected or getattr(args, "selection", None)
    path = settings(cfg)["state_file"]
    revision = resources.revision(path)
    if expected:
        resources.check(path, expected)
    if revision is None:
        sys.exit("No numbered list. Review pm today first.")
    explicit = getattr(args, "workstream", None) or getattr(args, "product", None)
    selected = {w["abbrev"] for w in cfg["_workstreams"]} if explicit else None
    saved = history.select(state.load_checkpoint(path), args.number, selected)
    scoped, action = _daily_target(cfg, args, saved)
    token = artifacts.digest([saved["jira_site"], saved["actor"], action["revision"], action["kind"]])
    _attempt(path, token)
    history.reserve(cfg, saved["actor"], action)
    preview = _verified_daily(scoped, saved, action)
    resources.check(path, revision)
    print("Jira account", cfg["jira"].get("email"), "|", locations.link(action["key"], action.get("url")))
    print("Verified today for " + ", ".join(w["abbrev"] for w in scoped["_workstreams"]))
    if action["kind"] == "overdue":
        print("Current deadline | " + action["tags"])
    elif action["kind"] == "unassigned":
        print("Current assignee | Unassigned")

    def reserve(approved):
        with resources.guard(path, "daily actions"):
            resources.check(path, revision)
            if _verified_daily(scoped, saved, action) != approved:
                sys.exit("Proposal changed. Review pm today again.")
            resources.check(path, revision)
            _attempt(path, token, reserve=True)
            history.reserve(cfg, saved["actor"], action, commit=True)

    return writes.apply_action(scoped, args, preview, before_send=reserve,
                               confirmed=lambda: history.reserve(cfg, saved["actor"], action, confirmed=True))


def run(cfg, args):
    if getattr(args, "number", None) is not None:
        return run_do(cfg, args)
    return run_today(cfg, args)
