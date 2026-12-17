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
        if saved_kind == "meeting":
            return maintenance.invoke(cfg, "brief", "--reopen", name)
        return maintenance.invoke(cfg, "knowledge", "resume", name)
    if maintenance.consent("Forget this selection only? Sources and notes stay unchanged."):
        maintenance.invoke(cfg, "knowledge", "forget", name, "--yes")


def _save_args(flag):
    if maintenance.consent("Keep this selection privately for later?"):
        return [flag, "saved-" + uuid.uuid4().hex[:12]]
    return []


def perform(cfg, task):
    invoke = maintenance.invoke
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
    ("Prepare for a meeting", "meeting"), ("Brief my director", "director"),
    ("Remember something", "note"), ("Fix a problem or verify coverage", "repair"),
    ("Capture a commitment", "follow"), ("Understand a decision", "decision"),
    ("Review outstanding risks in local evidence", "risk"), ("Understand my product", "product"),
    ("Include or change a knowledge source", "sources"),
]


def run(cfg, args):
    if (not setup._tty() or not sys.stdout.isatty() or args.json or args.product or args.workstream
            or args.cached or args.refresh or args.all or args.out):
        sys.exit("Use pm today --guided in a private terminal without scope or output options.")
    progress.finish()
    while True:
        try:
            cfg = maintenance.reloaded(cfg)
            warning = health.summary(cfg)
            if warning:
                print(maintenance.cli._safe(warning))
            task = maintenance.choose("What would you like to do?", TASKS)
            try:
                perform(cfg, task)
            except maintenance.Back:
                continue
        except (maintenance.Back, EOFError, KeyboardInterrupt):
            return
        except SystemExit as error:
            if isinstance(error.code, str):
                print(maintenance.cli._safe(error.code))
            elif error.code:
                print("Task incomplete. Review the result above.")
        except Exception as error:
            print(diagnostics.explain(error))
            if not maintenance.consent("Return to Today?"):
                return
