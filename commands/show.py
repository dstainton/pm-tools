"""`pm show KEY` — one issue, on screen.

The cheapest missing command: status, assignee, dates, and the url,
without opening a browser or writing a file.
"""

import re
import sys

from core import render
from core import sources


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
    issues = sources.fetch_jira_detailed(cfg["jira"], jql)
    issue = next((item for item in issues if item.get("key") == key), None)
    if issue is None:
        sys.exit(f"No issue {key} returned. Check the key, selected scope and Jira access.")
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
    text = "\n".join(lines)
    if getattr(args, "json", False):
        import json
        payload = {k: issue.get(k) for k in (
            "key", "summary", "status", "assignee", "issuetype",
            "due_date", "url", "story_points")}
        print(json.dumps(payload, indent=2, default=str))
        return
    print(text)
