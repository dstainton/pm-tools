"""Interactive continuations for Doctor. No automatic writes or collection."""
from pathlib import Path
from types import SimpleNamespace
import sys

from commands import file_setup, guided, knowledge as cli, setup
from core import config, diagnostics, health, knowledge, knowledge_sources, progress, resources


class Back(Exception):
    pass


def choose(title, options, sign_in=False, default=None, page_size=6, shortcuts=None):
    """Show at most six options at once, including a way back."""
    from core.working import normalize
    if not options:
        print("No matching choices. Check the selected profile and scope.")
        raise Back
    all_options = options
    offset = 0
    while True:
        print("\n" + title)
        rows = options[offset:offset+page_size]
        for i, (label, _) in enumerate(rows, 1):
            print(f"  {i}. {cli._safe(label)}")
        if sign_in:
            print("  s. Check or restore sign-in")
        more = len(options) > page_size
        hint = ", m for more, /word to filter" if len(all_options) > page_size else ""
        label = next((label for label, value in all_options if value == default), default)
        end = "Enter to stop" if default is None else f"Enter for {cli._safe(label)}"
        answer = setup._ask(f"Number or name{hint}, {end}, q cancels: ").casefold()
        if not answer and default is not None:
            return default
        if not answer or answer == "q":
            raise Back
        if sign_in and answer == "s":
            return "signin"
        if shortcuts and answer in shortcuts:
            return answer
        if answer.startswith("/"):
            options = [row for row in all_options if answer[1:] in str(row[0]).casefold()]
            if not options:
                print("No match. Showing all choices.")
                options = all_options
            offset = 0
            continue
        if not answer.isdecimal() and answer != "m":
            hits = [v for label, v in all_options if normalize(answer) == normalize(label)
                    or (isinstance(v, str) and normalize(answer) == normalize(v))]
            if not hits:
                hits = [v for label, v in all_options if answer in str(label).casefold()]
            if len(hits) == 1:
                return hits[0]
        if more and answer == "m":
            offset = offset+page_size if offset+page_size < len(options) else 0
        elif answer.isdecimal() and len(answer) <= 2 and 1 <= int(answer) <= len(rows):
            return rows[int(answer)-1][1]
        else:
            print(f"Choose a number shown above. {end}, q cancels.")


def consent(prompt):
    return setup._ask(prompt + " [y/N] ").casefold() in ("y", "yes")


def invoke(cfg, *args):
    import pm
    progress.finish()
    return pm._main(["--config", str(cfg["_config_path"]), *args], journey=True,
                    expected=cfg.get("_revision"))


def verify(cfg, source):
    current = health.inspect(cfg).get(source)
    if current is None:
        print("Collection stopped. Local copies and saved selections have not been deleted.")
        return
    decision = knowledge.recovery(current)
    restart = decision == "restart" or current.get("restart_required", False)
    if decision == "intervene":
        print("Repeated stops. Check access and wait for changes to settle before continuing.")
    if restart:
        print("This replaces only this source's checkpoint. Evidence stays withheld until verification finishes.")
    if decision == "wait":
        print("Service wait in effect until " + (current.get("live_wait") or current["retry_at"]))
        return
    print("Read the configured scope for this source. Keep local copies and a search index. "
          "Only approved embeddings may process the content. Source documents stay unchanged.")
    verb = "Restart this inventory" if restart else "Verify now from the last eligible checkpoint"
    scope = "the approved folder and subfolders" if source.startswith("files:") else "up to 20 inventory pages"
    if not consent(f"{verb} for {cli._safe(source)}? Read {scope} and update local evidence."):
        print("Verification deferred. Doctor will show the current coverage when you return.")
        return False
    if cfg.get("_revision"):
        resources.check(cfg["_config_path"], cfg["_revision"])
    with knowledge.connect(cfg) as db, knowledge.writer(cfg), progress.running():
        mode = "continue" if decision == "continue" and not current.get("finished") else "full"
        result = knowledge.refresh(db, cfg, [source], 20, restart, False, progress.note, progress.start, mode=mode)
    cli._print({"coverage": result})
    if not health.limitation(result[source]):
        print("Collection verified. Review any source limitations above.")
    else:
        print("Coverage still limited. You can continue here.")


