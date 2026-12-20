"""A single, explicit choice of professional outcome. Use the same command handlers."""
import os
from pathlib import Path
from types import SimpleNamespace
import re
import sys

from commands import credentials, inbox, intentions, maintenance, setup
from commands.knowledge import _safe
from commands.maintenance import Back, choose, consent, invoke
from core import (artifacts, config, knowledge_sources, migrations, next_steps, paths,
                  private_context, report_profiles, resources, working)


TASKS = {
    "day": "Review my day and outstanding commitments",
    "planning": "Prepare for Sprint Planning",
    "refinement": "Prepare for refinement and draft improvements",
    "meeting": "Prepare a private meeting brief",
    "report": "Prepare an update for an audience",
    "note": "Capture a thought",
    "saved": "Return to saved work, notes, or drafts",
    "role": "Try, change, or schedule a working role",
    "assignments": "Review my assignments and blockers",
    "issue": "Inspect an issue from my work or by key",
    "scrum": "Prepare for Daily Scrum",
    "investigate": "Investigate a decision or question",
    "changes": "Catch up on changes",
    "triage": "Triage issues and review an action",
    "commitments": "Review outstanding follow-ups",
    "notes": "Find a note or change its reminder",
    "drafts": "Review a draft, apply edits, or distribute an update",
    "assess": "Assess a project and find unclaimed work",
    "overview": "Review product delivery and risks",
    "risks": "Find outstanding risks in approved evidence",
    "coverage": "Check project coverage and overlap",
    "setup": "Connect a project or change scope and sources",
    "repair": "Repair access or recover interrupted checks",
    "refresh": "Refresh sources or verify current information",
    "status": "Check source freshness and omissions",
    "signin": "Restore a sign-in",
    "model": "Configure optional local AI",
    "schedule": "Review or schedule source checks",
    "commitment": "Capture a commitment or follow-up",
    "software": "Update pm-tools software",
    "action": "Review a saved daily action",
}
FIRST = {
    "pm": "day planning meeting report triage overview",
    "analyst": "refinement drafts investigate planning meeting report",
    "scrum-master": "scrum planning triage changes day meeting",
    "developer": "assignments issue scrum changes triage note",
    "service-designer": "investigate meeting changes report note saved",
    "mixed": "day assignments note investigate meeting report",
}
ALIASES = {"follow up": "commitment", "update software": "software", "sprint planning": "planning", "daily scrum": "scrum", "daily": "scrum",
           "refine": "refinement", "draft": "drafts", "update": "report",
           "meetings": "meeting", "resume": "saved",
           "today": "day", "catch up": "changes", "me": "assignments", "show": "issue",
           "roles": "role", "investigation": "investigate", "connect": "setup"}
AUDIENCES = {"pm": "Product management", "work": "Team", "analyst": "Business analyst",
             "developer": "Developer", "service-designer": "Service designer",
             "leadership": "Leadership", "partner": "Partner"}
SCOPED = {"day", "planning", "refinement", "meeting", "report", "assignments", "issue",
          "scrum", "investigate", "risks", "changes", "triage", "overview"}
WINDOWED = {"assignments", "changes", "report", "meeting"}


def help_page(topic, prefix):
    key = ALIASES.get(topic, topic)
    if key == "tasks":
        return ("Open " + (prefix or "pm") + " task to choose by name or number.\n"
                "Topic help: pm help planning | pm help refinement | pm help meeting\n"
                + "\n".join(f"{key:<14} {label}" for key, label in TASKS.items()) + "\n")
    effect = {"planning": "Group candidates by verified Epic, explain readiness, and check delivery history.",
              "refinement": "Save a factual worksheet. Changing working roles keeps edits. Review before a Jira write.",
              "meeting": "Check Sprint dates and save private preparation. Reopen from Saved work with the same Sprint ID."}
    return f"{TASKS[key]}\n{effect[key]}\n" + (f"{prefix} task {key}\n" if prefix else "Keep this profile and open task.\n")


def _ask(label, optional=False):
    while True:
        answer = setup._ask(label + " (q cancels) ")
        if answer.casefold() == "q":
            raise Back
        if answer or optional:
            return answer
        print("Enter a value or q to leave.")


