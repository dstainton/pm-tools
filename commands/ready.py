"""`pm ready` — the team's working agreement for pulling work into a Sprint.

Answers one question for each item about to enter a sprint: "Is this ready to
work on — yes or no?" It bundles the deterministic lint checks into a single
pass/fail verdict per ticket, using the criteria the team listed in config.
That list is a working agreement, not a Scrum rule.

  pm ready            Fast gate — deterministic checks only.
  pm ready --deep     Also run the model reviews (title clarity, AC quality)
                      and list them as suggestions beside the verdict.

How the verdict works:
  * Every DoR criterion maps to one or more lint rules.
  * Model reviews never change the verdict; they are suggestions to read.
  * A ticket is READY only if none of its BLOCKING criteria are triggered.
  * Non-blocking criteria still show up as advisories but don't fail the gate.

This is the check to run just before sprint planning: green means "good to
pull in", red means "needs work first, here's exactly what".
"""

import datetime as dt
import requests

import sys

from core import artifacts, blocked, queries, checklist, model, output, render, sources, terminal, workstreams
from core import products as product_core
from commands import lint, review


# Maps a friendly DoR criterion -> the lint rule(s) that prove it is met.
# You choose which of these BLOCK readiness in config under `ready:`.
CRITERION_RULES = {
    "clear-title": ["vague-title"],
    "has-acceptance-criteria": ["missing-acceptance-criteria"],
    "has-estimate": ["no-estimate", "estimate-unverified"],
    "linked-to-parent": ["missing-parent"],
    "has-component": ["missing-component"],
    "sane-dates": ["bad-dates"],
}


def _positive_points(issue):
    """A real estimate, or None. Missing and zero are not 'too big'."""
    value = issue.get("story_points")
    if value in (None, "", 0, 0.0):
        return None
    if isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
    if not 0 < value < float("inf"):
        return None
    return value


def size_failure(issue, max_points):
    """Why `too-big-for-a-sprint` fails, or None.

    An item with no estimate does not fail this rule. `has-estimate` covers
    that case.
    """
    points = _positive_points(issue)
    if points is None:
        return None
    limit = float(max_points if max_points is not None else 8)
    if points > limit:
        return f"{points:g} points is above the sprint size of {limit:g}"
    return None


def evaluate_issue(issue, lint_cfg, blocking, deep_findings,
                   component_inherited=False, max_points=8):
    """Return a verdict dict for one issue.

    deep_findings: set of aspects ("titles"/"criteria") the model flagged for
    this issue, or None if --deep was not used.
    """
    # Run the deterministic checks and index them by rule.
    lint_findings = lint.check_issue(issue, lint_cfg, component_inherited)
    triggered_rules = {f["rule"]: f["message"] for f in lint_findings}

    failed, advisory = [], []
    if "too-big-for-a-sprint" in blocking:
        reason = ("Cannot verify Sprint size. Check access to story points."
                  if issue.get("estimate_unverified") else size_failure(issue, max_points))
        if reason:
            failed.append({"criterion": "too-big-for-a-sprint", "reason": reason})

    for criterion, rules in CRITERION_RULES.items():
        hit_msg = next((triggered_rules[r] for r in rules
                        if r in triggered_rules), None)
        if hit_msg is None:
            continue
        entry = {"criterion": criterion, "reason": hit_msg}
        (failed if criterion in blocking else advisory).append(entry)

    # Model reviews are judgement, not a rule: shown, never part of the verdict.
    suggestions = []
    if deep_findings is not None:
        if "titles" in deep_findings:
            suggestions.append({"criterion": "clear-title (model)",
                                "reason": deep_findings["titles"]})
        if "criteria" in deep_findings:
            suggestions.append({"criterion": "acceptance-criteria (model)",
                                "reason": deep_findings["criteria"]})

    return {
        "key": issue["key"],
        "url": issue["url"],
        "title": issue["summary"],
        "type": issue["issuetype"],
        "ready": len(failed) == 0,
        "failed": failed,
        "advisory": advisory,
        "suggestions": suggestions,
    }


