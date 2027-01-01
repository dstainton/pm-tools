"""Private, resumable folder inventory. Staging is never a search index."""
import json
from time import monotonic

from core import file_sources as files, knowledge as k, live_checks

BATCH = 1000
DIRECTORIES = 64


def _create(db):
    # Keep setup in the first inventory transaction. executescript would
    # commit the writer's transaction before creating the tables.
    db.execute("""CREATE TABLE IF NOT EXISTS folder_queue(
        source TEXT, path TEXT, PRIMARY KEY(source,path)) WITHOUT ROWID""")
    db.execute("""CREATE TABLE IF NOT EXISTS folder_stage(
        source TEXT, path TEXT, stamp TEXT, pass INTEGER, result TEXT, item TEXT, doc TEXT,
        PRIMARY KEY(source,path)) WITHOUT ROWID""")
    db.execute("CREATE INDEX IF NOT EXISTS folder_work ON folder_stage(source,result,path)")


def clear(db, source):
    # A profile that has never scanned a managed folder has no staging data.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='folder_stage'").fetchone():
        return
    db.execute("DELETE FROM folder_queue WHERE source=?", (source,))
    db.execute("DELETE FROM folder_stage WHERE source=?", (source,))


def _root(feed):
    info = files._check(feed.folder)
    if not info.st_ino:
        raise PermissionError
    return [info.st_dev, info.st_ino]


def _start(db, feed, state, number):
    feed.reset_counts()
    feed.notes.clear()
    root = _root(feed)
    if state["cursor"] and state["cursor"]["root"] != root:
        raise files.InventoryChanged
    state.setdefault("discovered", 0)
    state.update(cursor=dict(root=root, sweep=number, listing=True, found=0),
                 stage="inventory", skips={}, files=feed.coverage)
    db.execute("INSERT INTO folder_queue VALUES(?, '')", (feed.source,))


def _list(db, cfg, feed, state):
    cursor, source = state["cursor"], feed.source
    for _ in range(DIRECTORIES):
        row = db.execute("SELECT path FROM folder_queue WHERE source=? LIMIT 1", (source,)).fetchone()
        if not row:
            db.execute("DELETE FROM folder_stage WHERE source=? AND pass<>?", (source, cursor["sweep"]))
            cursor["listing"] = False
            break
        folder = feed.folder / row[0]
        if folder != feed.folder and (feed.folder not in folder.parents or ".." in folder.parts):
            raise PermissionError
        for key, stamp in feed.directory(folder, cursor["root"][0]):
            if stamp is None:
                db.execute("INSERT INTO folder_queue VALUES(?,?)", (source, key))
                continue
            cursor["found"] += 1
            feed.check_count(cursor["found"])
            if not cursor["found"] % 1000:
                files.check_space(cfg)
            db.execute("""INSERT INTO folder_stage VALUES(?,?,?,?,'pending',NULL,NULL)
                ON CONFLICT(source,path) DO UPDATE SET pass=excluded.pass, stamp=excluded.stamp,
                result=CASE WHEN stamp=excluded.stamp THEN result ELSE 'pending' END,
                item=CASE WHEN stamp=excluded.stamp THEN item END""",
                       (source, key, k.encode(stamp), cursor["sweep"]))
        db.execute("DELETE FROM folder_queue WHERE source=? AND path=?", (source, row[0]))
        if feed.visited >= 5000:
            break
    state.update(files=feed.coverage, skips=feed.notes)
    if cursor["sweep"] == 1 or not cursor["listing"]:
        state["discovered"] = cursor["found"]
        state.pop("rechecked", None)
    else:
        state["rechecked"] = cursor["found"]
    if not cursor["listing"]:
        if db.execute("SELECT count(*) FROM folder_stage WHERE source=?", (source,)).fetchone()[0] != cursor["found"]:
            raise files.InventoryChanged
        state["stage"] = "documents"
        _totals(db, source, state)


def _totals(db, source, state):
    counts = dict(db.execute("""SELECT result,count(*) FROM folder_stage
                             WHERE source=? GROUP BY result""", (source,)))
    counts.pop("pending", None)
    state["scanned"] = sum(counts.values())
    state["excluded"] = counts.pop("unreadable", 0)
    state["file_changes"] = counts


def _read(db, cfg, feed, state, deadline):
    source = feed.source
    changes = []
    rows = db.execute("""SELECT path,stamp FROM folder_stage
                       WHERE source=? AND result='pending' ORDER BY path LIMIT ?""", (source, BATCH)).fetchall()
    size = 0
    for key, stamp in rows:
        if changes and (monotonic() >= deadline or size >= 4 * 1024 ** 2):
            break
        identity = k.digest([source, str(feed.folder), "file", key])
        old = db.execute("SELECT metadata FROM evidence WHERE doc_id=? AND generation=?",
                         (identity, state["prior"])).fetchone()
        try:
            item = feed.record(key, json.loads(stamp))
        except (FileNotFoundError, files.InventoryChanged):
            # A new metadata pass must confirm removal or find the replacement.
            return changes, True
        result = "unreadable"
        payload = None
        if item:
            if item["reused"] and old and json.loads(old[0])["stamp"] == item["metadata"]["stamp"]:
                result = "unchanged"
            else:
                result = "updated" if old else "new"
                payload = k.encode(item)
                size += len(payload.encode("utf-8"))
        changes.append((result, payload, identity, source, key))
    files.check_space(cfg, size * 4)
    return changes, False


