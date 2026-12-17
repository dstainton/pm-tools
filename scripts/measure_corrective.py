"""Run with PYTHONPATH=. from either M6 checkout. No real network, credentials or timers."""
import collections
from contextlib import ExitStack
import json
import sys
import time
import tracemalloc
from unittest.mock import patch

import requests

from core import http, knowledge as k
from tests import test_knowledge as fixtures

BASE = "--baseline" in sys.argv
if not BASE:
    from core import live


class Reply(fixtures.Response):
    status_code = 200
    headers = {}


class Trial:
    def __init__(self, f, count):
        self.f = f
        self.rows = {}
        for i in range(count):
            key = f"APP-{i+1}"
            raw = fixtures.issue(key, "Orchid " + str(i) + " status" * (1 + i % 13))
            raw["id"] = str(i+1)
            if i == 0:
                raw["fields"].update(issuetype={"name": "Epic"}, components=[{"name": "Routing"}])
            if i:
                raw["fields"]["parent"] = {"key": "APP-1"}
            self.rows[key] = raw
        self.last = key
        self.revoked = False

    def send(self, method, url, **kwargs):
        return http.request(self.reply, method, url, **kwargs)

    def reply(self, url, **kwargs):
        path = url.split("/rest/api/3/")[1]
        data = kwargs.get("json") or {}
        endpoint = path if not path.startswith("issue/APP") else (path.split("/")[2:] or ["direct"])[0]
        self.calls[endpoint] += 1
        start = time.perf_counter()
        time.sleep(.03 if self.count == 25 else .0005)
        self.wait += time.perf_counter() - start
        late = (path.endswith(self.last+"/changelog") or
                path == "issue/bulkfetch" and next(reversed(self.rows.values()))["id"] in data["issueIdsOrKeys"])
        if late and self.failure:
            cause, self.failure = self.failure, None
            if cause == "interrupt":
                raise KeyboardInterrupt
            if cause == "rate":
                res = Reply({})
                res.status_code = 429
                res.headers = {"Retry-After": "0"}
                return res
            raise requests.Timeout
        if self.deny:
            res = Reply({})
            res.status_code = 403
            raise requests.HTTPError(response=res)
        if path == "search/jql":
            start = int(data.get("nextPageToken", 0))
            end = start + data["maxResults"]
            pool = list(self.rows.values())
            if " AND issuetype " in data["jql"] and " OR " not in data["jql"]:
                pool = [] if "NOT IN" in data["jql"] else pool[:1]
            rows = pool[start:end]
            if data["fields"] == ["key"]:
                rows = [dict(key=r["key"], id=r["id"]) for r in rows]
            result = dict(issues=rows, isLast=end >= len(pool),
                          nextPageToken=str(end) if end < len(pool) else None)
        elif path == "issue/bulkfetch":
            result = dict(issues=[self.expand(self.rows[n if n.startswith("APP-") else "APP-"+n]) for n in data["issueIdsOrKeys"]])
        else:
            key = path.split("/")[1]
            row = self.rows[key]
            if endpoint == "direct":
                result = row
            elif endpoint == "comment":
                result = self.expand(row)["fields"]["comment"]
            else:
                result = dict(values=self.f.events, isLast=True)
        self.size += len(json.dumps(result).encode())
        return Reply(result)

    def expand(self, row):
        n = int(row["id"])
        comments = [] if self.revoked and n == 1 else [
            dict(id=str(i+1), body="Text " * (n % 50 + 1), created="2025-01-01")
            for i in range(1 + n % 3)]
        return dict(row, fields=dict(row["fields"], comment=dict(startAt=0, total=len(comments),
                                                                 comments=comments)),
                    changelog=dict(startAt=0, total=1, histories=self.f.events))

    def phase(self, name, action, failure=None, deny=False):
        self.calls = collections.Counter()
        self.wait = self.size = self.sql = self.puts = 0
        self.failure, self.deny = failure, deny
        def timed(key):
            fn = getattr(k, key)
            def call(*args, **kw):
                start = time.perf_counter()
                try:
                    return fn(*args, **kw)
                finally:
                    self.sql += time.perf_counter() - start
                    self.puts += int(key == "_put")
            return call
        with ExitStack() as stack:
            for key in ("_put", "_remove", "_counts", "_save"):
                stack.enter_context(patch.object(k, key, timed(key)))
            tracemalloc.start()
            cpu, start = time.process_time(), time.perf_counter()
            try:
                state = action()
            except KeyboardInterrupt:
                state = dict(status="interrupted")
            elapsed, cpu = time.perf_counter()-start, time.process_time()-cpu
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        f = self.f
        snapshot = k.status(f.db, f.cfg)["jira"]
        usable = snapshot["status"] == "complete"
        refs = [tuple(row) for row in f.db.execute(
            "select reference,scopes from evidence where visibility='organizational' order by doc_id")] if usable else []
        output = dict(n=self.count, phase=name, requests=sum(self.calls.values()), endpoints=self.calls,
                      bytes=self.size, elapsed=round(elapsed, 5), wait=round(self.wait, 5),
                      db_handlers=round(self.sql, 5), cpu=round(cpu, 5), peak_kib=peak//1024,
                      disk_kib=sum(p.stat().st_size for p in f.path.glob("*") if p.is_file())//1024,
                      puts=self.puts, status=state.get("status", state.get("mode")), available=len(refs),
                      records=state.get("records"), proof=k.digest(refs))
        print(json.dumps(output), flush=True)
        if name not in ("denied", "denied_again", "interrupt", "in_progress"):
            assert output["status"] in ("complete", "targeted"), state
        if name in ("denied", "denied_again", "interrupt", "in_progress"):
            assert not usable

    def run(self):
        f = self.f
        self.count = len(self.rows)
        def ordinary():
            return f.sync(pages=500, **({} if BASE else {"mode": "incremental"}))
        def target(key, value):
            return lambda: live.read(f.db, f.cfg, key, value)
        with patch("core.sources.send", self.send), patch("core.sources.fetch_jira_keys", fixtures.ORIGINAL_KEYS), \
                patch("requests.Session.request", side_effect=AssertionError):
            self.phase("initial", lambda: f.sync(pages=500))
            self.phase("unchanged", ordinary)
            self.rows["APP-1"]["fields"].update(summary="Changed", updated="2025-02-02")
            if not BASE:
                self.phase("single", target("issue", ["APP-1"]))
                self.phase("group", target("issue", ["APP-1", "APP-2", "APP-3"]))
                self.phase("product", target("product", "P"))
                self.phase("workstream", target("workstream", "W"))
            self.phase("one", ordinary)
            for row in list(self.rows.values())[1:6]:
                row["fields"].update(summary="Revised", updated="2025-02-03")
            self.phase("several", ordinary)
            self.phase("late", ordinary, "timeout")
            self.phase("rate", ordinary, "rate")
            self.phase("interrupt", ordinary, "interrupt")
            self.phase("continue", ordinary)
            self.phase("denied", ordinary, deny=True)
            self.phase("denied_again", ordinary, deny=True)
            self.revoked = True
            self.phase("revoked", ordinary)
            del self.rows["APP-2"]
            self.phase("deleted_or_moved", ordinary)
            if not BASE:
                with k.writer(f.cfg):
                    def during():
                        with patch("core.knowledge_sources.Feed.page", side_effect=KeyboardInterrupt):
                            try:
                                f.sync()
                            except KeyboardInterrupt:
                                pass
                        return live.read(f.db, f.cfg, "issue", ["APP-1"])
                    self.phase("in_progress", during)
                self.phase("resume_full", lambda: f.sync(pages=500))


if __name__ == "__main__":
    for count in ((2000,) if "--large" in sys.argv else (25, 500, 1000, 2000)):
        fixture = fixtures.EvidenceTests()
        fixture.setUp()
        try:
            Trial(fixture, count).run()
        finally:
            fixture.doCleanups()
