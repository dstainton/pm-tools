"""Replays for the final M6 review. No credentials or workplace services."""
import io
import json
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
        with patch("commands.setup._ask", side_effect=["2", "y"]), patch.object(
                maintenance, "invoke", side_effect=lambda cfg, cmd, *args: self.run_cli(*args)) as invoked:
            before = k.status(self.db, self.cfg)["confluence"]["started"]
            intentions.refresh(self.cfg)
            invoked.assert_called_once_with(self.cfg, "knowledge", "sync")
            self.assertNotEqual(before, k.status(self.db, self.cfg)["confluence"]["started"])
        with patch("commands.setup._ask", side_effect=["m", "4", "y"]), patch.object(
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
