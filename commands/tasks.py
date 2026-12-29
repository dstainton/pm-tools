"""A single, explicit choice of professional outcome. Use the same command handlers."""
from pathlib import Path
import re
import sys

from commands import credentials, intentions, maintenance, setup
from commands.knowledge import _safe
from commands.maintenance import Back, choose, consent, invoke
from core import (config, knowledge_sources,
                  private_context, report_profiles, resources, working)


TASKS = {
    "day": "Review today’s priorities and follow-ups",
    "planning": "Prepare for Sprint Planning",
    "refinement": "Prepare for refinement and draft improvements",
    "meeting": "Prepare a meeting brief",
    "report": "Prepare an update",
    "note": "Capture a thought",
    "saved": "Return to saved work",
    "role": "Change my working role",
    "assignments": "Review my assignments and blockers",
    "issue": "Inspect an issue from my work or by key",
    "scrum": "Prepare for Daily Scrum",
    "investigate": "Investigate a decision or question",
    "changes": "Catch up on changes",
    "triage": "Review issues that need attention",
    "commitments": "Review outstanding follow-ups",
    "notes": "Find a note or change its reminder",
    "drafts": "Review a draft, apply edits, or distribute an update",
    "assess": "Assess a Jira space and find unclaimed work",
    "overview": "Review product delivery and risks",
    "risks": "Find outstanding risks in approved evidence",
    "coverage": "Check Jira space coverage and overlap",
    "setup": "Connect Jira or change scope and sources",
    "repair": "Repair access or recover interrupted checks",
    "refresh": "Refresh sources or verify current information",
    "status": "Check source freshness and omissions",
    "signin": "Restore a sign-in",
    "model": "Configure optional local AI",
    "schedule": "Review or schedule source checks",
    "commitment": "Capture a commitment or follow-up",
    "software": "Update pm-tools software",
    "action": "Review a saved daily action",
    "summary": "Review my saved overview without checking live sources",
}
FIRST = {
    "pm": "day planning meeting report triage overview",
    "analyst": "refinement drafts investigate planning meeting report",
    "scrum-master": "scrum planning triage changes day meeting",
    "developer": "assignments issue scrum changes triage note",
    "service-designer": "investigate meeting changes report note saved",
    "mixed": "day assignments note investigate meeting report",
}
ALIASES = {"connect a project or change scope and sources": "setup",
           "follow up": "commitment", "update software": "software", "sprint planning": "planning", "daily scrum": "scrum", "daily": "scrum",
           "refine": "refinement", "draft": "drafts", "update": "report",
           "meetings": "meeting", "resume": "saved",
           "today": "day", "catch up": "changes", "me": "assignments", "show": "issue",
           "roles": "role", "investigation": "investigate", "connect": "setup"}
AUDIENCES = {"pm": "Product management", "work": "Team", "analyst": "Business analyst",
             "developer": "Developer", "service-designer": "Service designer",
             "leadership": "Leadership", "partner": "Partner"}
SCOPED = {"day", "planning", "refinement", "meeting", "report", "assignments", "issue",
          "scrum", "investigate", "risks", "changes", "triage", "overview"}
WINDOWED = {"assignments", "changes", "report", "meeting", "overview"}
PURPOSES = {
    "Work and changes": "day assignments issue changes triage action overview summary",
    "Team activities": "planning refinement scrum meeting report",
    "Capture and return": "note commitment notes commitments drafts saved",
    "Evidence and risks": "investigate risks assess coverage",
    "Sources": "setup signin status refresh repair schedule model",
    "Role and software": "role software",
}
SHORTCUTS = {**{k: k for k in TASKS}, **ALIASES, "more": "more", "find": "more",
             "help": "help", "settings": "settings"}


def help_page(topic, prefix):
    key = ALIASES.get(topic, topic)
    if key == "tasks":
        return ("Open " + (prefix or "pm") + " task to choose by name or number.\n"
                "Topic help: pm help planning | pm help refinement | pm help meeting\n"
                + "\n".join(f"{key:<14} {label}" for key, label in TASKS.items()) + "\n")
    effect = {"planning": "Group candidates by verified Epic, explain readiness, and check delivery history.",
              "refinement": "Save a worksheet. Use --facts to skip AI. Changing working roles keeps edits. Review before a Jira write.",
              "meeting": "Check Sprint dates and save an audience brief. Optionally save private choices. Reopen from Saved work with the same Sprint ID."}
    return f"{TASKS[key]}\n{effect[key]}\n" + (f"{prefix} task {key}\n" if prefix else "Keep this profile and open task.\n")


def guidance(cfg):
    """Offline only. A help selection can never start the described task."""
    from core import terminal
    print(terminal.controls("Choose work by name or number. Type /word to search. [B] goes back and [Q] cancels."))
    while True:
        topic = choose("Get help", [
            ("Find a task and see how to start", "tasks"), ("Examples by working role", "roles"),
            ("What the terms mean", "terms"), ("Help with a command", "command"),
            ("Recover after an interruption", "recover"), ("All commands", "all")])
        try:
            return _guidance(cfg, topic)
        except Back as stop:
            if stop.args != ("back",):
                raise


