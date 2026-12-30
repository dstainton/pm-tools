"""Phase 1C: concise terminal assessment and detailed Markdown evidence."""

import datetime as dt
import os
import sys

from core.diagnostics import explain
from core import artifacts
from core import assessment, dispositions, inventory, output, progress, queries, review_queue, workstreams, sources


def _projects(cfg, requested=None):
    if requested:
        return [part.strip() for part in requested.split(",") if part.strip()]
    selected = cfg.get("_workstreams") or []
    projects = sorted({workstreams.project_of(cfg, ws) for ws in selected
                       if workstreams.project_of(cfg, ws)})
    if not projects and (cfg.get("jira") or {}).get("project"):
        projects = [cfg["jira"]["project"]]
    return projects


def _claims(cfg, project):
    """Collect all configured workstream claims, not just a selected subset."""
    streams = [ws for ws in cfg.get("workstreams", [])
               if workstreams.project_of(cfg, ws) == project]
    if not streams:
        return None
    claims = {}
    for ws in streams:
        jql = workstreams.scope_jql(cfg, ws, "lint")
        if not jql:
            continue
        for key in sources.fetch_jira_keys(cfg["jira"], jql):
            claims.setdefault(key, set()).add(ws.get("abbrev") or "?")
    return {key: sorted(values) for key, values in claims.items()}


def _count_lines(result):
    return ["  {}: {}".format(key.replace("-", " "), value)
            for key, value in result["finding_counts"].items()]



def _completed(cfg, project, jql_override=None):
    """Separate approximate completed count; never mix with open inventory."""
    jql = jql_override or "project = {} AND {}".format(
        queries.quote(project), queries.render(cfg, "status.done"))
    try:
        return {"status": "approximate", "count": sources.approximate_count(
            cfg["jira"], jql), "jql": jql}
    except Exception as exc:
        return {"status": "unavailable", "count": None, "jql": jql,
                "reason": "{}: {}".format(type(exc).__name__, explain(exc))}


def _completed_line(inv, label='completed'):
    item = inv.get("completed_summary") or {"status": "unavailable"}
    if item["status"] == "approximate":
        return "Approximately {} {} issues (separate Jira count)".format(
            item["count"], label)
    return "{}-work count unavailable".format(label.capitalize()) + (
        ": " + item["reason"] if item.get("reason") else "")


def _distribution(inv, facts):
    groups = review_queue.build(inv, facts)
    return groups, max(0, facts["count"] - sum(g["count"] for g in groups))


def _status_names(scope, kind):
    """Business-readable disposition names, or an explicit empty-state label."""
    names = (scope.get("status_names") or {}).get(kind) or []
    if names:
        return ", ".join(names)
    if kind == "excluded":
        return "None matched (no excluded statuses configured in this project)"
    return "None matched"


# Stable rule keys remain in the detailed report and independent CLI output.
_FIELD_NAMES = {"story_points_field": "story points", "start_date_field": "start date",
                "acceptance_criteria_field": "acceptance criteria"}
_FINDINGS = {
    "missing-component": "No Jira component",
    "missing-labels": "No labels (your team may not require them)",
    "missing-description": "No description available",
    "unassigned-person": "No assignee",
    "missing-parent": "No parent or Epic link found",
    "missing-estimate": "No estimate recorded",
    "missing-criteria-field": "Acceptance criteria field is empty",
    "stalled-active": "In progress with no recent Jira update",
    "overdue": "Past the due date",
    "unclaimed-workstream": "Outside all configured workstreams",
    "multiple-workstreams": "Matches multiple workstreams",
}


