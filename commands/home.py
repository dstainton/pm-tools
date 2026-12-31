"""Read-only, non-interviewing terminal entry. No operational caches or live reads."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import NamedTuple

from core import blocked, config, jira_time, knowledge, knowledge_sources, migrations, paths
from core.next_steps import command, suggest

VIEWS = {
    "mixed": ("Shared overview", "Build today's numbered actions", "today"),
    "pm": ("Product manager", "Review commitments and decisions", "report --facts --audience pm"),
    "analyst": ("Business analyst", "Check readiness rules and gaps", "ready"),
    "scrum-master": ("Scrum Master", "Check sprint movement and impediments", "daily"),
    "developer": ("Developer", "Check my assigned work", "me"),
    "service-designer": ("Service designer", "Review service changes", "report --facts --audience service-designer"),
}


def _registers(cfg, pages):
    from core import registers
    lines = []
    for kind in ("decision", "risk"):
        configured = {reg["name"]: reg for reg in registers.settings(cfg) if reg["type"] == kind}
        if not configured:
            continue
        states = []
        for page in pages:
            for match in page.get("registers", []):
                if match["type"] == kind and match["name"] in configured:
                    status = registers.status_of(dict(fields=page.get("properties"), labels=page.get("labels")),
                                                 configured[match["name"]])
                    states.append(registers.disposition(kind, status))
        if states:
            lines.append(f"{kind.title()} register matches: {states.count('outstanding')} outstanding, "
                         f"{states.count('unknown')} unknown of {len(states)}.")
        else:
            lines.append(f"No {kind} register matches reviewed. Status unknown.")
    return lines


def _jira_detail(cfg, view, rows, items, active, start, observed):
    from core import dependencies, sources
    if view == "analyst":
        from commands import lint
        rules = cfg.get("lint") or {}
        if not rules.get("require_acceptance_criteria", True):
            return ["The acceptance criteria check is switched off."]
        types = {t.casefold() for t in rules.get("story_types", ["story", "bug"])}
        checked = missing = unavailable = 0
        for row, meta in zip(rows, items):
            if meta["locator"]["kind"] != "issue" or meta.get("status_category") not in ("new", "indeterminate"):
                continue
            if (meta.get("issue_type") or "").casefold() not in types:
                continue
            issue = json.loads(row["raw"])
            fields = issue["fields"]
            ac = cfg["jira"].get("acceptance_criteria_field")
            if "description" not in fields or ac and ac not in fields:
                unavailable += 1
                continue
            parsed, = sources.fetch_jira_detailed(cfg["jira"], None, raw_issues=[issue])
            checked += 1
            missing += not lint._has_criteria(parsed)
        return [f"Acceptance gaps flagged among {checked} eligible issues checked: {missing}.",
                f"Unavailable inputs: {unavailable}. Full readiness requires a separate check."]
    if view == "scrum-master":
        movement = 0
        for row, meta in zip(rows, items):
            if meta["locator"]["kind"] != "event":
                continue
            stamp = jira_time.normalized(meta.get("event_at"))
            if stamp and "T" in stamp and start <= datetime.fromisoformat(stamp) <= observed:
                movement += sum(c["field"].casefold() == "status" for c in json.loads(row["raw"])["items"])
        return [f"Status transitions observed in 24h to scan start: {movement}.",
                "Sprint goal and membership require a live check."]
    if view in ("pm", "developer"):
        linked = sum(any(dependencies._blocked_by(link, cfg) for link in sources.issue_links(r.get("links") or []))
                     for r in active)
        return [f"Open issues with blocker links: {linked}. Check the other end."] + (
            ["Assignment unverified."] if view == "developer" else [])
    return []


class _Step(NamedTuple):
    purpose: str
    operation: str
    urgent: bool = False
    pause: bool = False


def _continuation(source, state, has_records):
    """Select a read or review from the same state used by the sync planner."""
    label = "Jira" if source == "jira" else "Confluence"
    decision = knowledge.recovery(state)
    status = state["status"]
    sync = f"knowledge sync --source {source}"
    check = f"knowledge status --source {source}"
    if decision == "wait":
        return _Step(f"Wait for {label} before retrying. Check the service delay", check, urgent=True, pause=True)
    if decision in ("restart", "intervene") or decision == "expired" and not state.get("finished"):
        return _Step(f"Review the interrupted {label} scan before restarting. Choose Verify a source", "doctor --guided", urgent=True)
    if decision == "access":
        return _Step(f"Check {label} access with the source owner and review sign-in", "doctor --guided", urgent=True, pause=True)
    if decision == "settings":
        return _Step(f"Review changed {label} settings and authorization", "doctor --guided", urgent=True, pause=True)
    if state.get("held"):
        return _Step(f"Review outstanding {label} live checks", "doctor --guided", urgent=True)
    if decision == "continue" and not state.get("finished"):
        return _Step(f"Continue unfinished {label} verification", sync + " --continue", urgent=True)
    if decision == "expired":
        return _Step(f"Refresh expired {label} verification if approved", sync, urgent=True)
    if status == "not collected":
        return _Step(f"If approved, index {label} locally for next visit", sync)
    if not has_records or state.get("decline") or state.get("limitations") or state.get("full_due"):
        return _Step(f"Check {label} coverage and omissions", check)
    return None


def _findings(db, cfg, source, view, state):
    label = "Jira" if source == "jira" else "Confluence"
    if state["status"] != "complete" or not state.get("finished"):
        reason = state["status"]
        if reason not in ("not collected", "stale", "settings changed", "unavailable"):
            reason = "verification incomplete"
        return [f"{label} unavailable ({reason})."], False
    observed = datetime.fromisoformat(state["started"]).astimezone(timezone.utc)
    start = observed - timedelta(days=1)
    lines = [f"{label} verification began {observed:%Y-%m-%d %H:%M UTC}."]
    if state.get("held"):
        lines.append(f"Outstanding live checks: {state['held']}. Affected evidence withheld.")
    if state.get("decline"):
        lines.append("Inventory decreased. Counts may be incomplete.")
    if state.get("limitations"):
        lines.append("Coverage limits apply.")
    # Same visibility boundary as knowledge.retrieve, no text, credentials or IDs displayed.
    include_raw = source == "jira"
    rows = db.execute("""SELECT metadata, CASE WHEN ? THEN raw END AS raw
                         FROM evidence WHERE source=? AND generation=?
                         AND visibility='organizational' LIMIT 101""",
                      (include_raw, source, knowledge._scan(db, cfg, source)["generation"])).fetchall()
    if len(rows) > 100:
        lines.append("Sample only. First 100 eligible records, including history.")
    items = [json.loads(row[0]) for row in rows[:100]]
    kind = "issue" if source == "jira" else "page"
    records = [item for item in items if item["locator"]["kind"] == kind]
    if not records:
        return lines + [f"No {kind} observations here. Activity unknown."], False
    if source == "jira":
        for row, item in zip(rows, items):
            if item["locator"]["kind"] == "issue":
                fields = json.loads(row["raw"])["fields"]
                item["_labels_unavailable"] = not isinstance(fields.get("labels"), list)
        active = [r for r in records if r.get("status_category") in ("new", "indeterminate")]
        marks = sum(blocked.is_blocked(r, cfg) for r in active)
        unknown = len(records) - len(active) - sum(r.get("status_category") == "done" for r in records)
        lines.append(f"Outstanding in {len(records)} issues reviewed: {len(active)} open, {marks} marked blocked.")
        missing = sum(blocked.unavailable(r, cfg) for r in active)
        if missing:
            lines.append(f"Blocker check unavailable for {missing} open issues.")
        elif not any(blocked.names(cfg)):
            lines.append("Blocker markers disabled.")
        if unknown:
            lines.append(f"Unknown status category on {unknown}.")
        lines.extend(_jira_detail(cfg, view, rows, items, active, start, observed))
    elif view in ("pm", "mixed", "service-designer"):
        lines.extend(_registers(cfg, records))
    stamps = [jira_time.normalized(r.get("updated_at")) for r in records]
    dates = [datetime.fromisoformat(s) for s in stamps if s and "T" in s]
    count = sum(start <= d <= observed for d in dates)
    lines.append(f"Latest {kind} edits in 24h to scan start: {count} of {len(records)}.")
    if len(dates) != len(records):
        lines.append(f"Missing exact edit dates: {len(records)-len(dates)}.")
    return lines, True


def snapshot(cfg, view):
    path = Path(paths.local_dir(cfg)) / "knowledge.sqlite"
    sources = [s for s in knowledge_sources.configured(cfg) if s in knowledge.SOURCES]
    if view == "service-designer":
        sources.reverse()
    if path.is_symlink():
        raise ValueError
    if not path.is_file():
        return ["No verified local overview available."], [
            _continuation(source, {"status": "not collected"}, False) for source in sources]
    # The product uses rollback journals. Avoid opening a WAL database, which
    # can create shared-memory files even for a read-only connection.
    with path.open("rb") as f:
        if f.read(20)[18:20] != b"\x01\x01":
            raise ValueError
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.1)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        lines = []
        actions = []
        for source in sources:
            state = knowledge.status(db, cfg, [source])[source]
            facts, ok = _findings(db, cfg, source, view, state)
            lines.extend(facts)
            step = _continuation(source, state, ok)
            if step:
                actions.append(step)
        if not knowledge._unchanged(cfg):
            raise ValueError
        return lines, actions


def run(explicit, perspective=None, *, journey=False):
    from core import working
    pin = explicit if explicit is not None else os.environ.get("PM_CONFIG")
    candidates = [Path(pin).expanduser()] if pin is not None else [
        Path("config.yaml"), Path(paths.config_file()).expanduser()]
    path = next((p for p in candidates if os.path.lexists(p)), None)
    if path is None:
        if pin is not None:
            sys.exit("Selected settings missing. Check --config or PM_CONFIG. No fallback used.")
        if journey:
            print("No project connected. In pm, choose\n  Connect Jira or change scope and sources")
            return
        print("Find and complete a task with pm task.")
        print("No project connected. You can read a reviewed report without setup.\n"
              "To work with Jira, have your approved project link ready.\n"
              "Connect and review before saving\n  pm setup --guided\n"
              "Explore offline commands\n  pm help")
        return
    profile = {"_config_path": str(path), "_journey": journey}
    try:
        if not path.is_file():
            raise ValueError
        raw = path.read_bytes()
        template = Path(migrations.bundled_template_path())
        if migrations.is_starter(raw):
            print("Sample settings only. No personal project verified.")
            if path.resolve() == template.resolve():
                print("Leave the installation folder and run pm from your home folder.")
            else:
                suggest(profile, "Connect a project", "setup --guided")
            return
        cfg = config.parse_config(raw, str(path), services=config.STATUS)
        if cfg.get("local_only") and not cfg.get("jira"):
            print(working.NAMES[working.resolve(cfg, perspective).effective])
            print("No project connected. Choose Return to saved work for your notes.")
            return
        if any(not cfg["jira"].get(k) or "<YOUR_" in str(cfg["jira"][k])
               for k in ("base_url", "api_token", "email")):
            raise ValueError
        projects = knowledge_sources.projects(cfg)
        role = working.resolve(cfg, perspective)
        view = role.effective
        title, purpose, action = VIEWS[view]
    except config.MissingCredential:
        local = config.parse_config(raw, str(path), local=True)
        role = working.resolve(local, perspective)
        print(working.NAMES[role.effective])
        if role.cover and not perspective:
            print(role.reminder(local))
        print("Connection saved. A credential is unavailable. No evidence shown.")
        if journey:
            print("In Manage settings and connections, choose Check, replace, or remove a sign-in.")
        else:
            suggest(profile, "Restore sign-in privately", "doctor --guided")
        return
    except (Exception, SystemExit):
        sys.exit("Selected settings incomplete or invalid. Check the file or restore a backup. "
                 "No other settings used. Offline commands: pm help")
    if role.cover and not perspective:
        print(role.reminder(cfg))
    if not journey and cfg.get("learn_commands", True):
        route = command(profile, "task")
        if pin is None:
            print("Choose a task or change working role with pm task in this folder.")
        elif route:
            print("Choose a task or change role (pm task)\n" + route)
        else:
            print("Use pm task with the same selected profile and folder.")
    profile.update(cfg)
    profile["_config_path"] = str(path)
    streams = len(cfg["workstreams"])
    print(f"{title} | All configured Jira projects ({len(projects)}) | Workstreams {streams}")
    # Read existing reminder flags only. The normal inbox path helper creates storage.
    try:
        file = Path(paths.shared_dir(cfg)) / "inbox.json"
        if file.is_file() and not file.is_symlink() and file.stat().st_size < 2_000_000:
            notes = json.loads(file.read_text(encoding="utf-8"))["notes"]
            count = sum(bool(n.get("follow_up")) and not n.get("dropped") for n in notes)
            if count:
                print(f"Open reminders: {count}. Choose Saved work in private.")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("Reminder count unavailable.")
    print("Saved scope only. No live check or comparison since your last visit.")
    if view == "service-designer" and "confluence" not in knowledge_sources.configured(cfg):
        print("No Confluence scope. Service documents and approvals may be missing.")
    if not streams:
        if cfg.get("products"):
            print("Product saved. No workstream assigned yet.")
        else:
            print("Project saved. Assessment and grouping are optional.")
    if cfg.get("file_roots"):
        print("Folder evidence excluded. Access needs a private check.")
    try:
        lines, steps = snapshot(cfg, view)
    except (Exception, SystemExit):
        lines, steps = ["Local coverage unavailable. Check storage and settings."], [_Step("Review storage", "doctor --guided", urgent=True)]
    print(*lines, sep="\n")
    primary = [_Step(purpose, action)] if streams else [_Step("Assess the connected project", "assess")]
    if any(step.pause for step in steps):
        primary = []
    ordered = [step for step in steps if step.urgent] + primary + [step for step in steps if not step.urgent]
    if not streams:
        ordered.append(_Step("Add a workstream", "setup --guided"))
    if not steps:
        ordered.append(_Step("Review coverage and omissions", "knowledge status"))
    ordered.append(_Step("Change roles or return here", "help roles"))

    # Both sources may require the same Doctor visit. Keep each reason.
    choices = {}
    for step in ordered:
        choices.setdefault(step.operation, []).append(step.purpose)
    if not cfg.get("learn_commands", True):
        for reasons in list(choices.values())[:2]:
            print(". ".join(reasons) + ".")
        return
    if not command(profile, "help"):
        if paths.depends_on_folder(profile):
            print("Storage is relative. Return to the original folder with this profile.")
        else:
            print("Keep this profile and scope. Use pm help for syntax.")
        for reasons in list(choices.values())[:2]:
            print(". ".join(reasons) + ".")
        return
    for operation, reasons in list(choices.items())[:3]:
        suggest(profile, ". ".join(reasons), operation)