def _guidance(cfg, topic):
    from core import terminal
    if topic == "terms":
        print("A Jira space contains issues. A workstream selects work with a saved rule.\n"
              "A product groups workstreams. Unclaimed issues match no workstream.\n"
              "A role orders tasks. An audience limits what a draft can show.")
    elif topic == "recover":
        print("Open pm > Return to saved work. Use the original settings and folder.\n"
              "For unfinished checks choose Repair access. Run pm doctor to inspect coverage.\n"
              "Check uncertain writes at the destination before trying again.")
    elif topic == "command":
        return invoke(cfg, "help", _ask("Command name").split()[0])
    elif topic == "tasks":
        while True:
            group = choose("Find a task", [(g, g) for g in PURPOSES])
            try:
                key = choose(group, [(TASKS[k], k) for k in PURPOSES[group].split()])
                break
            except Back as stop:
                if stop.args != ("back",):
                    raise
        need = "Use a private terminal and the original profile."
        if key in ("assignments", "issue", "assess", "coverage"):
            need = "Connect a Jira space. You can start before adding a workstream."
        elif key in ("risks", "investigate"):
            need = "Use the profile with permission to search the selected local evidence."
        elif key in SCOPED or key == "action":
            need = "Connect Jira and choose a workstream you can read."
        result = {
            "day": "See priorities here. Review retained suggestions in Saved work.",
            "assignments": "See assigned work and a link to the local view.",
            "issue": "Read the current issue and open its Jira link here.",
            "changes": "Open the local catch-up file. A complete default check updates catch-up history.",
            "triage": "Review numbered proposals here. Only an approved change goes to Jira.",
            "action": "Find a saved number. A reminder stays local. Check Jira after an approved change.",
            "overview": "Find the Product management report in Saved work. It shares update history.",
            "summary": "Read the local overview here without contacting services.",
            "planning": "Find the planning report in Saved work. Jira stays unchanged.",
            "refinement": "Edit the worksheet locally. Return to Saved work to review changes before sending.",
            "scrum": "Open the local Daily Scrum file from the link shown here.",
            "meeting": "Find the audience brief in Saved work. Private preparation appears separately here.",
            "report": "Find the audience draft in Saved work. Distribution needs separate approval.",
            "note": "Find the note in this profile’s inbox. Check whether that folder is shared.",
            "commitment": "Find the new follow-up in the inbox and Saved work.",
            "notes": "Read the inbox here. Changes to a reminder stay in that inbox.",
            "commitments": "Review open follow-ups here. Completing one updates the inbox.",
            "drafts": "Open a saved copy here. Sharing and applying edits are separate choices.",
            "saved": "Open the original copy here. Reopening a question checks evidence again.",
            "investigate": "Read the answer and citations here. Save the question to ask again later.",
            "risks": "Review leads here. Verify current risks in the original register.",
            "assess": "Open the local backlog assessment from the link shown here.",
            "coverage": "Check overlaps and unclaimed work here. Jira stays unchanged.",
            "setup": "Review proposed settings before saving them in this profile.",
            "signin": "Verify access here. Keep credentials in the protected store.",
            "status": "Check local coverage and omissions here without refreshing the index.",
            "refresh": "Read a source here or approve an index update. Resume unfinished checks from Saved work.",
            "repair": "Review diagnostics here. Check which sources a proposed repair affects.",
            "schedule": "Check saved times here and verify registration in the operating system.",
            "model": "Review local drafting settings in this profile. Search has separate permission.",
            "role": "Choose one task or confirm a profile change. Check the role at the next menu.",
            "software": "Check the build and launcher here before replacement. Review settings separately.",
        }[key]
        command = terminal.emphasis("pm task " + key, terminal.capabilities(), command=True)
        print(f"pm > Find another task > {group} > {TASKS[key]}\n{need}\n  {command}\n{result}")
    else:
        return invoke(cfg, "help", topic)


def _ask(label, optional=False):
    while True:
        answer = setup._ask(label + " ([B] back, [Q] cancel) ")
        if answer.casefold() == "b":
            raise Back("back")
        if answer.casefold() == "q":
            raise Back
        if answer or optional:
            return answer
        print("Enter a value or [Q] to leave.")


def primary_tasks(view, configured, grouped):
    first = FIRST[view].split()
    if not configured:
        first = ["setup", "note", "commitment", "saved", "role"]
    elif not grouped:
        first = ["assess", "assignments", "note", "setup", "investigate", "saved", "commitment"]
    return list(dict.fromkeys(first + ["role", "saved"]))


def _selection(view, configured, grouped, search):
    first = primary_tasks(view, configured, grouped)
    rows = [(TASKS[k], k) for k in first]
    while True:
        key = choose("What would you like to accomplish?", rows, page_size=len(rows),
                     shortcuts=SHORTCUTS, primary=True)
        if key != "more" and not key.startswith("/"):
            return key
        try:
            return find(key[1:] if key.startswith("/") else "", search=search)
        except Back as stop:
            if not stop.args:
                raise


def _matches(key, word):
    terms = {"refresh": "update sources index collect sync", "report": "prepare report draft",
             "software": "upgrade install release", "issue": "Jira ticket",
             "changes": "catch up since last review", "planning": "backlog readiness",
             "triage": "overdue unassigned blocked mention", "repair": "doctor access",
             "signin": "login credentials", "schedule": "timer"}
    names = [TASKS[key], key, terms.get(key, ""), *(a for a, task in ALIASES.items() if task == key)]
    return any(working.normalize(word) in working.normalize(name) for name in names)


