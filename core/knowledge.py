"""Private local evidence snapshot. Only complete, recent, matching scans are readable."""
from core.diagnostics import InputError
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from core.diagnostics import Fault, classify, explain
from pathlib import Path

from core import discovery_fts as fts, paths, sources, http, resources, knowledge_counts

SOURCES = ("jira", "confluence")
MAX_AGE = 86400


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def _uncached(cfg):
    clean = dict(cfg)
    clean.pop("_fetch_cache", None)
    for name in SOURCES:
        if clean.get(name):
            clean[name] = dict(cfg[name])
            clean[name].pop("_fetch_cache", None)
    return clean


# Only these entry fields have been proved irrelevant to issue membership and
# file extraction. Keep new and custom fields in the deny-by-default signature.
_WIKI_FIELDS = frozenset(("confluence_space", "confluence_page", "confluence_page_id",
                          "confluence_cql", "confluence_labels"))


def boundary(cfg, source):
    cfg = _uncached(cfg)
    if source == "jira" or source.startswith("files:"):
        for group in ("products", "workstreams"):
            if cfg.get(group):
                cfg[group] = [{k: v for k, v in entry.items() if k not in _WIKI_FIELDS}
                              for entry in cfg[group]]
    if source.startswith("files:"):
        from core.file_sources import roots
        return digest([1, roots(cfg).get(source), cfg.get("products"), cfg.get("workstreams")])
    # Never persist credentials. Account, credential and membership changes invalidate access.
    keys = [source, "products", "workstreams", "membership", "queries", "_queries"]
    version = 3  # Pre-M6 scans lack inventory identity and hierarchy verification.
    if source == "confluence":
        from core import confluence_tree
        keys += ["registers", "jira"]
        # A prior index may grant every sibling the whole shared location.
        # Require independent verification only for affected configurations.
        if any(not ws.get("confluence_labels") and confluence_tree.shared_location(cfg, ws)
               for ws in cfg.get("workstreams") or []):
            version = 4
    return digest([version, {key: cfg.get(key) for key in keys}])


@contextmanager
def connect(cfg):
    folder = Path(paths.local_dir(cfg))
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "knowledge.sqlite"
    if path.is_symlink():
        raise InputError("Use a private local knowledge database")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(str(path))
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        fts._init(db)
        db.executescript("""
            CREATE TABLE IF NOT EXISTS maintenance(
                id INTEGER PRIMARY KEY, started TEXT, finished TEXT, result TEXT);
            CREATE TABLE IF NOT EXISTS scans(
                source TEXT PRIMARY KEY, boundary TEXT, state TEXT);
            CREATE TABLE IF NOT EXISTS evidence(
                doc_id TEXT PRIMARY KEY, source TEXT, generation TEXT, reference TEXT UNIQUE,
                retrieved TEXT, raw TEXT, metadata TEXT, scopes TEXT, visibility TEXT);
            CREATE INDEX IF NOT EXISTS retained ON evidence(source,generation);
            CREATE TABLE IF NOT EXISTS evidence_vectors(
                reference TEXT REFERENCES evidence(reference) ON DELETE CASCADE,
                word_start INTEGER, fingerprint TEXT NOT NULL, vector BLOB NOT NULL,
                PRIMARY KEY(reference,word_start)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS memberships(
                doc_id TEXT, project TEXT, product TEXT, stream TEXT,
                PRIMARY KEY(doc_id,project,product,stream));
        """)
        from core import live_checks
        from core import library
        library.create(db)
        live_checks.create(db)
        yield db
    finally:
        db.close()


@contextmanager
def writer(cfg):
    """A process-owned SQLite lock, released on crash without holding the index open for writes."""
    lock = Path(paths.local_dir(cfg)) / "knowledge.lock"
    with closing(sqlite3.connect(str(lock), timeout=0)) as guard:
        try:
            guard.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise InputError("Knowledge busy or locked. Check pm knowledge status and retry later.") from exc
        try:
            yield
        finally:
            guard.rollback()


def last_refresh(db):
    row = db.execute("SELECT started, finished, result FROM maintenance WHERE id=1").fetchone()
    return dict(row) if row else {}


def scheduled_review(state, decision):
    """The review gate shared by scheduled refresh and the local status report."""
    return bool(state.get("restart_required") or decision in ("intervene", "access")
                or decision == "expired" and not state.get("finished"))


def http_problem(code):
    """Explain an otherwise unclassified HTTP failure without quoting the response."""
    if type(code) is not int or not 300 <= code <= 599:
        return None
    if code in (301, 302, 303, 307, 308):
        return "The service redirected the request. Check the configured site address."
    if code == 400:
        return "The service rejected the request. Review the scope and request parameters."
    if code == 410:
        return "The requested resource is no longer available. Check the configured location and API."
    return "The service returned an error. Review the operation and HTTP status before retrying."


