"""Interactive continuations for Doctor. No automatic writes or collection."""
from pathlib import Path
from types import SimpleNamespace
import sys

from commands import file_setup, guided, knowledge as cli, setup
from core import config, diagnostics, file_sources, health, knowledge, knowledge_sources, progress, resources


class Back(Exception):
    pass


def choose(title, options, sign_in=False, default=None, page_size=6, shortcuts=None, primary=False, continuous=False,
           headings=None, search=False, finish=None, aliases=None, by_name=False, overview=None):
    """Show at most six options at once, including a way back."""
    from core.working import normalize
    if not options:
        print("No matching choices. Check the selected profile and scope.")
        raise Back
    all_options = options
    offset = 0
    brief = bool(overview)
    while True:
        from core import terminal
        print()
        setup._explain(title)
        rows = options[:1] if brief else options[offset:offset+page_size]
        if primary:
            rows = rows + [("Find another task", "more"), ("Manage settings and connections", "settings"),
                           ("Get help", "help")]
        caps = terminal.capabilities()
        if continuous and not brief and len(all_options) > page_size:
            first, last = (all_options.index(r) + 1 for r in (rows[0], rows[-1]))
            if options is all_options:
                setup._explain(f"Showing {first} to {last} of {len(all_options)}. "
                               f"Choose any number from 1 to {len(all_options)}.")
            else:
                print("Matching choices keep their original numbers." if by_name else
                      "Matching settings keep their original numbers.")
        for i, (label, value) in enumerate(rows, 1):
            if continuous:
                i = all_options.index((label, value)) + 1
            if primary and i == len(rows)-2:
                print()
            if headings and value in headings:
                print(headings[value])
            indent = "    " if label.startswith("  ") else "  "
            number = terminal.emphasis(f"{i}.", caps)
            from core import locations
            text = locations.safe_line(label.strip())
            print(terminal.display(f"{indent}{number} {text}", caps.width, len(indent) + len(str(i)) + 2))
        if brief:
            setup._explain(*overview)
        if sign_in:
            setup._explain("  [S] Check or restore sign-in")
        more = len(options) > page_size
        if not brief and (len(all_options) > page_size or search):
            next_page = "Press [M] for the next page. " if more else ""
            if more and continuous and options is all_options:
                start = (offset + page_size) % len(options)
                next_page = f"Press [M] to see {start+1} to {min(len(options), start+page_size)}. "
            setup._explain(next_page + ("Type /report to find report choices." if finish else "Type /word to filter."))
        label = next((label for label, value in all_options if value == default), default)
        end = ("Press [Enter] to leave this step." if default is None else
               f"Press [Enter] to choose {cli._safe(label)}.")
        hint = ("[Enter] exits." if primary else end + " [B] goes back. [Q] cancels.")
        if finish:
            hint = f"[Enter] to {finish}."
            if offset or options is not all_options:
                hint += " [B] returns to the full list."
            elif overview and not brief:
                hint += " [B] goes back."
        setup._explain(hint)
        prompt = "Type a number or name.\n" if by_name or finish else "Enter a number to continue.\n"
        answer = setup._ask(prompt).casefold()
        if primary and not answer:
            return "exit"
        if (primary or search) and answer.startswith("/"):
            return answer
        if brief and answer == "m":
            brief = False
            continue
        if answer == "b":
            if offset or options is not all_options:
                options, offset = all_options, 0
                continue
            if overview and not brief:
                brief = True
                continue
            raise Back("back")
        if not answer and default is not None:
            return default
        if not answer:
            raise Back("leave")
        if answer == "q":
            raise Back
        if sign_in and answer == "s":
            return "signin"
        if shortcuts and answer in shortcuts:
            return shortcuts[answer] if isinstance(shortcuts, dict) else answer
        if answer.startswith("/"):
            brief = False
            options = [row for row in all_options if answer[1:] in str(row[0]).casefold()]
            if not options:
                print("No match. Showing all choices.")
                options = all_options
            offset = 0
            continue
        if not answer.isdecimal() and answer != "m":
            match_options = rows if primary else options
            hits = [v for label, v in match_options if normalize(answer) == normalize(label)
                    or (isinstance(v, str) and normalize(answer) == normalize(v))
                    or (aliases and answer in aliases.get(v, ()))]
            if not hits and (not by_name or finish):
                hits = [v for label, v in match_options if answer in str(label).casefold()]
            if len(hits) == 1 or hits and isinstance(hits[0], str) and all(hit == hits[0] for hit in hits):
                return hits[0]
            if hits:
                setup._explain("Several choices match. Choose the number beside the one you want.")
                brief = False
                continue
        if brief:
            brief = False
        if more and answer == "m":
            offset = offset+page_size if offset+page_size < len(options) else 0
        elif answer.isdecimal() and len(answer) <= 6 and 1 <= int(answer) <= len(all_options if continuous else rows):
            entry = (all_options if continuous else rows)[int(answer)-1]
            if continuous and entry not in options:
                setup._explain("Choose a matching item or press [B] to clear the filter.")
                continue
            return entry[1]
        else:
            print("Choose one of the numbers shown.")


