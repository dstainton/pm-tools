"""Exercise the public parser and compare real command effects with the menu."""
from contextlib import redirect_stdout
import os
from pathlib import Path
import re
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import yaml

import pm
import pm_install
from commands import knowledge
from core import config, vault, working
from tests import test_credential_recovery as recovery
from tests.test_journeys import Journey


class Menu(Journey):
    def trace(self, *answers, words=""):
        with patch.object(pm, "_main", wraps=pm._main) as dispatch:
            output = self.visit(*answers, words=words)
        calls = [c.args[0] for c in dispatch.call_args_list if c.kwargs.get("journey")]
        return output, [args[2:] if args[0] == "--config" else args for args in calls]

    def test_every_role_pages_and_exit(self):
        for role in working.NAMES:
            self.settings(perspective=role)
            original = self.file.read_bytes()
            with patch("core.sources.send", side_effect=AssertionError), patch("core.vault.backend") as store:
                output, calls = self.trace("more", "m", "/inspect", "")
            self.assertFalse(calls)
            store.assert_not_called()
            self.assertNotIn("General shows tasks", output)
            self.assertIn(working.NAMES[role], output)
            self.assertNotIn("Stopped", output)
            self.assertNotIn(str(self.file), output)
            choices = ["Find another task", "Change or update settings", "Get help with commands"]
            self.assertGreaterEqual(output.count(choices[2]), 4)
            for part in output.split("Enter a number")[:-1]:
                self.assertEqual(re.findall(r"^  [0-9]+\. (.*)$", part, re.M)[-3:], choices)
            self.assertEqual(original, self.file.read_bytes())

    def test_private_before_setup_and_return(self):
        os.environ.pop("PM_CONFIG")
        self.file.unlink()
        with patch("core.sources.send", side_effect=AssertionError):
            out, calls = self.trace("note", "Personal canary")
            self.assertIn("General shows tasks", out)
            self.assertEqual(calls, [["note"]])
            self.assertFalse(Path(".pm-tools/config.yaml").exists())
            output, calls = self.trace("saved", "1", "1", "y")
            self.assertIn("Personal canary", output)
            self.assertEqual(calls, [["saved", "list"], ["saved", "notes"],
                                     ["inbox", "edit", "1", "--follow-up"]])
            self.assertIn("Personal canary", self.visit(words="saved notes"))
            self.assertIn("Updated #1", self.visit("commitments", "1", "y"))
            self.assertIn("No matching", self.visit("commitments"))
            self.visit("role", "developer", "usual")
            self.assertIn("Developer", self.visit("", words=""))
            self.assertIn("Personal canary", self.visit(words="saved notes"))

    def test_dispatch_matches_learning_and_direct_read(self):
        self.settings(perspective="developer")
        self.issues["APS-10"].update(assignee="Test PM", labels=["blocked"])
        args = ("issue", "1", "", "1")
        shown, calls = self.trace(*args)
        self.assertEqual([row[0] for row in calls], ["me", "show"])
        self.assertEqual([shlex.split(line)[1:] for line in shown.splitlines() if line.startswith("  pm ")][:2], calls)
        self.assertIn("Confirmed blocker", self.visit(words=calls[-1]))
        self.visit("settings", "2", "2", words="")
        hidden, same = self.trace(*args)
        self.assertEqual(calls, same)
        self.assertIn("Confirmed blocker", hidden)
        self.assertNotIn("Running this for you", hidden)
        captured = self.visit("note", "private follow up", words="")
        self.assertNotIn("pm inbox", captured)
        self.assertNotIn("pm note", captured)
        self.visit(words="preferences --learning on")
        out, calls = self.trace("investigate", "SDX", "Canary question", "")
        self.assertIn("withheld", out)
        self.assertNotIn("Canary question", out)
        self.assertEqual(calls[-1][-1], "Canary question")

    def test_teaching_a_settings_edit_keeps_the_working_folder_profile(self):
        os.environ.pop("PM_CONFIG")
        with patch("core.local_models.probe", return_value=[]):
            screen, commands = self.trace("model", "")
            shown, = [line for line in screen.splitlines() if line.startswith("  pm --config")]
            replay = shlex.split(shown)[1:]
            self.assertEqual(replay, ["--config", str(self.file), *commands[0]])
            self.visit("", words=replay)
        self.assertFalse(Path(".pm-tools/config.yaml").exists())

    def test_local_drafting_and_explicit_opt_out(self):
        from commands import refine
        with patch.object(refine, "_drafts", wraps=refine._drafts) as draft:
            shown, calls = self.trace("refinement", "SDX")
            self.assertTrue(draft.called)
            self.assertNotIn("--facts", calls[-1])
        self.assertNotIn("Running this for you", next(Path().glob("*.md")).read_text(encoding="utf8"))
        self.settings(model={"enabled": False, "name": "example", "endpoint": "http://localhost:1234"})
        with patch.object(refine, "_drafts", side_effect=AssertionError):
            _, calls = self.trace("refinement", "SDX")
            self.assertIn("--facts", calls[-1])

    def test_unsaved_preferences_and_direct_equivalence(self):
        self.settings(perspective="mixed")
        original = self.file.read_bytes()
        shown, calls = self.trace("role", "developer", "usual")
        self.assertEqual(calls[-1], ["role", "developer", "--usual"])
        self.assertIn("Your usual role is now Developer.", shown)
        self.assertNotIn("Save changes?", shown)
        updated = self.file.read_bytes()
        self.file.write_bytes(original)
        self.visit(words=calls[-1])
        self.assertEqual(updated, self.file.read_bytes())
        self.visit("role", "analyst", "cover", "bad", "", "q", words="")
        self.assertEqual(updated, self.file.read_bytes())


