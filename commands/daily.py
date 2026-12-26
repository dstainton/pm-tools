"""`pm daily` — the Daily Scrum movement snapshot.

Answers the two questions the Daily Scrum actually needs, per workstream:

  * What MOVED since yesterday?  (status transitions from the Jira changelog:
    "To Do -> In Progress", "In Review -> Done", and so on)
  * What is IN PROGRESS right now, and who owns it?

No model needed — this is all facts straight from Jira, so it is fast and
trustworthy. Run it a few minutes before the Daily Scrum.

  pm daily                    Yesterday's movement + today's WIP.
  pm daily --days 3           Widen the "moved" window (e.g. after a weekend).
  pm daily --by workstream    Group WIP by workstream instead of by owner.
  pm daily --print            Also echo the snapshot to the terminal.

Scope it like any command:  pm daily --workstream SDX

What counts as "moved" and "in progress" comes from the `daily_moved` and
`daily_wip` scopes in config — plain options, no JQL. The movement window
is `daily.lookback_days` (default 1); --days overrides it for one run.
"""

import datetime as dt

from core import artifacts
from core import comments, output, sources, terminal, workstreams


def _fmt_when(when):
    """A friendly 'today 09:12' / 'Mon 14:03' style stamp."""
    now = dt.datetime.now(dt.timezone.utc)
    local = when.astimezone()
    if when.date() == now.date():
        return f"today {local:%H:%M}"
    if (now.date() - when.date()).days == 1:
        return f"yesterday {local:%H:%M}"
    return f"{local:%a %H:%M}"


def _moved_jql(cfg, ws, days):
    """Resolve the workstream scope for recent movement."""
    return workstreams.scope_jql(cfg, ws, "daily_moved", days=days)


def build_markdown(cfg, results, days, group_by):
    from core import blocked
    today = dt.date.today().isoformat()
    window = "since yesterday" if days == 1 else f"in the last {days} days"
    lines = [
        "# Daily Scrum",
        f"_Movement {window}, and work in progress now. "
        f"Generated {today} — facts from Jira — no inference model used._",
        "",
    ]

    # Summary line across workstreams.
    lines.append("## Summary")
    lines.append("")
    from core import products as product_core
    show_product = bool(product_core.listed_products(cfg))
    if show_product:
        lines.append("| Product | Workstream | Moved | In progress |")
        lines.append("|---------|-----------|------:|------------:|")
    else:
        lines.append("| Workstream | Moved | In progress |")
        lines.append("|-----------|------:|------------:|")
    tot_moved = tot_wip = 0
    for ws, moved, wip in results:
        if show_product:
            lines.append(f"| {product_core.product_abbrev_of(ws)} | "
                         f"{ws['abbrev']} | {len(moved)} | {len(wip)} |")
        else:
            lines.append(f"| {ws['abbrev']} | {len(moved)} | {len(wip)} |")
        tot_moved += len(moved)
        tot_wip += len(wip)
    if show_product:
        lines.append(f"| | **Total** | **{tot_moved}** | **{tot_wip}** |")
    else:
        lines.append(f"| **Total** | **{tot_moved}** | **{tot_wip}** |")
    lines.append("")

    for ws, moved, wip in results:
        lines.append(f"## {ws['name']} ({ws['abbrev']})")
        lines.append("")

        # --- What moved ---------------------------------------------------
        lines.append(f"### Moved {window}")
        lines.append("")
        if not moved:
            lines.append("_No transitions returned. Other work may have occurred._")
        else:
            for m in moved:
                last = m["transitions"][-1]
                # If several hops happened, show first-from -> last-to.
                first_from = m["transitions"][0]["from"]
                to = last["to"]
                arrow = f"{first_from} → {to}"
                who = f" by {last['who']}" if last["who"] else ""
                when = _fmt_when(last["when"])
                lines.append(
                    f"- **[{m['key']}]({m['url']})** {sources.short(m['summary'], 80)} "
                    f"— {arrow}{who} ({when})")
                for line in m.get("comments") or []:
                    lines.append(f"  - {line}")
        lines.append("")

        # --- In progress now ----------------------------------------------
        impediments = [c for c in wip if blocked.is_blocked(c, cfg)]
        lines.append("### Confirmed blocker markers in retrieved work in progress")
        missing = sum(blocked.unavailable(c, cfg) for c in wip)
        if impediments:
            lines.append(", ".join(c["key"] for c in impediments))
        elif not any(blocked.names(cfg)):
            lines.append("Blocker markers disabled.")
        elif not missing:
            lines.append("None returned. Check coverage with the team.")
        if missing:
            lines.append(f"Blocker check unavailable for {missing} cards. Check the missing fields.")
        lines.append("")
        lines.append("### In progress now")
        lines.append("")
        if not wip:
            lines.append("_No work in progress returned._")
            lines.append("")
            continue

        if group_by == "workstream":
            for c in wip:
                lines.append(
                    f"- **[{c['key']}]({c['url']})** "
                    f"{sources.short(c['summary'], 80)} — {c['assignee']}")
        else:  # group by assignee (default)
            by_person = {}
            for c in wip:
                by_person.setdefault(c["assignee"], []).append(c)
            for person in sorted(by_person):
                lines.append(f"**{person}**")
                for c in by_person[person]:
                    lines.append(
                        f"- [{c['key']}]({c['url']}) "
                        f"{sources.short(c['summary'], 80)}")
                lines.append("")
        lines.append("")

    return "\n".join(lines)


