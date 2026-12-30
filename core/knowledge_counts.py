"""Local inventory and change counts. No network reads or search eligibility decisions."""
from collections import Counter
from datetime import datetime, timezone
import json
import time

from core import http, jira_time


def indexed(db, generation, *, visible=False):
    return dict(db.execute("""SELECT d.kind, count(*) FROM evidence e
        JOIN discovery_fts_documents d USING(doc_id) WHERE e.generation=?
        AND (? OR e.visibility='organizational') GROUP BY d.kind""", (generation, not visible)))


def validate(state):
    """An older client can advance a scan while carrying unrecognised fields forward."""
    run = state.get("last_run")
    if run and (run.get("outcome") != state["status"]
                or run["previous_batches"] + run["batches"] != state["pages"]
                or run["previously_saved"] + run["saved"] != state["committed"]):
        # Recount the index on demand. We cannot reconstruct the old revisions or request totals.
        for key in ("indexed_by_type", "last_run", "previous_verified", "changes"):
            state.pop(key, None)


def describe(db, source, state, generation, details):
    """Read the same generation as the displayed checkpoint, including older collections."""
    if "indexed_by_type" not in state:
        state["indexed_by_type"] = indexed(db, generation)
    state["searchable"] = 0
    if state["status"] == "complete":
        state["searchable"] = sum(indexed(db, generation, visible=True).values())
        if details and not state.get("held") and not state.get("decline"):
            state["breakdown"] = breakdown(db, source, generation)


def begin(db, source, old, state):
    """A comparison belongs to one source and settings boundary, even across restarts."""
    # Create this only for a new service scan. Reading status never upgrades an old checkpoint.
    # A replaced record needs only its original fingerprint (NULL for new records).
    db.execute("""CREATE TABLE IF NOT EXISTS scan_revisions(
        doc_id TEXT PRIMARY KEY REFERENCES evidence(doc_id) ON DELETE CASCADE,
        source TEXT NOT NULL, original TEXT) WITHOUT ROWID""")
    verified = old.get("previous_verified")
    if old.get("finished") and "by_type" in old:
        verified = {key: old[key] for key in ("finished", "by_type", "indexed", "indexed_by_type") if key in old}
        if "indexed_by_type" not in verified:
            verified["indexed_by_type"] = indexed(db, old["generation"])
    if old.get("finished") or not verified:
        db.execute("DELETE FROM scan_revisions WHERE source=?", (source,))
    state["indexed_by_type"] = {}
    if verified:
        state["previous_verified"] = verified
        state["changes"] = {kind: dict(new=0, updated=0, unchanged=0) for kind in verified["by_type"]}


def compare(state, kind, prior, ref):
    """Count one final observation per identity, including a revisited Confluence page."""
    if "changes" not in state:
        return None
    original = None
    if prior:
        original = prior["original"] if prior["tracked"] else prior["reference"]
    row = state["changes"].setdefault(kind, dict(new=0, updated=0, unchanged=0))

    def category(value):
        if original is None:
            return "new"
        return "unchanged" if value == original else "updated"

    if prior and prior["generation"] == state["generation"]:
        row[category(prior["reference"])] -= 1
    row[category(ref)] += 1
    return original


def finish(db, source, state):
    if "changes" in state:
        for kind, row in state["changes"].items():
            previous = state["previous_verified"]["by_type"].get(kind, 0)
            row["no_longer_observed"] = previous - row["updated"] - row["unchanged"]
        db.execute("DELETE FROM scan_revisions WHERE source=?", (source,))


class Run:
    """Account only for work committed by this attempt, independent of time between runs."""
    def __init__(self, state, started, resumed):
        self.started = started
        self.clock = time.monotonic()
        self.requests, self.retries = http.read_counts()
        self.resumed = resumed
        self.before = state["by_type"].copy()
        self.pages = state["pages"]

    def save(self, state):
        requests, retries = http.read_counts()
        counts = {kind: n - self.before.get(kind, 0) for kind, n in state["by_type"].items()}
        state["last_run"] = dict(started=self.started, resumed=self.resumed, outcome=state["status"],
                                 duration_ms=round((time.monotonic() - self.clock) * 1000),
                                 requests=requests - self.requests, retries=retries - self.retries,
                                 previously_saved=sum(self.before.values()), saved=sum(counts.values()),
                                 by_type=counts, previous_batches=self.pages, batches=state["pages"] - self.pages)


def breakdown(db, source, generation):
    """Count indexed primary records once in each eligible group, never sum across groups."""
    kind = "issue" if source == "jira" else "page"
    grouping = "project" if source == "jira" else "space"
    groups = {key: Counter() for key in (grouping, "product", "workstream")}
    recent = dict(day=0, week=0, month=0, unknown=0)
    now = datetime.now(timezone.utc)
    for meta, scopes, updated in db.execute("""SELECT e.metadata, e.scopes, d.updated_at
            FROM evidence e JOIN discovery_fts_documents d USING(doc_id)
            WHERE e.source=? AND e.generation=? AND d.kind=? AND e.visibility='organizational'""",
                                            (source, generation, kind)):
        name = json.loads(meta).get(grouping)
        if name:
            groups[grouping][name] += 1
        memberships = json.loads(scopes)
        for key, position in (("product", 1), ("workstream", 2)):
            groups[key].update({row[position] for row in memberships if row[position]})
        stamp = jira_time.normalized(updated)
        if not stamp or "T" not in stamp:
            recent["unknown"] += 1
            continue
        seconds = (now - datetime.fromisoformat(stamp)).total_seconds()
        if seconds < 0:
            recent["unknown"] += 1
            continue
        for key, days in (("day", 1), ("week", 7), ("month", 30)):
            recent[key] += int(seconds <= days * 86400)
    return {"kind": kind, "groups": {key: dict(sorted(values.items())) for key, values in groups.items()},
            "recent": recent, "as_of": now.isoformat()}
