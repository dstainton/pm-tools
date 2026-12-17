"""Small, private Today menu. Delegate each task to the regular parser and handler."""
import sys
import uuid

from commands import inbox, maintenance, setup
from core import diagnostics, health, private_context, progress


def _input(label):
    value = setup._ask(label + " (Enter to go back) ")
    if not value or value.casefold() == "q":
        raise maintenance.Back
    return value


def resume(cfg):
    saved = private_context.catalogue(cfg)
    notes = [n for n in inbox._load(cfg)["notes"] if n.get("follow_up") and not n.get("dropped")]
    items = []
    if health.summary(cfg):
        items.append(("Check maintenance and pending verification", "health"))
    if notes:
        items.append((f"Confirmed follow-ups ({len(notes)})", "notes"))
    if saved:
        items.append((f"Saved investigations and meetings ({len(saved)})", "saved"))
    if not items:
        print("No saved selections or pending work found.")
        return
    kind = maintenance.choose("Return to work", items)
    if kind == "health":
        return maintenance.invoke(cfg, "doctor", "--guided")
    if kind == "notes":
        rows = [(n.get("title") or n["text"][:90], n) for n in reversed(notes)]
        note = maintenance.choose("Review a follow-up", rows)
        print(maintenance.cli._safe(note["text"]))
        if maintenance.consent("Clear the follow-up and keep this note?"):
            maintenance.invoke(cfg, "inbox", "edit", str(note["n"]), "--clear-follow-up")
        return
    label, name, saved_kind = maintenance.choose("Saved privately. Reopening rechecks current evidence.",
                                                  [(row[0], row) for row in saved])
    if maintenance.choose(label, [("Reopen", True), ("Forget this selection", False)]):
        def reopen():
            if saved_kind == "meeting":
                return maintenance.invoke(cfg, "brief", "--reopen", name)
            return maintenance.invoke(cfg, "knowledge", "resume", name)
        reopen()
        if health.summary(cfg) and maintenance.consent("Review incomplete coverage and return to this selection?"):
            maintenance.invoke(cfg, "doctor", "--guided")
            return reopen()
        return
    if maintenance.consent("Forget this selection only? Sources and notes stay unchanged."):
        maintenance.invoke(cfg, "knowledge", "forget", name, "--yes")


def _save_args(flag):
    if maintenance.consent("Keep this selection privately for later?"):
        return [flag, "saved-" + uuid.uuid4().hex[:12]]
    return []


def refresh(cfg):
    from core import file_sources, registers
    choices = [("Read a current issue or page by key or link", "live"),
               ("Update the index with recent changes", "auto"),
               ("Verify all sources in full", "full"),
               ("Check one folder or document", "folder"),
               ("Read an epic and its direct children", "epic"),
               ("Read a product or workstream", "scope"),
               ("Read a Confluence hierarchy", "tree"),
               ("Read a register", "register"),
               ("Run a batch update now", "incremental"),
               ("Continue unfinished checks only", "continue"),
               ("Verify one source", "verify")]
    kind = maintenance.choose("Refresh information", choices)
    if kind == "verify":
        return maintenance.action(cfg, "verify", [], health.inspect(cfg))
    if kind in ("auto", "full", "incremental", "continue"):
        flags = [] if kind == "auto" else ["--" + kind]
        scope = "unfinished sources only" if kind == "continue" else "all approved sources"
        if maintenance.consent(f"Read {scope} and update the local index? Unfinished scans resume."):
            maintenance.invoke(cfg, "knowledge", "sync", *flags)
        return
    if kind == "folder":
        roots = file_sources.roots(cfg)
        if not roots:
            return maintenance.folders(cfg)
        name = maintenance.choose("Approved folders", [(r["name"], r["name"]) for r in roots.values()])
        path = setup._ask("Document path inside this folder, or Enter to verify the folder ")
        if not path:
            return maintenance.verify(cfg, "files:" + name)
        if path == "q":
            return
        flags = ["--folder=" + name, "--document=" + path]
    elif kind == "scope":
        options = [(key.title() + " • " + (row.get("name") or row["abbrev"]), [f"--{key}=" + row["abbrev"]])
                   for key in ("product", "workstream") for row in cfg.get(key+"s", [])]
        if not options:
            return maintenance.action(cfg, "setup", [], {})
        flags = maintenance.choose("Read current Jira work", options)
    elif kind == "register":
        options = [(r["name"], ["--register=" + r["name"]]) for r in registers.settings(cfg)]
        if not options:
            return maintenance.action(cfg, "wiki", [], {})
        flags = maintenance.choose("Read current register", options)
    elif kind == "tree":
        value = _input("Confluence page link or number")
        flags = ["--tree=" + value]
    elif kind == "epic":
        flags = ["--epic=" + _input("Epic key")]
    else:
        value = _input("Paste a link, a page number or Jira keys separated by spaces")
        if value.startswith("https://"):
            flags = ["--url=" + value]
        elif value.isdecimal():
            flags = ["--page=" + value]
        else:
            flags = ["--issue=" + key for key in value.split()]
    print("Live read only. Older conflicting copies will be withheld. No changes to the source.")
    question = setup._ask("Question or words to find (Enter for all extracts, q to cancel) ")
    if question.lower() != "q":
        try:
            maintenance.invoke(cfg, "knowledge", "sync", *flags, "--question=" + question)
        except SystemExit as exc:
            if exc.code != 1:
                raise
            print("Live read incomplete. Checking what can be recovered.")
        source = ("files:" + name if kind == "folder" else
                  "confluence" if kind in ("register", "tree") or flags[0].startswith("--page=") else "jira")
        if flags[0].startswith("--url="):
            from core import live
            source = "jira" if live.link(cfg, value)[0] == "issue" else "confluence"
        state = health.inspect(cfg).get(source, {})
        if state.get("held"):
            print("Saved investigations still exclude unverified records.")
            maintenance.recheck(cfg, source)


