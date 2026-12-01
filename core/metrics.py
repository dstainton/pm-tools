"""Deterministic delivery metrics from Jira changelogs.

No inference model used. Every number is arithmetic on status (and sprint)
transitions.
"""

import datetime as dt
import statistics


DONE_NAMES = {"done", "closed", "resolved", "released"}
IN_FLIGHT_NAMES = {"in progress", "in review", "in development",
                   "code review", "review"}


def _name(value):
    return (value or "").strip().lower()


def is_done_name(value):
    text = _name(value)
    return text in DONE_NAMES or text.endswith(" done")


def is_in_flight_name(value):
    text = _name(value)
    return text in IN_FLIGHT_NAMES or "progress" in text or "review" in text


def transition_category(transition):
    """`done`, `indeterminate`, `new`, or "" for one status transition.

    `to_category` wins. It is stamped from the project's status list, so a
    status named Complete is done without being in the English name list.
    The name lists are the fallback when that stamp is missing.
    """
    category = (transition.get("to_category") or "").strip().lower()
    if category in ("done", "indeterminate", "new"):
        return category
    if is_done_name(transition.get("to")):
        return "done"
    if is_in_flight_name(transition.get("to")):
        return "indeterminate"
    return ""


def _when_date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def first_in_flight(issue):
    """When the issue first entered an in-flight status."""
    for tr in issue.get("transitions") or []:
        if tr.get("field") == "status" and transition_category(tr) == "indeterminate":
            return _when_date(tr.get("when"))
    return None


def done_on(issue):
    """The date the issue first reached Done, or None."""
    for tr in issue.get("transitions") or []:
        if tr.get("field") == "status" and transition_category(tr) == "done":
            return _when_date(tr.get("when"))
    if (issue.get("status_category") or "").lower() == "done":
        return _when_date(issue.get("updated"))
    if is_done_name(issue.get("status")):
        return _when_date(issue.get("updated"))
    return None


def cycle_days(issue):
    """First in-flight to first Done, in whole days. None if either is missing."""
    start = first_in_flight(issue)
    end = done_on(issue)
    if not start or not end or end < start:
        return None
    return (end - start).days


def iso_week(day):
    iso = day.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def week_start(day):
    return day - dt.timedelta(days=day.weekday())


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (p / 100.0)
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] + (ordered[hi] - ordered[lo]) * frac


def throughput_by_week(issues, weeks, today=None):
    """[{week, start, done}, ...] oldest first, including empty weeks."""
    today = today or dt.date.today()
    start = week_start(today) - dt.timedelta(weeks=weeks - 1)
    buckets = []
    for i in range(weeks):
        ws = start + dt.timedelta(weeks=i)
        we = ws + dt.timedelta(days=6)
        buckets.append({"week": iso_week(ws), "start": ws.isoformat(),
                        "end": we.isoformat(), "done": 0, "points": 0})
    index = {b["week"]: b for b in buckets}
    for issue in issues:
        when = done_on(issue)
        if not when or when < start or when > today:
            continue
        bucket = index.get(iso_week(when))
        if not bucket:
            continue
        bucket["done"] += 1
        bucket["points"] += story_points(issue)
    return buckets


def cycle_summary(issues):
    values = [d for d in (cycle_days(i) for i in issues) if d is not None]
    if not values:
        return {"n": 0, "median": None, "p85": None}
    return {
        "n": len(values),
        "median": int(round(statistics.median(values))),
        "p85": int(round(percentile(values, 85))),
    }


def _is_epic_type(issue, epic_types=("Epic",)):
    names = [str(t).lower() for t in epic_types]
    return (issue.get("issuetype") or "").lower() in names


def aging_wip(issues, today=None, limit=8, epic_types=("Epic",)):
    today = today or dt.date.today()
    rows = []
    for issue in issues:
        if _is_epic_type(issue, epic_types):
            continue
        if (issue.get("status_category") or "").lower() == "done":
            continue
        if is_done_name(issue.get("status")):
            continue
        category = (issue.get("status_category") or "").lower()
        if category not in ("indeterminate",) and not is_in_flight_name(issue.get("status")):
            continue
        started = first_in_flight(issue) or _when_date(issue.get("updated"))
        if not started:
            continue
        age = (today - started).days
        rows.append({
            "key": issue.get("key"),
            "url": issue.get("url") or "",
            "summary": issue.get("summary") or "",
            "status": issue.get("status"),
            "age": age,
            "assignee": issue.get("assignee") or "Unassigned",
        })
    rows.sort(key=lambda r: (-r["age"], r.get("key") or ""))
    return rows[:limit], len(rows)