def summary(results, *, guided=False):
    lines = ["Backlog assessment", ""]
    for inventory_result, result in results:
        project = result["project"]
        lines.append("{} | {} | {} open issues".format(
            project, result["inventory_status"].upper(), result["count"]))
        if guided:
            lines.append("  Only active issues are included in the review below.")
            lines.append("  Checked which workstreams include each issue." if result["ownership_evaluated"]
                         else "  No workstreams set up for this project yet. You can add one after this review.")
        else:
            lines.extend(["  Assessment scope: active statuses",
                          "  Workstream ownership: {}".format(
                              "evaluated" if result["ownership_evaluated"] else "not evaluated")])
        scope = inventory_result.get("dispositions") or {}
        if scope:
            lines.append("    Active: " + _status_names(scope, "active"))
            lines.append("    Completed: " + _status_names(scope, "completed"))
            lines.append("    Excluded: " + _status_names(scope, "excluded"))
        else:
            lines.append("    Jira status details unavailable. See the saved report." if guided else
                         "    Scope details unavailable; see technical query in report")
        if not result["complete"]:
            warning = "  Some issues may be missing. " if guided else "  WARNING: incomplete inventory: "
            lines.append(warning + (result["inventory_reason"] or "retrieval was not complete"))
        if inventory_result["missing_config"]:
            missing = inventory_result["missing_config"]
            if guided:
                lines.append("  Optional fields not checked: " + ", ".join(_FIELD_NAMES.get(k, k) for k in missing))
                lines.append("  These fields are not set up in pm-tools. The issues may still have values in Jira.")
            else:
                lines.append("  Unconfigured optional fields: " + ", ".join(missing))
        ranked = sorted(result["finding_counts"].items(),
                        key=lambda item: (-item[1], item[0]))
        groups, without = _distribution(inventory_result, result)
        lines.append("  Completed work: " + _completed_line(inventory_result))
        lines.append("  Excluded work: " + _completed_line({"completed_summary": inventory_result.get("excluded_summary")}, "excluded"))
        if guided:
            lines.extend(["", "  Suggested review order", "    Each issue appears once. You decide what needs action."])
            lines.extend(f"    {g['count']:>5}  {g['title']}" for g in groups)
            lines.extend([f"    {without:>5}  No flags from these checks", "",
                          "  Why issues were flagged", "    One issue can have several flags. Do not add these counts."])
            lines.extend(f"    {count:>5}  {_FINDINGS.get(rule, rule.replace('-', ' '))}" for rule, count in ranked)
        else:
            lines.append("  Investigation queue (all groups):")
            lines.extend("    {} ({} issues)".format(g["title"], g["count"])
                         for g in groups)
            lines.append("    No review signals ({} issues)".format(without))
            lines.append("  Review signals:")
            lines.extend("    {}: {}".format(rule, count) for rule, count in ranked[:8])
        if not ranked:
            lines.append("    No flags in the issues checked." if guided else "    None in the retrieved records")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def markdown(results):
    lines = ["# Backlog assessment", "",
             "This is a read-only review of open Jira work. Findings are "
             "investigation signals, not strategic priorities or proof that "
             "an issue should be closed.", ""]
    for inv, result in results:
        lines.extend([
            "## " + str(result["project"]), "",
            "- Assessment date: " + result["today"],
            "- Retrieved at: " + inv["retrieved_at"],
            "- Retrieval status: **" + result["inventory_status"] + "**",
            "- Open issues retrieved: **" + str(result["count"]) + "**",
            "- Pages retrieved: " + str(inv["pages"]),
            "- Assessment population: active statuses (see disposition rules below)",
            "- Workstream ownership: " + (
                "evaluated" if result["ownership_evaluated"] else
                "not evaluated (workstreams not configured)"),
        ])
        if result["inventory_reason"]:
            lines.append("- Coverage limitation: **" + result["inventory_reason"] + "**")
        if inv["missing_config"]:
            lines.append("- Unconfigured optional fields: " +
                         ", ".join(inv["missing_config"]))
        lines.extend(["", "### Completed work (separate population)", "",
                      _completed_line(inv) + "."])
        completed = inv.get("completed_summary") or {}
        lines.append("This is an approximate Jira count, not a complete inventory; "
                     "completed issues are excluded from the open-work assessment.")
        scope = inv.get("dispositions") or {}
        if scope:
            lines.extend(["", "### Effective disposition rules", ""])
            for kind in ("active", "completed", "excluded"):
                lines.append("- **{} statuses:** {}".format(
                    kind.capitalize(), _status_names(scope, kind)))
            excluded = inv.get("excluded_summary") or {}
            lines.append("- Excluded-work count: " + (
                str(excluded["count"]) + " (approximate)"
                if excluded.get("status") == "approximate" else
                "unavailable" + (": " + excluded["reason"] if excluded.get("reason") else "")))
        lines.extend(["", "### Technical query details", "",
                      "Exact Jira queries are retained here for verification; "
                      "status IDs are internal Jira identifiers, not "
                      "user-facing status names.", "",
                      "- Active inventory JQL: `" + inv["jql"] + "`"])
        for kind, label in (("completed", "Completed-work"),
                            ("excluded", "Excluded-work")):
            item = inv.get(kind + "_summary") or {}
            jql = item.get("jql") or (scope.get("jql") or {}).get(kind)
            if jql:
                lines.append("- {} JQL: `{}`".format(label, jql))
        for title, values in (("Issue types", result["by_type"]),
                              ("Status categories", result["by_status_category"]),
                              ("Created age (days)", result["created_age_bands"]),
                              ("Updated age (days)", result["updated_age_bands"])):
            lines.extend(["", "### " + title, "", "| Category | Count |",
                          "| --- | ---: |"])
            lines.extend("| {} | {} |".format(key, count)
                         for key, count in values.items())
        lines.extend(["", "### Review signals", "",
                      "| Finding | Count |", "| --- | ---: |"])
        lines.extend("| {} | {} |".format(key, count)
                     for key, count in sorted(
                         result["finding_counts"].items(),
                         key=lambda item: (-item[1], item[0])))
        if not result["finding_counts"]:
            lines.append("| None observed | 0 |")
        groups, without = _distribution(inv, result)
        lines.extend(["", "### Investigation queue", "",
                      "Each issue appears in only one review group. This is an "
                      "investigation order, not an implementation priority. "
                      "Sample rows are limited to 12 per group; complete rule "
                      "evidence appears in the appendix.", ""])
        lines.append("**{} issues in review groups; {} issues with no review signals.**".format(
            sum(g["count"] for g in groups), without))
        if not groups:
            lines.append("No review signals for the retrieved records.")
        for group in groups:
            lines.extend(["", "#### {} ({} issues)".format(
                group["title"], group["count"]), "",
                group["rationale"], "",
                "| Issue | Status | Last updated | Summary |",
                "| --- | --- | ---: | --- |"])
            for row in group["sample"]:
                key, url = row["key"], row["url"]
                link = "[{}]({})".format(key, url) if url else key
                days = row["updated_age_days"]
                age = "{} days ago".format(days) if days is not None else "Unknown"
                title = str(row["title"]).replace("|", "\\|").replace("\\n", " ")
                lines.append("| {} | {} | {} | {} |".format(
                    link, row["status"], age, title))
            if group["count"] > len(group["sample"]):
                lines.append("")
                lines.append("{} further issues. See the evidence appendix.".format(
                    group["count"] - len(group["sample"])))
        lines.extend(["", "### Interpretation and limitations", "",
                      "- Last Jira update does not establish business relevance, "
                      "obsolescence, or delivery progress.",
                      "- Workstream claims reflect configured membership rules, "
                      "not definitive accountability.",
                      "- Investigation order is not a validated product priority.",
                      "- Optional and missing Jira fields may be intentional; "
                      "unconfigured fields cannot be checked.",
                      "- Review groups are exclusive; individual review "
                      "signals can overlap.", ""])
        lines.extend(["", "### Complete rule evidence (appendix)", "",
                      "Each issue can appear more than once here because it "
                      "may have multiple independent review signals.", "",
                      "| Finding | Issue | Detail |", "| --- | --- | --- |"])
        for finding in result["findings"]:
            key = finding["key"]
            url = finding["url"]
            link = "[{}]({})".format(key, url) if url else key
            detail = str(finding["detail"]).replace("|", "\\|").replace("\n", " ")
            lines.append("| {} | {} | {} |".format(finding["rule"], link, detail))
        if not result["findings"]:
            lines.append("| None observed | | |")
        lines.extend(["", "Missing labels and components may be intentional; "
                      "absence is not automatically a defect. Jira last-updated "
                      "age does not prove when a human last reviewed the need.", ""])
    return "\n".join(lines).rstrip() + "\n"