def agreement(cfg, issue, inherited, suggestions=None):
    settings = cfg.get("ready") or {}
    return evaluate_issue(issue, cfg.get("lint", {}), set(settings.get("blocking_criteria", CRITERION_RULES)),
                          suggestions, inherited, max_points=settings.get("max_points", 8))


def label_gaps(done_issues, items):
    """Done items missing a Definition of Done label. Reminders are skipped."""
    labeled = [item for item in items if item.get("label")]
    gaps = []
    for issue in done_issues or []:
        present = {str(label).lower() for label in (issue.get("labels") or [])}
        for item in labeled:
            if item["label"].lower() not in present:
                gaps.append({
                    "key": issue.get("key"),
                    "url": issue.get("url") or "",
                    "summary": issue.get("summary") or "",
                    "label": item["label"],
                    "text": item["text"],
                })
    return gaps


def _checklist_for(cfg, ws):
    product = None
    abbrev = (ws.get("product") or "").strip()
    if abbrev:
        product = product_core.resolve_product(cfg, abbrev)
    return checklist.definition_items(cfg, product)


def unique_verdicts(results):
    by_key = {}
    for _, verdicts in results:
        for v in verdicts:
            if v["key"] not in by_key or not v["ready"]:
                by_key[v["key"]] = v
    return list(by_key.values())


def build_markdown(cfg, results, deep, reminders=None, gaps=None):
    today = dt.date.today().isoformat()
    mode = "deep (rules + model)" if deep else "fast (rules only)"
    lines = [
        "# Ready agreement",
        f"_Run on {today} in {mode} mode. This is the team's working agreement "
        "for pulling work into a Sprint. A ticket is **Ready** only when every "
        "blocking criterion is met._",
        "",
    ]

    # Summary across workstreams.
    lines.append("## Summary")
    lines.append("")
    from core import products as product_core
    show_product = bool(product_core.listed_products(cfg))
    if show_product:
        lines.append("| Product | Workstream | Ready | Not ready | % ready |")
        lines.append("|---------|-----------|------:|----------:|--------:|")
    else:
        lines.append("| Workstream | Ready | Not ready | % ready |")
        lines.append("|-----------|------:|----------:|--------:|")
    for ws, verdicts in results:
        ready = sum(1 for v in verdicts if v["ready"])
        total = len(verdicts)
        pct = f"{(100 * ready / total):.0f}%" if total else "—"
        if show_product:
            lines.append(f"| {product_core.product_abbrev_of(ws)} | "
                         f"{ws['abbrev']} | {ready} | {total - ready} | {pct} |")
        else:
            lines.append(f"| {ws['abbrev']} | {ready} | {total - ready} | {pct} |")
    unique = unique_verdicts(results)
    g_ready = sum(v["ready"] for v in unique)
    g_total = len(unique)
    g_pct = f"{(100 * g_ready / g_total):.0f}%" if g_total else "—"
    if show_product:
        lines.append(f"| | **Total** | **{g_ready}** | **{g_total - g_ready}** | "
                     f"**{g_pct}** |")
    else:
        lines.append(f"| **Total** | **{g_ready}** | **{g_total - g_ready}** | "
                     f"**{g_pct}** |")
    lines.append("")

    # Detail per workstream — not-ready items first, with reasons.
    for ws, verdicts in results:
        lines.append(f"## {ws['name']} ({ws['abbrev']})")
        lines.append("")
        if not verdicts:
            lines.append("_No items in the ready scope._")
            lines.append("")
            continue

        not_ready = [v for v in verdicts if not v["ready"]]
        ready = [v for v in verdicts if v["ready"]]

        if not_ready:
            lines.append("### 🔴 Not ready")
            lines.append("")
            lines.append("| Issue | Type | Blocking gaps | Link |")
            lines.append("|-------|------|---------------|------|")
            for v in not_ready:
                title = sources.short(v["title"], 55).replace("|", "\\|")
                gap_text = "; ".join(f"{f['criterion']}: {f['reason']}"
                                     for f in v["failed"]).replace("|", "\\|")
                lines.append(f"| {v['key']}: {title} | {v['type']} | "
                             f"{gap_text} | [{v.get('key') or 'link'}]({v['url']}) |")
            lines.append("")

        if ready:
            lines.append("### 🟢 Ready")
            lines.append("")
            for v in ready:
                title = sources.short(v["title"], 70)
                note = ""
                if v["advisory"]:
                    note = (f" _(advisory: "
                            + ", ".join(a["criterion"] for a in v["advisory"])
                            + ")_")
                lines.append(f"- **{render.markdown_link(v['key'], v.get('url'))}**: {title}{note}")
            lines.append("")

        suggested = [v for v in verdicts if v.get("suggestions")]
        if suggested:
            lines.append("### Model suggestions (not part of the verdict)")
            lines.append("")
            lines.append("| Issue | Suggestion |")
            lines.append("|-------|------------|")
            for v in suggested:
                text = "; ".join(f"{s['criterion']}: {s['reason']}"
                                 for s in v["suggestions"]).replace("|", "\\|")
                lines.append(f"| {render.markdown_link(v['key'], v.get('url'))} | {text} |")
            lines.append("")

    reminders = list(reminders or [])
    gaps = list(gaps or [])
    if reminders or gaps:
        lines.append("## Definition of Done")
        lines.append("")
        lines.append("A checklist, not a verifier. Lines without a label "
                     "are reminders only.")
        lines.append("")
        if reminders:
            for text in reminders:
                lines.append(f"- {text}")
            lines.append("")
        if gaps:
            lines.append("Done items missing a label:")
            lines.append("")
            for gap in gaps:
                lines.append(
                    f"- **{render.markdown_link(gap['key'], gap.get('url'))}** lacks `{gap['label']}` "
                    f"({gap['text']})")
            lines.append("")

    return "\n".join(lines)