def consent(prompt):
    while True:
        value = setup._ask(prompt + " Press [Y] for yes or [Enter] for no. ").casefold()
        if value in ("", "n", "no", "yes", "y"):
            return value in ("y", "yes")
        if value == "q":
            raise Back
        print("Choose yes or no.")


def invoke(cfg, *args, selection=None, sequence=None):
    """Carry checked selections privately. Never parse output or execute shell text."""
    import pm
    from commands import preferences
    progress.finish()
    pin = cfg.get("_config_path")
    prefix = ["--config", str(pin)] if pin and cfg.get("_revision") else []
    if args[0] != "help" and args != ("role",):
        preferences.show(cfg, args, sequence=sequence)
    return pm._main([*prefix, *args], journey=True, expected=cfg.get("_revision"), selection=selection)


def command(cfg, args):
    """Independent, parameterized maintenance operations. Return the same records used for display."""
    from core import live_recovery
    name, source = args.action, args.item
    if name == "settings":
        return describe(cfg)
    if name == "review":
        health.remember(cfg, review=True)
        return
    if name in ("folder", "stop-folder"):
        entries = cfg.get("file_roots") or []
        index = next((i for i, row in enumerate(entries) if row["name"] == source), None)
        if index is None and (source or name == "stop-folder"):
            sys.exit("Choose a configured folder.")
        result = file_setup.configure(cfg, SimpleNamespace(yes=False, json=False, from_menu=args.journey),
                                      index, name == "stop-folder")
        print(result["configured"])
        if result.get("verify"):
            after_save(cfg, result["revision"], result["verify"])
        return
    if name in ("sources", "purge", "pending"):
        with knowledge.connect(cfg) as db:
            names = knowledge.available(db, cfg)
            if name == "sources":
                if not args.journey:
                    print(*map(cli._safe, names), sep="\n")
                return names
            if source not in names:
                sys.exit("Choose a source listed in the active settings.")
            if name == "purge":
                if not args.yes:
                    sys.exit("Review the source and confirm deletion with --yes.")
                with knowledge.writer(cfg):
                    print(f"Removed {knowledge.purge(db, [source])} local records.")
                return
            checks = live_recovery.pending(db, cfg, source)
            for row in checks:
                print("Check " + row["unit"][:10] + " | " + live_recovery.LABELS.get(row["cause"], "unverified")
                      + (" | individual check by pm-tools" if row["direct"] else ""))
            return checks
    states = health.inspect(cfg)
    items = health.concerns(cfg, states)
    if name == "status":
        summary = health.summary(cfg, states)
        if not args.journey:
            print(cli._safe(summary) or "No outstanding checks.")
            for number, item in enumerate(items, 1):
                print(number, cli._safe(item.message))
        return states, items, summary
    if name == "remind":
        if not source or not source.isdecimal() or not 1 <= int(source) <= len(items):
            sys.exit("Choose a current reminder in guided Doctor.")
        item = items[int(source)-1]
        if not item.priority or args.selection is not None and item != args.selection:
            sys.exit("This reminder changed or cannot be deferred.")
        until = "" if args.until == "clear" else health.due("date", args.until)
        health.defer(cfg, [item], until)
        if until:
            print("Reminder saved until " + until + ". Coverage warnings stay visible.")
        return
    if name == "accept-counts":
        state = states.get(source, {})
        if not args.yes or not state.get("decline") or state.get("status") != "complete":
            sys.exit("Review the changed counts for one verified source before confirming with --yes.")
        if args.selection is not None and state["started"] != args.selection:
            sys.exit("Counts changed. Review them again.")
        with knowledge.connect(cfg) as db, knowledge.writer(cfg):
            knowledge.accept_counts(db, cfg, source, state["started"])
        print("Expected counts saved. Access, omissions and verification deadline unchanged.")


