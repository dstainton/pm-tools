"""Replays for the final M6 review. No credentials or workplace services."""
import io
import os
import sqlite3
from contextlib import redirect_stdout
from unittest.mock import patch

from commands import intentions, knowledge as cli, maintenance
from core import health, knowledge as k, live, live_checks
from tests.test_corrective import Case, fixtures, test_file_sources
from tests import test_corrective as previous


class Independence(Case):
    def test_unavailable_peer(self):
        self.f.sync()
        with patch("core.sources.list_confluence_inventory", side_effect=TimeoutError):
            self.assertEqual(self.f.sync("confluence")["status"], "unavailable")
            for command in (["sync"], ["refresh", "--scheduled", "--adaptive"], ["sync", "--full"]):
                with self.subTest(command=command), patch("core.sources.send", side_effect=previous.Batched.read.__get__(self)) as calls:
                    result = self.run_cli(*command)["coverage"]
                    self.assertTrue(calls.called)
                    self.assertEqual(result["jira"]["activity"], "refreshed")
                    self.assertEqual(result["jira"]["mode"], "full" if "--full" in command else "incremental")
                    self.assertEqual(result["confluence"]["status"], "unavailable")


    def test_continue_only_and_independent_folder(self):
        self.f.sync()
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        root = lib.folder
        for i in range(11):
            (root / f"{i}.txt").write_text("Agenda")
        self.cfg["file_roots"] = [test_file_sources.root(root)]
        self.assertEqual(self.f.sync("files:Plans", pages=1)["status"], "partial")
        with patch("core.sources.send", side_effect=previous.Batched.read.__get__(self)) as calls:
            result = self.run_cli("sync", "--pages", "1")["coverage"]
            self.assertTrue(calls.called)
            self.assertEqual(result["files:Plans"]["activity"], "resumed")
            self.assertEqual(result["files:Plans"]["indexed"], 11)
            calls.reset_mock()
            result = self.run_cli("sync", "--continue")["coverage"]
            calls.assert_not_called()
            self.assertEqual(result["jira"]["activity"], "skipped")
            out = io.StringIO()
            with redirect_stdout(out):
                cli._print({"coverage": result})
            self.assertIn("Verify a source", out.getvalue())

    def test_guided_and_pending_jira(self):
        self.f.sync("confluence")
        with patch("core.knowledge_sources.Feed.page", return_value=([], [0, "next"], 0)):
            self.f.sync(pages=1, mode="incremental")
        with patch("commands.setup._ask", side_effect=["2", "1", "y"]), patch.object(
                maintenance, "invoke", side_effect=lambda cfg, cmd, *args: self.run_cli(*args)) as invoked:
            before = k.status(self.db, self.cfg)["confluence"]["started"]
            intentions.refresh(self.cfg)
            invoked.assert_called_once_with(self.cfg, "knowledge", "sync")
            self.assertNotEqual(before, k.status(self.db, self.cfg)["confluence"]["started"])
        with patch("commands.setup._ask", side_effect=["3", "2", "y"]), patch.object(
                maintenance, "invoke") as invoked:
            maintenance.action(self.cfg, "refresh", [], {})
            invoked.assert_called_once_with(self.cfg, "knowledge", "sync", "--continue")

    def test_full_after_incremental_checkpoint(self):
        with patch("core.knowledge_sources.Feed.page", return_value=([], [0, "next"], 0)):
            self.f.sync(pages=1, mode="incremental")
        with patch("core.sources.send", side_effect=previous.Batched.read.__get__(self)) as calls:
            result = self.run_cli("sync", "--full", "--source", "jira")["coverage"]["jira"]
            self.assertEqual(calls.call_args_list[0].kwargs["json"]["nextPageToken"], "next")
            self.assertEqual((result["activity"], result["mode"]), ("resumed", "full"))


