"""`pm metrics` — portfolio health from the changelog.

Deterministic. No inference model used. Per product and workstream: throughput,
story points, cycle time, aging work in progress, sprint scope change,
forecast accuracy, and a landing date plus or minus the weekly-rate spread.
"""

import datetime as dt
import json
import sys

from core import artifacts
from core import fiscal
from core import metrics as core
from core import output
from core import products as product_core
from core import progress, render as render_core, sources, statuses, terminal, window, workstreams


def _history(cfg, project, jql):
    issues = sources.fetch_jira_history(cfg["jira"], jql) if jql else []
    index, _detail = statuses.load_index(cfg["jira"], project)
    return statuses.annotate(issues, index)


def year_end_of(cfg):
    """The configured month-day, or 31 March."""
    block = cfg.get("metrics") if isinstance(cfg.get("metrics"), dict) else {}
    return fiscal.canonical(block.get("year_end") or "03-31")


def settings(cfg, args=None):
    block = cfg.get("metrics") if isinstance(cfg.get("metrics"), dict) else {}
    weeks = getattr(args, "weeks", None) if args is not None else None
    if weeks is None:
        weeks = block.get("weeks", 8)
    return {"weeks": max(1, int(weeks or 8)), "year_end": year_end_of(cfg)}


def _mark_estimates(row, issues):
    # Keep numeric fields for existing JSON readers. Report whether the sums
    # can be interpreted as totals instead of just observed values.
    if any(issue.get("estimate_unverified") for issue in issues):
        row["estimate_unverified"] = True


def _points(row, value, places=0):
    if row.get("estimate_unverified"):
        return "Unverified"
    return f"{value or 0:.{places}f}"


def gather(cfg, weeks, today=None):
    today = today or dt.date.today()
    streams = cfg.get("_workstreams") or []
    groups = product_core.group_workstreams(cfg, streams)
    out = []
    seen_projects = {}
    seen = 0
    for product, group in groups:
        product_rows = []
        for ws in group:
            seen += 1
            progress.start(progress.numbered(
                seen, len(streams),
                f"Measuring {ws.get('name')} ({ws.get('abbrev')})"))
            project = workstreams.project_of(cfg, ws)
            if project and project not in seen_projects:
                seen_projects[project] = sources.fetch_active_sprints(
                    cfg["jira"], project)
            jql = workstreams.scope_jql(
                cfg, ws, "lint", overrides={"status": "any", "sprint": "any"})
            issues = _history(cfg, project, jql)
            bundle = core.summarise_stream(
                issues, weeks, sprints=seen_projects.get(project) or [],
                today=today,
                epic_types=workstreams.membership_settings(cfg)["epic_types"])
            _mark_estimates(bundle, issues)
            bundle["workstream"] = ws.get("abbrev")
            bundle["workstream_name"] = ws.get("name")
            product_rows.append(bundle)
        out.append((product, product_rows))
    progress.finish()
    return out


def _as_date(value):
    if not value:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _fmt_date(value, today=None):
    today = today or dt.date.today()
    value = _as_date(value)
    if not value:
        return "—"
    return fiscal.format_day(value, with_year=value.year != today.year)


def _count_text(value):
    """A whole number when it is within 0.05 of one, otherwise one decimal."""
    nearest = round(value)
    if abs(value - nearest) <= 0.05:
        return str(int(nearest))
    return f"{value:.1f}"


def _sprint_clause(shown, band, today, cadence, open_ended):
    """Sprints from today at the open sprint's length, plus or minus the same band."""
    if not cadence or cadence <= 0 or not shown:
        return ""
    centre = (shown - today).days / cadence
    if open_ended:
        noun = "sprint" if abs(centre - 1) <= 0.05 else "sprints"
        return f" · {_count_text(centre)} {noun} or more"
    half = band / cadence
    if half <= 0.05:
        noun = "sprint" if abs(centre - 1) <= 0.05 else "sprints"
        return f" · {_count_text(centre)} {noun}"
    return f" · {_count_text(centre)} ± {_count_text(half)} sprints"


