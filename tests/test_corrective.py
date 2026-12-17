"""Independent review regressions using only disposable data and service doubles."""
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest.mock import patch

import pm
from commands import knowledge as cli, maintenance
from core import answers, health, knowledge as k
from tests import test_knowledge as fixtures, test_file_sources


class Case(unittest.TestCase):
    def setUp(self):
        self.f = f = fixtures.EvidenceTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.cfg, self.db = f.cfg, f.db

    def run_cli(self, *tokens):
        return cli._run(self.db, self.cfg, pm.build_parser().parse_args(["knowledge", *tokens]))


class Incidents(Case):
    def scan(self, count):
        self.f.issues = [fixtures.issue(f"APP-{n+1}") for n in range(count)]
        self.f.events = self.f.comments = []
        return self.f.sync()

    def test_comparison_survives_failures_and_recovery(self):
        self.assertNotIn("decline", self.scan(100))
        self.assertNotIn("decline", self.scan(99))
        self.scan(6)
        with patch("core.sources.send", side_effect=TimeoutError):
            self.assertIn("decline", self.f.sync())
        with k.connect(self.cfg) as db:
            self.assertEqual(k.status(db, self.cfg)["jira"]["baseline"], [100, 0])
        self.assertIn("100 to 6", self.scan(6)["decline"])
        self.assertIn("100 to 4", self.scan(4)["decline"])
        self.assertTrue(self.scan(100)["recovered"])
        self.assertNotIn("decline", self.scan(100))
        result = self.scan(6)
        k.accept_counts(self.db, self.cfg, "jira", result["started"])
        self.assertNotIn("decline", self.scan(6))
        self.cfg["jira"]["email"] = "another"
        self.assertNotIn("decline", self.scan(2))

    def test_questions_search_reference_and_privacy(self):
        self.scan(100)
        self.scan(6)
        self.f.sync("confluence")
        for term in ("Orchid", "Melon"):
            for verb in ("ask", "search"):
                value = self.run_cli(verb, term, "--source", "jira")
                stream = io.StringIO()
                with redirect_stdout(stream):
                    cli._print(value)
                self.assertIn("decline", value["coverage"]["jira"])
                if verb == "ask":
                    self.assertIn("Coverage fell", stream.getvalue())
        ref = self.f.hits(source="jira")[0]["reference"]
        self.assertIn("decline", self.run_cli("show", ref)["coverage"]["jira"])
        self.assertFalse(self.run_cli("ask", "Policy", "--source", "confluence").get("warnings"))
        self.run_cli("ask", "Orchid", "--source", "jira", "--save", "plans")
        self.assertIn("Coverage fell", str(self.run_cli("resume", "plans")["warnings"]))
        with patch("core.knowledge_vectors.candidates", return_value=[]):
            self.assertIn("Coverage fell", str(answers.ask(self.db, self.cfg, "Orchid", source="jira",
                                                         retrieval="hybrid")["warnings"]))

    def test_independent_deferral_and_routing(self):
        self.scan(100)
        states = {"jira": self.scan(6)}
        item, = health.concerns(self.cfg, states)
        self.assertEqual(item.action, "coverage")
        health.defer(self.cfg, [item], "2099-01-03")
        states["confluence"] = dict(status="restricted", cause="scope", reason="Schedule failed")
        states["jira"] = self.scan(6)
        first, second = health.concerns(dict(self.cfg), states)
        self.assertEqual((first.action, second.until), ("wiki", "2099-01-03"))
        states["jira"] = self.scan(4)
        self.assertFalse(health.concerns(self.cfg, states)[1].until)
        self.scan(100)
        self.assertFalse(health.concerns(self.cfg, {"jira": self.scan(6)})[0].until)
        self.assertEqual(health.due("working", today=date(2026, 1, 2)), "2026-01-05")
        health.path(self.cfg).write_text('{"reminders":false}')
        self.assertEqual(health.concerns(self.cfg, {})[0].action, "storage")

    def test_single_folder_restart(self):
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        for i in range(11):
            (lib.folder / f"{i}.txt").write_text("Orchid")
        lib.sync(pages=1)
        (lib.folder / "0.txt").write_text("Revised")
        self.assertEqual(k.sync(lib.db, lib.cfg, "files:Plans")["recovery"], "restart")
        with patch.object(maintenance, "consent", return_value=True):
            maintenance.verify(lib.cfg, "files:Plans")
        self.assertTrue(lib.find("Revised"))


def expanded(f, row):
    return dict(row, fields=dict(row["fields"], comment=dict(startAt=0, total=len(f.comments),
                                                             comments=f.comments)),
                changelog=dict(startAt=0, total=len(f.events), histories=f.events))


class Batched(Case):
    def read(self, method, url, **kwargs):
        if url.endswith("/bulkfetch"):
            return fixtures.Response(dict(issues=[expanded(self.f, r) for r in self.f.issues]))
        return self.f.send(method, url, **kwargs)

    def test_equal_references_and_visibility(self):
        self.f.issues = [fixtures.issue(f"APP-{i+1}") for i in range(25)]
        before = self.f.sync()
        refs = lambda: set(r[0] for r in self.db.execute("select reference from evidence"))
        original = refs()
        with patch("core.sources.send", side_effect=self.read) as calls:
            after = self.f.sync(mode="incremental")
            self.assertEqual((after["status"], after["unchanged"], calls.call_count), ("complete", 75, 2))
            self.assertEqual(original, refs())
            self.assertEqual(after["last_full"], before["started"])
            self.f.comments = []
            self.assertEqual(self.f.sync(mode="incremental")["removed"], 25)
            self.assertFalse(self.f.hits("comment"))

    def test_incomplete_batch_and_missing_expansion(self):
        self.f.sync()
        with patch("core.sources.send", side_effect=self.read):
            with patch("core.jira_refresh._expanded", return_value=None):
                self.assertEqual(self.f.sync(mode="incremental")["indexed"], 3)
        with patch("core.sources.send", side_effect=[fixtures.Response(dict(issues=self.f.issues, isLast=True)),
                                                     fixtures.Response(dict(issues=[]))]):
            prior = k.status(self.db, self.cfg)["jira"]["watermark"]
            state = self.f.sync(mode="incremental")
            self.assertEqual(state["watermark"], prior)
            self.assertFalse(self.f.hits())