def _gather_deep(cfg, ws, issues):
    """Run model reviews for one workstream; return {issue_key: {aspect: reason}}."""
    deep = {}
    model_cfg = cfg["model"]
    batch = cfg.get("review", {}).get("batch_size", 8)
    total = review.call_count(("titles", "criteria"), issues, batch)
    model.announce(model_cfg, total, f"Checking readiness for {ws['abbrev']}")
    for aspect in ("titles", "criteria"):
        model_cfg["_progress_detail"] = f"{ws['abbrev']}, {aspect}"
        findings, _errors = review.review_aspect(
            model_cfg, aspect, issues, batch, cfg)
        for f in findings:
            deep.setdefault(f["key"], {})[aspect] = f["problem"]
    model_cfg.pop("_progress_detail", None)
    return deep


def _points(issue):
    return _positive_points(issue) or 0


def _recent_throughput(cfg):
    from commands import metrics
    groups = []
    for ws in cfg["_workstreams"]:
        project = workstreams.project_of(cfg, ws)
        jql = workstreams.scope_jql(cfg, ws, "lint", overrides={"status": "any", "sprint": "any"})
        if not jql:
            return None
        try:
            issues = metrics._history(cfg, project, jql)
        except (requests.RequestException, ValueError, KeyError, TypeError):
            return None
        groups.append(issues)
    return delivery_history(groups)