class Families(Case):
    def direct(self, key="APP-1", row=None):
        def send(method, url, **kwargs):
            if url.endswith("/" + key):
                return fixtures.Response(row or fixtures.issue(key))
            return self.f.send(method, url, **kwargs)
        with patch("core.sources.send", send):
            return live.read(self.db, self.cfg, "issue", [key], question="secretQuestion")

    def test_deleted_child_same_parent(self):
        self.f.sync()
        comments, self.f.comments = self.f.comments, []
        self.direct()
        self.f.comments = comments
        self.f.sync()
        self.assertFalse(self.f.hits("comment"))

    def test_lagging_inventory(self):
        self.f.sync()
        self.direct("APP-2")
        self.assertEqual(self.f.sync().get("held"), 1)
        self.assertTrue(self.f.hits())
        self.f.issues.append(fixtures.issue("APP-2"))
        self.assertFalse(self.f.sync().get("held"))

    def test_initial_agreement_before_lagging_inventory(self):
        self.f.sync()
        self.assertFalse(self.direct()["held"])
        self.assertTrue(self.f.hits())
        self.f.issues[0]["fields"]["updated"] = "2024-01-01"
        self.assertEqual(self.f.sync()["held"], 1)
        self.assertFalse(self.f.hits())
        self.f.issues = [fixtures.issue()]
        self.assertFalse(self.f.sync().get("held"))

    def test_denied_requires_direct_recheck(self):
        self.f.sync()
        with patch("core.sources.send", side_effect=PermissionError), self.assertRaises(PermissionError):
            live.read(self.db, self.cfg, "issue", ["APP-1"])
        self.f.sync()
        self.assertFalse(self.f.hits())
        self.direct()
        self.assertFalse(self.f.hits())
        self.assertFalse(self.f.sync().get("held"))
        self.assertTrue(self.f.hits())


    def test_meeting_saved_reopen_and_reappearance(self):
        self.f.issues.append(fixtures.issue("APP-2"))
        self.f.sync()
        self.run_cli("ask", "Orchid", "--source", "jira", "--save", "daily")
        ref = next(r["reference"] for r in self.f.hits() if r["source_key"] == "APP-1/4")
        comments, self.f.comments = self.f.comments, []
        self.direct()
        self.assertFalse(self.run_cli("show", ref)["results"])
        self.assertIn("Live checks", str(self.run_cli("resume", "daily")["warnings"]))
        self.assertTrue(health.limited(self.cfg, object()))
        self.f.comments = comments
        self.f.issues[0]["fields"]["updated"] = "2025-03-01"
        with patch("core.sources.send", previous.Batched.read.__get__(self)):
            result = self.f.sync(mode="incremental")
        self.assertEqual(result["held"], 1)
        self.assertTrue(all("APP-2" in r["url"] for r in self.f.hits()))
        self.direct(row=self.f.issues[0])
        self.assertFalse(self.run_cli("show", ref)["results"])
        self.assertFalse(self.f.sync().get("held"))
        self.assertTrue(self.run_cli("show", ref)["results"])
        self.assertNotIn("Live checks", str(self.run_cli("resume", "daily")))
        self.assertNotIn("secretQuestion", " ".join(self.db.iterdump()))

    def test_child_versions_and_history(self):
        self.f.sync()
        self.f.comments[0].update(updated="2025-01-04", body="Different")
        self.f.events[0]["items"][0]["toString"] = "Observed"
        self.direct()
        self.f.comments[0].update(updated="2025-01-03", body="Older")
        self.assertEqual(self.f.sync()["held"], 1)
        self.f.comments[0].update(updated="2025-01-04", body="Conflict")
        self.assertEqual(self.f.sync()["held"], 1)
        self.f.comments[0].update(updated="2025-01-05", body="Later")
        self.f.events, events = [], self.f.events
        self.assertEqual(self.f.sync()["held"], 1)
        self.f.events = events
        self.assertFalse(self.f.sync().get("held"))
        self.assertTrue(self.f.hits("Later"))

    def test_missing_then_verified_absence_reappearance_stays_guarded(self):
        self.f.sync()
        response = fixtures.Response({})
        response.status_code = 404
        with patch("core.sources.send", return_value=response), self.assertRaises(ValueError):
            live.read(self.db, self.cfg, "issue", ["APP-1"])
        self.f.issues = []
        self.assertEqual(self.f.sync(mode="incremental")["held"], 1)
        result = self.f.sync()
        self.assertEqual(result["confirmed_missing"], 1)
        self.assertNotIn("held", result)
        self.f.issues = [fixtures.issue()]
        self.assertTrue(self.f.sync()["direct_required"])
        self.assertFalse(self.f.hits())
        self.direct()
        self.assertFalse(self.f.sync().get("held"))
        self.assertTrue(self.f.hits())

    def test_identical_overlapping_read_cannot_reverse_denial(self):
        self.f.sync()
        before = live_checks.sequence(self.db)
        with patch("core.sources.send", side_effect=PermissionError), self.assertRaises(PermissionError):
            live.read(self.db, self.cfg, "issue", ["APP-1"])
        with patch("core.live_checks.sequence", return_value=before):
            self.direct()
        self.assertTrue(self.f.sync()["direct_required"])
        self.assertFalse(self.f.hits())

    def test_older_and_overlapping_direct_reads(self):
        self.f.sync()
        before = live_checks.sequence(self.db)
        newer = fixtures.issue(title="Newer")
        newer["fields"]["updated"] = "2026-01-01"
        self.direct(row=newer)
        with patch("core.live_checks.sequence", return_value=before):
            self.direct()
        self.assertTrue(self.f.sync()["direct_required"])
        self.direct(row=newer)
        self.assertEqual(self.f.sync()["held"], 1)
        self.f.issues = [newer]
        self.assertFalse(self.f.sync().get("held"))

    def test_interrupted_before_observation(self):
        with patch("core.knowledge_sources.Feed.page", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.f.sync(mode="incremental")
        self.direct()
        with patch("core.sources.send", previous.Batched.read.__get__(self)):
            self.assertEqual(self.f.sync()["held"], 1)
        self.assertFalse(self.f.hits())
        self.assertFalse(self.f.sync().get("held"))

    def test_wiki_child_and_missing_page(self):
        self.f.sync("confluence")
        with patch("core.sources.list_confluence_comments", return_value=([], False)):
            live.read(self.db, self.cfg, "page", "11")
        self.assertEqual(self.f.sync("confluence")["held"], 1)
        live.read(self.db, self.cfg, "page", "11")
        self.assertFalse(self.f.sync("confluence").get("held"))
        self.f.pages["18"] = fixtures.page("18", "<p>New</p>")
        live.read(self.db, self.cfg, "page", "18")
        del self.f.pages["18"]
        self.assertEqual(self.f.sync("confluence")["held"], 1)

    def test_identical_file_times(self):
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        path = lib.folder / "Plan.txt"
        path.write_text("Before")
        lib.sync()
        stamp = path.stat().st_mtime_ns
        def change(text):
            path.write_text(text)
            os.utime(path, ns=(stamp, stamp))
        change("Newest")
        live.read(lib.db, lib.cfg, "document", "Plan.txt", root="files:Plans")
        change("Before")
        self.assertEqual(lib.sync()["held"], 1)
        self.assertFalse(lib.find("Before"))
        change("Newest")
        self.assertFalse(lib.sync().get("held"))
        self.assertTrue(lib.find("Newest"))

    def test_indexed_lookup_migration_rollback(self):
        self.f.issues.extend(fixtures.issue(f"APP-{n}") for n in range(2, 20))
        self.f.sync()
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE live_checks(seq INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT,
                    unit TEXT, stamp REAL, parent TEXT, proof TEXT, UNIQUE(source,unit))""")
        db.execute("CREATE TABLE evidence AS SELECT '' AS doc_id,'' AS source,'' AS metadata WHERE 0")
        with db:
            db.executemany("INSERT INTO evidence VALUES(?,?,?)", self.db.execute(
                "SELECT doc_id,source,metadata FROM evidence"))
        with patch.object(live_checks, "family", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            live_checks.create(db)
        self.assertNotIn("family", [r[1] for r in db.execute("PRAGMA table_info(evidence)")])
        live_checks.create(db)
        live_checks.create(db)
        self.assertIn("condition", [r[1] for r in db.execute("PRAGMA table_info(live_checks)")])
        self.assertEqual(db.execute("SELECT count(*) FROM evidence WHERE family=?", (k.digest("APP-1"),)).fetchone()[0], 3)
        plan = db.execute("EXPLAIN QUERY PLAN SELECT doc_id,metadata FROM evidence WHERE source=? AND family=?",
                          ("jira", k.digest("APP-1"))).fetchone()
        self.assertIn("by_family", plan[3])
        with patch.object(live_checks, "_record", wraps=live_checks._record) as checks:
            self.assertEqual(self.direct()["held"], 0)
            self.assertEqual(checks.call_count, 6)


class Lifecycle(Case):
    def test_live_growth_and_recurrence(self):
        states = {"jira": dict(status="complete", indexed=42, held=1)}
        item, = health.concerns(self.cfg, states)
        health.defer(self.cfg, [item], "2099-01-01")
        self.assertEqual(health.concerns(self.cfg, states)[0].until, "2099-01-01")
        states["jira"]["held"] = 2
        with self.subTest("worsening"):
            self.assertFalse(health.concerns(self.cfg, states)[0].until)
        states["jira"]["held"] = 0
        self.assertFalse(health.concerns(self.cfg, states))
        states["jira"]["held"] = 1
        self.assertFalse(health.concerns(self.cfg, states)[0].until)

    def test_simultaneous_conditions_and_storage_interruption(self):
        states = {"jira": dict(status="complete", indexed=10, decline="Loss", incident="a", held=1)}
        for item in health.concerns(self.cfg, states):
            health.defer(self.cfg, [item], "2099-01-01")
        states["jira"]["held"] = 2
        live_item, decline = health.concerns(self.cfg, states)
        self.assertFalse(live_item.until)
        self.assertEqual(decline.until, "2099-01-01")
        with patch("core.resources.commit_temp", side_effect=OSError), self.assertRaises(ValueError):
            health.defer(self.cfg, [live_item])
        self.assertEqual(health.concerns(self.cfg, states)[1].until, "2099-01-01")
        states["jira"]["direct_required"] = 1
        item = health.concerns(self.cfg, states)[0]
        self.assertFalse(item.priority)
        with self.assertRaises(ValueError):
            health.defer(self.cfg, [item])
        self.cfg["jira"]["api_token"] = "another"
        self.assertFalse(any(i.until for i in health.concerns(self.cfg, states)))
        self.assertNotIn("another", health.path(self.cfg).read_text())

    def test_failure_escalation_and_recovery(self):
        with patch("core.sources.send", side_effect=TimeoutError):
            first, = health.concerns(self.cfg, {"jira": self.f.sync()})
            health.defer(self.cfg, [first])
            self.assertFalse(health.concerns(self.cfg, {"jira": self.f.sync()})[0].until)
            self.assertFalse(health.concerns(self.cfg, {"jira": self.f.sync()})[0].priority)
        self.f.sync()
        with patch("core.sources.send", side_effect=TimeoutError):
            self.assertFalse(health.concerns(self.cfg, {"jira": self.f.sync()})[0].until)
        self.cfg["jira"]["email"] = "changed"
        item = health.concerns(self.cfg, k.status(self.db, self.cfg, ["jira"]))[0]
        self.assertEqual((item.kind, item.priority), ("configuration", 0))

    def test_skipped_file_recovery_without_an_intermediate_visit(self):
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        def check():
            return health.concerns(lib.cfg, {"files:Plans": lib.sync()})[0]
        (lib.folder / "plan.txt").write_text("Plan")
        path = lib.folder / "other.bin"
        path.write_text("Unsupported")
        health.defer(lib.cfg, [check()], "2099-03-01")
        self.assertTrue(check().until)
        path.unlink()
        lib.sync()
        path.write_text("Back")
        self.assertFalse(check().until)
        health.defer(lib.cfg, [check()], "2099-03-01")
        (lib.folder / "more.bin").write_text("Other")
        self.assertFalse(check().until)

    def test_timer_and_review_independent_recurrence(self):
        from commands import schedule
        self.cfg["_config_path"] = str(self.f.path / "config.yaml")
        job = dict(name="knowledge", args=["--scheduled", "--config", self.cfg["_config_path"]],
                   created="2020-01-01T00:00:00+00:00")
        def save(*jobs):
            schedule._save(self.cfg, dict(jobs=list(jobs)))
        save(job)
        health.remember(self.cfg, review=True)
        for item in health.concerns(self.cfg, {}):
            health.defer(self.cfg, [item], "2099-01-01")
        self.assertTrue(all(i.until for i in health.concerns(self.cfg, {})))
        save()
        self.assertTrue(health.concerns(self.cfg, {})[0].until)
        save(job)
        timer, review = health.concerns(self.cfg, {})
        self.assertFalse(timer.until)
        self.assertTrue(review.until)
        save(dict(job, registration="failed"))
        self.assertFalse(health.concerns(self.cfg, {})[0].priority)
        health.remember(self.cfg, review=False)
        health.remember(self.cfg, review=True)
        self.assertFalse(any(i.until for i in health.concerns(self.cfg, {})))
        health.path(self.cfg).write_text('{"reminders": 0}')
        self.assertIn("memory unavailable", health.summary(self.cfg, {}))
        state = self.run_cli("refresh", "--scheduled", "--adaptive", "--source", "jira")
        self.assertEqual(state["coverage"]["jira"]["status"], "complete")
        self.assertIn("unconfirmed", state["message"])
        self.assertEqual(health.path(self.cfg).read_text(), '{"reminders": 0}')


class History(Case):
    def setUp(self):
        super().setUp()
        self.f.issues.append(fixtures.issue("APP-2"))
        self.f.events.append(dict(self.f.events[0], id="8"))
        self.histories = []
        self.calls = []

    def send(self, method, url, **kwargs):
        self.calls.append(url)
        if url.endswith("/changelog/bulkfetch"):
            return self.histories.pop(0)
        if url.endswith("/issue/bulkfetch"):
            rows = [previous.expanded(self.f, row) for row in self.f.issues]
            for row in rows:
                row["changelog"]["histories"] = self.f.events[:1]
            return fixtures.Response(dict(issues=rows))
        return self.f.send(method, url, **kwargs)

    def page(self, keys, events, token=None):
        groups = [dict(issueId=key, changeHistories=events) for key in keys]
        return fixtures.Response(dict(issueChangeLogs=groups, nextPageToken=token))

    def run_batch(self):
        notes = []
        with patch("core.sources.send", self.send):
            result = self.f.sync(mode="incremental", note=notes.append)
        self.assertIn("Checking history for 2 issues", str(notes))
        return result

    def test_paginated_equivalence_and_incomplete_issue(self):
        self.f.sync()
        keys = ["APP-2", "APP-1"]
        self.histories = [self.page(keys, self.f.events[:1], "more"), self.page(keys, self.f.events[1:])]
        self.assertEqual(self.run_batch()["unchanged"], 8)
        self.assertEqual(len(self.calls), 4)
        self.histories = [self.page(keys[:1], self.f.events)]
        self.assertEqual(self.run_batch()["unchanged"], 8)
        self.assertTrue(self.calls[-1].endswith("APP-1/changelog"))

    def test_wrong_identity_and_duplicate_pages_withhold(self):
        self.f.sync()
        self.histories = [self.page(["APP-3"], self.f.events)]
        self.assertEqual(self.run_batch()["status"], "unavailable")
        self.assertFalse(self.f.hits())
        page = self.page(["APP-1"], self.f.events[:1], "more")
        self.histories = [page, page]
        self.assertEqual(self.run_batch()["cause"], "pagination")
        self.assertFalse(self.f.hits())

    def test_denied_history_no_weaker_fallback(self):
        import requests
        response = self.page([], [])
        response.status_code = 403
        def deny():
            raise requests.HTTPError(response=response)
        response.raise_for_status = deny
        self.histories = [response]
        self.assertEqual(self.run_batch()["status"], "restricted")
        self.assertEqual(len(self.calls), 3)
        self.assertFalse(self.f.hits())

    def test_unavailable_endpoint_and_changed_visibility(self):
        response = self.page([], [])
        response.status_code = 404
        self.histories = [response]
        self.assertEqual(self.run_batch()["indexed"], 8)
        self.assertEqual(len(self.calls), 5)
        self.f.comments = []
        self.histories = [self.page(["APP-1", "APP-2"], self.f.events)]
        self.assertEqual(self.run_batch()["removed"], 2)
        self.assertFalse(self.f.hits("comment"))