def _landing_cell(row, year_end, today):
    """The mean landing date, plus or minus the spread, and the same window in sprints.

    The day band is the larger of the two gaps from the mean date to the
    fast and slow dates, so the stated range covers both. When the slow
    rate is not positive, the cell is the mean date or later.
    """
    span = row.get("landing")
    if not span:
        return "—"
    if isinstance(span, (dt.date, dt.datetime, str)):
        shown = _as_date(span)
        early = late = shown
        open_ended = False
    else:
        early = _as_date(span.get("early"))
        late = _as_date(span.get("late"))
        shown = _as_date(span.get("mid")) or early
        open_ended = bool(span.get("open_ended")) or late is None
    if not shown:
        return "—"
    if open_ended:
        band = 0
        text = f"{_fmt_date(shown, today)} or later"
        ref = fiscal.span_label(shown, shown, year_end)
    else:
        band = 0
        if early and late:
            band = max(abs((shown - early).days), abs((late - shown).days))
        if band > 0:
            text = f"{_fmt_date(shown, today)} ± {band} d"
        else:
            text = _fmt_date(shown, today)
        ref = fiscal.span_label(early or shown, late or shown, year_end)
    clause = _sprint_clause(
        shown, band, today, row.get("cadence_days"), open_ended)
    return f"{text} ({ref}){clause}"


def _window_start(groups, weeks, today):
    for _product, rows in groups:
        for row in rows:
            buckets = row.get("throughput") or []
            if buckets and buckets[0].get("start"):
                found = _as_date(buckets[0]["start"])
                if found:
                    return found
    return core.week_start(today) - dt.timedelta(weeks=max(weeks, 1) - 1)


def _facts_line(groups, weeks, year_end, today):
    start = _window_start(groups, weeks, today)
    ref = fiscal.span_label(start, today, year_end)
    noun = "week" if weeks == 1 else "weeks"
    return (f"_Last {weeks} {noun} ({ref}). "
            f"Facts from the changelog — no inference model used._")


def _fiscal_line(year_end, today):
    close = fiscal.next_year_end(today, year_end)
    period = fiscal.period_containing(today, year_end)
    ended = fiscal.format_day(close, with_year=True)
    return (f"_{fiscal.year_tag(close.year)} ends {ended}. "
            f"This quarter is {fiscal.period_phrase(period)}._")


def _landing_note():
    return ("_Landing is the mean date, plus or minus one standard deviation "
            "of the weekly rate, and the same window in sprints at the open "
            "sprint's length. It is a projection, not a commitment. "
            "It is shown after three items finish in the window._")


def render(groups, weeks, year_end="03-31", today=None):
    today = today or dt.date.today()
    year_end = fiscal.canonical(year_end)
    lines = [
        "# Delivery metrics",
        _facts_line(groups, weeks, year_end, today),
        _fiscal_line(year_end, today),
        _landing_note(),
        "",
    ]
    for product, rows in groups:
        lines.append(f"## {product.get('name')} ({product.get('abbrev')})")
        lines.append("")
        lines.append("| Workstream | Completed issues/week | Completed points/week | "
                     "Cycle time (median / p85, days) | Open issues | Open points | Landing (projection) | "
                     "Issues added | Delivered / forecast points |")
        lines.append("|-----------|------------:|--------------:|"
                     "------------------:|-----:|---------:|--------:|"
                     "------------:|-------------:|")
        for row in rows:
            cycle = row["cycle"]
            cycle_txt = ("—" if not cycle["n"]
                         else f"{cycle['median']} / {cycle['p85']}")
            rate = f"{row['weekly_rate']:.1f}"
            points = _points(row, row.get("weekly_points"), 1)
            landing = _landing_cell(row, year_end, today)
            added = row["scope_change"]["added"]
            acc = row["accuracy"]
            forecast = ("Unverified" if row.get("estimate_unverified")
                        else f"{acc['done']:.0f} / {acc['forecast']:.0f}")
            lines.append(
                f"| {row['workstream']} | {rate} | {points} | {cycle_txt} | "
                f"{row['open']} | {_points(row, row.get('open_points'))} | "
                f"{landing} | {added} | {forecast} |")
        lines.append("")
        for row in rows:
            if not row["aging"]:
                continue
            lines.append(f"Aging in {row['workstream']} "
                         f"({len(row['aging'])} of {row['aging_total']})")
            lines.append("")
            for item in row["aging"]:
                key = render_core.markdown_link(item["key"], item.get("url"))
                lines.append(
                    f"- {key} {item['status']}, {item['age']} days — "
                    f"{item['summary']}")
            lines.append("")
        weeks_row = rows[0]["throughput"] if rows else []
        if weeks_row:
            lines.append("Throughput by week")
            names = []
            for row in rows:
                names.append("Completed issues")
                names.append("Completed points")
            header = "| Week | Quarter | " + " | ".join(names) + " |"
            lines.append(header)
            lines.append("|------|---------|" + "|".join(["------:"] * len(names)) + "|")
            for i, bucket in enumerate(weeks_row):
                day = _as_date(bucket.get("end")) or _as_date(bucket.get("start")) or today
                cells = [bucket["week"], fiscal.period_label(
                    fiscal.period_containing(day, year_end))]
                for row in rows:
                    cells.append(str(row["throughput"][i]["done"]))
                    cells.append(_points(row, row["throughput"][i].get("points")))
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
    return "\n".join(lines)


