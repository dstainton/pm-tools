import io
import os
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

from commands import guided, setup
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
        for path in ("projects/ABC", "browse/ABC", "jira/software/c/projects/abc/boards/2?view=x",
                     "jira/core/projects/ABC/list", "jira/servicedesk/projects/ABC/queues"):
            self.assertEqual(guided.project_url("https://SITE.atlassian.net/" + path),
                             ("https://site.atlassian.net", "ABC"))
        for url in ("http://site.atlassian.net/projects/A", "https://site.atlassian.net.evil/projects/A",
                    "https://user@site.atlassian.net/projects/A", "https://site.atlassian.net/boards/2",
                    "https://site.atlassian.net/projects/../other"):
            self.args.project_url = url
            with patch("core.sources.fetch_myself") as login, self.assertRaises(SystemExit):
                setup.run(self.args)
            login.assert_not_called()
        self.assertFalse(self.path.exists())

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


class ProjectOnlyTests(CliTestCase):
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