def delivery_history(groups, today=None):
    """Assign each observed completion to one calendar week across the selection."""
    from core import metrics
    today = today or dt.date.today()
    dates, estimates = {}, {}
    for issues in groups:
        for item in issues:
            day = metrics.done_on(item)
            if day and day <= today:
                key = item["key"]
                dates[key] = min(day, dates.get(key, day))
                estimates.setdefault(key, set()).add(None if item.get("estimate_unverified") else _positive_points(item))
    buckets = metrics.throughput_by_week([], 8, today=today)
    for bucket in buckets:
        bucket["end"] = min(str(today), bucket["end"])
        keys = [k for k, day in dates.items() if bucket["start"] <= str(day) <= bucket["end"]]
        known = [next(iter(estimates[k])) for k in keys if len(estimates[k]) == 1 and None not in estimates[k]]
        bucket.update(done=len(keys), points=sum(known), missing=len(keys)-len(known))
    return buckets


def _verdict_ref(verdict, issue=None):
    url = verdict.get("url") or (issue or {}).get("url")
    return render.markdown_link(verdict["key"], url)


def render_plan(cfg, plan_rows, throughput=None):
    """What is ready to plan, grouped by Epic, beside recent throughput."""
    from core import blocked as blocked_core
    lines = [
        "## Planning",
        "",
        "_Ready items can be planned. Throughput is recent history, not a "
        "Sprint commitment and not a recommendation._",
        "",
    ]
    by_epic, members, estimates, facts = {}, {}, {}, {}
    blocked_lines, dependencies = [], []
    for ws, verdicts, issues in plan_rows:
        records = {i["key"]: i for i in issues}
        for verdict in verdicts:
            key = verdict["key"]
            issue = records.get(key, {})
            members.setdefault(key, set()).add(ws["abbrev"])
            estimates.setdefault(key, set()).add(None if issue.get("estimate_unverified") else _positive_points(issue))
            fact = facts.setdefault(key, dict(verdict=verdict, reasons=[], blocked=False,
                                               ready=True, issue=issue, epics=set()))
            fact["epics"].add(issue.get("epic") or "No Epic")
            fact["ready"] &= verdict["ready"]
            fact["blocked"] |= blocked_core.is_blocked(issue, cfg)
            fact["reasons"].extend(item.get("reason") or item.get("criterion")
                                   for item in verdict.get("failed") or [])
            dependencies.extend(context(issue, cfg))
    lines.append("Planning scope: " + ", ".join(w["abbrev"] for w, _, _ in plan_rows))
    lines.append("Counts use distinct Jira keys. Workstream totals can overlap.")
    lines.append("Cached observations may be older than Jira. Verify current fields before committing.")
    labels = ("Ready", "Blocked", "Needs refinement")
    for key, item in facts.items():
        if len(members[key]) > 1:
            lines.append(f"- Shared membership {key}: " + ", ".join(sorted(members[key])))
        values = estimates[key]
        item["points"] = next(iter(values)) if len(values) == 1 else None
        item["status"] = "Blocked" if item["blocked"] else "Ready" if item["ready"] else "Needs refinement"
        epic = next(iter(item["epics"])) if len(item["epics"]) == 1 else "Epic unverified"
        by_epic.setdefault(epic, []).append(key)

    def totals(label, keys):
        points = sum(facts[k]["points"] or 0 for k in keys)
        ready = sum(facts[k]["points"] or 0 for k in keys if facts[k]["status"] == "Ready")
        missing = sum(facts[k]["points"] is None for k in keys)
        noun = "item" if len(keys) == 1 else "items"
        return f"{label}: {len(keys)} {noun} | {points:g} known points | {ready:g} ready points | {missing} missing or conflicting"

    lines.append(totals("Selection", facts))
    for status in labels:
        lines.append(totals(status, [k for k in facts if facts[k]["status"] == status]))
    missing = [key for key, item in facts.items() if item["points"] is None]
    ready = [k for k in facts if facts[k]["status"] == "Ready"]
    if missing:
        lines.append("Missing or conflicting estimates: " + ", ".join(missing))
        lines.append(f"Ready to plan: {len(ready)} item(s). Point totals unverified. Check the Jira field.")
    else:
        lines.append(f"Ready to plan: {len(ready)} item(s), {sum(facts[k]['points'] for k in ready):g} point(s).")
    lines.extend(["", "### By Epic", ""])
    if not by_epic:
        lines.append("_No items in the ready scope._")
    for epic, keys in by_epic.items():
        shown = epic
        if epic not in ("No Epic", "Epic unverified"):
            shown = render.markdown_link(epic, render.browse_url(cfg, epic, facts[keys[0]]["verdict"].get("url")))
        names = sorted(set().union(*(members[key] for key in keys)))
        lines.extend([f"**{shown}** ({', '.join(names)})", totals("Epic", keys), ""])
        for status in labels:
            group = [k for k in keys if facts[k]["status"] == status]
            if not group:
                continue
            lines.append(totals(status, group))
            for key in group:
                item = facts[key]
                verdict, points = item["verdict"], item["points"]
                ref = _verdict_ref(verdict, item["issue"])
                value = f", {points:g} pt" if points else ", estimate missing or conflicting"
                lines.append(f"- {ref} {verdict.get('title') or ''}{value}")
                if item["blocked"]:
                    lines.append(f"  What will unblock {ref}?")
                if not points:
                    lines.append(f"  Who can confirm the estimate for {ref}?")
                for reason in dict.fromkeys(filter(None, item["reasons"])):
                    lines.append(f"  How will the team address this gap for {ref}? {reason}")
            lines.append("")
    blocked_lines.extend(dict.fromkeys(dependencies))
    if blocked_lines:
        lines.append("### Open dependencies")
        lines.append("")
        lines.extend(blocked_lines)
        lines.append("")
    if throughput:
        lines.append("### Recent throughput over eight weeks")
        lines.append("")
        if "start" in throughput[0]:
            total = sum(r["done"] for r in throughput)
            lines.append("| Week | Completed | Known points | Missing estimates |")
            lines.append("|---|---:|---:|---:|")
            for i, row in enumerate(throughput):
                label = "Week to date" if i == 7 else "Full week"
                lines.append(f"| {label} {row['start']} to {row['end']} | {row['done']} | {row['points']:g} | {row['missing']} |")
            lines.append(f"Distinct completions: {total}. Seven full weeks averaged "
                         f"{sum(r['done'] for r in throughput[:-1])/7:.1f} items per week.")
            lines.append("Completion dates use recorded transitions or the last update for completed issues. "
                         "Historical items per week cannot establish future capacity.")
            return "\n".join(lines)
        lines.append("| Workstream | Done per week |")
        lines.append("|------------|-------------:|")
        for row in throughput:
            lines.append(f"| {row['workstream']} | {row['weekly_rate']:.1f} |")
        lines.append("")
        lines.append(
            "Historical items per week cannot establish future capacity or a points budget. "
            "pm-tools does not choose a Sprint load."
        )
        lines.append("")
    else:
        lines.append(
            "Recent throughput was not available. Check history before discussing capacity."
        )
        lines.append("")
    return "\n".join(lines)