def render_headline(groups, weeks, year_end="03-31", today=None):
    """Leadership delivery table: rate, points, cycle, open, and a projection."""
    today = today or dt.date.today()
    year_end = fiscal.canonical(year_end)
    lines = ["## Delivery", ""]
    lines.append(_fiscal_line(year_end, today))
    lines.append(_landing_note())
    lines.append("")
    for product, rows in groups:
        lines.append(f"### {product.get('name')} ({product.get('abbrev')})")
        lines.append("")
        lines.append("| Workstream | Completed issues/week | Completed points/week | "
                     "Median cycle time (days) | Open issues | Open points | "
                     "Landing (projection) |")
        lines.append("|------------|------------:|--------------:|"
                     "---------------:|-----:|---------:|"
                     "----------------------|")
        for row in rows:
            cycle = row["cycle"]
            cycle_txt = "—" if not cycle["n"] else f"{cycle['median']}"
            landing = _landing_cell(row, year_end, today)
            lines.append(
                f"| {row['workstream']} | {row['weekly_rate']:.1f} | "
                f"{_points(row, row.get('weekly_points'), 1)} | {cycle_txt} | "
                f"{row['open']} | {_points(row, row.get('open_points'))} | {landing} |")
        lines.append("")
    return "\n".join(lines)


def render_pulse(groups, weeks, year_end="03-31", today=None):
    """Short delivery note for a report. Full tables stay on `pm metrics`."""
    today = today or dt.date.today()
    year_end = fiscal.canonical(year_end)
    lines = [
        "## Delivery pulse",
        "",
        "_Done per week, story points per week, median cycle time, and open count. "
        "A landing date is the mean weekly rate, plus or minus one standard "
        "deviation, and the same window in sprints. It is not a commitment._",
        "",
        _fiscal_line(year_end, today),
        "",
    ]
    lines.append("| Workstream | Completed issues/week | Completed points/week | "
                 "Median cycle time (days) | Open issues | Open points | Landing (projection) |")
    lines.append("|------------|------------:|--------------:|"
                 "---------------:|-----:|---------:|----------------------|")
    for _product, rows in groups:
        for row in rows:
            cycle = row["cycle"]
            cycle_txt = "—" if not cycle["n"] else f"{cycle['median']}"
            landing = _landing_cell(row, year_end, today)
            lines.append(
                f"| {row['workstream']} | {row['weekly_rate']:.1f} | "
                f"{_points(row, row.get('weekly_points'), 1)} | {cycle_txt} | "
                f"{row['open']} | {_points(row, row.get('open_points'))} | {landing} |")
    lines.append("")
    return "\n".join(lines)


def _sprint_fiscal_line(groups, year_end):
    start = end = None
    for _product, rows in groups:
        for row in rows:
            found = _as_date(row.get("start"))
            finish = _as_date(row.get("end"))
            if found and (start is None or found < start):
                start = found
            if finish and (end is None or finish > end):
                end = finish
    if not start:
        return ""
    ref = fiscal.span_label(start, end or start, year_end)
    return f"_{ref}._"


def _currency_lines(groups):
    notes = dict.fromkeys(row["currency"] for _, rows in groups for row in rows if row.get("currency"))
    return [line for note in notes for line in (note, "")]


