"""Count feed calls for a single timeout on the last history request. No live I/O."""
import json
from unittest.mock import patch

import requests

from core import sources
from tests import test_knowledge as fixtures


def run(interrupt=False):
    transport = sources.send
    f = fixtures.EvidenceTests()
    f.setUp()
    try:
        calls = 0
        failed = False

        def search(url, **kw):
            nonlocal calls
            calls += 1
            i = int(kw["json"].get("nextPageToken", "0"))
            rows = [fixtures.issue(f"APP-{n}") for n in range(i+1, i+26)]
            return fixtures.Response(dict(issues=rows, isLast=i == 475,
                                          nextPageToken=str(i+25) if i < 475 else None))

        def children(url, **kw):
            nonlocal calls, failed
            calls += 1
            if not failed and url.endswith("/APP-500/changelog"):
                failed = True
                if interrupt:
                    raise KeyboardInterrupt
                raise requests.Timeout("synthetic")
            return f.send("GET", url, **kw)

        with patch("core.sources.send", transport), patch("core.sources.requests.get", children), \
                patch("core.sources.requests.post", search), patch("core.http.time.sleep") as sleep:
            try:
                first = f.sync(pages=100)
            except KeyboardInterrupt:
                first = fixtures.k.status(f.db, f.cfg)["jira"]
            before = calls
            final = first if first["status"] == "complete" else f.sync(pages=100)
            assert final["status"] == "complete" and final["indexed"] == 1500
            print(json.dumps(dict(interrupted=interrupt, first=first["status"], saved=first["committed"],
                                  calls=before, additional=calls-before, waits=sleep.call_count,
                                  proof=fixtures.k.digest([tuple(r) for r in f.db.execute(
                                      "SELECT reference,scopes FROM evidence ORDER BY doc_id")])[:16])))
    finally:
        f.doCleanups()


if __name__ == "__main__":
    run()
    run(True)
