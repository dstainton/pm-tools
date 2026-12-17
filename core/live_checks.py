"""Protect indexed families across live reads and independently authorized rechecks."""
from datetime import datetime, timedelta, timezone
import json

from core import http, jira_time, knowledge as k
from core.diagnostics import Fault, classify


def create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS live_checks (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, unit TEXT, stamp REAL, parent TEXT,
        UNIQUE(source,unit))""")

    db.execute("""CREATE TABLE IF NOT EXISTS live_waits (
        source TEXT PRIMARY KEY, boundary TEXT, retry_at TEXT)""")
    additions = {"proof": "TEXT", "boundary": "TEXT", "episode": "INTEGER",
                 "cause": "TEXT DEFAULT 'legacy'", "target": "TEXT", "identity": "TEXT",
                 "attempts": "INTEGER DEFAULT 0", "direct": "INTEGER DEFAULT 1", "condition": "TEXT DEFAULT 'held'"}

    def pending():
        return (additions.keys() - {r[1] for r in db.execute("PRAGMA table_info(live_checks)")},
                "family" not in {r[1] for r in db.execute("PRAGMA table_info(evidence)")})

    if not any(pending()):
        return
    # Serialize the first open only, and recheck after waiting for another
    # upgrader. A legacy parent-only marker cannot certify the children.
    with db:
        db.execute("BEGIN IMMEDIATE")
        checks, families = pending()
        for column in sorted(checks):
            db.execute(f"ALTER TABLE live_checks ADD COLUMN {column} {additions[column]}")
        if families:
            db.execute("ALTER TABLE evidence ADD COLUMN family TEXT")
            for row in db.execute("SELECT doc_id,metadata FROM evidence ORDER BY rowid"):
                meta = json.loads(row["metadata"])
                loc = meta["locator"]
                token = family(loc["kind"], loc["source_key"], meta)
                db.execute("UPDATE evidence SET family=? WHERE doc_id=?", (token, row["doc_id"]))
            db.execute("CREATE INDEX by_family ON evidence(source,family)")
        if "identity" in checks:
            for row in db.execute("SELECT seq,proof FROM live_checks WHERE proof IS NOT NULL").fetchall():
                db.execute("UPDATE live_checks SET identity=? WHERE seq=?",
                           (json.loads(row["proof"]).get("identity"), row["seq"]))
            db.execute("CREATE INDEX live_identity ON live_checks(source,identity)")
        if "target" in checks:
            from core.live_recovery import _target
            for row in db.execute("SELECT * FROM live_checks").fetchall():
                target = _target(db, row["source"], row)
                if target:
                    db.execute("UPDATE live_checks SET target=? WHERE seq=?", (target, row["seq"]))


def family(kind, key, meta):
    unit = meta["parent"] if kind in ("comment", "event") else meta.get("issue_key", key)
    return k.digest(str(unit))


def sequence(db):
    return db.execute("SELECT coalesce((SELECT seq FROM sqlite_sequence WHERE name='live_checks'),0)").fetchone()[0]


def _stamp(source, meta):
    try:
        if source == "jira":
            value = meta["updated_at"].replace("Z", "+00:00")
            if len(value) > 5 and value[-5] in "+-" and value[-4:].isdigit():
                value = value[:-2] + ":" + value[-2:]
            return datetime.fromisoformat(value).timestamp()
        if source == "confluence":
            return int(meta["revision"])
        # File clock changes cannot prove content order. Match bytes.
        return None
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
        return None


def _parent(source, raw, meta):
    # GET and bulkfetch can describe different expansions of the same issue.
    # Compare the requested parent fields, independent of transport decorations.
    if source == "jira":
        return k.digest([str(raw.get("id") or raw["key"]), raw["key"], raw["fields"]])
    return meta["content_digest"] if source == "confluence" else meta["sha256"]


def _record(proof, source, kind, identity, raw, meta):
    if kind in ("comment", "event"):
        proof["children"][identity] = [_stamp(source, meta), meta["content_digest"]]
    else:
        proof.update(identity=identity, stamp=_stamp(source, meta), parent=_parent(source, raw, meta))


def _observed(source, records):
    if not records:
        return None
    proof = {"children": {}}
    for item in records:
        identity = k.digest([source, item["instance"], item["kind"], item["key"]])
        _record(proof, source, item["kind"], identity, item["raw"], item["metadata"])
    return proof


def _units(db, source, tokens):
    groups = {}
    for token in tokens:
        for row in db.execute("SELECT doc_id,metadata FROM evidence WHERE source=? AND family=?", (source, token)):
            meta = json.loads(row["metadata"])
            kind = meta["locator"]["kind"]
            raw = None
            legacy = kind == "event" and jira_time.normalized(meta.get("event_at")) != meta.get("event_at")
            if kind == "issue" or legacy:
                data, = db.execute("SELECT raw FROM evidence WHERE doc_id=?", (row["doc_id"],)).fetchone()
                raw = json.loads(data)
                if legacy:
                    meta["content_digest"] = k.digest(jira_time.semantic(raw))
            proof = groups.setdefault(token, {"children": {}})
            _record(proof, source, kind, row["doc_id"], raw, meta)
    # During an in-progress move children may temporarily outlive their
    # parent. Such a group can never be used to release evidence.
    return {key: proof for key, proof in groups.items() if "identity" in proof}


def _older(candidate, floor):
    return floor is not None and (candidate is None or candidate < floor)


def _regressed(candidate, known):
    if _older(candidate["stamp"], known["stamp"]):
        return True
    return any(_older(stamp, known["children"][key][0])
               for key, (stamp, _) in candidate["children"].items() if key in known["children"])


def _matches(candidate, known):
    """No parent edit grants permission for a different set of children."""
    if not candidate or not known or candidate.get("identity") != known["identity"]:
        return False
    if _regressed(candidate, known) or candidate["children"].keys() != known["children"].keys():
        return False
    if candidate["parent"] != known["parent"] and (
            known["stamp"] is None or candidate["stamp"] == known["stamp"]):
        return False
    for key, (stamp, content) in candidate["children"].items():
        prior, digest = known["children"][key]
        if digest != content and (prior is None or stamp == prior):
            return False
    return True


def _visibility(db, source, token, proof, visible=False):
    db.execute("UPDATE evidence SET visibility=? WHERE source=? AND family=?",
               ("organizational" if visible else "withheld", source, token))
    # A moved Jira issue retains its stable ID even when a lagging search
    # still lists the old key. Never allow the old alias to escape the hold.
    if source == "jira" and proof and not visible:
        db.execute("""UPDATE evidence SET visibility='withheld' WHERE source=? AND family=(
            SELECT family FROM evidence WHERE doc_id=? AND family<>?)""",
                   (source, proof["identity"], token))


def wait_until(db, cfg, source):
    return db.execute("""SELECT max(retry_at) FROM live_waits WHERE source=? AND
                       boundary=? AND retry_at>?""",
                      (source, k.boundary(cfg, source), k.now())).fetchone()[0]


def _failure(stage, error):
    from core.file_sources import DocumentMissing
    if stage in ("unreached", "omitted", "denied", "record"):
        return stage
    if isinstance(error, (KeyboardInterrupt, EOFError)):
        return "cancelled"
    if isinstance(error, http.RequestLimit):
        return "budget"
    if isinstance(error, DocumentMissing):
        return "missing"
    code = classify(error)
    if stage == "batch" and code in ("denied", "missing", "scope", "pagination", "record"):
        return "ambiguous"
    if code == "missing" and (stage == "child" or not isinstance(error, Fault)):
        return "record"
    return code


def _delay(cause, error, failures):
    seconds = 0
    if cause in ("rate", "server"):
        seconds = http.retry_after_seconds(getattr(error, "response", None))
    if failures > 1 and cause in ("timeout", "connection", "server", "rate"):
        seconds = max(seconds, min(300, 5 * 2 ** min(failures-2, 6)))
    if seconds:
        try:
            return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()
        except OverflowError:
            return datetime.max.replace(tzinfo=timezone.utc).isoformat()


def observe(db, cfg, source, observations, *, before=None, direct=True, failures=None, error=None, recovering=False):
    """Keep network work and normal fingerprinting outside the write transaction."""
    signature = k.boundary(cfg, source)
    proofs = {k.digest(name): (name, _observed(source, rows)) for name, rows in observations.items()}
    version = db.execute("PRAGMA data_version").fetchone()[0]
    groups = _units(db, source, proofs)
    held = 0
    with db:
        db.execute("BEGIN IMMEDIATE")
        if version != db.execute("PRAGMA data_version").fetchone()[0]:
            groups = _units(db, source, proofs)
        current = k._scan(db, cfg, source)
        complete = current["status"] == "complete"
        deadline = _delay(classify(error), error, 1) if error else None
        for token, (name, observation) in proofs.items():
            group = groups.get(token)
            old = db.execute("""SELECT * FROM live_checks WHERE source=? AND unit=?
                             AND (boundary IS NULL OR boundary=?)""", (source, token, signature)).fetchone()
            if not old and not group and not observation and (
                    current["status"] in ("not collected", "settings changed") or source not in k.SOURCES):
                continue
            known = json.loads(old["proof"]) if old and old["proof"] else None
            overlap = old and before is not None and old["seq"] > before
            cause, blocked, attempts = "changed", False, 0
            proof = observation or known or group
            if not observation:
                cause = _failure((failures or {}).get(name), error)
                repeated_omission = cause == "omitted" and old and old["cause"] == "omitted"
                blocked = bool(old and old["direct"] or repeated_omission) or cause in (
                    "denied", "missing", "scope", "ambiguous", "unknown")
                attempts = (old["attempts"] if old else 0) + 1
            elif old and old["direct"] and not direct:
                cause, blocked, proof = old["cause"], True, known
            elif (known and known["identity"] != observation["identity"]
                  or group and group["identity"] != observation["identity"]):
                cause, blocked, proof = "identity", True, known or group
            elif ((old and source in k.SOURCES and _older(observation["stamp"], old["stamp"]))
                  or any(_regressed(observation, floor) for floor in (known, group) if floor)):
                cause, blocked, proof = "older", True, known or group
            elif known and not direct and not _matches(observation, known):
                cause, blocked, proof = "conflict", True, known
            if overlap and (observation != known or old["direct"] or old["attempts"]):
                cause, blocked = "overlap", True
            # Only an approved fresh recheck can confirm an existing complete
            # generation in place. Never insert content or extend its lifetime.
            matching = (not blocked and observation and observation == group and complete
                        and (recovering or not old or old["condition"] == "matching"))
            if matching and recovering and source == "jira" and db.execute(
                    """SELECT 1 FROM live_checks WHERE source=? AND identity=? AND unit<>?
                    AND condition<>'matching' AND (boundary=? OR boundary IS NULL)""",
                    (source, observation["identity"], token, signature)).fetchone():
                matching, blocked, cause = False, True, "identity"
            condition = "matching" if matching else "held"
            if matching:
                cause = "matching"
            elif cause == "missing" and direct:
                condition = "missing"
            elif recovering and cause == "changed" and old and old["cause"] in ("conflict", "lag", "disputed") and proof == known:
                cause = "disputed"
            same = old and proof == known and blocked == bool(old["direct"]) and old["condition"] == condition and old["cause"] == cause
            stamp = proof["stamp"] if proof else None
            if old and source in k.SOURCES and _older(stamp, old["stamp"]):
                stamp = old["stamp"]
            # Retain only a validated key, page ID or authorized relative file
            # locator, including through a later inventory omission.
            target = name if source in k.SOURCES or observation or group else old["target"]
            retry = _delay(cause, error, attempts)
            if retry and (not deadline or retry > deadline):
                deadline = retry
            db.execute("""INSERT OR REPLACE INTO live_checks
                       (source,unit,stamp,parent,proof,boundary,direct,episode,condition,cause,target,attempts,identity)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (source, token, stamp, proof and proof["parent"], k.encode(proof) if proof else None,
                        signature, int(blocked), (old["episode"] or old["seq"]) if same else None, condition,
                        cause, target, attempts, proof and proof["identity"]))
            if not matching:
                _visibility(db, source, token, proof)
                held += 1
            elif recovering:
                _visibility(db, source, token, proof, True)
        if deadline:
            prior = wait_until(db, cfg, source)
            db.execute("INSERT OR REPLACE INTO live_waits VALUES(?,?,?)",
                       (source, signature, max(deadline, prior or "")))
    return held