def find(word="", group=None, search=None):
    while True:
        if not group and not word:
            group = choose("Find another task", [(k, k) for k in PURPOSES],
                           shortcuts=SHORTCUTS, search=True)
            if group.startswith("/") or group == "more":
                word, group = group[1:] if group != "more" else "", None
                continue
            if group not in PURPOSES:
                return group
        keys = PURPOSES[group].split() if group and not word else TASKS
        rows = [(TASKS[k], k) for k in keys if _matches(k, word)]
        if not rows:
            print("No match for " + _safe(word) + ". Try another word.")
            word = ""
            continue
        try:
            key = choose("Results for " + _safe(word) if word else group, rows, search=True,
                         shortcuts=SHORTCUTS)
        except Back as stop:
            if not stop.args:
                raise
            if word:
                word = ""
            else:
                group = None
            continue
        if key.startswith("/") or key == "more":
            query = key[1:] if key != "more" else ""
            if query and not any(_matches(name, query) for name in TASKS):
                print("No match for " + _safe(query) + ". Try another word.")
                continue
            word = query
            continue
        if search is not None:
            search.update(group=group, word=word)
        return key


def scope_choices(cfg):
    rows, headings = [], {}
    streams = cfg["workstreams"]
    def add(w):
        rows.append(("  " + (w.get("name") or "Workstream") + " (" + w["abbrev"] + ")",
                     "workstream=" + w["abbrev"]))
    for product in cfg.get("products") or []:
        code = product["abbrev"]
        children = [w for w in streams if w.get("product") == code]
        if children:
            rows.append(((product.get("name") or "Product") + " (" + code + ")", "product=" + code))
            for child in children:
                add(child)
    standalone = [w for w in streams if not w.get("product")]
    if standalone:
        headings["workstream=" + standalone[0]["abbrev"]] = "Workstreams without a product"
        for w in standalone:
            add(w)
    return rows, headings


def _scope(cfg, args, interactive, key):
    if args.project or args.product or args.workstream or not interactive:
        return
    rows, headings = scope_choices(cfg)
    if not rows and key in ("investigate", "risks"):
        projects = knowledge_sources.projects(cfg)
        if len(projects) > 1:
            args.project = choose("Which Jira space?", [(p, p) for p in projects])
    if len(cfg["workstreams"]) == 1 and key in ("investigate", "risks", "meeting"):
        args.workstream = cfg["workstreams"][0]["abbrev"]
        print("Using only " + _safe(args.workstream) + ".")
    if len(cfg["workstreams"]) > 1:
        label = "All workstreams"
        if key in ("assignments", "issue"):
            label += " and unclaimed issues in configured Jira spaces"
        elif key in ("investigate", "risks"):
            label += " and other approved evidence"
        selected = choose("Which work? A product includes its members only.",
                          rows + [(label, "all")], default="all", headings=headings)
        if selected != "all":
            field, value = selected.split("=", 1)
            setattr(args, field, value)


def _audience(cfg, requested):
    if requested:
        for key, name in AUDIENCES.items():
            if working.normalize(requested) in (key, working.normalize(name)):
                return key
        sys.exit("Unknown audience. Choose " + ", ".join(AUDIENCES.values()) + ".")
    print("Saved audience: " + AUDIENCES[report_profiles.resolve(cfg, None)])
    return choose("Who will read this?", [(v, k) for k, v in AUDIENCES.items()],
                  default=report_profiles.resolve(cfg, None))


def _selected(cfg, args):
    from core.products import filter_by_product
    rows = config.filter_workstreams(cfg, args.workstream)
    return filter_by_product(cfg, rows, args.product) if args.product else rows


def _sprint(cfg, args):
    from core import window
    rows = invoke(cfg, "sprints", *_flags(args, ("product", "workstream")))
    if not rows:
        return None
    from core import locations
    options = [(f"{locations.sprint(cfg, s)} | {s['start']} to {s['end']} | ID {s['id']} | {window.currency(s)}",
                "id:" + str(s["id"])) for s in rows]
    return choose("Which Jira Sprint? Check the dates.", options + [("Another period", "other")],
                  default="other")


def _comparison(cfg, args, key):
    """Read the matching private pointers without starting another evidence check."""
    from commands import brief, changes
    from core import artifacts, audience, state, window
    scope = dict(cfg, _workstreams=_selected(cfg, args))
    def display(kind, code, token, date):
        date = window.parse_date(date)
        value = artifacts.previous_link(scope, kind, code, token, str(date)) if date else "First look"
        print(_safe(code) + " | " + value)

    if key in ("overview", "report"):
        who = "pm" if key == "overview" else args.audience
        prior = state.load_checkpoint(audience.state_path(scope, who, args))
        for ws in scope["_workstreams"]:
            code = ws["abbrev"]
            row = prior.get(code)
            token = row.get("_ran_at") if isinstance(row, dict) else None
            display("report", code, token, token)
    elif key == "meeting":
        prior = state.load_checkpoint(brief._meeting_path(scope, args.meeting))
        display("brief", args.meeting, prior.get("_comparison_id"), prior.get("_last"))
    elif key == "changes":
        _, prior = changes._checkpoint(scope)
        display("changes", "changes", prior.get("_comparison_id"), prior.get("_through"))


