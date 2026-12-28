"""One window for the commands that narrate a period.

A Sprint is a membership (`sprint = 1234`) and a date range. Callers that
pass no flag keep today's behaviour: since the last run of that command.
An explicit window is a read; it must not advance that memory.
"""

import datetime as dt
import re

from core import sources


_NUMBER = re.compile(r"\d+")


class WindowError(Exception):
    """The user named a window we could not resolve."""


def parse_date(value, zone=None):
    """Use the reader's calendar for instants. A date without a time stays put."""
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    text = str(value or "").strip()
    try:
        if len(text) == 10:
            return dt.date.fromisoformat(text)
        text = re.sub(r"Z$", "+00:00", text)
        text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
        stamp = dt.datetime.fromisoformat(text)
        return (stamp.astimezone(zone) if stamp.tzinfo else stamp).date()
    except (ValueError, OverflowError, OSError):
        return None


def report_collection(window, previous, streams):
    """Keep first looks distinct from established dates. This map stays private."""
    if window.get("explicit"):
        return window
    starts = {}
    for ws in streams:
        code = ws["abbrev"]
        prior = previous.get(code)
        starts[code] = parse_date(prior.get("_ran_at")) if isinstance(prior, dict) else None
    return dict(window, _report_starts=starts)


def for_scope(window, codes):
    """Read a shared source once from the earliest applicable local day."""
    starts = window.get("_report_starts")
    if not starts:
        return window
    dates = [starts[code] or window.get("start") for code in codes if code in starts]
    return dict(window, start=min((date for date in dates if date), default=window.get("start")))


def bounded(window):
    return bool(window and (window.get("explicit") or
                            ("_report_starts" in window and window.get("start") and window.get("end"))))


def contains(period, value):
    """An activity claim needs a dated observation within both calendar bounds."""
    day = parse_date(value)
    return bool(day and period["start"] <= day <= period["end"])


def after_end(period):
    """Exclusive midnight following the last included calendar date."""
    return period["end"] + dt.timedelta(days=1)


def comment_bounds(period):
    return tuple(dt.datetime.combine(day, dt.time.min).astimezone(dt.timezone.utc)
                 for day in (period["start"], after_end(period)))


def _explicit(args):
    since = getattr(args, "since", None) if args is not None else None
    days = getattr(args, "days", None) if args is not None else None
    weeks = getattr(args, "weeks", None) if args is not None else None
    sprint = getattr(args, "sprint", None) if args is not None else None
    # metrics uses --sprint as a boolean today. A string is a named Sprint.
    if sprint is True:
        sprint = ""
    if sprint is False or sprint is None:
        sprint = None
    return since, days, weeks, sprint


def is_explicit(args):
    since, days, weeks, sprint = _explicit(args)
    if sprint is not None:
        return True
    return bool(since) or days not in (None, 1) and days is not None or (
        weeks not in (None, 8) and weeks is not None)


def calendar_state(sprint, today=None):
    today = today or dt.date.today()
    start, end = (parse_date(sprint.get(field)) for field in ("start", "end"))
    if not start or not end or end < start:
        return "undated"
    state = sprint.get("state")
    if state != "active":
        return state if state in ("future", "closed") else "unknown"
    if end < today:
        return "overdue"
    return "early" if start > today else "current"


def currency(sprint, today=None):
    return {"undated": "Sprint dates unverified",
            "overdue": "Still open in Jira, past its planned end",
            "early": "Open in Jira before its planned start",
            "current": "Current by Jira state and dates",
            "closed": "Closed in Jira", "future": "Future in Jira",
            "unknown": "Sprint state unverified"}[calendar_state(sprint, today)]


def describe(period):
    return (f"{period['label']} | ID {period['sprint_id']} | "
            f"{period['start']} to {period['end']} | {period['currency']}")


def resolve_sprint(sprints, token):
    """Match a number or a name. Ambiguous answers list the candidates."""
    token = "" if token is None else str(token).strip()
    if token.startswith("id:") and token[3:].isdecimal():
        matches = [s for s in sources.dedupe_sprints(sprints) if str(s.get("id")) == token[3:]]
        if len(matches) != 1:
            raise WindowError("Cannot verify this Sprint ID. Choose a current Sprint or date.")
        return matches[0]
    if not token or token.lower() == "open":
        active = [s for s in sprints if (s.get("state") or "active") == "active"]
        if not active:
            raise WindowError("No open Sprint.")
        if len(active) != 1:
            raise WindowError("Open Sprint is ambiguous. Choose a specific ID or a calendar date.")
        return active[0]
    if token.lower() == "last":
        closed = [s for s in sprints if s.get("state") == "closed" and s.get("end")]
        closed.sort(key=lambda s: s.get("end") or "")
        if not closed:
            raise WindowError("No closed Sprint to use as last.")
        if len(closed) > 1 and closed[-1]["end"] == closed[-2]["end"]:
            raise WindowError("Last Sprint is ambiguous. Choose a specific ID or a calendar date.")
        return closed[-1]
    want = token.lower()
    number = token if token.isdigit() else None
    hits = []
    for sprint in sprints:
        name = (sprint.get("name") or "")
        if want == name.lower():
            hits.append(sprint)
            continue
        if number and number in _NUMBER.findall(name):
            hits.append(sprint)
            continue
        if number and str(sprint.get("id") or "") == number:
            hits.append(sprint)
    # Prefer a name that ends with the number (APS SP138) over a looser hit.
    if number and len(hits) > 1:
        tight = [s for s in hits if (s.get("name") or "").lower().endswith(number)
                 or (s.get("name") or "").lower().endswith("sp" + number)]
        if len(tight) == 1:
            hits = tight
    if not hits:
        names = ", ".join(s.get("name") or str(s.get("id")) for s in sprints[:12])
        raise WindowError(f"No Sprint matches {token}. Available: {names}.")
    if len(hits) > 1:
        names = ", ".join(s.get("name") or str(s.get("id")) for s in hits[:12])
        raise WindowError(f"Sprint {token} is ambiguous. Available: {names}.")
    return hits[0]