class Store:
    def __init__(self):
        self.entries = {}

    def set_password(self, service, account, value):
        self.entries[service, account] = value

    def get_password(self, service, account):
        return self.entries.get((service, account))

    def delete_password(self, service, account):
        del self.entries[service, account]


class Protected(recovery.SignInFixture):
    def setUp(self):
        super().setUp()
        patcher = patch.object(vault, "backend", return_value=Store())
        self.store = patcher.start().return_value
        self.addCleanup(patcher.stop)

    def test_new_profile_and_shared_use(self):
        self.path.unlink()
        os.environ.pop("PM_CONFIG")
        site = "https://example.atlassian.net"
        with patch("commands.credentials.hidden", return_value="secret-accepted"):
            self.session(site + "/projects/APP", "y", "pm@example.org", "", "2", "y",
                         command="setup --guided --connect-only")
        self.path = self.path.parent / ".pm-tools" / "config.yaml"
        os.environ["PM_CONFIG"] = str(self.path)
        self.assertFalse(config.load_config(self.path)["learn_commands"])
        with patch("core.sources.fetch_confluence_myself", return_value={"accountId": "a"}), \
                patch("core.sources.fetch_confluence_page", return_value={"id": "11", "space": {"key": "DOC"}}):
            self.session(site + "/wiki/spaces/DOC/pages/11", "y", "y", "", command="setup --change page")
        data = yaml.safe_load(self.path.read_bytes())
        self.assertNotEqual(data["confluence"]["api_token"], data["jira"]["api_token"])
        self.assertEqual(len(self.store.entries), 2)
        self.assertEqual(config.load_config(self.path)["confluence"]["api_token"], "secret-accepted")
        self.session("1", "4", "y", command="signin")
        self.assertEqual(len(self.store.entries), 1)
        with self.assertRaises(config.MissingCredential):
            config.load_config(self.path)

    def test_first_connection_from_doctor_never_duplicates_old_plaintext(self):
        self.profile("secret-saved")
        url = "https://example.atlassian.net/wiki/spaces/DOC/pages/11"
        with patch("core.sources.fetch_confluence_myself", return_value={"accountId": "a"}), \
                patch("core.sources.fetch_confluence_page", return_value={"id": "11", "space": {"key": "DOC"}}):
            self.session("2", url, "y", "y", "", command="setup --change wiki")
        text = self.path.read_text()
        self.assertEqual(text.count("secret-saved"), 1)
        self.assertRegex(yaml.safe_load(text)["confluence"]["api_token"], vault.REFERENCE)
        self.assertEqual(config.load_config(self.path)["confluence"]["api_token"], "secret-saved")
        self.assertNotIn("secret-saved", self.output.getvalue())

    def test_failed_store_readback_keeps_the_working_credential(self):
        self.profile("secret-saved")
        with patch.object(self.store, "get_password", return_value=None), self.assertRaises(SystemExit):
            self.session("1", "4", "y", "y", command="signin")
        self.assertEqual(self.path.read_bytes(), self.before)
        self.assertFalse(self.store.entries)

    def test_model_key_uses_only_verified_loopback(self):
        self.profile("secret-saved", "model: {endpoint: 'http://127.0.0.1:8090/v1', name: test, api_key: ''}\n")
        with patch("commands.credentials.hidden", return_value="secret-accepted"), \
                patch("core.sources.fetch_model_ids", side_effect=[recovery.failure(401), ["test"]]):
            self.session("2", "2", "y", "y", command="signin")
        self.assertEqual(config.load_config(self.path)["model"]["api_key"], "secret-accepted")
        with self.assertRaises(config.MissingCredential):
            config.parse_config(self.path.read_bytes().replace(b"8090", b"8091"), self.path)

    def test_authenticated_discovery_and_confirmed_removal(self):
        endpoint = "http://127.0.0.1:8090/v1"
        block = "model: {endpoint: '" + endpoint + "', name: test, api_key: ''}\n"
        block += "local_models:\n  endpoints:\n    - {endpoint: 'http://127.0.0.1:8092/v1'}\n"
        self.profile("secret-saved", block)
        with patch("commands.credentials.hidden", return_value="secret-accepted"), \
                patch("core.sources.fetch_model_ids", side_effect=[recovery.failure(401), ["test"]]):
            self.session("2", "2", "y", "y", command="signin")
        protected = self.path.read_bytes()
        with patch("core.local_models.requests.Session") as sessions:
            fetch = sessions.return_value.__enter__.return_value.request
            reply = fetch.return_value
            reply.status_code = 200
            reply.json.return_value = {"data": [{"id": "test"}]}
            for command, choices in (("setup --section model", ("",)), ("task", ("settings", "model", "r", ""))):
                fetch.reset_mock()
                self.assertIn("installed models", self.session(*choices, command=command))
                self.assertEqual(self.path.read_bytes(), protected)
                self.assertEqual(len(fetch.call_args_list), len(choices[-2:]) * 2)
                for call in fetch.call_args_list:
                    self.assertEqual(call.args[0], "GET")
                    self.assertTrue(call.args[1].endswith("/models"))
                    self.assertFalse(call.kwargs["allow_redirects"])
                    expected = {"Authorization": "Bearer secret-accepted"} if "8090" in call.args[1] else {}
                    self.assertEqual(call.kwargs["headers"], expected)
            self.path.write_bytes(protected.replace(b"8090", b"8091"))
            fetch.reset_mock()
            self.assertIn("Cannot use a local AI sign-in", self.session("", command="setup --section model"))
            self.assertEqual([c.args[1] for c in fetch.call_args_list], ["http://127.0.0.1:8092/v1/models"])
            self.path.write_bytes(protected)
            with patch.object(vault, "backend", side_effect=vault.Unavailable):
                fetch.reset_mock()
                self.session("", command="setup --section model")
                self.assertEqual(len(fetch.call_args_list), 1)
                self.assertEqual(fetch.call_args.kwargs["headers"], {})
        with patch.object(self.store, "delete_password"), self.assertRaisesRegex(SystemExit, "confirm removal"):
            self.session("2", "4", "y", command="signin")
        self.assertEqual(protected, self.path.read_bytes())
        self.assertEqual(config.load_config(self.path)["model"]["api_key"], "secret-accepted")
        self.session("2", "4", "y", command="signin")
        self.assertFalse(self.store.entries)
        self.assertNotIn(b"STORE:", self.path.read_bytes())
        with self.assertRaisesRegex(config.MissingCredential, "removed"):
            config.load_config(self.path)

    def test_public_model_list_can_use_an_exact_local_variable_match(self):
        self.profile("secret-saved", "model: {endpoint: 'http://localhost:8080/v1', api_key: private-inline}\n")
        with patch.dict(os.environ, MODEL_SIGNIN="private-inline"), patch("core.sources.fetch_model_ids") as read:
            self.session("2", "variable", "MODEL_SIGNIN", "y", command="signin")
            read.assert_not_called()
            self.assertEqual(config.load_config(self.path)["model"]["api_key"], "private-inline")
        self.assertNotIn("private-inline", self.output.getvalue())
        self.assertNotIn(b"private-inline", self.path.read_bytes())

    def test_variable_only_services_never_send_secrets(self):
        self.profile("secret-saved", "sharepoint: {client_secret: client-private}\n"
                     "publish: {teams: {webhook: hook-private}, teams_webhook: legacy-private}\n")
        for index, value in enumerate(("client-private", "hook-private", "legacy-private"), 2):
            before = self.path.read_bytes()
            name = "SERVICE_" + str(index)
            with patch.dict(os.environ, {name: value}):
                self.session(str(index), name, "", command="signin")
                self.assertEqual(before, self.path.read_bytes())
                with self.assertRaisesRegex(SystemExit, "same value"):
                    self.session(str(index), "NEW_KEY", command="signin")
                self.assertEqual(before, self.path.read_bytes())
                self.session(str(index), name, "y", command="signin")
                self.assertEqual(self.path.read_bytes(), before.replace(
                    value.encode(), ('"\x24{ENV:' + name + '}"').encode()))
                self.session(str(index), command="signin")
                self.assertNotIn(value, self.output.getvalue())
                for file in self.path.parent.iterdir():
                    if file.is_file():
                        self.assertNotIn(value.encode(), file.read_bytes())
        self.assertFalse(self.store.entries)

    def test_profile_directory_alias_survives_first_save(self):
        folder = self.path.parent / "personal"
        folder.mkdir()
        if os.name == "nt":
            # The runner's home uses a short folder name. The fixture resolves it.
            alias = Path(os.environ["USERPROFILE"]) / "personal"
        else:
            alias = self.path.parent / "alias"
            alias.symlink_to(folder, target_is_directory=True)
        block = {"base_url": "https://example.atlassian.net", "email": "pm@example.org"}
        location = ("jira", "api_token")
        ref = vault.reference()
        vault.put(alias / "profile.yaml", location, block, ref, "secret-accepted")
        path = folder / "profile.yaml"
        path.touch()
        self.assertEqual(vault.fetch(path, location, block, ref), "secret-accepted")
        with self.assertRaises(vault.Unavailable):
            vault.fetch(self.path, location, block, ref)

    def test_migrate_and_bind(self):
        self.profile("secret-saved")
        self.session("1", "4", "y", "y", command="signin")
        safe = self.path.read_bytes()
        self.assertNotIn(b"secret-saved", safe)
        self.assertEqual(config.load_config(self.path)["jira"]["api_token"], "secret-saved")
        for field in (b"example.atlassian", b"pm@example"):
            with self.assertRaises(config.MissingCredential):
                config.parse_config(safe.replace(field, b"changed" + field), self.path)
        with self.assertRaises(config.MissingCredential):
            config.parse_config(safe, self.path.with_name("other.yaml"))
        with patch("commands.credentials.hidden", return_value="secret-accepted"):
            self.session("1", "3", "y", "y", command="signin")
        self.assertEqual(list(self.store.entries.values()), ["secret-accepted"])
        self.assertEqual(config.load_config(self.path)["jira"]["api_token"], "secret-accepted")

    def test_cancel_failed_check_locked_and_missing_store(self):
        self.profile("secret-saved")
        self.session("1", "4", "y", "", command="signin")
        self.login.side_effect = recovery.failure(401)
        self.session("1", "4", "y", "", command="signin")
        self.assertFalse(self.store.entries)
        self.login.side_effect = None
        for fault in (PermissionError("secret-rejected"), ImportError("secret-rejected")):
            with patch.object(vault, "backend", side_effect=fault), self.assertRaises(SystemExit) as error:
                self.session("1", "4", "y", "y", command="signin")
            self.assertNotIn("secret-rejected", str(error.exception))
            self.assertEqual(self.before, self.path.read_bytes())