def _period(cfg, args, key):
    if args.since or args.sprint or args.days or args.period:
        return
    _comparison(cfg, args, key)
    options = [("Review open Sprints and dates", "sprint"), ("From a calendar date", "date")]
    default = "snapshot" if key == "assignments" else "comparison"
    options.insert(0, ("Open now" if default == "snapshot" else "Since last comparison or first look", default))
    while True:
        selection = choose("Which period?", options, default=default)
        try:
            if selection == "sprint":
                sprint = _sprint(cfg, args)
                if sprint and sprint != "other":
                    args.sprint = sprint
                    return
                continue
            if selection == "date":
                while True:
                    try:
                        args.since = str(working.date(_ask("Start date YYYY-MM-DD")))
                        break
                    except ValueError:
                        print("Enter a valid calendar date.")
            return
        except Back as stop:
            if stop.args != ("back",):
                raise


def _meeting_notes(notes):
    from core import terminal
    print("Private notes added or due in this period. Follow-ups will stay open.")
    for i, note in enumerate(notes, 1):
        label = "Follow-up" if note.get("follow_up") else "Note"
        print(terminal.emphasis(f"{i}.", terminal.capabilities()), label, "|", _safe(note["text"][:68]))
    while True:
        value = _ask("Choose numbers separated by commas. [Enter] skips.", True)
        if not value:
            return []
        numbers = [v.strip() for v in value.split(",")]
        if all(v.isdecimal() and len(v) <= 6 and 1 <= int(v) <= len(notes) for v in numbers):
            return list(dict.fromkeys(notes[int(v)-1]["n"] for v in numbers))
        print(terminal.controls("Use the numbers shown or [Enter] to skip."))


def _save_name(cfg, args, label):
    if args.save:
        return args.save
    while True:
        value = _ask("Save this " + label + " privately? Press [Y] or type a name. [Enter] skips.", True)
        if not value:
            return ""
        if value.casefold() in ("y", "yes"):
            import uuid
            return uuid.uuid4().hex
        if value.casefold() in ("n", "no"):
            return ""
        if re.fullmatch(r"[\w-]{1,48}", value) and not private_context._path(cfg, value).exists():
            return value
        print("Choose an unused name, up to 48 letters, digits, underscores, or hyphens.")


def notes(cfg, commitments=False, scope=()):
    rows = list(reversed(invoke(cfg, "saved", "notes", *scope)))
    if commitments:
        rows = [n for n in rows if n.get("follow_up")]
    if not rows:
        print("No matching saved notes in this inbox.")
        return
    note = choose("Private inbox", [(f"#{n['n']} {n['text'][:72]}", n) for n in rows])
    print(_safe(note["text"]))
    clear = note.get("follow_up")
    if consent("Clear the reminder and keep this note?" if clear else "Make this a follow-up?"):
        resources.check(cfg["_config_path"], cfg["_revision"])
        return invoke(cfg, "inbox", "edit", str(note["n"]), "--clear-follow-up" if clear else "--follow-up", selection=note)
    print("Note retained. No reminder changed.")


def _draft_filter(cfg, rows, flags):
    fields = [("File type", "kind"), ("Audience", "audience"), ("Work", "work"),
              ("Only files with companion JSON", "companion")]
    field = choose("Filter saved files", fields)
    if field == "companion":
        return [*flags, "--companion"]
    if field == "work":
        allowed = {code for row in rows for code in row["scope"]}
        options, headings = scope_choices(cfg)
        options = [(label, value) for label, value in options
                   if (value.startswith("workstream=") and value.split("=")[1] in allowed)
                   or (value.startswith("product=") and not any(
                       arg.startswith(("--product=", "--workstream=")) for arg in flags))]
        work = choose("Which saved work?", options, headings=headings)
        return [arg for arg in flags if not arg.startswith(("--workstream=", "--product="))] + ["--" + work]
    choices = sorted({row[field] for row in rows if row[field]})
    value = choose("Filter by " + field, [(AUDIENCES.get(v, v), v) for v in choices])
    return [arg for arg in flags if not arg.startswith("--" + field + "=")] + ["--" + field + "=" + value]


def _fresh_report(cfg, row):
    from types import SimpleNamespace
    saved = row["repeat"]
    # Replay only explicit, non-authorizing options. Never reuse an output path or sharing consent.
    if [w["abbrev"] for w in _selected(cfg, SimpleNamespace(**saved))] != row["scope"]:
        sys.exit("Work changed. Choose the work for a new update.")
    flags = ["--" + key + "=" + saved[key] for key in
             ("product", "workstream", "since", "sprint", "sources") if saved.get(key)]
    flags.extend("--" + key for key in ("facts", "cached") if saved.get(key))
    if row.get("companion"):
        flags.append("--json")
    return invoke(cfg, "report", "--audience=" + row["audience"], *flags)