def render_sprint_context(sprint_name, groups, year_end="03-31"):
    """Sprint delivery for a developer report. No portfolio forecast."""
    year_end = fiscal.canonical(year_end)
    lines = ["## Open Sprint records", ""]
    if sprint_name:
        lines.append(f"_{sprint_name}_")
        lines.append("")
    lines.extend(_currency_lines(groups))
    fiscal_line = _sprint_fiscal_line(groups, year_end)
    if fiscal_line:
        lines.append(fiscal_line)
        lines.append("")
    lines.append("| Workstream | Planned points at start | Completed points | Points added | "
                 "Carried-in issues | Unfinished issues |")
    lines.append("|-----------|------------------:|----------:|------:|"
                 "-----------:|-----------:|")
    any_sprint = False
    for _product, rows in groups:
        for row in rows:
            if row.get("forecast") is None:
                lines.append(f"| {row.get('workstream')} | — | — | — | — | — |")
                continue
            any_sprint = True
            unfinished = len(row.get("unfinished") or [])
            lines.append(
                f"| {row.get('workstream')} | {_points(row, row['forecast'])} | "
                f"{_points(row, row['done'])} | {_points(row, row['added_points'])} | "
                f"{row['carried']} | {unfinished} |")
    lines.append("")
    if not any_sprint:
        lines.append("_No single open Sprint verified._")
        lines.append("")
    return "\n".join(lines)


def as_json(groups, weeks):
    payload = {"weeks": weeks, "products": []}
    for product, rows in groups:
        payload["products"].append({
            "abbrev": product.get("abbrev"),
            "name": product.get("name"),
            "workstreams": rows,
        })
    return payload


def gather_sprint(cfg):
    """One row per workstream for the project's open sprint."""
    streams = cfg.get("_workstreams") or []
    groups = product_core.group_workstreams(cfg, streams)
    seen = {}
    out = []
    sprint_name = ""
    for product, group in groups:
        rows = []
        for ws in group:
            project = workstreams.project_of(cfg, ws)
            if project not in seen:
                sprints = (sources.fetch_active_sprints(cfg["jira"], project)
                           if project else [])
                seen[project] = sprints
            candidates = seen[project]
            sprint = candidates[0] if len(candidates) == 1 else None
            if sprint and not sprint_name:
                sprint_name = sprint.get("name") or ""
            if not sprint:
                rows.append({
                    "workstream": ws.get("abbrev"),
                    "name": "",
                    "forecast": None,
                    "currency": (f"{project} has multiple open Sprints. Confirm the team’s selection."
                                 if candidates else f"No active Sprint verified for {project}."),
                })
                continue
            jql = workstreams.scope_jql(
                cfg, ws, "lint",
                overrides={"status": "any", "sprint": "open"})
            issues = _history(cfg, project, jql)
            snap = core.sprint_snapshot(issues, sprint)
            _mark_estimates(snap, issues)
            snap["currency"] = f"{project} | {sprint.get('name')} | {window.currency(sprint)}"
            if window.calendar_state(sprint) != "current":
                snap["currency"] += ". Confirm the current goal with the team."
            snap["goal"] = (sprint.get("goal") or "").strip()
            snap["workstream"] = ws.get("abbrev")
            rows.append(snap)
        out.append((product, rows))
    return sprint_name, out


def _sprint_cards(rows, field, limit=12):
    cards = []
    for row in rows:
        for card in row.get(field) or []:
            cards.append(card)
    return cards[:limit], len(cards)


def _card_ref(card):
    return render_core.markdown_link(card.get("key"), card.get("url"))


