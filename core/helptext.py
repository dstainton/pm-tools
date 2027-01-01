"""Short orientation and parser-backed help."""

import argparse

# Product judgement argparse cannot know. Syntax stays on the parser.
CATALOGUE = {
    "overview": {"summary": "Read a saved overview without contacting services.", "examples": ("pm overview",)},
    "preferences": {"summary": "Choose whether guided tasks show commands.",
                    "examples": ("pm preferences --learning on", "pm preferences --learning off")},
    "maintenance": {"summary": "Review checks, storage locations and reminders.",
                    "examples": ("pm maintenance settings", "pm maintenance status")},
    "saved": {"summary": "Return to private work or open an exact saved copy.",
              "examples": ("pm saved list", "pm saved actions", "pm saved drafts --kind planning",
                           "pm saved open 1 --kind planning")},
    "signin": {"summary": "Check or replace a sign-in privately.", "examples": ("pm signin",)},
    "sprints": {"summary": "Check current Sprint dates.", "examples": ("pm sprints",)},
    "task": {
        "summary": "Choose and complete one task, then return to the shell.",
        "examples": ("pm task", "pm task find", "pm task planning", "pm task meeting", "pm task refinement",
                     "pm task saved", "pm task settings", "pm task help"),
        "common": ("perspective", "workstream", "product", "audience", "since"),
        "related": ("role", "ready", "brief"),
    },
    "role": {
        "summary": "Set a usual role or cover a colleague. Audience and scope stay separate.",
        "examples": ("pm role", "pm role scrum master --once", "pm role analyst --ends 2027-01-15", "pm role back"),
        "common": ("once", "usual", "starts", "ends"),
        "related": ("task", "setup"),
    },
    "today": {
        "summary": "Check scope and freshness, follow-ups, sprint goals, and numbered work.",
        "examples": ("pm today", "pm today --guided", "pm today --all"),
        "related": ("do", "me", "daily"),
        "common": ("product", "workstream", "all"),
    },
    "do": {
        "summary": "Recheck a saved Today number. Personal reviews cannot send Jira comments.",
        "examples": ("pm do 2",),
        "related": ("today",),
        "common": ("yes", "dry_run"),
    },
    "note": {
        "summary": "Save a thought locally. Nothing is sent to Jira.",
        "examples": ("pm note", 'pm note "Check Juniper routing"'),
        "related": ("inbox",),
        "common": ("product", "workstream", "review", "due", "follow_up"),
    },
    "inbox": {
        "summary": "List notes, edit one, file it in Jira, or drop it.",
        "examples": ("pm inbox", "pm inbox --suggest", "pm inbox edit 1 --title \"Check Juniper routing\""),
        "related": ("note",),
        "common": ("find", "review", "due", "follow_up", "criteria"),
    },
    "show": {
        "summary": "One issue: status, assignee, dates, and the link.",
        "examples": ("pm show APP-17",),
        "related": ("today", "ready"),
        "common": (),
    },
    "triage": {
        "summary": "What needs a person: blocked, mentioned, or a new bug.",
        "examples": ("pm triage",),
        "related": ("today", "ready"),
        "common": ("workstream",),
    },
    "changes": {
        "summary": "What changed since you last caught up. Facts only.",
        "examples": ("pm changes", "pm changes --since 2026-11-01"),
        "related": ("today", "daily", "report"),
        "common": ("since", "sprint", "product", "workstream", "out"),
    },
    "daily": {
        "summary": "What moved since yesterday, and who has what.",
        "examples": ("pm daily",),
        "related": ("me", "today"),
        "common": ("workstream", "product", "days"),
    },
    "me": {
        "summary": "Your own open work, or what you finished in a window.",
        "examples": ("pm me", "pm me --sprint"),
        "related": ("today", "daily"),
        "common": ("sprint", "since", "days", "summary", "who"),
    },
    "lint": {
        "summary": "Check backlog quality. Assignment can change Jira.",
        "examples": ("pm lint --workstream RT",),
        "related": ("ready", "refine"),
        "common": ("workstream", "product", "json"),
    },
    "ready": {
        "summary": "Pass or fail against the team's working agreement.",
        "examples": ("pm ready", "pm ready --plan"),
        "related": ("refine", "lint", "report"),
        "common": ("workstream", "product", "plan", "result_json"),
    },
    "refine": {
        "summary": "Review readiness gaps, edit the worksheet, and verify before sending.",
        "examples": ("pm refine --workstream RT",),
        "related": ("ready", "review"),
        "common": ("workstream", "facts", "apply", "worksheet"),
    },
    "review": {
        "summary": "Review titles and criteria. Use pm refine for drafts.",
        "examples": ("pm review --workstream RT",),
        "related": ("refine", "ready"),
        "common": ("workstream", "apply"),
    },
    "assess": {
        "summary": "Assess open Jira issues across the whole project.",
        "examples": ("pm assess", "pm assess --project APS"),
        "related": ("coverage", "lint"),
        "common": ("project", "out", "refresh"),
    },
    "knowledge": {
        "summary": "Ask questions, reopen saved work or check approved evidence.",
        "examples": ("pm knowledge status", "pm knowledge status --details", "pm knowledge add-folder", "pm knowledge sync", "pm knowledge sync --continue",
                     "pm knowledge sync --issue APP-17", 'pm knowledge ask "What changed for APP-17?"',
                     'pm knowledge search "capacity"',
                     "pm knowledge show REFERENCE", "pm knowledge resume routing --inspect 1", 'pm knowledge ask "outstanding risks" --lexical', "pm knowledge resume"),
        "related": ("setup", "doctor", "assess"),
        "common": ("source", "details", "project", "product", "workstream", "limit", "save", "inspect", "as_of", "context", "assist", "hybrid", "lexical", "json"),
    },
    "discover": {
        "summary": "Review configured products and workstreams, without Jira requests.",
        "examples": ("pm discover", "pm discover --export"),
        "related": ("products", "workstreams", "assess"),
        "common": ("product", "workstream", "project", "export", "out"),
    },
    "coverage": {
        "summary": "Work that no workstream claims.",
        "examples": ("pm coverage",),
        "related": ("workstreams", "lint"),
        "common": ("workstream",),
    },
    "report": {
        "summary": "The report for your role. The header states the window.",
        "examples": ("pm report --facts --audience leadership", "pm report --facts --audience partner",
                     "pm report --facts --product JUN", "pm report", "pm report --sprint",
                     "pm report --since 2026-09-01",
                     "pm report --sources full"),
        "related": ("brief", "metrics", "me"),
        "common": ("product", "workstream", "sprint", "since", "audience",
                   "facts", "publish", "json", "sources", "result_json"),
    },
    "brief": {
        "summary": "What changed since you last met that group.",
        "examples": ('pm brief --for "Juniper review"',),
        "related": ("report",),
        "common": ("for_audience", "audience", "sprint", "since", "facts", "documents", "save_private", "reopen", "debrief"),
    },
    "metrics": {
        "summary": "Delivery facts. --sprint is the Sprint review.",
        "examples": ("pm metrics", "pm metrics --sprint"),
        "related": ("report", "ready"),
        "common": ("workstream", "product", "sprint", "weeks", "audience"),
    },
    "release-notes": {
        "summary": "What shipped since a date, or in a version.",
        "examples": ("pm release-notes --since 2026-08-01",),
        "related": ("report", "metrics"),
        "common": ("since", "version", "audience", "workstream"),
    },
    "publish": {
        "summary": "Send a reviewed file. Legacy Teams connectors are retired.",
        "examples": ("pm publish report.md",),
        "related": ("report", "brief"),
        "common": (),
    },
    "doctor": {
        "summary": "Check the settings, Jira, and the model. A warn or FAIL line names the command.",
        "examples": ("pm doctor", "pm doctor --guided", "pm doctor --discover-fields"),
        "related": ("setup",),
        "common": ("discover_fields",),
    },
    "setup": {
        "summary": "Connect Jira, choose issues for Today or review a saved setup.",
        "examples": ("pm setup --guided", "pm setup --perspective analyst", "pm setup --section model",
                     "pm setup --section confluence --workstream RT",
                     "pm setup --section registers"),
        "related": ("doctor", "init", "update"),
        "common": ("path", "save_view", "section", "review", "confluence_space", "confluence_root",
                   "workstream", "confluence_page", "register_name", "yes"),
    },
    "products": {
        "summary": "List products, or add and remove them.",
        "examples": ("pm products", "pm products add --name \"Juniper\" --abbrev JUN"),
        "related": ("workstreams",),
        "common": ("goal", "confluence_page", "name", "abbrev"),
    },
    "workstreams": {
        "summary": "List workstreams, check scope, or add and remove them.",
        "examples": ("pm workstreams", "pm workstreams check"),
        "related": ("products", "coverage"),
        "common": ("confluence_page", "components", "product"),
    },
    "schedule": {
        "summary": "List, add, or remove a weekday job.",
        "examples": ("pm schedule", "pm schedule add today --at 08:30", "pm schedule add knowledge --at 06:30"),
        "related": ("today", "warm"),
        "common": ("at",),
    },
    "warm": {
        "summary": "Fill the model cache before you need the answer.",
        "examples": ("pm warm",),
        "related": ("report", "review"),
        "common": ("audience",),
    },
    "update": {
        "summary": "Choose software to install or use --config-only for settings.",
        "examples": ("pm update", "pm update --release --dry-run", "pm update --config-only", "pm update --details"),
        "related": ("setup", "doctor"),
        "common": ("release", "main", "branch", "dry_run", "config_only", "code_only", "details", "yes"),
    },
    "init": {
        "summary": "Create a settings file.",
        "examples": ("pm init",),
        "related": ("setup",),
        "common": ("path", "force"),
    },
    "mcp": {
        "summary": "stdio MCP server for read-only commands. Off unless you opt in.",
        "examples": ("pm mcp --yes-i-understand",),
        "related": ("doctor",),
        "common": ("yes_i_understand",),
    },
    "help": {
        "summary": "Discover commands, or open one command's full help.",
        "examples": ("pm help", "pm help all", "pm help report", "pm help roles"),
        "related": (),
        "common": (),
    },
}

