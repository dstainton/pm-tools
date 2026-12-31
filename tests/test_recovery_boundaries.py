"""Follow update, installation and private daily work to the end of the command."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pm
import pm_install
from core import config, config_template, migrations
from tests.test_journeys import Journey
from tests.test_onboarding import Terminal


class Installation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / ".pm-tools/config.yaml"
        self.env = self.root / "environment.yaml"
        self.custom = self.root / "explicit profile.yaml"
        self.home.parent.mkdir()
        for n, path in enumerate((self.home, self.env, self.custom)):
            path.write_text(f"config_version: 7\ncustom: {n}\nworkstreams: []\njira:\n"
                            "  base_url: https://example.atlassian.net\n  project: APP\n"
                            "  email: pm@example.org\n  api_token: synthetic\n")
        self.before = self.snapshot()
        for context in (patch.dict(os.environ, HOME=temp.name, USERPROFILE=temp.name, PM_CONFIG=str(self.env)),
                        redirect_stdout(Terminal()), redirect_stderr(Terminal())):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def snapshot(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_guided_profile_summary_and_details_make_the_same_changes(self):
        os.environ.pop("PM_CONFIG")
        original = ("config_version: 7\n"
                    "jira:\n  base_url: https://example.atlassian.net\n  project: APP\n"
                    "  email: pm@example.org\n  api_token: private-fixture\n"
                    "  story_points_field: ''\n  start_date_field: ''\n"
                    "learn_commands: true\nproducts:\n  - name: Billing\n    abbrev: BIL\n"
                    "  - name: Shipping\n    abbrev: SHI\nworkstreams:\n")
        inbox = self.home.with_name("inbox.json")
        inbox.write_bytes(b'{"notes":[{"text":"private-note"}]}')
        template = Path(migrations.bundled_template_path()).read_text(encoding="utf8")
        config_template.write_record(str(self.home), config_template.full_record(template))
        results = []
        for flags in ([], ["--details"]):
            self.home.write_text(original)
            with redirect_stdout(Terminal()) as out, patch.dict(os.environ, COLUMNS="60", NO_COLOR="1"):
                pm._main(["update", "--config-only", *flags])
            shown = " ".join(out.getvalue().split())
            results.append(self.home.read_bytes())
            self.assertIn(b"private-fixture", results[-1])
            self.assertEqual(inbox.read_bytes(), b'{"notes":[{"text":"private-note"}]}')
            self.assertNotIn("private-", shown)
            self.assertIn("SETTINGS UPDATED", shown)
            self.assertIn("Kept your existing values", shown)
            self.assertIn("2 products and 0 workstreams", shown)
            self.assertIn("Local AI is off", shown)
            self.assertIn("Local search is optional", shown)
            self.assertIn("Add a workstream for Today", shown)
            self.assertIn("pm setup --guided", shown)
            self.assertNotIn("doctor", shown.lower())
            self.assertNotIn("was missing", shown)
            if flags:
                self.assertIn("jira.fields", shown)
                self.assertIn("see the same queues.", shown)
            else:
                self.assertIn("Added defaults for", shown)
                self.assertNotIn("jira.fields", shown)
                self.assertLess(len(out.getvalue().splitlines()), 22)
        self.assertEqual(*results)
        pm._main(["update", "--config-only"])
        self.assertIn("SETTINGS UNCHANGED", sys.stdout.getvalue())
        self.assertEqual(self.home.read_bytes(), results[0])

    def test_configured_workstream_returns_to_the_menu_without_repeating_setup(self):
        os.environ.pop("PM_CONFIG")
        self.home.write_text(self.home.read_text().replace(
            "workstreams: []", "workstreams:\n  - name: Billing\n    abbrev: BIL\n    components: [Billing]"
        ) + "model:\n  endpoint: http://127.0.0.1:1234/v1/chat/completions\n")
        with patch("core.health.inspect", return_value={"jira": {"status": "complete"}}):
            pm._main(["update", "--config-only"])
        shown = sys.stdout.getvalue()
        self.assertIn("1 workstream.", shown)
        self.assertNotIn("Local AI is off", shown)
        self.assertNotIn("setup --guided", shown)
        self.assertNotIn("doctor --guided", shown)
        self.assertIn("Open the task menu", shown)

    def test_optional_index_does_not_hide_a_failure_in_another_source(self):
        # Expand a Windows 8.3 temporary directory before testing copyable commands.
        profile = self.custom.resolve()
        coverage = {"jira": {"status": "not collected"},
                    "confluence": {"status": "stale", "stage": "inventory", "cause": "connection"}}
        with patch("core.health.inspect", return_value=coverage):
            pm._main(["--config", str(profile), "update", "--config-only"])
        shown = sys.stdout.getvalue()
        self.assertIn("confluence stale", shown)
        self.assertIn("Evidence withheld", shown)
        self.assertNotIn("no local search index", shown)
        self.assertIn(f"pm --config '{profile}' doctor --guided", shown)
        self.assertIn(f"pm --config '{profile}' setup --review", shown)
        self.assertIn("ignores 1 saved setting", shown)
        self.assertEqual(self.env.read_bytes(), self.before[self.env])

    def test_short_windows_path_keeps_guidance_without_an_unsafe_command(self):
        profile = self.root / "RUNNER~1" / self.custom.name
        profile.parent.mkdir()
        profile.write_bytes(self.custom.read_bytes())
        with patch("core.health.inspect", return_value={"jira": {"status": "stale"}}):
            pm._main(["--config", str(profile), "update", "--config-only"])
        shown = " ".join(sys.stdout.getvalue().split())
        self.assertIn("Open guided Doctor", shown)
        self.assertIn("Use the original folder, profile, and selection.", shown)
        self.assertNotIn("doctor --guided", shown)
        self.assertNotIn("setup --review", shown)
        self.assertEqual(self.env.read_bytes(), self.before[self.env])

    def test_details_reach_new_code_without_requiring_a_new_flag_after_rollback(self):
        def settings_child(command, *, env, check):
            self.assertEqual(command[1:], ["update", "--config-only", "--config", str(self.custom)])
            with patch.dict(os.environ, env):
                pm._main(command[1:])
            return subprocess.CompletedProcess(command, 0)

        with patch("commands.update.upgrade_code", return_value="replaced"), \
                patch("subprocess.run", side_effect=settings_child), self.assertRaises(SystemExit) as result:
            pm._main(["--config", str(self.custom), "update", "--main", "--details"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn("SETTING DETAILS", sys.stdout.getvalue())
        self.assertNotIn("synthetic", sys.stdout.getvalue())
        self.assertEqual(self.home.read_bytes(), self.before[self.home])
        self.assertEqual(self.env.read_bytes(), self.before[self.env])

    def test_reminder_date_and_command_preference_survive_the_update(self):
        from core.health import Incident
        self.env.write_text(self.env.read_text() + "learn_commands: false\n")
        reminder = Incident("verification", "jira", "Verification paused.", "sync jira", 1,
                            until="2099-01-01")
        with patch("core.health.concerns", return_value=[reminder]):
            pm._main(["update", "--config-only"])
        shown = sys.stdout.getvalue()
        self.assertIn("2099-01-01", shown)
        self.assertIn("Add a workstream", shown)
        self.assertNotIn("pm --config", shown)
        self.assertNotIn("--details", shown)
        self.assertNotIn("Doctor", shown)

    def test_current_target_never_runs_migrations(self):
        from core.migrations import bundled_template_path
        # The simulated pipx prefix must include the installed template too.
        # A checkout also has a source copy, which can hide a missing fixture.
        template = self.root / "share" / "pm-tools" / "config.yaml"
        template.parent.mkdir(parents=True)
        template.write_bytes(Path(bundled_template_path()).read_bytes())
        (self.root / "pipx_metadata.json").write_text("{}")
        before = self.snapshot()
        current = dict(package_version="0.19.0rc1", _commit="b"*40)
        with patch("sys.prefix", str(self.root)), patch("sys.stdin", Terminal()), \
                patch("importlib.metadata.distribution") as dist, patch("pm_install.backend_args"), \
                patch("pm_install.ownership", return_value=(self.root, current)), \
                patch("pm_install.verify_launchers"), patch("pm_install.install") as install, \
                patch("pm_install.resolve", return_value=("main", current["_commit"])), \
                patch("subprocess.run") as restart, patch("builtins.input", side_effect=["2", ""]) as ask:
            dist.return_value.read_text.return_value = "{}"
            for flags in ([], ["--main"], ["--release", "--dry-run"],
                          ["--branch", "fix/review", "--yes"], ["--main", "--code-only"]):
                pm._main(["update", *flags])
            with self.assertRaisesRegex(SystemExit, "Cancelled"):
                pm._main(["update"])
            self.assertEqual(ask.call_count, 2)
            install.assert_not_called()
            restart.assert_not_called()
            self.assertNotIn("newly installed", sys.stdout.getvalue())
            self.assertEqual(before, self.snapshot())
        pm._main(["update", "--config-only"])
        self.assertNotEqual(self.env.read_bytes(), before[self.env])
        self.assertEqual(self.home.read_bytes(), before[self.home])

    def install(self, *args):
        with patch("sys.argv", ["pm_install.py", "--main", "--replace", "--yes", "--session-only", *args]), \
                patch("pm_install.location", return_value=self.root), patch("shutil.which", return_value=None):
            pm_install.main()

    def test_empty_or_missing_never_falls_back_or_bootstraps(self):
        for value, flags in [("", []), ("", ["--config", ""]), (str(self.env), ["--config", ""]),
                             (str(self.env), ["--config", str(self.root)]), (str(self.env), ["--config", "missing"])]:
            with self.subTest(value=value, flags=flags), patch.dict(os.environ, PM_CONFIG=value), \
                    patch("pm_install.remote") as remote, patch("subprocess.call") as call:
                with self.assertRaises(SystemExit):
                    self.install(*flags)
                remote.assert_not_called()
                call.assert_not_called()
                self.assertEqual(self.before, self.snapshot())

    def test_documented_installation_routes(self):
        import shlex
        guide = (Path(__file__).resolve().parents[1] / "INSTALL.md").read_text(encoding="utf8")
        for target in ("release", "main", "branch main"):
            for existing in (False, True):
                for preview in (False, True):
                    shell = "python3 pm_install.py --" + target
                    powershell = ".\\install.ps1 -" + target.split()[0].title() + target[len(target.split()[0]):]
                    if existing:
                        shell += " --replace"
                        powershell += " -Replace"
                        if target == "release":
                            shell += " --code-only"
                            powershell += " -CodeOnly"
                    if preview:
                        shell += " --dry-run"
                        powershell += " -Preview"
                    for command in (shell, powershell):
                        self.assertIn("\x60" + command + "\x60", guide)
                    name = None if target == "release" else target.split()[-1]
                    current = {"package_version": "0.18.0"} if existing else {}
                    with patch("sys.argv", shlex.split(shell)[1:]), patch("sys.stdin", Terminal()), \
                            patch("pm_install.backend_args"), patch("pm_install.ownership", return_value=(self.root, current)), \
                            patch("pm_install.resolve", return_value=(name or "v0.18.0", "a"*40)) as resolve, \
                            patch("pm_install.prepare", return_value=(self.root / "wheel", "digest")), \
                            patch("pm_install.install") as install, patch("pm_install.location", return_value=self.root), \
                            patch("subprocess.call", return_value=0), patch("shutil.which", return_value="pipx"), \
                            patch("builtins.input", return_value="y") as approve:
                        pm_install.main()
                        resolve.assert_called_once_with(name)
                        self.assertEqual(approve.called, not preview)
                        self.assertEqual(install.called, not preview)
                        if not preview:
                            self.assertEqual(install.call_args.kwargs["replace"], existing)
        self.assertEqual(self.before, self.snapshot())

    def test_migration_uses_exact_file_and_recovers_with_same_profile(self):
        original = subprocess.call

        def migrate(command, **kwargs):
            if command[-1] == "--version":
                return 0
            return original([sys.executable, pm.__file__, *command[1:]], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=60)

        with patch("pm_install.remote", return_value="replaced"), patch("subprocess.call", side_effect=migrate):
            for path, flags in [(self.custom, ["--config", str(self.custom)]), (self.env, []), (self.home, [])]:
                if path == self.home:
                    os.environ.pop("PM_CONFIG")
                before = self.snapshot()
                self.install(*flags)
                for other in self.before:
                    self.assertEqual(other.read_bytes() != before[other], other == path)
        # Exercise the Python module route on every OS. Only migration fails.
        with patch("pm_install.remote", return_value="replaced"), \
                patch("subprocess.call", side_effect=[0, 1]) as call:
            with self.assertRaises(SystemExit) as failed:
                self.install("--config", str(self.custom))
            self.assertEqual(call.call_args_list[0].args[0][-2:], ["pipx", "--version"])
            self.assertEqual(call.call_args.args[0][1:], ["update", "--config-only", "--config", str(self.custom)])
            self.assertIn("explicit profile.yaml", str(failed.exception))

    def test_restart_failure_keeps_environment_profile(self):
        with patch("commands.update.upgrade_code", return_value="replaced"), \
                patch("subprocess.run", side_effect=OSError()) as restart, self.assertRaises(SystemExit) as failed:
            pm._main(["update", "--main", "--yes"])
        self.assertEqual(restart.call_args.args[0][-2:], ["--config", str(self.env)])
        self.assertIn(self.env.name, str(failed.exception))
        self.assertEqual(self.before, self.snapshot())

    def test_session_only_skips_ensurepath(self):
        with patch("pm_install.remote", return_value="replaced") as remote, \
                patch("sys.argv", ["pm_install.py", "--main", "--yes", "--session-only"]), \
                patch("shutil.which", return_value=None), patch("subprocess.call", return_value=0), \
                patch("subprocess.run") as run:
            pm_install.main()
            remote.assert_called_once()
            run.assert_not_called()
            sys.argv.pop()
            pm_install.main()
            self.assertEqual(run.call_args.args[0][-1], "ensurepath")


class PrivateWork(Journey):
    def test_each_redirect_blocks_repair(self):
        original = self.file.read_bytes().replace(b'"token"', b'"${ENV:NO_R1_KEY}"', 1)
        self.file.write_bytes(original)
        for stream in ("stdin", "stdout", "stderr"):
            with self.subTest(stream=stream), redirect_stdout(Terminal()), redirect_stderr(Terminal()), \
                    patch("sys." + stream, StringIO()), patch("commands.setup._tty", side_effect=lambda stream=None: (stream or sys.stdin).isatty()), \
                    patch("builtins.input", side_effect=AssertionError("Unexpected credential prompt")), \
                    self.assertRaises(config.MissingCredential):
                pm._main(["ready", "--plan", "-w", "SDX"])
            self.assertEqual(self.file.read_bytes(), original)

    def test_distinguish_and_reopen_or_forget(self):
        from core import answers, private_context
        for ws in ("SDX", "APS", "SDX"):
            self.visit("routing approval", "y", words="task investigate -w " + ws)
            self.visit("Routing review", "", "y", words="task meeting --period comparison --audience pm -w " + ws)
        cfg = config.load_config(self.file)
        rows = private_context.catalogue(cfg)
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({label for label, _, _ in rows}), 6)
        for kind in ("question", "meeting"):
            index, = [n for n, (label, _, k) in enumerate(rows, 1) if k == kind and "APS" in label]
            label, name, _ = rows[index-1]
            with patch.object(answers, "ask", wraps=answers.ask) as ask:
                result = self.visit("saved", "investigations", str(index), "1")
                self.assertGreaterEqual(" ".join(result.split()).count(" ".join(label.split())), 2)
                self.assertNotIn(name, result)
                if kind == "question":
                    self.assertEqual(ask.call_args.kwargs["workstream"], "APS")
                else:
                    self.assertIn("Rechecking current sources", result)
            result = self.visit("saved", "investigations", str(index), "2", "y")
            self.assertGreaterEqual(" ".join(result.split()).count(" ".join(label.split())), 2)
            rows.pop(index-1)
            self.assertEqual(private_context.catalogue(cfg), rows)

    def test_complete_report_with_and_without_local_knowledge(self):
        self.check_report_coverage(limited=False)

    def test_undated_history_with_and_without_local_knowledge(self):
        self.issues["APS-10"]["changelog"][0]["created"] = "unknown"
        self.check_report_coverage(limited=True)

    def check_report_coverage(self, limited):
        from core import health, knowledge
        marker = "PRIVATE-TITLE-9401"
        for row in self.issues.values():
            row["summary"] = marker
        cfg = config.load_config(self.file)
        sources = health.inspect(cfg)
        self.assertEqual({v["status"] for v in sources.values()}, {"not collected"})
        for collected in (False, True):
            with self.subTest(collected=collected):
                if collected:
                    # Seed completed scan status without collecting any evidence.
                    with knowledge.connect(cfg) as db, db:
                        for source in sources:
                            state = dict(status="complete", started=knowledge.now(), finished=knowledge.now())
                            knowledge._save(db, source, knowledge.boundary(cfg, source), state)
                proc = subprocess.run(
                    [sys.executable, pm.__file__, "report", "--facts", "--json", "--result-json", "-w", "SDX"],
                    capture_output=True, text=True, encoding="utf8", timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                result = json.loads(proc.stdout)
                self.assertEqual(set(result), {"markdown", "json", "audience", "scope", "limited"})
                self.assertEqual(result["scope"], ["SDX"])
                self.assertEqual(result["audience"], "pm")
                self.assertIs(result["limited"], limited)
                md, paired = Path(result["markdown"]), Path(result["json"])
                self.assertTrue(md.is_absolute())
                self.assertEqual(paired, md.with_suffix(".json"))
                markdown = md.read_text(encoding="utf8")
                raw = paired.read_text(encoding="utf8")
                self.assertEqual("Source coverage incomplete." in markdown, limited)
                if limited:
                    self.assertLess(markdown.index("Source coverage incomplete."), markdown.index(marker))
                self.assertEqual("Source coverage incomplete." in json.loads(raw).get("warnings", []), limited)
                for document in (markdown, raw):
                    self.assertIn(marker, document)
                    self.assertNotIn("local knowledge", document.lower())
                for private in (marker, "APS-10", "/browse/", "undated Jira history"):
                    self.assertNotIn(private, proc.stdout + proc.stderr)
                messages = ["Preparing local files. Check coverage before use."]
                if limited:
                    messages.append("Report source coverage is incomplete. "
                                    "Check the original sources before using the files.")
                if not collected:
                    messages.append("Optional local knowledge may be incomplete. "
                                    "Check original sources if a local search finds nothing.")
                    self.assertEqual(health.inspect(cfg), sources)
                self.assertEqual(proc.stderr.splitlines(), messages)

    def test_only_paths_and_safe_status_leave_result_mode(self):
        marker = "PRIVATE-TITLE-9401"
        for row in self.issues.values():
            row["summary"] = marker
        for words in (["ready", "--plan"], ["report", "--facts", "--json"],
                      ["ready", "--plan", "--fail-under", "101"]):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                args = [*words, "-w", "SDX", "--result-json"]
                if "--fail-under" in words:
                    with self.assertRaises(SystemExit):
                        pm._main(args)
                    self.assertEqual(out.getvalue(), "")
                else:
                    pm._main(args)
                    result = json.loads(out.getvalue())
                    self.assertIn(marker, Path(result["markdown"]).read_text(encoding="utf8"))
                    self.assertIn("limited", result)
            self.assertTrue(err.getvalue())
            for private in (marker, "/browse/", "APS-10"):
                self.assertNotIn(private, out.getvalue() + err.getvalue())
        self.assertIn(marker, self.visit(words="ready --plan -w SDX"))
        self.assertIn(marker, self.visit(words="report --facts -w SDX"))
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err), \
                patch("commands.report.prepare", side_effect=SystemExit(marker)), self.assertRaises(SystemExit) as stop:
            pm._main(["report", "--facts", "--result-json"])
        self.assertNotIn(marker, err.getvalue() + str(stop.exception))
        self.assertEqual(out.getvalue(), "")