class Explanation(TestCase):
    def test_downgrade_before_consent(self):
        options = SimpleNamespace(release=True, main=False, branch=None, yes=False, dry_run=False,
                                  code_only=True, replace=True)
        out = recovery.Terminal()
        with patch("pm_install.backend_args"), patch("pm_install.ownership", return_value=(
                None, {"package_version": "0.19.0rc1"})), patch("pm_install.resolve", return_value=(
                "v0.18.0", "a"*40)), redirect_stdout(out), patch("pm_install.prepare") as build, \
                patch("sys.stdin", recovery.Terminal()), patch("sys.stderr", recovery.Terminal()), \
                patch("builtins.input", return_value=""), self.assertRaises(SystemExit):
            pm_install.remote([], options)
        build.assert_not_called()
        self.assertIn("Downgrade from 0.19.0rc1 to 0.18.0", out.getvalue())

    def test_never_report_scan_start_as_success(self):
        for status in ("stale", "interrupted", "unavailable", "partial", "restricted"):
            state = dict(status=status, started="2026-10-10T00:00:00Z")
            self.assertIn("unknown", knowledge.freshness("jira", state))
            state["last_complete"] = "2025-07-10T00:00:00Z"
            message = knowledge.freshness("jira", state)
            self.assertIn("2025", message)
            self.assertNotIn("2026", message)