INTENTS = (
    ("Start the day", ("overview", "today", "changes", "do", "daily", "me", "note", "saved", "sprints")),
    ("Shape the backlog", ("knowledge", "discover", "assess", "ready", "refine", "lint", "show", "inbox", "triage")),
    ("Report", ("report", "brief", "metrics", "release-notes")),
)

ROLE_COMMANDS = {
    "scrum-master": ("daily", "ready", "changes", "triage", "me"),
    "pm": ("today", "changes", "do", "assess", "ready", "refine", "show", "report", "brief", "me"),
    "developer": ("daily", "me", "show", "ready", "release-notes"),
    "service-designer": ("report", "brief", "show", "release-notes", "me"),
    "analyst": ("ready", "refine", "lint", "show", "inbox", "report", "me"),
    "leadership": ("report", "brief", "metrics", "release-notes"),
    "partner": ("report", "brief"),
}

ROLE_BLURB = {
    "scrum-master": "Scrum Master: movement, blockers, and planning.",
    "pm": "Product management: the morning list, the backlog, and the weekly report.",
    "developer": "Developer: what moved, what is blocked, and what shipped. pm me is your own work.",
    "service-designer": "Service designer: changed service documentation, the report, and the design-review brief.",
    "analyst": "Business analyst: what is ready to plan, what still needs refinement, and the requirement report.",
    "leadership": "Leadership: the short portfolio report. No backlog writes.",
    "partner": "Partner: the external report. No internal backlog writes.",
}