def render_sprint(sprint_name, groups, cfg=None, year_end=None):
    """Sprint review: goal, forecast, what finished, and what did not."""
    if year_end is None and isinstance(cfg, dict):
        try:
            year_end = year_end_of(cfg)
        except ValueError:
            year_end = "03-31"
    year_end = fiscal.canonical(year_end or "03-31")
    title = sprint_name or "Open sprint"
    goal = ""
    for _product, rows in groups:
        for row in rows:
            if row.get("goal"):
                goal = row["goal"]
                break
        if goal:
            break
    lines = [
        f"# {title}",
        "_Sprint review. Forecast, delivered, and added figures are story points. "
        "Facts from the changelog — no inference model used. "
        "A forecast is not a commitment._",
        "",
    ]
    lines.extend(_currency_lines(groups))
    fiscal_line = _sprint_fiscal_line(groups, year_end)
    if fiscal_line:
        lines.append(fiscal_line)
        lines.append("")
    if goal:
        lines.append(f"Sprint Goal: {goal}")
        lines.append("")
    any_sprint = False
    for product, rows in groups:
        lines.append(f"## {product.get('name')} ({product.get('abbrev')})")
        lines.append("")
        lines.append("| Workstream | Planned points at start | Completed points | "
                     "Points added after start | Carried-in issues | Carried-out issues |")
        lines.append("|-----------|------------------:|----------:|"
                     "------------------:|-----------:|------------:|")
        for row in rows:
            if row.get("forecast") is None:
                lines.append(f"| {row['workstream']} | — | — | — | — | — |")
                continue
            any_sprint = True
            lines.append(
                f"| {row['workstream']} | {_points(row, row['forecast'])} | "
                f"{_points(row, row['done'])} | {_points(row, row['added_points'])} | "
                f"{row['carried']} | {len(row.get('carried_out') or [])} |")
        lines.append("")
        epics = []
        for row in rows:
            for epic in row.get("epics") or []:
                if epic not in epics:
                    epics.append(epic)
        if epics:
            sample = next((card.get("url") for row in rows
                           for card in (row.get("completed") or []) if card.get("url")), "")
            lines.append("Epics advanced")
            lines.append("")
            for epic in epics:
                lines.append(f"- {render_core.markdown_link(epic, render_core.browse_url(cfg, epic, sample))}")
            lines.append("")
        done_cards, done_n = _sprint_cards(rows, "completed")
        open_cards, open_n = _sprint_cards(rows, "unfinished")
        if done_cards:
            lines.append(f"Completed ({done_n})")
            lines.append("")
            for card in done_cards:
                lines.append(f"- {_card_ref(card)} {card.get('summary') or ''}".rstrip())
            if done_n > len(done_cards):
                lines.append(f"- {done_n - len(done_cards)} more")
            lines.append("")
        if open_cards:
            lines.append(f"Incomplete ({open_n})")
            lines.append("")
            for card in open_cards:
                lines.append(f"- {_card_ref(card)} {card.get('summary') or ''}".rstrip())
            if open_n > len(open_cards):
                lines.append(f"- {open_n - len(open_cards)} more")
            lines.append("")
        if cfg is not None:
            from core import checklist
            items = checklist.definition_items(cfg, product)
            if items:
                lines.append("Definition of Done")
                lines.append("")
                for item in items:
                    lines.append(f"- {item.get('text')}")
                lines.append("")
    if not any_sprint:
        lines.append("_No single open Sprint verified._")
        lines.append("")
    return "\n".join(lines)


def run_sprint(cfg, args):
    print("Measuring the open sprint ...")
    sprint_name, groups = gather_sprint(cfg)
    if getattr(args, "json", False):
        payload = {"sprint": sprint_name, "products": []}
        for product, rows in groups:
            payload["products"].append({
                "abbrev": product.get("abbrev"),
                "name": product.get("name"),
                "workstreams": rows,
            })
        path = output.place(
            cfg, f"sprint_metrics_{dt.date.today().isoformat()}.json",
            getattr(args, "out", None))
        path = artifacts.save(cfg, args, path, json.dumps(payload, indent=2, default=str))
        print(f"\nDone. Sprint metrics written to: {path}")
        return
    text = render_sprint(sprint_name, groups, cfg=cfg, year_end=year_end_of(cfg))
    path = output.place(
        cfg, f"sprint_metrics_{dt.date.today().isoformat()}.md",
        getattr(args, "out", None))
    path = artifacts.save(cfg, args, path, text)
    terminal.show(text, args)
    print(f"\nDone. Sprint metrics written to: {path}")


def run(cfg, args):
    from core import report_profiles
    profile_id = report_profiles.resolve(cfg, args)
    privacy = report_profiles.privacy(profile_id)
    who = privacy
    if privacy == "partner":
        sys.exit("pm metrics has no partner view.")
    if getattr(args, "sprint", False):
        run_sprint(cfg, args)
        return
    opts = settings(cfg, args)
    print(f"Measuring the last {opts['weeks']} weeks ...")
    groups = gather(cfg, opts["weeks"])
    if getattr(args, "json", False):
        path = output.place(
            cfg, f"metrics_{dt.date.today().isoformat()}.json",
            getattr(args, "out", None))
        payload = as_json(groups, opts["weeks"])
        payload["audience"] = who
        path = artifacts.save(cfg, args, path, json.dumps(payload, indent=2, default=str))
        print(f"\nDone. Metrics written to: {path}")
        return
    today = dt.date.today()
    if who == "leadership":
        text = render_headline(
            groups, opts["weeks"], year_end=opts["year_end"], today=today)
    else:
        text = render(groups, opts["weeks"], year_end=opts["year_end"], today=today)
    path = output.place(
        cfg, f"metrics_{dt.date.today().isoformat()}.md",
        getattr(args, "out", None))
    path = artifacts.save(cfg, args, path, text)
    terminal.show(text, args)
    print(f"\nDone. Metrics written to: {path}")