def drafts(cfg, scope=()):
    from core import locations
    from commands import saved

    def label(row):
        return " | ".join(filter(None, [row.get("private"), row.get("unavailable"), row["saved"][:19], row["kind"],
                                         row.get("meeting"), row["audience"], ", ".join(row["scope"]),
                                         row["period"], locations.file(row["path"])]))

    filters = [list(scope)]
    while True:
        flags = filters[-1]
        rows = invoke(cfg, "saved", "drafts", *flags)
        if not rows:
            print("No saved drafts for this selection.")
            if len(filters) == 1:
                return
            filters.pop()
            continue
        try:
            row = choose("Choose a private draft. [F] filters by work, file type or audience.",
                         [(label(row), row) for row in rows], shortcuts={"f": "filter"})
        except Back as stop:
            if stop.args != ("back",) or len(filters) == 1:
                raise
            filters.pop()
            continue
        try:
            if row == "filter":
                filters.append(_draft_filter(cfg, rows, flags))
                continue
            number = str(rows.index(row) + 1)
            pinned = [*flags, "--revision=" + row["selection"]]
            invoke(cfg, "saved", "open", number, *pinned, selection=row)
            if "--companion" in flags:
                return
            if row["kind"] == "worksheet":
                if consent("Review Jira changes in this revision? Reopen the worksheet after any edits."):
                    return invoke(cfg, "refine", "--apply", "--workstream=" + row["scope"][0],
                                  "--worksheet=" + row["path"], selection=row["revision"])
            elif row["kind"] == "report":
                options = []
                aliases = {"n": "done", "no": "done"}
                if (not row.get("private") and not row.get("limited", True)
                        and (row["audience"] != "partner" or row.get("partner_reviewed"))):
                    options.append(("Review distribution destinations. Sending requires approval.", "send"))
                    aliases.update(y="send", yes="send")
                if row.get("companion"):
                    options.append(("Open companion JSON", "json"))
                if row.get("repeat"):
                    options.append(("Prepare a fresh update with these choices", "fresh"))
                if options:
                    action = choose("Saved copy. Nothing sent.", options, shortcuts=aliases)
                    if action == "send":
                        return invoke(cfg, "saved", "send", number, *pinned, selection=row)
                    if action == "json":
                        paired = [r for r in rows if r.get("companion")]
                        index = paired.index(row)
                        copy = saved.selections(paired, True)[index]
                        if rows != invoke(cfg, "saved", "drafts", *flags):
                            sys.exit("Draft list changed. Select the file again.")
                        return invoke(cfg, "saved", "open", str(index + 1), *flags, "--companion",
                                      "--revision=" + copy["selection"], selection=copy)
                    if action == "fresh":
                        if rows != invoke(cfg, "saved", "drafts", *flags):
                            sys.exit("Draft list changed. Select the file again.")
                        return _fresh_report(cfg, row)
            print("Draft retained. Nothing sent.")
            return
        except Back as stop:
            if stop.args != ("back",):
                raise


def review_action(cfg, scope, route=None, listed=None, outstanding=False):
    from commands import saved
    select = ["--from-list=" + route] if route else []
    rows, pins = invoke(cfg, "saved", "actions", *scope, *select)
    if outstanding:
        rows = [r for r in rows if r["choice"] == "outstanding"]
    if listed is not None:
        ordered = {(r["n"], r["key"], r["source"]): i for i, r in enumerate(listed)}
        rows = [r for r in rows if (r["n"], r["key"], r["source"]) in ordered]
        if len(rows) != len(ordered):
            sys.exit("Actions changed. Review the list again.")
        rows.sort(key=lambda r: ordered[r["n"], r["key"], r["source"]])
    if not rows:
        print("No matching saved actions.")
        return
    labels = []
    for row in rows:
        label = saved.action_label(row)
        if route == "triage":
            label += " | " + _safe(row["tags"] + " | " + row["description"])
        labels.append((label, row))
    while True:
        direct = listed is not None and route == "triage"
        if direct:
            item = choose("Choose an issue to open and review. [P] for personal choices. [Enter] keeps all choices.",
                          labels, shortcuts={"p": "personal"})
            direct = item != "personal"
        if not direct:
            item = choose("Review an action. [Enter] keeps all choices.", labels)
        try:
            return _respond(cfg, scope, item, pins, direct)
        except Back as stop:
            if stop.args != ("back",):
                raise


def _respond(cfg, scope, item, pins, direct):
    from commands import saved
    for name, pin in pins.items():
        resources.check(saved.action_paths(cfg)[name], pin)
    number, route = str(item["n"]), item["route"]
    print(_safe(item["description"]))
    if direct and not item.get("preview"):
        return
    options = [("Remind me later", "later"), ("Mark handled", "handled"),
               ("Dismiss until facts change", "dismiss"), ("Leave outstanding", "outstanding"),
               ("Create a linked commitment", "commitment")]
    if item["available"]:
        options.insert(0, ("Open issue and review a change", "take"))
    decision = "take" if direct and item["available"] else choose("What would you like to do?", options)
    if decision == "take":
        work = ["--workstream=" + ",".join(item["members"])]
        invoke(cfg, "show", *work, "--refresh", "--", item["key"], sequence="start")
        if route == "triage":
            return invoke(cfg, "triage", "--apply", number, *work, selection=pins[route], sequence="next")
        return invoke(cfg, "do", number, *work, selection=pins[route], sequence="next")
    if decision == "commitment":
        return invoke(cfg, "note", "--follow-up", "--workstream=" + item["members"][0],
                      "--linked-issue=" + item["key"])
    later = ["--until=" + _ask("Reminder date YYYY-MM-DD")] if decision == "later" else []
    if consent("Save this personal choice? It leaves Jira unchanged."):
        return invoke(cfg, "saved", "actions", number, *scope, "--from-list=" + route,
                      "--decision=" + decision, *later, selection={route: pins[route]})