def home(cfg):
    from core import paths, state, knowledge
    from pathlib import Path
    checkpoint = state.load_checkpoint(paths.changes_path(cfg))
    if checkpoint and checkpoint.get("_through"):
        print("Catch-up comparison saved through " + maintenance.cli._safe(checkpoint["_through"]))
    count = len(private_context.catalogue(cfg))
    follow = sum(bool(n.get("follow_up") and not n.get("dropped")) for n in inbox._load(cfg)["notes"])
    if count or follow:
        print(f"Saved questions or meetings {count}. Confirmed follow-ups {follow}.")
    if (Path(paths.local_dir(cfg)) / "knowledge.sqlite").is_file():
        with knowledge.connect(cfg) as db:
            job = knowledge.last_refresh(db)
        if job:
            print("Last background check " + job["result"] + " • " + (job["finished"] or job["started"]))


def perform(cfg, task):
    if task == "refresh":
        return refresh(cfg)
    invoke = maintenance.invoke
    if task in ("daily", "lint", "ready", "me", "assess"):
        return invoke(cfg, task)
    if task == "signin":
        return maintenance.action(cfg, "signin", [], {})
    if task == "setup":
        return invoke(cfg, "setup", "--guided")
    if task == "question":
        question = _input("What do you want to find in authorized evidence?")
        return invoke(cfg, "knowledge", "ask", " " + question, *_save_args("--save"))
    if task == "resume":
        return resume(cfg)
    if task == "repair":
        return invoke(cfg, "doctor", "--guided")
    if task == "sources":
        source = maintenance.choose("Add or change a source", [("Folder", "folder"),
                                      ("Confluence", "wiki"), ("Product or workstream", "setup")])
        return maintenance.action(cfg, source, [], {})
    if task in ("note", "follow"):
        text = _input("What should the note say?")
        extra = ["--follow-up"] if task == "follow" else []
        if task == "follow" and not maintenance.consent("Keep this follow-up in your inbox?"):
            return
        return invoke(cfg, "note", *extra, "--", text)
    if task == "meeting":
        audience = _input("Meeting name")
        topic = setup._ask("Private topic to check (optional) ")
        extra = ["--topic=" + topic] if topic else []
        return invoke(cfg, "brief", "--facts", "--for=" + audience, *extra, *_save_args("--save-private"))
    if task in ("decision", "risk"):
        question = _input("What decision do you want to understand?") if task == "decision" else "outstanding risks"
        # Python 3.9 cannot resume an optional positional after intervening flags.
        value = " " + question if question.startswith("-") else question
        return invoke(cfg, "knowledge", "ask", value, "--lexical", *_save_args("--save"))
    if task == "away":
        return invoke(cfg, "changes")
    if task == "director":
        return invoke(cfg, "report", "--facts", "--audience", "leadership")
    products = cfg.get("products") or []
    if not products:
        return invoke(cfg, "assess")
    selected = maintenance.choose("Product", [(p.get("name") or p["abbrev"], p["abbrev"]) for p in products])
    return invoke(cfg, "report", "--facts", "--product=" + selected)


TASKS = [
    ("Resume saved work or follow-ups", "resume"), ("Catch up after time away", "away"),
    ("Prepare for a meeting", "meeting"), ("Refresh information or read a current issue or page", "refresh"),
    ("Remember something", "note"), ("Fix a problem or verify coverage", "repair"),
    ("Capture a commitment", "follow"), ("Understand a decision", "decision"),
    ("Review outstanding risks in local evidence", "risk"), ("Understand my product", "product"),
    ("Include or change a knowledge source", "sources"), ("Brief my director", "director"),
    ("Prepare for Daily Scrum", "daily"), ("Find refinement gaps", "lint"),
    ("Check planning readiness", "ready"), ("See my assigned work", "me"),
    ("Search authorized knowledge", "question"), ("Change setup or enable local AI", "setup"),
]


def available_tasks(cfg):
    if cfg.get("workstreams"):
        return TASKS
    # Preserve shortcuts for capture and recovery before the first daily view.
    return [TASKS[0], ("Assess the Jira project", "assess"), ("Continue setup for Today", "setup"),
            *TASKS[3:9], TASKS[-2], TASKS[10]]


def run(cfg, args):
    if (not setup._tty() or not sys.stdout.isatty() or args.json or args.product or args.workstream
            or args.cached or args.refresh or args.all or args.out):
        sys.exit("Use pm today --guided in a private terminal without scope or output options.")
    progress.finish()
    while True:
        task = None
        try:
            cfg = maintenance.reloaded(cfg)
            warning = health.summary(cfg)
            if warning:
                print(maintenance.cli._safe(warning))
            try:
                home(cfg)
            except (Exception, SystemExit):
                print("Some private context could not be read. Check storage before saving changes.")
            task = maintenance.choose("What would you like to do?", available_tasks(cfg), sign_in=True)
            try:
                perform(cfg, task)
            except maintenance.Back:
                continue
        except (maintenance.Back, EOFError, KeyboardInterrupt):
            return
        except SystemExit as error:
            if task in (None, "signin"):
                raise
            if isinstance(error.code, str):
                print(maintenance.cli._safe(error.code))
            elif error.code:
                print("Task incomplete. Review the result above.")
        except diagnostics.InputError as error:
            print(maintenance.cli._safe(error))
        except Exception as error:
            print(diagnostics.explain(error))
            if not maintenance.consent("Return to Today?"):
                return