def _moves(db, signature):
    # Move the hold with the stable Jira ID. Consolidate a second pending
    # check at the destination only if neither revision floor would be lost.
    pending = db.execute("""SELECT * FROM live_checks WHERE source='jira' AND proof IS NOT NULL
                          AND (boundary IS NULL OR boundary=?)""", (signature,)).fetchall()
    for check in pending:
        proof = json.loads(check["proof"])
        row = db.execute("SELECT family,metadata FROM evidence WHERE doc_id=?", (proof["identity"],)).fetchone()
        if not row or row["family"] == check["unit"] or db.execute(
                "SELECT 1 FROM evidence WHERE source='jira' AND family=? LIMIT 1", (check["unit"],)).fetchone():
            continue
        key = json.loads(row["metadata"])["issue_key"]
        other = db.execute("SELECT * FROM live_checks WHERE source='jira' AND unit=?", (row["family"],)).fetchone()
        if other:
            prior = json.loads(other["proof"]) if other["proof"] else None
            if prior and (prior["identity"] != proof["identity"] or _regressed(proof, prior)
                          or not prior["children"].keys() <= proof["children"].keys()):
                db.execute("UPDATE live_checks SET condition='held',cause='identity',direct=1 WHERE seq=?",
                           (check["seq"],))
                continue
            db.execute("DELETE FROM live_checks WHERE seq=?", (other["seq"],))
        db.execute("""UPDATE live_checks SET unit=?,target=?,direct=1,condition='held',cause='moved'
                      WHERE seq=?""", (row["family"], key, check["seq"]))