def _selection(view, configured, grouped):
    first = FIRST[view].split()
    if not configured:
        first = ["setup"]
    elif not grouped:
        first = ["assess", "assignments", "note", "setup", "investigate", "saved"]
    if configured and not grouped:
        first.append("commitment")
    first = list(dict.fromkeys(first + ["role", "saved"]))
    options = [(TASKS[k], k) for k in first] + [("Find another task", "more")]
    if not configured:
        print("Connect a project first. You can read a received report without installing or connecting.")
        return choose("Get started", [options[0]])
    print("Choose by number or name. Enter leaves without starting another task.")
    key = choose("What would you like to accomplish?", options, page_size=9, shortcuts=TASKS)
    if key == "more":
        key = choose("Find a task. Type /word to filter.", [(v, k) for k, v in TASKS.items() if k not in first
                      and (grouped or k not in (SCOPED - {"issue", "risks"}) | {"coverage", "action"})])
    return key


def _scope(cfg, args, interactive, key):
    if args.project or args.product or args.workstream:
        return
    rows = [((w.get("name") or "Workstream") + " (" + w["abbrev"] + ")", "workstream=" + w["abbrev"])
            for w in cfg["workstreams"]]
    rows += [((p.get("name") or "Product") + " (" + p["abbrev"] + ")", "product=" + p["abbrev"])
             for p in cfg.get("products", [])
             if any(w.get("product") == p["abbrev"] for w in cfg["workstreams"])]
    if interactive and not rows and key in ("investigate", "risks"):
        projects = knowledge_sources.projects(cfg)
        if len(projects) > 1:
            args.project = choose("Which project?", [(p, p) for p in projects])
    if len(cfg["workstreams"]) > 1 and interactive:
        default = ("All configured projects including unclaimed work" if key in ("assignments", "issue")
                   else "All approved evidence" if key in ("investigate", "risks") else "All configured workstreams")
        selected = choose("Which scope? Enter includes " + default.lower() + ".",
                          rows + [(default, "all")], default="all")
        if selected != "all":
            field, value = selected.split("=", 1)
            setattr(args, field, value)


def _audience(cfg, requested):
    if requested:
        for key, name in AUDIENCES.items():
            if working.normalize(requested) in (key, working.normalize(name)):
                return key
        sys.exit("Unknown audience. Choose " + ", ".join(AUDIENCES.values()) + ".")
    return choose("Who will read this?", [(v, k) for k, v in AUDIENCES.items()],
                  default=report_profiles.resolve(cfg, None))


def _selected(cfg, args):
    from core.products import filter_by_product
    rows = config.filter_workstreams(cfg, args.workstream)
    return filter_by_product(cfg, rows, args.product) if args.product else rows


def _sprint(cfg, args):
    from core import sources, workstreams, progress, window
    streams = _selected(cfg, args)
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
    options = [(f"{s['name']} | {s['start']} to {s['end']} | ID {s['id']} | {window.currency(s)}",
                "id:" + str(s["id"])) for s in rows]
    if len(rows) == 1 and window.calendar_state(rows[0]) == "current":
        print(_safe(options[0][0]))
        return options[0][1]
    return choose("Which Jira Sprint? Check the dates.", options + [("Another period", "other")],
                  default="other")


def _period(cfg, args, key):
    if args.since or args.sprint or args.days or args.period:
        return
    options = [("Review open Sprints and dates", "sprint"), ("From a calendar date", "date")]
    default = "snapshot" if key == "assignments" else "comparison"
    options.insert(0, ("Open now" if default == "snapshot" else "Since last comparison or first look", default))
    while True:
        selection = choose("Which period?", options, default=default)
        if selection != "sprint":
            break
        args.sprint = _sprint(cfg, args)
        if args.sprint == "other":
            args.sprint = None
        if args.sprint:
            return
    if selection == "date":
        while True:
            try:
                args.since = str(working.date(_ask("Start date YYYY-MM-DD")))
                break
            except ValueError:
                print("Enter a valid calendar date.")