class InventoryFailure(SystemExit):
    """The project read failed before an assessment could be saved."""


def run(cfg, args):
    guided = getattr(args, "journey", False)
    projects = _projects(cfg, getattr(args, "project", None))
    if not projects:
        sys.exit("No Jira project found. Use pm assess --project KEY or configure jira.project.")
    today = dt.date.today()
    results = []
    for index, project in enumerate(projects, 1):
        status_check = "Checking which Jira statuses count as open in " if guided else "Resolving Jira dispositions in "
        progress.start(progress.numbered(index, len(projects), status_check + project))
        try:
            scope = dispositions.resolve(cfg, project)
        except Exception as exc:
            sys.exit('Cannot classify Jira statuses for {}: {}'.format(project, explain(exc)))
        progress.start('Reading active Jira issues in ' + project)
        inv = inventory.open_issues(cfg, project, jql_override=scope['jql']['active'])
        inv['dispositions'] = scope
        if inv["status"] == "failed":
            raise InventoryFailure("Jira inventory failed for {}: {}".format(
                project, inv["reason"] or "unknown error"))
        progress.start('Checking workstream ownership in ' + project)
        try:
            claims = _claims(cfg, project)
        except Exception as exc:
            sys.exit("Workstream membership could not be verified for {}: {}: {}".format(
                project, type(exc).__name__, explain(exc)))
        progress.start('Counting completed work in ' + project)
        inv['completed_summary'] = _completed(cfg, project, scope['jql']['completed'])
        progress.start('Counting excluded work in ' + project)
        inv['excluded_summary'] = _completed(cfg, project, scope['jql']['excluded'])
        progress.start('Analyzing backlog in ' + project)
        results.append((inv, assessment.analyze(inv, today, claims=claims)))
    progress.finish()
    if guided:
        from core import terminal
        width = terminal.capabilities().width
        for line in summary(results, guided=True).splitlines():
            print(terminal.display(terminal.safe_text(line), width))
    else:
        print(summary(results), end="")
    filename = "assessment-{}.md".format(today.isoformat())
    progress.start('Writing Markdown assessment report')
    target = output.place(cfg, filename, getattr(args, "out", None))
    target = artifacts.save(cfg, args, target, markdown(results))
    progress.finish()
    from core import locations
    print("Detailed report: " + locations.file(target, getattr(args, "plain", False)))
    if any(not result["complete"] for _, result in results):
        sys.exit(1)