def reconcile(db, source, state, signature):
    if source == "jira":
        _moves(db, signature)
    checks = db.execute("SELECT * FROM live_checks WHERE source=?", (source,)).fetchall()
    unresolved = []
    resolved = 0
    for check in checks:
        token = check["unit"]
        proof = json.loads(check["proof"]) if check["proof"] else None
        group = _units(db, source, [token]).get(token)
        # An omission is not a negative direct read. Keep the gap even
        # when the candidate generation contains no rows to withhold.
        if check["boundary"] in (None, signature) and (
                check["seq"] > state.get("before_live", 0) or check["direct"]
                or check["attempts"] or not _matches(group, proof)):
            # A specific missing response plus a subsequent comprehensive
            # omission retires the reminder only. Preserve the denial fence.
            if not check["direct"] and check["cause"] in ("matching", "changed", "legacy"):
                cause = "lag" if not group or proof and _regressed(group, proof) else "conflict"
                db.execute("UPDATE live_checks SET condition='held',cause=? WHERE seq=?",
                           (cause, check["seq"]))
            elif check["condition"] in ("missing", "absent"):
                alias = source == "jira" and proof and db.execute(
                    "SELECT 1 FROM evidence WHERE doc_id=?", (proof["identity"],)).fetchone()
                if group or alias:
                    db.execute("UPDATE live_checks SET condition='held',cause='returned' WHERE seq=?", (check["seq"],))
                elif (check["condition"] == "missing" and state.get("mode", "full") == "full"
                      and check["seq"] <= state.get("before_live", 0)):
                    db.execute("UPDATE live_checks SET condition='absent' WHERE seq=?", (check["seq"],))
                    state["confirmed_missing"] = state.get("confirmed_missing", 0) + 1
            unresolved.append((token, proof))
        else:
            resolved += int(check["condition"] != "matching")
            _visibility(db, source, token, proof, True)
            db.execute("DELETE FROM live_checks WHERE seq=?", (check["seq"],))
    for token, proof in unresolved:
        _visibility(db, source, token, proof)
    if resolved:
        state["resolved_live"] = resolved
