"""Private local evidence snapshot. Only complete, recent, matching scans are readable."""
import hashlib
import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from core import discovery_fts as fts, paths

SOURCES = ("jira", "confluence")
MAX_AGE = 86400


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def boundary(cfg, source):
    # Never persist credentials. Account, credential and membership changes invalidate access.
    keys = [source, "products", "workstreams", "membership", "queries", "_queries"]
    if source == "confluence":
        keys += ["registers", "jira"]
    return digest({key: cfg.get(key) for key in keys})


@contextmanager
def connect(cfg):
    folder = Path(paths.local_dir(cfg))
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "knowledge.sqlite"
    if path.is_symlink():
        raise ValueError("Use a private local knowledge database")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(str(path))
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        fts._init(db)
        db.executescript("""
            CREATE TABLE IF NOT EXISTS scans(
                source TEXT PRIMARY KEY, boundary TEXT, state TEXT);
            CREATE TABLE IF NOT EXISTS evidence(
                doc_id TEXT PRIMARY KEY, source TEXT, generation TEXT, reference TEXT UNIQUE,
                retrieved TEXT, raw TEXT, metadata TEXT, scopes TEXT, visibility TEXT);
            CREATE INDEX IF NOT EXISTS retained ON evidence(source,generation);
            CREATE TABLE IF NOT EXISTS memberships(
                doc_id TEXT, project TEXT, product TEXT, stream TEXT,
                PRIMARY KEY(doc_id,project,product,stream));
        """)
        yield db
    finally:
        db.close()


def _remove(db, source, keep=None):
    """Remove primary data, search terms, scope metadata and cached structure together."""
    rows = db.execute("SELECT doc_id FROM evidence WHERE source=? AND generation IS NOT ?",
                      (source, keep)).fetchall()
    for table in ("discovery_fts", "discovery_labels_fts", "discovery_fts_documents",
                  "discovery_source_structure", "memberships", "evidence"):
        db.executemany(f"DELETE FROM {table} WHERE doc_id=?", rows)
    return len(rows)


def purge(db, sources=SOURCES):
    with db:
        db.execute("BEGIN IMMEDIATE")
        removed = sum(_remove(db, s) for s in sources)
        db.executemany("DELETE FROM scans WHERE source=?", [(s,) for s in sources])
        # FTS5 retains deleted terms in old segments until rebuilt.
        for table in ("discovery_fts", "discovery_labels_fts"):
            db.execute(f"INSERT INTO {table}({table}) VALUES('rebuild')")
    return removed


def _scan(db, cfg, source):
    row = db.execute("SELECT * FROM scans WHERE source=?", (source,)).fetchone()
    if not row:
        return {"status": "not collected"}
    if row["boundary"] != boundary(cfg, source):
        return {"status": "settings changed"}
    state = json.loads(row["state"])
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(state["started"])).total_seconds()
    if not 0 <= age <= MAX_AGE:
        state["status"] = "stale"
    return state


def status(db, cfg, sources=SOURCES):
    return {s: {k: v for k, v in _scan(db, cfg, s).items()
                if k not in ("generation", "cursor", "visited", "plan")}
            for s in sources}


def _save(db, source, signature, state):
    db.execute("INSERT OR REPLACE INTO scans VALUES(?,?,?)", (source, signature, encode(state)))


def _put(db, state, item):
    source, kind, key = item["source"], item["kind"], item["key"]
    identity = digest([source, item["instance"], kind, key])
    prior = db.execute("SELECT * FROM evidence WHERE doc_id=?", (identity,)).fetchone()
    scopes = set(item["scopes"])
    if prior and prior["generation"] == state["generation"]:
        state["duplicates"] += 1
        scopes.update(tuple(x) for x in json.loads(prior["scopes"]))
    else:
        state["retrieved"] += 1
    meta = item["metadata"]
    raw = item["raw"]
    ref = digest([identity, raw, meta, item["url"]])
    text = item["text"]
    if not prior or prior["reference"] != ref:
        if text:
            fts._put(db, identity, key, meta.get("project"), kind, meta.get("event_at"),
                     meta.get("updated_at"), item["title"], text, item["url"], source)
            fts._structure(db, identity, meta, item["structure"])
        elif prior:
            for table in ("discovery_fts", "discovery_labels_fts", "discovery_fts_documents",
                          "discovery_source_structure"):
                db.execute(f"DELETE FROM {table} WHERE doc_id=?", (identity,))
    elif prior["generation"] != state["generation"]:
        state["unchanged"] += 1
    db.execute("INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?,?,?,?,?)",
               (identity, source, state["generation"], ref, item["retrieved"], encode(raw),
                encode(meta), encode(sorted(scopes)), "organizational"))
    db.execute("DELETE FROM memberships WHERE doc_id=?", (identity,))
    db.executemany("INSERT INTO memberships VALUES(?,?,?,?)", [(identity, *s) for s in scopes])


def _counts(db, state):
    indexed, total = db.execute("""SELECT count(d.doc_id),count(*) FROM evidence e
        LEFT JOIN discovery_fts_documents d USING(doc_id) WHERE generation=?""",
                                (state["generation"],)).fetchone()
    state.update(indexed=indexed, committed=total, empty=total-indexed)