_ROLE_DOCS = "https://github.com/dstainton/pm-tools/tree/main/docs/roles"

_ALL_INTENTS = (
    INTENTS[0],
    (INTENTS[1][0], INTENTS[1][1] + ("review",)),
) + INTENTS[2:] + (
    ("Setup", ("task", "role", "preferences", "setup", "signin", "doctor", "maintenance", "products", "workstreams", "schedule",
               "warm", "update", "init", "mcp", "publish", "coverage", "help")),
)


def known_commands():
    return tuple(CATALOGUE)


def _entry(name):
    return {"summary": "", "examples": (f"pm {name}",), "related": (), "common": (),
            **CATALOGUE.get(name, {})}


def _blurb(parser, name):
    text = ""
    if parser is not None:
        text = (getattr(parser, "description", None) or "").strip()
        if not text:
            text = (getattr(parser, "_pm_blurb", None) or "").strip()
    return text or _entry(name)["summary"] or f"pm {name}"


def _matches(action, wanted):
    dest = getattr(action, "dest", "") or ""
    if dest in wanted:
        return True
    for option in getattr(action, "option_strings", ()) or ():
        flag = option.lstrip("-").replace("-", "_")
        if flag in wanted or option.lstrip("-") in wanted:
            return True
    return False


def _visible_actions(parser):
    for action in getattr(parser, "_actions", ()) or ():
        if getattr(action, "help", None) == argparse.SUPPRESS:
            continue
        if action.dest in ("help", "help_requested"):
            continue
        yield action


