"""First-run and returning journeys using the local Jira fixture only."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
from unittest.mock import patch

import wcwidth

import pm
from commands import guided
from core import config, migrations
from tests.test_cli_end_to_end import CliTestCase


class Terminal(StringIO):
    def isatty(self):
        return True


class FirstSession(CliTestCase):
    login = ["https://example.atlassian.net/browse/APS-10", "y", "pm@example.com", "APP_TOKEN", "y"]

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

    def test_first_time_prompts_and_return_after_stopping_before_component_selection(self):
        self.path.parent.mkdir()
        inbox = self.path.with_name("inbox.json")
        inbox.write_bytes(b'{"notes": []}')
        for width in (60, 80):
            with self.subTest(columns=width), patch.dict(os.environ, COLUMNS=str(width), NO_COLOR="1"), \
                    patch("core.sources.fetch_myself", return_value={"accountId": "u"}) as login, \
                    patch("core.sources.fetch_project", return_value={"key": "APS"}), \
                    patch("core.sources.fetch_project_components", return_value=["Refunds"]) as components, \
                    patch("core.sources.fetch_jira_keys", return_value=["APS-5"]), \
                    patch("commands.assess.run") as assess:
                self.path.write_bytes(Path(migrations.bundled_template_path()).read_bytes())
                self.output.seek(0)
                self.output.truncate()
                answers = ["https://example.atlassian.net/wiki/spaces/DOC/pages/123/PrivateTitle",
                           "https://example.atlassian.net/wiki/x/PrivateShare",
                           *self.login, "2", "Billing", "c", "bill", "y", "1", "q"]
                with patch("builtins.input", side_effect=answers) as ask:
                    pm._main(["setup", "--guided"])
                self.assertEqual(ask.call_count, len(answers))
                assess.assert_not_called()
                components.assert_not_called()
                login.assert_called_once()
                saved = config.load_config(self.path)
                self.assertEqual(saved["products"][0]["abbrev"], "BILL")
                self.assertFalse(saved["workstreams"])
                output = " ".join(self.output.getvalue().split())
                self.assertEqual(output.count("That is a Confluence link"), 2)
                for secret in ("PrivateTitle", "PrivateShare", "pm@example.com", "private-fixture"):
                    self.assertNotIn(secret, output)
                self.assertIn("Never paste a token at this visible prompt", output)
                self.assertIn("You do not need to type them", output)
                self.assertLess(output.index("Sign-in worked"), output.index("Save this Jira connection"))
                self.assertLess(output.index("Project saved"), output.index("Assess the whole project"))
                self.assertNotIn("Recheck or stop", output)
                self.assertNotIn("Local search", output.split("Project saved")[0])
                self.assertIn("Added product Billing (BILL)", output)
                self.assertIn("Earlier saves", output)
                self.assertIn("Choose Add a workstream when you return", output)
                self.assertFalse(self.path.with_name("today.json").exists())

                self.output.seek(0)
                self.output.truncate()
                with patch("builtins.input", side_effect=["1", "Billing", "1", "y", ""]):
                    pm._main(["setup", "--guided"])
                login.assert_called_once()
                components.assert_called_once()
                output = " ".join(self.output.getvalue().split())
                self.assertIn("1 product and 0 workstreams", output)
                self.assertIn("Find Components", output)
                self.assertIn("Include in reports for Billing (BILL)", output)
                self.assertIn("If you already use local search", output)
                self.assertIn("Saving does not start a scan", output)
                self.assertLess(output.index("Matching open issues: 1"), output.index("Save this rule"))
                self.assertIn("Added workstream Refunds (REF)", output)
                self.assertIn("Today was skipped", output)
                stream, = config.load_config(self.path)["workstreams"]
                self.assertEqual(stream["product"], "BILL")
                self.assertEqual(stream["components"], ["Refunds"])
                self.assertEqual(inbox.read_bytes(), b'{"notes": []}')
                self.assertFalse(self.path.with_name("today.json").exists())

    def test_decline_retry_then_group_through_today(self):
        import requests
        with patch("core.dispositions.resolve", side_effect=requests.ConnectionError()) as read:
            self.guide(*self.login, "a", "y", "", "1", "1", "e", "Routing", "rt", "y", "y")
        read.assert_called_once()
        self.assertIn("Actions saved", self.output.getvalue())
        self.assertEqual(len(config.load_config(self.path)["workstreams"]), 1)

    def test_today_recovery_keeps_saved_workstream(self):
        from commands import today
        original = today.run_today

        def retry(*args, **kwargs):
            if read.call_count == 1:
                raise TimeoutError()
            return original(*args, **kwargs)

        with patch("commands.today.run_today", side_effect=retry) as read:
            self.guide(*self.login, "1", "1", "e", "Routing", "rt", "y", "y", "", "today", "y")
        self.assertEqual(read.call_count, 2)
        self.assertEqual(len(config.load_config(self.path)["workstreams"]), 1)
        self.assertIn("Actions saved", self.output.getvalue())

    def test_retry_only_the_failed_assessment_then_stop(self):
        from core import dispositions
        original = dispositions.resolve
        def retry(*args, **kwargs):
            if read.call_count == 1:
                raise TimeoutError()
            return original(*args, **kwargs)

        with patch("core.dispositions.resolve", side_effect=retry) as read:
            self.guide(*self.login, "a", "y", "y", "q")
        self.assertEqual(read.call_count, 2)
        self.assertIn("Detailed report", self.output.getvalue())
        self.assertNotIn("replaces today's assessment", self.output.getvalue())
        self.assertTrue(self.path.exists())
        self.assertFalse(self.path.with_name("today.json").exists())

    def test_one_command_through_today(self):
        with patch("core.local_models.probe") as probe:
            self.guide(*self.login, "a", "y", "2", "Juniper", "y",
                       "1", "2", "1", "e", "Routing", "rt", "y", "y")
        probe.assert_not_called()
        result = wcwidth.strip_sequences(self.output.getvalue())
        self.assertLess(result.index("Backlog assessment"), result.index("Matching open issues"))
        self.assertIn("2. Add a product for reporting", result.partition("Report saved.")[2].partition("Juniper")[0])
        self.assertIn("1. Add a workstream for Today", result.partition("Added product")[2].partition("Choose issues in Jira")[0])
        self.assertEqual(config.load_config(self.path)["workstreams"][0]["product"], "JUN")
        self.assertTrue(self.path.with_name("today.json").exists())

    def test_independent_steps_through_today(self):
        with patch("core.local_models.probe") as probe:
            self.guide(*self.login, "")
            self.assertNotIn("Backlog assessment", self.output.getvalue())
            pm._main(["--config", str(self.path), "assess"])
            self.guide("2", "Juniper", "y", "")
            self.guide("1", "2", "1", "e", "Routing", "rt", "y", "")
            self.assertFalse(self.path.with_name("today.json").exists())
            pm._main(["--config", str(self.path), "today"])
            probe.assert_not_called()
        result = self.output.getvalue()
        self.assertIn("Backlog assessment", result)
        self.assertLess(result.index("Detailed report"), result.rindex("Add a product"))
        self.assertIn("Matching open issues", result)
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

    def test_confirm_corrected_site_and_reject_conflicting_identity(self):
        with patch("core.sources.fetch_myself", return_value={"accountId": "u", "emailAddress": "other@example.org"}), \
                patch("core.sources.fetch_project") as project, self.assertRaisesRegex(SystemExit, "different account"):
            self.guide(self.login[0], "c", *self.login[:-1])
        project.assert_not_called()
        with patch("core.sources.fetch_myself", return_value={"accountId": "u", "active": False}):
            self.guide(*self.login[:-1], "")
        self.assertIn("Sign-in failed", self.output.getvalue())
        self.assertFalse(self.path.exists())

    def test_crlf_profile_can_approve_local_model(self):
        self.guide(*self.login, "")
        self.path.write_bytes(self.path.read_bytes().replace(b"\n", b"\r\n"))
        provider = dict(name="Ollama", endpoint="http://127.0.0.1:11434/v1", models=["local"])
        with patch("core.local_models.probe", return_value=[provider]):
            self.guide("6", "1", "1", "1", "", "yes")
        self.assertEqual(config.load_config(self.path)["model"]["name"], "local")

    def test_resume_after_product_without_repeating_login(self):
        self.guide(*self.login, "")
        self.guide("2", "Juniper", "y", "")
        with self.assertRaisesRegex(SystemExit, "Earlier approved"):
            self.guide(KeyboardInterrupt)
        with patch("core.sources.fetch_myself") as login:
            self.guide("1", "2", "1", "e", "Routing", "rt", "y", "")
            login.assert_not_called()
        self.assertEqual(len(config.load_config(self.path)["products"]), 1)
        self.guide("5")
        self.assertFalse(self.path.with_name("today.json").exists())

    def test_no_components_and_unknown_label(self):
        self.guide(*self.login, "")
        original = self.path.read_bytes()
        with patch("core.sources.fetch_project_components", return_value=[]):
            self.guide("1", "1", "missing", "")
            self.assertEqual(self.path.read_bytes(), original)
            self.guide("1", "1", "missing", "1", "partner-visible", "y", "")
            self.assertIn("No open issues matched", self.output.getvalue())
            self.assertIn("Use labels for all workstreams", self.output.getvalue())
        self.assertEqual(config.load_config(self.path)["membership"]["by"], "label")
        pm._main(["--config", str(self.path), "today"])
        self.assertTrue(self.path.with_name("today.json").exists())
        with patch("core.sources.fetch_project_components") as components:
            pm._main(["--config", str(self.path), "workstreams", "check"])
            components.assert_not_called()
        self.assertIn("Matching open issues:", self.output.getvalue())

    def test_membership_check_explains_why_a_product_alone_is_not_enough(self):
        self.guide(*self.login, "2", "Billing", "c", "bill", "y", "")
        with patch("commands.workstreams.run") as check:
            self.guide("5", "")
        check.assert_not_called()
        self.assertIn("There are no saved workstreams to check yet", self.output.getvalue())
        self.assertIn("Setup closed", self.output.getvalue())

    def test_decline_empty_component_keeps_earlier_settings(self):
        self.guide(*self.login, "")
        previous = self.path.read_bytes()
        with patch("core.sources.fetch_jira_keys", return_value=[]):
            self.guide("1", "1", "e", "Returns", "ret", "")
        output = " ".join(self.output.getvalue().split())
        self.assertIn("Matching open issues: 0", output)
        self.assertIn("Save only if you expect this workstream to be empty", output)
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertFalse(self.path.with_name("today.json").exists())

    def test_configured_field_value_retry_preserves_workstream(self):
        self.guide(*self.login, "")
        with self.path.open("a", encoding="utf-8") as profile:
            profile.write("membership: {by: field, field: Team}\n")
        def matching(jira, query, *args, **kwargs):
            return ["APS-10"] if "Juniper" in query else []

        with patch("core.sources.fetch_jira_keys", side_effect=matching):
            self.guide("1", "Typo", "1", "Juniper", "e", "Routing", "rt", "y", "")
        entry = config.load_config(self.path)["workstreams"][0]
        self.assertEqual(entry["field_values"], ["Juniper"])
        self.assertEqual(entry["name"], "Routing")

    def test_first_visit_recovers_in_place_across_multiple_steps(self):
        import requests
        calls = []

        def login(jira):
            calls.append(jira["email"])
            if len(calls) == 1:
                raise requests.ConnectTimeout("private-fixture")
            if len(calls) == 2:
                raise requests.HTTPError("401 private-fixture")
            return {"accountId": "local"}

        with patch("core.sources.fetch_myself", side_effect=login), \
                patch("core.sources.fetch_project_components",
                      side_effect=[requests.ConnectionError(), ["Secure Data Exchange"]]):
            self.guide("not-a-link", "https://example.atlassian.net/boards/1", self.login[0], "y",
                       "typo", self.login[2], "UNKNOWN_TEST_KEY", "APP_TOKEN", "1", "1", "APP_TOKEN",
                       "y", "")
            pm._main(["--config", str(self.path), "assess"])
            self.guide("unknown", "2", "Juniper", "c", "7", "jun", "y", "")
            self.guide("2", "Second", "c", "jun", "sec", "y", "")
            self.guide("1", "99", "2", "1", "99", "1", "e", "Routing", "rt", "y", "")
            self.assertEqual(calls, [self.login[2]] * 3)
            pm._main(["--config", str(self.path), "today"])
        cfg = config.load_config(self.path)
        # Today independently binds its saved actions to the authenticated account.
        self.assertEqual(calls, [self.login[2]] * 4)
        self.assertEqual([p["abbrev"] for p in cfg["products"]], ["JUN", "SEC"])
        self.assertEqual(cfg["workstreams"][0]["product"], "JUN")
        self.assertTrue(self.path.with_name("today.json").exists())
        for phrase in ("VPN", "Sign-in failed", "Backlog assessment", "already in use", "Actions saved"):
            self.assertIn(phrase, self.output.getvalue())

    def test_switch_back_from_unmatched_label_and_resume_after_cancellation(self):
        with patch("core.sources.fetch_project_components", return_value=["Secure Data Exchange"]):
            self.guide(*self.login, "")
            self.guide("1", "2", "no-match", "2", "1", "e", "Routing", "rt", "y", "")
        cfg = config.load_config(self.path)
        self.assertTrue(cfg["workstreams"][0]["components"])
        self.assertNotIn("labels", cfg["workstreams"][0])
        before = self.path.read_bytes()
        self.guide("1", "1", "e", "Second", "RT", "other", "")
        self.guide("6", "4", "")
        self.assertEqual(self.path.read_bytes(), before)

    def test_correct_page_and_register_without_repeating_login(self):
        from core import sources
        site = "https://example.atlassian.net"
        page = {"id": "12", "space": {"key": "DOC"}}
        with patch("commands.setup._ask", side_effect=[
                *self.login, "", "4", "https://other.atlassian.net/wiki/spaces/DOC/pages/11",
                site + "/wiki/spaces/DOC/pages/11", "y", "2", site + "/wiki/spaces/DOC/pages/12",
                "9", "2", "Approvals", "1", "y", ""]), \
                patch.object(sources, "fetch_myself", return_value={"accountId": "u"}), \
                patch.object(sources, "fetch_project", return_value={"key": "APS"}), \
                patch.object(sources, "fetch_confluence_myself", return_value={"accountId": "u"}), \
                patch.object(sources, "fetch_confluence_page", side_effect=[PermissionError(), page]) as read, \
                patch("core.registers.list_entries", side_effect=[TimeoutError(), []]):
            pm._main(["setup", "--guided"])
            pm._main(["setup", "--guided"])
        self.assertIn("Verification deferred", self.output.getvalue())
        output = " ".join(self.output.getvalue().split())
        self.assertIn("No scan started", output)
        self.assertIn("You will decide separately whether to save", output)
        self.assertIn("Access confirmed for item 12 in space DOC", output)
        self.assertIn("No visible entries", output)
        self.assertIn("Track decisions in Approvals", output)
        self.assertLess(output.index("pages below this link and their comments"),
                        output.index("Save this Confluence connection and register?"))
        self.assertEqual([c.args[1] for c in read.call_args_list], ["11", "12"])
        self.assertEqual(config.load_config(self.path)["registers"][0]["name"], "Approvals")

    def test_folder_decline_reports_one_clear_outcome_and_does_not_scan(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "Billing plans")
        folder.mkdir()
        original = self.path.read_bytes()
        with patch("commands.maintenance.verify") as verify:
            self.guide("6", "2", str(folder), "")
        verify.assert_not_called()
        self.assertEqual(self.path.read_bytes(), original)
        output = self.output.getvalue()
        self.assertIn("Original documents stay unchanged", output)
        self.assertEqual(output.count("Cancelled"), 1)
        self.assertIn("Nothing was written", output)

    def test_optional_server_rescan_and_field_cancellation(self):
        self.guide(*self.login, "")
        before = self.path.read_bytes()
        provider = dict(name="Ollama", endpoint="http://127.0.0.1:11434/v1", models=["local"])
        with patch("core.local_models.probe", side_effect=[[], [provider]]) as probe, \
                patch("core.sources.fetch_fields", return_value=[{"name": "Story points",
                      "id": "customfield_1", "schema": {"type": "string"}}]):
            self.guide("6", "1", "e", "r", "9", "1", "99", "")
            self.guide("6", "6")
            pm._main(["--config", str(self.path), "assess"])
        self.assertEqual(probe.call_count, 2)
        self.assertIn("No matching numeric field", self.output.getvalue())
        self.assertIn("Detailed report", self.output.getvalue())
        self.assertEqual(self.path.read_bytes(), before)

    def test_credential_changed_at_first_save_stops_before_assessment(self):
        answers = iter(self.login)

        def reply(prompt):
            if "Save changes" in prompt:
                os.environ["APP_TOKEN"] = "rotated"
            return next(answers)

        with patch("commands.setup._ask", side_effect=reply), \
                patch("core.sources.fetch_myself", return_value={"accountId": "u"}), \
                patch("core.sources.fetch_project", return_value={"key": "APS"}), \
                self.assertRaisesRegex(SystemExit, "Credential changed"):
            pm._main(["setup", "--guided"])
        self.assertFalse(self.path.exists())

    def test_changed_during_membership_approval(self):
        self.guide(*self.login, "")
        answers = iter(["2", "Juniper", "y"])

        def choose(prompt):
            if "Save changes" in prompt:
                self.path.write_bytes(self.path.read_bytes() + b"# other edit\n")
            return next(answers)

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
        self.guide(*self.login, "")
        self.assertEqual(config.load_config(self.path)["workstreams"], [])

    def test_missing_model_key_cannot_break_a_working_profile(self):
        self.guide(*self.login, "")
        before = self.path.read_bytes()
        found = [dict(name="Ollama", endpoint="http://127.0.0.1:11434/v1", models=["qwen3.5:4b"])]
        with patch("core.local_models.probe", return_value=found):
            self.guide("6", "1", "1", "1", "MISSING_KEY_M7", "")
        self.assertIn("non-empty environment variable", self.output.getvalue())
        self.assertEqual(before, self.path.read_bytes())

    def test_jira_section_verifies_before_save_and_hides_paste(self):
        from unittest.mock import Mock
        secrets = {}
        store = Mock()
        store.set_password.side_effect = lambda key, account, value: secrets.update({key: value})
        store.get_password.side_effect = lambda key, account: secrets.get(key)
        with patch("core.vault.backend", return_value=store), patch("webbrowser.open") as browser, patch("getpass.getpass", return_value="private-fixture") as paste, \
                patch("commands.setup._ask", side_effect=[*self.login[:3], "", "y"]), \
                patch("core.sources.fetch_project", return_value={"key": "APS"}), \
                patch("core.sources.fetch_myself", return_value={"accountId": "test"}):
            pm._main(["setup", "--section", "jira"])
            self.assertEqual(config.load_config(self.path)["jira"]["base_url"], "https://example.atlassian.net")
            browser.assert_not_called()
            paste.assert_called_once()
            output = " ".join(self.output.getvalue().split())
            self.assertIn("Nothing will appear when you paste it here", output)
            self.assertIn("operating system credential store", output)
            self.assertNotIn("private-fixture", self.path.read_text())
            self.assertEqual(config.load_config(self.path)["jira"]["api_token"], "private-fixture")
        self.assertNotIn("private-fixture", self.output.getvalue())

    def test_optional_cancel_and_timeout_preserves_credentials(self):
        import requests
        self.guide(*self.login, "")
        self.guide("6", "")
        pm._main(["--config", str(self.path), "assess"])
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
        self.guide(*self.login, "")
        self.guide("1", "1", "e", "Routing", "rt", "y", "")
        pm._main(["--config", str(self.path), "lint"])
        pm._main(["--config", str(self.path), "ready", "--plan"])
        pm._main(["--config", str(self.path), "report", "--facts"])
        self.assertIn("Story points unavailable", self.output.getvalue())

        def delivery_cells():
            folder = self.path.parent / "out"
            previous = set(folder.glob("update_*_leadership_*.md"))
            pm._main(["--config", str(self.path), "report", "--facts", "--audience", "leadership"])
            report, = set(folder.glob("update_*_leadership_*.md")) - previous
            table = report.read_text(encoding="utf-8").split("## Delivery")[-1]
            row = next(line for line in table.splitlines() if line.startswith("| RT |"))
            return [cell.strip() for cell in row.split("|")]

        cells = delivery_cells()
        self.assertEqual((cells[3], cells[6]), ("Unverified", "Unverified"))
        self.assertIn("estimate-unverified", self.output.getvalue())
        self.assertIn("Point totals unverified", self.output.getvalue())
        self.assertNotIn("No story-point estimate", self.output.getvalue())
        before = self.path.read_bytes()
        self.guide("6", "6", "")
        self.assertEqual(self.path.read_bytes(), before)
        self.guide("6", "6", "y")
        self.assertEqual(config.load_config(self.path)["jira"]["story_points_field"], "customfield_10016")
        self.output.seek(0)
        self.output.truncate()
        pm._main(["--config", str(self.path), "lint", "--refresh"])
        self.assertNotIn("estimate-unverified", self.output.getvalue())
        self.assertNotIn("no-estimate", self.output.getvalue())
        self.assertEqual(delivery_cells()[6], "11")

    def test_developer_opens_assigned_work_directly(self):
        from tests import fake_jira
        self.guide(*self.login, "")
        self.guide("1", "1", "e", "Routing", "rt", "y", "")
        issue = next(i for i in fake_jira._Handler.backlog if i["key"] == "APS-10")
        with patch.dict(issue, assignee="Test PM"), patch("commands.setup._ask", side_effect=AssertionError):
            pm._main(["--config", str(self.path), "me"])
        self.assertIn("APS-10", self.output.getvalue())
        self.assertNotIn("APS-11", self.output.getvalue())

    def test_optional_tools_are_separate(self):
        self.guide(*self.login, "")
        self.guide("6", "4", "2", "y")
        self.assertEqual(config.load_config(self.path)["role"], "analyst")
        found = [dict(name="Lemonade", endpoint="http://127.0.0.1:13305/v1", api_key="",
                      models=["Qwen3.5-4B-FLM"], embeddings=["embed-gemma-300m-FLM"])]
        with patch("core.local_models.probe", return_value=found), patch("core.local_models.pull") as pull:
            self.guide("6", "1", "1", "1", "", "yes")
            cfg = config.load_config(self.path)
            self.assertEqual(cfg["model"]["name"], "Qwen3.5-4B-FLM")
            self.assertFalse(cfg["knowledge"]["allow_embeddings"])
            self.guide("6", "1", "e", "1", "1", "yes", "yes")
            self.assertTrue(config.load_config(self.path)["knowledge"]["allow_embeddings"])
            pull.assert_not_called()
        with patch("core.knowledge.refresh") as refresh:
            self.guide("6", "3", "")
            refresh.assert_not_called()

    def test_first_today_in_nine_replies_without_an_assessment_or_guessed_scope(self):
        answers = [*self.login, "1", "1", "y", "y"]
        self.assertEqual(len(answers), 9)
        with patch("commands.assess.run") as assessment, patch("core.knowledge.refresh") as scan:
            self.guide(*answers)
        assessment.assert_not_called()
        scan.assert_not_called()
        cfg = config.load_config(self.path)
        self.assertTrue(cfg["learn_commands"])
        group, = cfg["workstreams"]
        self.assertEqual(group["components"], ["Secure Data Exchange"])
        self.assertEqual(group["name"], "Secure Data Exchange")
        self.assertEqual(group["abbrev"], "SDE")
        self.assertTrue(self.path.with_name("today.json").exists())
        text = " ".join(self.output.getvalue().split())
        self.assertIn("For a daily list, start with 1", text)
        self.assertNotIn("Would you like to learn", text)
        self.assertNotIn("Optional backlog assessment", text)
        self.assertIn("STATUS TODAY", text)

    def test_wrong_count_corrected_without_losing_custom_names_or_approving_today(self):
        self.guide(*self.login, "")
        with patch("core.sources.fetch_project_components", return_value=["Old", "New"]), \
                patch("commands.doctor._membership_jql", return_value="project = APS"), \
                patch("core.sources.fetch_jira_keys", side_effect=[[], ["APS-1"]]) as count, \
                patch("commands.today.run_today") as read:
            self.guide("today", "1", "e", "My group", "mg", "c", "2", "y", "")
        self.assertEqual(count.call_count, 2)
        read.assert_not_called()
        group, = config.load_config(self.path)["workstreams"]
        self.assertEqual((group["components"], group["name"], group["abbrev"]), (["New"], "My group", "MG"))
        self.assertIn("No open issues matched", self.output.getvalue())
        self.assertIn("Matching open issues: 1", self.output.getvalue())

    def test_filter_paging_retains_original_component_numbers_and_avoids_duplicate_codes(self):
        self.guide(*self.login, "")
        names = [f"Service Alpha {i}" for i in range(1, 13)]
        with patch("core.sources.fetch_project_components", return_value=names), \
                patch("core.sources.fetch_jira_keys", return_value=[]):
            self.guide("1", "m", "/Alpha 12", "1", "12", "y", "")
            self.guide("1", "/Alpha 12", "12", "y", "")
        first, second = config.load_config(self.path)["workstreams"]
        self.assertEqual(first["components"], [names[-1]])
        self.assertEqual(first["components"], second["components"])
        for key in ("name", "abbrev"):
            self.assertNotEqual(first[key], second[key])
        self.assertIn("keep their original numbers", self.output.getvalue())

    def test_reparse_flag_checked_before_review_and_correctable_without_content_access(self):
        from core import file_sources
        from types import SimpleNamespace
        import stat
        self.guide(*self.login, "")
        blocked = Path(self.dir, "Special location")
        approved = Path(self.dir, "Billing")
        approved.mkdir()
        original = Path.lstat

        def metadata(path, *args, **kwargs):
            if path == blocked:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x431)
            return original(path, *args, **kwargs)

        with patch("pathlib.Path.lstat", metadata), patch("core.knowledge.refresh") as scan, \
                patch.object(file_sources, "_read") as read, \
                patch("core.windows_files.attributes", return_value=0):
            self.guide("6", "2", str(blocked), str(approved), "y", "")
        read.assert_not_called()
        scan.assert_not_called()
        root, = config.load_config(self.path)["file_roots"]
        self.assertEqual(root["name"], "Billing")
        self.assertEqual(root["path"], str(approved))
        text = " ".join(self.output.getvalue().split())
        self.assertLess(text.index("special location"), text.index("File types"))
        self.assertNotIn("Cannot read or save settings", text)
        self.assertIn("Verification deferred", text)

    def test_changed_folder_after_review_does_not_save(self):
        from core import file_sources
        self.guide(*self.login, "")
        before = self.path.read_bytes()
        folder = Path(self.dir, "Local")
        folder.mkdir()
        check = file_sources._check
        changed = False

        def answer(prompt):
            nonlocal changed
            if "Save changes" in prompt:
                changed = True
            return next(replies)

        def metadata(path):
            if path == folder and changed:
                raise file_sources.Unavailable("unpinned")
            return check(path)

        replies = iter(["6", "2", str(folder), "y"])
        with patch("core.file_sources._check", side_effect=metadata), patch("commands.setup._ask", side_effect=answer), \
                patch("commands.maintenance.verify") as verify, self.assertRaisesRegex(SystemExit, "Folder not saved"):
            pm._main(["setup", "--guided"])
        verify.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_limits_are_corrected_in_place_with_effects_visible(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "Billing")
        folder.mkdir()
        self.guide("6", "2", str(folder), "c", "5", "-1", "10000", "1000", "32", "y", "")
        root, = config.load_config(self.path)["file_roots"]
        self.assertEqual((root["max_files"], root["max_mb"]), (10000, 32))
        text = " ".join(self.output.getvalue().split())
        self.assertIn("Skip files over 32 MiB", text)
        self.assertIn("more than 10,000 files", text)
        self.assertNotIn("50,000 entries", text)
        self.assertIn("Choose auto or a positive whole number", text)
        self.assertIn("Nothing saved.", text)

    def test_large_folder_does_not_require_an_estimate_or_start_without_consent(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "Library")
        folder.mkdir()
        with patch("core.knowledge.refresh") as scan:
            self.guide("6", "2", str(folder), "y", "")
        scan.assert_not_called()
        root, = config.load_config(self.path)["file_roots"]
        self.assertEqual((root["collection"], root["max_files"], root["max_mb"]), ("managed", "auto", "auto"))
        text = " ".join(self.output.getvalue().split())
        self.assertIn("Check all eligible files in batches.", text)
        self.assertIn("Progress is saved in batches", text)
        self.assertIn("Verification deferred", text)
        self.assertNotIn("Maximum files (", text)
        self.assertNotIn("Maximum MiB per file (", text)

    def test_onedrive_review_is_metadata_only_and_does_not_offer_collection(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "OneDrive")
        folder.mkdir()
        with patch("core.onedrive._accounts", return_value=[folder]), \
                patch("core.onedrive.inspect_folder", return_value="private-binding"), \
                patch("core.file_sources.Feed", side_effect=AssertionError), \
                patch("commands.maintenance.after_save", side_effect=AssertionError):
            self.guide("6", "2", str(folder), "y")
        cfg = config.load_config(self.path)
        root, = cfg["file_roots"]
        self.assertEqual(root["collection"], "onedrive-metadata")
        self.assertEqual(root["onedrive_root"], "private-binding")
        text = " ".join(self.output.getvalue().split())
        self.assertIn("Save this OneDrive location for manual checks only?", text)
        self.assertIn("Collection is disabled", text)
        self.assertNotIn("private-binding", text)
        self.assertNotIn("Allow local search to include", text)
        self.assertNotIn("Future updates to local search can copy data from OneDrive", text)
        pm._main(["--config", str(self.path), "knowledge", "status", "--source", "files"])
        self.assertIn("ONEDRIVE | MANUAL CHECKS ONLY", self.output.getvalue())
        with self.assertRaises(SystemExit):
            pm._main(["--config", str(self.path), "knowledge", "sync", "--folder", "OneDrive"])
        self.assertIn("OneDrive collection is disabled", self.output.getvalue())

        def listing(path):
            self.assertEqual(path, folder)
            yield "Private name", 0x500020, 0

        with patch("core.onedrive._accounts", return_value=[folder]), \
                patch("core.onedrive.inspect_folder", return_value="private-binding"), \
                patch("core.windows_files.entries", side_effect=listing), \
                patch("core.file_sources.Feed", side_effect=AssertionError):
            self.guide("6", "2", "1", "1")
        self.assertIn("Online-only files skipped | 1", self.output.getvalue())
        self.assertNotIn("Private name", self.output.getvalue())
        self.guide("6", "2", "1", "3", "y")
        self.assertFalse(config.load_config(self.path)["file_roots"])
        self.assertTrue(folder.is_dir())

    def test_onedrive_rechecks_approval_and_decline_keeps_profile(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "OneDrive")
        folder.mkdir()
        before = self.path.read_bytes()
        with patch("core.onedrive._accounts", return_value=[folder]), \
                patch("core.onedrive.inspect_folder", side_effect=["initial", "initial", "changed"]):
            self.guide("6", "2", str(folder), "")
            self.assertEqual(self.path.read_bytes(), before)
            with self.assertRaisesRegex(SystemExit, "registration changed"):
                self.guide("6", "2", str(folder), "y")
        self.assertEqual(self.path.read_bytes(), before)

    def test_user_can_choose_a_million_files_and_preserve_a_legacy_review(self):
        from commands.file_setup import _preview
        self.guide(*self.login, "")
        folder = Path(self.dir, "Billing")
        folder.mkdir()
        self.guide("6", "2", str(folder), "c", "5", "1000000", "32", "y", "")
        root, = config.load_config(self.path)["file_roots"]
        self.assertEqual(root["max_files"], 1000000)
        self.assertIn("1,000,000 files", " ".join(self.output.getvalue().split()))
        root.pop("collection")
        root.update(max_files=1000, max_mb=8)
        text = " ".join(_preview(root))
        self.assertIn("50,000 entries", text)
        self.assertIn("more than 1,000 files", text)
        self.assertIn("Skip files over 8 MiB", text)

    def test_folder_back_keeps_setup_open_from_both_entry_points(self):
        self.guide(*self.login, "")
        before = self.path.read_bytes()
        for command, start in ((["setup", "--guided"], []), ([], ["/setup", "1"])):
            for width in (60, 80):
                with self.subTest(command=command, width=width), \
                        patch.dict(os.environ, PM_CONFIG=str(self.path), COLUMNS=str(width), NO_COLOR="1"):
                    self.output.seek(0)
                    self.output.truncate()
                    answers = [*start, "m", "6", "2", "", "b", ""]
                    with patch("builtins.input", side_effect=answers) as prompt:
                        pm._main(command)
                    self.assertEqual(prompt.call_count, len(answers))
                    text = self.output.getvalue()
                    self.assertEqual(text.count("Optional setup."), 2)
                    self.assertIn("Back to optional setup", text)
                    self.assertIn("Setup closed", text)
                    self.assertNotIn("\x1b", text)
                    self.assertEqual(before, self.path.read_bytes())

    def test_schedule_review_and_no_model_do_not_change_the_profile(self):
        self.guide(*self.login, "")
        before = self.path.read_bytes()
        with patch("commands.schedule._register_windows") as register, \
                patch("core.local_models.probe", return_value=[]):
            self.guide("6", "5", "")
            with patch("builtins.input", side_effect=["6", "5", "y", "1", "", ""]):
                pm._main(["setup", "--guided"])
            self.guide("6", "1", "")
        register.assert_not_called()
        text = " ".join(self.output.getvalue().split())
        self.assertIn("Manual checks only", text)
        self.assertIn("Create the knowledge schedule?", text)
        self.assertIn("Schedule unchanged", text)
        self.assertNotIn("GPU and memory", text)
        self.assertIn("factual reports and word search", text)
        self.assertIn("Local AI settings unchanged", text)
        self.assertEqual(before, self.path.read_bytes())

    def test_back_before_selecting_a_component_can_correct_the_product(self):
        self.guide(*self.login, "2", "Billing", "y", "")
        with patch("core.sources.fetch_project_components", return_value=["Refunds"]):
            self.guide("1", "Billing", "b", "No product", "Refunds", "y", "")
        group, = config.load_config(self.path)["workstreams"]
        self.assertNotIn("product", group)
        self.assertEqual(group["name"], "Refunds")

    def test_correct_folder_options_without_losing_the_other_selections(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "Approved files")
        folder.mkdir()
        with patch("commands.maintenance.verify") as scan:
            self.guide("6", "2", str(folder), "c", "3", "2", "c", "4", "invalid", "pdf,docx", "*.bak",
                       "c", "5", "2500", "18", "y")
        scan.assert_called_once()
        root, = config.load_config(self.path)["file_roots"]
        self.assertEqual(root["project"], "APS")
        self.assertEqual(root["formats"], ["pdf", "docx"])
        self.assertEqual(root["exclude"], ["*.bak"])
        self.assertEqual((root["max_files"], root["max_mb"]), (2500, 18))

    def test_folder_check_explains_limited_coverage_when_one_file_is_too_large(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "Plans")
        folder.mkdir()
        with (folder / "large.txt").open("wb") as document:
            document.truncate(9 * 1024 ** 2)
        with patch.dict(os.environ, COLUMNS="60", NO_COLOR="1"):
            self.guide("m", "6", "2", str(folder), "y", "y")
        result = self.output.getvalue().split("KNOWLEDGE SYNC")[-1]
        self.assertIn("Skipped | 1 file, 0 folders", result)
        self.assertIn("Files over the size limit | 1", result)
        self.assertIn("Coverage still limited", result)
        self.assertNotIn("Collection verified", result)
        for line in result.splitlines():
            if not line.strip().startswith("pm "):
                self.assertLessEqual(len(line), 60, line)

    def test_folder_check_reports_real_counts_and_respects_plain_width(self):
        self.guide(*self.login, "")
        folder = Path(self.dir, "Plans")
        folder.mkdir()
        (folder / "plan.txt").write_text("Example plan", encoding="utf8")
        with patch.dict(os.environ, COLUMNS="60", NO_COLOR="1"):
            self.guide("6", "2", str(folder), "y", "y")
        result = self.output.getvalue().split("KNOWLEDGE SYNC")[-1]
        self.assertIn("FOLDER | Plans", result)
        self.assertIn("1 saved, 1 indexed", result)
        self.assertIn("Collection verified", result)
        self.assertNotIn("+00:00", result)
        self.assertNotIn("\x1b", result)
        for line in result.splitlines():
            if not line.strip().startswith("pm "):
                self.assertLessEqual(len(line), 60, line)