def _validate(args, key):
    for value, permitted in [
            (args.workstream or args.product, SCOPED | {"note", "commitment", "action", "saved", "drafts", "notes", "commitments"}),
            (args.due or args.review, {"commitment", "note"}),
            (args.lexical, {"risks", "investigate"}),
            (args.project, {"investigate", "risks", "assess", "coverage"}), (args.audience, {"report", "meeting", "saved", "drafts"}),
            (args.kind or args.companion, {"saved", "drafts"}),
            (args.format, {"report"}), (args.meeting, {"meeting"}), (args.save, {"meeting", "investigate"}),
            (args.issue, {"issue"}), (args.period or args.since or args.sprint, WINDOWED),
            (args.days is not None, {"scrum", "assignments"})]:
        if value and key not in permitted:
            sys.exit("The supplied selection does not apply to this task. Check pm task -h.")
    if sum(v is not None for v in (args.days, args.since, args.sprint, args.period)) > 1:
        sys.exit("Choose only one period.")
    if args.period and (args.period == "snapshot") != (key == "assignments"):
        sys.exit("Snapshot is for assignments. Comparison is for changes, meetings, and reports.")
    if args.days is not None and args.days < 1:
        sys.exit("Choose at least one day.")
    if (args.out or args.refresh or args.cached) and key not in (SCOPED - {"investigate", "risks"}) | {"assess", "coverage"}:
        sys.exit("This task has no output directory or operational fetch cache. Check pm task -h.")
    if args.project and (args.workstream or args.product):
        sys.exit("Choose one project or a configured product or workstream.")
    if args.cached and args.refresh:
        sys.exit("Choose one read policy.")


def run(explicit, args):
    from copy import copy
    search = {}
    while True:
        try:
            # Re-read the profile and discard unfinished arguments on Back.
            return _run(explicit, copy(args), search)
        except Back as stop:
            if stop.args != ("back",) or (args.intent and not search):
                raise


def _run(explicit, args, search):
    interactive = credentials.private()
    from commands import preferences
    cfg = preferences.profile(explicit)
    override = args.view or args.perspective
    role = working.resolve(cfg, override)
    connected = preferences.has_project(cfg)
    if interactive and not args.intent:
        if not cfg.get("perspective") and not override and not role.active:
            print("General shows tasks for several roles. Choose a role in settings to put your work first.")
        elif not role.cover or override:
            print("Your role is " + working.NAMES[role.effective] + ".")
    if interactive and role.cover and not override:
        print(role.reminder(cfg))
    key = " ".join(args.intent).casefold().replace("-", " ")
    key = ALIASES.get(key, key)
    if search:
        prior = search.copy()
        search.clear()
        try:
            key = find(**prior, search=search)
        except Back as stop:
            if args.intent or not stop.args:
                raise
    if not key:
        if not interactive:
            sys.exit("Open pm task in a terminal to choose, or give a task. See pm help tasks.")
        key = _selection(role.effective, connected, cfg["workstreams"], search)
    if key == "find":
        if not interactive:
            sys.exit("Open pm task find in a terminal or use pm help tasks.")
        key = find(search=search)
    if key == "exit":
        return
    if key not in TASKS and key not in ("settings", "help"):
        sys.exit("Unknown task. Use pm help tasks for the supported choices.")
    _validate(args, key)
    if key == "help":
        return guidance(cfg) if interactive else invoke(cfg, "help")
    if key == "settings":
        if not interactive:
            sys.exit("Open settings in a private terminal.")
        return preferences.settings(cfg)
    if key == "summary":
        print("Saved overview. No service checks or comparison changes.")
        return invoke(cfg, "overview")
    if key == "software":
        if not interactive:
            sys.exit("Open software updates in a terminal or use pm update --dry-run.")
        import pm_install
        branch = pm_install.choose_branch()
        target = ["--release"] if branch is None else ["--main"] if branch == "main" else ["--branch=" + branch]
        invoke(cfg, "update", *target, "--dry-run")
        if consent("Continue to review the software update? Settings migration follows replacement."):
            return invoke(cfg, "update", *target)
        return
    if key == "setup":
        if not interactive:
            sys.exit("Use an interactive terminal for guided setup. See pm setup -h.")
        return invoke(cfg, "setup", "--guided")
    if key == "role":
        return invoke(cfg, "role")
    if not connected and key not in ("note", "commitment", "notes", "commitments", "saved", "drafts"):
        if not interactive:
            sys.exit("Connect a project first. Choose setup from pm task.")
        print("This task needs Jira. Connect the project to continue.")
        invoke(cfg, "setup", "--guided", "--connect-only")
        cfg = preferences.profile(explicit)
        if not preferences.has_project(cfg):
            return
    if key in ("saved", "notes", "commitments", "drafts", "signin", "investigate", "refresh",
               "schedule", "action", "model", "repair") and not interactive:
        sys.exit("Use a private interactive terminal for this task.")
    if key in ("saved", "drafts"):
        if args.audience:
            args.audience = _audience(cfg, args.audience)
        filters = _flags(args, ("workstream", "product", "kind", "audience"))
        if args.companion:
            filters.append("--companion")
        return intentions.resume(cfg, filters) if key == "saved" else drafts(cfg, filters)
    if key in ("notes", "commitments"):
        return notes(cfg, key == "commitments", _flags(args, ("workstream", "product")))
    if key == "schedule":
        return maintenance.action(cfg, "timer", [], {})
    if key == "signin":
        return invoke(cfg, "signin")
    if key == "repair":
        return invoke(cfg, "doctor", "--guided")
    if key in ("note", "commitment"):
        return invoke(cfg, "note", *(["--follow-up"] if key == "commitment" else []),
                      *_flags(args, ("workstream", "product", "review", "due")))
    if key == "model":
        return invoke(cfg, "setup", "--change", "model")
    if not cfg["workstreams"] and key in SCOPED - {"assignments", "issue", "investigate", "risks"}:
        if not interactive:
            sys.exit("This task needs a workstream. Choose setup to add one, or assess the project first.")
        print("Add a workstream to choose which issues belong in this task.")
        invoke(cfg, "setup", "--change", "workstream")
        cfg = preferences.profile(explicit)
        if not cfg["workstreams"]:
            return
    # The selected command checks any further credentials it actually needs.
    from core import config
    draft = key in ("overview", "report", "meeting", "refinement") and interactive and not args.facts
    cfg = credentials.load(cfg["_config_path"], expected=cfg["_revision"], resume_read=True,
                           services=config.SignIns(inspect=("model",) if draft else ()))
    if key == "refresh":
        return maintenance.finish_check(intentions.refresh(cfg))
    if key == "action":
        return review_action(cfg, _flags(args, ("workstream", "product")))
    if key == "status":
        return invoke(cfg, "knowledge", "status")
    if key in ("assess", "coverage"):
        projects = knowledge_sources.projects(cfg)
        if args.project and args.project.upper() not in projects:
            sys.exit("Choose a configured project. Check the selected profile.")
        if args.project:
            args.project = args.project.upper()
        if interactive and len(projects) > 1 and not args.project:
            args.project = choose("Check an entire Jira space", [(p, p) for p in projects])
    if key == "report":
        print("You’ll get a draft on this computer. Nothing will be sent.")
    if key == "overview":
        print("This creates a Product management report. It uses the same comparison as a Product management update.")
    _selections(cfg, args, key, interactive)
    return _execute(cfg, args, key, interactive)


