"""Independent reads of private selections. Revalidate the selection before distribution."""
from pathlib import Path
from types import SimpleNamespace
import re
import sys

from commands import awareness, credentials, publish
from commands.knowledge import _safe
from core import artifacts, config, health, knowledge_sources, private_context, resources, state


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
        from core import locations
        for sprint in rows:
            print(_safe(f"{locations.sprint(cfg, sprint)} from {sprint['start']} to {sprint['end']} (id:{sprint['id']})"))
    return rows


def action_paths(cfg):
    from commands import today, triage
    return {name: module.settings(cfg)["state_file"] for name, module in (("today", today), ("triage", triage))}


def action_rows(cfg, actor=None, route=None):
    from core import actions, state
    rows, pins = [], {}
    for name, path in action_paths(cfg).items():
        if route and route != name:
            continue
        pins[name] = resources.revision(path)
        data = state.load_checkpoint(path)
        resources.check(path, pins[name])
        for row in actions.visible(cfg, data, actor or data.get("actor")):
            rows.append(dict(row, route=name))
    return rows, pins


def action_label(item):
    from core import locations
    verified = "" if item["available"] else " | unverified, writes blocked"
    return _safe(f"{item['route']} #{item['n']} | {item['summary']} | {item['choice']} | "
                 f"last check {item['checked']}{verified}") + " " + locations.link(item["key"], item.get("url"))


def run(cfg, args):
    if not credentials.private():
        sys.exit("Open saved work in a private terminal.")
    if (args.meeting or args.since or args.sprint) and (args.action != "notes" or not args.meeting):
        sys.exit("Filter a meeting period with saved notes --for NAME.")
    if args.decision or args.until or args.from_list:
        if args.action != "actions":
            sys.exit("Use action choices only with saved actions.")
    if args.action == "actions":
        from commands import today
        from core import actions, progress
        with progress.running():
            actor = today.daily_actor(cfg)
        if not actor:
            sys.exit("Cannot verify the original Jira account. Check access.")
        rows, pins = action_rows(cfg, actor, args.from_list)
        if args.selection is not None and pins != args.selection:
            sys.exit("Action list changed. Review the list again.")
        if args.decision:
            selected = [a for a in rows if a["n"] == args.number]
            if len(selected) != 1:
                sys.exit("Choose one saved number and --from-list today or triage.")
            item = selected[0]
            path = action_paths(cfg)[item["route"]]
            with resources.guard(path, "saved actions"):
                resources.check(path, pins[item["route"]])
                return actions.decide(cfg, actor, item, args.decision, args.until)
        if args.until or args.number is not None:
            sys.exit("Choose --decision to record a personal choice.")
        if not args.journey:
            for i, action in enumerate(rows, 1):
                print(i, action_label(action))
            if not rows:
                print("No matching actions in this profile and scope.")
        return rows, pins
    if args.action == "notes":
        if args.meeting:
            from commands import brief
            previous = state.load_checkpoint(
                brief._meeting_path(cfg, args.meeting))
            args.activity_window = brief.meeting_window(cfg, args, previous)
        notes = awareness.notes(cfg, args)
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
        verified = config.load_config(cfg["_config_path"], services=config.services("publish", args))
        resources.check(cfg["_config_path"], cfg["_revision"])
        if artifacts.scope_identity(verified, row["scope"]) != row["scope_id"]:
            sys.exit("Profile changed. Review again.")
        return publish.publish_file(verified, SimpleNamespace(yes=False, dry_run=False), str(path),
                                    prepared=text, labels=["pm-report", "pm-audience-" + row["audience"]])
