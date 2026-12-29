"""Independent reads of private selections. Revalidate the selection before distribution."""
from pathlib import Path
from types import SimpleNamespace
import os
import re
import sys

from commands import awareness, credentials, publish
from commands.knowledge import _safe
from core import artifacts, config, locations, products, health, knowledge_sources, private_context, resources, state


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
            print(locations.sprint(cfg, sprint), _safe(f"from {sprint['start']} to {sprint['end']} (id:{sprint['id']})"))
    return rows


def action_paths(cfg):
    from commands import today, triage
    return {name: module.settings(cfg)["state_file"] for name, module in (("today", today), ("triage", triage))}


def action_rows(cfg, actor=None, route=None):
    from core import actions, state
    combined, pins = {}, {}
    for name, path in action_paths(cfg).items():
        if route and route != name:
            continue
        pins[name] = resources.revision(path)
        data = state.load_checkpoint(path)
        resources.check(path, pins[name])
        account = actor or data.get("actor")
        for row in actions.visible(cfg, data, account):
            key = actions.identity(cfg, account, row)
            prior = combined.get(key)
            numbers = dict(prior["numbers"] if prior else {}, **{name: row["n"]})
            if prior and (prior["observed"], prior["available"]) >= (row["observed"], row["available"]):
                prior["numbers"] = numbers
            else:
                combined[key] = dict(row, route=name, numbers=numbers)
    return sorted(combined.values(), key=lambda row: not row['available']), pins


def action_label(item):
    verified = "" if item["available"] else " | unverified, writes blocked"
    if not item.get("preview"):
        verified = " | Review only. " + item["description"]
    if item.get("earlier") and item["available"]:
        verified = " | earlier membership, check again before acting"
    references = " / ".join(f"{route} #{number}" for route, number in item["numbers"].items())
    return _safe(f"{references} | {item['summary']} | {item['choice']} | "
                 f"last check {item['checked']}{verified}") + " " + locations.link(item["key"], item.get("url"))


def _belongs(cfg, args, name, kind):
    if not (args.product or args.workstream):
        return True
    data = private_context.load(cfg, name, kind)
    scope = data.get("scope") or data
    selected = {w["abbrev"] for w in cfg["_workstreams"]}
    streams = set(data.get("streams") or [])
    if not streams and scope.get("workstream"):
        streams = set(scope["workstream"].split(","))
    if streams:
        return streams <= selected
    if scope.get("product") and not args.workstream:
        return scope["product"] in {products.product_abbrev_of(w) for w in cfg["_workstreams"]}
    return False


def _earlier_shared_report(cfg, item):
    """Old receipts verify the bytes but not the shared-source selection."""
    if item["kind"] != "report" or "workstream_only" in item:
        return False
    repeat = item.get("repeat")
    if repeat and not repeat.get("workstream"):
        return False
    from core import confluence_tree
    if confluence_tree.has_team_page(cfg) or any(not r.get("workstream") for r in cfg.get("registers") or []):
        return True
    for ws in cfg["workstreams"]:
        if ws["abbrev"] in item["scope"]:
            product = confluence_tree.product_of(cfg, ws) or {}
            if (confluence_tree.shared_location(cfg, ws) or product.get("confluence_space") or
                    product.get("confluence_page_id") or product.get("confluence_page")):
                return True
    return False


def files(cfg, args):
    selected = {w["abbrev"] for w in cfg["_workstreams"]}
    kinds = {args.kind} if args.kind else {"worksheet", "report", "brief", "planning"}
    rows = []
    for item in artifacts.catalogue(cfg, kinds, include_missing=True):
        if args.audience and args.audience != item["audience"]:
            continue
        if (args.workstream or args.product) and (not item["scope"] or not set(item["scope"]) <= selected):
            continue
        if args.workstream and item["kind"] in ("report", "brief"):
            if not item.get("workstream_only", (item.get("repeat") or {}).get("workstream")):
                continue
        if not item.get("private") and _earlier_shared_report(cfg, item):
            item["private"] = "Earlier workstream scope unverified. Private only. Prepare a fresh report to share."
        if args.companion and not item.get("companion"):
            continue
        for field, pin in (("path", "revision"), ("companion", "companion_revision")):
            if field not in item:
                continue
            path = Path(item[field])
            try:
                current = resources.revision(path) if not path.is_symlink() and path.is_file() else None
            except OSError:
                current = None
            if item["kind"] == "worksheet":
                item[pin] = current
            if not current or current != item.get(pin):
                item["unavailable"] = "File unavailable or changed"
        rows.append(item)
    return selections(rows, args.companion)


def selections(rows, companion):
    copies = [{k: v for k, v in row.items() if k != "selection"} for row in rows]
    pin = artifacts.digest([bool(companion), copies])
    return [dict(item, selection=artifacts.digest([pin, index])) for index, item in enumerate(copies)]


def listing(cfg, rows, *, remember=False):
    # Only a direct listing establishes the meaning of a later bare number.
    path = artifacts.folder(cfg) / "last-list.json"
    digest = artifacts.digest([row["selection"] for row in rows])
    with resources.guard(path, "draft list"):
        if path.is_symlink():
            sys.exit("Saved list unavailable. Check the private draft records.")
        if remember:
            if rows or path.exists():
                state.save_state(path, {"digest": digest})
        elif state.load_checkpoint(path).get("digest") != digest:
            sys.exit("Draft list changed or unavailable. Run pm saved drafts and select again.")


