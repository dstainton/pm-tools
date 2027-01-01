"""Read-only presentation of the local knowledge and refresh snapshots."""
from datetime import datetime, timedelta, timezone
import re

from core import diagnostics, health, knowledge, knowledge_sources, next_steps, terminal
from commands import knowledge_inventory


_OPERATIONS = {
    "confluence_root": "Finding the starting page or folder",
    "confluence_register": "Finding a register",
    "confluence_membership": "Checking page membership",
    "confluence_space": "Searching a space",
    "confluence_descendants": "Listing pages below a page or folder",
    "confluence_page": "Reading page content",
    "confluence_page_v2": "Checking the published page with API v2",
    "confluence_comments": "Reading page comments",
    "jira_search": "Searching a project",
    "jira_membership": "Checking workstream membership",
    "jira_details": "Reading issue details",
    "jira_batch": "Checking issues and history in batches",
    "jira_comments": "Reading issue comments",
    "jira_history": "Reading issue history",
}


def failed_read(state):
    """Safe for both the immediate sync result and the saved status."""
    operation = _OPERATIONS.get(state.get("operation"))
    code = state.get("http_status")
    if operation:
        yield "Failed operation | " + operation
    if type(code) is int and 300 <= code <= 599:
        yield f"HTTP status | {code}"
    elif operation and state.get("cause") == "unknown":
        yield "HTTP status | Unavailable"
    if operation and state.get("stalls") == 2 and state.get("recovery") == "continue":
        yield "Two attempts without progress. Automatic continuation pauses at three."


def _utc(value, *, retry=False):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo:
            stamp = stamp.astimezone(timezone.utc)
            if retry:
                if stamp.microsecond:
                    stamp += timedelta(seconds=1)
                return stamp.strftime("%Y-%m-%d %H:%M:%S UTC")
            return stamp.strftime("%Y-%m-%d %H:%M UTC")
    except (AttributeError, ValueError, OverflowError):
        pass
    return "Unknown"


def _duration(seconds):
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return " ".join(f"{n} {unit}" for n, unit in ((hours, "h"), (minutes, "min"), (seconds, "s")) if n) or "0 s"


def _details(source, state):
    if state.get("started"):
        yield "Scan began | " + _utc(state["started"])
        yield "Last full scan began | " + _utc(state.get("last_full"))
        yield "Verification deadline | " + _utc(state.get("expires"))
        if "duration_seconds" in state:
            yield "Time from scan start | " + _duration(state["duration_seconds"])
        if source in knowledge.SOURCES:
            yield from knowledge_inventory.details(source, state)
        else:
            yield "Records | " + ", ".join(f"{state.get(key, 0)} {label}" for key, label in (
                ("committed", "saved"), ("indexed", "indexed"), ("unchanged", "unchanged"),
                ("unindexed", "unindexed"), ("uncommitted", "uncommitted")))
            yield f"Inventory pages saved | {state.get('pages', 0)}"
    if state.get("files"):
        yield "Folder coverage | " + ", ".join(
            f"{n} {key.replace('_', ' ')}" for key, n in state["files"].items() if type(n) is int)
    if state.get("restarted"):
        yield "The folder inventory changed and restarted once."
    if state.get("resolved_live"):
        yield f"Live checks reconciled | {state['resolved_live']}"
    if state.get("recovered") and not state.get("held"):
        yield "Collection verified again."