def _finish(db, cfg, feed, state, signature):
    source = feed.source
    _totals(db, source, state)
    counts = state["file_changes"]
    # Do not copy or re-index unchanged payloads. Promote everything in one transaction.
    needed = db.execute("SELECT sum(length(CAST(item AS BLOB))) FROM folder_stage WHERE source=?",
                        (source,)).fetchone()[0] or 0
    files.check_space(cfg, 4 * needed)
    kept = db.execute("""UPDATE evidence SET generation=? WHERE source=? AND generation=?
                        AND doc_id IN (SELECT doc FROM folder_stage WHERE source=? AND result='unchanged')""",
                      (state["generation"], source, state["prior"], source)).rowcount
    if kept != counts.get("unchanged", 0):
        raise k.Fault("storage")
    state.update(unchanged=kept, retrieved=kept, by_type=dict(file=kept))
    for row in db.execute("SELECT item FROM folder_stage WHERE source=? AND item IS NOT NULL", (source,)):
        item = json.loads(row[0])
        item["scopes"] = [tuple(scope) for scope in item["scopes"]]
        k._put(db, state, item)
    k._counts(db, state)
    if state["committed"] != sum(counts.values()):
        raise k.Fault("storage")
    state["unchanged"] = counts.get("unchanged", 0)
    state["removed"] = k._remove(db, source, state["generation"])
    state.update(status="complete", finished=k.now(), cursor=None, prior=None,
                 watermark=state["started"], recovered=state.pop("recovering", False))
    state["last_complete"] = state["finished"]
    if state["mode"] == "full":
        state["last_full"] = state["started"]
    state["files"]["unreadable"] = state["excluded"]
    state["files"]["skipped_files"] += state["excluded"]
    if state["excluded"]:
        state["skips"]["unreadable, encrypted or parser limit"] = state["excluded"]
    state["limitations"] = [f"{n} skipped ({why}). Check originals." for why, n in state["skips"].items()]
    live_checks.reconcile(db, source, state, signature)
    k._compare(state)
    clear(db, source)


def collect(db, cfg, source, state, signature, pages, previous, progress):
    feed = files.Feed(cfg, source, progress, previous, defer=True)
    deadline = monotonic() + 120
    for _ in range(pages):
        files.check_space(cfg)
        cursor = state["cursor"]
        if cursor and cursor["root"] != _root(feed):
            raise files.InventoryChanged
        reading = cursor and not cursor["listing"]
        if reading:
            changes, moved = _read(db, cfg, feed, state, min(deadline, monotonic() + 5))
        with db:
            db.execute("BEGIN IMMEDIATE")
            current = k._scan(db, cfg, source)
            if (current.get("generation") != state["generation"] or current["cursor"] != cursor
                    or current["status"] != "interrupted"):
                raise k.Fault("changed")
            if not cursor:
                _create(db)
                clear(db, source)
                _start(db, feed, state, 1)
            elif not reading:
                feed.coverage, feed.notes = state["files"], state["skips"]
                feed.visited = 0
            if not reading:
                try:
                    _list(db, cfg, feed, state)
                except (FileNotFoundError, NotADirectoryError):
                    # A queued subfolder or an entry vanished. Repeat the metadata
                    # pass and retain checked records whose stamps still match.
                    number = state["cursor"]["sweep"]
                    if number >= 5:
                        raise files.InventoryChanged
                    db.execute("DELETE FROM folder_queue WHERE source=?", (source,))
                    _start(db, feed, state, number + 1)
            else:
                db.executemany("""UPDATE folder_stage SET result=?, item=?, doc=?
                                WHERE source=? AND path=?""", changes)
                state["scanned"] += len(changes)
                for result, *_ in changes:
                    if result == "unreadable":
                        state["excluded"] += 1
                    else:
                        counts = state["file_changes"]
                        counts[result] = counts.get(result, 0) + 1
            pending = db.execute("SELECT 1 FROM folder_stage WHERE source=? AND result='pending' LIMIT 1",
                                 (source,)).fetchone()
            current_pass = state["cursor"]
            if _root(feed) != current_pass["root"]:
                raise files.InventoryChanged
            if not current_pass["listing"] and (not pending or (reading and moved)):
                if not reading and current_pass["sweep"] > 1:
                    _finish(db, cfg, feed, state, signature)
                elif current_pass["sweep"] >= 5:
                    raise files.InventoryChanged
                else:
                    _start(db, feed, state, current_pass["sweep"] + 1)
            if not k._unchanged(cfg) or k._elapsed(state) >= k.MAX_AGE:
                raise k.Fault("changed")
            state["pages"] += 1
            state.update(duration_seconds=k._elapsed(state), cause=None, stalls=0)
            k._save(db, source, signature, state)
        if "rechecked" in state:
            progress(f"{source}: rechecking folder contents, {state['rechecked']} eligible files found")
        else:
            progress(f"{source}: {state['discovered']} eligible, {state['scanned']} checked, "
                     f"{state['excluded']} unreadable")
        if state["status"] == "complete":
            return k.status(db, cfg, [source])[source]
        if monotonic() >= deadline:
            break
    with db:
        db.execute("BEGIN IMMEDIATE")
        saved = k._scan(db, cfg, source)
        if saved.get("generation") == state["generation"] and saved["status"] == "interrupted":
            saved.update(status="partial", cause=None,
                         reason="Progress saved. Continue the folder scan to finish verification.")
            k._save(db, source, signature, saved)
    return k.status(db, cfg, [source])[source]