def source_flag(source):
    return "--folder=" + source[6:] if source.startswith("files:") else "--source=" + source


def source_name(source):
    if source.startswith("files:"):
        return "folder " + source[6:]
    return {"jira": "Jira", "confluence": "Confluence"}.get(source, source)


def finish_check(outcome):
    """A skipped check returns None. An attempted, unresolved check returns False."""
    if outcome is False:
        raise SystemExit(1)
    return outcome


def verify(cfg, source):
    current = invoke(cfg, "maintenance", "status")[0].get(source)
    if current is None:
        setup._explain("Collection stopped. Local copies and saved selections have not been deleted.")
        return
    decision = knowledge.recovery(current)
    restart = decision == "restart" or current.get("restart_required", False)
    if decision == "intervene":
        setup._explain("Repeated stops. Check access and wait for changes to settle before continuing.")
    if restart:
        setup._explain("Restarting discards this source's saved progress. Results stay hidden until the check finishes.")
    if decision == "wait":
        setup._explain("Service wait in effect until " + (current.get("live_wait") or current["retry_at"]))
        return
    mode = "--continue" if decision == "continue" and not current.get("finished") else "--full"
    label = source_name(source)
    scope = {"jira": "all configured Jira projects, including issue comments and history",
             "confluence": "all configured Confluence locations, including registers"}.get(
                 source, "the approved folder and its subfolders")
    setup._explain("", f"Local search for {label}",
                   f"This reads {scope}. It keeps local copies for search and leaves the originals unchanged.")
    if not source.startswith("files:"):
        setup._explain("This run reads up to 20 batches of search results. Large sources may need more runs.")
    else:
        from core import file_sources
        if file_sources.managed(file_sources.roots(cfg).get(source, {})):
            setup._explain("Large folders can take time. Progress is saved in batches.",
                           "Press Ctrl+C to stop. Choose this folder again to continue before the deadline.")
    if (cfg.get("knowledge") or {}).get("allow_embeddings"):
        setup._explain("The approved local AI model for meaning-based search may process this content.")
    verb = "Restart" if restart else "Continue" if mode == "--continue" else "Run"
    if not consent(f"{verb} the {cli._safe(label)} check and update local search now?"):
        setup._explain("Verification deferred. No scan started.",
                       "To check later, open setup and choose More options, then Collect or verify one approved source.")
        return
    if cfg.get("_revision"):
        resources.check(cfg["_config_path"], cfg["_revision"])
    try:
        result = invoke(cfg, "knowledge", "sync", source_flag(source),
                        "--restart" if restart else mode)["coverage"]
    except SystemExit as failure:
        if failure.code != 1:
            raise
        setup._explain("Verification incomplete. The saved settings are safe. Review the recovery steps above.")
        return False
    if not health.limitation(result[source]):
        setup._explain("Collection verified. Review any source limitations above.")
        return True
    else:
        setup._explain("Coverage still limited. Check the source before relying on this information.")


def recheck(cfg, source):
    from core import live_recovery
    state = invoke(cfg, "maintenance", "status")[0].get(source, {})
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
            checks = invoke(cfg, "maintenance", "pending", source)
            details = True
            print("Recheck to see the identifiers of items confirmed available. Titles and contents stay hidden.")
            continue
        try:
            result = invoke(cfg, "knowledge", "recover", source_flag(source), selection=checks if details else None)
        except SystemExit as failure:
            if failure.code != 1:
                raise
            print("Recovery incomplete. Affected evidence stays unavailable. Choose Repair access to retry.")
            return False
        after = result["coverage"][source]
        if after.get("held") and after["live_causes"].keys() & live_recovery.VERIFY:
            print("Source verification can check changed or missing items. Denied items stay protected.")
            print("Choose Verify a source in guided Doctor to check it separately.")
        return