def recheck(cfg, source):
    from core import live_recovery
    state = health.inspect(cfg).get(source, {})
    if not state.get("held"):
        print("No outstanding live checks for this source.")
        return
    print(cli._safe(live_recovery.summary(source, state)))
    if state["status"] != "complete" or state["live_causes"].keys() <= live_recovery.VERIFY:
        return verify(cfg, source)
    if state.get("live_wait"):
        return
    details = False
    while True:
        choice = choose("Recheck up to 200 items with up to 400 requests. Matching verified copies can return.",
                        [("Recheck affected items now", "recover"), ("Continue working", "later"),
                         ("Show private check details", "details")] +
                        ([("Verify the source after confirming access and changes", "verify")]
                         if state["live_causes"].keys() & {"changed", "missing", "disputed", "legacy", "identity"}
                         else []))
        if choice == "verify":
            return verify(cfg, source)
        if choice == "later":
            print("Checks kept in Doctor. Affected evidence remains unavailable.")
            return
        if choice == "details":
            with knowledge.connect(cfg) as db:
                checks = live_recovery.pending(db, cfg, source)
            for row in checks:
                print("Check " + row["unit"][:10] + " | " + live_recovery.LABELS.get(row["cause"], "unverified")
                      + (" | individual check by pm-tools" if row["direct"] else ""))
            details = True
            print("Recheck to see the identifiers of items confirmed available. Titles and contents stay hidden.")
            continue
        with knowledge.connect(cfg) as db, knowledge.writer(cfg), progress.running():
            result = live_recovery.run(db, cfg, source, progress.note)
            if details:
                for row in checks:
                    current = db.execute("""SELECT target FROM live_checks WHERE unit=? AND source=? AND boundary=?
                                          AND condition='matching' AND seq>?""",
                                         (row["unit"], source, knowledge.boundary(cfg, source), row["seq"])).fetchone()
                    if current and current["target"] and knowledge._scan(db, cfg, source)["status"] == "complete":
                        print(cli._safe("Confirmed " + row["unit"][:10] + " | " + current["target"]))
        cli._print(result)
        after = result["coverage"][source]
        if after.get("held") and after["live_causes"].keys() & live_recovery.VERIFY:
            print("Source verification can check changed or missing items. Denied items stay protected.")
            print("Use pm doctor --guided to verify the source separately.")
        return


def reloaded(cfg):
    return dict(config.load_config(cfg["_config_path"]), _selection=cfg.get("_selection", "selected"))


def after_save(cfg, revision, source):
    from commands import credentials
    if not credentials.private():
        print("Verify later with pm doctor --guided.")
        return
    current = reloaded(cfg)
    if current["_revision"] != revision:
        sys.exit("Settings changed after saving. Review the source before verifying.")
    return verify(current, source)


def folders(cfg):
    choices = [("Add a folder", None)]
    choices.extend((r["name"], i) for i, r in enumerate(cfg.get("file_roots") or []))
    index = choose("Knowledge folders", choices)
    remove = False
    if index is not None:
        remove = choose("Manage this folder", [("Change location or settings", False),
                                                ("Stop collecting", True)])
    result = file_setup.configure(cfg, SimpleNamespace(yes=False, json=False, from_menu=True), index, remove)
    if result.get("verify"):
        print("Folder saved.")
        after_save(cfg, result["revision"], result["verify"])
    else:
        print(result["configured"])


def purge(cfg):
    with knowledge.connect(cfg) as db:
        choices = [(name, name) for name in knowledge.available(db, cfg)]
        source = choose("Remove retained evidence for one source", choices)
        if consent("Delete this local index, history and checkpoint? Settings and saved questions remain."):
            with knowledge.writer(cfg):
                print(f"Removed {knowledge.purge(db, [source])} local records.")


def describe(cfg):
    print(f"Settings selected by {cfg.get('_selection', 'path')} at {cli._safe(cfg['_config_path'])}")
    print("Selection order is --config, PM_CONFIG, current folder, home, installation.")
    print("Projects " + ", ".join(knowledge_sources.projects(cfg)))
    print("Sources " + ", ".join(map(cli._safe, knowledge_sources.configured(cfg))))
    embeddings = (cfg.get("knowledge") or {}).get("allow_embeddings") is True
    print("Local embeddings " + ("authorized" if embeddings else "off"))
    for root in cfg.get("file_roots") or []:
        print(cli._safe(f"{root['name']} includes subfolders of {root['path']}"))


