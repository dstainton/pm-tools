"""Private selection of a stored task or refresh target."""
from commands import maintenance, setup


def _input(label):
    value = setup._ask(label + " ([Enter] to go back) ")
    if not value or value.casefold() == "q":
        raise maintenance.Back
    return value


def resume(cfg, scope=()):
    saved, active, drafts, checks, count = maintenance.invoke(cfg, "saved", "list", *scope)
    from commands.saved import size
    notes = [n for n in active if n.get("follow_up")] if active is not None else None
    work = [arg for arg in scope if arg.startswith(("--product=", "--workstream="))]
    items = [(f"Outstanding actions ({count})", "actions"),
             (f"My follow-ups ({size(notes)})", "notes"),
             (f"Notes and reminders ({size(active)})", "inbox"),
             (f"Saved files, reports, briefs and worksheets ({size(drafts)})", "drafts"),
             (f"Saved questions and meeting choices ({size(saved)})", "saved"),
             (f"Unfinished checks ({checks})", "health")]
    while True:
        kind = maintenance.choose("Return to work", items, shortcuts={
            "all notes": "inbox", "follow": "notes", "investigations": "saved"})
        try:
            return _resume(cfg, kind, scope, work, saved, active, notes, drafts, checks, count)
        except maintenance.Back as stop:
            if stop.args != ("back",):
                raise


def _resume(cfg, kind, scope, work, saved, active, notes, drafts, checks, count):
    from commands import tasks
    if ({"notes": notes, "inbox": active, "drafts": drafts, "saved": saved}.get(kind, []) is None
            or (kind == "actions" and count == "unavailable") or (kind == "health" and checks == "unavailable")):
        print("This group is unavailable. Check local storage and permissions. Other groups remain available.")
        return
    if kind == "actions":
        if not count:
            print("No outstanding actions. Use pm saved actions to review personal choices.")
            return
        return tasks.review_action(cfg, work, outstanding=True)
    if kind in ("inbox", "drafts", "notes"):
        return tasks.drafts(cfg, scope) if kind == "drafts" else tasks.notes(cfg, kind == "notes", work)
    if kind == "health":
        if not checks:
            print("No unfinished checks in the selection.")
            return
        if work and not maintenance.consent("Open diagnostics for the whole profile?"):
            return
        return maintenance.invoke(cfg, "doctor", "--guided")
    label, name, saved_kind = maintenance.choose("Saved privately. Reopening rechecks current evidence.",
                                                  [(row[0], row) for row in saved])
    label = maintenance.cli._safe(label)
    if maintenance.choose(label, [("Reopen", True), ("Forget this selection", False)]):
        from commands import credentials
        if cfg.get("_config_path"):
            cfg = credentials.load(cfg["_config_path"], expected=cfg["_revision"], resume_read=True,
                                   services=("jira",))
        if saved_kind == "meeting":
            return maintenance.invoke(cfg, "brief", "--reopen", name)
        return maintenance.invoke(cfg, "knowledge", "resume", name)
    if maintenance.consent(f"Forget {label}? Sources and notes stay unchanged."):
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
    groups = [("Targeted reads", ("live", "folder", "epic", "scope", "tree", "register")),
              ("Index updates", ("auto", "incremental")),
              ("Verification or resumption", ("full", "continue", "verify"))]
    while True:
        kind = maintenance.choose("Refresh information", groups, shortcuts={v for _, v in choices})
        if not isinstance(kind, tuple):
            break
        try:
            kind = maintenance.choose("Choose the check", [row for row in choices if row[1] in kind])
            break
        except maintenance.Back as stop:
            if stop.args != ("back",):
                raise
    if kind == "verify":
        return maintenance.action(cfg, "verify", [], maintenance.invoke(cfg, "maintenance", "status")[0])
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
        path = setup._ask("Document path inside this folder, or [Enter] to verify the folder ")
        if not path:
            return maintenance.verify(cfg, "files:" + name)
        if path == "q":
            return
        flags = ["--folder=" + name, "--document=" + path]
    elif kind == "scope":
        from commands import tasks
        options, headings = tasks.scope_choices(cfg)
        if not options:
            return maintenance.action(cfg, "setup", [], {})
        flags = ["--" + maintenance.choose("Read current Jira work", options, headings=headings)]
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
    question = setup._ask("Question or words to find ([Enter] for all extracts, [Q] to cancel) ")
    if question.lower() != "q":
        failed = False
        try:
            maintenance.invoke(cfg, "knowledge", "sync", *flags, "--question=" + question)
        except SystemExit as exc:
            if exc.code != 1:
                raise
            failed = True
            print("Live read incomplete. Checking what can be recovered.")
        source = ("files:" + name if kind == "folder" else
                  "confluence" if kind in ("register", "tree") or flags[0].startswith("--page=") else "jira")
        if flags[0].startswith("--url="):
            from core import live
            source = "jira" if live.link(cfg, value)[0] == "issue" else "confluence"
        state = maintenance.invoke(cfg, "maintenance", "status")[0].get(source, {})
        if state.get("held"):
            print("Saved investigations still exclude unverified records.")
            print("Review outstanding checks in this profile’s guided Doctor.")
        if failed:
            return False