def reloaded(cfg):
    return dict(config.load_config(cfg["_config_path"], services=config.STATUS), _selection=cfg.get("_selection", "selected"))


def after_save(cfg, revision, source):
    from commands import credentials
    if not credentials.private():
        print("Choose Verify a source in guided Doctor later.")
        return
    current = reloaded(cfg)
    if current["_revision"] != revision:
        sys.exit("Settings changed after saving. Review the source before verifying.")
    if source in current.get("_unavailable", {}):
        print(f"{config.SERVICE_NAMES[source]} sign-in unavailable. Choose Manage sign-ins before verification.")
        return
    return finish_check(verify(current, source))


def folders(cfg):
    from core import locations
    roots = cfg.get("file_roots") or []
    if not roots:
        return invoke(cfg, "maintenance", "folder")
    states = health.inspect(cfg)
    choices = []
    for i, root in enumerate(roots):
        if file_sources.metadata_only(root):
            choices.append((root["name"] + " | OneDrive | Manual checks only", i))
            continue
        status = states.get("files:" + root["name"], {})
        choices.append((root["name"] + " | Status: " + status.get("status", "not collected") +
                        f" | {status.get('indexed', 0)} indexed", i))
    choices.append(("Add a folder", None))
    while True:
        index = choose("Choose a folder to manage or select Add a folder.", choices)
        remove = False
        if index is None:
            break
        root = roots[index]
        if file_sources.metadata_only(root):
            setup._explain("OneDrive collection is disabled. A manual check counts files without opening them.")
            options = [("Check file availability now", "diagnose"), ("Change location or settings", False),
                       ("Forget this OneDrive location", True)]
        else:
            coverage = root.get("workstream") or root.get("product") or root.get("project") or "All approved work"
            setup._explain("Purpose: " + (root.get("purpose") or "unspecified"), "Coverage: " + coverage)
            options = [("Change location or settings", False), ("Remove this folder and stop collecting", True)]
        print(locations.file(root["path"]))
        try:
            remove = choose("Manage " + cli._safe(root["name"]), options)
            if remove == "diagnose":
                return invoke(cfg, "knowledge", "diagnose", "--folder=" + root["name"])
            break
        except Back as stop:
            if stop.args != ("back",):
                raise
    selected = [cfg["file_roots"][index]["name"]] if index is not None else []
    invoke(cfg, "maintenance", "stop-folder" if remove else "folder", *selected)


def purge(cfg):
    names = invoke(cfg, "maintenance", "sources")
    source = choose("Remove retained evidence for one source", [(name, name) for name in names])
    if consent("Delete this local index, history and checkpoint? Settings and saved questions remain."):
        invoke(cfg, "maintenance", "purge", source, "--yes")


