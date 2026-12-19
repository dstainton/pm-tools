"""Private selection of a stored task or refresh target."""
from commands import inbox, maintenance, setup
from core import health, private_context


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
            print("Review outstanding checks with pm doctor --guided.")
