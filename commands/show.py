"""`pm show KEY` — one issue, on screen.

The cheapest missing command: status, assignee, dates, and the url,
without opening a browser or writing a file.
"""

import re
import sys

from core import render
from core import sources


class IssueUnavailable(SystemExit):
    """Manual entry may be corrected without changing the selected scope."""


def run(cfg, args):
    key = (getattr(args, "key", None) or "").strip()
    if not key:
        sys.exit("Which issue? e.g.  pm show APS-30")
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*-[0-9]+", key):
        sys.exit("Give one Jira issue key, for example APP-17.")
    from core import progress
    if not getattr(args, "json", False):
        progress.start("Reading the selected Jira issue")
    key = key.upper()
    jql = f"key = {key}"
    if getattr(args, "product", None) or getattr(args, "workstream", None):
        from core.workstreams import selected_membership
        jql += " AND " + selected_membership(cfg)
    issues = sources.fetch_jira_detailed(cfg["jira"], jql, include_links=not getattr(args, "json", False))
    issue = next((item for item in issues if item.get("key") == key), None)
    if issue is None:
        raise IssueUnavailable(f"No issue {key} returned. Check the key, selected scope and Jira access.")
    progress.finish()
    plain = render.plain_requested(args)
    links = render.terminal_links() and not plain
    url = issue.get("url") or ""
    shown = render.issue_cell(issue.get("key"), url, len(issue.get("key") or ""), links)
    lines = [
        shown,
        f"Jira updated: {issue.get('updated') or 'unknown'}. Cached results may be older.",
        f"Summary: {issue.get('summary') or ''}",
        f"Status: {issue.get('status') or ''}",
        f"Assignee: {issue.get('assignee') or 'Unassigned'}",
        f"Type: {issue.get('issuetype') or ''}",
        f"Due: {issue.get('due_date') or 'none'}",
        f"URL: {url}",
    ]
    if getattr(args, "json", False):
        import json
        payload = {k: issue.get(k) for k in (
            "key", "summary", "status", "assignee", "issuetype",
            "due_date", "url", "story_points")}
        print(json.dumps(payload, indent=2, default=str))
        return
    from core import blocked, workstreams
    from commands import ready
    from commands.knowledge import _safe
    for line in lines:
        print(_safe(line) if line != shown else line)
    print("Confirmed blocker marker." if blocked.is_blocked(issue, cfg) else
          "Blocker check unavailable." if blocked.unavailable(issue, cfg) else "No configured blocker marker.")
    for detail in ready.context(issue, cfg):
        print(_safe(detail))
    from core import locations
    parent = issue.get("epic")
    print("Parent:", locations.link(parent, render.browse_url(cfg, parent), plain) if parent else "unknown")
    names = set(issue.get("components", []))
    print("Components:", _safe(", ".join(sorted(names))) or "none returned")
    matches = [ws["abbrev"] for ws in cfg.get("_workstreams", [])
               if names.intersection(workstreams.components_of(ws))
               and key.startswith(workstreams.project_of(cfg, ws) + "-")]
    print("Direct component matches:", _safe(", ".join(matches)) or "none. Check parent or query membership.")
    if not matches and issue.get("epic") and (args.workstream or args.product):
        print("Jira returned this issue under the selected membership rules. Check inherited scope via the parent.")
