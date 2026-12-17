"""First-run and returning journeys using the local Jira fixture only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
from unittest.mock import patch

import pm
from commands import guided
from core import config, migrations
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

    def test_template_with_windows_line_endings(self):
        template = Path(migrations.bundled_template_path()).read_text(encoding="utf-8")
        self.path.parent.mkdir()
        self.path.write_bytes(template.replace("\n", "\r\n").encode())
        before = self.path.read_bytes()
        self.guide(self.login[0], "n")
        self.assertEqual(before, self.path.read_bytes())
        self.guide(*self.login, "", "")
        self.assertEqual(config.load_config(self.path)["workstreams"], [])

    def test_missing_model_key_cannot_break_a_working_profile(self):
        self.guide(*self.login, "", "")
        before = self.path.read_bytes()
        found = [dict(name="Ollama", endpoint="http://127.0.0.1:11434/v1", models=["qwen3.5:4b"])]
        with patch("core.local_models.probe", return_value=found):
            self.guide("6", "1", "1", "1", "MISSING_KEY_M7", "")
        self.assertIn("non-empty environment variable", self.output.getvalue())
        self.assertEqual(before, self.path.read_bytes())

    def test_legacy_jira_section_skips_saved_login_and_hides_paste(self):
        with patch("webbrowser.open") as browser, patch("getpass.getpass", return_value="private-fixture") as paste, \
                patch("commands.setup._ask", side_effect=["juniper", "y", "", "test@example.org"]), \
                patch("core.sources.fetch_myself", return_value={"displayName": "Test"}):
            pm._main(["setup", "--section", "jira"])
            self.assertEqual(config.load_config(self.path)["jira"]["base_url"], "https://juniper.atlassian.net")
            pm._main(["setup", "--section", "jira"])
            browser.assert_called_once()
            paste.assert_called_once()
        self.assertNotIn("private-fixture", self.output.getvalue())

    def test_optional_menu_returns_and_timeout_preserves_credentials(self):
        import requests
        self.guide(*self.login, "", "6", "", "5", "y", "")
        self.assertIn("Backlog assessment", self.output.getvalue())
        before = self.path.read_bytes()
        with patch("core.sources.fetch_myself", side_effect=requests.ConnectTimeout()), \
                self.assertRaises(SystemExit):
            pm._main(["--config", str(self.path), "doctor"])
        self.assertIn("Check network access", self.output.getvalue())
        self.assertNotIn("fix Jira credentials", self.output.getvalue())
        self.assertNotIn("pm setup --section jira", self.output.getvalue())
        self.assertEqual(before, self.path.read_bytes())

    def test_estimates_need_an_approved_mapping(self):
        self.guide(*self.login, "", "2", "Routing", "rt", "1", "y", "y")
        pm._main(["--config", str(self.path), "lint"])
        pm._main(["--config", str(self.path), "ready", "--plan"])
        pm._main(["--config", str(self.path), "report", "--facts"])
        self.assertIn("Story points unavailable", self.output.getvalue())

        def delivery_cells():
            pm._main(["--config", str(self.path), "report", "--facts", "--audience", "leadership"])
            report = next((self.path.parent / "out").glob("weekly_report_leadership_*.md"))
            table = report.read_text(encoding="utf-8").split("## Delivery")[-1]
            row = next(line for line in table.splitlines() if line.startswith("| RT |"))
            return [cell.strip() for cell in row.split("|")]

        cells = delivery_cells()
        self.assertEqual((cells[3], cells[6]), ("Unverified", "Unverified"))
        self.assertIn("estimate-unverified", self.output.getvalue())
        self.assertIn("Point totals unverified", self.output.getvalue())
        self.assertNotIn("No story-point estimate", self.output.getvalue())
        before = self.path.read_bytes()
        self.guide("6", "6", "1", "")
        self.assertEqual(self.path.read_bytes(), before)
        self.guide("6", "6", "1", "y", "")
        self.assertEqual(config.load_config(self.path)["jira"]["story_points_field"], "customfield_10016")
        self.output.seek(0)
        self.output.truncate()
        pm._main(["--config", str(self.path), "lint", "--refresh"])
        self.assertNotIn("estimate-unverified", self.output.getvalue())
        self.assertNotIn("no-estimate", self.output.getvalue())
        self.assertEqual(delivery_cells()[6], "11")

    def test_developer_opens_assigned_work_from_today(self):
        from tests import fake_jira
        self.guide(*self.login, "", "2", "Routing", "rt", "1", "y", "")
        issue = next(i for i in fake_jira._Handler.backlog if i["key"] == "APS-10")
        with patch.dict(issue, assignee="Test PM"), patch("commands.setup._ask", side_effect=["m", "m", "4", ""]):
            pm._main(["--config", str(self.path), "today", "--guided"])
        self.assertIn("APS-10", self.output.getvalue())
        self.assertNotIn("APS-11", self.output.getvalue())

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