def size(rows):
    return len(rows) if rows is not None else "unavailable"


def run(cfg, args):
    if args.companion and args.action not in ("list", "drafts", "open"):
        sys.exit("Companion JSON is for local review only.")
    if args.revision and args.action not in ("open", "send"):
        sys.exit("Use the revision with saved open or saved send.")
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
            selected = [a for a in rows if a["n"] == args.number and (args.from_list or len(a["numbers"]) == 1)]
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
    if args.action == "list":
        # A damaged inbox must not hide independent work or look like an empty inbox.
        def available(read):
            try:
                return read()
            except (SystemExit, OSError, ValueError, KeyError, TypeError):
                return None

        rows = available(lambda: files(cfg, args))
        saved = available(lambda: [r for r in private_context.catalogue(cfg) if _belongs(cfg, args, *r[1:])])
        notes = available(lambda: awareness.notes(cfg, args))
        try:
            actions = action_rows(cfg)[0] if cfg.get("jira") else []
            count = sum(a["choice"] == "outstanding" for a in actions)
        except (SystemExit, OSError, ValueError, KeyError, TypeError):
            count = "unavailable"
        try:
            coverage = health.inspect(cfg) if cfg.get("jira") else {}
            if args.product or args.workstream:
                relevant = {name for w in cfg["_workstreams"] for name in knowledge_sources.relevant(
                    cfg, coverage, dict(workstream=w["abbrev"]) if args.workstream else
                    dict(product=products.product_abbrev_of(w)))}
                coverage = {k: v for k, v in coverage.items() if k in relevant}
            pending = [item for item in health.concerns(cfg, coverage) if item.source in coverage] if coverage else []
            checks = len(pending)
        except (SystemExit, OSError, ValueError, KeyError, TypeError):
            checks = "unavailable"
        if not args.journey:
            follow = sum(bool(n.get("follow_up")) for n in notes) if notes is not None else "unavailable"
            print(f"{count} outstanding actions, {follow} follow-ups, "
                  f"{size(notes)} notes, {size(rows)} drafts, {size(saved)} saved questions or meetings, "
                  f"{checks} unfinished checks.")
            for label, _, _ in saved or []:
                print(_safe(label))
        return saved, notes, rows, checks, count
    rows = files(cfg, args)
    if args.action == "drafts":
        if not args.journey:
            listing(cfg, rows, remember=True)
            for number, draft in enumerate(rows, 1):
                if draft.get("private"):
                    print(draft["private"])
                if draft.get("unavailable"):
                    print(draft["unavailable"])
                print(number, draft["kind"], locations.file(draft["path"], args.plain), _safe(draft["audience"]))
                if draft.get("companion"):
                    print("Companion JSON", locations.file(draft["companion"], args.plain))
                print("--revision=" + draft["selection"])
            if not rows:
                print("No matching saved files.")
        return rows
    if args.selection is None and not args.revision:
        listing(cfg, rows)
    if not args.number or not 1 <= args.number <= len(rows):
        sys.exit("Choose a number from pm saved drafts.")
    row = rows[args.number - 1]
    if ((args.selection is not None and row != args.selection)
            or (args.revision and row["selection"] != args.revision)):
        sys.exit("The draft list changed. Reopen the draft before continuing.")
    if row.get("unavailable"):
        sys.exit("Draft changed or unavailable. Check the saved copy and its companion.")
    path = Path(row["companion" if args.companion else "path"])
    revision = row["companion_revision" if args.companion else "revision"]
    if not revision or path.is_symlink() or revision != resources.revision(path):
        sys.exit("Draft changed. Review the file privately and prepare a fresh draft before distributing.")
    try:
        content = path.read_bytes()
        text = content.decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeError):
        sys.exit("File unavailable. Check the saved path and permissions.")
    import hashlib
    if hashlib.sha256(content).hexdigest() != revision or rows != files(cfg, args):
        sys.exit("The draft list changed. Review the list again.")
    if args.selection is None and not args.revision:
        listing(cfg, rows)
    if row.get("private"):
        print(row["private"])
        if args.action == "send":
            sys.exit("Incomplete or unverified save. Prepare a fresh report before sending.")
    print("Saved file at " + locations.file(path, args.plain))
    print("Saved copy only. Check current sources and disclosure permission before sharing.")
    if args.action == "open" or not args.journey:
        for line in text.splitlines():
            print(_safe(line))
    if args.action == "send":
        if (row["kind"] != "report" or row.get("limited", True)
                or row.get("content_id") != artifacts.digest(text)):
            sys.exit("Only a complete, reviewed audience report can be distributed here.")
        if row["audience"] == "partner" and not row.get("partner_reviewed"):
            sys.exit("Prepare a fresh partner update with eligible content before sharing.")
        resources.check(path, revision)
        verified = config.load_config(cfg["_config_path"], services=config.services("publish", args))
        resources.check(cfg["_config_path"], cfg["_revision"])
        if artifacts.scope_identity(verified, row["scope"]) != row["scope_id"]:
            sys.exit("Profile changed. Review again.")
        return publish.publish_file(verified, SimpleNamespace(yes=False, dry_run=False), str(path),
                                    prepared=text, labels=["pm-report", "pm-audience-" + row["audience"]])