def lookback(cfg, args):
    """--days for this run, else `daily.lookback_days`, else 1."""
    days = getattr(args, "days", None)
    if days is None:
        days = (cfg.get("daily") or {}).get("lookback_days") or 1
    days = int(days)
    if days < 1:
        raise SystemExit("--days must be 1 or more.")
    return days


def run(cfg, args):
    days = lookback(cfg, args)
    group_by = getattr(args, "by", "assignee")

    print(f"Jira movement over {days} day(s). Missing reads or capped searches can omit work.")
    limits = set()
    cfg = dict(cfg, jira=dict(cfg["jira"], _report_limits=limits))
    results = []
    for ws in cfg["_workstreams"]:
        from core import progress
        progress.start(f"Daily Scrum: {ws['name']} ({ws['abbrev']})")

        moved_jql = _moved_jql(cfg, ws, days)
        wip_jql = workstreams.scope_jql(cfg, ws, "daily_wip")

        moved = sources.fetch_jira_changelog(cfg["jira"], moved_jql, days) \
            if moved_jql else []
        # The card already moved inside this window. Mark it current so the
        # comment reader asks for it; the cutoff still drops older comments.
        now = dt.datetime.now(dt.timezone.utc)
        cutoff = now - dt.timedelta(days=days)
        for card in moved:
            card["updated"] = now.isoformat()
        comments.attach(cfg, cfg.get("jira") or {}, moved, cutoff)
        wip = sources.fetch_jira_cards(cfg["jira"], wip_jql) if wip_jql else []

        print(f"  {len(moved)} moved, {len(wip)} in progress.")
        results.append((ws, moved, wip))

    from commands import ready
    from core import window
    from core import progress
    progress.start("Checking active Sprint context")
    context = []
    for project in sorted({workstreams.project_of(cfg, ws) for ws, _, _ in results}):
        try:
            sprints = sources.fetch_active_sprints(cfg["jira"], project)
        except Exception:
            sprints = []
            limits.add("active Sprint")
        if not sprints:
            context.append(f"{project}: no active Sprint verified.")
        if len(sprints) > 1:
            context.append(f"{project} has multiple Sprint records. Confirm the team’s Sprint.")
        from core import locations
        for sprint in sprints:
            label = locations.sprint(cfg, sprint, markdown=True)
            context.append(f"{project} | {label} | {window.currency(sprint)} | "
                           f"{sprint.get('start') or '?'} to {sprint.get('end') or '?'} | "
                           f"Recorded goal: {sprint.get('goal') or 'unavailable'}")
    report = ready.coverage(limits) + "\n".join(context) + "\n" + build_markdown(cfg, results, days, group_by)
    report += ("\n## Discuss with the team\nWho can help with blockers? What changed against the Sprint goal? "
               "Check missing work and unobserved transitions before drawing conclusions.\n")
    out_path = output.place(
        cfg, f"daily_{dt.date.today().isoformat()}.md",
        getattr(args, "out", None))
    out_path = artifacts.save(cfg, args, out_path, report)
    from core import locations
    print("\nDone. Daily Scrum written to: " + locations.file(out_path, getattr(args, "plain", False)))

    if getattr(args, "print", True):
        print()
        terminal.show(report, args)
