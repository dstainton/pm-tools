"""Only synthetic sign-ins. No service or model may run during cancellation."""
from contextlib import redirect_stdout, redirect_stderr
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import requests

import pm
from core import config
from tests.test_onboarding import Terminal


def failure(code, expired=False):
    response = requests.Response()
    response.status_code = code
    if expired:
        response.headers["WWW-Authenticate"] = 'Bearer error_description="token expired"'
    return requests.HTTPError("secret-response-body", response=response)


class SignInFixture(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name).resolve() / "profile.yaml"
        self.note = Path(folder.name, "inbox.json")
        self.note.write_bytes(b"private-note")
        self.output = Terminal()

        def use(context):
            active = context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)
            return active

        use(redirect_stdout(self.output))
        use(redirect_stderr(self.output))
        use(patch.dict(os.environ, HOME=folder.name, USERPROFILE=folder.name,
                       PM_CONFIG=str(self.path), NEW_KEY="secret-accepted"))
        os.environ.pop("OLD_KEY", None)
        use(patch("commands.setup._tty", return_value=True))
        self.login = use(patch("core.sources.fetch_myself", return_value={"accountId": "a"}))
        self.project = use(patch("core.sources.fetch_project", return_value={"key": "APP"}))
        self.transport = use(patch("core.sources.send", side_effect=AssertionError("unexpected read")))
        self.profile()

    def profile(self, token="${ENV:OLD_KEY}", extra=""):
        self.path.write_bytes((
            "# Keep scope and comments\njira:\n  base_url: https://example.atlassian.net\n"
            "  project: APP\n  email: pm@example.org\n  api_token: '" + token + "'  # original\n"
            "workstreams: []\ncustom: {enabled: false, example: 17}\n" + extra
        ).replace("\n", "\r\n").encode())
        self.before = self.path.read_bytes()

    def session(self, *answers, command="doctor --guided"):
        with patch("commands.setup._ask", side_effect=answers) as ask:
            pm._main(command.split())
        self.assertEqual(len(answers), ask.call_count)
        return self.output.getvalue()

    def tearDown(self):
        self.transport.assert_not_called()
        self.assertEqual(self.note.read_bytes(), b"private-note")
        for secret in ("secret-accepted", "secret-saved", "secret-response-body", "secret-rejected"):
            self.assertNotIn(secret, self.output.getvalue())
        for file in self.path.parent.rglob("*"):
            if file.is_file():
                self.assertNotIn(b"secret-accepted", file.read_bytes())
                self.assertNotIn(b"secret-rejected", file.read_bytes())