def _sprint_tokens(value):
    """Comma-separated changelog values, as exact tokens."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        parts = value
    else:
        parts = str(value).split(",")
    return [str(part).strip() for part in parts if str(part).strip()]


def _added_to_sprint(transition, sprint):
    """True when this changelog row pulled `sprint` in.

    Sprint ids are exact. A name is an exact token of the comma-separated
    list, so Sprint 42 does not match Sprint 421. Ids win when the changelog
    recorded them.
    """
    sprint_id = str((sprint or {}).get("id") or "").strip()
    to_ids = _sprint_tokens(transition.get("to_id"))
    from_ids = _sprint_tokens(transition.get("from_id"))
    if sprint_id and (to_ids or from_ids):
        return sprint_id in to_ids and sprint_id not in from_ids
    name = (sprint.get("name") or "").strip().lower()
    if not name:
        return False
    to_names = [part.lower() for part in _sprint_tokens(transition.get("to"))]
    from_names = [part.lower() for part in _sprint_tokens(transition.get("from"))]
    return name in to_names and name not in from_names


def sprint_scope_change(issues, sprint):
    """Items added to the sprint after it started."""
    if not sprint or not sprint.get("start"):
        return {"added": 0, "keys": []}
    start = _when_date(sprint.get("start"))
    if not start:
        return {"added": 0, "keys": []}
    keys = []
    for issue in issues:
        for tr in issue.get("transitions") or []:
            if tr.get("field") != "sprint":
                continue
            when = _when_date(tr.get("when"))
            if when and when > start and _added_to_sprint(tr, sprint):
                keys.append(issue.get("key"))
                break
    return {"added": len(keys), "keys": keys}


def _removed_from_sprint(transition, sprint):
    """True when this changelog row took `sprint` off the issue."""
    sprint_id = str((sprint or {}).get("id") or "").strip()
    to_ids = _sprint_tokens(transition.get("to_id"))
    from_ids = _sprint_tokens(transition.get("from_id"))
    if sprint_id and (to_ids or from_ids):
        return sprint_id in from_ids and sprint_id not in to_ids
    name = ((sprint or {}).get("name") or "").strip().lower()
    if not name:
        return False
    to_names = [part.lower() for part in _sprint_tokens(transition.get("to"))]
    from_names = [part.lower() for part in _sprint_tokens(transition.get("from"))]
    return name in from_names and name not in to_names


def _in_window(when, start, end):
    if not when or not start:
        return False
    if when < start:
        return False
    if end and when > end:
        return False
    return True


def sprint_window_changes(issues, sprint, start, end):
    """Sprint-field adds and removals whose changelog date is inside the window.

    `created` is an add for an issue created inside the window. `pulled` is
    an add for an issue that already existed. A status change is not a removal.
    """
    start = _when_date(start)
    end = _when_date(end)
    created, pulled, left = [], [], []
    if not sprint or not start:
        return {"created": created, "pulled": pulled, "left": left}
    for issue in issues or []:
        added_on = None
        removed_on = None
        for tr in issue.get("transitions") or []:
            if tr.get("field") != "sprint":
                continue
            when = _when_date(tr.get("when"))
            if not _in_window(when, start, end):
                continue
            if _added_to_sprint(tr, sprint):
                added_on = when
            if _removed_from_sprint(tr, sprint):
                removed_on = when
        if added_on:
            born = _when_date(issue.get("created"))
            bucket = created if born and _in_window(born, start, end) else pulled
            bucket.append(issue.get("key"))
        if removed_on:
            left.append(issue.get("key"))
    return {"created": created, "pulled": pulled, "left": left}


def sprint_snapshot(issues, sprint, epic_types=("Epic",)):
    """Open-sprint numbers from the changelog the metrics fetch already has.

    Forecast is points on issues that were in the sprint at the start.
    Done is points that reached Done on or after the start, including work
    added later. Added is points on issues pulled in after the start.
    Carried in is a count of items that already existed before the start
    and were still in the sprint then.
    """
    sprint = sprint or {}
    start = _when_date(sprint.get("start"))
    added = sprint_scope_change(issues, sprint)
    added_keys = set(added["keys"])
    forecast = 0.0
    done_points = 0.0
    added_points = 0.0
    carried = 0
    for issue in issues or []:
        if _is_epic_type(issue, epic_types):
            continue
        points = story_points(issue)
        finished = done_on(issue)
        created = _when_date(issue.get("created"))
        if start and finished and finished < start:
            continue
        if issue.get("key") in added_keys:
            added_points += points
        else:
            forecast += points
            if start and created and created < start:
                carried += 1
        if finished and (not start or finished >= start):
            done_points += points
    completed = []
    unfinished = []
    for issue in issues or []:
        if _is_epic_type(issue, epic_types):
            continue
        finished = done_on(issue)
        if start and finished and finished < start:
            continue
        card = {
            "key": issue.get("key") or "",
            "url": issue.get("url") or "",
            "summary": issue.get("summary") or "",
            "epic": issue.get("epic") or issue.get("parent") or "",
            "points": issue.get("story_points") or 0,
        }
        if finished and (not start or finished >= start):
            completed.append(card)
        elif not finished:
            unfinished.append(card)
    carried_out = [card for card in unfinished if card["key"] not in added_keys]
    epics = []
    for card in completed:
        epic = card.get("epic")
        if epic and epic not in epics:
            epics.append(epic)
    return {
        "name": sprint.get("name") or "",
        "goal": (sprint.get("goal") or "").strip(),
        "forecast": forecast,
        "done": done_points,
        "added_points": added_points,
        "added": added["added"],
        "carried": carried,
        "completed": completed,
        "unfinished": unfinished,
        "carried_out": carried_out,
        "epics": epics,
        "start": start.isoformat() if start else None,
        "end": (_when_date(sprint.get("end")).isoformat()
                if _when_date(sprint.get("end")) else None),
    }


def forecast_accuracy(issues, sprint):
    """Story points Done during the sprint vs points still/was in the sprint.

    Forecast is the sum of points on issues that currently look like sprint
    work (open sprint membership, or Done during the sprint). Done is the
    subset that reached Done on or after the sprint start.
    """
    start = _when_date((sprint or {}).get("start"))
    forecast = 0
    done = 0
    in_sprint = 0
    for issue in issues:
        points = issue.get("story_points")
        if not isinstance(points, (int, float)) or points <= 0:
            points = 0
        finished = done_on(issue)
        in_open = True  # caller already scoped to the workstream
        if start and finished and finished < start:
            continue
        in_sprint += 1
        forecast += points
        if finished and (not start or finished >= start):
            done += points
    return {"forecast": forecast, "done": done, "items": in_sprint}


def story_points(issue):
    """Story points on one issue. Zero when the field is blank or not a number."""
    points = (issue or {}).get("story_points")
    if isinstance(points, bool) or not isinstance(points, (int, float)) or points <= 0:
        return 0
    return points


def cadence_days(sprint):
    """Length of one sprint in days, from its planned start to its planned end."""
    start = _when_date((sprint or {}).get("start"))
    end = _when_date((sprint or {}).get("end"))
    if not start or not end or end <= start:
        return None
    return (end - start).days


def landing_date(open_count, weekly_rate, today=None):
    """Calendar date: remaining items at one weekly rate."""
    today = today or dt.date.today()
    if not weekly_rate or weekly_rate <= 0 or open_count <= 0:
        return None
    weeks = open_count / weekly_rate
    return today + dt.timedelta(days=int(round(weeks * 7)))


def landing_span(open_count, weekly_counts, today=None):
    """Early and late landing dates from the spread of weekly throughput.

    The middle date is the mean rate. One standard deviation faster is the
    early date, and one standard deviation slower is the late date. When the
    slow rate is not positive, `open_ended` is true and there is no late date.
    """
    today = today or dt.date.today()
    counts = list(weekly_counts or [])
    if open_count <= 0 or not counts:
        return None
    rate = sum(counts) / len(counts)
    if rate <= 0:
        return None
    spread = statistics.stdev(counts) if len(counts) > 1 else 0.0
    early = landing_date(open_count, rate + spread, today=today)
    mid = landing_date(open_count, rate, today=today)
    slow = rate - spread
    if slow > 0:
        late = landing_date(open_count, slow, today=today)
        open_ended = False
    else:
        late = None
        open_ended = spread > 0
    if late and early and late < early:
        early, late = late, early
    return {
        "early": early,
        "late": late,
        "mid": mid,
        "open_ended": open_ended,
        "stdev": round(spread, 2),
    }


def summarise_stream(issues, weeks, sprints=None, today=None, epic_types=("Epic",)):
    """One workstream's metrics bundle."""
    today = today or dt.date.today()
    sprints = sprints or []
    buckets = throughput_by_week(issues, weeks, today=today)
    counts = [b["done"] for b in buckets]
    rate = (sum(counts) / weeks) if weeks else 0
    points_rate = (sum(b["points"] for b in buckets) / weeks) if weeks else 0
    open_items = [i for i in issues
                  if not _is_epic_type(i, epic_types)
                  and (i.get("status_category") or "").lower() != "done"
                  and not is_done_name(i.get("status"))]
    aging, aging_total = aging_wip(issues, today=today, epic_types=epic_types)
    sprint = sprints[0] if sprints else None
    done_total = sum(counts)
    return {
        "throughput": buckets,
        "weekly_rate": round(rate, 2),
        "weekly_points": round(points_rate, 2),
        "cycle": cycle_summary(issues),
        "aging": aging,
        "aging_total": aging_total,
        "scope_change": sprint_scope_change(issues, sprint),
        "accuracy": forecast_accuracy(issues, sprint),
        "open": len(open_items),
        "open_points": sum(story_points(i) for i in open_items),
        "landing": (landing_span(len(open_items), counts, today=today)
                    if done_total >= 3 else None),
        "cadence_days": cadence_days(sprint),
        "sprint": (sprint or {}).get("name"),
    }
