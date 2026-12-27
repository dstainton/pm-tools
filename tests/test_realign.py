"""Exercise the public parser and compare real command effects with the menu."""
from contextlib import redirect_stdout, redirect_stderr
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
                output, calls = self.trace("more", "1", "m", "/inspect", "b", "b", "b", "")
            self.assertFalse(calls)
            store.assert_not_called()
            self.assertNotIn("General shows tasks", output)
            self.assertIn(working.NAMES[role], output)
            self.assertNotIn("Stopped", output)
            self.assertNotIn(str(self.file), output)
            choices = ["Find another task", "Manage settings and connections", "Get help"]
            self.assertGreaterEqual(output.count("Enter a number to continue."), 6)
            for part in output.split("What would you like to accomplish?")[1:]:
                first = part.split("Enter a number")[0]
                self.assertEqual(re.findall(r"^  [0-9]+\. (.*)$", first, re.M)[-3:], choices)
            self.assertIn("Inspect an issue", output)
            self.assertEqual(original, self.file.read_bytes())

    def test_private_before_setup_and_return(self):
        os.environ.pop("PM_CONFIG")
        self.file.unlink()
        with patch("core.sources.send", side_effect=AssertionError):
            out, calls = self.trace("note", "Personal canary")
            self.assertIn("General shows tasks", out)
            self.assertEqual(calls, [["note"]])
            self.assertFalse(Path(".pm-tools/config.yaml").exists())
            output, calls = self.trace("saved", "3", "1", "y")
            self.assertIn("Personal canary", output)
            self.assertEqual(calls, [["saved", "list"], ["saved", "notes"],
                                     ["inbox", "edit", "1", "--follow-up"]])
            self.assertIn("Personal canary", self.visit(words="saved notes"))
            self.assertIn("Updated #1", self.visit("commitments", "1", "y"))
            self.assertIn("No matching", self.visit("commitments"))
            self.visit("role", "developer", "usual", "y")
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
        self.visit("settings", "2", "2", "y", words="")
        hidden, same = self.trace(*args)
        self.assertEqual(calls, same)
        self.assertIn("Confirmed blocker", hidden)
        self.assertNotIn("Running this pm-tools command for you", hidden)
        captured = self.visit("note", "private follow up", words="")
        self.assertNotIn("pm inbox", captured)
        self.assertNotIn("pm note", captured)
        self.visit(words="preferences --learning on")
        out, calls = self.trace("investigate", "SDX", "Canary question", "")
        self.assertIn("withheld", out)
        self.assertNotIn("Canary question", out)
        self.assertEqual(calls[-1][-1], "Canary question")

    def test_schedule_teaching_tracks_dispatch_and_preserves_profile(self):
        from commands import schedule
        from core import paths
        self.settings(state=dict(local_path=self.dir, shared_path=self.dir))
        path = Path(paths.schedule_path(yaml.safe_load(self.file.read_bytes())))
        with patch.object(schedule, "_register_windows", return_value=None), \
                patch.dict(os.environ, COLUMNS="38", NO_COLOR="1"):
            for mode in ("environment", "default", "explicit"):
                if mode == "default":
                    os.environ.pop("PM_CONFIG")
                if mode == "explicit":
                    self.file = self.file.rename("selected profile.yaml").absolute()
                pin = ["--config", str(self.file)] if mode == "explicit" else []
                for learn in (False, True):
                    with self.subTest(mode=mode, learn=learn):
                        self.settings(learn_commands=learn)
                        before = self.file.read_bytes()
                        if pin:
                            help_page = self.visit(words=pin + ["schedule", "-h", "--advanced"])
                            self.assertIn(f"pm --config '{self.file}' schedule add knowledge", help_page)
                        direct = self.visit(words=pin + ["schedule"])
                        self.assertIn("No scheduled commands", direct)
                        self.assertNotIn("pm schedule", direct)
                        shown, calls = self.trace("1", "06:30", "y", words=pin + ["task", "schedule"])
                        self.assertNotIn("\x1b", shown)
                        self.assertEqual(calls, [["schedule"], ["schedule", "add", "knowledge",
                                                               "--at", "06:30", "--every-hours", "4"]])
                        examples = [shlex.split(line) for line in shown.splitlines() if line.startswith("  pm ")]
                        self.assertEqual(examples, [["pm", *pin, *c] for c in calls] if learn else [])
                        self.assertNotIn("schedule add today", shown)
                        self.assertNotIn("schedule add report", shown)
                        saved = path.read_bytes()
                        job, = schedule._store(yaml.safe_load(before))["jobs"]
                        self.assertEqual(job["interval"], 4)
                        self.assertIn(str(self.file), job["args"])
                        for command, replies in ((["schedule"], ()), (["task", "schedule"], ("",)),
                                                 (["doctor", "--guided"], ("Review automation", "1", "2", "", "n"))):
                            screen = self.visit(*replies, words=pin + command)
                            self.assertIn("every 4 hours", screen)
                            self.assertNotIn("schedule add", screen)
                            if not learn:
                                self.assertNotIn("  pm ", screen)
                            self.assertEqual(path.read_bytes(), saved)
                        self.assertEqual(self.file.read_bytes(), before)
                        path.unlink()

    def test_failed_registration_retains_job_and_explains_retry(self):
        from commands import schedule
        self.settings(state=dict(local_path=self.dir, shared_path=self.dir))
        with patch.object(schedule, "os", wraps=os) as windows, \
                patch.object(schedule, "_register_windows", return_value="denied") as register:
            windows.name = "nt"
            for learn in (True, False):
                self.settings(learn_commands=learn)
                output = recovery.Terminal()
                with redirect_stdout(output), redirect_stderr(output), patch("builtins.input", side_effect=([] if learn else ["1"]) + ["1", "", "y"]), \
                        self.assertRaises(SystemExit) as failure:
                    pm._main(["task", "schedule"])
                self.assertEqual(failure.exception.code, 1)
                self.assertIn("Not registered", output.getvalue())
                self.assertEqual("pm schedule add" in output.getvalue(), learn)
                self.assertIn("failed", self.visit(words="schedule"))
            self.assertEqual(register.call_count, 2)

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
        self.assertNotIn("Running this pm-tools command for you", next(Path().glob("*.md")).read_text(encoding="utf8"))
        self.settings(model={"enabled": False, "name": "example", "endpoint": "http://localhost:1234"})
        with patch.object(refine, "_drafts", side_effect=AssertionError):
            _, calls = self.trace("refinement", "SDX")
            self.assertIn("--facts", calls[-1])

    def test_unsaved_preferences_and_direct_equivalence(self):
        self.settings(perspective="mixed")
        original = self.file.read_bytes()
        shown, calls = self.trace("role", "developer", "usual", "y")
        self.assertEqual(calls[-1], ["role", "developer", "--usual"])
        self.assertIn("Your usual role is now Developer.", shown)
        self.assertNotIn("Save changes?", shown)
        updated = self.file.read_bytes()
        self.file.write_bytes(original)
        self.visit("y", words=calls[-1])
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
        self.visit("role", "developer", "usual", "y", words="")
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
        self.assertNotIn("Running this pm-tools command for you", self.visit("settings", "/storage", "12", words=""))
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
                rename = self.visit("investigate", "", "What is the new name for Kestrel?", "")
                self.assertIn("connects Kestrel to Osprey", rename)
                reverse = self.visit("investigate", "", "Was Osprey renamed to Kestrel?", "")
                self.assertIn("Insufficient evidence", reverse)
                self.assertNotIn("connects Kestrel", reverse)
                supported = self.visit("investigate", "", "Is Osprey what Kestrel became?", "")
                self.assertIn("connects Kestrel to Osprey", supported)
                reverse = self.visit("investigate", "", "Was Kestrel previously known by the name Osprey?", "")
                self.assertIn("Insufficient evidence", reverse)
                self.assertNotIn("connects Kestrel", reverse)
                from tests.test_knowledge import page
                fixture.pages["900"] = page("900", "<p>Myth:</p><p>SDX was renamed to P2P.</p>")
                with patch("core.sources.list_confluence_inventory",
                           return_value=(list(fixture.pages.values()), False)):
                    self.assertEqual(fixture.sync("confluence")["status"], "complete")
                rejected = self.visit("investigate", "", "Was SDX renamed to P2P?", "")
                self.assertIn("Insufficient evidence", rejected)
                self.assertIn("Myth:", rejected)
                self.assertNotIn("connects SDX", rejected)

    def test_scope_without_global_project(self):
        data = yaml.safe_load(self.file.read_bytes())
        for w in data["workstreams"]:
            w.setdefault("project", data["jira"]["project"])
        del data["jira"]["project"]
        self.settings(**data)
        with patch("core.sources.send", side_effect=AssertionError("menu made a request")):
            self.assertIn("Review today’s priorities", self.visit("", words=""))
            self.assertIn("Which sign-in", self.visit("settings", "signin", ""))
            self.assertIn("Jira scope", self.visit("setup", ""))
        for direct, guided, marker in (
                ("ready --plan -w SDX", ("planning", "SDX"), "Planning scope: SDX"),
                ("today -w SDX", ("day", "SDX", ""), "Actions saved"),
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
                self.assertEqual("Running this pm-tools command for you" in screen, enabled)
                for choices in (("summary",), ("role", "developer", "once"), ("day", "SDX", ""),
                                ("triage", "APS", ""), ("repair", "")):
                    out = self.visit(*choices, words=pin)
                    self.assertNotIn("pm do N", out)
                    self.assertNotIn("pm task", out)
                    if not enabled:
                        self.assertNotIn("pm --config", out)
                        self.assertNotIn("Running this pm-tools command for you", out)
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
                self.assertIn("Actions saved", self.visit("day", "SDX", ""))
            self.assertIn("Sign-in removed", self.visit("Local AI", "4", "y", words="signin"))
            self.assertFalse(store.entries)
        for word, answers in [("today -w SDX", ()), ("task", ("day", "SDX", ""))]:
            self.assertIn("Actions saved", self.visit(*answers, words=word))
        with self.assertRaises(config.MissingCredential):
            self.visit(words="refine -w SDX")
        self.assertIn("Planning scope", self.visit("planning", "SDX"))

    def test_optional_access_matrix_and_repair_cancellation(self):
        import io
        from commands import doctor
        from core import model, sources
        store = Store()
        for state in ("missing", "removed", "locked", "valid"):
            key = {"missing": "\x24{ENV:R2_MISSING_AI}", "removed": config.REMOVED}.get(state, vault.reference())
            ai = dict(name="chat", endpoint="http://127.0.0.1:8090/v1", api_key=key)
            self.settings(model=ai, sharepoint=dict(enabled=True, client_secret="\x24{ENV:R2_MISSING_CLIENT}"),
                          publish=dict(teams=dict(enabled=True, webhook="\x24{ENV:R2_MISSING_WEBHOOK}")))
            before = self.file.read_bytes()
            with self.subTest(state=state), patch.object(vault, "backend", return_value=store), \
                    patch.object(sources, "send", side_effect=AssertionError) as send, \
                    patch.object(model, "ping", return_value=(True, "ok")) as ping:
                if state in ("locked", "valid"):
                    vault.put(self.file, ("model", "api_key"), ai, key, "private-r2")
                with patch.object(store, "get_password", wraps=store.get_password,
                                  side_effect=OSError if state == "locked" else None) as fetch:
                    self.assertIn("No scheduled", self.visit(words="schedule"))
                    self.assertIn("Refresh interval", self.visit("", words="task schedule"))
                    self.assertIn("Jira scope", self.visit("", words="setup --guided"))
                    self.visit("", words="setup --change role")
                    self.visit("", words="setup --change workstream")
                    fetch.assert_not_called()
                    screen = self.visit("timer", "", words="doctor --guided")
                    self.assertIn("Refresh interval", screen)
                    self.assertIn("Teams sign-in unavailable", screen)
                    self.assertIn("SharePoint sign-in unavailable", screen)
                    self.assertNotIn("private-r2", screen)
                    self.assertEqual("Local AI sign-in unavailable" in screen, state != "valid")
                    self.assertNotIn("Reopen pm doctor", self.visit("s", "Local AI", "", words="doctor --guided"))
                    cfg = config.load_config(self.file, services=config.DIAGNOSTICS)
                    with redirect_stdout(io.StringIO()):
                        doctor._check_model(cfg)
                    self.assertEqual(ping.call_count, int(state == "valid"))
                    if state == "valid":
                        self.assertEqual(ping.call_args.args[0]["api_key"], "private-r2")
                    else:
                        with redirect_stdout(io.StringIO()), patch("builtins.input", side_effect=AssertionError), \
                                self.assertRaisesRegex(config.MissingCredential, "Local AI"):
                            pm._main(["refine", "-w", "SDX"])
                    with self.assertRaisesRegex(config.MissingCredential, "Teams"):
                        self.visit(words="report --facts --publish -w SDX")
                send.assert_not_called()
                self.assertEqual(self.file.read_bytes(), before)

    def test_removed_key_allows_settings_saves_and_factual_drafts(self):
        from core import model
        ai = dict(name="chat", endpoint="http://127.0.0.1:8090/v1", api_key=vault.reference())
        self.settings(model=ai, sharepoint=dict(enabled=True, client_secret="\x24{ENV:R2_MISSING_CLIENT}"))
        with patch.object(vault, "backend", return_value=Store()):
            vault.put(self.file, ("model", "api_key"), ai, ai["api_key"], "private-r2")
            self.visit("Local AI", "4", "y", words="signin")
        self.assertIn("Settings saved", self.visit("2", "New", "NEW", "1", "1", "y", "", words="setup --guided"))
        self.assertIn("Settings saved", self.visit("2", "y", words="setup --change role"))
        self.visit(words="preferences --learning off")
        shown = self.visit("q", words="setup --review")
        self.assertIn("Stopped the review", shown)
        self.assertNotIn("Check the saved configuration", shown)
        profile = yaml.safe_load(self.file.read_bytes())
        self.assertEqual(profile["role"], "analyst")
        self.assertEqual(profile["workstreams"][-1]["abbrev"], "NEW")
        self.assertFalse(profile["learn_commands"])
        self.assertEqual(profile["model"]["api_key"], config.REMOVED)
        with patch.object(model, "call_model", side_effect=AssertionError) as chat:
            self.assertIn("SDX", self.visit(words="report --facts -w SDX"))
            self.assertIn("Using facts only", self.visit("SDX", "", words="task overview"))
            chat.assert_not_called()
        profile["workstreams"][0]["sharepoint_query"] = "delivery"
        self.settings(workstreams=profile["workstreams"])
        with self.assertRaisesRegex(config.MissingCredential, "SharePoint"):
            self.visit(words="report --facts -w SDX")

    def test_targeted_jira_reads_exclude_unrelated_sign_ins(self):
        from tests import fake_jira
        from core import sources
        issue = dict(key="APS-123", project="APS", summary="New timeline", updated="2026-01-03")
        for key in (config.REMOVED, "\x24{ENV:R2_MISSING_WIKI}", vault.reference()):
            self.settings(confluence=dict(base_url="https://example.invalid/wiki", email="pm@example.org",
                                          api_token=key), model=dict(api_key=config.REMOVED))
            before = self.file.read_bytes()
            with patch.object(fake_jira._Handler, "backlog", [issue]), \
                    patch.object(vault, "backend", return_value=Store()) as backend, \
                    patch.object(sources, "send", wraps=sources.send) as send:
                screen = self.visit(words="knowledge sync --issue APS-123 --json")
                self.assertIn("APS-123 New timeline", screen)
                self.assertIn("Broader coverage unverified", screen)
                backend.assert_not_called()
                self.assertEqual(len(send.call_args_list), 3)
                site = yaml.safe_load(before)["jira"]["base_url"]
                self.assertTrue(all(c.args[1].startswith(site) for c in send.call_args_list))
                for command in ("knowledge sync --page 123", "knowledge sync --source confluence",
                                "report --facts -w SDX"):
                    with self.assertRaisesRegex(config.MissingCredential, "Confluence"):
                        self.visit(words=command)
                self.assertEqual(send.call_count, 3)
                guided = self.visit("live", "APS-123", "", words="task refresh")
                self.assertIn("APS-123 New timeline", guided)
                self.assertEqual(send.call_count, 6)
                self.assertTrue(all(c.args[1].startswith(site) for c in send.call_args_list))
                self.assertEqual(self.file.read_bytes(), before)

    def test_unavailable_wiki_can_be_disconnected_without_a_probe(self):
        from core import sources
        self.settings(confluence=dict(base_url="https://example.invalid/wiki", email="pm@example.org",
                                      api_token=config.REMOVED, team_page_id="123", space="DOC"))
        with patch.object(sources, "send", side_effect=AssertionError) as send:
            original = self.file.read_bytes()
            with self.assertRaisesRegex(SystemExit, "whole space"):
                self.visit("edit", "Team root", "remove", words="setup --change wiki")
            self.assertEqual(self.file.read_bytes(), original)
            self.settings(workstreams=[dict(name="Delivery", abbrev="DL", components=["Delivery"])])
            shown = self.visit("edit", "Team root", "remove", "y", words="setup --change wiki")
            self.assertIn("Binding saved", shown)
            self.assertIn("Confluence sign-in unavailable", shown)
            self.assertIsNone(yaml.safe_load(self.file.read_bytes())["confluence"]["team_page_id"])
            send.assert_not_called()