def sync(db, cfg, source, pages=20, restart=False, note=lambda message: None):
    """Commit each inventory page, its children and its continuation as a unit."""
    from core import knowledge_sources
    if source not in SOURCES or pages < 1:
        raise ValueError("Choose a supported source and a positive page budget")
    signature = boundary(cfg, source)
    with db:
        db.execute("BEGIN IMMEDIATE")
        state = _scan(db, cfg, source)
        if restart or state["status"] not in ("partial", "unavailable", "interrupted"):
            state = dict(generation=uuid.uuid4().hex, started=now(), cursor=None, visited=[],
                         scanned=0, retrieved=0, indexed=0, committed=0, empty=0,
                         duplicates=0, unchanged=0, excluded=0, pages=0, removed=0)
        state.update(status="interrupted", failed=0, reason="")
        _save(db, source, signature, state)
    try:
        feed = knowledge_sources.Feed(cfg, source, note)
        if state.get("plan", feed.signature) != feed.signature:
            raise ValueError("Scope changed")
        state["plan"] = feed.signature
        for _ in range(pages):
            cursor = state["cursor"]
            batch, following, excluded = feed.page(cursor)
            if following and digest(following) in state["visited"]:
                raise ValueError("Repeated source cursor")
            with db:
                db.execute("BEGIN IMMEDIATE")
                current = _scan(db, cfg, source)
                if current.get("generation") != state["generation"] or current["cursor"] != cursor:
                    raise ValueError("Concurrent collection")
                for item in batch:
                    _put(db, state, item)
                state["scanned"] += len(batch) + excluded
                state["excluded"] += excluded
                state["pages"] += 1
                state["cursor"] = following
                state["visited"].append(digest(following))
                _counts(db, state)
                if following is None:
                    state["removed"] = _remove(db, source, state["generation"])
                    state.update(status="complete", finished=now(), visited=[])
                _save(db, source, signature, state)
            note(f"{source}: {state['scanned']} scanned, {state['retrieved']} retrieved, "
                 f"{state['committed']} committed, {state['indexed']} indexed")
            if following is None:
                return status(db, cfg, [source])[source]
        outcome, reason = "partial", "Page budget reached. Run sync again to continue."
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if code in (401, 403, 404):
            outcome, reason = "restricted", "Missing or denied access. Check permissions and sync again."
        elif isinstance(exc, sqlite3.Error):
            outcome, reason = "unavailable", "Storage or indexing failed. Check local storage and retry sync."
        else:
            outcome, reason = "unavailable", "Check source access and scope. Retry sync or use --restart."
    with db:
        db.execute("BEGIN IMMEDIATE")
        saved = _scan(db, cfg, source)
        if saved.get("generation") == state["generation"]:
            saved.update(status=outcome, reason=reason, failed=int(outcome != "partial"))
            _save(db, source, signature, saved)
    return status(db, cfg, [source])[source]


def retrieve(db, cfg, query=None, *, reference=None, source=None, project=None,
             product=None, workstream=None, limit=5, offset=0):
    """Bounded literal search or exact revision lookup, with the same access checks."""
    if source and source not in SOURCES:
        raise ValueError("Choose jira or confluence")
    if not 1 <= limit <= 50 or offset < 0:
        raise ValueError("Use a limit of 1 to 50 and a non-negative offset")
    sources = [source] if source else list(SOURCES)
    where = ["e.visibility='organizational'"]
    params = []
    if reference is not None:
        if not re.fullmatch("[0-9a-f]{64}", reference):
            raise ValueError("Copy the complete reference from knowledge search")
        where.append("e.reference=?")
        params.append(reference)
        fields = "d.body AS passage, st.structure_json AS structure, e.raw"
        join = "JOIN discovery_source_structure st USING(doc_id)"
        order = "e.doc_id"
    else:
        terms = re.findall(r"[^\W_]+", query or "", re.UNICODE)
        if not terms or len(terms) > 24 or len(query) > 512:
            raise ValueError("Search for 1 to 24 words (up to 512 characters)")
        where.append("discovery_fts MATCH ?")
        params.append(" AND ".join('"' + t + '"' for t in terms))
        fields = "snippet(discovery_fts,-1,'[',']',' ... ',24) AS passage"
        join = "JOIN discovery_fts USING(doc_id)"
        order = "bm25(discovery_fts,0,2,1),e.doc_id"
    filters = []
    for column, name in (("project", project), ("product", product), ("stream", workstream)):
        if name is not None:
            if not name.strip():
                raise ValueError("Provide a non-empty scope")
            filters.append(f"m.{column}=? COLLATE NOCASE")
            params.append(name.strip())
    if filters:
        where.append("EXISTS (SELECT 1 FROM memberships m WHERE m.doc_id=e.doc_id AND "
                     + " AND ".join(filters) + ")")
    with db:
        db.execute("BEGIN")
        coverage = status(db, cfg, sources)
        allowed = [s for s in sources if coverage[s]["status"] == "complete"]
        where.append("e.source IN (" + ",".join("?" for s in allowed) + ")")
        sql = f"""SELECT e.source,e.reference,e.retrieved,e.metadata,e.scopes,d.kind,
                  d.source_key,d.title,d.citation AS url,{fields}
                  FROM evidence e JOIN discovery_fts_documents d USING(doc_id) {join}
                  WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?"""
        rows = [dict(r) for r in db.execute(sql, params + allowed + [limit+1, offset])]
    for row in rows:
        for key in ("metadata", "scopes", "structure", "raw"):
            if key in row:
                row[key] = json.loads(row[key])
        row["verified_since"] = coverage[row["source"]]["started"]
    return dict(coverage=coverage, results=rows[:limit], more=len(rows) > limit)
