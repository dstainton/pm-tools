#!/usr/bin/env python3
"""Both installed launchers use this parser and dispatch one operation."""

import argparse
import os
import sys

# Make sure the package folder is importable no matter where we're run from.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import cache as fetch_cache                           # noqa: E402
from core import helptext as helptext_core                     # noqa: E402
from core import model as model_core                           # noqa: E402
from core import working, progress                                      # noqa: E402
from core.config import load_config, filter_workstreams        # noqa: E402
from core.paths import config_file                          # noqa: E402
from core.products import filter_by_product                    # noqa: E402
from commands import (report, lint, ready, init, setup, show,   # noqa: E402
                      changes, daily, workstreams, products, doctor, today,
                      triage, refine, inbox, metrics, brief, publish,
                      schedule, update, coverage, release_notes, warm,
                      mcp_server, me, assess, discover, knowledge)


def resolve_config_path(explicit):
    """Find the config file. Order of preference:

    1. --config given on the command line.
    2. $PM_CONFIG environment variable.
    3. config.yaml in the current working directory.
    4. ~/.pm-tools/config.yaml  (the usual home for a global CLI's config).
    5. config.yaml shipped next to this script (the bundled default).

    Returns the first that exists, or exits with guidance if none do.
    """
    pin = explicit if explicit is not None else os.environ.get("PM_CONFIG")
    if pin is not None:
        path = os.path.abspath(os.path.expanduser(pin))
        if not os.path.isfile(path):
            source = "--config" if explicit is not None else "PM_CONFIG"
            sys.exit(f"Cannot open the file selected by {source} at {path}. "
                     "Check the path and permissions. No other settings were used.")
        return path
    candidates = []
    candidates.append(os.path.join(os.getcwd(), "config.yaml"))
    candidates.append(os.path.expanduser(config_file()))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "config.yaml"))

    for path in candidates:
        if path and os.path.exists(path):
            return path

    sys.exit(
        "No config file found. Get started with:\n"
        "  pm setup --guided           # connect Jira and review your project\n\n"
        "Or point pm at an existing config by any of:\n"
        "  * running from a folder containing config.yaml\n"
        "  * setting PM_CONFIG=/path/to/config.yaml\n"
        "  * passing --config /path/to/config.yaml"
    )


def _prog_name():
    """`pm` or `pm-tools`, matching the command that was invoked."""
    name = os.path.splitext(os.path.basename(sys.argv[0]))[0]
    if name in ("pm", "pm-tools"):
        return name
    return "pm"


def _optional_role(explicit=None):
    """The configured role when a settings file can be read. Never exits.

    Help does not need a valid config. A broken file still shows commands.
    """
    pin = explicit if explicit is not None else os.environ.get("PM_CONFIG")
    candidates = []
    candidates.append(os.path.join(os.getcwd(), "config.yaml"))
    candidates.append(os.path.expanduser(config_file()))
    for path in ([os.path.expanduser(pin)] if pin is not None else candidates):
        if not path or not os.path.exists(path):
            continue
        try:
            import yaml
            with open(path, encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}
        except (OSError, ValueError, yaml.YAMLError, RecursionError):
            return None
        if not isinstance(data, dict):
            return None
        try:
            resolved = working.resolve(data)
            if data.get("perspective") or resolved.active:
                return resolved.effective
        except (ValueError, AttributeError):
            return None
        role = data.get("role")
        role = role.strip() if isinstance(role, str) else ""
        return role or None
    return None


def selected_config(args):
    """The settings file from `--config`, before or after the command name."""
    local = getattr(args, "config", None)
    global_path = getattr(args, "config_global", None)
    if local == "" or global_path == "":
        sys.exit("--config needs a file path.")
    if local and global_path:
        left = os.path.abspath(os.path.expanduser(local))
        right = os.path.abspath(os.path.expanduser(global_path))
        if left != right:
            sys.exit("Pass --config once.")
    return local or global_path


class _Parser(argparse.ArgumentParser):
    """Subcommands must not grow argparse's own -h. Ours prints the short page."""

    def __init__(self, *args, **kwargs):
        kwargs["add_help"] = False
        super().__init__(*args, **kwargs)