def _save_name(cfg, args, label):
    if args.save:
        return args.save
    while True:
        value = _ask("Save this " + label + " privately? [y, optional name, Enter skips]", True)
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


def notes(cfg, commitments=False):
    rows = [n for n in reversed(inbox._load(cfg)["notes"]) if not n.get("dropped")
            and (not commitments or n.get("follow_up"))]
    if not rows:
        print("No matching saved notes in this inbox.")
        return
    note = choose("Private inbox", [(f"#{n['n']} {n['text'][:72]}", n) for n in rows])
    print(_safe(note["text"]))
    clear = note.get("follow_up")
    if consent("Clear the reminder and keep this note?" if clear else "Make this a follow-up?"):
        resources.check(cfg["_config_path"], cfg["_revision"])
        return inbox._edit(cfg, SimpleNamespace(action="edit", expected_note=note, target=note["n"], follow_up=not clear))
    print("Note retained. No reminder changed.")


def drafts(cfg):
    from commands import publish
    rows = artifacts.catalogue(cfg, {"worksheet", "report", "brief"})
    if not rows:
        print("No saved drafts for this profile. Prepare an update, meeting, or refinement first.")
        return
    def label(row):
        return " | ".join(filter(None, [row["saved"][:19], row["kind"], row.get("meeting"), row["audience"],
                                         ", ".join(row["scope"]), row["period"], Path(row["path"]).name]))
    row = choose("Choose a private draft", [(label(row), row) for row in rows])
    path = Path(row["path"])
    revision = resources.revision(path)
    if path.is_symlink() or (revision != row["revision"] and row["kind"] != "worksheet"):
        sys.exit("Draft changed. Review the file privately and prepare a fresh draft before distributing.")
    print("Saved file at " + _safe(path))
    text = path.read_text(encoding="utf-8")
    resources.check(path, revision)
    print("Saved copy only. Check current sources and disclosure permission before sharing.")
    for line in text.splitlines():
        print(_safe(line))
    if row["kind"] == "worksheet":
        if consent("Review Jira changes? Edit and save the displayed file first."):
            return invoke(cfg, "refine", "--apply", "--workstream=" + row["scope"][0], "--worksheet=" + str(path))
    elif row["kind"] == "report" and consent("Review distribution destinations? No send until approval."):
        resources.check(path, revision)
        verified = config.load_config(cfg["_config_path"])
        resources.check(cfg["_config_path"], cfg["_revision"])
        if artifacts.scope_identity(verified, row["scope"]) != row["scope_id"]:
            sys.exit("Profile changed. Review again.")
        return publish.publish_file(verified, SimpleNamespace(yes=False, dry_run=False), str(path),
                                    prepared=text, labels=["pm-report", "pm-audience-" + row["audience"]])
    print("Draft retained. Nothing sent.")