def describe(cfg):
    from core import locations
    print(f"Settings selected by {cfg.get('_selection', 'path')} at " + locations.file(cfg["_config_path"]))
    print("Selection order is --config, PM_CONFIG, current folder, home, installation.")
    from core import paths
    print("Personal files", locations.file(paths.local_dir(cfg)))
    print("Inbox", locations.file(paths.shared_dir(cfg)))
    print("Projects " + (", ".join(knowledge_sources.projects(cfg)) or "None configured"))
    print("Sources " + (", ".join(map(cli._safe, knowledge_sources.configured(cfg))) or "None configured"))
    embeddings = (cfg.get("knowledge") or {}).get("allow_embeddings") is True
    print("Local embeddings " + ("authorized" if embeddings else "off"))
    for root in cfg.get("file_roots") or []:
        scope = " | OneDrive, manual checks only | " if file_sources.metadata_only(root) else " includes subfolders of "
        print(cli._safe(root["name"]) + scope + locations.file(root["path"]))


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
            invoke(cfg, "maintenance", "remind", str(items.index(item)+1), "--until", until, selection=item)
            return
        if item.until:
            invoke(cfg, "maintenance", "remind", str(items.index(item)+1), "--until", "clear", selection=item)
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
                return invoke(cfg, "maintenance", "accept-counts", source, "--yes", selection=current["started"])
        return finish_check(verify(cfg, source))
    if name == "live":
        return finish_check(recheck(cfg, items[0].source))
    if name == "refresh":
        from commands import intentions
        return finish_check(intentions.refresh(cfg))
    if name == "review":
        invoke(cfg, "maintenance", "review")
        invoke(cfg, "setup", "--review")
    elif name == "settings":
        invoke(cfg, "maintenance", "settings")
    elif name == "signin":
        invoke(cfg, "signin")
    elif name == "check":
        invoke(cfg, "doctor", "--refresh")
    elif name == "folder":
        folders(cfg)
    elif name == "delete":
        purge(cfg)
    elif name == "wiki":
        invoke(cfg, "setup", "--change", "wiki")
    elif name == "timer":
        jobs = invoke(cfg, "schedule")
        existing = any(job["name"] == "knowledge" for job in jobs or [])
        if not existing:
            setup._explain("Manual checks only. No automatic knowledge refresh is saved here.")
        if jobs:
            choice = choose("Schedule settings", [("Change the refresh interval" if existing else
                                                   "Set up automatic checks", "change"),
                            ("Remove a saved job", "remove"), ("Finish viewing", "done")])
            if choice == "done":
                return
            if choice == "remove":
                job = choose("Remove which job?", [(j["name"], j) for j in jobs])
                if consent("Remove " + job["name"] + " from this schedule?"):
                    return invoke(cfg, "schedule", "remove", job["name"], selection=job)
                return
        elif not consent("Set up automatic checks of approved sources while you are away?"):
            setup._explain("Manual checks only. Nothing scheduled.")
            return
        setup._explain("A schedule lets pm-tools check approved sources even when you are away.",
                       "Only continue if unattended access is allowed. Skip this if you prefer manual checks.",
                       "Full checks cover all approved sources every 12 hours when available.",
                       "Windows can register a scheduled task. On macOS or Linux you must install the schedule separately.")
        hours = choose("Refresh interval. How often should pm-tools check Jira between full checks?",
                       [(f"Every {n} hours", n) for n in (4, 2, 6, 12)] + [("Every hour", 1)])
        at = setup._ask("First start in local time, for example 14:30. [Enter] uses 06:30. ") or "06:30"
        action = "Replace" if existing else "Create"
        if consent(f"{action} the knowledge schedule? Check Jira every {hours} "
                   f"hour{'s' if hours != 1 else ''} starting at {cli._safe(at)} local time. "
                   "Recheck all sources at least every 12 hours when available."):
            invoke(cfg, "schedule", "add", "knowledge", "--at", at, "--every-hours", str(hours))
        else:
            setup._explain("Schedule unchanged. No new checks scheduled.")
    elif name == "setup":
        invoke(cfg, "setup", "--guided")
    elif name == "verify":
        return finish_check(verify(cfg, choose("Verify one source", [(n, n) for n in states])))
    elif name.startswith("sync "):
        return finish_check(verify(cfg, name[5:]))


def run(cfg, args):
    if not setup._tty() or not sys.stdout.isatty() or getattr(args, "json", False) or getattr(args, "yes", False):
        sys.exit("Use guided maintenance in a private terminal without --json or --yes.")
    progress.finish()
    print("Guided Doctor. Only approved changes are saved.")
    try:
        states, items, summary = invoke(cfg, "maintenance", "status")
        print(cli._safe(summary) or "No open collection alerts. Live access has not been tested here.")
        usable = [s for s, v in states.items() if v["status"] == "complete"]
        print("Verified sources " + (", ".join(map(cli._safe, usable)) or "none") + ". Private notes remain separate.")
        options = []
        repair = None
        for service, (location, variable, _) in cfg.get("_unavailable", {}).items():
            label = config.SERVICE_NAMES[service]
            print(f"{label} sign-in unavailable. Choose [S] to manage sign-ins or continue with another task.")
            if variable and repair is None and config.credential_path(location):
                repair = location
                options += [(f"Retry {label} sign-in", "retry"),
                            (f"Use a replacement variable for {label}", "replace")]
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
        if repair and name in ("retry", "replace"):
            return invoke(cfg, "signin", selection={"location": repair, "action": name})
        return action(cfg, name, items, states)
    except Back:
        return
    except (KeyboardInterrupt, EOFError):
        print("Stopped the current check.")
    except diagnostics.InputError as error:
        sys.exit(cli._safe(error))