def _verified_sprint(rows, token):
    """A Sprint window needs one verified calendar, independent of board order."""
    token = str(token or "open").strip().casefold()
    rows = sources.dedupe_sprints(rows)
    if token == "open":
        hits = [r for r in rows if r.get("state") == "active"]
    elif token == "last":
        closed = [r for r in rows if r.get("state") == "closed"]
        if any(not parse_date(r.get("end")) for r in closed):
            raise WindowError("A closed sprint has no verified end date. Choose a name or --sprint id:NUMBER.")
        latest = max((parse_date(r["end"]) for r in closed), default=None)
        hits = [r for r in closed if parse_date(r["end"]) == latest]
    elif token.startswith("id:"):
        hits = [r for r in rows if str(r.get("id")) == token[3:]]
    elif token.isdecimal():
        numbers = [r for r in rows if token in _NUMBER.findall(r.get("name") or "")]
        suffixes = [r for r in numbers if r["name"].endswith(token)]
        hits = sources.dedupe_sprints((suffixes or numbers) + [r for r in rows if str(r.get("id")) == token])
    else:
        name = token.removeprefix("name:")
        hits = [r for r in rows if name and (r.get("name") or "").casefold() == name]
    if not hits:
        raise WindowError("No matching sprint. Use its full name, --sprint id:NUMBER or --since.")
    if len(hits) != 1:
        choices = sorted(f"id:{r.get('id')} ({r.get('name')})" for r in hits)
        raise WindowError("Sprint selection is ambiguous. Choose --sprint followed by one ID or the "
                          "full quoted name. " + ", ".join(choices[:12]))
    chosen, = hits
    start, end = (parse_date(chosen.get(field)) for field in ("start", "end"))
    if not start or not end or end < start or not re.fullmatch("[1-9][0-9]*", str(chosen.get("id"))):
        raise WindowError("Sprint dates or ID unavailable or invalid. Choose --since explicitly.")
    return chosen


def resolve(cfg, args=None, *, default_start=None, default_days=None,
            projects=None, today=None, strict_sprint=False):
    """Return start, end, jql, label, and whether the user named a window.

    `default_start` is the command's existing memory (last report, last
    brief). `default_days` covers `pm daily` and `pm metrics`.
    """
    today = today or dt.date.today()
    since, days, weeks, sprint_token = _explicit(args)
    explicit = False
    start = default_start
    end = today
    jql = None
    label = "since last run"

    if sprint_token is not None:
        explicit = True
        found = []
        for project in projects or []:
            jira = cfg.get("jira") or cfg
            limits = set()
            rows = sources.fetch_sprints(
                dict(jira, _report_limits=limits, _utc_sprints=strict_sprint), project,
                states=("active", "closed", "future"))
            if limits or not rows:
                raise WindowError("Cannot verify sprints for this selection. Check access or use --since.")
            found.extend(rows)
        chosen = _verified_sprint(found, sprint_token or "open")
        start = parse_date(chosen.get("start"))
        end = parse_date(chosen.get("end"))
        if chosen.get("state") not in ("active", "closed", "future"):
            raise WindowError("Sprint state unverified. Choose a calendar date.")
        sprint_id = chosen.get("id")
        jql = f"sprint = {int(sprint_id)}" if sprint_id is not None else None
        label = chosen.get("name") or "Sprint"
    elif since:
        explicit = True
        start = parse_date(since)
        if start is None:
            raise WindowError(f"--since needs YYYY-MM-DD (got {since!r}).")
        label = f"since {start.isoformat()}"
    elif weeks not in (None,):
        # metrics default is 8. Only an explicit flag marks the run read-only
        # when the caller says the flag was passed. `weeks` on the namespace
        # is always set for metrics, so callers pass default_days instead
        # and leave weeks None unless the user overrode it.
        explicit = True
        start = today - dt.timedelta(days=int(weeks) * 7)
        label = f"last {int(weeks)} weeks"
    elif days is not None and default_days is not None and int(days) != int(default_days):
        explicit = True
        start = today - dt.timedelta(days=int(days))
        label = f"last {int(days)} days"
    elif days is not None and default_start is None and default_days is None:
        explicit = True
        start = today - dt.timedelta(days=int(days))
        label = f"last {int(days)} days"
    elif start is None and default_days:
        start = today - dt.timedelta(days=int(default_days))
        label = f"last {int(default_days)} days"

    if start is None:
        start = today - dt.timedelta(days=7)
        label = "last 7 days"
    return {
        "start": start,
        "end": end,
        "jql": jql,
        "label": label,
        "explicit": explicit,
        "sprint_id": sprint_id if sprint_token is not None else None,
        "currency": currency(chosen, today) if sprint_token is not None else None,
    }


def file_stamp(window, today=None):
    """Name a windowed file after the window so two runs do not collide."""
    today = today or dt.date.today()
    if not window or not window.get("explicit"):
        return today.isoformat()
    start = window.get("start")
    label = re.sub(r"[^A-Za-z0-9]+", "-", window.get("label") or "window").strip("-")
    if hasattr(start, "isoformat"):
        return f"{start.isoformat()}_{label}"[:80]
    return label[:80] or today.isoformat()