def _selections(cfg, args, key, interactive):
    """Back restores the arguments from just before the preceding question."""
    if key in ("report", "meeting") and not interactive and not args.audience:
        sys.exit("Choose an audience in a terminal or supply --audience.")
    if args.audience:
        args.audience = _audience(cfg, args.audience)
    steps = []
    if key in SCOPED and not (args.project or args.product or args.workstream):
        if interactive and (len(cfg["workstreams"]) > 1 or
                            (not cfg["workstreams"] and key in ("investigate", "risks")
                             and len(knowledge_sources.projects(cfg)) > 1)):
            steps.append("work")
        else:
            _scope(cfg, args, interactive, key)
    if key == "report" and not args.audience:
        steps.append("audience")
    if key == "meeting" and interactive and not args.meeting:
        steps.append("meeting")
    if key in WINDOWED and interactive and not (args.since or args.days or args.sprint or args.period):
        steps.append("period")
    if key == "meeting" and not args.audience:
        steps.append("audience")
    if key == "report" and interactive and not args.format:
        steps.append("format")
    if "meeting" in steps:
        steps.extend(["question", "notes"])
        if not args.save:
            steps.append("save")
    if key == "investigate":
        steps.append("question")
        if not args.save:
            steps.append("save")

    previous = []
    while len(previous) < len(steps):
        step = steps[len(previous)]
        snapshot = vars(args).copy()
        try:
            if step == "work":
                _scope(cfg, args, interactive, key)
            elif step == "meeting":
                print("The meeting name appears in the audience brief and file name. Use a shareable name.")
                args.meeting = _ask("Meeting name")
                args.prepare_privately = True
            elif step == "period":
                if key in ("meeting", "report", "overview"):
                    print("The first comparison establishes a baseline. A date or Sprint leaves that baseline unchanged.")
                _period(cfg, args, key)
            elif step == "audience":
                args.audience = _audience(cfg, None)
            elif step == "question":
                if key == "meeting":
                    print("Private preparation stays on screen. The audience draft excludes private notes.")
                    args.question = _ask("Private question for the brief ([Enter] skips)", True)
                else:
                    args.question = _ask("What decision or evidence do you need to check?")
            elif step == "notes":
                flags = _flags(args, ("workstream", "product", "since", "sprint", "days"))
                notes = invoke(cfg, "saved", "notes", "--for=" + args.meeting, *flags)
                if not notes:
                    if "save" not in steps:
                        return
                    args.save = _save_name(cfg, args, "meeting")
                    return
                args.selected_notes = _meeting_notes(notes)
            elif step == "save":
                args.save = _save_name(cfg, args, "meeting" if key == "meeting" else "question")
            elif step == "format":
                if args.audience == "pm":
                    print("Product management JSON can include names and additional source detail.")
                args.format = choose("Local output", [("Editable Markdown draft", "markdown"),
                                     ("Markdown and companion JSON for import", "both")], default="markdown")
            previous.append(snapshot)
        except Back as stop:
            if stop.args != ("back",) or not previous:
                raise
            vars(args).clear()
            vars(args).update(previous.pop())
    if key == "report" and args.audience == "pm" and args.format == "both" and "format" not in steps:
        print("Product management JSON can include names and additional source detail.")


