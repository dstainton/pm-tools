"""Live reads can invalidate local material, never grant indexed access."""
from datetime import datetime
import json

from core import knowledge as k


def create(db):
    db.execute("""CREATE TABLE IF NOT EXISTS live_checks (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, unit TEXT, stamp REAL, parent TEXT,
        UNIQUE(source,unit))""")
    # Old databases have no family column. Serialize the first open only,
    # including the schema check after waiting for another upgrader.
    def missing():
        return "family" not in {r[1] for r in db.execute("PRAGMA table_info(evidence)")}

    if missing():
        with db:
            db.execute("BEGIN IMMEDIATE")
            if missing():
                db.execute("ALTER TABLE evidence ADD COLUMN family TEXT")
                cursor = db.execute("SELECT doc_id,metadata FROM evidence")
                for row in cursor:
                    meta = json.loads(row["metadata"])
                    loc = meta["locator"]
                    token = family(loc["kind"], loc["source_key"], meta)
                    db.execute("UPDATE evidence SET family=? WHERE doc_id=?", (token, row["doc_id"]))
                db.execute("CREATE INDEX by_family ON evidence(source,family)")


def family(kind, key, meta):
    unit = meta["parent"] if kind in ("comment", "event") else meta.get("issue_key", key)
    return k.digest(str(unit))


def sequence(db):
    return db.execute("SELECT coalesce(max(seq),0) FROM live_checks").fetchone()[0]


def _stamp(source, meta):
    try:
        if source == "jira":
            value = meta["updated_at"].replace("Z", "+00:00")
            if len(value) > 5 and value[-5] in "+-" and value[-4:].isdigit():
                value = value[:-2] + ":" + value[-2:]
            return datetime.fromisoformat(value).timestamp()
        if source == "confluence":
            return int(meta["revision"])
        return meta["stamp"][3]
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
        return None


def _parent(source, raw, meta):
    # GET and bulkfetch can describe different expansions of the same issue.
    # Compare the requested parent fields, independent of transport decorations.
    if source == "jira":
        return k.digest([str(raw.get("id") or raw["key"]), raw["key"], raw["fields"]])
    return meta.get("content_digest")


def _units(db, source, tokens):
    groups = {}
    for token in tokens:
        for row in db.execute("SELECT doc_id,reference,metadata FROM evidence WHERE source=? AND family=?",
                              (source, token)):
            meta = json.loads(row["metadata"])
            child = meta["locator"]["kind"] in ("comment", "event")
            group = groups.setdefault(token, {"ids": [], "refs": set(), "stamp": None})
            if not child:
                group["stamp"] = _stamp(source, meta)
                raw = None
                if source == "jira":
                    data, = db.execute("SELECT raw FROM evidence WHERE doc_id=?", (row["doc_id"],)).fetchone()
                    raw = json.loads(data)
                group["parent"] = _parent(source, raw, meta)
            group["ids"].append((row["doc_id"],))
            group["refs"].add(row["reference"])
    return groups


def _hold(db, group):
    db.executemany("UPDATE evidence SET visibility='withheld' WHERE doc_id=?", group["ids"])


def observe(db, cfg, source, observations):
    """Compare selected families only. No live content or user questions retained."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = k._scan(db, cfg, source)
        if current["status"] in ("not collected", "settings changed"):
            return
        groups = _units(db, source, {k.digest(key) for key in observations})
        for name, records in observations.items():
            token = k.digest(name)
            group = groups.get(token)
            if not group and current.get("finished"):
                continue
            stamp = _stamp(source, records[0]["metadata"]) if records else None
            if group and current["status"] == "complete" and records:
                refs = {k.digest([k.digest([source, i["instance"], i["kind"], i["key"]]),
                                  i["raw"], i["metadata"], i["url"]]) for i in records}
                if group["refs"] == refs:
                    continue
            parent = _parent(source, records[0]["raw"], records[0]["metadata"]) if records else None
            old = db.execute("SELECT stamp,parent FROM live_checks WHERE source=? AND unit=?", (source, token)).fetchone()
            if old and old[0] is not None and (stamp is None or stamp < old[0]):
                stamp, parent = old
            db.execute("INSERT OR REPLACE INTO live_checks(source,unit,stamp,parent) VALUES (?,?,?,?)",
                       (source, token, stamp, parent))
            if group:
                _hold(db, group)


def reconcile(db, source, state):
    checks = db.execute("SELECT * FROM live_checks WHERE source=?", (source,)).fetchall()
    if not checks:
        return
    groups = _units(db, source, {row["unit"] for row in checks})
    for check in checks:
        group = groups.get(check["unit"])
        if group and (check["seq"] > state.get("before_live", 0) or
                      check["stamp"] is not None and
                      (group["stamp"] is None or group["stamp"] < check["stamp"]
                       or group["stamp"] == check["stamp"] and group.get("parent") != check["parent"])):
            _hold(db, group)
        else:
            if group:
                db.executemany("UPDATE evidence SET visibility='organizational' WHERE doc_id=?", group["ids"])
            db.execute("DELETE FROM live_checks WHERE seq=?", (check["seq"],))