class SignIn(SignInFixture):
    def test_missing_and_empty_at_all_entry_points(self):
        for command in ("doctor --guided", "setup --guided", "today"):
            for value in (None, "", " "):
                self.profile()
                if value is None:
                    os.environ.pop("OLD_KEY", None)
                else:
                    os.environ["OLD_KEY"] = value
                with self.assertRaises(config.MissingCredential):
                    config.load_config(self.path)
                shown = self.session("2", "NEW_KEY", "y", "y", command=command)
                self.assertIn("Jira sign-in uses the environment variable OLD_KEY", shown)
                self.assertIn("Preview for Jira", shown)
                self.assertEqual(self.path.read_bytes(), self.before.replace(
                    b"'\x24{ENV:OLD_KEY}'", b'"\x24{ENV:NEW_KEY}"'))
                self.assertEqual(config.load_config(self.path)["jira"]["api_token"], "secret-accepted")

    def test_overview_does_not_start_recovery(self):
        self.assertIn("doctor --guided", self.session(command="overview"))
        self.assertIn("What would you like", self.session("", command="today --guided"))
        self.login.assert_not_called()

    def test_external_restore_retries_in_place(self):
        def restore(_):
            os.environ["OLD_KEY"] = "secret-accepted"
            return "1"

        answers = iter([restore, "y", ""])
        def reply(prompt):
            response = next(answers)
            return response(prompt) if callable(response) else response

        with patch("commands.setup._ask", side_effect=reply):
            pm._main(["doctor", "--guided"])
        self.assertEqual(self.path.read_bytes(), self.before)
        self.login.assert_called_once()

    def test_failed_saved_token_replaced_after_explicit_approval(self):
        self.profile("secret-saved")
        self.login.side_effect = [failure(401, True), {"accountId": "a"}]
        shown = self.session("s", "1", "1", "y", "2", "NEW_KEY", "y", "y", command="setup --guided")
        self.assertIn("expired token", shown)
        self.assertIn("private settings file", shown)
        self.assertNotIn(b"secret-saved", self.path.read_bytes())
        self.assertIn(b"NEW_KEY", self.path.read_bytes())

    def test_rejected_forbidden_and_unavailable_leave_original_untouched(self):
        self.profile("secret-saved")
        for error, message in [(failure(401), "Sign-in failed"), (failure(403), "Access denied"),
                               (failure(503), "temporarily unavailable"),
                               (requests.ConnectionError("secret-response-body"), "VPN")]:
            self.login.side_effect = error
            shown = self.session("s", "1", "2", "NEW_KEY", "y", "", command="doctor --guided")
            self.assertIn(message, shown)
            self.assertEqual(self.before, self.path.read_bytes())
        self.project.assert_not_called()

    def test_retry_after_timeout_needs_no_new_secret(self):
        self.profile("secret-saved")
        self.login.side_effect = [requests.ConnectTimeout(), {"accountId": "a"}]
        self.session("s", "1", "1", "y", "1", "y")
        self.assertEqual(self.login.call_count, 2)
        self.assertEqual(self.before, self.path.read_bytes())

    def test_cancel_before_sending_and_before_saving(self):
        with self.assertRaisesRegex(SystemExit, "unverified"):
            self.session("2", "NEW_KEY", "n")
        self.login.assert_not_called()
        with self.assertRaisesRegex(SystemExit, "unverified"):
            self.session("2", "NEW_KEY", "y", "")
        self.login.assert_called_once()
        self.assertEqual(self.before, self.path.read_bytes())

    def test_do_not_route_other_operations_through_recovery(self):
        with patch("commands.credentials.private", return_value=False), self.assertRaises(config.MissingCredential):
            self.session(command="assess")
        with self.assertRaisesRegex(SystemExit, "Access remains unverified"):
            self.session("", command="assess")
        for command in ("doctor", "today --json", "knowledge status", "setup --guided --yes"):
            with self.assertRaises(config.MissingCredential):
                self.session(command=command)
        self.login.assert_not_called()
        self.assertEqual(self.before, self.path.read_bytes())

    def test_optional_model_and_separate_confluence(self):
        self.profile("secret-saved", "model: {endpoint: 'http://127.0.0.1:11434/v1', name: local, "
                     "api_key: '${ENV:OLD_KEY}'}\n")
        with patch("core.sources.fetch_model_ids", side_effect=[failure(401), ["local"]]) as models:
            self.session("2", "NEW_KEY", "y", "y")
            models.assert_called_with("http://127.0.0.1:11434/v1", "secret-accepted", direct=True)
        self.assertIn(b"secret-saved", self.path.read_bytes())
        self.profile("secret-saved", "confluence:\n  base_url: https://docs.atlassian.net/wiki\n"
                     "  email: wiki@example.org\n  api_token: '${ENV:OLD_KEY}'\n")
        with patch("core.sources.fetch_confluence_myself", return_value={"accountId": "wiki"}) as check:
            self.session("2", "NEW_KEY", "y", "y")
            self.assertEqual(check.call_args.args[0]["email"], "wiki@example.org")
            self.assertEqual(check.call_args.args[0]["api_token"], "secret-accepted")
        self.login.assert_not_called()
        self.assertIn(b"secret-saved", self.path.read_bytes())

    def test_local_verification_bypasses_proxies_and_requires_authentication(self):
        self.profile("secret-saved", "model: {endpoint: 'http://127.0.0.1:11434/v1', name: local, "
                     "api_key: '${ENV:OLD_KEY}'}\n")
        accepted = requests.Response()
        accepted.status_code = 200
        accepted._content = b'{"data":[{"id":"local"}]}'
        with patch.dict(os.environ, HTTP_PROXY="http://fixture.invalid:8999", NO_PROXY=""), \
                patch("requests.adapters.HTTPAdapter.send", side_effect=[failure(401), accepted]) as send:
            self.session("2", "NEW_KEY", "y", "y")
        anonymous, signed = send.call_args_list
        self.assertFalse(anonymous.args[0].headers.get("Authorization"))
        self.assertTrue(signed.args[0].headers.get("Authorization"))
        self.assertFalse(signed.kwargs["proxies"])
        self.assertEqual(signed.args[0].url, "http://127.0.0.1:11434/v1/models")

    def test_public_model_list_cannot_verify_a_replacement(self):
        self.profile("secret-saved", "model: {endpoint: 'http://127.0.0.1:11434/v1', name: local, "
                     "api_key: '${ENV:OLD_KEY}'}\n")
        with patch("core.sources.fetch_model_ids", return_value=["local"]) as models, \
                self.assertRaisesRegex(SystemExit, "cannot verify"):
            self.session("2", "NEW_KEY", "y")
        models.assert_called_once_with("http://127.0.0.1:11434/v1", direct=True)
        self.assertEqual(self.before, self.path.read_bytes())

    def test_shared_reference_needs_two_independent_checks(self):
        self.profile(extra="confluence:\n  base_url: https://example.atlassian.net/wiki\n"
                           "  email: pm@example.org\n  api_token: '${ENV:OLD_KEY}'\n")
        with patch("core.sources.fetch_confluence_myself", return_value={"accountId": "wiki"}) as wiki:
            self.session("2", "NEW_KEY", "y", "y", "2", "NEW_KEY", "y", "y")
        self.login.assert_called_once()
        wiki.assert_called_once()
        self.assertEqual(self.path.read_bytes().count(b"NEW_KEY"), 2)

    def test_changed_settings_and_ambiguous_identity_stop(self):
        def reply(prompt):
            if "Save only" in prompt:
                self.path.write_bytes(self.before + b"# concurrent\n")
            if "Enter a number" in prompt:
                return "2"
            return "NEW_KEY" if "Variable name" in prompt else "y"
        with patch("commands.setup._ask", side_effect=reply), self.assertRaisesRegex(SystemExit, "changed"):
            pm._main(["setup", "--guided"])
        self.assertEqual(self.path.read_bytes(), self.before + b"# concurrent\n")
        self.profile()
        self.login.return_value = {"accountId": "b", "emailAddress": "other@example.org"}
        with self.assertRaisesRegex(SystemExit, "different account"):
            self.session("2", "NEW_KEY", "y")
        self.assertEqual(self.path.read_bytes(), self.before)

    def test_untrusted_site_and_malformed_state_do_not_send(self):
        for raw in (self.before.replace(b"example.atlassian.net", b"example.invalid"),
                    self.before.replace(b"  project:", b"  api_token: duplicate\n  project:"),
                    self.before + b"membership: {by: invalid}\n"):
            self.path.write_bytes(raw)
            with self.assertRaises(SystemExit):
                self.session("2", "NEW_KEY", "y")
            self.assertEqual(self.path.read_bytes(), raw)
        self.login.assert_not_called()
