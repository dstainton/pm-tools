"""Synthetic Jira and Confluence scans. No external credentials or services."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
import unittest
from unittest.mock import patch

import requests

import pm
from commands import knowledge as cli
from core import http, knowledge as k, live_checks, terminal
from tests import test_knowledge as fixtures
from tests.test_terminal import _Tty


class Inventory(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.EvidenceTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.cfg, self.db = self.f.cfg, self.f.db
        self.parser = pm.build_parser()

    def report(self, *options, width=80, code=0):
        args = self.parser.parse_args(["knowledge", *options])
        with patch.dict(os.environ, NO_COLOR="1", COLUMNS=str(width)), redirect_stdout(_Tty()) as out, \
                redirect_stderr(io.StringIO()):
            if code:
                with self.assertRaises(SystemExit) as stopped:
                    cli.run(self.cfg, args)
                self.assertEqual(stopped.exception.code, code)
            else:
                cli.run(self.cfg, args)
        text = out.getvalue()
        if args.json:
            return json.loads(text)
        self.assertNotIn("\033", text)
        for line in text.splitlines():
            self.assertLessEqual(terminal._width(line), width, line)
        return text

    def status(self, source="jira"):
        with patch("core.sources.send") as send, patch("core.sources.list_confluence_inventory") as read:
            result = self.report("status", "--details", "--json", "--source", source)
        send.assert_not_called()
        read.assert_not_called()
        return result["coverage"][source]

    def test_inventory_and_verified_differences_by_type(self):
        first = self.f.sync()
        self.assertNotIn("changes", first)
        self.assertEqual(first["indexed_by_type"], dict(issue=1, comment=1, event=1))
        self.f.issues = [fixtures.issue(title="Changed"), fixtures.issue("APP-2")]
        self.f.comments.clear()
        self.f.sync()
        state = self.status()
        changes = state["changes"]
        self.assertEqual(changes["issue"], dict(new=1, updated=1, unchanged=0, no_longer_observed=0))
        self.assertEqual(changes["event"], dict(new=1, updated=0, unchanged=1, no_longer_observed=0))
        self.assertEqual(changes["comment"], dict(new=0, updated=0, unchanged=0, no_longer_observed=1))
        self.assertEqual(state["previous_verified"]["finished"], first["finished"])
        self.assertEqual(state["searchable"], 4)
        self.assertEqual(self.f.sync()["changes"]["issue"]["unchanged"], 2)

    def test_interruption_and_resume_count_only_committed_records(self):
        self.f.sync()
        changed = fixtures.issue(title="Updated")
        with patch("core.discovery_jira_checkpoint.issue_page", side_effect=[
                ([changed], "next"), KeyboardInterrupt(), requests.ConnectionError("private-name"),
                ([fixtures.issue("APP-2")], None)]):
            partial = self.f.sync(pages=1)
            self.assertEqual(partial["changes"]["issue"], dict(new=0, updated=1, unchanged=0))
            self.assertNotIn("breakdown", self.status())
            with self.assertRaises(KeyboardInterrupt):
                self.f.sync()
            self.assertEqual(self.status()["last_run"]["saved"], 0)
            self.f.sync()
            failed = self.status()
            self.assertEqual(failed["searchable"], 0)
            self.assertEqual(failed["last_run"]["previously_saved"], 3)
            self.assertEqual(failed["last_run"]["saved"], 0)
            self.assertEqual(failed["last_run"]["batches"], 0)
            self.assertNotIn("private-name", str(failed))
            self.assertIn("--continue", self.report("status", "--source", "jira"))
            result = self.report("sync", "--source", "jira", "--continue", "--details", "--json")
        state = result["coverage"]["jira"]
        run = state["last_run"]
        self.assertEqual((run["previously_saved"], run["saved"], state["committed"]), (3, 3, 6))
        self.assertEqual((run["batches"], state["pages"], run["resumed"]), (1, 2, True))
        self.assertEqual(run["by_type"], dict(issue=1, event=1, comment=1))
        self.assertEqual(state["changes"]["issue"], dict(new=1, updated=1, unchanged=0, no_longer_observed=0))
        self.assertEqual(state["last_run"], self.status()["last_run"])

    def test_failed_checkpoint_cannot_publish_a_change(self):
        self.f.sync()
        self.f.issues[0]["fields"]["summary"] = "Changed"
        self.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON scans
            WHEN NEW.state LIKE '%"status": "complete"%'
            BEGIN SELECT RAISE(ABORT,'disk'); END""")
        state = self.f.sync()
        self.assertEqual((state["uncommitted"], state["last_run"]["saved"]), (3, 0))
        self.assertEqual(state["changes"]["issue"]["updated"], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM scan_revisions").fetchone()[0], 0)
        self.db.execute("DROP TRIGGER fail")
        self.assertEqual(self.f.sync()["changes"]["issue"]["updated"], 1)

    def test_confluence_duplicates_across_attempts_and_restart(self):
        self.cfg["registers"] = []
        first = self.f.sync("confluence")
        self.assertEqual(first["indexed_by_type"], dict(page=5, blogpost=1, comment=1))
        self.assertEqual(first["metadata_only"], 1)
        initial = self.f.pages["11"]
        self.f.pages["11"] = fixtures.page("11", "<p>Temporary edit</p>")
        self.f.pages["20"] = fixtures.page("20", "<p>New</p>")
        batch = [self.f.pages["11"], self.f.pages["20"]]
        with patch("core.sources.list_confluence_inventory", return_value=(batch, True)):
            partial = self.f.sync("confluence", pages=1)
            self.assertEqual(partial["changes"]["page"], dict(new=1, updated=1, unchanged=0))
            self.assertEqual(partial["previous_verified"]["indexed"], 7)
            repeated = self.f.sync("confluence", pages=1, restart=True)
            self.assertEqual(repeated["changes"], partial["changes"])
        self.f.pages["11"] = initial
        del self.f.pages["12"]
        self.f.pages["15"]["title"] = "Revised post"
        verified = self.f.sync("confluence")
        self.assertEqual(verified["changes"]["page"], dict(new=1, updated=0, unchanged=4, no_longer_observed=1))
        self.assertEqual(verified["changes"]["blogpost"]["updated"], 1)
        self.assertEqual(verified["changes"]["comment"]["unchanged"], 1)
        self.assertEqual(verified["last_run"]["saved"], 4)
        self.assertEqual(verified["excluded"], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM scan_revisions").fetchone()[0], 0)

    def test_overlap_and_reliable_time_windows(self):
        self.cfg["workstreams"].append(dict(self.cfg["workstreams"][0], abbrev="W2"))
        self.f.keys.return_value = ["APP-1"]
        self.f.issues = [fixtures.issue(f"APP-{n}") for n in range(1, 7)]
        now = datetime.now(timezone.utc)
        for issue, days in zip(self.f.issues, (0, 3, 15, 35, -1)):
            issue["fields"]["updated"] = (now - timedelta(days=days)).isoformat()
        self.f.sync()
        info = self.status()["breakdown"]
        self.assertEqual(info["groups"], dict(project={"APP": 6}, workstream={"W": 1, "W2": 1}, product={"P": 1}))
        self.assertEqual(info["recent"], dict(day=1, week=2, month=3, unknown=2))
        self.f.sync("confluence")
        info = self.status("confluence")["breakdown"]
        self.assertEqual(info["groups"]["space"], {"DOC": 5})
        self.assertEqual(info["recent"]["unknown"], 5)

    def test_live_hold_expiry_and_settings_do_not_disclose_groups(self):
        self.f.sync()
        live_checks.observe(self.db, self.cfg, "jira", {"APP-1": []}, error=PermissionError())
        held = self.status()
        self.assertEqual((held["held"], held["indexed"], held["searchable"]), (1, 3, 0))
        self.assertNotIn("breakdown", held)
        raw = k._scan(self.db, self.cfg, "jira")
        raw["started"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        with self.db:
            k._save(self.db, "jira", k.boundary(self.cfg, "jira"), raw)
        stale = self.status()
        self.assertEqual((stale["status"], stale["searchable"]), ("stale", 0))
        self.assertNotIn("breakdown", stale)
        self.cfg["jira"]["api_token"] = "new"
        self.assertEqual(self.status(), {"status": "settings changed"})
        reset = self.f.sync()
        self.assertNotIn("previous_verified", reset)
        self.assertNotIn("changes", reset)

    def test_status_and_sync_layout_and_local_only_details(self):
        text = self.report("sync", "--source", "confluence", "--full", "--details")
        self.assertIn("KNOWLEDGE SYNC", text)
        self.assertIn("Direct comments", text)
        self.assertIn("INDEXED PAGES", text)
        self.assertIn("Space | DOC 5", text)
        self.assertIn("baseline", text)
        self.f.sync("confluence")
        self.f.sync()
        self.f.sync()
        for width in (60, 80, 120):
            text = self.report("status", width=width)
            self.assertIn("History events", text)
            self.assertNotIn("Space | DOC", text)
            self.assertIn("no longer seen", text.lower())
            self.assertIn("pm knowledge status --details", text)
            details = self.report("status", "--details", width=width)
            self.assertIn("Inventory batches saved", details)
            self.assertIn("HTTP attempts", details)
            self.assertIn("Project | APP", details)
        data = self.report("status", "--details", "--json")
        self.assertGreater(data["database_bytes"], 0)
        self.assertNotIn("Orchid", str(data))
        self.assertNotIn("breakdown", self.report("status", "--json")["coverage"]["jira"])
        with self.assertRaisesRegex(SystemExit, "without a live target"):
            self.report("sync", "--issue", "APP-1", "--details")

    def test_physical_requests_include_retries_and_skip_stays_separate(self):
        with patch("core.http.time.sleep"), patch("requests.request", side_effect=[
                requests.ConnectionError(), requests.ConnectionError()]) as request, \
                patch("core.sources.send", http.send):
            result = self.report("sync", "--source", "jira", "--full", "--json", code=1)
        self.assertEqual(request.call_count, 2)
        run = result["coverage"]["jira"]["last_run"]
        self.assertEqual((run["requests"], run["retries"], run["saved"]), (2, 1, 0))
        self.assertEqual(http.read_counts(), (0, 0))
        self.f.sync()
        skipped = self.report("sync", "--source", "jira", "--continue")
        self.assertIn("Skipped.", skipped)
        self.assertIn("LAST RUN", skipped)
        self.assertNotIn("THIS RUN", skipped)

    def test_old_checkpoint_and_purge(self):
        self.f.sync()
        scan = k._scan(self.db, self.cfg, "jira")
        for key in ("indexed_by_type", "last_run"):
            del scan[key]
        with self.db:
            k._save(self.db, "jira", k.boundary(self.cfg, "jira"), scan)
            self.db.execute("DROP TABLE scan_revisions")
        before = self.db.total_changes
        status = self.status()
        self.assertEqual(status["indexed_by_type"], scan["by_type"])
        self.assertNotIn("last_run", status)
        self.assertEqual(self.db.total_changes, before)
        self.assertFalse(self.db.execute("SELECT 1 FROM sqlite_master WHERE name='scan_revisions'").fetchone())
        with patch("core.discovery_jira_checkpoint.issue_page", return_value=([fixtures.issue("APP-2")], "next")):
            partial = self.f.sync(pages=1)
        self.assertEqual(partial["changes"]["issue"]["new"], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM scan_revisions").fetchone()[0], 3)
        k.purge(self.db, ["jira"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM scan_revisions").fetchone()[0], 0)
        self.assertEqual(self.status(), {"status": "not collected"})

    def test_full_refresh_after_finishing_a_batch_keeps_phases_separate(self):
        from tests.test_corrective import Batched
        with patch("core.knowledge_sources.Feed.page", return_value=([], [0, "next"], 0)):
            self.f.sync(pages=1, mode="incremental")
        with patch("core.sources.send", side_effect=Batched.read.__get__(self)):
            result = self.report("refresh", "--source", "jira", "--full", "--details", "--json")
        state = result["coverage"]["jira"]
        self.assertEqual(state["earlier_phase"]["mode"], "incremental")
        self.assertTrue(state["earlier_phase"]["last_run"]["resumed"])
        self.assertEqual(state["mode"], "full")
        self.assertFalse(state["last_run"]["resumed"])
        self.assertEqual(state["committed"], 3)
        self.assertEqual(state["changes"]["issue"]["unchanged"], 1)
        self.assertNotIn("earlier_phase", self.status())

    def test_older_collector_advancing_checkpoint_discards_stale_summary(self):
        self.f.sync()
        with patch("core.discovery_jira_checkpoint.issue_page", side_effect=[
                ([fixtures.issue()], "next"), ([fixtures.issue("APP-2")], None)]):
            partial = self.f.sync(pages=1)
            self.f.sync()
        # An older client updates its own counts and preserves fields it does not know.
        state = k._scan(self.db, self.cfg, "jira")
        for key in ("changes", "previous_verified", "last_run", "indexed_by_type"):
            state[key] = partial[key]
        with self.db:
            k._save(self.db, "jira", k.boundary(self.cfg, "jira"), state)
        result = self.status()
        self.assertEqual(result["indexed_by_type"], dict(issue=2, comment=2, event=2))
        self.assertNotIn("last_run", result)
        self.assertNotIn("changes", result)
        next_scan = self.f.sync()
        self.assertEqual(next_scan["previous_verified"]["indexed_by_type"]["issue"], 2)
        self.assertEqual(next_scan["changes"]["issue"]["no_longer_observed"], 1)

    def test_zero_saved_during_failure_keeps_verified_totals_separate(self):
        self.f.sync("confluence")
        with patch("core.sources.list_confluence_inventory", side_effect=requests.ConnectionError()):
            text = self.report("sync", "--full", "--source", "confluence", code=1)
        self.assertIn("No records saved or indexed", text)
        self.assertIn("Previously indexed | 7", text)
        self.assertIn("Pages 5 | Blog posts 1 | Direct comments 1", text)
        self.assertNotIn("No longer seen", text)
        self.assertNotIn("breakdown", self.status("confluence"))

    def test_complete_empty_and_non_indexed_records(self):
        self.f.sync()
        self.f.issues = []
        self.assertEqual(self.f.sync()["changes"]["issue"]["no_longer_observed"], 1)
        self.assertEqual(self.status()["searchable"], 0)
        self.cfg["registers"] = []
        self.f.pages["30"] = fixtures.page("30", "", title="")
        state = self.f.sync("confluence")
        self.assertEqual(state["by_type"]["page"], 6)
        self.assertEqual(state["indexed_by_type"]["page"], 5)
        self.assertEqual((state["unindexed"], state["metadata_only"]), (1, 1))
