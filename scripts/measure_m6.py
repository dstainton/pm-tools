"""Run from the target checkout with PYTHONPATH=. No credentials or remote calls."""
import json
import time
import tracemalloc
from unittest.mock import patch

from tests import test_knowledge as fixtures


def measure(count, volume):
    f = fixtures.EvidenceTests()
    f.setUp()
    try:
        f.issues = [fixtures.issue(f"APP-{i+1}") for i in range(count)]
        f.comments = [dict(f.comments[0], id=str(i+1)) for i in range(volume)]
        f.events = [dict(f.events[0], id=str(i+1)) for i in range(volume)]
        calls = recounts = 0

        def trace(sql):
            nonlocal recounts
            recounts += int("count(d.doc_id)" in sql)

        def read(method, url, **kwargs):
            nonlocal calls
            calls += 1
            if phase == "late" and url.endswith(f"/APP-{count}/changelog"):
                raise TimeoutError
            if method == "POST":
                request = kwargs["json"]
                i = int(request.get("nextPageToken", 0))
                j = i + request["maxResults"]
                return fixtures.Response(dict(issues=f.issues[i:j], isLast=j >= count,
                                              nextPageToken=str(j) if j < count else None))
            return f.send(method, url, **kwargs)

        f.db.set_trace_callback(trace)
        with patch("core.sources.send", read):
            for phase in ("initial", "unchanged", "one_edit", "late", "continue", "revoked"):
                if phase == "one_edit":
                    f.issues[0]["fields"].update(summary="Updated", updated="2025-02-02")
                if phase == "revoked":
                    f.comments = []
                calls = recounts = 0
                tracemalloc.start()
                t = time.perf_counter()
                state = f.sync(pages=500)
                elapsed = time.perf_counter() - t
                peak = tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                assert state["status"] == ("unavailable" if phase == "late" else "complete"), state
                rows = f.db.execute("SELECT reference,scopes FROM evidence ORDER BY doc_id").fetchall()
                print(json.dumps(dict(n=count, children=volume, phase=phase, requests=calls,
                                      saved=state["committed"], recounts=recounts, seconds=round(elapsed, 4),
                                      peak_kib=peak//1024, disk_kib=sum(p.stat().st_size for p in f.path.glob("*") if p.is_file())//1024,
                                      proof=fixtures.k.digest([tuple(r) for r in rows])[:16])), flush=True)
    finally:
        f.doCleanups()


if __name__ == "__main__":
    for scenario in [(25, 1), (500, 1), (25, 30)]:
        measure(*scenario)