class Review(Journey):
    def test_updated_personal_profile_can_still_connect(self):
        os.environ.pop("PM_CONFIG")
        self.file.unlink()
        self.visit(words="preferences --learning off --yes")
        self.visit(words="role developer --usual --yes")
        home = Path(".pm-tools/config.yaml")
        with home.open("a", encoding="utf8") as stream:
            stream.write("# Personal choices\nstate:\n  local_path: private\ncustom: kept\n")
        self.visit(words="note Reminder")
        self.assertNotIn("pm setup", self.visit(words="update --config-only --yes"))
        before = home.read_bytes()
        choices = yaml.safe_load(before)
        self.assertIn("output", choices)
        self.visit("setup", "", words="")
        self.assertEqual(before, home.read_bytes())
        with patch.dict(os.environ, APP_TOKEN="private-fixture"), \
                patch("commands.guided.project_url", return_value=(self.jira.url, "APS")):
            self.visit("setup", "project", "y", "pm@example.com", "APP_TOKEN", "y", "", "", words="")
        after = yaml.safe_load(home.read_bytes())
        self.assertEqual(after.pop("jira")["project"], "APS")
        self.assertNotIn("local_only", after)
        del choices["local_only"]
        self.assertEqual(choices, after)
        self.assertIn("# Personal choices", home.read_text(encoding="utf8"))
        self.assertIn("Reminder", self.visit(words="saved notes"))

    def test_replacement_migrates_role_first_profile_without_losing_inbox(self):
        os.environ.pop("PM_CONFIG")
        self.file.unlink()
        self.visit("role", "developer", "usual", words="")
        self.visit("note", "Before replacement", words="")
        home = Path(".pm-tools/config.yaml")
        def restart(command, **kwargs):
            if command[-1] != "--version":
                self.assertIn("--config-only", command)
                self.visit(words=command[1:])
            return 0
        with patch("sys.argv", ["pm_install.py", "--main", "--replace", "--session-only"]), \
                patch("pm_install.remote", return_value="replaced"), patch("pm_install.location", return_value=Path.cwd()), \
                patch("subprocess.call", side_effect=restart):
            pm_install.main()
        self.assertIn("output", yaml.safe_load(home.read_bytes()))
        with patch.dict(os.environ, APP_TOKEN="private-fixture"), \
                patch("commands.guided.project_url", return_value=(self.jira.url, "APS")):
            self.visit("setup", "project", "y", "pm@example.com", "APP_TOKEN", "", "y", "", "", words="")
        settings = yaml.safe_load(home.read_bytes())
        self.assertEqual(settings["perspective"], "developer")
        self.assertEqual(settings["jira"]["project"], "APS")
        self.assertIn("Before replacement", self.visit(words="saved notes"))

    def test_first_session_prompts_and_exit_after_save(self):
        os.environ.pop("PM_CONFIG")
        self.file.unlink()
        guide = (Path(__file__).resolve().parents[1] / "docs/START.md").read_text(encoding="utf8")
        self.assertLess(guide.index("learn commands"), guide.index("Review the connection"))
        with patch.dict(os.environ, APP_TOKEN="private-fixture"), \
                patch("commands.guided.project_url", return_value=(self.jira.url, "APS")):
            screen = self.visit("Connect a project or change scope and sources", "project", "y",
                                "pm@example.com", "APP_TOKEN", "2", "y", "", "", words="")
        self.assertLess(screen.index("learn pm-tools commands"), screen.index("Review these changes"))
        self.assertIn("Project saved", screen)
        self.assertNotIn("Cancelled", screen)
        self.assertNotIn("Running this for you", self.visit("settings", "/storage", "1", words=""))
        with patch.dict(os.environ, APP_TOKEN="private-fixture"):
            self.assertIn("All configured Jira projects", self.visit("more", "/summary", "1", words=""))

    def test_guided_investigation_checks_the_requested_pair(self):
        from core import answers
        from tests.knowledge_challenges import challenges
        real = answers.ask
        with challenges() as fixture:
            def lookup(db, cfg, question, **kwargs):
                return real(fixture.db, fixture.cfg, question, **kwargs)
            with patch.object(answers, "ask", side_effect=lookup):
                question = "Is Kestrel the same as Seabird?"
                shown = self.visit("investigate", "", question, "")
                self.assertIn("Insufficient evidence", shown)
                self.assertIn("Osprey", shown)
                self.assertIn("Albatross", shown)
                self.assertNotIn(question, shown)
                self.assertNotIn("  pm knowledge ask", shown)

    def test_scope_without_global_project(self):
        data = yaml.safe_load(self.file.read_bytes())
        for w in data["workstreams"]:
            w.setdefault("project", data["jira"]["project"])
        del data["jira"]["project"]
        self.settings(**data)
        with patch("core.sources.send", side_effect=AssertionError("menu made a request")):
            self.assertIn("Review my day", self.visit("", words=""))
            self.assertIn("Which sign-in", self.visit("settings", "signin", ""))
            self.assertIn("Jira scope", self.visit("setup", ""))
        for direct, guided, marker in (
                ("ready --plan -w SDX", ("planning", "SDX"), "Planning scope: SDX"),
                ("today -w SDX", ("day", "SDX"), "Actions saved"),
                ("me -w SDX", ("assignments", "SDX", ""), "SDX")):
            self.assertIn(marker, self.visit(words=direct))
            self.assertIn(marker, self.visit(*guided))
        data["workstreams"][-1]["project"] = "OTHER"
        self.settings(**data)
        self.assertIn("OTHER", self.visit("settings", "details"))

    def test_settings_and_nested_actions_follow_the_selected_profile(self):
        other = self.file.with_name("other.yaml")
        other.write_bytes(self.file.read_bytes())
        for enabled in (False, True):
            self.settings(learn_commands=enabled)
            with patch.dict(os.environ, PM_CONFIG=str(other)):
                pin = ["--config", str(self.file)]
                direct = self.visit(words=pin + ["maintenance", "settings"])
                with patch.object(pm, "_main", wraps=pm._main) as dispatch:
                    screen = self.visit("settings", "details", words=pin)
                self.assertEqual(dispatch.call_args.args[0], pin + ["maintenance", "settings"])
                self.assertIn(direct, screen)
                self.assertIn("Personal files", screen)
                self.assertIn("Inbox", screen)
                self.assertEqual("Running this for you" in screen, enabled)
                for choices in (("summary",), ("role", "developer", "once"), ("day", "SDX"),
                                ("triage", "APS", ""), ("repair", "")):
                    out = self.visit(*choices, words=pin)
                    self.assertNotIn("pm do N", out)
                    self.assertNotIn("pm task", out)
                    if not enabled:
                        self.assertNotIn("pm --config", out)
                        self.assertNotIn("Running this for you", out)
                        self.assertNotIn("pm triage --apply", out)

    def test_before_setup_and_quiet_exit(self):
        os.environ.pop("PM_CONFIG")
        self.file.unlink()
        direct = self.visit(words="maintenance settings")
        self.assertIn(direct, self.visit("settings", "details", words=""))
        for choice in ("", "q", KeyboardInterrupt(), EOFError()):
            for answers in ((choice,), ("settings", choice), ("role", choice)):
                screen = self.visit(*answers, words="")
                self.assertNotIn("earlier saves", screen)
                if choice == "":
                    self.assertNotIn("Stopped", screen)
        self.assertFalse(Path(".pm-tools/config.yaml").exists())

    def test_abandon_private_input_and_dates(self):
        before = self.file.read_bytes()
        for answer in ("", "Q", KeyboardInterrupt(), EOFError()):
            self.assertIn("Nothing saved", self.visit("note", answer))
            self.assertNotIn("earlier saves", self.visit("role", "developer", "cover", "", answer or "q"))
            self.assertEqual(self.file.read_bytes(), before)
        self.assertIn("No matching", self.visit("notes"))

    def test_refresh_preserves_status_and_retry(self):
        from core import knowledge
        for status in ("unavailable", "partial", "interrupted", "restricted", "complete"):
            for answers, words in (((), "knowledge sync --full"), (("full", "y"), "task refresh")):
                with self.subTest(status=status, words=words), patch.object(
                        knowledge, "refresh", return_value={"jira": {"status": status}}) as refresh:
                    if status == "complete":
                        self.assertIn("complete", self.visit(*answers, words=words))
                    else:
                        with self.assertRaises(SystemExit) as failed:
                            self.visit(*answers, words=words)
                        self.assertEqual(failed.exception.code, 1)
                    self.assertEqual(refresh.call_args.kwargs["mode"], "full")
        with patch.object(knowledge, "refresh") as refresh:
            self.visit("full", "", words="task refresh")
            refresh.assert_not_called()

    def test_optional_credentials_do_not_block_today(self):
        store = Store()
        model = {"name": "private", "endpoint": "http://127.0.0.1:8090/v1", "api_key": vault.reference()}
        self.settings(model=model,
                      sharepoint={"enabled": True, "client_secret": "\x24{ENV:MISSING_CLIENT_R1}"},
                      publish={"teams": {"enabled": True, "webhook": "\x24{ENV:MISSING_WEBHOOK_R1}"}})
        with patch.object(vault, "backend", return_value=store):
            vault.put(self.file, ("model", "api_key"), model, model["api_key"], "private-test-secret")
            with patch.object(store, "get_password", side_effect=OSError):
                self.assertIn("Actions saved", self.visit("day", "SDX"))
            self.assertIn("Sign-in removed", self.visit("Local AI", "4", "y", words="signin"))
            self.assertFalse(store.entries)
        for word, answers in [("today -w SDX", ()), ("task", ("day", "SDX"))]:
            self.assertIn("Actions saved", self.visit(*answers, words=word))
        with self.assertRaises(config.MissingCredential):
            self.visit(words="refine -w SDX")
        self.assertIn("Planning scope", self.visit("planning", "SDX"))
