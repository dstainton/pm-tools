"""Collective checks against an existing, independently collected generation."""
import json

from core import http, jira_refresh, knowledge as k, knowledge_sources, live
from core.diagnostics import InputError, classify


LABELS = {
    "changed": "new or changed evidence", "denied": "access denied", "login": "sign-in failed",
    "missing": "missing or inaccessible", "timeout": "timed out", "connection": "connection failed",
    "rate": "rate limited", "server": "service unavailable", "record": "incomplete response",
    "pagination": "incomplete pages", "ambiguous": "uncertain batch", "omitted": "omitted from batch",
    "unreached": "not reached", "cancelled": "cancelled", "overlap": "overlapping checks",
    "lag": "inventory behind or incomplete", "older": "older response", "conflict": "different revisions",
    "disputed": "repeated disagreement", "scope": "scope unverified", "moved": "issue moved",
    "returned": "available again in inventory", "identity": "identity changed", "budget": "request limit reached", "legacy": "earlier check",
}
VERIFY = {"changed", "missing"}


def summary(source, state):
    causes = state.get("live_causes", {})
    counts = ", ".join(f"{count} {LABELS.get(code, 'unverified')}" for code, count in causes.items())
    message = f"{source} has {state['held']} unresolved live checks. "
    if counts:
        message += counts.capitalize() + ". "
    if state["status"] != "complete":
        return message + "Source withheld. Finish source verification in guided Doctor."
    message += "Affected evidence withheld. Other verified records remain usable. "
    if state.get("live_wait"):
        return message + "Wait until " + state["live_wait"] + " before retrying."
    if "budget" in causes:
        message += "Continue in Doctor. For a very large item increase --pages with knowledge recover. "
    if "login" in causes:
        message += "Restore sign-in first. "
    if "denied" in causes or state.get("direct_required") and not causes:
        message += "Check permissions and scope. "
    if causes.keys() & {"disputed", "older", "identity", "scope"}:
        message += "Confirm the current location and revision with the owner before retrying. "
    if causes.keys() & VERIFY:
        message += "Approve source verification for changed or missing items in guided Doctor. "
        if causes.keys() <= VERIFY:
            return message.rstrip()
    if causes and causes.keys() <= {"disputed", "older", "identity", "scope"}:
        return message + "In guided Doctor, recheck only after that review."
    return message + "Guided Doctor can recheck affected items together with your approval."


def pending(db, cfg, source):
    return db.execute("""SELECT seq,unit,target,cause,direct FROM live_checks
                         WHERE source=? AND (boundary IS NULL OR boundary=?)
                         AND condition IN ('held','missing') ORDER BY seq""",
                      (source, k.boundary(cfg, source))).fetchall()


def _target(db, source, check):
    name = check["target"]
    if not name:
        row = db.execute("SELECT metadata FROM evidence WHERE source=? AND family=? LIMIT 1",
                         (source, check["unit"])).fetchone()
        if row:
            meta = json.loads(row[0])
            name = meta["parent"] if meta["locator"]["kind"] in ("comment", "event") else (
                meta.get("issue_key") or meta["locator"]["source_key"])
    if name and k.digest(name) == check["unit"]:
        return name


@http.bounded_reads
def run(db, cfg, source, note=lambda message: None, pages=20):
    """Called under the process writer. Each completed group commits independently."""
    if not 1 <= pages <= 100 or source not in knowledge_sources.configured(cfg) or not k._unchanged(cfg):
        raise InputError("Choose one approved source and a recovery budget of 1 to 100 pages.")
    state = k.status(db, cfg, [source])[source]
    if state["status"] != "complete" or k.recovery(state) == "wait":
        return dict(coverage={source: state}, message=(
            "Service wait in effect." if k.recovery(state) == "wait" else "Finish source verification first."))
    selected, singles, unknown = [], [], 0
    for check in pending(db, cfg, source):
        if check["cause"] in VERIFY:
            continue
        name = _target(db, source, check)
        if not name:
            unknown += 1
        else:
            individual = check["direct"] or check["cause"] in ("conflict", "lag", "disputed")
            (singles if source != "jira" or individual else selected).append(name)
        if len(selected) + len(singles) >= pages * 10:
            break
    batches = [selected[i:i+jira_refresh.BATCH] for i in range(0, len(selected), jira_refresh.BATCH)]
    kind = "issue" if source == "jira" else "page" if source == "confluence" else "document"
    with http.limited_requests(pages * 20):
        for group in batches + [[key] for key in singles]:
            note(f"Rechecking {len(group)} affected items from {source}. Completed groups stay saved.")
            try:
                live.read(db, cfg, kind, group if kind == "issue" else group[0], root=source,
                          recovering=True, note=note)
            except (InputError, http.RequestLimit):
                break
            except Exception as exc:
                if classify(exc) not in ("denied", "missing", "record", "pagination", "scope"):
                    break
    result = k.status(db, cfg, [source])[source]
    left = result.get("held", 0)
    message = f"Outstanding checks before {state.get('held', 0)}, now {left}. "
    if unknown:
        message += (f"{unknown} earlier checks have no approved locator. Check the original scope with its owner. "
                    "Verify the source after access returns. ")
    if left:
        message += "Progress saved. Open guided Doctor for remaining checks."
    else:
        message += "No outstanding live checks. Source verification deadlines are unchanged."
    return dict(coverage={source: result}, message=message)
