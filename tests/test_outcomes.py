"""Outcome-level regressions for the owner-authorized usability recovery."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
import tempfile
import tarfile
from unittest.mock import patch
from zipfile import ZipFile

import pm
import pm_install as installer
from tests.test_journeys import Journey
from tests.test_onboarding import Terminal


class Software(unittest.TestCase):
    sha = "b" * 40

    def test_brief_and_detailed_updates_review_the_same_commit_and_verify_the_install(self):
        args = SimpleNamespace(main=True, release=False, branch=None, yes=False, code_only=False, dry_run=False)
        version, digest = "0.19.0rc1", "d" * 64
        current = dict(package_version=version, _commit="a" * 40, _digest="c" * 64,
                       package_or_url="pm_tools-0.19.0rc1-py3-none-any.whl")
        after = dict(current, _digest=digest, _commit=self.sha)
        with tempfile.TemporaryDirectory() as tmp:
            wheel = Path(tmp, current["package_or_url"])
            with ZipFile(wheel, "w") as archive:
                archive.writestr("pm_install.py", "")
            for details, installed in [(False, after), (True, after), (False, current)]:
                args.details = details
                owners = [(tmp, current), (tmp, current), (tmp, installed)]
                with patch.object(installer, "ownership", side_effect=owners), \
                        patch.object(installer, "resolve", return_value=("main", self.sha)), \
                        patch.object(installer, "prepare", return_value=(wheel, digest)), \
                        patch.object(installer, "check_wheel", return_value=(wheel, version)) as check, \
                        patch.object(installer, "backend_args", return_value=[]), \
                        patch.object(installer, "free_launcher", return_value=nullcontext()), \
                        patch.object(installer, "verify_launchers") as verify, patch("subprocess.run"), \
                        patch("sys.stdin", Terminal("Y\n")), redirect_stderr(Terminal()), redirect_stdout(Terminal()) as out:
                    if installed == current:
                        with self.assertRaisesRegex(SystemExit, "checksum mismatch"):
                            installer.remote(["pipx"], args, expected=tmp)
                        self.assertNotIn("passed verification", out.getvalue())
                        continue
                    self.assertEqual(installer.remote(["pipx"], args, expected=tmp), "replaced")
                    check.assert_called_once_with(wheel, digest)
                    verify.assert_called_once_with(tmp, version, True)
                shown = out.getvalue()
                self.assertLess(shown.index(self.sha), shown.index("Installing"))
                self.assertIn("older version", shown)
                self.assertEqual(digest in shown, details)
                self.assertEqual(wheel.name in shown, details)
                if not details:
                    self.assertIn("[Enter] Cancel", shown)
                    self.assertIn("passed verification", shown)

    def test_release_without_assets_peels_tag(self):
        with patch.object(installer, "api", side_effect=[
                dict(tag_name="v0.18.0", draft=False, prerelease=False, assets=[]),
                dict(ref="refs/tags/v0.18.0", object=dict(type="tag", sha="a"*40)),
                dict(tag="v0.18.0", object=dict(type="commit", sha=self.sha))]) as api:
            self.assertEqual(installer.resolve(), ("v0.18.0", self.sha))
            self.assertEqual(api.call_args_list[0].args, ("/releases/latest",))

    def test_named_branch_is_one_encoded_component(self):
        with patch.object(installer, "api", return_value=dict(name="fix/name", commit=dict(sha=self.sha))) as api:
            self.assertEqual(installer.resolve("fix/name")[1], self.sha)
            api.assert_called_once_with("/branches/fix%2Fname")
            for invalid in ("../name", "-x", "a?x", "x;cmd", "https://other", "x//y", "x%2Fy"):
                with self.assertRaises(SystemExit):
                    installer.resolve(invalid)
            api.assert_called_once()

    def test_failed_download_and_missing_branch_stop(self):
        from urllib.error import HTTPError
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = [OSError(), HTTPError("", 404, "", {}, None)]
            for message in ("Cannot reach", "unavailable"):
                with self.assertRaisesRegex(SystemExit, message):
                    installer.resolve("missing")

    def test_guided_update_and_approval(self):
        current = dict(package_version="0.18.0")
        args = SimpleNamespace(main=False, release=False, branch=None, yes=False, code_only=True, dry_run=False)
        with patch.object(installer, "ownership", return_value=(None, current)), \
                patch.object(installer, "backend_args"), patch.object(installer, "resolve", return_value=("main", self.sha)) as resolve, \
                patch.object(installer, "prepare", return_value=("wheel", "digest")) as prepare, \
                patch.object(installer, "install") as install, patch("sys.stdin.isatty", return_value=True), \
                patch("sys.stdout.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), \
                patch("builtins.input", side_effect=["", "1", "n", "2", "y", "3", "fix/name"]):
            def update():
                return installer.remote(["pipx"], args, expected="owner")
            for _ in range(2):
                with self.assertRaisesRegex(SystemExit, "Cancelled"):
                    update()
                prepare.assert_not_called()
            self.assertEqual(update(), "replaced")
            prepare.assert_called_once_with(["pipx"], self.sha, None)
            install.assert_called_once_with(["pipx"], "wheel", "digest", replace=True,
                                            expected="owner", reviewed=current)
            current["_commit"] = self.sha
            with patch.object(installer, "verify_launchers") as verify:
                self.assertEqual(update(), "current")
                verify.assert_called_once()
            resolve.assert_called_with("fix/name")
            install.assert_called_once()
            with patch("sys.stdin.isatty", return_value=False), self.assertRaisesRegex(SystemExit, "Choose"):
                update()

    def test_archive_must_match_commit_and_stay_inside_build_folder(self):
        for comment, path in [("0" * 40, "pm.py"), (self.sha, "../outside"), (self.sha, "C:/outside")]:
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode="w:gz", pax_headers={"comment": comment}) as stream:
                stream.addfile(tarfile.TarInfo("pm-tools-" + self.sha + "/" + path))
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit):
                installer.unpack(archive.getvalue(), Path(tmp, "build"), self.sha)

    def test_installer_and_update_share_target_contract(self):
        for target in (["--main", "--code-only"], ["--branch", "fix/name"], ["--release", "--dry-run"]):
            with patch("commands.update.upgrade_code", return_value="preview") as call:
                pm._main(["update", *target])
                self.assertTrue(getattr(call.call_args.kwargs["args"], target[0][2:]))


class Outcomes(Journey):
    def test_developer_opens_assigned_work_from_today(self):
        self.settings(perspective="developer")
        self.issues["APS-10"].update(assignee="Test PM")
        self.assertIn("APS-10", self.visit("1", "SDX", "", words="today --guided"))

    def test_private_follow_up_from_today(self):
        with patch.dict(os.environ, COLUMNS="48", NO_COLOR="1"):
            self.visit("more", "/commitment or", "1", "Call Juniper", words="today --guided")
            self.visit("Other thought", words="task note")
        first, second = json.loads(Path("inbox.json").read_text())["notes"]
        self.assertTrue(first["follow_up"])
        self.assertFalse(second.get("follow_up"))
        self.assertIn("Call Juniper", self.visit("saved", "follow", "1", ""))
        self.visit("Call again", words="task commitment --due 2027-01-15")
        self.assertEqual(json.loads(Path("inbox.json").read_text())["notes"][-1]["due"], "2027-01-15")

    def test_repair_before_scoped_direct_read(self):
        self.file.write_bytes(self.file.read_bytes().replace(b'"token"', b'"$' + b'{ENV:MISSING_UR}"', 1))
        with patch.dict(os.environ, FIXED_UR="private-credential"), \
                patch("commands.credentials._verified_target", return_value="loopback Jira"):
            with patch("commands.credentials.run") as repair:
                for words in ("today --json", "today --plain", "do 1", "triage --apply 1"):
                    with self.assertRaises(SystemExit):
                        self.visit(words=words)
                repair.assert_not_called()
            result = self.visit("2", "FIXED_UR", "y", "y", words="ready --plan -w SDX")
        self.assertIn("Continuing the selected read", result)
        self.assertIn("Planning scope: SDX", result)
        self.assertNotIn("private-credential", result)

    def test_browser_link_cannot_be_saved_as_a_synced_folder(self):
        original = self.file.read_bytes()
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output), \
                patch("builtins.input", return_value="https://example.sharepoint.com/sites/Team"), \
                self.assertRaises(SystemExit):
            pm._main(["knowledge", "add-folder"])
        self.assertIn("browser link", output.getvalue())
        self.assertEqual(self.file.read_bytes(), original)

    def test_folder_verification_in_same_visit(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name, "Juniper")
        folder.mkdir()
        (folder / "risk.txt").write_text("routing risk")
        result = self.visit(str(folder), "", "", "y", "y", words="knowledge add-folder")
        self.assertIn("local copies", result)
        self.assertIn("SharePoint or OneDrive", result)
        self.assertIn("Include subfolders", result)
        self.assertIn("Original documents stay unchanged", result)
        self.assertLess(result.index("File types"), result.index("Allow local search"))
        self.assertIn("[routing] risk", self.visit(words="knowledge search routing"))

    def test_authorized_choice_and_automatic_saves(self):
        self.settings(knowledge={"allow_embeddings": True})
        from core import answers
        with patch.object(answers, "ask", wraps=answers.ask) as ask:
            out = self.visit("routing approval", "y", words="task investigate -w SDX")
            self.assertIn("Saved privately", out)
            self.assertEqual(ask.call_args.kwargs["retrieval"], "auto")
            self.visit("routing approval", "", words="task investigate -w SDX --lexical")
            self.assertEqual(ask.call_args.kwargs["retrieval"], "lexical")
        self.assertIn("routing approval", self.visit("saved", "investigations", "1", "1"))
        self.visit("meeting", "1", "Design", "", "pm", "", "y")
        self.assertIn("Rechecking current sources", self.visit("saved", "investigations", "Design", "1"))

    def test_current_paths_without_stale_or_edited_output(self):
        def result(*words):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                pm._main([*words, "--result-json", "--out", "plans here"])
            return json.loads(out.getvalue())

        old = {}
        for scope, who in [("SDX", "pm"), ("SDX", "pm"), ("APS", "pm"), ("SDX", "leadership")]:
            plan = result("ready", "--plan", "-w", scope)
            report = result("report", "--json", "--facts", "-w", scope, "--audience", who)
            self.assertEqual(report["audience"], who)
            self.assertEqual(plan["scope"], [scope])
            self.assertEqual(report["scope"], [scope])
            self.assertEqual(Path(report["markdown"]).with_suffix(".json"), Path(report["json"]))
            self.assertTrue(json.loads(Path(report["json"]).read_text(encoding="utf8")))
            for path in map(Path, [plan["markdown"], report["markdown"], report["json"]]):
                self.assertNotIn(path, old)
                self.assertEqual(path.parent, Path("plans here").absolute())
                if not old:
                    path.write_text("my edits")
                old[path] = path.read_bytes()
        self.assertEqual(old, {p: p.read_bytes() for p in old})
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            pm._main(["ready", "--plan", "--result-json", "--fail-under", "101"])
        self.assertEqual(out.getvalue(), "")