def _problems(source, state, decision):
    cause = state.get("cause")
    if cause:
        yield from failed_read(state)
        stage = state.get("stage") or "collection"
        if cause == "unknown" and (problem := knowledge.http_problem(state.get("http_status"))):
            yield "Problem | " + problem
        elif cause in ("connection", "denied", "timeout"):
            issue = {"connection": "Connection failed", "timeout": "Service timed out", "denied": "Access denied"}[cause]
            yield f"Problem | {issue} during the {stage} check."
            if source.startswith("files:") and cause == "denied":
                yield "Check local availability and folder permissions."
        elif source.startswith("files:") and cause == "storage":
            yield "Check free space on the drive holding the private index before continuing."
        elif source.startswith("files:") and cause == "record":
            if state.get("inventory_changed") or state.get("restarted"):
                yield "Problem | Folder contents changed. Wait for a stable copy."
            else:
                yield "Problem | Check the folder settings and collection limits."
        else:
            problem = {"cancelled": "Check cancelled.", "busy": "The local store is busy. Try again later."}.get(
                cause, diagnostics.MESSAGES.get(cause, diagnostics.MESSAGES["unknown"]))
            yield f"Problem | {stage.capitalize()} check. {problem}"
    if state["status"] == "settings changed":
        yield "The connection or approved scope changed. Review settings before collecting."
    if decision == "wait":
        until = max(state.get("live_wait") or "", state.get("retry_at") or "")
        yield "Service wait | Do not retry before " + _utc(until, retry=True)
    elif knowledge.scheduled_review(state, decision):
        stalls = state.get("stalls", 0)
        if stalls >= 3:
            reason = f"{stalls} attempts without progress."
        elif state.get("restart_required"):
            reason = "A restart requires review."
        elif state["status"] == "restricted":
            reason = "Access could not be verified."
        else:
            reason = "The unfinished scan expired."
        yield "Automatic continuation paused | " + reason
        if state["status"] == "stale" and (stalls >= 3 or state.get("restart_required")):
            yield "The unfinished scan also expired."
    elif state.get("inventory_changed"):
        yield "Folder contents changed. A scheduled refresh can restart this inventory once."
    elif state["status"] == "partial":
        if state.get("managed"):
            yield "Progress saved. Continue before " + _utc(state.get("expires")) + "."
        else:
            yield "Page limit reached. The next eligible run can resume from the saved page."
    elif decision == "continue":
        yield "The next eligible run can resume this scan."
    if state.get("decline"):
        yield state["decline"]
    if state.get("confirmed_missing"):
        yield "Missing items also absent from full verification. Copies remain unavailable."
    if state.get("unindexed"):
        yield f"Records without a search index | {state['unindexed']}"
    files = state.get("files") or {}
    if files.get("descendants_unknown"):
        yield "Contents of skipped folders unknown."
    if files and (files.get("skipped_files") or files.get("skipped_directories")
                  or state["status"] == "complete" and not state.get("indexed")):
        yield "Limited folder coverage. Check originals before drawing conclusions."
    if state.get("held"):
        from core import live_recovery
        counts = [f"{n} {live_recovery.LABELS.get(code, 'unverified')}"
                  for code, n in state.get("live_causes", {}).items()]
        yield f"Unresolved live checks | {state['held']}. Affected evidence withheld."
        if counts:
            yield "Live check results | " + ", ".join(counts)
        if state.get("direct_required"):
            yield f"Individual checks required | {state['direct_required']}"
    if not state.get("managed"):
        yield from state.get("limitations", [])


def _recovery(source, state, decision, configured):
    """Choose a route from the same evidence the refresh planner sees."""
    if source not in configured:
        yield "Check the active profile and approved sources in guided Doctor.", "doctor --guided"
        return
    if decision == "wait":
        return
    cause = state.get("cause")
    folder = source.startswith("files:")
    name = source[6:] if folder else source.capitalize()
    if folder and not re.fullmatch(r"[\w.][\w .-]*", name):
        yield "Review the approved folder name and location in guided Doctor.", "doctor --guided"
        return
    if folder and (cause in ("denied", "missing", "connection", "unknown") or state.get("restart_required")
                   or state["status"] == "restricted"
                   or state["status"] == "complete" and state.get("files") and health.limitation(state)):
        yield (f"Check that {name} is available offline and readable. Inspect folder metadata.",
               f"knowledge diagnose --folder '{name}'")
    if not folder and cause in ("connection", "timeout", "login", "denied", "missing", "server"):
        yield "Check network access, sign-ins, and service connections.", "doctor"
    if state.get("held"):
        yield "Review outstanding live checks in guided Doctor.", "doctor --guided"
        return
    if folder and cause == "storage" and decision == "continue":
        yield f"After checking storage, continue the scan for {name}.", f"knowledge sync --folder '{name}' --continue"
        return
    transient = not folder and cause in ("connection", "timeout") and decision == "continue"
    if (knowledge.scheduled_review(state, decision) or decision in ("restart", "settings")
            or state.get("decline") or cause and cause != "cancelled" and not transient):
        yield ("After fixing the problem, choose Verify a source in guided Doctor. "
               "Review each check before approval.", "doctor --guided")
        return
    scope = f"--folder '{name}'" if folder else "--source " + source
    if decision == "continue" and not state.get("finished"):
        when = "After checking the connection" if transient else "If approved"
        yield f"{when}, resume the unfinished check for {name}.", f"knowledge sync {scope} --continue"
    elif decision == "expired" or state["status"] == "not collected":
        yield f"If approved, collect and index {name} locally.", f"knowledge sync {scope}"
    elif health.limitation(state) and not folder:
        yield "Review gaps and outstanding checks in guided Doctor.", "doctor --guided"