def refresh(db, cfg, selected, pages, restart, scheduled, note, start=None, mode="full", *,
            details=False, live_summary=True, follow_files=False):
    """Plan each selected source independently. Continuation never starts new work."""
    if not 1 <= pages <= 10000:
        raise InputError("Use --pages from 1 to 10000 per source.")
    states = status(db, cfg, selected)
    activities = {}
    earlier = {}
    if scheduled:
        with db:
            db.execute("INSERT OR REPLACE INTO maintenance VALUES(1,?,NULL,'running or interrupted')", (now(),))
    try:
        for source, prior in states.items():
            unfinished = prior["status"] in ("partial", "interrupted", "unavailable") and not prior.get("finished")
            decision = recovery(prior)
            skip = ""
            if mode == "continue" and not unfinished:
                skip = "No unfinished scan."
            elif decision == "wait":
                skip = "Waiting for the service."
            elif not restart and (scheduled_review(prior, decision) if scheduled else
                                  prior.get("restart_required") or prior.get("inventory_changed")):
                skip = "Review this source before retrying."
            elif scheduled and mode == "auto" and source != "jira" and prior["status"] == "complete":
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(prior["started"])).total_seconds()
                if 0 <= age < MAX_AGE / 2 and not prior.get("held"):
                    skip = "Recent check. Daytime refresh focuses on Jira."
            if skip:
                detail = skip + " No new check. Use guided Doctor, then Verify a source."
                activities[source] = ("skipped", detail)
                note(f"{source} skipped. {detail}")
                continue
            resumed = unfinished and not restart
            choice = prior.get("mode", "full") if resumed else mode
            if choice == "auto":
                full = prior.get("last_full", prior.get("started"))
                elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(full)).total_seconds() if full else MAX_AGE
                choice = "incremental" if prior["status"] == "complete" and 0 <= elapsed < MAX_AGE / 2 else "full"
            verb = "Resuming" if resumed else "Collecting"
            if source.startswith("files:"):
                (start or note)(f"{verb} approved files for local search")
            else:
                (start or note)(f"{verb} {source} evidence and indexing locally")
            result = sync(db, cfg, source, pages, restart, note, scheduled=scheduled, mode=choice)
            while (follow_files and not scheduled and result.get("managed")
                   and result["status"] == "partial"):
                saved_pages = result["pages"]
                result = sync(db, cfg, source, pages, False, note, mode=choice)
                if result.get("pages", 0) <= saved_pages:
                    break
            activity = "resumed" if resumed else "refreshed" if result["status"] == "complete" else "attempted"
            detail = ""
            if resumed and mode == "full" and choice == "incremental":
                remaining = pages - (result.get("pages", 0) - prior.get("pages", 0))
                if result["status"] == "complete" and remaining > 0:
                    note(f"{source} batch finished. Starting full verification.")
                    if "last_run" in result:
                        earlier[source] = {key: result[key] for key in (
                            "mode", "finished", "last_run", "by_type", "indexed_by_type", "changes") if key in result}
                    sync(db, cfg, source, remaining, False, note, scheduled=scheduled, mode="full")
                    detail = "Finished the batch and started full verification."
                else:
                    detail = "Full check still due. Choose Verify all sources in full again."
            activities[source] = (activity, detail)
    except KeyboardInterrupt:
        if scheduled:
            with db:
                db.execute("UPDATE maintenance SET finished=?,result='interrupted' WHERE id=1", (now(),))
        raise
    states = inventory(db, cfg, selected, details=details, live_summary=live_summary)
    for source, (activity, detail) in activities.items():
        states[source].update(activity=activity, detail=detail)
        if source in earlier and states[source].get("started"):
            states[source]["earlier_phase"] = earlier[source]
        if mode == "full" and states[source].get("mode") == "incremental":
            states[source]["full_due"] = True
    if scheduled:
        outcome = "complete" if all(s["status"] == "complete" and not s.get("held") and not s.get("full_due")
                                    for s in states.values()) else "incomplete"
        with db:
            db.execute("UPDATE maintenance SET finished=?,result=? WHERE id=1", (now(), outcome))
    return states


def _remove(db, source, keep=None):
    """Remove primary data, search terms, scope metadata and cached structure together."""
    predicate = "SELECT doc_id FROM evidence WHERE source=? AND generation IS NOT ?"
    count = db.execute(f"SELECT count(*) FROM ({predicate})", (source, keep)).fetchone()[0]
    if not count:
        return 0
    for table in ("discovery_fts", "discovery_labels_fts", "discovery_fts_documents",
                  "discovery_source_structure", "memberships", "evidence"):
        db.execute(f"DELETE FROM {table} WHERE doc_id IN ({predicate})", (source, keep))
    # FTS5 retains deleted tokens in segments until rebuilt.
    for table in ("discovery_fts", "discovery_labels_fts"):
        db.execute(f"INSERT INTO {table}({table}) VALUES('rebuild')")
    return count


