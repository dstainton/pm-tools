"""First-run and returning journeys using the local Jira fixture only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
from unittest.mock import patch

import pm
from commands import guided
from core import config
from tests.test_cli_end_to_end import CliTestCase


class Terminal(StringIO):
    def isatty(self):
        return True


class FirstSession(CliTestCase):
    login = ["https://example.atlassian.net/browse/APS-10", "y", "test@example.org", "APP_TOKEN", "y"]

    def setUp(self):
        super().setUp()
        self.path = Path(self.dir, ".pm-tools", "config.yaml")
        self.output = Terminal()
        for change in (patch.dict(os.environ, HOME=self.dir, USERPROFILE=self.dir, APP_TOKEN="private-fixture"),
                       redirect_stdout(self.output), redirect_stderr(self.output),
                       patch("commands.setup._tty", return_value=True)):
            change.__enter__()
            self.addCleanup(change.__exit__, None, None, None)
        os.environ.pop("PM_CONFIG", None)

    def guide(self, *answers):
        parse = guided.project_url

        def local(link):
            site, key = parse(link)
            self.assertEqual(site, "https://example.atlassian.net")
            return self.jira.url, key

        with patch("commands.guided.project_url", side_effect=local), \
                patch("commands.setup._ask", side_effect=answers) as ask:
            pm._main(["setup", "--guided"])
        self.assertNotIn("private-fixture", self.output.getvalue())
        self.assertEqual(ask.call_count, len(answers))

    def test_one_command_through_today(self):
        with patch("core.local_models.probe") as probe:
            self.guide(*self.login, "y", "1", "Juniper", "jun", "y",
                       "2", "Routing", "rt", "2", "1", "y", "y")
            probe.assert_not_called()
        result = self.output.getvalue()
        self.assertIn("Backlog assessment", result)
        self.assertLess(result.index("Detailed report"), result.index("Add a product"))
        self.assertIn("RT matches", result)
        self.assertIn("Next time", result)
        cfg = config.load_config(self.path)
        self.assertEqual(cfg["workstreams"][0]["product"], "JUN")
        self.assertTrue(self.path.with_name("today.json").exists())
        self.assertNotIn("private-fixture", self.path.read_text())
        self.assertFalse(self.path.with_name("knowledge.sqlite").exists())
        self.assertFalse(self.path.with_name("schedule.json").exists())

    def test_cancel_before_credentials_and_on_save(self):
        with patch("core.sources.fetch_myself") as sign_in, patch("getpass.getpass") as token:
            self.guide(self.login[0], "")
            sign_in.assert_not_called()
            token.assert_not_called()
        self.guide(*self.login[:-1], "n")
        self.assertFalse(self.path.exists())

    def test_resume_after_product_without_repeating_login(self):
        with self.assertRaisesRegex(SystemExit, "Earlier approved"):
            self.guide(*self.login, "", "1", "Juniper", "jun", "y", KeyboardInterrupt)
        with patch("core.sources.fetch_myself") as login:
            self.guide("2", "Routing", "rt", "2", "1", "y", "")
            login.assert_not_called()
        self.assertEqual(len(config.load_config(self.path)["products"]), 1)
        self.guide("5", "y")
        self.assertTrue(self.path.with_name("today.json").exists())

    def test_no_components_and_unknown_label(self):
        self.guide(*self.login, "", "")
        original = self.path.read_bytes()
        with patch("core.sources.fetch_project_components", return_value=[]):
            with self.assertRaisesRegex(SystemExit, "No matching"):
                self.guide("2", "Routing", "rt", "1", "missing", "y")
            self.assertEqual(self.path.read_bytes(), original)
            self.guide("2", "Routing", "rt", "1", "partner-visible", "y", "y")
        self.assertEqual(config.load_config(self.path)["membership"]["by"], "label")
        self.assertTrue(self.path.with_name("today.json").exists())
        with patch("core.sources.fetch_project_components") as components:
            pm._main(["--config", str(self.path), "workstreams", "check"])
            components.assert_not_called()
        self.assertIn("Matching open issues:", self.output.getvalue())

    def test_changed_during_assessment_approval(self):
        self.guide(*self.login, "", "")

        def choose(prompt):
            if "assessment now" in prompt:
                self.path.write_bytes(self.path.read_bytes() + b"# other edit\n")
                return "y"
            return "5"

        with patch("commands.setup._ask", side_effect=choose), patch("commands.assess.run") as run, \
                self.assertRaisesRegex(SystemExit, "changed"):
            pm._main(["setup", "--guided"])
        run.assert_not_called()

    def test_optional_tools_are_separate(self):
        self.guide(*self.login, "", "6", "4", "2", "y", "")
        self.assertEqual(config.load_config(self.path)["role"], "analyst")
        found = [dict(name="Lemonade", endpoint="http://127.0.0.1:13305/v1", api_key="",
                      models=["Qwen3.5-4B-FLM"], embeddings=["embed-gemma-300m-FLM"])]
        with patch("core.local_models.probe", return_value=found), patch("core.local_models.pull") as pull:
            self.guide("6", "1", "1", "1", "", "yes", "")
            cfg = config.load_config(self.path)
            self.assertEqual(cfg["model"]["name"], "Qwen3.5-4B-FLM")
            self.assertFalse(cfg["knowledge"]["allow_embeddings"])
            self.guide("6", "1", "e", "1", "1", "yes", "yes", "")
            self.assertTrue(config.load_config(self.path)["knowledge"]["allow_embeddings"])
            pull.assert_not_called()
        with patch("core.knowledge.refresh") as refresh:
            self.guide("6", "3", "1", "", "")
            refresh.assert_not_called()