def _folder_counts(state, details):
    files = state.get("files") or {}
    managed = state.get("managed")
    if state.get("prior_available"):
        yield f"Last verified index | {state['prior_indexed']:,} files"
        yield "Search rechecks each match. Pending changes stay hidden."
    if managed and "discovered" in state:
        yield f"Files | {state['discovered']:,} eligible, {state['scanned']:,} checked"
        if "rechecked" in state:
            yield f"Rechecking folder contents | {state['rechecked']:,} eligible files found so far"
        changes = state.get("file_changes", {})
        if state.get("finished") or changes:
            label = "Changes" if state.get("finished") else "Waiting for verification"
            yield (f"{label} | {changes.get('new', 0):,} new, {changes.get('updated', 0):,} updated, "
                   f"{changes.get('unchanged', 0):,} unchanged")
        if state.get("removed"):
            yield f"Removed from this index | {state['removed']:,}"
    if not details and (not managed or state.get("finished")):
        counts = [f"{state[key]:,} {label}" for key, label in (
            ("committed", "saved"), ("indexed", "indexed"), ("unchanged", "unchanged"))
            if type(state.get(key)) is int and (not managed or key != "unchanged")]
        if counts:
            yield "Files in this scan | " + ", ".join(counts)
    if files and (not details or managed):
        skipped = files.get("skipped_files", 0)
        folders = files.get("skipped_directories", 0)
        if managed and not state.get("finished"):
            skipped += state.get("excluded", 0)
        yield (f"Skipped | {skipped:,} {'file' if skipped == 1 else 'files'}, "
               f"{folders:,} {'folder' if folders == 1 else 'folders'}")
        labels = [("online_only", "Online-only files skipped"), ("size", "Files over the size limit")]
        if managed:
            labels.extend([("unsupported", "Unsupported file types"), ("intentional", "Excluded by settings"),
                           ("uncertain", "Local availability unverified"), ("unreadable", "Could not extract text")])
        for key, title in labels:
            count = state.get("excluded", 0) if key == "unreadable" else files.get(key, 0)
            if count:
                yield f"{title} | {count:,}"
        if managed and state.get("skips", {}).get("special or linked file"):
            yield f"Special or linked files | {state['skips']['special or linked file']:,}"


def show(cfg, args, data):
    coverage = data["coverage"]
    configured = set(knowledge_sources.configured(cfg))
    width = terminal.capabilities(args).width
    complete = sum(s["status"] == "complete" for s in coverage.values())
    stale = sum(s["status"] == "stale" for s in coverage.values())
    details = getattr(args, "details", False)
    lines = ["KNOWLEDGE " + args.action.upper()]
    job = data.get("refresh")
    if job:
        label = "Last refresh finished" if job.get("finished") else "Last refresh started"
        lines.extend([f"  {label} | {_utc(job.get('finished') or job.get('started'))}",
                      "  Refresh result | " + job["result"].capitalize()])
    elif args.action == "status":
        lines.append("  No refresh attempt recorded.")
    if data.get("message"):
        lines.append("  " + data["message"])
    if "database_bytes" in data:
        lines.append(f"  Local database, all sources | {data['database_bytes'] / 1048576:,.2f} MiB")
    if args.source:
        lines.append("  Selected source | " + args.source)
    lines.append(f"  Sources | {len(coverage)} shown, {complete} complete, {stale} stale")
    if not coverage and not data.get("metadata_only_folders"):
        lines.append("  No sources to show for this selection.")
    elif complete < len(coverage):
        message = ("Coverage incomplete. Only verified results can appear."
                   if any(s.get("prior_available") for s in coverage.values())
                   else "Coverage incomplete. Unverified sources are withheld.")
        lines.extend(["", "  LIMITATIONS", "    " + message])
    steps = []
    for source, state in coverage.items():
        decision = knowledge.recovery(state)
        title = "FOLDER | " + source[6:] if source.startswith("files:") else source.upper()
        lines.extend(["", title, "  Status | " + state["status"].capitalize(),
                      "  Last successful check | " + _utc(state.get("finished") or state.get("last_complete"))])
        if state.get("activity"):
            lines.append(("  " + state["activity"].capitalize() + ". " + state.get("detail", "")).rstrip())
        if source not in configured:
            lines.append("  Outside the current configuration. Check the selected profile.")
        if state.get("mode"):
            lines.append("  Collection | " + state["mode"].capitalize())
        lines.extend("  " + line for line in _problems(source, state, decision))
        if source in knowledge.SOURCES and state.get("started"):
            lines.extend("  " + line if line else "" for line in knowledge_inventory.inventory(
                source, state, width - 2 if width else None, details, _duration, _utc))
        if source.startswith("files:") and state.get("started"):
            lines.extend("  " + line for line in _folder_counts(state, details))
        if details:
            if state.get("started"):
                lines.extend(["", "  SCAN DETAILS"])
            lines.extend("    " + line if line else "" for line in _details(source, state))
        steps.extend(_recovery(source, state, decision, configured))
    if data.get("metadata_only_folders"):
        lines.extend(["", "ONEDRIVE | MANUAL CHECKS ONLY",
                      "  Collection, scheduled scans and search are disabled.",
                      "  Open guided Doctor and choose Explain skipped documents to check availability."])
        lines.extend("  " + name for name in data["metadata_only_folders"])
    lines = [terminal.safe_text(line) for line in lines]
    if steps:
        lines.extend(["", "RECOVERY OPTIONS"])
        # Put local diagnostics before the guided verification prompt.
        for purpose, operation in sorted(dict.fromkeys(steps), key=lambda step: step[1] == "doctor --guided"):
            for line in next_steps.recovery(cfg, purpose, operation):
                if "  " + line not in lines:
                    lines.append("  " + line)
    if not details and any(s.get("started") for s in coverage.values()):
        scope = " --source " + args.source if args.source else ""
        lines.extend(["", "SCAN DETAILS"])
        lines.extend("  " + line for line in next_steps.recovery(
            cfg, "Review scope counts, timing and verification deadlines.",
            "knowledge status" + scope + " --details"))
    print("\n".join(terminal.display(line, width) for line in lines))
