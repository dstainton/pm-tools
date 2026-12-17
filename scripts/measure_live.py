"""Run with PYTHONPATH=. on either review tree. Local generated Jira, two processes."""
import json
import multiprocessing as mp
import sqlite3
import sys
import time
import tracemalloc
from unittest.mock import patch

from core import knowledge as k, live, live_checks
from tests.test_knowledge import EvidenceTests, issue, Response

clock = time.perf_counter


class Service:
    def __init__(self, count, size, latency=0):
        self.count, self.size, self.latency = count, size, latency
        self.conflict = False
        self.calls = 0

    def send(self, method, url, **kwargs):
        self.calls += 1
        if self.latency:
            time.sleep(self.latency)
        if method == "POST":
            data = kwargs["json"]
            pos = int(data.get("nextPageToken", 0))
            end = min(self.count, pos + data["maxResults"])
            return Response(dict(issues=[self.parent(n+1) for n in range(pos, end)], isLast=end == self.count,
                                 nextPageToken=str(end) if end < self.count else None))
        tail = url.split("/issue/")[1].split("/")
        n = int(tail[0][4:])
        if len(tail) == 1:
            return Response(self.parent(n))
        # Vary family size by one in each direction without changing total.
        children = self.size - 1 + (1 if n % 2 else -1)
        comments = children // 2
        if tail[1] == "comment":
            return Response(dict(total=comments, comments=[
                dict(id=str(i), body="Update " * (1 + (n + i) % 89), created="2025-01-02")
                for i in range(comments)]))
        return Response(dict(isLast=True, values=[
            dict(id=str(i), created="2025-01-01", items=[dict(field="Status", fromString="Open", toString="Done")])
            for i in range(children - comments)]))

    def parent(self, n):
        row = issue("APP-" + str(n), "Changed" if self.conflict else "Plan")
        row["id"] = str(n)
        row["fields"]["description"]["content"][0]["text"] = "Detail " * (3 + n % 399)
        return row


class Timed(sqlite3.Connection):
    lock = acquired = visits = 0

    def execute(self, sql, *args):
        cur = super().execute(sql, *args)
        if sql == "BEGIN IMMEDIATE":
            self.acquired = clock()
        if "FROM evidence WHERE source=?" in sql and sql.startswith("SELECT doc_id"):
            def count(cursor, row):
                self.visits += 1
                return sqlite3.Row(cursor, row)
            cur.row_factory = count
        return cur

    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            if self.acquired:
                self.lock += clock() - self.acquired
                self.acquired = 0


def target(f, service, phase):
    service.calls = 0
    lookup = 0
    original = live_checks._units

    def timed(*args):
        nonlocal lookup
        start = clock()
        groups = original(*args)
        lookup += clock() - start
        return groups

    with sqlite3.connect(str(f.path / "knowledge.sqlite"), factory=Timed) as db:
        db.row_factory = sqlite3.Row
        with patch.object(live_checks, "_units", timed), patch("core.sources.send", service.send):
            tracemalloc.start()
            start = clock()
            result = live.read(db, f.cfg, "issue", ["APP-1"])
            seconds = clock() - start
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
    db.close()
    return dict(phase=phase, seconds=round(seconds, 6), lookup_ms=round(1000 * lookup, 3),
                lock_ms=round(1000 * db.lock, 3), examined=db.visits, returned=result["records"],
                peak_kib=peak // 1024, calls=service.calls, held=result.get("held"))


def writer(cfg, service, ready, done):
    with k.connect(cfg) as db, k.writer(cfg), patch("core.sources.send", service.send), patch(
            "core.sources.fetch_jira_keys", return_value=["APP-1"]):
        def note(message):
            if "committed" in message:
                ready.set()
        start = clock()
        result = k.sync(db, cfg, "jira", pages=1000, note=note)
        done.put((round(clock()-start, 5), result["status"], result.get("held", 0)))


def run(f, count, size):
    service = Service(count, size)
    with patch("core.sources.send", service.send):
        started = clock()
        initial = f.sync(pages=1000)
        initial_seconds = round(clock() - started, 4)
        assert initial["indexed"] == count * size, initial
        def disk():
            return (f.path / "knowledge.sqlite").stat().st_size // 1024
        before = disk()
        metrics = []
        direct = Service(count, size, .08)
        metrics.append(target(f, direct, "unchanged"))
        ctx = mp.get_context("spawn")
        # Interrupt a real second process immediately after at least one saved page.
        ready, done = ctx.Event(), ctx.Queue()
        process = ctx.Process(target=writer, args=(f.cfg, service, ready, done))
        process.start()
        assert ready.wait(60)
        process.terminate()
        process.join()
        check = f.db.execute("PRAGMA integrity_check").fetchone()[0]
        partial = k.status(f.db, f.cfg)["jira"]
        assert partial["status"] == "interrupted" and check == "ok", partial
        start = clock()
        resumed = f.sync(pages=1000)
        recovery = round(clock()-start, 5)
        assert resumed["indexed"] == count * size and resumed["started"] == partial["started"]
        passes = []
        for competing in (False, True):
            ready = ctx.Event()
            process = ctx.Process(target=writer, args=(f.cfg, service, ready, done))
            process.start()
            assert ready.wait(60)
            if competing:
                metrics.append(target(f, direct, "during"))
            passes.append(done.get(timeout=300))
            process.join()
            assert passes[-1][1] == "complete"
        direct.conflict = True
        metrics.append(target(f, direct, "conflict"))
        print(json.dumps(dict(issues=count, evidence=size*count, disk_kib=before, initial_s=initial_seconds,
                              saved=partial["committed"], recovery_s=recovery, integrity=check,
                              alone=passes[0], concurrent=passes[1], observations=metrics)), flush=True)


if __name__ == "__main__":
    for n, records in ((2000, 5), (6000, 5), (10000, 5), (10000, 10)):
        if "--small" in sys.argv and n > 2000:
            break
        f = EvidenceTests()
        f.setUp()
        try:
            run(f, n, records)
        finally:
            f.doCleanups()
