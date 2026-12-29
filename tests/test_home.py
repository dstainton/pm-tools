"""The overview uses the actual evidence store and settings boundary."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

import yaml

import pm
from commands import home
from core import config, knowledge, next_steps
from tests import test_knowledge


class Overview(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = test_knowledge.EvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.path = fixture.path.resolve() / "example profile.yaml"
        self.path.write_text(yaml.safe_dump(fixture.cfg))
        fixture.cfg = config.load_config(self.path)
        fixture.events[0].update(created=knowledge.now(), items=[dict(field="status", fromString="A", toString="B")])
        fixture.issues[0]["fields"].update(issuetype={"name": "Story"}, status={"name": "Blocked", "statusCategory": {"key": "indeterminate"}},
                                          updated=knowledge.now())
        fixture.issues.append(test_knowledge.issue("APP-2"))
        fixture.issues[1]["fields"]["status"]["statusCategory"] = {"key": "new"}
        self.assertEqual(fixture.sync()["status"], "complete")
        self.assertEqual(fixture.sync("confluence")["status"], "complete")

    def cli(self, *words, path=None):
        out = io.StringIO()
        with patch("commands.credentials.private", return_value=True), redirect_stdout(out), \
                patch("builtins.input", side_effect=AssertionError("unexpected prompt")), \
                patch.object(sys, "argv", ["pm-tools", "--advanced"]):
            if not words or words[0] == "--perspective":
                words = [*words, "overview"]
            pm._main(["--config", str(path or self.path), *words])
        return out.getvalue()

    def test_entry_is_read_only_and_bounded(self):
        for file in ["inbox.json", "changes.json", "today.json"]:
            self.path.with_name(file).write_text("private canary")
        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.path.parent.iterdir() if p.is_file()}
        before = snapshot()
        with patch("core.knowledge.connect") as write, patch("core.sources.send") as send, \
                patch("commands.today.run_today") as today:
            for view in home.VIEWS:
                output = self.cli("--perspective", view)
                self.assertIn("2 open, 1 marked blocked", output)
                self.assertIn("Confluence verification began", output)
                self.assertIn("issue edits in 24h to scan start: 1 of 2", output)
                if view == "analyst":
                    self.assertIn("1 eligible issues checked: 1", output)
                if view == "scrum-master":
                    self.assertIn("Status transitions observed in 24h to scan start: 2", output)
                if view == "service-designer":
                    self.assertLess(output.index("Confluence verification"), output.index("Jira verification"))
                    self.assertIn("Decision register matches", output)
                self.assertNotRegex(output, "Orchid|APP-1|canary|fake|example.org")
                for line in output.splitlines():
                    if line.startswith("  pm "):
                        args = pm.build_parser().parse_args(shlex.split(line)[1:])
                        if args.command != "help":
                            self.assertEqual(args.config_global, str(self.path))
                        self.assertFalse(getattr(args, "yes", False))
            with patch("commands.setup._ask", return_value=""):
                self.assertIn("What would you like", self.cli("today", "--guided"))
            for words in [("-h",), ("help",), ("--help",)]:
                self.assertEqual(self.cli(*words), self.cli("help"))
            for mock in (write, send, today):
                mock.assert_not_called()
        self.assertEqual(before, snapshot())

    def test_changed_approval_denial_and_expiry(self):
        f = self.fixture
        with f.db:
            f.db.execute("UPDATE evidence SET visibility='held' WHERE source='jira'")
        self.assertNotIn("marked blocked", self.cli())
        with f.db:
            f.db.execute("UPDATE evidence SET visibility='organizational' WHERE source='jira'")
            state = knowledge._scan(f.db, f.cfg, "jira")
            state["started"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
            knowledge._save(f.db, "jira", knowledge.boundary(f.cfg, "jira"), state)
        self.assertIn("stale", self.cli())
        self.path.write_text(self.path.read_text().replace("fake", "rotated"))
        self.assertIn("settings changed", self.cli())
        self.assertNotIn("marked blocked", self.cli())

    def test_perspective_does_not_change_report_or_source_authority(self):
        self.path.write_text(self.path.read_text() + "role: partner\n")
        for view in ("scrum-master", "analyst"):
            with patch("commands.setup._tty", return_value=True), patch("commands.setup._ask", return_value="y"):
                self.cli("setup", "--perspective", view, "--yes")
            self.assertIn(home.VIEWS[view][0], self.cli())
            self.assertIn("marked blocked", self.cli("--perspective", "developer"))
            cfg = config.load_config(self.path)
            self.assertEqual((cfg["role"], cfg["perspective"]), ("partner", view))

    def test_help_and_literal_options(self):
        for words in (["do", "-h", "--advanced"], ["--advanced", "do", "--help"],
                      ["help", "do", "--advanced"]):
            self.assertIn("Other options", self.cli(*words))
        self.assertNotIn("Other options", self.cli("do", "-h"))
        self.assertIn("number (required)", self.cli("do", "-h", "--", "--advanced"))
        before = self.cli("note", "--", "--advanced", "-h")
        self.assertIn("Captured #1", before)
        self.assertNotIn("--advanced", before)
        command = next(line for line in before.splitlines() if "--follow-up" in line)
        pm._main(shlex.split(command)[1:])
        self.assertIn("--advanced -h", self.cli("inbox", "list", "1"))
        self.cli("inbox", "edit", "1", "--clear-follow-up")
        self.assertIn("--advanced -h", self.cli("inbox", "list", "1"))

    def test_note_cancellation_never_takes_the_writer_lock(self):
        for answer in (EOFError, KeyboardInterrupt):
            with patch("commands.setup._ask", side_effect=answer), patch("core.resources.guard") as guard:
                self.assertIn("Nothing saved", self.cli("note"))
                guard.assert_not_called()
        self.assertFalse(self.path.with_name("inbox.json").exists())

    def test_older_database_and_new_profile_are_left_alone(self):
        path = self.path.with_name("other.yaml")
        folder = self.path.parent / "unused"
        data = yaml.safe_load(self.path.read_text())
        data["state"]["local_path"] = str(folder)
        path.write_text(yaml.safe_dump(data))
        self.assertIn("No verified local", self.cli(path=path))
        self.assertFalse(folder.exists())
        folder.mkdir()
        db = folder / "knowledge.sqlite"
        db.write_bytes(b"unknown schema")
        self.assertIn("coverage unavailable", self.cli(path=path))
        self.assertEqual(db.read_bytes(), b"unknown schema")
        self.assertEqual(list(folder.iterdir()), [db])

    def test_daily_links_use_saved_number_and_exact_profile_scope(self):
        from commands import today
        parser = pm.build_parser()
        cfg = {"_config_path": str(self.path)}
        for name in ("Juniper overview", "unsafe;exit", "$(whoami)", "x\ny"):
            args = parser.parse_args(["today", "--product", name, "--workstream", "RT", "--cached"])
            row = dict(n=27, verified=True, preview={"method": "POST"})
            for cached in (True, False):
                args.cached = cached
                out = io.StringIO()
                with redirect_stdout(out):
                    today._next_actions(cfg, args, {"more_matters": True}, [row])
                commands = [parser.parse_args(shlex.split(line)[1:]) for line in out.getvalue().splitlines()
                            if line.startswith("  pm ")]
                self.assertTrue(all(c.config_global == str(self.path) for c in commands))
                if name.startswith("Juniper"):
                    if not cached:
                        preview = commands.pop(0)
                        self.assertEqual((preview.command, preview.number, preview.dry_run), ("do", 27, True))
                        self.assertEqual((preview.product, preview.workstream), (name, "RT"))
                    self.assertEqual([c.command for c in commands], ["today", "changes"])
                    for c in commands:
                        self.assertEqual((c.product, c.workstream, c.cached), (name, "RT", cached))
                else:
                    self.assertEqual(commands, [])
                    self.assertNotIn(name, out.getvalue())

    def test_missing_invalid_and_hostile_profile(self):
        with self.assertRaisesRegex(SystemExit, "No fallback"):
            self.cli(path=self.path.with_name("missing"))
        self.path.write_text("bad: [")
        with self.assertRaisesRegex(SystemExit, "invalid"):
            self.cli()
        self.assertIn("pm help all", self.cli("--help"))
        for name in ("$(test)", "x'y", "x\ny", "x;test", 'x"y', "a\x1b", "RUNNER~1/profile.yaml"):
            self.assertIsNone(next_steps.command({"_config_path": name}, "inbox list 1"))

    def test_storage_continuations(self):
        import tempfile
        first = self.path.parent / "first place"
        first.mkdir()
        with tempfile.TemporaryDirectory() as other, patch("commands.setup._tty", return_value=True):
            previous = os.getcwd()
            self.addCleanup(os.chdir, previous)
            for key, value in (("local_path", "work"), ("shared_path", "shared work"),
                               ("shared_path", str(first / "shared place"))):
                data = yaml.safe_load(self.path.read_text())
                data["state"] = {"local_path": str(first), key: value}
                self.path.write_text(yaml.safe_dump(data))
                os.chdir(first)
                output = self.cli("note", "original")
                os.chdir(other)
                lines = [s for s in output.splitlines() if "--follow-up" in s]
                if os.path.isabs(value):
                    pm._main(shlex.split(lines[0])[1:])
                    self.assertTrue(json.loads((Path(value) / "inbox.json").read_text())["notes"][0]["follow_up"])
                else:
                    self.assertIn("original folder", output)
                    self.assertFalse(lines)
                    self.cli("note", "other")
                    self.assertFalse(json.loads((Path(value) / "inbox.json").read_text())["notes"][0].get("follow_up"))
                    self.assertFalse(json.loads((first / value / "inbox.json").read_text())["notes"][0].get("follow_up"))
            os.chdir(previous)
        self.assertIsNone(next_steps.command({"today": {"state_file": "work/actions.json"}}, "do 1 --dry-run"))

    def test_active_profile_and_role_help(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root).resolve()
            personal = folder / ".pm-tools" / "config.yaml"
            personal.parent.mkdir()
            original = self.path.read_bytes() + b"role: partner\n"
            personal.write_bytes(original)
            working = folder / "config.yaml"
            working.write_bytes(original)
            previous = os.getcwd()
            try:
                os.chdir(folder)
                with patch.dict(os.environ, HOME=str(folder), USERPROFILE=str(folder)), \
                        patch("commands.setup._tty", return_value=True), patch("commands.setup._ask", return_value="y"):
                    os.environ.pop("PM_CONFIG", None)
                    out = io.StringIO()
                    with redirect_stdout(out):
                        pm._main(["setup", "--perspective", "analyst", "--yes"])
                    self.assertEqual(personal.read_bytes(), original)
                    self.assertEqual(config.load_config(working)["perspective"], "analyst")
                    self.assertIn("Business analyst", self.cli(path=working))
                    self.assertNotIn(str(working), out.getvalue())
                    self.assertIn(str(self.path), self.cli("help", "roles"))
                    os.environ["PM_CONFIG"] = str(personal)
                    pm._main(["setup", "--perspective", "developer", "--yes"])
                    self.assertEqual(config.load_config(personal)["perspective"], "developer")
                    self.assertEqual(config.load_config(working)["role"], "partner")
            finally:
                os.chdir(previous)

    def test_source_recovery(self):
        f = self.fixture
        state = knowledge._scan(f.db, f.cfg, "jira")
        for status, flags, expected in (
                ("partial", {"restart_required": True}, "doctor --guided"),
                ("interrupted", {}, "--continue"),
                ("restricted", {}, "doctor --guided"),
                ("unavailable", {"retry_at": "2999-01-01"}, "Wait")):
            with f.db:
                knowledge._save(f.db, "jira", knowledge.boundary(f.cfg, "jira"),
                                dict(state, status=status, finished=None, **flags))
            out = self.cli()
            self.assertIn(expected, out)
            self.assertIn("Confluence verification", out)
            if expected != "--continue":
                self.assertNotIn("sync --source jira", out)

    def test_structured_coverage_and_return(self):
        for state, ok, command in [
                (dict(status="not collected"), False, "knowledge sync --source jira"),
                (dict(status="complete", held=1), True, "doctor --guided"),
                (dict(status="settings changed"), False, "doctor --guided"),
                (dict(status="complete", limitations=["limited"]), True, "knowledge status --source jira"),
                (dict(status="complete"), False, "knowledge status --source jira"),
                (dict(status="stale", finished="yes"), False, "knowledge sync --source jira"),
                (dict(status="stale"), False, "doctor --guided")]:
            self.assertEqual(home._continuation("jira", state, ok)[1], command)
        f = self.fixture
        with f.db:
            f.db.execute("DELETE FROM scans WHERE source='jira'")
        out = self.cli("--perspective", "developer")
        line, = [line for line in out.splitlines() if "knowledge sync --source jira" in line]
        with redirect_stdout(io.StringIO()):
            pm._main(shlex.split(line)[1:])
        self.assertIn("marked blocked", self.cli("--perspective", "developer"))

    def test_label_only_overview(self):
        f = self.fixture
        f.issues[0]["fields"].update(status={"name": "Unblocked", "statusCategory": {"key": "new"}},
                                      labels=["blocked"])
        self.assertEqual(f.sync()["status"], "complete")
        self.assertIn("1 marked blocked", self.cli())
        self.path.write_text(self.path.read_text() + "blocked: {statuses: [], labels: []}\n")
        self.assertIn("Blocker markers disabled", self.cli())

    def test_action_budget(self):
        cfg = self.fixture.cfg
        missing = dict(status="not collected")
        limited = dict(status="complete", limitations=["limited"])
        for view in home.VIEWS:
            for left, right in [(limited, limited), (missing, None), (missing, missing),
                                (dict(status="restricted"), dict(status="complete", held=1)),
                                (dict(status="stale", finished="yes"), dict(status="interrupted")),
                                (dict(status="restricted"), dict(status="partial", retry_at="2999-01-01"))]:
                states = {"jira": left, "confluence": right}
                steps = [home._continuation(s, states[s], True) for s in states if states[s]]
                with self.subTest(view=view, left=left, right=right), \
                        patch("commands.home.snapshot", return_value=(["Coverage limited"], steps)):
                    output = self.cli("--perspective", view)
                    self.assertIn("Coverage limited", output)
                    commands = [line.strip() for line in output.splitlines() if line.startswith("  pm ")]
                    self.assertLessEqual(len(commands), 3)
                    self.assertEqual(len(set(commands)), len(commands))
                    self.assertEqual(any(c.endswith(home.VIEWS[view][2]) for c in commands),
                                     left["status"] != "restricted")
                    for step in steps:
                        self.assertTrue(any(c.endswith(step.operation) for c in commands))
                        self.assertIn(step.purpose, output)
        self.path.write_text(yaml.safe_dump(dict(cfg, state=dict(local_path="relative"))))
        for view in home.VIEWS:
            with self.subTest(view=view):
                output = self.cli("--perspective", view)
                self.assertEqual(output.count("Storage is relative"), 1)
                self.assertNotIn("  pm ", output)