def available(db, cfg):
    from core.file_sources import roots
    return list(SOURCES) + sorted(set(roots(cfg)) | {
        r[0] for r in db.execute("SELECT source FROM scans WHERE source LIKE 'files:%'")})


def purge(db, sources=None):
    if sources is None:
        sources = available(db, {})
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.executemany('DELETE FROM live_waits WHERE source=?', [(s,) for s in sources])
        db.executemany('DELETE FROM live_checks WHERE source=?', [(s,) for s in sources])
        from core import library
        for source in sources:
            library.clear(db, source)
        removed = sum(_remove(db, s) for s in sources)
        db.executemany("DELETE FROM scans WHERE source=?", [(s,) for s in sources])
    return removed


def _unchanged(cfg):
    if not cfg.get("_revision"):
        return True
    try:
        return resources.revision(cfg["_config_path"]) == cfg["_revision"]
    except OSError:
        return False


def _scan(db, cfg, source):
    if not _unchanged(cfg):
        return {"status": "settings changed", "cause": "changed",
                "reason": "Active settings changed. Reopen this command."}
    row = db.execute("SELECT * FROM scans WHERE source=?", (source,)).fetchone()
    if not row:
        return {"status": "not collected"}
    if row["boundary"] != boundary(cfg, source):
        return {"status": "settings changed"}
    state = json.loads(row["state"])
    knowledge_counts.validate(state)
    state["expires"] = (datetime.fromisoformat(state["started"]) + timedelta(seconds=MAX_AGE)).isoformat()
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(state["started"])).total_seconds()
    if not 0 <= age <= MAX_AGE:
        if not state.get("finished"):
            state["reason"] = ("Scan expired before verification. Check the cause and review this "
                               "source in guided Doctor before starting a new scan.")
        state["status"] = "stale"
    return state


def inventory(db, cfg, sources, *, details=False, live_summary=True):
    """Read one consistent report without adding index queries to search or guided checks."""
    with db:
        db.execute("BEGIN")
        return status(db, cfg, sources, live_summary=live_summary, inventory=True, details=details)


def status(db, cfg, sources=None, *, live_summary=True, inventory=False, details=False):
    if sources is None:
        sources = available(db, cfg)
    scans = {s: _scan(db, cfg, s) for s in sources}
    result = {s: {k: v for k, v in scan.items()
                if k not in ("before_live", "bound_plan", "generation", "cursor", "visited", "plan", "prior")}
            for s, scan in scans.items()}
    for source, state in result.items():
        from core import live_checks
        scan = scans[source]
        if (scan.get("managed") and scan.get("prior") and scan.get("watermark")
                and state["status"] in ("partial", "interrupted") and not state.get("failed")):
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(scan["watermark"])).total_seconds()
            state["prior_available"] = 0 <= age <= MAX_AGE
        wait = live_checks.wait_until(db, cfg, source)
        if wait:
            state["live_wait"] = wait
        checks = db.execute("""SELECT coalesce(episode,seq),direct,cause FROM live_checks
                             WHERE source=? AND (boundary IS NULL OR boundary=?)
                             AND condition IN ('held','missing') ORDER BY unit""",
                            (source, boundary(cfg, source))).fetchall()
        if checks:
            from core import live_recovery
            from collections import Counter
            state["live_causes"] = dict(Counter(row["cause"] for row in checks))
            state.update(held=len(checks), direct_required=sum(row[1] for row in checks),
                         live_episode=digest([row[0] for row in checks]))
            if live_summary:
                state.setdefault("limitations", []).append(live_recovery.summary(source, state))
        if state.get("started"):
            state["recovery"] = recovery(state)
            if inventory and source in SOURCES:
                knowledge_counts.describe(db, source, state, scans[source]["generation"], details)
    return result


def _save(db, source, signature, state):
    db.execute("INSERT OR REPLACE INTO scans VALUES(?,?,?)", (source, signature, encode(state)))


