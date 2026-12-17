"""Live reads can invalidate local material, never grant indexed access."""
from datetime import datetime, timedelta, timezone
from core import http
from core.diagnostics import Fault, classify
import json

from core import knowledge as k


def create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS live_checks (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, unit TEXT, stamp REAL, parent TEXT,
        UNIQUE(source,unit))""")

    additions = {"proof": "TEXT", "boundary": "TEXT", "episode": "INTEGER",
                 "cause": "TEXT DEFAULT 'legacy'", "target": "TEXT", "retry_at": "TEXT",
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
            if kind == "issue":
                data, = db.execute("SELECT raw FROM evidence WHERE doc_id=?", (row["doc_id"],)).fetchone()
                raw = json.loads(data)
            proof = groups.setdefault(token, {"children": {}})
            _record(proof, source, kind, row["doc_id"], raw, meta)
    return groups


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
    return db.execute("""SELECT max(retry_at) FROM live_checks WHERE source=? AND
                       (boundary IS NULL OR boundary=?) AND retry_at>?""",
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
        for token, (name, observation) in proofs.items():
            group = groups.get(token)
            old = db.execute("""SELECT * FROM live_checks WHERE source=? AND unit=?
                             AND (boundary IS NULL OR boundary=?)""", (source, token, signature)).fetchone()
            if not old and not group and not observation and current["status"] in ("not collected", "settings changed"):
                continue
            known = json.loads(old["proof"]) if old and old["proof"] else None
            overlap = old and before is not None and old["seq"] > before
            cause, blocked, attempts = "changed", False, 0
            proof = observation or known or group
            if not observation:
                cause = _failure((failures or {}).get(name), error)
                blocked = bool(old and old["direct"]) or cause in (
                    "denied", "missing", "scope", "ambiguous", "omitted", "unknown")
                attempts = (old["attempts"] if old else 0) + 1
            elif old and old["direct"] and not direct:
                cause, blocked, proof = old["cause"], True, known
            elif (known and known["identity"] != observation["identity"]
                  or group and group["identity"] != observation["identity"]):
                cause, blocked, proof = "identity", True, known or group
            elif ((old and source in k.SOURCES and _older(observation["stamp"], old["stamp"]))
                  or any(_regressed(observation, floor) for floor in (known, group) if floor)):
                cause, blocked, proof = "older", True, known or group
            elif known and not direct and not recovering and not _matches(observation, known):
                cause, blocked, proof = "conflict", True, known
            if overlap and (observation != known or old["direct"]):
                cause, blocked = "overlap", True
            # Only an approved fresh recheck can confirm an existing complete
            # generation in place. Never insert content or extend its lifetime.
            matching = (not blocked and observation and observation == group and complete
                        and (recovering or not old or old["condition"] == "matching"))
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
            # Only approved Jira keys and page IDs. File paths come exclusively
            # from already indexed locators, never from arbitrary user input.
            target = name if source in k.SOURCES and condition != "matching" else None
            retry = _delay(cause, error, attempts)
            db.execute("""INSERT OR REPLACE INTO live_checks
                       (source,unit,stamp,parent,proof,boundary,direct,episode,condition,cause,target,attempts,retry_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (source, token, stamp, proof and proof["parent"], k.encode(proof) if proof else None,
                        signature, int(blocked), (old["episode"] or old["seq"]) if same else None, condition,
                        cause, target, attempts, retry))
            if not matching:
                _visibility(db, source, token, proof)
                held += 1
            elif recovering:
                _visibility(db, source, token, proof, True)
    return held


def reconcile(db, source, state, signature):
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
            # A completed inventory may locate a moved stable Jira identity.
            # Carry its restriction to the new key before trying a direct read.
            if source == "jira" and proof and not group:
                moved = db.execute("SELECT family,metadata FROM evidence WHERE doc_id=?", (proof["identity"],)).fetchone()
                if moved and moved["family"] != token:
                    key = json.loads(moved["metadata"])["issue_key"]
                    db.execute("""UPDATE OR IGNORE live_checks SET unit=?,target=?,direct=1,
                               condition='held',cause='moved' WHERE seq=?""", (moved["family"], key, check["seq"]))
                    unresolved.append((token, proof))
                    continue
            # A specific missing response plus a subsequent comprehensive
            # omission retires the reminder only. Preserve the denial fence.
            if not check["direct"] and check["cause"] in ("matching", "changed", "legacy"):
                cause = "lag" if not group or proof and _regressed(group, proof) else "conflict"
                db.execute("UPDATE live_checks SET condition='held',cause=? WHERE seq=?", (cause, check["seq"]))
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