def context(issue, cfg):
    key = issue["key"]
    lines = []
    if issue.get("criteria_unverified"):
        lines.append(f"- {key} acceptance criteria field unverified")
    if issue.get("estimate_unverified"):
        lines.append(f"- {key} estimate field unverified")
    if blocked.unavailable(issue, cfg):
        lines.append(f"- {key} blocker check unavailable")
    if "links" not in issue:
        lines.append(f"- {key} dependencies unverified")
    for link in issue.get("links", []):
        other = link.get("key") or "unknown target"
        if link.get("key"):
            other = render.markdown_link(other, link.get("url") or render.browse_url(cfg, other))
        status = link.get("status_category") or "status unverified"
        lines.append(f"- {key} {link.get('relation') or 'linked to'} {other} ({status})")
    return lines


def membership(cfg):
    """Only check project-wide omissions when all its workstreams are in scope."""
    from commands import assess
    lines = []
    for project in assess._projects(cfg):
        if any(ws not in cfg["_workstreams"] for ws in cfg["workstreams"]
               if workstreams.project_of(cfg, ws) == project):
            lines.append(f"{project} unclaimed work and overlap outside the selection are unverified.")
            continue
        try:
            strict = dict(cfg, jira=dict(cfg["jira"], _require_complete_keys=True),
                          workstreams=[{k: v for k, v in w.items() if not k.startswith("_resolved_")}
                                       for w in cfg["workstreams"]])
            claims = assess._claims(strict, project)
            if claims is None:
                raise ValueError("No verified workstreams")
            query = queries.render(cfg, "coverage.open_in_project", project=project)
            result = sources.search_issues(strict["jira"], query, fields=["key"], with_metadata=True)
            keys = {r["key"] for r in result["issues"]}
            unclaimed = sorted(keys - claims.keys())
            shared = sorted(k for k in keys if len(claims.get(k, [])) > 1)
            lines.append(f"{project} open inventory checked: {len(keys)}. "
                         f"Unclaimed: {len(unclaimed)}. Overlap: {len(shared)}.")
            for label, rows in (("Unclaimed", unclaimed), ("Overlap", shared)):
                if rows:
                    lines.append(f"{label} (first 10): " + ", ".join(
                        render.markdown_link(k, render.browse_url(cfg, k)) for k in rows[:10]))
            if not result["complete"]:
                lines.append("Incomplete project inventory. Counts cover retrieved keys only.")
        except Exception:
            lines.append(f"{project} membership and unclaimed work unverified. Check access and scope.")
    return lines