def _put(db, state, item):
    source, kind, key = item["source"], item["kind"], item["key"]
    identity = digest([source, item["instance"], kind, key])
    if "changes" in state:
        prior = db.execute("""SELECT e.reference,e.generation,e.scopes,e.metadata,r.doc_id AS tracked,r.original
                             FROM evidence e LEFT JOIN scan_revisions r USING(doc_id) WHERE e.doc_id=?""",
                           (identity,)).fetchone()
    else:
        prior = db.execute("SELECT reference, generation, scopes, metadata FROM evidence WHERE doc_id=?",
                           (identity,)).fetchone()
    scopes = set(item["scopes"])
    if prior and prior["generation"] == state["generation"]:
        state["duplicates"] += 1
        state["empty"] -= int(json.loads(prior["metadata"])["body_empty"])
        scopes.update(tuple(x) for x in json.loads(prior["scopes"]))
    else:
        state["retrieved"] += 1
        state["by_type"][kind] = state["by_type"].get(kind, 0) + 1
    meta = item["metadata"]
    raw = item["raw"]
    from core import jira_time
    revision = jira_time.semantic(raw) if kind == "event" else raw
    ref = digest([identity, revision, meta, item["url"]])
    original = knowledge_counts.compare(state, kind, prior, ref)
    # How we acquired this revision can change without changing its identity.
    state["empty"] += int(meta["body_empty"])
    stored = dict(meta, reused_content=item["reused"], locator=dict(
        kind=kind, source_key=key, title=item["title"], url=item["url"]))
    if item.get("history_route"):
        stored["history_route"] = item["history_route"]
    text = item["text"]
    if not prior or prior["reference"] != ref:
        if text or item["title"].strip():
            fts._put(db, identity, key, meta.get("project"), kind, meta.get("event_at"),
                     meta.get("updated_at"), item["title"], text, item["url"], source)
        elif prior:
            for table in ("discovery_fts", "discovery_labels_fts", "discovery_fts_documents",
                          "discovery_source_structure"):
                db.execute(f"DELETE FROM {table} WHERE doc_id=?", (identity,))
        fts._structure(db, identity, meta, item["structure"], new_document=prior is None)
    elif prior["generation"] != state["generation"]:
        state["unchanged"] += 1
        if prior["scopes"] == encode(sorted(scopes)):
            db.execute("UPDATE evidence SET generation=?,retrieved=?,metadata=? WHERE doc_id=?",
                       (state["generation"], item["retrieved"], encode(stored), identity))
            return
    from core.live_checks import family
    db.execute("""INSERT OR REPLACE INTO evidence
               (doc_id,source,generation,reference,retrieved,raw,metadata,scopes,visibility,family)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
               (identity, source, state["generation"], ref, item["retrieved"], encode(raw),
                encode(stored), encode(sorted(scopes)), "organizational", family(kind, key, meta)))
    if "changes" in state and ref != original:
        db.execute("INSERT INTO scan_revisions VALUES(?,?,?)", (identity, source, original))
    db.execute("DELETE FROM memberships WHERE doc_id=?", (identity,))
    db.executemany("INSERT INTO memberships VALUES(?,?,?,?)", [(identity, *s) for s in scopes])


def _counts(db, state):
    rows = dict(db.execute("""SELECT d.kind,count(*) FROM evidence e
        LEFT JOIN discovery_fts_documents d USING(doc_id) WHERE e.generation=? GROUP BY d.kind""",
                           (state["generation"],)))
    unindexed = rows.pop(None, 0)
    indexed = sum(rows.values())
    if "indexed_by_type" in state:
        state["indexed_by_type"] = rows
    state.update(indexed=indexed, committed=indexed + unindexed, unindexed=unindexed,
                 metadata_only=state["empty"] - unindexed)


def _elapsed(state):
    return max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(state["started"])).total_seconds()))


def _new_scan(state, started, prior=None):
    previous = state.get("comparison")
    if state.get("finished") and not state.get("decline"):
        previous = [state["indexed"], (state.get("files") or {}).get("unreadable", 0)]
    return dict(generation=uuid.uuid4().hex, started=started, cursor=None, visited=[],
                bound_plan=state.get("bound_plan") or state.get("plan"),
                comparison=previous, baseline=state.get("baseline") or previous,
                **{k: state[k] for k in ("decline", "incident", "last_counts", "omissions") if k in state},
                recovering=state["status"] in ("unavailable", "restricted", "stale"),
                watermark=state.get("watermark"), prior=prior, by_type={}, last_complete=state.get("finished") or state.get("last_complete"),
                scanned=0, retrieved=0, indexed=0, committed=0, empty=0, metadata_only=0, unindexed=0,
                duplicates=0, unchanged=0, excluded=0, pages=0, removed=0,
                status="interrupted", failed=0, uncommitted=0, reason="")


def _compare(state):
    """Keep one unresolved episode and one trusted measurement per boundary."""
    counts = [state["indexed"], state.get("files", {}).get("unreadable", 0)]
    # Persist the episode at verification time. Recovery and recurrence
    # can both happen between visits to Today.
    files = state.get("files", {})
    gaps = [state.get("unindexed", 0), files.get("skipped_files", 0),
            files.get("skipped_directories", 0), files.get("unreadable", 0),
            int(bool(files) and not state["indexed"]), int(bool(files.get("descendants_unknown"))),
            files.get("uncertain", 0)]
    if any(gaps):
        prior = state.get("omissions")
        if not prior or any(a > b for a, b in zip(gaps, prior["counts"])):
            prior = dict(episode=state["generation"])
        state["omissions"] = dict(prior, counts=gaps)
    else:
        state.pop("omissions", None)
    previous = state.get("last_counts")
    if previous and state.get("incident") and (counts[0] < previous[0] or counts[1] > previous[1]):
        state["incident"] = state["started"]
    state["last_counts"] = counts
    old, unreadable = state.get("baseline") or state.get("comparison") or counts
    new, missed = counts
    # Small changes in large populations are routine. Keep comparing to
    # the trusted count so several small losses cannot mask a large one.
    if (new < old and (state.get("decline") or old - new >= max(1, old * .05))) or missed > unreadable:
        state["baseline"] = [old, unreadable]
        state.setdefault("incident", state["started"])
        state["decline"] = (f"Indexed {old} to {new}. Unreadable {unreadable} to {missed}. "
                            "Check removals, permissions and originals.")
    else:
        state["baseline"] = [max(old, new), missed]
        if state.pop("decline", None):
            state["recovered"] = True
        state.pop("incident", None)


def accept_counts(db, cfg, source, observed):
    with db:
        db.execute("BEGIN IMMEDIATE")
        state = _scan(db, cfg, source)
        if (state["status"] != "complete" or not state.get("decline")
                or state["started"] != observed):
            raise InputError("Coverage changed. Review the latest verified result first.")
        state["baseline"] = [state["indexed"], state.get("files", {}).get("unreadable", 0)]
        state.pop("decline")
        state.pop("incident", None)
        _save(db, source, boundary(cfg, source), state)


def recovery(state):
    """An instruction, independent of wording. Never grants read access."""
    if state.get("live_wait") or state.get("retry_at") and now() < state["retry_at"]:
        return "wait"
    if state.get("stalls", 0) >= 3 or (state.get("restart_required") and state.get("restarted")):
        return "intervene"
    if state.get("inventory_changed") or state.get("restart_required"):
        return "restart"
    if state["status"] == "restricted":
        return "access"
    if state.get("cause") in ("scope", "changed") or state["status"] == "settings changed":
        return "settings"
    if state["status"] == "stale":
        return "expired"
    if state["status"] in ("partial", "interrupted", "unavailable"):
        return "continue"
    return "verify"


@http.bounded_reads
def sync(db, cfg, source, pages=20, restart=False, note=lambda message: None, *, scheduled=False, mode="full"):
    """Commit each inventory page, its children and its continuation as a unit."""
    from core import knowledge_sources, file_sources, live_checks
    files = file_sources.roots(cfg)
    if source not in (*SOURCES, *files) or pages < 1:
        raise InputError("Choose a supported source and a positive page budget")
    cfg = _uncached(cfg)
    signature = boundary(cfg, source)
    with db:
        db.execute("BEGIN IMMEDIATE")
        state = _scan(db, cfg, source)
        if state.get("cause") == "changed" and not state.get("started"):
            return state
        decision = recovery(state)
        if decision == "wait" or live_checks.wait_until(db, cfg, source):
            return status(db, cfg, [source])[source]
        if scheduled and not restart and decision in ("intervene", "access"):
            return status(db, cfg, [source])[source]
        if (not restart and decision in ("intervene", "restart")
                and (state.get("restart_required") or (state.get("inventory_changed") and not scheduled))):
            return status(db, cfg, [source])[source]
        if scheduled and state.get("managed") and state.get("inventory_changed") and not state.get("restarted"):
            restart = True
        resumed = not restart and not state.get("finished") and state["status"] in (
            "partial", "unavailable", "interrupted")
        if not resumed:
            prior = state.get("generation") if state["status"] == "complete" and not restart else None
            if (source in files and state.get("managed") and state.get("finished")
                    and state["status"] == "stale" and not restart):
                # Reuse extraction only after a fresh full byte check. The expired
                # watermark still prevents search during this refresh.
                prior = state["generation"]
            retry_inventory = restart and state.get("inventory_changed")
            full = state.get("last_full", state.get("started") if state.get("finished") else None)
            previous_scan = state
            state = _new_scan(previous_scan, now(), prior)
            if source in files and file_sources.managed(files[source]):
                state.update(managed=True, prior_indexed=previous_scan["indexed"] if prior else 0)
            if source in SOURCES:
                knowledge_counts.begin(db, source, previous_scan, state)
            state.update(before_live=live_checks.sequence(db), mode="full" if restart else mode, last_full=full)
            if retry_inventory:
                state["restarted"] = True
        else:
            if state["status"] in ("interrupted", "unavailable"):
                state["recovering"] = True
            state.pop("retry_at", None)
            state.pop("operation", None)
            state.pop("http_status", None)
            state.update(status="interrupted", automatic="", failed=0, uncommitted=0, reason="")
        run = None
        if source in SOURCES:
            if "indexed_by_type" not in state:
                state["indexed_by_type"] = knowledge_counts.indexed(db, state["generation"])
            run = knowledge_counts.Run(state, now(), resumed)
            run.save(state)
        _save(db, source, signature, state)
    pending = 0
    failure = {}
    stage = "inventory"

    @contextmanager
    def reading(operation):
        """Keep only the fixed operation name of a read that actually failed."""
        try:
            yield
        except Exception:
            failure["operation"] = operation
            raise

    def progress(message):
        nonlocal stage
        for word in ("comment", "event", "indexing", "project", "documents", "membership"):
            if word in message:
                stage = word
                break
        note(message)

    try:
        def previous(kind, key):
            instance = str(Path(files[source]["path"])) if source in files else cfg[source]["base_url"].rstrip("/")
            identity = digest([source, instance, kind, key])
            row = db.execute("SELECT raw FROM evidence WHERE doc_id=? AND generation=? AND visibility='organizational'",
                             (identity, state["prior"])).fetchone()
            return json.loads(row[0]) if row else None

        inventory_start = now()
        prior_read = previous if state["prior"] else None
        if source in files:
            file_sources.check_space(cfg)
            if state.get("managed"):
                from core import library
                return library.collect(db, cfg, source, state, signature, pages, prior_read, progress)
            feed = file_sources.Feed(cfg, source, progress, prior_read)
        else:
            feed = knowledge_sources.Feed(cfg, source, progress, prior_read, reading=reading)
        feed.incremental = state.get("mode") == "incremental"
        if source == "jira" and state["cursor"]:
            for row in db.execute("""SELECT e.metadata FROM evidence e
                    JOIN discovery_fts_documents d USING(doc_id)
                    WHERE e.source=? AND e.generation=? AND d.kind='issue'""", (source, state["generation"])):
                meta = json.loads(row[0])
                feed.issue_ids.add(str(meta["locator"]["source_key"]))
                feed.issue_keys.add(meta["issue_key"].casefold())
            if len(feed.issue_keys) != state["by_type"].get("issue", 0):
                raise Fault("storage", "Jira continuation")
        if source == "confluence" and state.get("bound_plan") not in (None, feed.signature):
            raise Fault("scope", "Confluence identity changed. Confirm a stable link")
        changed = state.get("inventory_changed") or state.get("plan", feed.signature) != feed.signature
        if changed and source in files:
            if not scheduled or state.get("restarted"):
                raise file_sources.InventoryChanged("Folder changed during continuation.")
            # No old cursor or evidence can count towards the replacement scan.
            # Record the single retry before reading even the first batch.
            with db:
                db.execute("BEGIN IMMEDIATE")
                current = _scan(db, cfg, source)
                if current.get("generation") != state["generation"] or current["status"] != "interrupted":
                    raise Fault("changed")
                state = _new_scan(state, inventory_start)
                state.update(restarted=True, plan=feed.signature, before_live=live_checks.sequence(db))
                _save(db, source, signature, state)
            feed.previous = None
            note(f"{source}: inventory changed. Rechecking this folder from the beginning once.")
        elif changed:
            raise Fault("changed")
        if source in files:
            feed.notes["unreadable, encrypted or parser limit"] = state.get("excluded", 0)
            feed.notes = {k: v for k, v in feed.notes.items() if v}
        state["plan"] = feed.signature
        state["scopes"] = len(feed.plan)
        state["limitations"] = feed.limitations
        for _ in range(pages):
            cursor = state["cursor"]
            stage = "inventory"
            if not _unchanged(cfg):
                raise Fault("changed")
            if source in files:
                file_sources.check_space(cfg)
            batch, following, excluded = feed.page(cursor)
            pending = len(batch)
            progress(f"{source}: indexing {len(batch)} retrieved observations, {excluded} excluded")
            if following and digest(following) in state["visited"]:
                raise Fault("pagination", "continuation")
            with db:
                db.execute("BEGIN IMMEDIATE")
                current = _scan(db, cfg, source)
                if (current.get("generation") != state["generation"] or current["cursor"] != cursor
                        or current["status"] != "interrupted"):
                    raise Fault("busy")
                for item in batch:
                    _put(db, state, item)
                state["scanned"] += len(batch) + excluded
                state["excluded"] += excluded
                if source in files:
                    state["files"] = dict(feed.coverage, unreadable=state["excluded"],
                                          skipped_files=feed.coverage["skipped_files"] + state["excluded"])
                state["pages"] += 1
                state["duration_seconds"] = _elapsed(state)
                state.update(stage="saved", cause=None, stalls=0)
                state["cursor"] = following
                state["visited"].append(digest(following))
                if following is None or source != "jira":
                    _counts(db, state)
                else:
                    # Each issue and child has a unique verified identity and a title.
                    # Reconcile with FTS before making anything readable.
                    state.update(committed=state["retrieved"], indexed=state["retrieved"],
                                 metadata_only=state["empty"], indexed_by_type=state["by_type"].copy())
                if following is None:
                    state["removed"] = _remove(db, source, state["generation"])
                    state.update(status="complete", finished=now(), visited=[], prior=None)
                    state["last_complete"] = state["finished"]
                    state["watermark"] = state["started"]
                    if state.get("mode", "full") == "full":
                        state["last_full"] = state["started"]
                    state["recovered"] = state.pop("recovering", False)
                    live_checks.reconcile(db, source, state, signature)
                    _compare(state)
                    if run:
                        knowledge_counts.finish(db, source, state)
                if run:
                    run.save(state)
                _save(db, source, signature, state)
            pending = 0
            note(f"{source}: {state['scanned']} scanned, {state['retrieved']} retrieved, "
                 f"{state['committed']} committed, {state['indexed']} indexed")
            if following is None:
                return status(db, cfg, [source])[source]
        outcome, reason = "partial", "Page budget reached. Run sync again to continue."
    except KeyboardInterrupt:
        with db:
            saved = _scan(db, cfg, source)
            if saved.get("generation") == state["generation"] and saved["status"] == "interrupted":
                saved.update(cause="cancelled", stage=stage, duration_seconds=_elapsed(saved),
                             reason="Interrupted. Run sync to continue from the last saved page.")
                if run:
                    run.save(saved)
                _save(db, source, signature, saved)
        raise
    except Exception as exc:
        failure.update(cause=classify(exc), stage=exc.stage if isinstance(exc, Fault) and exc.stage else stage)
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if source in SOURCES and type(code) is int and 300 <= code <= 599:
            failure["http_status"] = code
        if code in (429, 500, 502, 503, 504):
            seconds = http.retry_after_seconds(exc.response)
            try:
                deadline = datetime.now(timezone.utc) + timedelta(seconds=seconds)
            except OverflowError:
                deadline = datetime.max.replace(tzinfo=timezone.utc)
            failure["retry_at"] = deadline.isoformat()
        if isinstance(exc, file_sources.StoragePressure):
            failure["cause"] = "storage"
            outcome = "unavailable"
            reason = "Check free space for the local index. Free space on that drive and continue the scan."
        elif isinstance(exc, file_sources.InventoryChanged):
            outcome = "unavailable"
            if state.get("restarted"):
                failure["restart_required"] = True
                reason = ("Folder keeps changing. Wait for a stable copy or narrow the folder, "
                          "then run pm knowledge sync --source files --restart.")
            else:
                failure["inventory_changed"] = True
                reason = ("Folder changed. Scheduled refresh can restart once. "
                          "To retry now run pm knowledge sync --source files --restart.")
        elif isinstance(exc, file_sources.FileProblem):
            failure["restart_required"] = True
            outcome, reason = "unavailable", str(exc) + " Then run pm knowledge sync --source files --restart."
        elif code in (401, 403, 404) or isinstance(exc, PermissionError):
            outcome, reason = "restricted", explain(exc) + " After restoring access, run sync again."
        elif source in files and isinstance(exc, OSError):
            outcome, reason = "unavailable", "Check the folder connection and access, then retry sync."
        elif isinstance(exc, sources.IncompleteMembership):
            outcome, reason = "unavailable", str(exc)
        elif isinstance(exc, sqlite3.Error):
            outcome, reason = "unavailable", "Storage or indexing failed. Check local storage and retry sync."
        elif failure["cause"] == "unknown" and "http_status" in failure:
            outcome, reason = "unavailable", http_problem(code)
        else:
            detail = "Jira membership. " if stage == "membership" else ""
            outcome, reason = "unavailable", detail + explain(exc) + " Run sync to continue."
            if classify(exc) in ("pagination", "changed"):
                failure["restart_required"] = True
                reason = explain(exc) + " Review the source before running sync --restart."
    with db:
        db.execute("BEGIN IMMEDIATE")
        saved = _scan(db, cfg, source)
        if saved.get("generation") == state["generation"] and saved["status"] == "interrupted":
            if outcome != "partial":
                stalls = saved.get("stalls", 0) + 1
                failure["stalls"] = stalls
                if stalls >= 3 or outcome == "restricted" or failure.get("restart_required"):
                    failure["automatic"] = "Automatic continuation paused. Review access and retry manually."
                else:
                    failure["automatic"] = "A configured refresh can retry at its next eligible run."
            saved.update(status=outcome, duration_seconds=_elapsed(saved), reason=reason, uncommitted=pending, failed=int(outcome != "partial"),
                         **failure)
            if run:
                run.save(saved)
            _save(db, source, signature, saved)
    return status(db, cfg, [source])[source]


def retrieve(db, cfg, query=None, *, reference=None, source=None, project=None,
             product=None, workstream=None, limit=5, offset=0, page_id=None, inventory=False):
    """Bounded literal search or exact revision lookup, with the same access checks."""
    from core import file_sources
    files = file_sources.roots(cfg)
    if source and source not in (*SOURCES, "files", *files):
        raise InputError("Choose jira, confluence or files")
    if not 1 <= limit <= 50 or offset < 0:
        raise InputError("Use a limit of 1 to 50 and a non-negative offset")
    sources = list(files) if source == "files" else [source] if source else [*SOURCES, *files]
    from core.knowledge_sources import relevant
    sources = relevant(cfg, sources, dict(product=product, workstream=workstream, project=project))
    where = ["e.visibility='organizational'"]
    params = []
    if inventory:
        if query is not None or reference is not None or page_id is not None:
            raise InputError("Use inventory alone")
        fields = "d.body AS passage"
        join = "JOIN discovery_fts_documents d USING(doc_id)"
        order = "e.doc_id"
    elif page_id is not None:
        if source != "confluence" or reference is not None or query is not None:
            raise InputError("Specify one Confluence page")
        where.append("d.kind='page' AND d.source_key=?")
        params.append(str(page_id))
        fields = "d.body AS passage"
        join = "JOIN discovery_fts_documents d USING(doc_id)"
        order = "e.doc_id"
    elif reference is not None:
        if not re.fullmatch("[0-9a-f]{64}", reference):
            raise InputError("Copy the complete reference from knowledge search")
        where.append("e.reference=?")
        params.append(reference)
        fields = "d.body AS passage, st.structure_json AS structure, e.raw"
        join = """LEFT JOIN discovery_fts_documents d USING(doc_id)
                  LEFT JOIN discovery_source_structure st USING(doc_id)"""
        order = "e.doc_id"
    else:
        terms = re.findall(r"[^\W_]+", query or "", re.UNICODE)
        if not terms or len(terms) > 24 or len(query) > 512:
            raise InputError("Search for 1 to 24 words (up to 512 characters)")
        where.append("discovery_fts MATCH ?")
        params.append(" AND ".join('"' + t + '"' for t in terms))
        fields = "snippet(discovery_fts,-1,'[',']',' ... ',24) AS passage"
        join = "JOIN discovery_fts USING(doc_id)"
        order = "bm25(discovery_fts,0,2,1),e.doc_id"
    filters = []
    for column, name in (("project", project), ("product", product), ("stream", workstream)):
        if name is not None:
            if not name.strip():
                raise InputError("Provide a non-empty scope")
            filters.append(f"m.{column}=? COLLATE NOCASE")
            params.append(name.strip())
    if filters:
        where.append("EXISTS (SELECT 1 FROM memberships m WHERE m.doc_id=e.doc_id AND "
                     + " AND ".join(filters) + ")")
    with db:
        db.execute("BEGIN")
        coverage = status(db, cfg, sources)
        allowed = [s for s in sources if coverage[s]["status"] == "complete" or coverage[s].get("prior_available")]
        for name in allowed:
            if coverage[name].get("prior_available"):
                where.append("(e.source<>? OR e.generation=?)")
                params.extend([name, _scan(db, cfg, name).get("prior")])
        where.append("e.source IN (" + ",".join("?" for s in allowed) + ")")
        sql = f"""SELECT e.source,e.reference,e.retrieved,e.metadata,e.scopes,{fields}
                  FROM evidence e {join}
                  WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?"""
        rows = [dict(r) for r in db.execute(sql, params + allowed + [limit+1, offset])]
    for row in rows:
        for key in ("metadata", "scopes", "structure", "raw"):
            if key in row and row[key] is not None:
                row[key] = json.loads(row[key])
        row.update(row["metadata"].pop("locator"))
        if row["kind"] == "event":
            from core import jira_time
            stamp = jira_time.normalized(row["metadata"].get("event_at"))
            row["metadata"].update(event_at=stamp, created_at=stamp)
            for key in ("updated_at", "revision"):
                row["metadata"][key] = jira_time.normalized(row["metadata"].get(key))
        if row["metadata"]["body_empty"]:
            if reference is None:
                row["metadata_match"] = row["passage"]
            row["passage"] = ""
        row["passage"] = row["passage"] or ""
        report = coverage[row["source"]]
        row["verified_since"] = report["watermark" if report.get("prior_available") else "started"]
    for row in rows:
        name = row["source"]
        if name in files:
            try:
                if not file_sources.verify(cfg, name, row["source_key"], row["metadata"]):
                    raise ValueError
            except (OSError, ValueError, KeyError):
                if coverage[name].get("prior_available"):
                    row["_withheld"] = True
                    coverage[name]["revision_withheld"] = True
                    continue
                coverage[name] = dict(status="unavailable", reason="File access or revision changed. Retry sync.")
                with db:
                    scan = _scan(db, cfg, name)
                    if scan.get("started") == row["verified_since"] and scan["status"] == "complete":
                        scan.update(coverage[name], cursor=None)
                        _save(db, name, boundary(cfg, name), scan)
    rows = [r for r in rows if not r.get("_withheld") and
            (coverage[r["source"]]["status"] == "complete" or coverage[r["source"]].get("prior_available"))]
    return dict(coverage=coverage, results=rows[:limit], more=len(rows) > limit)