def build_parser():
    help_opts = argparse.ArgumentParser(add_help=False)
    help_opts.add_argument("-h", "--help", action="store_true", dest="help_requested",
                           help="Show how to run this command")
    help_opts.add_argument("--advanced", action="store_true",
                           help="With help, show all commands or complete syntax")

    parser = _Parser(
        prog=_prog_name(), description="pm-tools CLI", parents=[help_opts])
    parser.add_argument("--config", dest="config_global", default=None,
                        help="Settings file, before the command name")

    from commands.home import VIEWS
    from importlib.metadata import version, PackageNotFoundError
    try:
        installed = version("pm-tools")
    except PackageNotFoundError:
        installed = "source checkout"
    parser.add_argument("--version", action="version", version="pm-tools " + installed)
    parser.add_argument("--perspective", type=working.normalize, choices=VIEWS, help="Change the working role for this visit")

    # Options shared by the config-driven subcommands (not init or update).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=None,
                        help="Path to the config file (default: auto-discover; "
                             "see --help notes)")
    common.add_argument("--product", "-p", default=None, metavar="NAMES",
                        help="Only these products, by abbreviation or full "
                             "name, comma-separated (e.g. IP or "
                             "\"Integration Platform\"). Default: all.")
    common.add_argument("--workstream", "-w", default=None, metavar="NAMES",
                        help="Only these workstreams, by abbreviation or full "
                             "name, comma-separated (e.g. SDX or "
                             "\"Secure Data Exchange\"). Default: all.")
    common.add_argument("--cached", action="store_true",
                        help="Reuse cached Jira fetches and model replies "
                             "even if they are stale")
    common.add_argument("--refresh", action="store_true",
                        help="Ignore cached Jira fetches and model replies")
    common.add_argument("--plain", action="store_true",
                        help="No colour, glyphs, or clickable links; a link "
                             "shows its address. One labelled fact per line. "
                             "NO_COLOR does this too.")
    common.add_argument("--out", default=None, metavar="DIR",
                        help="Write this run's files under DIR instead of "
                             "output.directory")

    write_opts = argparse.ArgumentParser(add_help=False)
    write_opts.add_argument("--yes", "-y", action="store_true",
                            help="Confirm the Jira write without a prompt")
    write_opts.add_argument("--dry-run", action="store_true",
                            help="Preview the Jira write and stop")

    sub = parser.add_subparsers(
        dest="command", required=False,
        metavar="{today,do,note,daily,report,brief,doctor,...}")

    for name, purpose in (("overview", "Review the saved overview without collecting information"),
                          ("preferences", "Show or hide commands during guided tasks"),
                          ("signin", "Verify, replace or move a saved sign-in")):
        item = sub.add_parser(name, parents=[help_opts], help=purpose)
        item.add_argument("--config", help="Personal settings file")
        if name == "preferences":
            item.add_argument("--learning", choices=("on", "off"), required=True)
            item.add_argument("--yes", action="store_true", help="Approve a non-interactive preference change")
    from commands import saved
    saved_cmd = sub.add_parser("saved", parents=[help_opts, common], help="Find notes, drafts and saved work")
    saved_cmd.add_argument("action", nargs="?", default="list",
                           choices=["list", "notes", "drafts", "actions", "open", "send"])
    saved_cmd.add_argument("number", nargs="?", type=int, help="Draft number for open or send")
    saved_cmd.add_argument("--from-list", choices=("today", "triage"))
    saved_cmd.add_argument("--decision", choices=("later", "handled", "dismiss", "outstanding"))
    saved_cmd.add_argument("--until")
    saved_cmd.add_argument("--for", dest="meeting", help="Filter notes for this meeting")
    saved_when = saved_cmd.add_mutually_exclusive_group()
    saved_when.add_argument("--since")
    saved_when.add_argument("--sprint")
    saved_cmd.add_argument("--kind", choices=("planning", "worksheet", "report", "brief"))
    saved_cmd.add_argument("--audience")
    saved_cmd.add_argument("--companion", action="store_true")
    saved_cmd.add_argument("--revision", help="Exact selection shown by saved drafts")
    saved_cmd.set_defaults(func=saved.run)
    sprint_cmd = sub.add_parser("sprints", parents=[help_opts, common], help="Check available Sprint dates")
    sprint_cmd.set_defaults(func=saved.sprints)
    from commands import maintenance
    maintain = sub.add_parser("maintenance", parents=[help_opts], help="Check sources and manage local reminders")
    maintain.add_argument("--config")
    maintain.add_argument("action", choices=("status", "settings", "pending", "sources", "purge",
        "remind", "accept-counts", "folder", "stop-folder", "review"))
    maintain.add_argument("item", nargs="?", help="Source, folder name or reminder number")
    maintain.add_argument("--until", help="Local date or clear")
    maintain.add_argument("--yes", action="store_true", help="Confirm deletion or new counts")
    maintain.set_defaults(func=maintenance.command)
    p_role = sub.add_parser("role", parents=[help_opts], help="Try, save, schedule, or end a working role")
    p_role.add_argument("name", nargs="*", help="Working role or back")
    p_role.add_argument("--config", help="Personal settings file")
    p_role.add_argument("--starts", help="First local date, YYYY-MM-DD")
    p_role.add_argument("--ends", help="Last local date, inclusive")
    p_role.add_argument("--yes", action="store_true", help="Approve this explicit settings change")
    usage = p_role.add_mutually_exclusive_group()
    usage.add_argument("--replace", action="store_true", help="Review replacing existing coverage")
    usage.add_argument("--once", action="store_true", help="Show this overview without saving")
    usage.add_argument("--usual", action="store_true", help="Save the usual working role")
    task = sub.add_parser("task", parents=[help_opts, common], help="Choose and complete one task")
    task.add_argument("intent", nargs="*", help="Intention, such as planning or meeting")
    task.add_argument("--perspective", dest="view", type=working.normalize, choices=VIEWS)
    task.add_argument("--format", choices=("markdown", "both"), help="Markdown or Markdown with JSON for an update")
    task.add_argument("--audience", help="Report, meeting or saved file audience")
    task.add_argument("--kind", choices=("planning", "worksheet", "report", "brief"))
    task.add_argument("--companion", action="store_true", help="Open saved companion JSON")
    task.add_argument("--project", help="Project to assess or search")
    task.add_argument("--period", choices=("snapshot", "comparison"), help="Use the default period directly")
    task.add_argument("--since", help="Start on YYYY-MM-DD")
    task.add_argument("--sprint", nargs="?", const="open", help="Sprint name or identifier")
    task.add_argument("--days", type=int, help="Number of days")
    task.add_argument("--issue", help="Issue to inspect")
    task.add_argument("--for", dest="meeting", help="Meeting name")
    task.add_argument("--lexical", action="store_true", help="Search without embeddings")
    task.add_argument("--save", help="Private name for the question or meeting")
    task.add_argument("--facts", action="store_true", help="Use deterministic drafting only")

    # init is special: no config needed (it creates one), so no `common`.
    p_init = sub.add_parser("init", parents=[help_opts],
                            help="Create a starter config at ~/.pm-tools/config.yaml")
    p_init.add_argument("--force", action="store_true",
                        help="Overwrite an existing config")
    p_init.add_argument("--path", default=None,
                        help="Write to a specific path instead of ~/.pm-tools")
    p_init.set_defaults(func=init.run, needs_config=False)

    p_prod = sub.add_parser("products", parents=[help_opts, common],
                            help="List, add, remove or check your products")
    p_prod.add_argument("action", nargs="?", default="list",
                        choices=["list", "add", "remove", "check"],
                        help="What to do (default: list)")
    p_prod.add_argument("target", nargs="?",
                        help="The product abbrev, for `remove`")
    p_prod.add_argument("--name", help="Full product name, for `add`")
    p_prod.add_argument("--abbrev", help="Short name, for `add` / `remove`")
    p_prod.add_argument("--project",
                        help="Jira project this product lives in")
    p_prod.add_argument("--goal",
                        help="Product Goal sentence, for `add`")
    p_prod.add_argument("--confluence-space",
                        help="Confluence space key. On its own, the whole space")
    p_prod.add_argument("--confluence-page",
                        help="Folder or page title in one shared space, for `add`")
    p_prod.add_argument("--confluence-page-id",
                        help="That folder's id, when the title is not unique")
    p_prod.add_argument("--show-jql", action="store_true",
                        help="With `check`, print the JQL pm generates")
    p_prod.set_defaults(func=products.run, needs_config=True)

    p_ws = sub.add_parser("workstreams", parents=[help_opts, common],
                          help="List, add, remove or check your workstreams")
    p_ws.add_argument("action", nargs="?", default="list",
                      choices=["list", "add", "remove", "check"],
                      help="What to do (default: list)")
    p_ws.add_argument("target", nargs="?",
                      help="The workstream abbrev, for `remove`")
    p_ws.add_argument("--name", help="Full workstream name, for `add`")
    p_ws.add_argument("--abbrev", help="Short name, for `add` / `remove`")
    p_ws.add_argument("--components", metavar="NAMES",
                      help="Jira Component name(s) that identify the "
                           "workstream, comma-separated")
    p_ws.add_argument("--project",
                      help="Jira project, if it differs from jira.project")
    p_ws.add_argument("--confluence-space",
                      help="Confluence space key. With no page, every changed "
                           "page in that space")
    p_ws.add_argument("--confluence-page",
                      help="Folder or page title in one shared space, for `add`")
    p_ws.add_argument("--confluence-page-id",
                      help="That folder's id, when the title is not unique")
    p_ws.add_argument("--confluence-labels", metavar="LABELS",
                      help="Confluence labels to gather, comma-separated")
    p_ws.add_argument("--sharepoint-query",
                      help="Search term for its SharePoint documents")
    p_ws.add_argument("--show-jql", action="store_true",
                      help="With `check`, print the JQL pm generates")
    p_ws.set_defaults(func=workstreams.run, needs_config=True)

    p_today = sub.add_parser("today", parents=[help_opts, common, write_opts],
                             help="Bounded daily screen across the portfolio")
    p_today.add_argument("--guided", action="store_true", help="Choose and complete a task")
    p_today.add_argument("--all", action="store_true",
                         help="Show all current findings, private follow-up text, "
                              "mentions and new bugs")
    p_today.add_argument("--json", action="store_true",
                         help="Print numbered actions as JSON. Review-only suggestions have a null preview")
    p_today.add_argument("--do", dest="number", type=int, help="Recheck and preview a saved daily action")
    p_today.set_defaults(func=today.run, needs_config=True)

    p_do = sub.add_parser("do", parents=[help_opts, common, write_opts],
                          help="Preview, then write, the numbered action "
                               "from `pm today`")
    p_do.add_argument("number", type=int, help="The number from the last "
                      "`pm today` (e.g. 1)")
    p_do.set_defaults(func=today.run_do, needs_config=True)

    p_doctor = sub.add_parser("doctor", parents=[help_opts, common],
                              help="Verify config, Jira, statuses, fields, model, cache")
    p_doctor.add_argument("--guided", action="store_true", help="Review and repair collection in a private terminal")
    p_doctor.add_argument("--discover-fields", action="store_true",
                          help="List custom-field IDs that look like story "
                               "points, start date, or acceptance criteria")
    p_doctor.add_argument("--yes", "-y", action="store_true",
                          help="With --discover-fields, write blank field IDs")
    p_doctor.add_argument("--prompts", nargs="?", const="all", metavar="ID",
                          help="Show where each prompt comes from, or one prompt's text")
    p_doctor.add_argument("--queries", nargs="?", const="all", metavar="ID",
                          help="Show each query and check it against Jira")
    p_doctor.set_defaults(func=doctor.run, needs_config=True)

    p_setup = sub.add_parser(
        "setup", parents=[help_opts],
        help="Fill in the config one step at a time",
        description="Fill in the config one step at a time. "
                    "--section model lists local servers and can install "
                    "Ollama or Lemonade. --section confluence records one "
                    "shared space, the team page, or one folder. "
                    "--section registers adds one register. --review steps "
                    "through settings an update added or changed.")
    p_setup.add_argument("--config", help="Existing personal settings file")
    p_setup.add_argument("--perspective", dest="save_view", choices=VIEWS,
                         help="Review and save a working role without changing reports")
    p_setup.add_argument("--guided", action="store_true",
                         help="Connect Jira or resume setup. Review each change before saving.")
    p_setup.add_argument("--project-url", help="Browser address of a Jira Cloud project or issue")
    p_setup.add_argument("--path", default=None, help="Config file to edit")
    p_setup.add_argument("--section", default=None,
                         choices=["jira", "model", "workstreams", "confluence",
                                  "registers"],
                         help="Fix one section")
    p_setup.add_argument("--site", default=None, help="Jira site, e.g. dpdd")
    p_setup.add_argument("--email", default=None, help="Atlassian email")
    p_setup.add_argument("--token-env", default=None,
                         help="Name of the variable holding your Jira API token. Give only the name, for example JIRA_TOKEN.")
    p_setup.add_argument("--token", default=None,
                         help=argparse.SUPPRESS)
    p_setup.add_argument("--project", default=None, help="Jira project key")
    p_setup.add_argument(
        "--model-endpoint", default=None,
        help="Approved local OpenAI-compatible base or chat URL")
    p_setup.add_argument(
        "--model-name", default=None,
        help="Installed local chat model ID. Use interactive setup to switch providers")
    p_setup.add_argument(
        "--model-api-key", default=None,
        help=argparse.SUPPRESS)
    p_setup.add_argument(
        "--model-api-key-env", default=None,
        help="Write the model API key as ${ENV:NAME}")
    p_setup.add_argument("--confluence-space", default=None,
                         help="Shared Confluence space key or name, written when blank")
    p_setup.add_argument("--confluence-team-page", "--confluence-root",
                         dest="confluence_team_page", default=None,
                         help="Your team page title in that space, written when blank")
    p_setup.add_argument("--workstream", default=None,
                         help="With --section confluence, the workstream folder to set")
    p_setup.add_argument("--product", default=None,
                         help="With --section confluence, the product folder to set. "
                              "With --section registers, the product the register belongs to")
    p_setup.add_argument("--confluence-page", default=None,
                         help="Folder title to write on that product or workstream")
    p_setup.add_argument("--drop-content-type", default=None,
                         help="Remove one rejected type from confluence.content_types")
    p_setup.add_argument("--register-type", default=None,
                         choices=["decision", "risk", "adr"],
                         help="Register type to add or update")
    p_setup.add_argument("--register-name", default=None,
                         help="Register name to add or update")
    p_setup.add_argument("--register-title", default=None,
                         help="Summary page title, when page id is not set")
    p_setup.add_argument("--under", default=None,
                         help="Page the register title sits under")
    p_setup.add_argument("--page-id", default=None,
                         help="Confluence page id of the register summary")
    p_setup.add_argument("--review", action="store_true",
                         help="Step through new settings, changed defaults, "
                              "and old names in a config you already have")
    p_setup.add_argument("--all", action="store_true",
                         help="With --review, step through every setting")
    p_setup.add_argument("--yes", action="store_true",
                         help="Write the flags and do not prompt or install")
    p_setup.set_defaults(func=setup.run, needs_config=False)

    p_show = sub.add_parser("show", parents=[help_opts, common],
                            help="One issue: status, assignee, dates, link")
    p_show.add_argument("key", help="Issue key, e.g. APS-30")
    p_show.add_argument("--json", action="store_true")
    p_show.set_defaults(func=show.run, needs_config=True)

    p_mcp = sub.add_parser(
        "mcp", parents=[help_opts, common],
        help="stdio MCP server for read-only commands (off by default)")
    p_mcp.add_argument("--yes-i-understand", action="store_true",
                       help="Start the server. Tool results leave the machine "
                            "when the client is Copilot.")
    p_mcp.set_defaults(func=mcp_server.run, needs_config=True)

    p_report = sub.add_parser("report", parents=[help_opts, common, write_opts],
                              help="Product update for the selected period, with "
                                   "comments since the last report")
    p_report.add_argument("--publish", action="store_true",
                          help="Also send the report to Confluence or a compatible text webhook")
    p_report.add_argument("--since", metavar="YYYY-MM-DD",
                          help="Start of the window. Does not move last-report memory.")
    p_report.add_argument("--sprint", nargs="?", const="open", default=None,
                          metavar="SPRINT",
                          help="This Sprint (open), a number (138), or last")
    p_report.add_argument("--audience",
                          choices=["pm", "work", "leadership", "partner",
                                   "analyst", "developer", "service-designer"],
                          help="Who the report is for (default: role, else "
                               "audiences.default, else pm). work is the "
                               "generic internal report.")
    p_report.add_argument("--sources", choices=["compact", "full"], default=None,
                          help="compact keeps inline citations (default). "
                               "full adds the source tables.")
    p_report.add_argument("--facts", action="store_true", help="Use factual reporting without models")
    p_report.add_argument("--leadership-selection", metavar="NAME:1,2",
                          help="Original citation numbers from a saved private question")
    p_report.add_argument("--leadership-ref", action="append", metavar="REFERENCE",
                          help="Reviewed Confluence reference from pm knowledge search (up to five)")
    p_report.add_argument("--confirm-leadership-sharing", action="store_true",
                          help="Confirm permission to share these revisions with this leadership audience")
    p_report.add_argument("--json", action="store_true",
                          help="Also write the gathered report as JSON")
    p_report.set_defaults(func=report.run, needs_config=True)

    p_lint = sub.add_parser("lint", parents=[help_opts, common, write_opts],
                            help="Deterministic backlog quality checks")
    p_lint.add_argument("--json", action="store_true",
                        help="Write findings as JSON instead of Markdown")
    p_lint.add_argument("--severity", choices=["error", "warn", "review"],
                        help="Only show findings at or above this severity")
    p_lint.add_argument("--fail-on", choices=["error", "warn", "review"],
                        help="Exit non-zero if a finding is at or above "
                             "this severity")
    p_lint.add_argument("--snooze", metavar="KEY",
                        help="Hide findings on KEY until --until")
    p_lint.add_argument("--accept", metavar="KEY",
                        help="Accept findings on KEY (hidden unless --all)")
    p_lint.add_argument("--assign", metavar="KEY",
                        help="Hand KEY to --to <person> (and set Jira assignee)")
    p_lint.add_argument("--until",
                        help="With --snooze: YYYY-MM-DD, 14d, 2w, or next-sprint")
    p_lint.add_argument("--why",
                        help="Reason that sticks with the decision")
    p_lint.add_argument("--to",
                        help="Person to assign the finding to (a name, not a role)")
    p_lint.add_argument("--rule",
                        help="Limit the decision to one lint rule (default: *)")
    p_lint.add_argument("--all", action="store_true",
                        help="Show snoozed, accepted and assigned findings too")
    p_lint.set_defaults(func=lint.run, needs_config=True)

    p_triage = sub.add_parser("triage", parents=[help_opts, common, write_opts],
                              help="Queue of things waiting on a decision from you")
    p_triage.add_argument("--apply", type=int, metavar="N",
                          help="Recheck a numbered proposal. Personal reviews have no Jira change")
    p_triage.set_defaults(func=triage.run, needs_config=True)

    p_refine = sub.add_parser("refine", parents=[help_opts, common, write_opts],
                              help="Draft titles, criteria and estimates for "
                                   "items that fail the ready agreement")
    p_refine.add_argument("--apply", action="store_true",
                          help="Write the kept drafts from the worksheet")
    p_refine.add_argument("--facts", action="store_true", help="Prepare gaps without generated proposals")
    p_refine.add_argument("--worksheet", help="Select a saved worksheet for review with --apply")
    p_refine.set_defaults(func=refine.run, needs_config=True)

    p_review = sub.add_parser("review", parents=[help_opts, common, write_opts],
                              help="Without --apply, the old model judgement; "
                                   "with --apply, a refine worksheet "
                                   "(deprecated)")
    p_review.add_argument("aspect", nargs="?", default="all",
                          choices=["titles", "criteria", "all"],
                          help="What to review (default: all)")
    p_review.add_argument("--apply", action="store_true",
                          help="Write the kept drafts from the worksheet")
    p_review.set_defaults(func=refine.run, needs_config=True)

    p_note = sub.add_parser("note", parents=[help_opts, common],
                            help="Capture a thought offline")
    p_note.add_argument("text", nargs="*",
                        help="The note (quote it if it has spaces)")
    p_note.add_argument("--follow-up", action="store_true",
                        help="Keep this note visible as a private follow-up")
    p_note.set_defaults(func=inbox.run_note, needs_config=True)

    p_inbox = sub.add_parser(
        "inbox", parents=[help_opts, common, write_opts],
        help="List, edit, create or drop captured notes",
        description="List, edit, create or drop captured notes. "
                    "edit writes inbox.json only.")
    p_inbox.add_argument("action", nargs="?", default="list",
                         choices=["list", "edit", "create", "drop"],
                         help="What to do (default: list)")
    p_inbox.add_argument("target", nargs="?", type=int,
                         help="Note number, for edit / create / drop")
    p_inbox.add_argument("--suggest", action="store_true",
                         help="Request model drafts when listing active notes")
    p_inbox.add_argument("--title", help="Title to store or to file")
    p_inbox.add_argument("--criteria",
                         help="Acceptance criteria to store or to file")
    p_inbox.add_argument("--issuetype", help="Override the suggested type")
    follow = p_inbox.add_mutually_exclusive_group()
    follow.add_argument("--follow-up", action="store_true", default=None,
                        help="With edit, mark a private follow-up")
    follow.add_argument("--clear-follow-up", dest="follow_up", action="store_false",
                        default=None, help="With edit, clear the flag and keep the note")
    p_note.add_argument("--linked-issue", help="Link a personal follow-up to a Jira key")
    for capture in (p_note, p_inbox, task):
        capture.add_argument("--review", metavar="YYYY-MM-DD", help="Bring the note back on this date")
        capture.add_argument("--due", metavar="YYYY-MM-DD", help="Record a deadline independently of review")
    p_inbox.add_argument("--find", metavar="WORDS", help="Find text in active notes and saved edits")
    p_inbox.set_defaults(func=inbox.run_inbox, needs_config=True)

    p_metrics = sub.add_parser(
        "metrics", parents=[help_opts, common],
        help="Delivery metrics per product and workstream",
        description="Delivery metrics per product and workstream. "
                    "--sprint reports the open sprint.")
    p_metrics.add_argument("--weeks", type=int, default=None,
                           help="How many weeks back (default: metrics.weeks or 8)")
    p_metrics.add_argument("--sprint", nargs="?", const="open", default=None,
                           metavar="SPRINT",
                           help="Open sprint, a sprint number, or last")
    p_metrics.add_argument("--audience",
                           choices=["pm", "work", "leadership", "partner",
                                    "analyst", "developer", "service-designer"],
                           help="pm, work, analyst, developer, and "
                                "service-designer show the full tables; "
                                "leadership a headline; partner is refused")
    p_metrics.add_argument("--json", action="store_true",
                           help="Write the numbers as JSON")
    p_metrics.set_defaults(func=metrics.run, needs_config=True)

    p_brief = sub.add_parser("brief", parents=[help_opts, common, write_opts],
                             help="Meeting prep for one audience, or a debrief. "
                                  "Prep includes comments since you last met them")
    p_brief.add_argument("--for", dest="for_audience", metavar="AUDIENCE",
                         help="Who the page is for (memory is per audience)")
    p_brief.add_argument("--facts", action="store_true", help="Skip model summaries and use lexical evidence")
    p_brief.add_argument("--documents", action="store_true", help="List all collected documents privately")
    p_brief.add_argument("--save-private", metavar="NAME", help="Retain topic, scope and note numbers locally")
    p_brief.add_argument("--reopen", metavar="NAME", help="Recheck private preparation without publishing")
    p_brief.add_argument("--topic", help="Look up evidence for private preparation only")
    p_brief.add_argument("--note", type=int, action="append", metavar="N",
                         help="Show private inbox note N during prep only. Repeat to select more.")
    ranking = p_brief.add_mutually_exclusive_group()
    ranking.add_argument("--lexical", dest="retrieval", action="store_const", const="lexical",
                         help="Use only literal knowledge retrieval for the topic")
    ranking.add_argument("--hybrid", dest="retrieval", action="store_const", const="hybrid",
                         help="Authorize local embeddings for this topic and scoped evidence")
    p_brief.add_argument("--debrief", metavar="FILE",
                         help="Turn meeting notes into decisions and actions")
    p_brief.add_argument("--apply", action="store_true",
                         help="With --debrief, create the action tickets")
    p_brief.add_argument("--publish", action="store_true",
                         help="Also send the brief to Confluence or a compatible text webhook")
    p_brief.add_argument("--audience",
                         choices=["pm", "work", "leadership", "partner",
                                  "analyst", "developer", "service-designer"],
                         help="How deep the prep goes (default: the level saved "
                              "for this meeting, else role)")
    p_brief.add_argument("--since", metavar="YYYY-MM-DD",
                         help="Start of the window. Does not move last-met memory.")
    p_brief.add_argument("--sprint", nargs="?", const="open", default=None,
                         help="This Sprint (open), a number (138), or last")
    p_brief.set_defaults(func=brief.run, needs_config=True)

    p_publish = sub.add_parser("publish", parents=[help_opts, common, write_opts],
                               help="Send a Markdown file to Confluence or a compatible text webhook")
    p_publish.add_argument("file", nargs="?",
                           help="The Markdown file to send")
    p_publish.set_defaults(func=publish.run, needs_config=True)

    p_sched = sub.add_parser("schedule", parents=[help_opts, common],
                             help="Register read-only commands on a timer")
    p_sched.add_argument("action", nargs="?", default="list",
                         choices=["list", "add", "remove"],
                         help="What to do (default: list)")
    p_sched.add_argument("target", nargs="?",
                         help="The command to add or the job to remove")
    p_sched.add_argument("--every-hours", type=int, choices=(1, 2, 3, 4, 6, 12),
                         help="With add knowledge, opt into daytime batches and periodic full verification")
    p_sched.add_argument("--at", metavar="HH:MM",
                         help="Weekday time, e.g. 08:30 (knowledge repeats every 12 hours)")
    p_sched.add_argument("--weekly", metavar="DAY@HH:MM",
                         help="One day a week, e.g. fri@16:00")
    p_sched.add_argument("--audience", choices=["pm", "work", "leadership", "partner"],
                         help="With add report, the audience. Partner is refused.")
    p_sched.add_argument("--for", dest="for_audience",
                         help="With `add brief`, the audience name")
    p_sched.add_argument("--fail-on", choices=["error", "warn", "review"],
                         help="With `add lint`, pass --fail-on through")
    p_sched.add_argument("--fail-under", type=float, default=None,
                         metavar="N",
                         help="With `add ready`, pass --fail-under through")
    p_sched.set_defaults(func=schedule.run, needs_config=True)

    p_warm = sub.add_parser(
        "warm", parents=[help_opts, common],
        help="Fill the model cache ahead of time (read-only)",
        description="Fill the model cache so a later command only catches up. "
                    "Read-only: no Jira writes, no report. With no flag, warms "
                    "review, page summaries, the report, then the inbox. "
                    "Review also covers ready --deep.")
    p_warm.add_argument("--review", action="store_true",
                        help="Warm pm review (and pm ready --deep)")
    p_warm.add_argument("--report", action="store_true",
                        help="Warm pm report")
    p_warm.add_argument("--deep", action="store_true",
                        help="Same model work as --review")
    p_warm.add_argument("--audience",
                        help="Comma-separated levels to warm (default: audiences.warm)")
    p_warm.add_argument("--pages", action="store_true",
                        help="Summarise Confluence pages changed in the report window")
    p_warm.add_argument("--inbox", action="store_true",
                        help="Warm suggestions for notes already in the inbox")
    p_warm.set_defaults(func=warm.run, needs_config=True)

    p_ready = sub.add_parser(
        "ready", parents=[help_opts, common],
        help="Team working agreement (pass/fail)",
        description="Team working agreement: pass/fail per ticket. "
                    "too-big-for-a-sprint blocks only when it is listed.")
    p_ready.add_argument("--plan", action="store_true",
                         help="Planning view: ready work, refinement gaps, "
                              "decisions, dependencies, and recent throughput")
    p_ready.add_argument("--deep", action="store_true",
                         help="Also run the model reviews and list them as "
                              "suggestions; they never change the verdict")
    p_ready.add_argument("--fail-under", type=float, default=None,
                         metavar="N",
                         help="Exit non-zero when fewer than N percent of "
                              "items are ready")
    for command_parser in (p_ready, p_report):
        command_parser.add_argument("--result-json", action="store_true",
                                    help="Print only this run's output paths and coverage as JSON on stdout")
    p_ready.set_defaults(func=ready.run, needs_config=True)

    p_changes = sub.add_parser(
        "changes", parents=[help_opts, common],
        help="What changed since you last caught up",
        description="What changed since you last ran this: open decisions, "
                    "sprint membership, new backlog work, and decision, "
                    "risk, and ADR pages. Facts only, no model summary. "
                    "The first run uses comments.report_days. Only a complete default save advances the comparison date. "
                    "--since and --sprint do not move that memory.")
    p_changes.add_argument("--since", metavar="YYYY-MM-DD",
                           help="Start of the window. Does not move the memory.")
    p_changes.add_argument("--sprint", nargs="?", const="open", default=None,
                           help="Use a Sprint as the window (open, a number, "
                                "or last). Does not move the memory.")
    p_changes.set_defaults(func=changes.run, needs_config=True)

    p_daily = sub.add_parser("daily", parents=[help_opts, common],
                             help="Daily Scrum movement, comments from that "
                                  "window, and work in progress")
    p_daily.add_argument("--days", type=int, default=None,
                         help="How many days back to count as 'moved' "
                              "(default: daily.lookback_days, else 1)")
    p_daily.add_argument("--by", choices=["assignee", "workstream"],
                         default="assignee",
                         help="Group in-progress work by assignee (default) "
                              "or by workstream")
    p_daily.add_argument("--print", action="store_true",
                         help="Also echo the snapshot to the terminal")
    p_daily.set_defaults(func=daily.run, needs_config=True)

    p_me = sub.add_parser(
        "me", parents=[help_opts, common],
        help="Your open work as it stands, or a summary over a window",
        description="Your open work as it stands today. "
                    "--sprint, --since, --days, or --summary is that window. "
                    "This does not move the weekly report memory.")
    p_me.add_argument("--sprint", nargs="?", const="open", default=None,
                      help="Open, last, sprint number, full name or id:138 (inclusive UTC days)")
    p_me.add_argument("--since", metavar="YYYY-MM-DD",
                      help="Start of the window")
    p_me.add_argument("--days", type=int, default=None,
                      help="How many days back")
    p_me.add_argument("--summary", action="store_true",
                      help="Use me.summary (sprint, or a number of days)")
    p_me.add_argument("--who", default=None, metavar="NAME",
                      help="Someone else's work. Only when the report shape is pm.")
    p_me.add_argument("--audience", choices=["pm", "work", "leadership", "partner"],
                      help="With --who, confirms the shape is pm")
    p_me.set_defaults(func=me.run, needs_config=True)

    p_assess = sub.add_parser(
        "assess", parents=[help_opts, common],
        help="Review open Jira work across an entire project",
        description="Read-only project-wide backlog assessment, including "
                    "issues outside configured workstreams. Prints a short "
                    "summary and saves detailed Markdown.")
    p_assess.add_argument("--project", metavar="KEY",
                          help="Jira project key(s), comma-separated. "
                               "Default: configured project(s).")
    p_assess.set_defaults(func=assess.run, needs_config=True)

    p_knowledge = sub.add_parser(
        "knowledge", parents=[help_opts], help="Sync, search and ask about approved Jira, Confluence and file evidence")
    p_knowledge.add_argument("action", choices=("sync", "refresh", "recover", "diagnose", "status", "search", "show", "ask", "purge", "add-folder", "resume", "forget"))
    p_knowledge.add_argument("value", nargs="?", help="Quoted question, search words or exact revision reference")
    p_knowledge.add_argument("--save", metavar="NAME", help="Keep this private question and citation numbers")
    p_knowledge.add_argument("--inspect", type=int, metavar="N", help="With resume, check original citation N")
    p_knowledge.add_argument("--as-of", help="Compare decision effective dates on YYYY-MM-DD (ask)")
    modes = p_knowledge.add_mutually_exclusive_group()
    modes.add_argument("--hybrid", dest="retrieval", action="store_const", const="hybrid",
                       help="Authorize the local embedding server for this question and scoped evidence")
    modes.add_argument("--lexical", "--lexical-only", dest="retrieval", action="store_const", const="lexical",
                       help="Use words and explicit links only, with no model requests (ask)")
    p_knowledge.add_argument("--assist", action="store_true",
                             help="Try question-only loopback model terms after a miss (ask)")
    p_knowledge.add_argument("--context", help="One-time clarification or correction (ask)")
    p_knowledge.add_argument("--config", help="Settings file")
    p_knowledge.add_argument("--source", choices=("jira", "confluence", "files"))
    p_knowledge.add_argument("--project", help="Filter results by Jira project")
    p_knowledge.add_argument("--product", "-p", help="Filter results by product")
    p_knowledge.add_argument("--workstream", "-w", help="Filter results by workstream")
    refresh_modes = p_knowledge.add_mutually_exclusive_group()
    refresh_modes.add_argument("--continue", dest="continue_only", action="store_true",
                               help="Resume only unfinished scans, leaving other sources untouched")
    refresh_modes.add_argument("--full", action="store_true", help="Comprehensive reconciliation")
    refresh_modes.add_argument("--incremental", action="store_true", help="Batch current changes and visibility checks")
    p_knowledge.add_argument("--issue", action="append", help="Read a current Jira issue. Repeat for more.")
    p_knowledge.add_argument("--epic", help="Read an issue and direct children in the project")
    p_knowledge.add_argument("--url", help="Read a Jira issue or Confluence page on the configured site")
    p_knowledge.add_argument("--page", help="Read a current approved Confluence page by ID")
    p_knowledge.add_argument("--tree", help="Read an approved Confluence page and descendants by ID")
    p_knowledge.add_argument("--register", help="Read an approved register by name")
    p_knowledge.add_argument("--folder", help="Choose a saved folder by name. For Windows OneDrive use diagnose to count availability only.")
    p_knowledge.add_argument("--document", help="Read just this relative path within --folder")
    p_knowledge.add_argument("--question", help="Find relevant live extracts for this question")
    p_knowledge.add_argument("--pages", type=int, help="Limit sync batches. New folders continue by default. Each recover page allows 10 items and 20 requests")
    p_knowledge.add_argument("--adaptive", action="store_true", help=argparse.SUPPRESS)
    p_knowledge.add_argument("--scheduled", action="store_true", help=argparse.SUPPRESS)
    p_knowledge.add_argument("--restart", action="store_true", help="Restart an unfinished sync")
    p_knowledge.add_argument("--details", action="store_true",
                             help="Show scope counts, timings and deadlines with status, sync or refresh")
    p_knowledge.add_argument("--limit", type=int, default=5, help="Show 1 to 50 results")
    p_knowledge.add_argument("--offset", type=int, default=0, help="Number of matches to skip")
    p_knowledge.add_argument("--json", action="store_true", help="Output structured JSON")
    p_knowledge.add_argument("--plain", action="store_true", help="Use plain text (default)")
    p_knowledge.add_argument("--yes", action="store_true", help="Confirm local knowledge removal")
    p_knowledge.set_defaults(func=knowledge.run, needs_config=True, retrieval="auto")

    p_discover = sub.add_parser(
        "discover", parents=[help_opts, common],
        help="Review configured product and workstream knowledge",
        description="Read-only product/workstream discovery from local "
                    "configuration, with explicit unknown responsibilities. "
                    "Jira and model requests are opt-in.")
    p_discover.add_argument("--project", metavar="KEY",
                            help="Limit profiles to one Jira project")
    p_discover.add_argument("--propose", action="store_true",
                            help="Draft unconfirmed evidence-backed profiles with the configured model; requires --enrich")
    p_discover.add_argument("--questions", action="store_true",
                            help="Show a short queue of unconfirmed product questions")
    p_discover.add_argument("--inventory", action="store_true",
                            help="Inventory configured Confluence space pages with coverage accounting")
    p_discover.add_argument("--jira-structure", action="store_true",
                            help="Inspect project issue types and hierarchy metadata")
    p_discover.add_argument("--jira-reconcile", action="store_true",
                            help="Compare stored Jira issue IDs with a full fresh project search")
    p_discover.add_argument("--jira-comments", action="store_true",
                            help="Resume Jira comment evidence collection")
    p_discover.add_argument("--jira-limit", type=int, default=None,
                            help="Maximum historical Jira issues to attempt; default: all")
    p_discover.add_argument("--jira-history", action="store_true",
                            help="Resume Jira issue classification changelog collection")
    p_discover.add_argument("--jira-refresh", action="store_true",
                            help="Refresh changed Jira issues after a complete local inventory")
    p_discover.add_argument("--confluence-crawl", action="store_true",
                            help="Resume comprehensive scoped Confluence page inventory")
    p_discover.add_argument("--index-confluence", action="store_true",
                            help="Index authorized Confluence page bodies with explicit coverage")
    p_discover.add_argument("--index-jira", action="store_true",
                            help="Index stored Jira issues, comments and history offline")
    p_discover.add_argument("--discover-profiles", action="store_true",
                            help="Discover unconfirmed product/workstream candidates from offline Jira and Confluence")
    p_discover.add_argument("--discover-profiles-model", action="store_true",
                            help="Also propose cited profile claims using the configured local model")
    p_discover.add_argument("--profile-max-candidates", type=int, default=40,
                            help="Maximum offline candidate profiles retained (default 40)")
    p_discover.add_argument("--discovery-context-chars", type=int, default=80000,
                            help="Maximum retrieved source-context characters per inference call (default 80000; maximum 400000)")
    p_discover.add_argument("--discovery-context-documents", type=int, default=24,
                            help="Maximum independent indexed source documents per inference call (default 24)")
    p_discover.add_argument("--profile-model-limit", type=int, default=6,
                            help="Maximum locally model-reviewed profiles (default 6)")
    p_discover.add_argument("--concept-graph-thinking-compare", action="store_true",
                            help="Compare thinking on/off using the same cited candidate evidence")
    p_discover.add_argument("--concept-graph-max-edges", type=int, default=24,
                            help="Maximum local-model edge reviews (default 24; all candidates still exported)")
    p_discover.add_argument("--concept-graph-model", action="store_true",
                            help="Review cited typed edges with opt-in localhost LLM")
    p_discover.add_argument("--concept-graph", action="store_true",
                            help="Build unconfirmed typed concept graph from indexed evidence")
    p_discover.add_argument("--evaluate-terms", action="store_true",
                            help="Evaluate candidate terminology pairs against cited offline evidence")
    p_discover.add_argument("--term-relationships", action="store_true",
                            help="Propose cited terminology renames from offline indexed evidence")
    p_discover.add_argument("--concept-clusters", action="store_true",
                            help="Group candidate aliases and report ambiguous meanings")
    p_discover.add_argument("--alias-candidates", action="store_true",
                            help="Propose unconfirmed acronym aliases from local indexed evidence")
    p_discover.add_argument("--search-concept", metavar="TERM",
                            help="Search offline evidence with confirmed scoped concept aliases")
    p_discover.add_argument("--search-evidence", metavar="QUERY",
                            help="Search the offline discovery evidence index")
    p_discover.add_argument("--jira-inventory", action="store_true",
                            help="Resume read-only project-wide Jira inventory, including closed issues")
    p_discover.add_argument("--enrich", action="store_true",
                            help="Read bounded Jira Epic and configured Confluence evidence")
    p_discover.add_argument("--export", action="store_true",
                            help="Write a detailed Markdown proposal to --out "
                                 "or the configured output directory")
    p_discover.set_defaults(func=discover.run, needs_config=True)

    p_cover = sub.add_parser(
        "coverage", parents=[help_opts, common],
        help="Open issues no workstream claims, overlaps, and unused "
             "components",
        description="Open issues no workstream claims, issues two or more "
                    "workstreams claim, and components no workstream names. "
                    "Exits 1 when unclaimed work exists.")
    p_cover.add_argument("--project", help="Inspect one configured Jira space")
    p_cover.set_defaults(func=coverage.run, needs_config=True)

    p_notes = sub.add_parser(
        "release-notes", parents=[help_opts, common],
        help="Done issues since a date or in a fixVersion",
        description="Done issues since a date or in a fixVersion, grouped by "
                    "product and workstream. Comments from that window sit "
                    "on the bullets. The model drafts prose when it is up "
                    "and does not choose the issues.")
    p_notes.add_argument("--since", metavar="YYYY-MM-DD",
                         help="Include issues resolved on or after this date")
    p_notes.add_argument("--version", metavar="NAME",
                         help="Include issues in this fixVersion")
    p_notes.add_argument("--audience", choices=["pm", "work", "leadership", "partner"],
                         help="pm and work list items, leadership lists Epics, "
                              "partner lists visible work")
    p_notes.set_defaults(func=release_notes.run, needs_config=True)

    p_update = sub.add_parser(
        "update", parents=[help_opts],
        help="Update pm-tools and check your saved settings")
    import pm_install
    pm_install.targets(p_update)
    p_update.add_argument("--wheel", help="Reviewed local pm-tools wheel")
    p_update.add_argument("--sha256", help="Trusted SHA-256 for that wheel")
    p_update.add_argument("--config", default=None,
                          help="Config file to migrate (default: ~/.pm-tools/config.yaml)")
    p_update.add_argument("--code-only", action="store_true",
                          help="Upgrade the program and leave the config untouched")
    p_update.add_argument("--config-only", action="store_true",
                          help="Update saved settings without installing software")
    p_update.add_argument("--details", action="store_true",
                          help="Show package details and the individual settings added or left for review")
    p_update.add_argument("--dry-run", action="store_true",
                          help="Show what would change and write nothing")
    p_update.set_defaults(func=update.run, needs_config=False)

    p_help = sub.add_parser(
        "help", parents=[help_opts],
        help="What to type, every command, or one command's syntax")
    p_help.add_argument("--config", help="Settings for role hints")
    p_help.add_argument("topic", nargs="?", default=None,
                        help="all, roles, or a command name")
    p_help.set_defaults(needs_config=False)

    sub.choices["setup"].add_argument("--connect-only", action="store_true", help="Stop after verifying and saving Jira")
    sub.choices["setup"].add_argument("--change", choices=("product", "workstream", "page", "register",
        "model", "role", "audience", "folder", "points", "wiki"), help="Review one setting")
    children = {}
    for action in sub._choices_actions:
        child = sub.choices.get(action.dest)
        if child is None:
            continue
        child._pm_blurb = action.help or ""
        children[action.dest] = child
    parser._pm_subs = children
    return parser