def _flags(args, fields):
    return ["--" + name + "=" + str(getattr(args, name)) for name in fields if getattr(args, name) is not None]


def _execute(cfg, args, key, interactive):
    scope = _flags(args, ("workstream", "product", "project"))
    window = _flags(args, ("since", "sprint", "days"))
    common = _flags(args, ("out",)) + ["--" + f for f in ("plain", "cached", "refresh") if getattr(args, f)]
    flags = scope + window + common
    if key in ("risks", "investigate"):
        literal = args.lexical or args.facts or (cfg.get("knowledge") or {}).get("allow_embeddings") is not True
        if not literal:
            print("Your approved local AI can help find matches. Evidence checks follow fixed rules.")

        if literal:
            scope.append("--lexical")
    if key == "risks":
        print("Indexed leads only. Confirm status with the risk owner and current register.")
        return invoke(cfg, "knowledge", *scope, "ask", "outstanding risks")
    if key == "investigate":
        question, saved = args.question, args.save
        print("Checking verified local information. Choose Refresh sources for a new check.")
        return invoke(cfg, "knowledge", *scope, *(["--save=" + saved] if saved else []),
                      "--", "ask", question)
    if key in ("overview", "report", "meeting", "refinement"):
        from core import model
        ai = cfg.get("model") or {}
        drafting = (interactive and not args.facts and ai.get("enabled") is not False and ai.get("name")
                    and ai.get("endpoint") and model._loopback(ai["endpoint"]))
        if drafting and "model" in cfg.get("_unavailable", {}):
            print("Local AI sign-in unavailable. Using facts only. Choose Manage sign-ins to restore it.")
            drafting = False
        if not drafting:
            flags.append("--facts")
    if key in ("overview", "report", "meeting"):
        level = "pm" if key == "overview" else args.audience
        streams = _selected(cfg, args)
        print("Scope: " + _safe(", ".join(w["abbrev"] for w in streams)) +
              " | Period: " + _safe(args.since or args.sprint or "since last comparison or first look"))
        print(("Local AI draft for " if drafting else "Local factual draft for ") + AUDIENCES[level] + ". " +
              ("Comparison unchanged." if window else "A complete run updates comparison history for this selection."))
        if key == "meeting":
            if not interactive and not args.meeting:
                sys.exit("Choose a meeting name in a terminal or use --for.")
            name = args.meeting or _ask("Meeting name")
            if getattr(args, "prepare_privately", False):
                if args.question:
                    flags.append("--topic=" + args.question)
                flags.extend("--note=" + str(n) for n in getattr(args, "selected_notes", []))
            else:
                print("Private preparation stays on screen. The audience draft excludes private notes.")
            if args.save:
                flags.append("--save-private=" + args.save)
            return invoke(cfg, "brief", "--documents", "--for=" + name, "--audience=" + level, *flags)
        if args.format == "both":
            flags.append("--json")
        result = invoke(cfg, "report", "--audience=" + level, *flags)
        view = working.resolve(cfg, args.view or args.perspective).effective
        number = primary_tasks(view, True, True).index("saved") + 1
        print(f"Draft retained locally. Choose Return to saved work ({number}) to review it or approve distribution.")
        return result
    if key in ("assignments", "issue"):
        issue = args.issue
        if not issue:
            if key == "issue" and not interactive:
                sys.exit("Supply --issue or choose from your assignments in a terminal.")
            if key == "issue" and choose("Find an issue", [("My assignments", "mine"), ("Enter a key", "key")],
                                         default="mine") == "key":
                from core import citations
                from commands import show
                while True:
                    issue = _ask("Jira key").upper()
                    if not citations.is_issue_key(issue):
                        print("Use a project key and number such as APP-17.")
                    elif issue.rsplit("-", 1)[0] not in knowledge_sources.projects(cfg):
                        print("Choose an issue in a configured project. Try again or [Q] to cancel.")
                    else:
                        try:
                            return invoke(cfg, "show", *scope, *common, "--", issue)
                        except show.IssueUnavailable as error:
                            print(str(error), "Try another key or [Q] to cancel.")
            else:
                rows = invoke(cfg, "me", *flags)
                if key == "assignments" or not rows:
                    return
                from core import locations
                issue = choose("Inspect an assignment", [
                    (locations.link(r["key"], r.get("url"), True) + " " + r["summary"], r["key"]) for r in rows])
        if issue.upper().rsplit("-", 1)[0] not in knowledge_sources.projects(cfg):
            sys.exit("Choose an issue in a configured project. No issue retrieved.")
        return invoke(cfg, "show", *scope, *common, "--", issue)
    operations = {"day": ["today"], "assess": ["assess"], "coverage": ["coverage"],
                  "planning": ["ready", "--plan"], "refinement": ["refine"],
                  "triage": ["triage"], "changes": ["changes"], "scrum": ["daily", "--print"]}
    operation = operations[key]
    if key == "changes":
        print("Observed changes only. " + ("Comparison unchanged." if window else
              "A complete run saves a new comparison for this scope."))
    result = invoke(cfg, *operation, *flags)
    if key in ("triage", "day") and interactive and result:
        return review_action(cfg, scope, "today" if key == "day" else "triage", result)
    return result