def _is_positional(action):
    return not (getattr(action, "option_strings", ()) or ())


def _required_positional(action):
    nargs = getattr(action, "nargs", None)
    if nargs in ("?", "*", argparse.REMAINDER):
        return False
    if nargs == argparse.OPTIONAL:
        return False
    return True


def _option_label(action):
    if _is_positional(action):
        meta = action.metavar or action.dest
        if isinstance(meta, (list, tuple)):
            meta = " ".join(str(part) for part in meta)
        label = str(meta)
        if action.choices:
            label += " {" + ",".join(str(choice) for choice in action.choices) + "}"
        if _required_positional(action):
            label += " (required)"
        return label
    parts = []
    for option in action.option_strings:
        meta = action.metavar
        if isinstance(meta, (list, tuple)):
            meta = " ".join(str(part) for part in meta)
        if action.choices and action.nargs != 0:
            choice = "{" + ",".join(str(choice) for choice in action.choices) + "}"
            parts.append(f"{option} {choice}")
        elif meta and action.nargs != 0:
            shown = f"[{meta}]" if action.nargs == "?" else str(meta)
            parts.append(f"{option} {shown}")
        else:
            parts.append(option)
    return ", ".join(parts)


def _help_line(action):
    text = (getattr(action, "help", None) or "").strip()
    if text == "==SUPPRESS==":
        return ""
    return text


def discovery_page(role=None, subs=None, prefix="pm"):
    suffix = prefix[2:] if prefix else ""
    lines = ["usage: pm", "Type pm and press [Enter] to choose a task. Each task returns to the shell.", "",
             "Read the saved overview         pm overview" + suffix,
             "Choose and complete a task      pm task" + suffix,
             "Try, save, or cover a role      pm role" + suffix,
             "Planning, refinement, meetings  pm help tasks",
             "Connect or change one setting   pm setup --guided" + suffix,
             "Check access or repair sign-in  pm doctor --guided" + suffix,
             "Review numbered work            pm today" + suffix,
             "Capture a thought privately     pm note" + suffix,
             "Return to saved work            pm knowledge resume" + suffix,
             "Check source coverage           pm knowledge status" + suffix,
             "Prepare a sprint report         pm report --sprint" + suffix,
             "Choose a working role           " + (prefix or "pm") + " help roles",
             "All commands                    pm help all",
             "Example and complete syntax     pm report -h",
             "                                pm report -h --advanced"]
    if not prefix:
        lines.insert(2, "Syntax examples only. Keep the original folder and supply the selected file with --config.")
    if role in ROLE_COMMANDS:
        lines.extend(["", ROLE_BLURB[role], "  " + ", ".join("pm " + n for n in ROLE_COMMANDS[role])])
    return "\n".join(lines) + "\n"