def coverage(limits):
    if not limits:
        return ""
    return ("Incomplete coverage for " + ", ".join(sorted(limits))
            + ". Retrieval failed, ended early, or reached a limit. "
              "Counts cover retrieved work only. Check access and narrow the scope.\n")


def run(cfg, args):
    from core import progress
    deep = getattr(args, "deep", False)

    limits = set()
    cfg = dict(cfg, jira=dict(cfg["jira"], _report_limits=limits))
    results = []
    plan_rows = []
    reminders = []
    gaps = []
    seen_reminders = set()
    for ws in cfg["_workstreams"]:
        items = _checklist_for(cfg, ws)
        for item in items:
            if not item.get("label") and item["text"] not in seen_reminders:
                seen_reminders.add(item["text"])
                reminders.append(item["text"])

        jql = workstreams.scope_jql(cfg, ws, "ready")
        if not jql:
            print(f"Skipping {ws['abbrev']}: nothing in its ready scope.")
            limits.add(ws["abbrev"] + " scope")
            results.append((ws, []))
            continue

        progress.start(f"Checking readiness: {ws['name']} ({ws['abbrev']})")
        jira = dict(cfg["jira"], _readiness=True, _search_label=ws["abbrev"] + " candidates")
        issues = sources.fetch_jira_detailed(jira, jql, include_links=True)
        component_inherited = workstreams.uses_component_scope(cfg, ws)

        deep_map = _gather_deep(cfg, ws, issues) if deep else {}

        verdicts = []
        for issue in issues:
            df = deep_map.get(issue["key"]) if deep else None
            verdicts.append(agreement(cfg, issue, component_inherited, df))

        if any(item.get("estimate_unverified") for item in issues):
            print("  Story points unverified. A required estimate must be confirmed to pass. "
                  "Check field access or choose More options in this profile’s guided setup.")
        if not getattr(args, "plan", False):
            ready_n = sum(1 for v in verdicts if v["ready"])
            print(f"  {len(issues)} items, {ready_n} ready, {len(issues) - ready_n} not ready.")
        results.append((ws, verdicts))
        if getattr(args, "plan", False):
            plan_rows.append((ws, verdicts, issues))

        if any(item.get("label") for item in items):
            done_jql = workstreams.scope_jql(
                cfg, ws, "ready", overrides={"status": "done"})
            done = (sources.fetch_jira_detailed(cfg["jira"], done_jql)
                    if done_jql else [])
            gaps.extend(label_gaps(done, items))

    planning = getattr(args, "plan", False)
    if planning:
        # A blocking observation in any overlapping workstream applies to the issue.
        from core import blocked
        blockers = {issue["key"] for _, _, issues in plan_rows for issue in issues
                    if blocked.is_blocked(issue, cfg)}
        failed = {v["key"] for _, verdicts in results for v in verdicts if not v["ready"]}
        progress.finish()
        for ws, verdicts in results:
            for verdict in verdicts:
                if verdict["key"] in blockers:
                    verdict["failed"].append({"criterion": "Blocked", "reason": "Resolve the Jira blocker before planning."})
                elif verdict["ready"] and verdict["key"] in failed:
                    verdict["failed"].append({"criterion": "Needs refinement", "reason": "Check the overlapping workstream."})
                verdict["ready"] = not verdict["failed"]
            unique = unique_verdicts([(ws, verdicts)])
            eligible = sum(v["ready"] for v in unique)
            stopped = sum(v["key"] in blockers for v in unique)
            print(f"{ws['abbrev']} | {eligible} ready, {stopped} blocked, "
                  f"{len(unique)-eligible-stopped} need refinement.")
    report = build_markdown(cfg, results, deep, reminders=reminders, gaps=gaps)
    if planning:
        report = report.replace("# Ready agreement", "# Planning eligibility and diagnostic checks", 1)
    purpose = "sprint_plan" if planning else "ready_report"
    path = output.place(cfg, f"{purpose}_{dt.date.today().isoformat()}.md", getattr(args, "out", None))
    plan = ""
    if planning:
        from core import epics
        progress.start("Checking Epic ancestry for planning")
        candidates = [issue for _, _, issues in plan_rows for issue in issues]
        ancestry = epics.planning_ancestry(cfg, candidates)
        if "Epic unverified" in ancestry.values():
            limits.add("Epic ancestry")
        plan_rows = [(ws, verdicts, [dict(issue, epic=ancestry[issue["key"]]) for issue in issues])
                     for ws, verdicts, issues in plan_rows]
        progress.start("Checking delivery history and membership")
        history_limits = set()
        history = _recent_throughput(dict(cfg, jira=dict(cfg["jira"], _report_limits=history_limits)))
        if history_limits or not history:
            limits.add("delivery history")
            history = []
        plan = render_plan(cfg, plan_rows, history) + "\n" + "\n".join(membership(cfg)) + "\n"
    notice = coverage(limits)
    from core import locations, citations
    text = notice + plan + report
    if planning:
        known = {i["key"]: (i["key"], i.get("url") or render.browse_url(cfg, i["key"]))
                 for _, _, issues in plan_rows for i in issues}
        text = citations.link_keys(text, known)
        plan = citations.link_keys(plan, known)
    out_path = artifacts.save(cfg, args, path, text, "planning" if planning else None,
                              period=str(dt.date.today()), limited=bool(limits))
    if getattr(args, "result_json", False):
        from pathlib import Path
        args.result = dict(markdown=str(Path(out_path).absolute()), limited=bool(limits))
    elif planning:
        terminal.show(notice + plan, args)
    elif notice:
        print(notice)
    print("\nDone. Readiness report written to: " + locations.file(out_path, args.plain))

    fail_under = getattr(args, "fail_under", None)
    if fail_under is not None:
        distinct = unique_verdicts(results)
        total = len(distinct)
        ready_n = sum(v["ready"] for v in distinct)
        percent = 100.0 if total == 0 else (100.0 * ready_n / total)
        if limits or percent < fail_under:
            args.threshold_failed = True
            sys.exit(1)
