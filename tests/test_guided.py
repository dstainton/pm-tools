import io
import os
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

from commands import doctor, guided, setup
from core import config, migrations
from tests.test_cli_end_to_end import CliTestCase


class GuidedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "config.yaml"
        self.args = Namespace(path=str(self.path), guided=True, project_url="https://site.atlassian.net/projects/ABC",
                              email="test@example.org", token_env="TEST_TOKEN", token=None, project=None,
                              site=None, yes=True, section=None, all=False, review=False)
        self.out = io.StringIO()
        for context in (patch.dict(os.environ, TEST_TOKEN="private-fixture"), redirect_stdout(self.out),
                        patch("commands.setup._tty", return_value=False)):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def test_urls(self):
        for path in ("projects/ABC", "browse/ABC", "browse/abc-123?view=x", "jira/software/c/projects/abc/boards/2?view=x",
                     "jira/core/projects/ABC/list", "jira/servicedesk/projects/ABC/queues"):
            self.assertEqual(guided.project_url("https://SITE.atlassian.net/" + path),
                             ("https://site.atlassian.net", "ABC"))
        for url in ("http://site.atlassian.net/projects/A", "https://site.atlassian.net.evil/projects/A",
                    "https://user@site.atlassian.net/projects/A", "https://site.atlassian.net/boards/2",
                    "https://site.atlassian.net/browse/ABC-bad", "https://site.atlassian.net/projects/../other"):
            self.args.project_url = url
            with patch("core.sources.fetch_myself") as login, self.assertRaises(SystemExit):
                setup.run(self.args)
            login.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_issue_link_verifies_and_saves_only_the_project(self):
        self.args.project_url = "https://site.atlassian.net/browse/abc-123"
        with patch("core.sources.fetch_myself", return_value={"accountId": "1"}), \
                patch("core.sources.fetch_project", return_value={"key": "ABC"}) as fetch:
            setup.run(self.args)
        self.assertEqual(fetch.call_args.args[1], "ABC")
        self.assertEqual(config.load_config(self.path)["jira"]["project"], "ABC")
        self.assertNotIn("abc-123", self.out.getvalue().lower())

    @patch("core.sources.fetch_myself", return_value={"accountId": "1"})
    @patch("core.sources.fetch_project", return_value={"key": "ABC"})
    def test_approval_redaction_and_preservation(self, project, login):
        self.args.yes = False
        setup.run(self.args)
        self.assertFalse(self.path.exists())
        self.assertIn("Project: ABC", self.out.getvalue())
        self.assertNotIn("private-fixture", self.out.getvalue())
        self.assertNotIn(self.args.email, self.out.getvalue())
        self.args.yes = True
        setup.run(self.args)
        data = self.path.read_bytes()
        self.assertNotIn(b"private-fixture", data)
        self.assertIn(b"${ENV:TEST_TOKEN}", data)
        loaded = config.load_config(self.path)
        self.assertEqual(loaded["workstreams"], [])
        self.assertEqual(loaded["jira"]["api_token"], "private-fixture")
        with self.assertRaises(SystemExit):
            setup.run(self.args)
        self.assertEqual(self.path.read_bytes(), data)

    @patch("core.sources.fetch_myself", return_value={"accountId": "1"})
    def test_denied_access_leaves_starter_intact(self, login):
        original = Path(migrations.bundled_template_path()).read_bytes()
        self.path.write_bytes(original)
        with patch("core.sources.fetch_project", side_effect=OSError("private-fixture")):
            with self.assertRaisesRegex(SystemExit, "permissions") as err:
                setup.run(self.args)
        self.assertNotIn("private-fixture", str(err.exception))
        self.assertEqual(self.path.read_bytes(), original)


    def refine(self, *answers):
        self.args.project_url = None
        self.args.yes = False
        self.args.email = self.args.token_env = None
        with patch("commands.setup._tty", return_value=True), patch("commands.setup._ask", side_effect=answers):
            setup.run(self.args)

    def seed(self):
        with patch("core.sources.fetch_myself", return_value={"accountId": "1"}), \
                patch("core.sources.fetch_project", return_value={"key": "ABC"}):
            setup.run(self.args)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write("# keep this comment\ncustom: 17\n")

    def test_update_preserves_minimal_scope_and_unconfigured_fields(self):
        from commands import update

        self.seed()
        update.upgrade_config(str(self.path))
        loaded = config.load_config(self.path)
        self.assertEqual(loaded["jira"]["project"], "ABC")
        self.assertEqual(loaded["custom"], 17)
        for field in ("story_points_field", "start_date_field"):
            self.assertFalse(loaded["jira"].get(field))
        self.assertFalse(loaded.get("products"))
        self.assertFalse(loaded.get("workstreams"))
        self.assertIn("${ENV:TEST_TOKEN}", self.path.read_text(encoding="utf-8"))

    def test_progressive_setup_preserves_settings_and_token_reference(self):
        self.seed()
        self.refine("1", "Billing", "bill", "y")
        with patch("core.sources.fetch_project_components", return_value=["App", "Payments"]) as fetch, \
                patch("core.sources.fetch_jira_keys", return_value=["ABC-1"]):
            self.refine("2", "Invoicing", "inv", "2", "2", "y")
        self.assertEqual(fetch.call_args.args[1], "ABC")
        url = "https://site.atlassian.net/wiki/spaces/TEAM/pages/123/Plan"
        page = {"space": {"key": "TEAM"}, "id": "123"}
        with patch("core.sources.fetch_confluence_myself", return_value={"accountId": "1"}), \
                patch("core.sources.fetch_confluence_page", return_value=page), \
                patch("core.sources.fetch_confluence_results", return_value=[]):
            self.refine("3", url, "y", "3", "y")
            self.refine("4", url, "2", "1", "Risk log", "y")
        raw = self.path.read_text(encoding="utf-8")
        self.assertIn("# keep this comment", raw)
        self.assertNotIn("private-fixture", raw + self.out.getvalue())
        self.assertEqual(raw.count("${ENV:TEST_TOKEN}"), 2)
        cfg = config.load_config(self.path)
        self.assertEqual(cfg["custom"], 17)
        ws = cfg["workstreams"][0]
        self.assertEqual(ws["product"], "BILL")
        self.assertEqual(ws["components"], ["Payments"])
        self.assertEqual(ws["confluence_page_id"], "123")
        self.assertEqual(cfg["registers"][0]["product"], "BILL")
        self.assertEqual(cfg["registers"][0]["space"], "TEAM")
        self.assertIn("No visible entries", self.out.getvalue())

    def test_readable_parent_with_denied_register_search_is_not_saved(self):
        self.seed()
        before = self.path.read_bytes()
        page = {"space": {"key": "TEAM"}, "id": "123"}
        with patch("core.sources.fetch_confluence_myself", return_value={"accountId": "1"}), \
                patch("core.sources.fetch_confluence_page", return_value=page), \
                patch("core.sources.fetch_confluence_results", side_effect=PermissionError("private-fixture")), \
                self.assertRaisesRegex(SystemExit, "Checking access to register entries failed"):
            self.refine("4", "https://site.atlassian.net/wiki/spaces/TEAM/pages/123", "y", "1", "Risk log")
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotIn("private-fixture", self.out.getvalue())

    def test_cancel_duplicate_or_wrong_site_cannot_overwrite(self):
        self.seed()
        self.refine("1", "Billing", "bill", "y")
        before = self.path.read_bytes()
        self.refine("1", "Other", "new", "n")
        with self.assertRaises(SystemExit):
            self.refine("1", "Other", "bill")
        with patch("core.sources.fetch_confluence_page") as fetch, self.assertRaises(SystemExit):
            self.refine("3", "https://other.atlassian.net/wiki/spaces/TEAM/pages/123")
        fetch.assert_not_called()
        self.assertEqual(before, self.path.read_bytes())

    def test_no_access_or_changed_file_is_preserved(self):
        self.seed()
        before = self.path.read_bytes()
        with patch("core.sources.fetch_confluence_page", return_value=None), self.assertRaises(SystemExit):
            self.refine("4", "https://site.atlassian.net/wiki/spaces/TEAM/pages/123", "y")
        self.assertEqual(before, self.path.read_bytes())
        with patch("commands.guided._read", side_effect=[before, b"changed"]), self.assertRaises(SystemExit):
            self.refine("1", "Billing", "bill", "y")
        self.assertEqual(before, self.path.read_bytes())