def all_page(subs):
    lines = [
        "usage: pm <command> [options]",
        "",
        "Every command. pm <command> -h shows how to run it.",
        "",
    ]
    seen = set()
    ordered = []
    for _title, members in _ALL_INTENTS:
        for name in members:
            if name not in seen:
                seen.add(name)
                ordered.append(name)
    if subs:
        for name in subs:
            if name not in seen:
                ordered.append(name)
    current = None
    for name in ordered:
        title = next((label for label, members in _ALL_INTENTS if name in members), "Other")
        if title != current:
            lines.append(title)
            lines.append("")
            current = title
        parser = (subs or {}).get(name)
        summary = _entry(name)["summary"] or _blurb(parser, name)
        lines.append(f"  pm {name}")
        if summary:
            lines.append(f"      {summary}")
        lines.append("")
    lines.extend(["Help for one command", "  pm <command> -h"])
    lines.append("Run: pm help roles")
    return "\n".join(lines).rstrip() + "\n"


def roles_page(prefix="pm"):
    lines = [
        "usage: pm help roles",
        "Use pm role to try, save, or schedule a working role.",
        "Dates include both local days. Use pm role back to end coverage.",
        "",
        f"For one visit use {prefix} --perspective scrum-master" if prefix else "Keep the same profile and folder.",
        f"To save use {prefix} role analyst --usual" if prefix else "Select the file with --config before saving a role.",
        "Choose mixed, pm, analyst, scrum-master, developer or service-designer.",
        f"Check coverage with {prefix} knowledge status" if prefix else "Check coverage from the original folder.",
        f"Return to the saved overview with {prefix} overview" if prefix else "Return using the same folder and profile.",
        "The separate role setting controls help and default reports.",
        "",
    ]
    for role, blurb in ROLE_BLURB.items():
        lines.append(role)
        lines.append(f"  {blurb}")
        joined = ", ".join(f"pm {name}" for name in ROLE_COMMANDS[role])
        lines.append(f"  {joined}")
        lines.append("")
    lines.append(f"Role guides: {_ROLE_DOCS}")
    lines.append("Run: pm help all")
    lines.extend(["Help for one command", "  pm <command> -h"])
    return "\n".join(lines).rstrip() + "\n"