def configure_stdio():
    """Print UTF-8, including on a Windows console that is still cp1252.

    An arrow or a warning mark would otherwise abort the command mid-line.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except (AttributeError, OSError):
            pass
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def main():
    from core.diagnostics import explain
    try:
        _main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Check status before resuming.")
    except Exception as error:
        sys.exit(explain(error))


def _main(argv=None, *, journey=False, expected=None, selection=None):
    from core import render
    words = list(sys.argv[1:] if argv is None else argv)
    options = words[:words.index("--")] if "--" in words else words
    token = render.plain_mode.set(render.plain_mode.get() or "--plain" in options)
    try:
        return _dispatch(words, journey=journey, expected=expected, selection=selection)
    finally:
        render.plain_mode.reset(token)


def _dispatch(argv, *, journey, expected, selection):
    configure_stdio()
    parser = build_parser()
    words = list(sys.argv[1:] if argv is None else argv)
    options = words[:words.index("--")] if "--" in words else words
    advanced = "--advanced" in options
    # Help is local to this invocation, including nested Doctor calls. Stop
    # before required positionals, authentication or output initialization.
    if any(v in ("--help", "-h") for v in options):
        view = None
        hints = []
        explicit = None
        it = iter(options)
        for value in it:
            if value in ("--config", "--perspective"):
                arg = next(it, None)
                if value == "--config":
                    explicit = arg
                elif arg:
                    view = working.normalize(arg)
            elif value.startswith("--perspective="):
                view = working.normalize(value.partition("=")[2])
            elif value.startswith("--config="):
                explicit = value.partition("=")[2]
            elif not value.startswith("-"):
                hints.append(value)
        topic = next((v for v in hints if v != "help"), None)
        return _help(parser, topic, advanced, explicit, view)
    args = parser.parse_args(words)
    command = args.command
    for field in ("workstream", "product", "project"):
        value = getattr(args, field, None)
        if isinstance(value, str) and not all(part.strip() for part in value.split(",")):
            sys.exit("Empty scope. Choose a specific name or omit the filter.")
    chosen = selected_config(args)
    from commands import credentials, home
    if args.help_requested:
        return _help(parser, command, advanced, chosen)
    if command is None and not advanced and credentials.private():
        return _main(words + ["task"])
    if command == "overview":
        return home.run(chosen, args.perspective, journey=journey)
    args.selection = selection
    args.journey = journey
    if command in (None, "help"):
        return _help(parser, getattr(args, "topic", None), advanced, chosen, args.perspective)
    if advanced or args.advanced:
        sys.exit(f"pm {command} -h --advanced lists every flag.")
    if expected:
        from core import resources
        resources.check(chosen, expected)
    if command in ("task", "role", "preferences", "signin"):
        from commands import preferences
        from core import resources
        from commands import maintenance, role, tasks
        try:
            if command == "preferences":
                return preferences.run(preferences.profile(chosen), args)
            if command == "signin":
                path = resolve_config_path(chosen)
                return credentials.run(path, resources.revision(path), selection)
            if command == "role":
                if args.perspective:
                    sys.exit("Use role NAME --once for one overview.")
                return role.run(preferences.profile(chosen)["_config_path"], args)
            return tasks.run(chosen, args)
        except maintenance.Back as stop:
            if journey and stop.args == ("back",):
                raise
            if not stop.args:
                print("Stopped.")
            return
        except (KeyboardInterrupt, EOFError):
            print("Stopped the current step.")
            return
    if args.perspective:
        sys.exit("Use pm --perspective for one overview or pm setup --perspective to save.")
    if command == "setup":
        if args.change:
            args.guided = True
        setup.select_flow(args)
        if args.save_view and not args.path and chosen is None and "PM_CONFIG" not in os.environ:
            chosen = resolve_config_path(None)
    if command == "today" and args.number is not None:
        if args.guided or args.all or args.json or args.out:
            sys.exit("Use --do with a number, separately from daily output options.")
        args.command = command = "do"
    if command == "today" and args.guided:
        if not credentials.private() or any((args.json, args.plain, args.product, args.workstream,
                                             args.cached, args.refresh, args.all, args.out)):
            sys.exit("Open pm in a terminal without scope or output options.")
        return _main((["--config", chosen] if chosen else []) + ["task"])
    if command in ("init", "setup", "update") and (chosen or "PM_CONFIG" in os.environ):
        pin = resolve_config_path(chosen)
        update.user_config_path(pin)
        if command == "update":
            update.preflight(pin)
        elif not (command == "setup" and args.guided and not args.yes):
            if command == "setup" and (args.section == "model" or args.review):
                from pathlib import Path
                from core import config
                config.parse_config(Path(pin).read_bytes(), pin, local=True)
            else:
                load_config(pin, services=("jira",) if command == "setup" else None)
        if getattr(args, "path", None) and os.path.abspath(os.path.expanduser(args.path)) != pin:
            sys.exit("The selected configuration conflicts with --path. Choose one file.")
        args.path = pin
    if command == "update":
        args.config = getattr(args, "path", chosen)

    # init runs before any config discovery — it's what creates the config.
    if not getattr(args, "needs_config", True):
        return args.func(args)

    if getattr(args, "result_json", False):
        return _file_result(args, chosen, journey, expected)
    return _configured(args, chosen, journey, expected)


def _file_result(args, chosen, journey, expected):
    """Allow only operational diagnostics and a completed file result across this boundary."""
    from contextlib import redirect_stderr, redirect_stdout
    import json
    if getattr(args, "publish", False):
        sys.exit("Collect output paths separately from publishing.")
    args.plain = True
    print("Preparing local files. Check coverage before use.", file=sys.stderr, flush=True)
    try:
        # Normal handlers and adapters can print source text on either stream.
        with open(os.devnull, "w", encoding="utf8") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
            result = _configured(args, chosen, journey, expected)
            payload = json.dumps(result)
    except (SystemExit, Exception) as error:
        if getattr(args, "threshold_failed", False):
            message = "Readiness below threshold or coverage incomplete. Review the saved plan or report privately."
        else:
            message = "No confirmed result. Check settings, scope, access and output storage in a private terminal."
        print(message, file=sys.stderr)
        code = error.code if isinstance(error, SystemExit) else 1
        raise SystemExit(code if isinstance(code, int) and code else 1) from None
    if result["limited"]:
        warning = "Report source coverage is incomplete." if args.command == "report" else "Coverage incomplete."
        print(warning, "Check the original sources before using the files.", file=sys.stderr)
    if getattr(args, "knowledge_limited", False):
        print("Optional local knowledge may be incomplete. "
              "Check original sources if a local search finds nothing.", file=sys.stderr)
    print(payload)


def _configured(args, chosen, journey, expected):
    from commands import credentials, home
    command = args.command
    if command == "inbox" and args.action == "edit" and args.selection is not None:
        args.expected_note = args.selection
    if command == "maintenance" and args.action == "settings":
        from commands import preferences
        profile = preferences.profile(chosen)
        if expected and profile["_revision"] != expected:
            sys.exit("Settings changed. Open settings again.")
        return args.func(profile, args)
    private_read = command == "saved" and args.action != "actions" and not args.sprint
    if private_read or command == "note" or command == "inbox" and args.action in ("list", "edit", "drop"):
        from commands import preferences
        local_cfg = preferences.profile(chosen)
        if local_cfg.get("_starter"):
            if args.workstream or args.product:
                sys.exit("Connect the project before choosing a workstream.")
            if not preferences.automatic_local(local_cfg):
                sys.exit("Connect this custom profile first. No other inbox was selected.")
            return args.func(dict(local_cfg, _workstreams=[]), args)
    config_path = resolve_config_path(chosen)
    daily_screen = (command == "today" and not any((args.json, args.plain, args.product, args.workstream,
            args.cached, args.refresh, args.all, args.out)) and credentials.private())
    recover = (command == "doctor" and args.guided and not getattr(args, "yes", False)
               and not getattr(args, "json", False))
    result_json = getattr(args, "result_json", False)
    read = (not journey and credentials.private() and not result_json
            and (command in ("today", "daily", "me", "show", "changes", "assess", "ready", "triage")
                 or command == "knowledge" and args.action in ("ask", "search", "show"))
            and not any(getattr(args, option, False) for option in
                        ("json", "plain", "yes", "dry_run", "scheduled", "publish", "apply", "out", "save")))
    local = private_read or command in ("note", "schedule") or command == "inbox" and args.action in ("list", "edit", "drop") and not args.suggest
    if local or command == "knowledge" and args.action == "resume" and not args.value:
        from pathlib import Path
        from core import config
        cfg = config.parse_config(Path(config_path).read_bytes(), config_path, local=True)
    else:
        from core import config
        services = knowledge.services(args) if command == "knowledge" else config.services(command, args)
        cfg = (credentials.load(config_path, resume_read=read, services=services)
               if recover or read else load_config(config_path, services=services))
    if cfg is None:
        return
    if expected and cfg.get("_revision") != expected:
        sys.exit("Settings changed during selection. Review the task again.")
    cfg["_journey"] = journey
    cfg["_selection"] = ("--config" if chosen else "PM_CONFIG" if "PM_CONFIG" in os.environ
                         else "working folder" if config_path == os.path.abspath("config.yaml")
                         else "home" if config_path == os.path.expanduser(config_file()) else "installation")
    if (not journey and not result_json and command in ("ready", "refine", "daily", "me", "changes", "triage", "today", "show")
            and credentials.private() and not getattr(args, "json", False) and not getattr(args, "yes", False)):
        role = working.resolve(cfg)
        if role.active:
            print(role.reminder(cfg))
    # Knowledge verifies source permissions without the operational fetch/model caches.
    if cfg.get("local_only") and not cfg.get("jira") and not local:
        sys.exit("This task needs a project. Open pm and choose\n  Connect Jira or change scope and sources")
    if command == "knowledge":
        with progress.running():
            return knowledge.run(cfg, args)
    if daily_screen and not cfg["workstreams"]:
        return home.run(chosen, journey=journey)
    if not cfg["workstreams"] and command not in (
            "assess", "coverage", "doctor", "workstreams", "products", "note", "inbox", "schedule", "show", "me", "saved", "maintenance"):
        sys.exit("This command needs a workstream. Use pm assess for the project "
                 "or pm setup --guided to add a workstream.")
    # `pm workstreams add/remove` edits this file, and every command mentions it
    # when something is misconfigured, so keep the resolved path to hand.
    cfg["_config_path"] = config_path

    if getattr(args, "cached", False) and getattr(args, "refresh", False):
        sys.exit("Choose one of --cached or --refresh, not both.")
    cache_mode = "default"
    if getattr(args, "refresh", False):
        cache_mode = "refresh"
    elif getattr(args, "cached", False):
        cache_mode = "cached"
    fetch_cache.attach(cfg, mode=cache_mode)
    model_core.attach(cfg, mode=cache_mode)

    # Narrow the workstreams once, centrally, so every command respects
    # --product and --workstream without needing its own logic. Commands
    # read the result from cfg['_workstreams'].
    selected = filter_workstreams(cfg, getattr(args, "workstream", None))
    product_sel = getattr(args, "product", None)
    action = getattr(args, "action", None)
    skip_product_filter = (
        args.command in ("note", "publish", "schedule")
        or (args.command in ("workstreams", "products")
            and action in ("add", "remove"))
        or (args.command == "inbox" and action in ("edit", "create", "drop"))
        or (args.command == "brief" and getattr(args, "debrief", None))
        or (args.command == "lint"
            and (getattr(args, "snooze", None)
                 or getattr(args, "accept", None)
                 or getattr(args, "assign", None)))
    )
    if product_sel and not skip_product_filter:
        selected = filter_by_product(cfg, selected, product_sel)
    if not selected and (product_sel and not skip_product_filter or getattr(args, "workstream", None)):
        sys.exit("No work in this selection. Check the product or workstream.")
    cfg["_workstreams"] = selected
    # A named workstream can be the only member of a product. The list alone
    # cannot distinguish that choice from a request for the entire product.
    cfg["_workstream_filter"] = bool(getattr(args, "workstream", None))
    if command in ("report", "changes") or command == "release-notes" and args.since:
        config.check_sources(cfg, report=command == "report")
    if command == "report" and args.publish and publish.settings(cfg)["confluence_enabled"]:
        config.require(cfg, "confluence")

    scope_bits = []
    if product_sel and not skip_product_filter:
        names = [s.strip() for s in product_sel.split(",") if s.strip()]
        scope_bits.append("product " + ", ".join(names))
    if getattr(args, "workstream", None):
        scope_bits.append(", ".join(w["abbrev"] for w in selected))
    reports_scope = command in ("today", "changes") and not getattr(args, "number", None)
    if scope_bits and not result_json and (not reports_scope or getattr(args, "json", False)):
        # Keep stdout to the JSON alone when a command prints JSON.
        print(f"(scope: {' / '.join(scope_bits)})\n",
              file=sys.stderr if getattr(args, "json", False) else sys.stdout)

    with progress.running():
        value = args.func(cfg, args)
    if result_json:
        return dict(args.result, scope=[w["abbrev"] for w in selected])
    return value


def _help(parser, topic, advanced, explicit, perspective=None):
    subs = parser._pm_subs
    from core.next_steps import command
    pin = explicit if explicit is not None else os.environ.get("PM_CONFIG")
    if pin is None and os.path.isfile("config.yaml"):
        from core.migrations import bundled_template_path
        if not os.path.samefile("config.yaml", bundled_template_path()):
            pin = "config.yaml"
    elif pin is None and os.path.isfile(os.path.expanduser(config_file())):
        pin = config_file()
    prefix = command({"_config_path": os.path.expanduser(pin)}, "") if pin else "pm"
    if topic == "all" or not topic and advanced:
        page = helptext_core.all_page(subs)
    elif topic == "roles":
        page = helptext_core.roles_page(prefix)
    elif topic in ("planning", "refinement", "meeting", "meetings", "tasks"):
        from commands import tasks
        page = tasks.help_page(topic, prefix)
    elif topic:
        if topic not in subs:
            sys.exit(f"Unknown command {topic}. Run: pm help all")
        page = helptext_core.command_page(subs[topic], topic, advanced, prefix=prefix)
    else:
        page = helptext_core.discovery_page(perspective or _optional_role(explicit), subs, prefix)
    print(page, end="")


if __name__ == "__main__":
    main()
