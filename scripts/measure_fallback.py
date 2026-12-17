"""Synthetic request counts and local elapsed times. No service latency injected."""
from collections import Counter
import json
import re
import time
from unittest.mock import patch

import requests

from core import http, knowledge as k, live
from tests import test_knowledge as fixtures


class Reply(fixtures.Response):
    status_code = 200
    headers = {}


class Jira:
    def __init__(self, case):
        self.case = case
        self.calls = Counter()
        self.interrupt = self.change = self.rate = False
        self.parents = {}
        for n in range(1, 201):
            row = fixtures.issue(f"APP-{n}", "Plan " * (1 + n % 17))
            row["id"] = str(n)
            self.parents[str(n)] = row

    def children(self, uid, kind):
        n = int(uid)
        if self.case == "empty":
            return []
        if kind == "comment":
            count = 125 if self.case == "large" and n % 10 == 1 else 1 + n % 4
            if self.case == "restricted" and self.change and n % 4 == 1:
                return []
            return [dict(id=str(i+1), body="Comment " * (1 + n % 16), updated="2025-01-01")
                    for i in range(count)]
        count = 155 if self.case == "long" and n % 10 == 1 else 1 + n % 6
        return [dict(id=str(i+1), created="2025-01-01", items=[
            dict(field="Status", fromString="Open", toString="Review")]) for i in range(count)]

    def expanded(self, uid):
        n, row = int(uid), self.parents[uid]
        comments, events = self.children(uid, "comment"), self.children(uid, "history")
        ratio = {"comments10": 10, "comments50": 50, "comments100": 100, "mixed": 25}.get(self.case, 0)
        truncate = self.case in ("history", "nohistory") or self.case == "mixed" and n % 2 == 0
        return dict(row, fields=dict(row["fields"], comment=dict(
            startAt=0, total=len(comments), comments=comments[:0 if n % 100 < ratio else 100])),
            changelog=dict(startAt=0, total=len(events), histories=events[:0 if truncate else 100]))

    def send(self, method, url, **kwargs):
        return http.request(self.reply, method, url, **kwargs)

    def reply(self, url, **kwargs):
        path = url.split("/rest/api/3/")[1]
        body = kwargs.get("json", {})
        route = path if not path.startswith("issue/APP-") else (path.split("/")[2:] or ["direct"])[0]
        self.calls[route] += 1
        if path == "search/jql":
            ids = list(self.parents)
            jql = body["jql"]
            if jql.startswith("key IN"):
                ids = re.findall(r"APP-([0-9]+)", jql)
            if jql.startswith("labels"):
                ids = ids[:100] if "alpha" in jql else ids[100:]
            start = int(body.get("nextPageToken", 0))
            end = start + body["maxResults"]
            if self.interrupt and start == 100:
                self.interrupt = False
                raise KeyboardInterrupt
            rows = [self.parents[uid] for uid in ids[start:end]]
            if body["fields"] == ["key"]:
                rows = [dict(key=r["key"], id=r["id"]) for r in rows]
            return Reply(dict(issues=rows, isLast=end >= len(ids),
                              nextPageToken=str(end) if end < len(ids) else None))
        if path.endswith("/bulkfetch"):
            if self.case == "nobulk" or self.case == "nohistory" and path.startswith("changelog"):
                response = Reply({})
                response.status_code = 404
                return response
            if self.rate:
                self.rate = False
                response = Reply({})
                response.status_code = 429
                response.headers = {"Retry-After": "0"}
                return response
            ids = body["issueIdsOrKeys"]
            if path == "issue/bulkfetch":
                return Reply(dict(issues=[self.expanded(uid) for uid in reversed(ids)]))
            # Deliberately split histories across pages.
            events = [(uid, item) for uid in ids for item in self.children(uid, "history")]
            start = int(body.get("nextPageToken", 0))
            end = start + min(250, body["maxResults"])
            rows = {}
            for uid, item in events[start:end]:
                rows.setdefault(uid, []).append(item)
            return Reply(dict(issueChangeLogs=[dict(issueId=uid, changeHistories=items)
                                               for uid, items in rows.items()],
                              nextPageToken=str(end) if end < len(events) else None))
        uid = path.split("/")[1][4:]
        if route == "direct":
            return Reply(self.parents[uid])
        rows = self.children(uid, route)
        start = kwargs["params"]["startAt"]
        name = "comments" if route == "comment" else "values"
        return Reply(dict(startAt=start, total=len(rows), isLast=start+100 >= len(rows),
                          **{name: rows[start:start+100]}))

    def run(self, f):
        f.cfg.update(products=[dict(abbrev="P"), dict(abbrev="Q")], workstreams=[
            dict(abbrev="A", product="P", jira_jql="labels = alpha"),
            dict(abbrev="B", product="Q", jira_jql="labels = beta")])
        def phase(label, action):
            self.calls.clear()
            start = time.perf_counter()
            try:
                result = action()
            except KeyboardInterrupt:
                result = {"status": "interrupted"}
            seconds = time.perf_counter() - start
            status = result.get("status", result.get("mode"))
            assert status == ("interrupted" if label == "interrupt" else
                              "targeted" if label == "target" else "complete"), result
            refs = [tuple(r) for r in f.db.execute(
                "SELECT reference,scopes FROM evidence WHERE visibility='organizational' ORDER BY doc_id"
            )] if status == "complete" else []
            total = sum(self.calls.values())
            print(json.dumps(dict(case=self.case, phase=label, calls=total, endpoints=self.calls,
                                  local_s=round(seconds, 4), projected80_s=round(seconds+.08*total, 3),
                                  projected250_s=round(seconds+.25*total, 3), status=status,
                                  records=len(refs) or result.get("records"), proof=k.digest(refs))), flush=True)
            return refs
        with patch("core.sources.send", self.send), patch("core.sources.fetch_jira_keys", fixtures.ORIGINAL_KEYS), \
                patch("requests.Session.request", side_effect=AssertionError):
            initial = phase("initial", f.sync)
            self.change = True
            self.rate = self.case == "rate"
            def batch():
                return f.sync(mode="incremental")
            current = phase("incremental", batch)
            assert (initial != current) == (self.case == "restricted")
            assert phase("full", f.sync) == current
            phase("target", lambda: live.read(f.db, f.cfg, "issue", ["APP-1"]))
            self.interrupt = True
            phase("interrupt", batch)
            assert phase("recovery", batch) == current


if __name__ == "__main__":
    for case in ("empty", "typical", "comments10", "comments50", "comments100", "history", "mixed",
                 "large", "long", "nobulk", "nohistory", "restricted", "rate"):
        f = fixtures.EvidenceTests()
        f.setUp()
        try:
            Jira(case).run(f)
        finally:
            f.doCleanups()