def action(cfg, name, items, states):
    if name == "incidents":
        item = choose("Open checks and deferred reminders", [
            (i.message + (" Deferred until " + i.until if i.until else ""), i) for i in items])
        choices = [(item.next_step, item.action)]
        if item.priority:
            choices += [("Remind me tomorrow", "tomorrow"), ("Next working day", "working"),
                        ("Choose a local date", "date")]
        decision = choose(item.message, choices)
        if decision in ("tomorrow", "working", "date"):
            value = setup._ask("Date YYYY-MM-DD ") if decision == "date" else None
            until = health.due(decision, value)
            health.defer(cfg, [item], until)
            print("Reminder saved until " + until + ". Coverage warnings stay visible.")
            return
        if item.until:
            health.defer(cfg, [item], "")
        return action(cfg, decision, [item], states)
    if name == "diagnose":
        choices = [(r["name"], r["name"]) for r in cfg.get("file_roots", [])]
        if not choices:
            print("No approved folder. Use Add or change a folder first.")
            return
        folder = choose("Check metadata without opening documents", choices)
        return invoke(cfg, "knowledge", "diagnose", "--folder=" + folder)
    if name == "storage":
        print("Check space and permissions for private state. Preserve damaged files and restore a trusted "
              "backup before retrying. No settings or schedules changed.")
        return
    if name == "coverage":
        source = items[0].source
        current = states[source]
        cli._print({"coverage": {source: current}})
        if current.get("decline") and current["status"] == "complete":
            if consent("Have you verified this change is expected? Accept these counts as the new baseline?"):
                with knowledge.connect(cfg) as db, knowledge.writer(cfg):
                    knowledge.accept_counts(db, cfg, source, current["started"])
                print("Expected counts saved. Access, omissions and verification deadline unchanged.")
                return
        return verify(cfg, source)
    if name == "live":
        return recheck(cfg, items[0].source)
    if name == "refresh":
        from commands import intentions
        return intentions.refresh(cfg)
    if name == "review":
        health.remember(cfg, review=True)
        invoke(cfg, "setup", "--review")
    elif name == "settings":
        describe(cfg)
    elif name == "signin":
        from commands import credentials
        credentials.run(cfg["_config_path"], cfg["_revision"])
    elif name == "check":
        invoke(cfg, "doctor", "--refresh")
    elif name == "folder":
        folders(cfg)
    elif name == "delete":
        purge(cfg)
    elif name == "wiki":
        from commands import wiki_setup
        wiki_setup.manage(cfg)
    elif name == "timer":
        invoke(cfg, "schedule")
        print("Saving a schedule can register a Windows task. On Unix install the snippet separately.")
        hours = choose("Refresh interval. Full check after 12 hours, batch checks in between.",
                       [(f"Every {n} hours", n) for n in (4, 2, 6, 12)] + [("Every hour", 1)])
        at = setup._ask("First local start [06:30] ") or "06:30"
        if consent(f"Replace the knowledge schedule? Check Jira every {hours} "
                   f"hours starting at {at}. Recheck all sources at least every 12 hours when available."):
            invoke(cfg, "schedule", "add", "knowledge", "--at", at, "--every-hours", str(hours))
    elif name == "setup":
        invoke(cfg, "setup", "--guided")
    elif name == "verify":
        verify(cfg, choose("Verify one source", [(n, n) for n in states]))
    elif name.startswith("sync "):
        verify(cfg, name[5:])


def run(cfg, args):
    if not setup._tty() or not sys.stdout.isatty() or getattr(args, "json", False) or getattr(args, "yes", False):
        sys.exit("Use guided maintenance in a private terminal without --json or --yes.")
    progress.finish()
    print("Guided Doctor. Enter goes back. Only approved changes are saved.")
    try:
        cfg = reloaded(cfg)
        states = health.inspect(cfg)
        items = health.concerns(cfg, states)
        print(cli._safe(health.summary(cfg, states)) or "No open collection alerts. Live access has not been tested here.")
        usable = [s for s, v in states.items() if v["status"] == "complete"]
        print("Verified sources " + (", ".join(map(cli._safe, usable)) or "none") + ". Private notes remain separate.")
        options = []
        if items:
            item = items[0]
            if not item.until:
                reason = states.get(item.source, {}).get("reason")
                if reason:
                    print(cli._safe(reason))
                options.append((f"Recommended • {item.next_step} {item.source}".strip(), item.action))
            options.append(("Manage individual checks and reminders", "incidents"))
        options += [("Refresh or read current information", "refresh"), ("Verify a source", "verify"), ("Add or change a folder", "folder"),
                    ("Explain skipped documents", "diagnose"),
                    ("Manage Confluence links and registers", "wiki"), ("Show active settings", "settings"),
                    ("Review upgrade and optional settings", "review"), ("Check live access", "check"),
                    ("Add product or workstream", "setup"), ("Review automation", "timer"),
                    ("Delete retained evidence", "delete")]
        name = choose("Choose an action", list(dict.fromkeys(options)), sign_in=True)
        return action(cfg, name, items, states)
    except (Back, KeyboardInterrupt, EOFError):
        print("Stopped. Return to Doctor to review outstanding checks.")
    except diagnostics.InputError as error:
        sys.exit(cli._safe(error))
