"""PYTHONPATH=. python scripts/measure_live_recovery.py. Synthetic network and local SQLite only."""
import json
import multiprocessing as mp
import sqlite3
import time
from unittest.mock import patch

import requests

from core import http, knowledge as k, live, live_recovery
from scripts.measure_live import Service, Timed, clock, target
from tests.test_knowledge import EvidenceTests, Response


class Cloud(Service):
    mode = "ok"

    def send(self, method, url, **kwargs):
        def request(path, **kw):
            self.attempts += 1
            time.sleep(.005)
            if self.mode == "timeout":
                raise requests.Timeout
            if path.endswith("/issue/bulkfetch"):
                keys = kw["json"]["issueIdsOrKeys"]
                if self.mode == "partial":
                    keys = keys[:len(keys)//2]
                return Response(dict(issues=[self.expanded(key) for key in keys]))
            if self.mode == "mixed" and path.endswith("/issue/APP-1"):
                raise PermissionError
            return super(Cloud, self).send(method, path, **kw)
        return http.request(request, method, url, **kwargs)

    def expanded(self, key):
        parent = self.parent(int(key[4:]))
        comments = super().send("GET", "/issue/" + key + "/comment").json()["comments"]
        events = super().send("GET", "/issue/" + key + "/changelog").json()["values"]
        parent["fields"]["comment"] = dict(startAt=0, total=len(comments), comments=comments)
        parent["changelog"] = dict(startAt=0, total=len(events), histories=events)
        return parent


def timed(f, cloud, label, action, approvals):
    cloud.attempts = 0
    db = sqlite3.connect(str(f.path / "knowledge.sqlite"), factory=Timed)
    db.row_factory = sqlite3.Row
    try:
        with patch("core.sources.send", cloud.send):
            start = clock()
            try:
                action(db)
            except (requests.Timeout, PermissionError):
                assert not approvals
            elapsed = clock()-start
        state = k.status(db, f.cfg, ["jira"])["jira"]
        print(json.dumps(dict(stage=label, approvals=approvals, requests=cloud.attempts,
                              ms=round(elapsed*1000, 2), writer_ms=round(db.lock*1000, 2),
                              examined=db.visits, held=state.get("held", 0),
                              causes=state.get("live_causes", {}))), flush=True)
        return state.get("held", 0)
    finally:
        db.close()


def interrupted(cfg, event):
    cloud = Cloud(10000, 10)
    cloud.attempts = 0
    def barrier(method, url, **kwargs):
        if cloud.attempts:
            event.set()
            time.sleep(120)
        return cloud.send(method, url, **kwargs)
    with k.connect(cfg) as db, k.writer(cfg), patch("core.sources.send", barrier):
        live_recovery.run(db, cfg, "jira")


def trial(count, mode, inventory):
    f = EvidenceTests()
    f.setUp()
    cloud = Cloud(inventory, 10)
    try:
        with patch("core.sources.send", Service(inventory, 10).send):
            assert f.sync(pages=1000)["indexed"] == inventory * 10
        keys = [f"APP-{n+1}" for n in range(count)]
        def recover(db):
            with k.writer(f.cfg):
                live_recovery.run(db, f.cfg, "jira")
        print(json.dumps(dict(mode=mode, issues=count, records=inventory*10)), flush=True)
        cloud.mode = "timeout"
        assert timed(f, cloud, "failure", lambda db: live.read(db, f.cfg, "issue", keys), 0) == count
        cloud.mode = mode
        if mode == "mixed":
            timed(f, cloud, "denial", lambda db: live.read(db, f.cfg, "issue", [keys[0]]), 0)
        if mode == "stop":
            ctx = mp.get_context("spawn")
            event = ctx.Event()
            proc = ctx.Process(target=interrupted, args=(f.cfg, event))
            proc.start()
            try:
                assert event.wait(30)
                observed = target(f, Service(inventory, 10, .08), "during recovery")
                assert not observed["held"]
                print(json.dumps(observed), flush=True)
            finally:
                proc.terminate()
                proc.join()
            state = k.status(f.db, f.cfg)["jira"]
            integrity = f.db.execute("pragma integrity_check").fetchone()[0]
            assert integrity == "ok" and state["held"] == count - 100
            print(json.dumps(dict(after_termination=state["held"], integrity=integrity)), flush=True)
        remaining = timed(f, cloud, "recheck", recover, 1)
        if mode == "timeout":
            assert timed(f, cloud, "early retry", recover, 1) == count and not cloud.attempts
        else:
            if mode in ("partial", "mixed"):
                assert remaining == (1 if mode == "mixed" else count//2)
                cloud.mode = "ok"
                remaining = timed(f, cloud, "restored", recover, 1)
            assert remaining == 0
        if mode == "stop":
            cloud.conflict = True
            assert timed(f, cloud, "simultaneous conflicts",
                         lambda db: live.read(db, f.cfg, "issue", keys[:100]), 0) == 100
            cloud.conflict = False
            assert timed(f, cloud, "individually confirmed", recover, 1) == 0
    finally:
        f.doCleanups()


if __name__ == "__main__":
    for size in (1, 10, 100):
        trial(size, "ok", 100)
    for scenario in ("partial", "mixed", "timeout"):
        trial(100, scenario, 100)
    trial(200, "stop", 10000)
