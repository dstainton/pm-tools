"""Remaining review reproductions. Only synthetic sources and private temporary state."""
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import requests

from commands import maintenance
from core import answers, health, http, knowledge as k, live
from tests.test_corrective import Case, expanded, fixtures, test_file_sources


class Recovery(Case):
    def seed(self, count):
        self.keys = [f"APP-{i+1}" for i in range(count)]
        self.f.issues = [fixtures.issue(name) for name in self.keys]
        self.f.keys.return_value = self.keys
        self.assertEqual(self.f.sync()["indexed"], count*3)

    def service(self, method, url, **kwargs):
        if url.endswith("/issue/bulkfetch"):
            keys = kwargs["json"]["issueIdsOrKeys"]
            return fixtures.Response(dict(issues=[expanded(self.f, r) for r in self.f.issues if r["key"] in keys]))
        for row in self.f.issues:
            if url.endswith("/issue/" + row["key"]):
                return fixtures.Response(row)
        return self.f.send(method, url, **kwargs)

    def failure(self, keys, error=TimeoutError):
        with patch("core.sources.send", side_effect=error), self.assertRaises(error):
            live.read(self.db, self.cfg, "issue", keys)

    def state(self):
        return k.status(self.db, self.cfg, ["jira"])["jira"]

    def recover(self):
        return self.run_cli("recover", "--source", "jira")["coverage"]["jira"]

    def test_independent_timeout_sequence(self):
        self.seed(101)
        keys = self.keys[:100]
        self.failure(keys)
        self.assertTrue(all(row["url"].split("/")[-1].startswith("APP-101") for row in self.f.hits()))
        self.f.sync()
        with patch("core.sources.send", self.service):
            live.read(self.db, self.cfg, "issue", keys)
        self.assertFalse(self.f.sync().get("held"))

    def test_interrupt_workstream_resume_from_doctor(self):
        self.seed(104)
        with patch("core.sources.send", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            live.read(self.db, self.cfg, "workstream", "W")
        state = self.state()
        self.assertEqual(state["live_causes"], {"timeout": 100, "unreached": 4})
        self.assertEqual(state["direct_required"], 0)
        def interrupt(method, url, **kwargs):
            if len(kwargs["json"]["issueIdsOrKeys"]) < 100:
                raise KeyboardInterrupt
            return self.service(method, url, **kwargs)
        with patch("core.sources.send", interrupt), self.assertRaises(KeyboardInterrupt):
            self.recover()
        self.assertEqual(self.state()["live_causes"], {"cancelled": 4})
        out = io.StringIO()
        with patch("core.sources.send", side_effect=self.service) as requests_sent, redirect_stdout(out), patch(
                "commands.setup._ask", side_effect=["3", "1"]):
            states = {"jira": health.inspect(self.cfg)["jira"]}
            items = health.concerns(self.cfg, states)
            maintenance.action(self.cfg, items[0].action, items, states)
        self.assertEqual(requests_sent.call_count, 1)
        self.assertIn("No outstanding live checks", out.getvalue())
        self.assertNotIn("Orchid", out.getvalue())
        self.assertFalse(self.state().get("held"))

    def test_new_comment_after_agreement(self):
        self.seed(1)
        with patch("core.sources.send", self.service):
            live.read(self.db, self.cfg, "issue", self.keys)
            self.f.comments.append(dict(id="5", body="Brandnew", created="2025-08-01"))
            self.f.sync()
            self.assertFalse(self.f.hits("Brandnew"))
            item = health.concerns(self.cfg, {"jira": self.state()})[0]
            self.assertEqual(item.action, "live")
            with patch("commands.setup._ask", return_value="1"):
                maintenance.action(self.cfg, item.action, [item], {})
            self.assertTrue(self.f.hits("Brandnew"))

    def test_partial_batched_then_denied_and_return(self):
        self.seed(10)
        self.failure(self.keys)
        before = self.state()
        health.defer(self.cfg, health.concerns(self.cfg, {"jira": before}), "2099-01-01")
        row = self.f.issues.pop()
        with patch("core.sources.send", self.service):
            self.assertEqual(self.recover()["live_causes"], {"omitted": 1})
        self.f.issues.append(row)
        self.failure([row["key"]], PermissionError)
        self.assertFalse(health.concerns(self.cfg, {"jira": self.state()})[0].until)
        with patch("core.sources.send", self.service):
            live.read(self.db, self.cfg, "issue", self.keys)
            self.assertEqual(self.f.sync(mode="incremental")["direct_required"], 1)
            self.assertFalse(self.recover().get("held"))
        self.assertEqual(before["baseline"], self.state()["baseline"])

    def test_authentication_rate_and_backoff(self):
        self.seed(3)
        self.failure(self.keys)
        for status, cause in [(401, "login"), (429, "rate")]:
            response = requests.Response()
            response.status_code = status
            response.headers["Retry-After"] = "70"
            with patch("core.sources.send", side_effect=requests.HTTPError(response=response)) as reads:
                state = self.recover()
                self.assertEqual(state["live_causes"], {cause: 3})
                self.assertEqual(reads.call_count, 1)
                if status == 429:
                    self.assertGreater(state["live_wait"], k.now())
                    self.recover()
                    self.f.sync()
                    reads.assert_called_once()
        self.assertFalse(self.f.hits())

    def test_consecutive_failures_and_budget(self):
        self.seed(3)
        self.failure(self.keys)
        with patch("core.sources.send", side_effect=TimeoutError) as reads:
            for _ in range(3):
                self.assertIn("live_wait", self.recover())
            reads.assert_called_once()
        with http.limited_requests(1), patch("core.http.time.sleep"), self.assertRaises(http.RequestLimit):
            http.bounded_reads(http.request)(lambda *a, **kw: (_ for _ in ()).throw(requests.Timeout()),
                                              "GET", "https://example.org")

    def test_overlap_denial_during_recovery(self):
        self.seed(2)
        self.failure(self.keys)
        def race(*args, **kwargs):
            with k.connect(self.cfg) as db, patch("core.sources.send", side_effect=PermissionError), self.assertRaises(PermissionError):
                live.read(db, self.cfg, "issue", ["APP-1"])
            return self.service(*args, **kwargs)
        with patch("core.sources.send", race):
            self.assertEqual(self.recover()["direct_required"], 1)
            self.assertTrue(all("APP-2" in row["url"] for row in self.f.hits()))

    def test_fresh_recheck_resolves_child_set_and_move(self):
        self.seed(2)
        with patch("core.sources.send", self.service):
            for change in ("history", "edited", "hidden", "visible", "moved"):
                live.read(self.db, self.cfg, "issue", self.keys)
                if change == "history":
                    self.f.events.append(dict(self.f.events[0], id="8"))
                if change == "edited":
                    self.f.comments[0]["body"] = "Edit"
                if change == "hidden":
                    self.f.comments = []
                if change == "visible":
                    self.f.comments = [dict(id="4", body="Returned")]
                if change == "moved":
                    self.f.issues[0]["key"] = "APP-31"
                self.assertTrue(self.f.sync().get("held"), change)
                self.assertFalse(self.recover().get("held"), change)

    def test_wiki_move_and_same_clock_file(self):
        self.f.sync("confluence")
        live.read(self.db, self.cfg, "page", "11")
        self.f.pages["11"]["ancestors"] = [{"id": "10"}, {"id": "12"}]
        self.assertTrue(self.f.sync("confluence").get("held"))
        self.assertFalse(self.run_cli("recover", "--source", "confluence")["coverage"]["confluence"].get("held"))
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        path = lib.folder / "Plan.txt"
        path.write_text("Initial")
        lib.sync()
        live.read(lib.db, lib.cfg, "document", "Plan.txt", root="files:Plans")
        path.write_text("Changed")
        self.assertTrue(lib.sync().get("held"))
        from core import live_recovery
        self.assertFalse(live_recovery.run(lib.db, lib.cfg, "files:Plans")["coverage"]["files:Plans"].get("held"))


class Dates(Case):
    def test_original_citation_exception(self):
        self.f.sync()
        event = next(r for r in self.f.hits() if r["kind"] == "event")
        row = self.f.hits(reference=event["reference"])[0]
        row["metadata"]["event_at"] = 1492071429
        cite = answers._citation(row, ["orchid"], 1)
        self.assertIn("date unverified", cite["observation"])
        self.assertIsNone(cite["event_at"])

    def test_numeric_bulk_and_expanded_individual_equivalence(self):
        self.f.issues.append(fixtures.issue("APP-2"))
        self.f.events[0]["created"] = "1970-01-18T06:27:50.429+0000"
        self.f.sync()
        before = {r["reference"] for r in self.f.hits()}
        def send(method, url, **kwargs):
            if url.endswith("issue/bulkfetch"):
                rows = [expanded(self.f, row) for row in self.f.issues]
                for row in rows:
                    row["changelog"]["histories"] = [dict(self.f.events[0], created=1492071429)] if expansion else []
                return fixtures.Response(dict(issues=rows))
            if url.endswith("changelog/bulkfetch"):
                return fixtures.Response(dict(issueChangeLogs=[
                    dict(issueId=row["id"], changeHistories=[dict(self.f.events[0], created=1492071429)])
                    for row in self.f.issues]))
            return self.f.send(method, url, **kwargs)
        for expansion in (False, True):
            with patch("core.sources.send", side_effect=send) as reads:
                live.read(self.db, self.cfg, "issue", ["APP-1", "APP-2"])
                self.f.events[0]["created"] = "1970-01-18T01:27:50.429000-05:00"
                state = self.f.sync(mode="incremental")
                self.assertFalse(state.get("held"))
                self.assertEqual(state["unchanged"], 6)
                self.assertEqual(sum(c.args[1].endswith("/changelog") for c in reads.call_args_list), 4)
            self.assertEqual(self.f.sync()["unchanged"], 6)
            self.assertEqual({r["reference"] for r in self.f.hits()}, before)
        self.assertEqual({r[0] for r in self.db.execute("SELECT event_time FROM discovery_fts_documents WHERE kind='event'")},
                         {"1970-01-18T06:27:50.429000+00:00"})

    def test_legacy_bad_dates_and_saved_filter(self):
        self.f.events = [dict(self.f.events[0], id=str(n), created=stamp) for n, stamp in enumerate([
            "2024-01-02T00:00:00.000001+0200", "2024-01-01T21:55:00Z", "2024-01-02", None, "bad", 1492071429])]
        self.f.sync()
        with self.db:
            for row in self.db.execute("SELECT metadata,doc_id FROM evidence"):
                meta = json.loads(row[0])
                if meta["locator"]["kind"] == "event" and not meta.get("event_at"):
                    meta.update(event_at=1492071429, created_at=1492071429)
                    self.db.execute("UPDATE evidence SET metadata=? WHERE doc_id=?", (k.encode(meta), row[1]))
        self.run_cli("ask", "Orchid", "--source", "jira", "--as-of", "2024-01-01", "--save", "old")
        result = self.run_cli("resume", "old")
        self.assertEqual([c["event_at"] for c in result["citations"] if c["kind"] == "event"],
                         ["2024-01-01T21:55:00.000000+00:00", "2024-01-01T22:00:00.000001+00:00"])
        self.assertIn("unverified dates", str(result["gaps"]))
        self.assertNotIn("1492071429", str(self.run_cli("ask", "Orchid", "--source", "jira")))
        from core import jira_time
        for invalid in (False, [], {}, 1492071429000, "2024-02-30", "2024-01-01T01:02:03.1234567Z", "2024-01-01T01:02:03"):
            self.assertIsNone(jira_time.normalized(invalid))
