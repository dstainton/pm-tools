"""Independent reads of private selections. Revalidate the selection before distribution."""
from pathlib import Path
from types import SimpleNamespace
import re
import sys

from commands import awareness, credentials, publish
from commands.knowledge import _safe
from core import artifacts, config, health, knowledge_sources, private_context, resources


def sprints(cfg, args):
    from core import sources, workstreams, progress, window
    streams = cfg["_workstreams"]
    projects = sorted({workstreams.project_of(cfg, w) for w in streams}) or knowledge_sources.projects(cfg)
    rows = []
    limits = set()
    with progress.running():
        progress.start("Checking current Sprint choices")
        for project in projects:
            found = sources.fetch_active_sprints(dict(cfg["jira"], _report_limits=limits), project)
            if not found:
                limits.add("Sprint availability")
            rows.extend(found)
    rows = [s for s in sources.dedupe_sprints(rows) if s.get("state") == "active"]
    if (limits or not rows or any(not re.fullmatch("[1-9][0-9]*", str(r.get("id")))
                                  or window.calendar_state(r) == "undated" for r in rows)):
        print("Current Sprints could not be verified. Choose another period or check access.")
        return None
    if not args.journey:
        for sprint in rows:
            print(_safe(f"{sprint['name']} from {sprint['start']} to {sprint['end']} (id:{sprint['id']})"))
    return rows


def run(cfg, args):
    if not credentials.private():
        sys.exit("Open saved work in a private terminal.")
    if args.action != "notes" and (args.product or args.workstream):
        sys.exit("Only notes can be filtered by product or workstream.")
    if args.action == "actions":
        from commands import today
        from core import progress
        path = today.settings(cfg)["state_file"]
        revision = resources.revision(path)
        saved = today.load_actions(path) or {}
        with progress.running():
            today.daily_scope(cfg, args, saved)
            if today.daily_actor(cfg) != saved["actor"]:
                sys.exit("Cannot verify the original Jira account. Check access and review your day.")
        rows = saved["actions"]
        resources.check(path, revision)
        if not args.journey:
            for action in rows:
                print(_safe(f"{action['n']}. {action['key']} {action['summary']}"))
        return rows, revision
    if args.action == "notes":
        notes = awareness.notes(cfg, args, include_global=True)
        if not args.journey:
            for note in notes:
                print(_safe(f"{note['n']}. {note['text']}"))
        return notes
    rows = artifacts.catalogue(cfg, {"worksheet", "report", "brief"})
    if args.action == "list":
        saved = private_context.catalogue(cfg)
        notes = awareness.notes(cfg, args, include_global=True)
        pending = health.summary(cfg) if cfg.get("jira") else ""
        if not args.journey:
            print(f"{len(notes)} notes, {len(rows)} drafts and {len(saved)} saved questions or meetings.")
            for label, _, _ in saved:
                print(_safe(label))
            if pending:
                print(_safe(pending))
        return saved, notes, rows, pending
    if args.action == "drafts":
        if not args.journey:
            for number, draft in enumerate(rows, 1):
                print(number, _safe(Path(draft["path"]).name), _safe(draft["audience"]))
        return rows
    if not args.number or not 1 <= args.number <= len(rows):
        sys.exit("Choose a number from pm saved drafts.")
    row = rows[args.number - 1]
    if args.selection is not None and row != args.selection:
        sys.exit("The draft list changed. Reopen the draft before continuing.")
    path = Path(row["path"])
    revision = resources.revision(path)
    if path.is_symlink() or (revision != row["revision"] and row["kind"] != "worksheet"):
        sys.exit("Draft changed. Review the file privately and prepare a fresh draft before distributing.")
    print("Saved file at " + _safe(path))
    text = path.read_text(encoding="utf-8")
    resources.check(path, revision)
    print("Saved copy only. Check current sources and disclosure permission before sharing.")
    if args.action == "open" or not args.journey:
        for line in text.splitlines():
            print(_safe(line))
    if args.action == "send":
        if row["kind"] != "report":
            sys.exit("Only a reviewed report can be distributed here.")
        resources.check(path, revision)
        verified = config.load_config(cfg["_config_path"], services=("jira", "confluence", "publish"))
        resources.check(cfg["_config_path"], cfg["_revision"])
        if artifacts.scope_identity(verified, row["scope"]) != row["scope_id"]:
            sys.exit("Profile changed. Review again.")
        return publish.publish_file(verified, SimpleNamespace(yes=False, dry_run=False), str(path),
                                    prepared=text, labels=["pm-report", "pm-audience-" + row["audience"]])
