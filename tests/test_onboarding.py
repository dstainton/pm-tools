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
    login = ["https://example.atlassian.net/browse/APS-10", "y", "pm@example.com", "APP_TOKEN", "", "y"]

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

    def test_first_time_prompts_and_return_after_stopping_at_workstream_name(self):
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
                           *self.login, "", "1", "Billing", "bill", "y", "2", ""]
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
                self.assertLess(output.index("Project saved"), output.index("Optional backlog assessment"))
                self.assertNotIn("Recheck or stop", output)
                self.assertNotIn("Local search", output.split("Project saved")[0])
                self.assertIn("Added product Billing (BILL)", output)
                self.assertIn("Earlier saves", output)
                self.assertIn("Choose Add a workstream when you return", output)
                self.assertFalse(self.path.with_name("today.json").exists())

                self.output.seek(0)
                self.output.truncate()
                with patch("builtins.input", side_effect=["2", "Refunds", "ref", "Billing", "1", "y", ""]):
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
            self.guide(*self.login, "y", "", "2", "Routing", "rt", "1", "y", "y")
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
            self.guide(*self.login, "", "2", "Routing", "rt", "1", "y", "y", "", "today", "y")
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
            self.guide(*self.login, "y", "y", "q")
        self.assertEqual(read.call_count, 2)
        self.assertIn("Detailed report", self.output.getvalue())
        self.assertNotIn("replaces today's assessment", self.output.getvalue())
        self.assertTrue(self.path.exists())
        self.assertFalse(self.path.with_name("today.json").exists())

    def test_one_command_through_today(self):
        with patch("core.local_models.probe") as probe:
            self.guide(*self.login, "y", "1", "Juniper", "jun", "y",
                       "2", "Routing", "rt", "2", "1", "y", "y")
        probe.assert_not_called()
        result = self.output.getvalue()
        self.assertLess(result.index("Backlog assessment"), result.index("Matching open issues"))
        self.assertEqual(config.load_config(self.path)["workstreams"][0]["product"], "JUN")
        self.assertTrue(self.path.with_name("today.json").exists())

    def test_independent_steps_through_today(self):
        with patch("core.local_models.probe") as probe:
            self.guide(*self.login, "", "")
            self.assertNotIn("Backlog assessment", self.output.getvalue())
            pm._main(["--config", str(self.path), "assess"])
            self.guide("1", "Juniper", "jun", "y", "")
            self.guide("2", "Routing", "rt", "2", "1", "y", "")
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
            self.guide(*self.login[:-2], "")
        self.assertIn("Sign-in failed", self.output.getvalue())
        self.assertFalse(self.path.exists())

    def test_crlf_profile_can_approve_local_model(self):
        self.guide(*self.login, "", "")
        self.path.write_bytes(self.path.read_bytes().replace(b"\n", b"\r\n"))
        provider = dict(name="Ollama", endpoint="http://127.0.0.1:11434/v1", models=["local"])
        with patch("core.local_models.probe", return_value=[provider]):
            self.guide("6", "1", "1", "1", "", "yes")
        self.assertEqual(config.load_config(self.path)["model"]["name"], "local")

    def test_resume_after_product_without_repeating_login(self):
        self.guide(*self.login, "", "")
        self.guide("1", "Juniper", "jun", "y", "")
        with self.assertRaisesRegex(SystemExit, "Earlier approved"):
            self.guide(KeyboardInterrupt)
        with patch("core.sources.fetch_myself") as login:
            self.guide("2", "Routing", "rt", "2", "1", "y", "")
            login.assert_not_called()
        self.assertEqual(len(config.load_config(self.path)["products"]), 1)
        self.guide("5")
        self.assertFalse(self.path.with_name("today.json").exists())

    def test_no_components_and_unknown_label(self):
        self.guide(*self.login, "", "")
        original = self.path.read_bytes()
        with patch("core.sources.fetch_project_components", return_value=[]):
            self.guide("2", "Routing", "rt", "1", "missing", "")
            self.assertEqual(self.path.read_bytes(), original)
            self.guide("2", "Routing", "rt", "1", "missing", "1", "partner-visible", "y", "")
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
        self.guide(*self.login, "", "1", "Billing", "bill", "y", "")
        with patch("commands.workstreams.run") as check:
            self.guide("5", "")
        check.assert_not_called()
        self.assertIn("There are no saved workstreams to check yet", self.output.getvalue())
        self.assertIn("Setup closed", self.output.getvalue())

    def test_decline_empty_component_keeps_earlier_settings(self):
        self.guide(*self.login, "", "")
        previous = self.path.read_bytes()
        with patch("core.sources.fetch_jira_keys", return_value=[]):
            self.guide("2", "Returns", "ret", "1", "")
        output = " ".join(self.output.getvalue().split())
        self.assertIn("Matching open issues: 0", output)
        self.assertIn("Save only if you expect this workstream to be empty", output)
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertFalse(self.path.with_name("today.json").exists())

    def test_configured_field_value_retry_preserves_workstream(self):
        self.guide(*self.login, "", "")
        with self.path.open("a", encoding="utf-8") as profile:
            profile.write("membership: {by: field, field: Team}\n")
        def matching(jira, query, *args, **kwargs):
            return ["APS-10"] if "Juniper" in query else []

        with patch("core.sources.fetch_jira_keys", side_effect=matching):
            self.guide("2", "Routing", "rt", "Typo", "1", "Juniper", "y", "")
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
                       "", "y", "", "")
            pm._main(["--config", str(self.path), "assess"])
            self.guide("unknown", "1", "Juniper", "7", "jun", "y", "")
            self.guide("1", "Second", "jun", "sec", "y", "")
            self.guide("2", "Routing", "rt", "99", "2", "1", "99", "1", "y", "")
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
            self.guide(*self.login, "", "")
            self.guide("2", "Routing", "rt", "2", "no-match", "2", "1", "y", "")
        cfg = config.load_config(self.path)
        self.assertTrue(cfg["workstreams"][0]["components"])
        self.assertNotIn("labels", cfg["workstreams"][0])
        before = self.path.read_bytes()
        self.guide("2", "Second", "RT", "other", "")
        self.guide("6", "4", "")
        self.assertEqual(self.path.read_bytes(), before)

    def test_correct_page_and_register_without_repeating_login(self):
        from core import sources
        site = "https://example.atlassian.net"
        page = {"id": "12", "space": {"key": "DOC"}}
        with patch("commands.setup._ask", side_effect=[
                *self.login, "", "", "4", "https://other.atlassian.net/wiki/spaces/DOC/pages/11",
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
        self.assertEqual([c.args[1] for c in read.call_args_list], ["11", "12"])
        self.assertEqual(config.load_config(self.path)["registers"][0]["name"], "Approvals")

    def test_folder_decline_reports_one_clear_outcome_and_does_not_scan(self):
        self.guide(*self.login, "", "")
        folder = Path(self.dir, "Billing plans")
        folder.mkdir()
        original = self.path.read_bytes()
        with patch("commands.maintenance.verify") as verify:
            self.guide("6", "2", "1", str(folder), "", "", "")
        verify.assert_not_called()
        self.assertEqual(self.path.read_bytes(), original)
        output = self.output.getvalue()
        self.assertIn("Original documents stay unchanged", output)
        self.assertEqual(output.count("Cancelled"), 1)
        self.assertIn("Nothing was written", output)

    def test_optional_server_rescan_and_field_cancellation(self):
        self.guide(*self.login, "", "")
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
        self.guide(*self.login, "", "")
        answers = iter(["1", "Juniper", "jun", "y"])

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

    def test_jira_section_verifies_before_save_and_hides_paste(self):
        from unittest.mock import Mock
        secrets = {}
        store = Mock()
        store.set_password.side_effect = lambda key, account, value: secrets.update({key: value})
        store.get_password.side_effect = lambda key, account: secrets.get(key)
        with patch("core.vault.backend", return_value=store), patch("webbrowser.open") as browser, patch("getpass.getpass", return_value="private-fixture") as paste, \
                patch("commands.setup._ask", side_effect=[*self.login[:3], "", "", "y"]), \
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
        self.guide(*self.login, "", "")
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
        self.guide(*self.login, "", "")
        self.guide("2", "Routing", "rt", "1", "y", "")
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
        self.guide("6", "6", "1", "")
        self.assertEqual(self.path.read_bytes(), before)
        self.guide("6", "6", "1", "y")
        self.assertEqual(config.load_config(self.path)["jira"]["story_points_field"], "customfield_10016")
        self.output.seek(0)
        self.output.truncate()
        pm._main(["--config", str(self.path), "lint", "--refresh"])
        self.assertNotIn("estimate-unverified", self.output.getvalue())
        self.assertNotIn("no-estimate", self.output.getvalue())
        self.assertEqual(delivery_cells()[6], "11")

    def test_developer_opens_assigned_work_directly(self):
        from tests import fake_jira
        self.guide(*self.login, "", "")
        self.guide("2", "Routing", "rt", "1", "y", "")
        issue = next(i for i in fake_jira._Handler.backlog if i["key"] == "APS-10")
        with patch.dict(issue, assignee="Test PM"), patch("commands.setup._ask", side_effect=AssertionError):
            pm._main(["--config", str(self.path), "me"])
        self.assertIn("APS-10", self.output.getvalue())
        self.assertNotIn("APS-11", self.output.getvalue())

    def test_optional_tools_are_separate(self):
        self.guide(*self.login, "", "")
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
            self.guide("6", "3", "1", "")
            refresh.assert_not_called()
