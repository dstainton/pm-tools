"""Live reads can invalidate local material, never grant indexed access."""
from datetime import datetime
import json

from core import knowledge as k


def create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS live_checks (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, unit TEXT, stamp REAL, parent TEXT,
        UNIQUE(source,unit))""")

    def pending():
        return ("proof" not in {r[1] for r in db.execute("PRAGMA table_info(live_checks)")},
                "family" not in {r[1] for r in db.execute("PRAGMA table_info(evidence)")})

    if not any(pending()):
        return
    # Serialize the first open only, and recheck after waiting for another
    # upgrader. A legacy parent-only marker cannot certify the children.
    with db:
        db.execute("BEGIN IMMEDIATE")
        checks, families = pending()
        if checks:
            db.execute("ALTER TABLE live_checks ADD COLUMN proof TEXT")
            db.execute("ALTER TABLE live_checks ADD COLUMN boundary TEXT")
            db.execute("ALTER TABLE live_checks ADD COLUMN episode INTEGER")
            db.execute("ALTER TABLE live_checks ADD COLUMN direct INTEGER DEFAULT 1")
            db.execute("ALTER TABLE live_checks ADD COLUMN condition TEXT DEFAULT 'held'")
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


def observe(db, cfg, source, observations, *, before=None, direct=True, missing=False):
    """Prepare fingerprints outside the writer. Retry the indexed lookup on a competing commit."""
    signature = k.boundary(cfg, source)
    proofs = {k.digest(name): _observed(source, records) for name, records in observations.items()}
    version = db.execute("PRAGMA data_version").fetchone()[0]
    groups = _units(db, source, proofs)
    held = 0
    with db:
        db.execute("BEGIN IMMEDIATE")
        if version != db.execute("PRAGMA data_version").fetchone()[0]:
            groups = _units(db, source, proofs)
        current = k._scan(db, cfg, source)
        for token, proof in proofs.items():
            group = groups.get(token)
            old = db.execute("""SELECT * FROM live_checks WHERE source=? AND unit=?
                             AND (boundary IS NULL OR boundary=?)""", (source, token, signature)).fetchone()
            # A matching read needs no restriction now. Protect it through
            # the next independent verification in case search lags later.
            matching = (proof and proof == group and current["status"] == "complete"
                        and (not old or old["condition"] == "matching"))
            if not old and not group and not proof and current["status"] in ("not collected", "settings changed"):
                continue
            known = json.loads(old["proof"]) if old and old["proof"] else None
            overlap = old and before is not None and old["seq"] > before
            blocked = not proof or bool(overlap and (proof != known or old["direct"]))
            if old:
                # Only an independent successful direct read can reset a
                # denial, resolve an ambiguous overlap or replace a conflict.
                if (old["direct"] and not direct or known and not direct and not _matches(proof, known)
                        or proof and (source in k.SOURCES and _older(proof["stamp"], old["stamp"])
                                      or known and _regressed(proof, known))):
                    blocked = True
                    proof = known
                if not proof:
                    proof = known
            if blocked and not proof:
                proof = group
            condition = "matching" if matching else "held"
            if missing and direct and not overlap:
                condition = "missing"
            same = old and proof == known and blocked == bool(old["direct"]) and old["condition"] == condition
            stamp = proof["stamp"] if proof else None
            if old and source in k.SOURCES and _older(stamp, old["stamp"]):
                stamp = old["stamp"]
            db.execute("""INSERT OR REPLACE INTO live_checks
                       (source,unit,stamp,parent,proof,boundary,direct,episode,condition) VALUES(?,?,?,?,?,?,?,?,?)""",
                       (source, token, stamp, proof and proof["parent"], k.encode(proof) if proof else None,
                        signature, int(blocked), (old["episode"] or old["seq"]) if same else None, condition))
            if not matching:
                _visibility(db, source, token, proof)
                held += 1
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
                check["seq"] > state.get("before_live", 0) or check["direct"] or not _matches(group, proof)):
            # A specific missing response plus a subsequent comprehensive
            # omission retires the reminder only. Preserve the denial fence.
            if check["condition"] == "matching":
                db.execute("UPDATE live_checks SET condition='held' WHERE seq=?", (check["seq"],))
            elif check["condition"] in ("missing", "absent"):
                alias = source == "jira" and proof and db.execute(
                    "SELECT 1 FROM evidence WHERE doc_id=?", (proof["identity"],)).fetchone()
                if group or alias:
                    if check["condition"] == "absent":
                        db.execute("UPDATE live_checks SET condition='held' WHERE seq=?", (check["seq"],))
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
