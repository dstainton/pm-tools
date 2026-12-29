"""Read-only context for the daily screen and private meeting preparation."""

import datetime as dt
import sqlite3
import sys
from pathlib import Path

from commands import inbox, knowledge as knowledge_cli
from core import answers, dependencies, knowledge, knowledge_sources, paths, products, progress, registers


def scoped_registers(cfg, window, previous, *, current_only=False, reserved=None):
    streams = cfg.get("_workstreams", cfg.get("workstreams", []))
    cfg["_products"] = [p for p, group in products.group_workstreams(cfg, streams)]
    progress.start("Checking current register status", hold=not cfg.get("registers"))
    try:
        found, skip = registers.gather(cfg, window, previous, current_only=current_only,
                                       tolerate_errors=True)
        if reserved is not None:
            reserved.update(skip)
        return found
    finally:
        progress.finish()


def notes(cfg, args, *, include_global=False):
    """An untagged note belongs to the whole inbox, never to an inferred product."""
    active = [n for n in inbox._load(cfg)["notes"] if not n.get("dropped")]
    period = getattr(args, "activity_window", None)
    if period:
        from core.window import contains
        active = [n for n in active if any(contains(period, n.get(field)) for field in ("at", "due"))]
    if not (getattr(args, "product", None) or getattr(args, "workstream", None)) and not period:
        return active
    groups = products.group_workstreams(cfg, cfg["_workstreams"])

    def matches(value, item):
        names = {item["abbrev"].casefold(), (item.get("name") or "").casefold()}
        return any(part.strip().casefold() in names for part in value.split(",") if part.strip())

    def visible(note):
        product, stream = note.get("product"), note.get("workstream")
        if not (product or stream):
            return include_global
        for p, group in groups:
            if product and not matches(product, p):
                continue
            if stream and any(matches(stream, w) for w in group):
                return True
            if not stream and product and not getattr(args, "workstream", None):
                return True
        return False

    return [n for n in active if visible(n)]


def snapshot(cfg, args, *, daily_coverage=None):
    """Use the original authorized settings, without operational membership caches."""
    topic = getattr(args, "topic", None)
    progress.start("Checking local topic evidence" if topic else "Checking knowledge freshness")
    try:
        if not (Path(paths.local_dir(cfg)) / "knowledge.sqlite").is_file():
            return "Knowledge unavailable. No snapshot found. Check source freshness in this profile."
        with knowledge.connect(cfg) as db:
            if not topic:
                coverage = knowledge.status(db, cfg, knowledge_sources.configured(cfg))
                refresh = knowledge.last_refresh(db)
                if daily_coverage is not None:
                    daily_coverage.update(coverage)
                    dates = [f"{s} {str(v.get('last_complete') or v.get('started'))[:16]}"
                             for s, v in coverage.items()
                             if v.get("last_complete") or v["status"] == "complete" and v.get("started")]
                    result = "Local knowledge | " + ("last verified UTC " + ", ".join(dates)
                                                   if dates else "No verified scan date.")
                    if refresh and refresh["result"] != "complete":
                        result += " Last refresh " + refresh["result"] + "."
                    return result
                issues = [f"{s} {v['status']}" for s, v in coverage.items() if v["status"] != "complete"]
                if refresh and refresh["result"] != "complete" and issues:
                    issues.append("last refresh " + refresh["result"])
                if not coverage:
                    return "Knowledge unconfigured. Check source freshness in this profile."
                verified = min((v.get("started", "") for v in coverage.values()
                                if v["status"] == "complete"), default="")
                if issues:
                    last = ", ".join(f"{s} {v['last_complete'][:16]}" for s, v in coverage.items()
                                     if v.get("last_complete"))
                    return ("Knowledge incomplete | " + ", ".join(issues)
                            + (" | last verified UTC " + last if last else "")
                            + ". Check source freshness in this profile for recovery.")
                skipped = [s for s, v in coverage.items() if v.get("decline") or v.get("held") or v.get("unindexed") or
                           (s.startswith("files:") and v.get("limitations"))]
                return ("Knowledge " + ("limited" if skipped else "ready") + " | earliest scan start " + verified[:16] + " UTC"
                        + (" | gaps in " + ", ".join(skipped) + ". Check source freshness in this profile." if skipped else ""))
            products_in = [knowledge_cli._scope(cfg["products"], v.strip())
                           for v in (getattr(args, "product", None) or "").split(",") if v.strip()]
            streams = [knowledge_cli._scope(cfg["workstreams"], v.strip())
                       for v in (getattr(args, "workstream", None) or "").split(",") if v.strip()]
            period = getattr(args, "activity_window", None)
            if period and not products_in and not streams:
                streams = [w["abbrev"] for w in cfg["_workstreams"]]
                if not streams:
                    raise ValueError
            scopes = [dict(product=p) for p in products_in] or [{}]
            if streams:
                scopes = [dict(workstream=w["abbrev"], product=w.get("product") if products_in else None)
                          for w in cfg["workstreams"] if w["abbrev"] in streams
                          and (not products_in or w.get("product") in products_in)]
            if not scopes:
                raise ValueError
            results = [answers.ask(db, cfg, topic, retrieval=getattr(args, "retrieval", None) or "auto",
                                   note=progress.note, activity_window=period, **scope) for scope in scopes]
            return results[0] if len(results) == 1 else results
    except ValueError:
        return "Knowledge unavailable. Check the topic, check the selected scopes and check source freshness in this profile."
    except (sqlite3.Error, OSError, KeyError, TypeError):
        return "Knowledge unavailable. Check local access and check source freshness in this profile."
    finally:
        progress.finish()


