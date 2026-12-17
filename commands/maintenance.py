"""Interactive continuations for Doctor. No automatic writes or collection."""
from pathlib import Path
from types import SimpleNamespace
import sys

from commands import file_setup, guided, knowledge as cli, setup
from core import config, diagnostics, health, knowledge, knowledge_sources, progress


class Back(Exception):
    pass


def choose(title, options):
    """Show at most six options at once, including a way back."""
    offset = 0
    while True:
        print("\n" + title)
        rows = options[offset:offset+6]
        for i, (label, _) in enumerate(rows, 1):
            print(f"  {i}. {cli._safe(label)}")
        more = len(options) > 6
        answer = setup._ask("Number" + (", m for more" if more else "") + " or Enter to go back ").lower()
        if not answer or answer == "q":
            raise Back
        if more and answer == "m":
            offset = offset+6 if offset+6 < len(options) else 0
        elif answer.isdecimal() and len(answer) <= 2 and 1 <= int(answer) <= len(rows):
            return rows[int(answer)-1][1]
        else:
            print("Choose a number shown above.")


def consent(prompt):
    return setup._ask(prompt + " [y/N] ").casefold() in ("y", "yes")


def invoke(cfg, *args):
    import pm
    progress.finish()
    return pm._main(["--config", str(cfg["_config_path"]), *args])


def verify(cfg, source):
    current = health.inspect(cfg).get(source)
    if current is None:
        print("Collection stopped. Local copies and saved selections have not been deleted.")
        return
    restart = current.get("restart_required", False)
    if current.get("retry_at") and knowledge.now() < current["retry_at"]:
        print("Service wait in effect until " + current["retry_at"])
        return
    verb = "Restart this inventory" if restart else "Verify now from the last eligible checkpoint"
    if not consent(f"{verb} for {cli._safe(source)}? Read up to 20 pages and update local evidence."):
        print("Verification deferred. Doctor will show the current coverage when you return.")
        return
    with knowledge.connect(cfg) as db, knowledge.writer(cfg), progress.running():
        result = knowledge.refresh(db, cfg, [source], 20, restart, False, progress.note, progress.start)
    cli._print({"coverage": result})
    if not health.limitation(result[source]):
        print("Collection verified. Review any source limitations above.")
    else:
        print("Coverage still limited. You can continue here.")


def reloaded(cfg):
    return dict(config.load_config(cfg["_config_path"]), _selection=cfg.get("_selection", "selected"))


def folders(cfg):
    choices = [("Add a folder", None)]
    choices.extend((r["name"], i) for i, r in enumerate(cfg.get("file_roots") or []))
    index = choose("Knowledge folders", choices)
    remove = False
    if index is not None:
        remove = choose("Manage this folder", [("Change location or settings", False),
                                                ("Stop collecting", True)])
    result = file_setup.configure(cfg, SimpleNamespace(yes=False, json=False), index, remove)
    if result.get("verify"):
        print("Folder saved.")
        verify(reloaded(cfg), result["verify"])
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
    if name == "defer":
        health.defer(cfg, items)
        print("Reminder deferred for one day. Coverage warnings stay visible.")
        return
    if name == "review":
        health.remember(cfg, review=True)
        invoke(cfg, "setup", "--review")
    elif name == "settings":
        describe(cfg)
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
        if consent("Set or replace the knowledge refresh every 12 hours for all configured sources?"):
            at = setup._ask("First local start [06:30] ") or "06:30"
            if consent(f"Approve recurring reads and index updates starting at {at}?"):
                invoke(cfg, "schedule", "add", "knowledge", "--at", at)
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
    while True:
        try:
            cfg = reloaded(cfg)
            states = health.inspect(cfg)
            items = health.concerns(cfg, states)
            print(health.summary(cfg, states) or "No open collection alerts. Live access has not been tested here.")
            usable = [s for s, v in states.items() if v["status"] == "complete"]
            print("Verified sources " + (", ".join(map(cli._safe, usable)) or "none") + ". Private notes remain separate.")
            options = []
            if items and items[0][0] < 3:
                _, source, detail = items[0]
                if source:
                    problem = states[source]
                    if problem.get("reason"):
                        print(cli._safe(problem["reason"]))
                    if source == "confluence" and problem.get("cause") in ("scope", "missing", "denied", "record"):
                        options.append(("Repair Confluence reference", "wiki"))
                    elif source.startswith("files:") and problem["status"] in ("restricted", "unavailable"):
                        options.append(("Check folder location", "folder"))
                    options.append(("Continue verification for " + source, "sync " + source))
                elif "review" in detail:
                    options.append(("Resume settings review", "review"))
                else:
                    options.append(("Review automation", "timer"))
            options += [("Verify a source", "verify"), ("Add or change a folder", "folder"),
                        ("Manage Confluence links and registers", "wiki"), ("Show active settings", "settings"),
                        ("Review upgrade and optional settings", "review"), ("Check live access", "check"),
                        ("Add product or workstream", "setup"), ("Review automation", "timer"),
                        ("Delete retained evidence", "delete")]
            if items and items[0][0] in (1, 2):
                options.insert(4, ("Remind me tomorrow", "defer"))
            name = choose("Choose an action", list(dict.fromkeys(options)))
            try:
                action(cfg, name, items, states)
            except Back:
                continue
            if name == "defer":
                return
        except (Back, KeyboardInterrupt, EOFError):
            print("Stopped. Return to Doctor to review outstanding checks.")
            return
        except SystemExit as error:
            if isinstance(error.code, str):
                print(cli._safe(error.code))
            elif error.code:
                print("Check incomplete. Review the result above.")
        except diagnostics.InputError as error:
            print(cli._safe(error))
        except Exception as error:
            print(diagnostics.explain(error))
            if not consent("Return to Doctor?"):
                return
