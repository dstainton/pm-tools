"""Exercise the local status command against disposable, independently saved scans."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shlex
import unittest
from unittest.mock import patch

import requests

import pm
from commands import knowledge as cli
from core import knowledge, terminal
from tests import test_knowledge
from tests.test_terminal import _Tty


def http_error(code):
    response = requests.Response()
    response.status_code = code
    response.url = "https://private-canary.example/wiki?title=private-canary"
    response.headers.update({"Location": response.url, "Retry-After": "600"})
    response._content = b"private-canary response"
    response.request = requests.Request("GET", response.url, headers={"Authorization": "private-canary"}).prepare()
    error = requests.HTTPError("private-canary error", response=response)
    error.stage = "private-canary stage"
    return error


class Status(unittest.TestCase):
    def setUp(self):
        self.fixture = test_knowledge.EvidenceTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.cfg = self.fixture.cfg
        self.db = self.fixture.db
        self.folder = "files:Team Plans"
        self.cfg["file_roots"] = [{"name": "Team Plans", "path": str(self.fixture.path / "plans")}]
        self.parser = pm.build_parser()

    def save(self, source, **values):
        scan = knowledge._new_scan(
            {"status": "not collected"}, knowledge.now())
        scan.update(values)
        with self.db:
            knowledge._save(self.db, source, knowledge.boundary(self.cfg, source), scan)

    def screen(self, *options, width=80):
        args = self.parser.parse_args(["knowledge", "status", *options])
        with patch.dict(os.environ, NO_COLOR="1", COLUMNS=str(width)), redirect_stdout(_Tty()) as output, \
                redirect_stderr(io.StringIO()), patch("core.knowledge.sync") as sync, \
                patch("core.file_sources.diagnose") as diagnose, patch("core.sources.send") as send:
            cli.run(self.cfg, args)
        sync.assert_not_called()
        diagnose.assert_not_called()
        send.assert_not_called()
        return output.getvalue()

    def test_stalled_connections_and_denied_folder_after_expiry(self):
        old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        for source in ("jira", "confluence", self.folder):
            folder = source == self.folder
            self.save(source, status="restricted" if folder else "unavailable", started=old,
                      mode="full", duration_seconds=61030, stalls=1 if folder else 3,
                      stage="project" if source == "jira" else "inventory",
                      cause="denied" if folder else "connection",
                      last_complete=None if folder else "2025-06-01T08:01:02.123456-07:00")
        with patch("core.knowledge.sync") as sync:
            result = knowledge.refresh(self.db, self.cfg, ["jira", "confluence", self.folder],
                                       20, False, True, lambda message: None)
            sync.assert_not_called()
        self.assertTrue(all(v["activity"] == "skipped" for v in result.values()))
        before = list(self.db.execute("SELECT * FROM scans"))
        for width in (60, 80, 120):
            text = self.screen(width=width)
            self.assertTrue(all(terminal._width(line) <= width for line in text.splitlines()))
            words = " ".join(text.split())
            self.assertIn("3 shown, 0 complete, 3 stale", words)
            self.assertEqual(words.count("3 attempts without progress"), 2)
            self.assertEqual(words.count("Connection failed"), 2)
            self.assertIn("Access denied", words)
            self.assertIn("2025-06-01 15:01 UTC", words)
            self.assertIn("Last successful check | Unknown", words)
            self.assertNotIn("--pages", text)
            self.assertNotIn("--restart", text)
            self.assertNotIn("knowledge sync", text)
            self.assertNotIn("61030", text)
            ops = [line.strip() for line in text.splitlines() if line.strip().startswith("pm ")]
            self.assertEqual(ops.count("pm doctor"), 1)
            self.assertEqual(ops.count("pm doctor --guided"), 1)
            self.assertIn("pm knowledge diagnose --folder 'Team Plans'", ops)
            for command in ops:
                self.parser.parse_args(shlex.split(command)[1:])
        details = self.screen("--source", "jira", "--details")
        self.assertIn("16 h 57 min 10 s", details)
        self.assertIn("Verification deadline", details)
        self.assertNotIn("Team Plans", details)
        self.assertEqual(before, list(self.db.execute("SELECT * FROM scans")))
        data = json.loads(self.screen("--json"))
        self.assertEqual(data["coverage"]["jira"]["recovery"], "intervene")
        self.assertEqual(data["coverage"][self.folder]["cause"], "denied")
        self.assertNotIn("--pages", str(data))

    def test_page_limit_wait_and_filtered_profile(self):
        self.cfg["_config_path"] = str(Path("Review profile.yaml").absolute())
        self.save("jira", status="partial", pages=1, stage="saved")
        text = self.screen("--source", "jira")
        self.assertIn("Page limit reached", text)
        commands = [line.strip() for line in text.splitlines() if line.strip().startswith("pm ")]
        self.assertEqual(len(commands), 2)
        for line in commands:
            args = self.parser.parse_args(shlex.split(line)[1:])
            self.assertEqual(args.source, "jira")
            self.assertIn(self.cfg["_config_path"], line)
        self.assertIn("--continue", text)
        self.save("jira", status="unavailable", cause="rate", retry_at="2099-01-01T01:02:03+00:00")
        text = self.screen("--source", "jira")
        self.assertIn("2099-01-01 01:02:03 UTC", text)
        self.assertNotIn("knowledge sync", text)
        self.assertNotIn("RECOVERY OPTIONS", text)

    def test_disabled_learning_and_removed_folders(self):
        self.save(self.folder, status="restricted", stage="inventory", cause="denied")
        self.cfg["learn_commands"] = False
        text = self.screen("--source", "files")
        self.assertIn("available offline and readable", text)
        self.assertNotIn("pm ", text)
        self.cfg.update(learn_commands=True, file_roots=[])
        text = self.screen("--source", "files")
        self.assertIn("Outside the current configuration", text)
        self.assertNotIn("knowledge diagnose", text)
        self.assertNotIn("knowledge sync", text)

    def test_real_pause_and_recovery_are_independent_per_source(self):
        with patch("core.sources.send", side_effect=ConnectionError("private-canary")):
            for attempt in range(1, 4):
                self.assertEqual(self.fixture.sync()["stalls"], attempt)
        with patch("core.file_sources.Feed", side_effect=PermissionError):
            self.assertEqual(self.fixture.sync(self.folder)["status"], "restricted")
        sources = ["jira", "confluence", self.folder]
        result = knowledge.refresh(self.db, self.cfg, sources, 20, False, True, lambda message: None)
        self.assertEqual(result["jira"]["activity"], "skipped")
        self.assertEqual(result[self.folder]["activity"], "skipped")
        self.assertEqual(result["confluence"]["status"], "complete")
        text = self.screen()
        self.assertIn("3 attempts without progress", text)
        self.assertIn("Access could not be verified", text)
        self.assertNotIn("private-canary", text)
        self.assertNotIn("knowledge sync", text)
        self.assertEqual(self.fixture.sync()["status"], "complete")
        self.assertNotIn("paused", self.screen("--source", "jira"))

    def test_live_wait_and_inventory_restart_are_distinct(self):
        self.save("jira", status="unavailable", cause="connection", stalls=3,
                  retry_at="2099-01-01T01:02:03.900000+00:00")
        self.save(self.folder, status="unavailable", cause="record", inventory_changed=True)
        text = self.screen()
        self.assertIn("2099-01-01 01:02:04 UTC", text)
        self.assertIn("can restart this inventory once", " ".join(text.split()))
        self.assertNotIn("sync --source jira", text)
        self.assertNotIn("sync --source files", text)
        self.assertNotIn("--restart", text)

    def test_expired_finished_scan_is_refreshable(self):
        old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        self.save("jira", status="complete", started=old, finished=old)
        text = self.screen("--source", "jira")
        self.assertIn("pm knowledge sync --source jira", text)
        self.assertNotIn("paused", text)
        self.assertNotIn("--restart", text)

    def test_confluence_repeat_failure_pause_and_recovery(self):
        self.cfg["confluence"]["scopes"] = [dict(type="page_tree", page_id="10", space="DOC")]
        selected = ("--source", "confluence")

        def attempt(*options):
            args = self.parser.parse_args(["knowledge", "sync", *selected, *options])
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err, \
                    self.assertRaises(SystemExit) as exit_code:
                cli.run(self.cfg, args)
            self.assertEqual(exit_code.exception.code, 1)
            self.assertNotIn("private-canary", out.getvalue() + err.getvalue())
            return " ".join(out.getvalue().split())

        with patch("core.sources.list_confluence_page_descendants", side_effect=http_error(400)) as read:
            first = attempt("--full")
            second = attempt("--continue", "--pages", "1")
            self.assertNotIn("Two attempts", first)
            self.assertIn("Two attempts without progress", second)
            self.assertIn("Resumed.", second)
            for output in (first, second, self.screen(*selected, width=60), self.screen(*selected, "--details")):
                words = " ".join(output.split())
                self.assertIn("Failed operation | Listing pages below a page or folder", words)
                self.assertIn("HTTP status | 400", words)
                self.assertIn("service rejected the request", words)
                self.assertNotIn("Cause unknown", words)
                self.assertNotIn("Check your connection and sign-in", words)
                self.assertNotIn("private-canary", words)
            saved = self.db.execute("SELECT state FROM scans WHERE source='confluence'").fetchone()[0]
            self.assertNotIn("private-canary", saved)
            raw = self.screen(*selected, "--json")
            self.assertNotIn("private-canary", raw)
            state = json.loads(raw)["coverage"]["confluence"]
            self.assertEqual((state["operation"], state["http_status"]), ("confluence_descendants", 400))
            self.assertEqual((state["stage"], state["committed"], state["stalls"], state["recovery"]),
                             ("inventory", 0, 2, "continue"))
            for activity in ("resumed", "skipped"):
                state = knowledge.refresh(self.db, self.cfg, ["confluence"], 1, False, True,
                                          lambda msg: None)["confluence"]
                self.assertEqual((state["activity"], state["stalls"], state["http_status"]), (activity, 3, 400))
            self.assertEqual(read.call_count, 3)
            self.assertIn("Automatic continuation paused", self.screen(*selected))
        with patch("core.sources.list_confluence_page_descendants", return_value=([], None)):
            recovered = self.fixture.sync("confluence")
        self.assertEqual(recovered["status"], "complete")
        self.assertNotIn("operation", recovered)
        self.assertNotIn("http_status", recovered)
        self.assertNotIn("Failed operation", self.screen(*selected))

    def test_confluence_read_failures_and_access_controls(self):
        for target, operation, code, words in (
                ("list_confluence_inventory", "confluence_space", 302, "redirected the request"),
                ("fetch_confluence_page", "confluence_page", 410, "no longer available"),
                ("list_confluence_comments", "confluence_comments", 403, "Access denied")):
            with self.subTest(operation=operation), patch("core.sources." + target, side_effect=http_error(code)):
                state = self.fixture.sync("confluence", restart=True)
                self.assertEqual((state["operation"], state["http_status"]), (operation, code))
                if code == 403:
                    self.assertEqual((state["status"], state["recovery"]), ("restricted", "access"))
                self.assertIn(words, " ".join(self.screen("--source", "confluence").split()))
        self.cfg["confluence"]["scopes"] = [dict(type="page_tree", page_id="10", space="DOC")]
        with patch("core.sources.fetch_confluence_page", side_effect=http_error(401)):
            state = self.fixture.sync("confluence")
            self.assertEqual((state["operation"], state["cause"], state["http_status"]),
                             ("confluence_root", "login", 401))

    def test_register_error_without_a_valid_http_status_replaces_previous_failure(self):
        self.cfg["registers"] = [dict(type="decision", name="Choices", title="Choices", space="DOC")]
        with patch("core.registers.resolve_root", side_effect=[http_error(422), http_error("private-canary")]):
            self.assertEqual(self.fixture.sync("confluence")["http_status"], 422)
            state = self.fixture.sync("confluence")
        self.assertEqual(state["operation"], "confluence_register")
        self.assertNotIn("http_status", state)
        self.assertNotIn("private-canary", json.dumps(state))
        text = self.screen("--source", "confluence")
        self.assertIn("Finding a register", text)
        self.assertIn("HTTP status | Unavailable", text)
        self.assertNotIn("422", text)

    def test_jira_membership_includes_parent_queries(self):
        with patch("core.sources.fetch_jira_keys", side_effect=http_error(400)):
            state = self.fixture.sync()
        self.assertEqual((state["operation"], state["http_status"]), ("jira_membership", 400))
        self.assertIn("Checking workstream membership", self.screen("--source", "jira"))

    def test_jira_history_connection_and_service_wait(self):
        def fail_history(method, url, **kwargs):
            if url.endswith("/changelog"):
                raise requests.ConnectionError("private-canary")
            return self.fixture.send(method, url, **kwargs)

        with patch("core.sources.send", side_effect=fail_history):
            state = self.fixture.sync()
        self.assertEqual((state["operation"], state["cause"], state["stage"]), ("jira_history", "connection", "event"))
        self.assertNotIn("http_status", state)
        text = self.screen("--source", "jira")
        self.assertIn("Reading issue history", text)
        self.assertNotIn("private-canary", text)
        with patch("core.sources.send", side_effect=http_error(429)) as send:
            state = self.fixture.sync()
            self.assertEqual((state["operation"], state["recovery"], state["http_status"]), ("jira_search", "wait", 429))
            self.assertEqual(self.fixture.sync()["recovery"], "wait")
            send.assert_called_once()
        text = self.screen("--source", "jira")
        self.assertIn("HTTP status | 429", text)
        self.assertIn("Service wait", text)
        self.assertNotIn("Reading issue history", text)
        self.assertNotIn("knowledge sync", text)
        self.assertNotIn("--restart", text)