def command_page(parser, name, advanced=False, prefix="pm"):
    def example_for_profile(example):
        if not prefix:
            return "Use the selected profile. Its path cannot be shown safely."
        return prefix + example[2:] if example.startswith("pm ") else example

    if parser is None:
        return f"pm {name} -h\n"
    entry = _entry(name)
    if not advanced:
        actions = list(_visible_actions(parser))
        lines = [entry["summary"], ""]
        for action in actions:
            if _is_positional(action) or action.required:
                lines.append(_option_label(action) + "  " + _help_line(action))
        common = [_option_label(a) for a in actions if _matches(a, set(entry["common"]))]
        if common:
            lines.extend(["Options"] + ["  " + flag for flag in common])
        lines.extend(["Example", "  " + example_for_profile(entry["examples"][0])])
        effects = {
            "signin": "Check the service, account and destination before approving a change.",
            "maintenance": "Start with status. Check the current source before changing any local copies.",
            "preferences": "Learning starts on. Turning it off hides examples when you choose a task.",
            "saved": "Use drafts to find a number. Open it for review before choosing send.",
            "overview": "For a new delivery report choose Review product delivery and risks in pm.",
            "sprints": "Check dates and scope before choosing a Sprint for a report.",
            "assess": "Reads open Jira work, including unclaimed issues. Saves a local report.",
            "ready": "Checks the working agreement. Use --plan to group planning candidates.",
            "daily": "Reads Jira and saves a meeting summary. No private reminders.",
            "me": "Reads Jira and saves your work locally. Use --who only with permission.",
            "show": "Reads the issue. Use --refresh to bypass operational caches.",
            "doctor": "Can contact configured services. Use --guided for one repair.",
            "triage": "Personal reviews have no Jira change. Review eligible changes before --apply.",
            "workstreams": "Check membership before using a saved group.",
            "products": "Add and remove change settings. Review the selected file first.",
            "metrics": "Reads Jira and saves metrics locally.",
            "init": "Copies sample settings. Use pm setup to connect directly.",
            "update": "Use --dry-run to preview. Add --details to see package checksums and individual settings during an update.",
            "warm": "Runs local model jobs and stores results in the cache.",
            "report": "Saves a draft and can advance audience history. Review before publishing.",
            "brief": "Private preparation. Can advance meeting history.",
            "changes": "Only a complete default save advances the comparison. Partial reports and explicit periods keep the previous date.",
            "today": "Use an abbreviation or full name for scope. Matching suggestions keep their numbers. Review your own blockers personally. Only verified proposals can change Jira.",
            "setup": "Review settings before saving. Use --section model for local AI.",
            "knowledge": "Sync stores evidence locally. Status shows indexed content and gaps. Add --details to status, sync or refresh for scope counts and deadlines.",
            "note": "Omit text to keep it out of shell history. Only use approved storage.",
            "schedule": "Adding a job can register it with Windows.",
            "review": "Use --apply only after reviewing drafts.",
            "refine": "Jira stays unchanged until you apply approved edits.",
            "publish": "Review each destination. Check unconfirmed delivery before retrying.",
            "inbox": "Edit saves locally. Create can write to Jira.",
        }
        if name in effects:
            lines.append(effects[name])
        lines.extend(["Complete syntax", "  " + example_for_profile(f"pm {name} -h --advanced")])
        return "\n".join(lines) + "\n"
    lines = [_blurb(parser, name), ""]
    usage = parser.format_usage().strip()
    lines.append("Usage")
    lines.append(f"  {usage}")
    lines.append("")
    actions = list(_visible_actions(parser))
    positionals = [action for action in actions if _is_positional(action)]
    if positionals:
        lines.append("Positionals")
        lines.append("")
        for action in positionals:
            lines.append(f"  {_option_label(action)}")
            help_text = _help_line(action)
            if help_text:
                lines.append(f"      {help_text}")
        lines.append("")
    examples = [example for example in entry["examples"] if example != f"pm {name}"]
    if not examples:
        examples = list(entry["examples"])
    if examples:
        lines.append("Examples")
        lines.append("")
        for example in examples:
            lines.append("  " + example_for_profile(example))
        lines.append("")
    flags = [action for action in actions if not _is_positional(action)]
    common = [action for action in flags if _matches(action, set(entry["common"]))]
    other = [action for action in flags if action not in common]
    if common:
        lines.append("Common options")
        lines.append("")
        for action in common:
            lines.append(f"  {_option_label(action)}")
            help_text = _help_line(action)
            if help_text:
                lines.append(f"      {help_text}")
        lines.append("")
    if other:
        lines.append("Other options")
        lines.append("")
        for action in other:
            lines.append(f"  {_option_label(action)}")
            help_text = _help_line(action)
            if help_text:
                lines.append(f"      {help_text}")
        lines.append("")
    if entry["related"]:
        lines.append("Related")
        lines.append("  " + ", ".join(f"pm {item}" for item in entry["related"]))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
