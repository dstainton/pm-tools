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


def selected_profile(cfg, folder):
    from core import config
    import yaml
    path = folder / "config.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf8")
    return config.load_config(path)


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
        lib.cfg["workstreams"][0].update(name="Routing", project="APP", components=["Routing"])
        lib.cfg["products"][0].update(name="Product")
        lib.cfg = selected_profile(lib.cfg, lib.folder.parent)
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


class Immediate(Case):
    def get(self, method, url, **kwargs):
        if "/issue/" in url and url.endswith("APP-1"):
            return fixtures.Response(fixtures.issue(title="Meeting change"))
        return self.f.send(method, url, **kwargs)

    def test_immediate_and_withdrawn(self):
        self.f.sync()
        with k.writer(self.cfg), patch("core.sources.send", side_effect=self.get) as calls:
            data = self.run_cli("sync", "--url", "https://example.org/browse/APP-1", "--question", "Meeting")
            self.assertEqual(calls.call_count, 3)
            self.assertFalse(data["indexed"])
            self.assertIn("Meeting change", data["results"][0]["title"])
        self.assertFalse(self.f.hits())
        self.f.sync()
        self.assertFalse(self.f.hits())
        self.f.issues = [dict(fixtures.issue(title="Meeting change"), expand="names")]
        self.f.sync()
        self.assertTrue(self.f.hits())
        with patch("core.sources.send", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.run_cli("sync", "--issue", "APP-1")
        self.assertFalse(self.f.hits())
        with self.assertRaises(ValueError):
            self.run_cli("sync", "--url", "https://elsewhere.test/browse/APP-1")

    def test_older_writer_cannot_publish(self):
        def concurrent(method, url, **kwargs):
            if method == "POST":
                with k.connect(self.cfg) as reader, patch("core.sources.send", side_effect=self.get):
                    from core import live
                    self.assertEqual(live.read(reader, self.cfg, "issue", ["APP-1"])["records"], 3)
            return self.f.send(method, url, **kwargs)
        with k.writer(self.cfg), patch("core.sources.send", concurrent):
            state = self.f.sync()
        self.assertEqual(state["held"], 1)
        self.assertFalse(self.f.hits(source="jira"))

    def test_one_wiki_page_and_root(self):
        self.f.sync("confluence")
        with k.writer(self.cfg), patch("core.sources.list_confluence_inventory") as inventory:
            data = self.run_cli("sync", "--url", "https://example.org/wiki/spaces/DOC/pages/11")
            self.assertEqual(data["records"], 2)
            inventory.assert_not_called()
        self.f.pages["11"]["space"]["key"] = "OTHER"
        with self.assertRaises(ValueError):
            self.run_cli("sync", "--page", "11")
        self.assertFalse(self.f.hits(page_id="11", query=None, source="confluence"))
        self.assertTrue(self.f.hits(page_id="12", query=None, source="confluence"))
        with patch("core.sources.list_confluence_page_descendants", return_value=([], None)):
            self.assertEqual(self.run_cli("sync", "--register", "Choices")["checked"], 1)

    def test_document_and_scope(self):
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        self.cfg, self.db = lib.cfg, lib.db
        (lib.folder / "Plan.txt").write_text("New meeting notes")
        with k.writer(self.cfg):
            result = self.run_cli("sync", "--folder", "Plans", "--document", "Plan.txt")
            self.assertIn("meeting", result["results"][0]["text"])
            with self.assertRaises(PermissionError):
                self.run_cli("sync", "--folder", "Plans", "--document", "../Plan.txt")
        self.assertEqual(self.run_cli("sync", "--folder", "Plans")["coverage"]["files:Plans"]["indexed"], 1)


class Everyday(Case):
    def test_approved_timer_and_default_selection(self):
        from commands import schedule
        from argparse import Namespace
        self.cfg["_config_path"] = str(self.f.path / "config.yaml")
        with patch("commands.schedule._register_windows", return_value=None):
            schedule._add(self.cfg, Namespace(target="knowledge", at="06:15", every_hours=4))
        job = schedule._store(self.cfg)["jobs"][0]
        self.assertIn("15 6,10,14,18,22,2 * * *", schedule.cron_line(job))
        self.assertIn("--adaptive", job["args"])
        self.assertEqual(self.run_cli("sync", "--source", "jira")["coverage"]["jira"]["mode"], "full")
        with patch("core.sources.send", side_effect=Batched.read.__get__(self)):
            self.assertEqual(self.run_cli("sync", "--source", "jira")["coverage"]["jira"]["mode"], "incremental")

    def test_product_and_workstream(self):
        with patch("core.sources.send", side_effect=Immediate.get.__get__(self)):
            for flag, value in [("--product", "P"), ("--workstream", "W")]:
                self.assertEqual(self.run_cli("sync", flag, value)["checked"], 1)
            with self.assertRaises(ValueError):
                self.run_cli("sync", "--full", "--issue", "APP-1")
            with self.assertRaises(ValueError):
                self.run_cli("sync", "--issue", "OTHER-1")

    def test_home_live_navigation(self):
        from commands import intentions
        with patch("commands.setup._ask", side_effect=["1", "1", "APP-1", "meeting"]), \
                patch("commands.maintenance.invoke") as invoke:
            intentions.refresh(self.cfg)
        self.assertEqual([call.args[1:] for call in invoke.call_args_list], [
            ("knowledge", "sync", "--issue=APP-1", "--question=meeting"), ("maintenance", "status")])


class Diagnostic(Case):
    def test_metadata_only(self):
        from core import file_sources
        lib = test_file_sources.Library()
        self.addCleanup(lib.doCleanups)
        lib.setUp()
        self.cfg, self.db = lib.cfg, lib.db
        (lib.folder / "Secret.txt").write_text("Contents")
        (lib.folder / "Sub").mkdir()
        (lib.folder / "Sub" / "canary.bin").write_bytes(b"X")
        with patch("core.file_sources._read", side_effect=AssertionError), patch("subprocess.run") as run:
            result = self.run_cli("diagnose", "--folder", "Plans")["diagnostic"]
            self.assertEqual((result["eligible"], result["counts"]["directories_checked"]), (1, 2))
            self.assertEqual(result["counts"]["unsupported"], 1)
            self.assertNotIn("canary", json.dumps(result))
            run.assert_not_called()
        self.assertIn("placeholder", file_sources._flags(0x400, 0x9000301a))
        with patch("core.file_sources._check", side_effect=PermissionError):
            self.assertEqual(file_sources.diagnose(self.cfg, "files:Plans")["status"], "unavailable")


class Integration(Case):
    def test_live_cli_in_another_process_while_writer_owns_scan(self):
        import subprocess
        import sys
        from pathlib import Path
        import yaml
        from core import migrations
        from tests.fake_jira import FakeJira
        path = self.f.path / "approved.yaml"
        issues = [dict(key="APP-123", project="APP", summary="New timeline", updated="2026-01-03")]
        with FakeJira(issues) as server, k.writer(self.cfg):
            path.write_text(yaml.safe_dump(dict(config_version=migrations.template_version(),
                state=self.cfg["state"], jira=dict(base_url=server.url, project="APP", email="fake",
                                                   api_token="SYNTHETIC-CANARY"))))
            result = subprocess.run([sys.executable, str(Path(pm.__file__).absolute()), "--config", str(path),
                                     "knowledge", "sync", "--issue", "APP-123", "--question", "timeline", "--json"],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["results"][0]["title"], "APP-123 New timeline")
            self.assertNotIn("SYNTHETIC-CANARY", result.stdout + result.stderr)
            self.assertEqual(len(server.calls), 3)

    def test_return_after_maintenance(self):
        from commands import intentions
        from core import private_context
        private_context.save(self.cfg, "saved", "question", question="Orchid")
        choice, = private_context.catalogue(self.cfg)
        # A first import of commands.tasks must not retain this test's menu answers.
        with patch.object(intentions, "maintenance", cli=maintenance.cli, Back=maintenance.Back) as menu:
            menu.choose.side_effect = ["saved", choice, True]
            menu.consent.return_value = True
            menu.invoke.side_effect = [([choice], [], [], 0, 0), None]
            intentions.resume(self.cfg)
        self.assertEqual([r.args[1:] for r in menu.invoke.call_args_list], [
            ("saved", "list"), ("knowledge", "resume", "saved")])

    def test_inventory_faults_and_sibling_access(self):
        self.f.sync()
        self.f.sync("confluence")
        from core import jira_refresh
        with patch("core.sources.send", side_effect=Immediate.get.__get__(self)):
            self.assertEqual(self.run_cli("sync", "--issue", "APP-1")["records"], 3)
        self.assertFalse(self.f.hits(source="jira"))
        self.assertTrue(self.f.hits(source="confluence"))
        self.assertIsNone(jira_refresh._expanded(dict(comments=[], startAt=0, total=1), "comments"))
        self.assertIsNone(jira_refresh._expanded(dict(comments=[{"id": "1"}]*2, startAt=0, total=2), "comments"))
        for changed in [fixtures.issue("OTHER-1"), fixtures.issue("APP-2")]:
            with patch("core.sources.send", return_value=fixtures.Response(changed)), self.assertRaises(ValueError):
                self.run_cli("sync", "--issue", "APP-1")

    def test_today_never_prompts_after_success_or_failure(self):
        from core import migrations
        from commands import intentions
        import yaml
        path = self.f.path / "profile.yaml"
        path.write_text(yaml.safe_dump(dict(config_version=migrations.template_version(), jira=self.cfg["jira"],
                                            state=self.cfg["state"], workstreams=[dict(abbrev="WS", name="Work", components=["Routing"])])))
        with patch("commands.setup._tty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                patch("commands.setup._ask") as ask, patch("commands.today.run_today"):
            for flag in ([], ["--json"], ["--plain"]):
                pm._main(["--config", str(path), "today", *flag])
            with patch("commands.today.run_today", side_effect=TimeoutError), self.assertRaises(TimeoutError):
                pm._main(["--config", str(path), "today"])
            ask.assert_not_called()