def freshness(cfg):
    cache = cfg.get("_fetch_cache")
    if cache and cache.mode == "cached":
        return "Cached results may be stale. Use --refresh to check again."
    if cache and cache.mode == "default":
        return f"Operational cache up to {cache.ttl_seconds} seconds old. Use --refresh to check again."
    return "Operational reads this run without cached results."


def delivery(cfg, issues, already_shown=(), *, detail=False, link_label=None):
    """Keep dated work and directed links distinct. Never infer a link from a label."""
    by_key = {i["key"]: i for i in issues}
    # Either direction can be encountered first. Use available endpoint evidence
    # before deduplicating, preferring the issue's own category over a link copy.
    categories = {k: i.get("status_category") for k, i in by_key.items()}
    for issue in by_key.values():
        for link in issue.get("links", []):
            other = link.get("key")
            if other and not categories.get(other):
                categories[other] = link.get("status_category")
    dates, links, gaps = [], [], []
    pairs = set()
    for key, issue in by_key.items():
        if categories[key] == "done":
            continue
        due = issue.get("due_date")
        if due and key not in already_shown:
            status = issue.get("status") or "status unknown"
            summary = issue.get("summary") or ""
            dates.append(f"Due {due} | {key} ({status}) {summary}")
        if "links" not in issue:
            gaps.append(key)
        for link in issue.get("links", []):
            other = link.get("key")
            if dependencies._blocked_by(link, cfg):
                pair = other, key
            elif dependencies._blocks(link, cfg):
                pair = key, other
            else:
                continue
            if not other:
                gaps.append(key)
                continue
            if categories[other] == "done" or pair in pairs:
                continue
            pairs.add(pair)
            suffix = "" if other in by_key else f" ({other} outside this list)"
            unknown = [k for k in pair if categories[k] not in ("new", "indeterminate")]
            label = "Jira link"
            if unknown:
                label = "Unconfirmed Jira blocking link"
                suffix += f" (verify status of {', '.join(unknown)})"
            if detail:
                summary = by_key.get(other, {}).get("summary") or link.get("summary")
                if summary:
                    suffix += f" | {other} {summary}"
            if link_label:
                suffix = " (verify status in Jira)" if unknown else ""
                pair = tuple(link_label(k) for k in pair)
            links.append(f"{label} | {pair[0]} blocks {pair[1]}{suffix}")
    warnings = []
    if gaps:
        warnings.append(f"Blocker links incomplete for {len(set(gaps))} issues. Check Jira.")
    return sorted(dates), links, warnings


def daily(cfg, args, bundle, actions, knowledge_status):
    full = getattr(args, "all", False)
    from core import locations
    lines = ["CURRENT MATTERS (read only)"]
    limits = bundle.get("limitations", lines)

    def show(rows, count=2, target=lines):
        for row in rows if full else rows[:count]:
            target.append("  " + locations.safe_line(row))
        if not full and len(rows) > count:
            bundle["more_matters"] = True
            target.append(f"  {len(rows) - count} more.")

    records = scoped_registers(cfg, {}, {}, current_only=True)
    if not cfg.get("registers"):
        lines.append("  No registers configured.")
    elif cfg.get("_register_incomplete"):
        limits.append("  Register coverage incomplete. Check missing or capped registers in Confluence.")
    elif records:
        lines.append(f"  Checked {len(records)} register sections across all dates.")
    else:
        lines.append("  No registers in this scope.")
    for kind in ("risk", "decision"):
        current = []
        for record in records:
            if record["type"] != kind:
                continue
            scope = record["scope"]
            where = scope.get("workstream") or scope.get("product") or "Team"
            for row in record["catalog"]:
                status = row.get("status") or ""
                state = registers.disposition(kind, status)
                if state == "closed":
                    continue
                label = "Outstanding" if state == "outstanding" else "Verify"
                title = row.get("title") or "Untitled"
                ref = locations.link(title, row.get("url"))
                if full:
                    ref += f" | page {row['page_id']} v{row.get('version') or '?'}"
                from core import report_render
                requested = report_render._marked_for(row, "leadership")
                if requested:
                    label = "Leadership requested | " + label
                current.append(((not requested, state == "unknown"), not row.get("high"),
                                f"{label} {kind} ({status or 'status missing'}) | {where} | "
                                f"{ref}"))
        show([line for _, _, line in sorted(current)])
    dates, links, warnings = delivery(cfg, bundle["open_items"], {a["key"] for a in actions},
                                      detail=full)
    linked = locations.issue_references(cfg, bundle["open_items"])
    limits.extend(warnings)
    for group in (dates, links):
        show([linked(knowledge_cli._safe(line)) for line in group])
    try:
        active = notes(cfg, args)
        follow = [n for n in active if n.get("follow_up")]
        lines.append(f"  Private inbox | {len(active)} active, {len(follow)} follow-ups.")
        groups = {"Global reminders": [], "Scoped reminders": []}
        for n in follow:
            timing = inbox.reminder(n, dt.date.today())
            if not timing and not full:
                continue
            rank, day, why = timing or (6, dt.date.max, f"Deferred to {n['review']}")
            text = knowledge_cli._safe(n["text"]) if full or sys.stdout.isatty() else "(text hidden in redirected output)"
            scope = n.get("workstream") or n.get("product")
            group = "Scoped reminders" if scope else "Global reminders"
            label = " | ".join(filter(None, (why, scope, f"Follow-up #{n['n']}", text)))
            groups[group].append((rank, day, n["n"], label))
        reminders = bundle.get("priorities", lines)
        for title, rows in groups.items():
            if rows:
                reminders.append("  " + title)
                show([row[-1] for row in sorted(rows)], target=reminders)
    except SystemExit:
        limits.append("  Inbox unavailable. Check this profile’s inbox for recovery instructions.")
    if "limitations" not in bundle:
        lines.extend(["  " + freshness(cfg), "  " + knowledge_status])
    return lines