class ProjectOnlyTests(CliTestCase):
    def test_project_access_survives_optional_source_failures(self):
        path = Path(self.dir) / "config.yaml"
        base = dict(config_version=migrations.template_version(),
                    jira=dict(project="APS", base_url=self.jira.url, email="a", api_token="fake"))
        wiki = dict(base_url=self.jira.url + "/wiki", email="a", api_token="fake")
        register = dict(name="Risk log", type="risk", page_id="1001", space="SDX")
        for extra in [
                dict(registers=[register]),
                dict(confluence=dict(wiki, space="SDX", team_page_id="9999")),
                dict(confluence=dict(wiki, space="APS", team_page_id="1001")),
                dict(confluence=wiki, registers=[dict(register, page_id="9999")]),
                dict(confluence=wiki, registers=[dict(register, space="APS")]),
                dict(confluence=wiki, products=[dict(name="Test", abbrev="T", confluence_space="SDX",
                                                    confluence_page_id="9999")])]:
            with self.subTest(keys=list(extra)):
                path.write_text(yaml.safe_dump(dict(base, **extra)), encoding="utf-8")
                out = self.run_pm("doctor", expect=1)
                self.assertIn("Jira project access verified. Optional source checks failed", out)
                self.assertNotIn("Setup looks good", out)
                self.assertNotIn("Traceback", out)
        path.write_text(yaml.safe_dump(dict(base, confluence=dict(wiki, space="SDX", team_page_id="1001"),
                                            registers=[register])), encoding="utf-8")
        out = self.run_pm("doctor")
        self.assertIn("no visible entries", out)
        self.assertIn("Project access verified", out)

    def test_moved_register_preserves_checkpoints_and_local_inbox_access(self):
        path = Path(self.dir) / "config.yaml"
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        cfg["registers"] = [dict(name="Risk log", type="risk", page_id="1001", space="APS")]
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        self.assertIn("wrong space", self.run_pm("doctor", expect=1))
        for command, filename in (("report", "report_state.json"), ("changes", "changes.json")):
            checkpoint = Path(self.dir) / filename
            checkpoint.write_bytes(b'{"other": {}}')
            out = self.run_pm(command, "-w", "SDX")
            self.assertIn("Register coverage incomplete", out)
            self.assertEqual(checkpoint.read_bytes(), b'{"other": {}}')
        self.run_pm("note", "synthetic local note")
        before = len(self.jira.calls)
        self.assertIn("synthetic local note", self.run_pm("inbox"))
        self.assertEqual(self.jira.calls[before:], [])

    def test_workstream_with_wrong_page_cannot_report_overall_success(self):
        path = Path(self.dir) / "config.yaml"
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        cfg["workstreams"][0]["confluence_page_id"] = "9999"
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        out = self.run_pm("doctor", expect=1)
        self.assertIn("9999 was not found", out)
        self.assertNotIn("Setup looks good", out)

    def test_register_access_errors_are_counted_without_exception_details(self):
        cfg = dict(registers=[dict(type="risk", name="Risks", page_id="123")])
        for target in ("resolve_root", "list_entries"):
            with patch("core.registers.resolve_root", return_value={"page_id": "123"}), \
                    patch("core.registers." + target, side_effect=PermissionError("private-fixture")), \
                    redirect_stdout(io.StringIO()) as output:
                self.assertEqual(doctor._check_registers(cfg), 1)
            self.assertIn("cannot read summary or entries", output.getvalue())
            self.assertNotIn("private-fixture", output.getvalue())

    def test_project_only_cli(self):
        path = Path(self.dir) / "config.yaml"
        cfg = dict(config_version=migrations.template_version(),
                   jira=dict(project="APS", base_url=self.jira.url, email="test@example.org", api_token="fake"))
        path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        before = len(self.jira.calls)
        self.assertIn("Project access verified", self.run_pm("doctor"))
        self.assertIn("Detailed report", self.run_pm("assess", "--out", self.dir))
        self.assertIn("needs a workstream", self.run_pm("today", expect=1))
        self.assertFalse(any("/chat/completions" in call[1] for call in self.jira.calls[before:]))