def _validate(args, key):
    for value, permitted in [
            (args.workstream or args.product, SCOPED | {"note", "commitment"}),
            (args.due or args.review, {"commitment", "note"}),
            (args.lexical, {"risks", "investigate"}),
            (args.project, {"investigate", "risks", "assess"}), (args.audience, {"report", "meeting"}),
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
    import pm
    interactive = credentials.private()
    pin = explicit if explicit is not None else os.environ.get("PM_CONFIG")
    if pin is None and not any(p.exists() for p in (Path("config.yaml"), Path(paths.config_file()).expanduser())):
        cfg = None
    else:
        path = pm.resolve_config_path(explicit)
        raw = Path(path).read_bytes()
        cfg = None if migrations.is_starter(raw) else config.parse_config(raw, path, local=True)
    override = args.view or args.perspective
    role = working.resolve(cfg or {}, override)
    context = ("Jira " + ", ".join(knowledge_sources.projects(cfg)) if cfg else "First visit")
    print(working.NAMES[role.effective] + " | " + _safe(context))
    if interactive and role.cover and not override:
        print(role.reminder(cfg))
    key = " ".join(args.intent).casefold().replace("-", " ")
    key = ALIASES.get(key, key)
    if not key:
        if not interactive:
            sys.exit("Open pm task in a terminal to choose, or give a task. See pm help tasks.")
        key = _selection(role.effective, cfg is not None, cfg and cfg["workstreams"])
    if key not in TASKS:
        sys.exit("Unknown task. Use pm help tasks for the supported choices.")
    _validate(args, key)
    if key == "software":
        selection = cfg["_config_path"] if cfg else pin
        return pm._main((["--config", selection] if selection else []) + ["update"])
    if key == "setup":
        if not interactive:
            sys.exit("Use an interactive terminal for guided setup. See pm setup -h.")
        selection = cfg["_config_path"] if cfg else pin
        return pm._main((["--config", selection] if selection else []) + ["setup", "--guided"])
    if not cfg:
        sys.exit("Connect a project first. Choose setup from pm task.")
    if key == "role":
        return invoke(cfg, "role")
    if key in ("saved", "notes", "commitments", "drafts", "signin", "investigate", "refresh",
               "schedule", "action", "model", "repair") and not interactive:
        sys.exit("Use a private interactive terminal for this task.")
    if key == "saved":
        return intentions.resume(cfg)
    if key in ("notes", "commitments"):
        return notes(cfg, key == "commitments")
    if key == "drafts":
        return drafts(cfg)
    if key == "signin":
        return credentials.run(cfg["_config_path"], cfg["_revision"])
    if key == "repair":
        return invoke(cfg, "doctor", "--guided")
    if key in ("note", "commitment"):
        return invoke(cfg, "note", *(["--follow-up"] if key == "commitment" else []),
                      *_flags(args, ("workstream", "product", "review", "due")))
    if key == "model":
        from commands import guided
        path = Path(cfg["_config_path"])
        return guided._refine(SimpleNamespace(yes=False, project_url=None), path, path.read_bytes(), kind="model")
    if not cfg["workstreams"] and key in SCOPED - {"assignments", "issue", "investigate", "risks"}:
        sys.exit("This task needs a workstream. Choose setup to add one, or assess the project first.")
    cfg = credentials.load(cfg["_config_path"], expected=cfg["_revision"], resume_read=True)
    if key == "refresh":
        return intentions.refresh(cfg)
    if key == "schedule":
        return maintenance.action(cfg, "timer", [], {})
    if key == "action":
        from commands import today
        from core import progress
        path = today.settings(cfg)["state_file"]
        revision = resources.revision(path)
        saved = today.load_actions(path) or {}
        with progress.running():
            today.daily_scope(cfg, args, saved)
            if today.daily_actor(cfg) != saved["actor"]:
                sys.exit("Cannot verify the original Jira account. Check access and review your day.")
        rows = saved["actions"]
        item = choose("Saved daily actions", [(r["key"] + " " + r["summary"], r) for r in rows])
        with progress.running():
            return today.run_do(cfg, SimpleNamespace(number=item["n"]), expected=revision)
    if key == "status":
        return invoke(cfg, "knowledge", "status")
    if key == "assess":
        projects = knowledge_sources.projects(cfg)
        if args.project and args.project.upper() not in projects:
            sys.exit("Choose a configured project. Check the selected profile.")
        if args.project:
            args.project = args.project.upper()
        if interactive and len(projects) > 1 and not args.project:
            args.project = choose("Assess an entire project", [(p, p) for p in projects])
    if key in SCOPED:
        _scope(cfg, args, interactive, key)
    if key in WINDOWED and interactive:
        _period(cfg, args, key)
    if key in ("report", "meeting"):
        if not interactive and not args.audience:
            sys.exit("Choose an audience in a terminal or supply --audience.")
        args.audience = _audience(cfg, args.audience)
        if key == "report" and interactive and not args.format and not args.out:
            args.format = choose("Local output", [("Markdown draft", "markdown"),
                                 ("Markdown and companion JSON", "both")], default="markdown")
    return _execute(cfg, args, key, interactive)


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
            print("Hybrid search sends the question to the approved embedding model. "
                  "Use --lexical for words only. Conclusions use deterministic rules.")
            if interactive:
                literal = choose("Search method", [("Configured hybrid with lexical fallback", False),
                                                    ("Words only", True)], default=False)
        if literal:
            scope.append("--lexical")
    if key == "risks":
        print("Indexed leads only. Confirm status with the risk owner and current register.")
        return invoke(cfg, "knowledge", *scope, "ask", "outstanding risks")
    if key == "investigate":
        question = _ask("What decision or evidence do you need to check?")
        saved = _save_name(cfg, args, "question")
        print("Checking approved indexed evidence only. Use Refresh for a new source check.")
        return invoke(cfg, "knowledge", *scope, *(["--save=" + saved] if saved else []),
                      "--", "ask", question)
    if key in ("overview", "report", "meeting"):
        level = "pm" if key == "overview" else args.audience
        streams = _selected(cfg, args)
        print("Scope: " + _safe(", ".join(w["abbrev"] for w in streams)) +
              " | Period: " + _safe(args.since or args.sprint or "since last comparison or first look"))
        print("Local factual draft for " + AUDIENCES[level] + ". " +
              ("Comparison unchanged." if window else "A complete run updates comparison history for this selection."))
        if key == "meeting":
            if not interactive and not args.meeting:
                sys.exit("Choose a meeting name in a terminal or use --for.")
            name = args.meeting or _ask("Meeting name")
            print("Private preparation stays on screen. The audience draft excludes private notes.")
            if interactive and not args.meeting:
                topic = _ask("Private question for the brief [Enter skips]", True)
                if topic:
                    flags.append("--topic=" + topic)
                from commands import awareness
                notes = awareness.notes(dict(cfg, _workstreams=_selected(cfg, args)), args, include_global=True)
                if notes:
                    selected = choose("Include a private note or commitment?", [("Skip", "skip")] +
                                      [(("Follow-up | " if n.get("follow_up") else "") + n["text"][:68],
                                        str(n["n"])) for n in notes], default="skip")
                    if selected != "skip":
                        flags.append("--note=" + selected)
                args.save = _save_name(cfg, args, "meeting")
            if args.save:
                flags.append("--save-private=" + args.save)
            return invoke(cfg, "brief", "--documents", "--for=" + name, "--audience=" + level, "--facts", *flags)
        if args.format == "both":
            flags.append("--json")
        result = invoke(cfg, "report", "--audience=" + level, "--facts", *flags)
        print("Draft retained locally. Choose Saved work to review it or approve distribution.")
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
                        print("Choose an issue in a configured project. Try again or q to cancel.")
                    else:
                        try:
                            return invoke(cfg, "show", *scope, *common, "--", issue)
                        except show.IssueUnavailable as error:
                            print(str(error), "Try another key or q to cancel.")
            else:
                rows = invoke(cfg, "me", *flags)
                if key == "assignments" or not rows:
                    return
                issue = choose("Inspect an assignment", [(r["key"] + " " + r["summary"], r["key"]) for r in rows])
        if issue.upper().rsplit("-", 1)[0] not in knowledge_sources.projects(cfg):
            sys.exit("Choose an issue in a configured project. No issue retrieved.")
        return invoke(cfg, "show", *scope, *common, "--", issue)
    operations = {"day": ["today"], "assess": ["assess"], "coverage": ["coverage"],
                  "planning": ["ready", "--plan"], "refinement": ["refine", "--facts"],
                  "triage": ["triage"], "changes": ["changes"], "scrum": ["daily", "--print"]}
    operation = operations[key]
    if key == "changes":
        print("Observed changes only. " + ("Comparison unchanged." if window else
              "A complete run saves a new comparison for this scope."))
    if key in ("triage", "day"):
        print("Preparing a new numbered list. Previous numbers for this list will expire.")
    result = invoke(cfg, *operation, *flags)
    if key == "triage" and interactive and result:
        item = choose("Review an action or leave the queue saved",
                      [(f"{a['key']} | saved #{a['n']} | {a['description']}", a) for a in result])
        return invoke(cfg, "triage", "--apply", str(item["n"]), *scope)
    if key in ("planning", "scrum", "refinement") and not args.out and not args.days:
        shortcut = next_steps.command(cfg, next_steps.scoped(args, " ".join(operation)))
        if shortcut:
            print("Next time, use this direct shortcut\n  " + shortcut)
        else:
            print("Return to this profile and folder. Choose the same task and scope in guided tasks.")
