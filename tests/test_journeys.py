"""Exercise the parser and complete choices against a disposable profile and loopback services."""
import datetime as dt
import json
import os
import re
from pathlib import Path
import shlex
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import yaml

import pm
from core import working
from tests import fake_jira, test_cli_end_to_end as cli
from tests.test_onboarding import Terminal


class Journey(cli.CliTestCase):
    def setUp(self):
        super().setUp()
        cwd = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, cwd)
        self.file = Path(self.dir, "config.yaml")
        self.file.write_bytes(b"perspective: pm\n" + self.file.read_bytes())
        data = fake_jira.link_parents(cli.backlog())
        self.issues = {r["key"]: r for r in data}
        for p in (patch.object(fake_jira._Handler, "backlog", data),
                  patch.dict(os.environ, HOME=self.dir, USERPROFILE=self.dir, PM_CONFIG=str(self.file),
                             NO_COLOR="1"),
                  patch("commands.setup._tty", return_value=True),
                  patch.object(sys, "stdin", Terminal())):
            p.start()
            self.addCleanup(p.stop)

    def visit(self, *answers, words="task"):
        out = Terminal()
        words = words.split() if isinstance(words, str) else words
        with redirect_stdout(out), redirect_stderr(out), patch("builtins.input", side_effect=answers) as prompt:
            pm._main(words)
        self.assertEqual(len(answers), prompt.call_count, out.getvalue()[-220:])
        return out.getvalue()

    def visible(self, *answers, **kwargs):
        """Compare words across terminal styles and soft line wraps."""
        output = self.visit(*answers, **kwargs)
        return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", output).split())

    def settings(self, **changes):
        data = yaml.safe_load(self.file.read_bytes())
        data.update(changes)
        self.file.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf8")


class Intentions(Journey):
    def test_open_choose_work_and_return(self):
        for width in ("60", "80"):
            with patch.dict(os.environ, COLUMNS=width, NO_COLOR="1"):
                self.assertIn("What would you like to accomplish?", self.visit("", words=""))
                self.assertIn("Sprint Planning", self.visit("q"))
        self.assertIn("Planning scope", self.visit("unknown", "2", "1"))
        self.assertIn("Backlog assessment", self.visit("more", "/assess", "1"))
        with self.assertRaises(SystemExit) as check:
            self.visit("more", "coverage")
        self.assertEqual(check.exception.code, 1)  # Unclaimed open issues
        self.assertIn("Actions saved", self.visit("day", "1", ""))
        self.assertIn("Observed changes", self.visit("more", "changes", "1", ""))
        self.assertIn("Drafts in", self.visit("more", "refinement", "SDX"))
        self.assertIn("Discuss with the team", self.visible("more", "scrum", "1"))
        with patch.dict(os.environ, COLUMNS="60", NO_COLOR="1"):
            self.assertIn("Discuss with the team", self.visible("more", "scrum", "1"))
        self.assertIn("Nothing was sent", self.visit("triage", "APS", "1", "1", "n"))
        self.assertIn("Local AI draft", self.visit("overview", "1", ""))
        self.assertIn("Indexed leads", self.visit("more", "risks", "1"))
        self.assertIn("Refresh information", self.visit("more", "refresh", "q"))
        self.assertIn("APS-40", self.visit("more", "refresh", "1", "1", "APS-40", ""))
        with patch("core.local_models.probe", return_value=[]):
            self.assertIn("Checking local servers", self.visit("more", "model", ""))
        self.assertTrue(Path("today.json").exists())

    def test_developer_selects_an_inherited_assignment(self):
        self.settings(perspective="developer")
        self.issues["APS-10"].update(assignee="Test PM", labels=["blocked"])
        self.assertIn("APS-10", self.visit("1", "SDX", ""))
        result = self.visit("2", "1", "", "1")
        self.assertIn("Confirmed blocker", result)
        self.assertIn("Parent: APS-1", result)
        self.assertIn("Direct component matches", result)
        self.assertNotIn("APS-20", result)

    def test_reopen_question_and_meeting_without_remembering_a_name(self):
        self.settings(perspective="service-designer")
        result = self.visit("1", "SDX", "What is the routing decision?", "review")
        self.assertIn("Saved privately", result)
        self.assertIn("routing decision", self.visit("saved", "investigations", "1", "1"))
        self.visit(words=["note", "-w", "SDX", "private canary"])
        meeting = self.visit("meeting", "SDX", "Design", "", "pm", "", "1", "design")
        self.assertIn("private canary", meeting)
        self.assertNotIn("private canary", next(Path().glob("brief_*.md")).read_text(encoding="utf8"))
        result = self.visit("saved", "investigations", "Design", "1")
        self.assertIn("Rechecking current sources", result)
        self.assertNotIn("--reopen NAME", result)
        other = Path("second.yaml")
        other.write_bytes(self.file.read_bytes())
        with patch.dict(os.environ, PM_CONFIG=str(other)):
            self.assertNotIn("investigations and meetings", self.visit("saved", ""))

    def test_local_recovery_without_remote_sign_in(self):
        self.file.write_bytes(self.file.read_bytes().replace(b'"token"', b'"$' + b'{ENV:ABSENT_SECRET}"'))
        with patch("core.sources.send") as network:
            self.assertIn("Captured #1", self.visit("more", "note", "Personal subject"))
            self.assertIn("Updated #1", self.visit("saved", "all notes", "1", "y"))
            self.assertNotIn("Personal subject", self.visit("", words=""))
            self.assertIn("Personal subject", self.visit("saved", "follow", "1", "y"))
            item, = json.loads(Path("inbox.json").read_text(encoding="utf8"))["notes"]
            self.assertFalse(item["follow_up"])
            self.assertIn("Personal subject", self.visit("1", "", words="task notes"))
            network.assert_not_called()

    def test_audience_scope_and_revision_at_review(self):
        self.visit("report", "SDX", "Leadership", "", "both")
        original = next(Path().glob("update_*_leadership*.md"))
        old = original.read_bytes()
        self.visit("report", "ITK", "Leadership", "", "")
        self.visit("report", "SDX", "Partner", "", "")
        self.assertEqual(old, original.read_bytes())
        self.assertTrue(original.with_suffix(".json").is_file())
        self.assertEqual(len(list(Path().glob("update_*.md"))), 3)
        self.assertNotEqual(old, next(Path().glob("update_*_partner*.md")).read_bytes())
        with patch("commands.publish.publish_file") as publish:
            self.visit("saved", "drafts", "3", "y")
            self.assertEqual(publish.call_args.args[2], str(original.absolute()))
            self.assertEqual(old.decode().replace("\r\n", "\n"), publish.call_args.kwargs["prepared"])
            original.write_bytes(b"new")
            with self.assertRaisesRegex(SystemExit, "Draft changed"):
                self.visit("3", words="task drafts")
            publish.assert_called_once()

    def test_documented_task_examples_and_short_help(self):
        from commands.tasks import TASKS
        docs = Path(__file__).resolve().parents[1] / "docs"
        parser = pm.build_parser()
        for page in [docs / "JOURNEYS.md", docs / "REFERENCE.md", *docs.joinpath("roles").glob("*.md")]:
            text = page.read_text(encoding="utf8")
            for example in re.findall(r"`(pm (?:role|task)\b[^`\n]*)`", text):
                with self.subTest(page=page.name, example=example):
                    args = parser.parse_args(shlex.split(example)[1:])
                    if args.command == "task" and args.intent:
                        self.assertIn(" ".join(args.intent), set(TASKS) | {"find", "settings", "help"})
        for topic in ("planning", "refinement", "meeting"):
            self.assertIn("task " + topic, self.visit(words="help " + topic))

    def test_command_learning_and_partial_answers(self):
        folder = Path("with space").absolute()
        folder.mkdir()
        self.settings(state=dict(local_path=str(folder), shared_path=str(folder)),
                      today=dict(state_file=str(folder / "today.json")))
        for task in ("planning", "refinement", "scrum"):
            result = self.visit("SDX", words="task " + task)
            command = next(line for line in result.splitlines() if line.startswith("  pm ") and "--workstream" in line)
            words = shlex.split(command)[1:]
            args = pm.build_parser().parse_args(words)
            self.assertEqual(pm.resolve_config_path(pm.selected_config(args)), str(self.file))
            self.assertEqual(args.workstream, "SDX")
            self.assertIn("scope: SDX", self.visit(words=words))
        self.assertIn("Local factual", self.visit("date", "invalid", "2026-12-01",
                      words="task report -w SDX --audience analyst --format markdown --facts"))
        self.assertIn("Stopped", self.visit("report", "SDX", EOFError()))
        self.assertIn("Stopped", self.visit("planning", KeyboardInterrupt()))
        self.assertIn("Stopped", self.visit("more", "/no such task", "q"))


class Roles(Journey):
    def test_role_precedence_inclusive_days_and_automatic_return(self):
        cfg = dict(perspective="pm", acting_role="scrum-master 2027-01-04 2027-01-15")
        self.assertEqual(working.resolve({}).effective, "mixed")
        for day in (3, 4, 10, 15, 16):
            date = dt.date(2027, 1, day)
            self.assertEqual(working.resolve(cfg, today=date).effective,
                             "scrum-master" if 4 <= day <= 15 else "pm")
            self.assertEqual(working.resolve(cfg, "Business Analyst", date).effective, "analyst")

    def test_once_schedule_back_and_usual(self):
        old = self.file.read_bytes()
        self.assertIn("Scrum Master", self.visit("role", "3", "1"))
        self.assertEqual(old, self.file.read_bytes())
        self.assertIn("Acting as Scrum Master", self.visit("2", "bad", "", "", "y", words="role Scrum Master"))
        self.assertIn("Acting as Scrum Master", self.visit("", words=""))
        self.assertIn("no end date", self.visit(""))
        self.assertIn("Daily Scrum", self.visit(""))
        self.assertNotIn("Acting as", self.visit("", words="--perspective analyst task"))
        self.assertIn("Acting as", self.visit(words="ready -w ITK"))
        self.assertNotIn("Acting as", self.visit(words="show APS-20 --json"))
        self.assertIn("Leadership", self.visit("report", "SDX", "Leadership", "", ""))
        self.assertNotIn(b"Acting as", next(Path().glob("update_*.md")).read_bytes())
        with self.assertRaisesRegex(SystemExit, "already exists"):
            self.visit(words="role analyst --starts 2099-01-04")
        self.visit("y", words="role back")
        self.assertIn("Nothing changed", self.visit(words="role back"))
        self.assertIn("Scheduled", self.visit("y", words="role analyst --starts 2099-01-04"))
        self.assertIn("Cancel scheduled", self.visit("1", "y", words="role"))
        self.visit("3", "y", words="role business analyst")
        self.assertEqual(yaml.safe_load(self.file.read_bytes()),
                         dict(yaml.safe_load(old), perspective="analyst", acting_role="none"))

    def test_role_validation_isolation_and_conflict(self):
        before = self.file.read_bytes()
        for dates in ("--ends 2099-02-30", "--starts 2099-03-04 --ends 2099-03-01"):
            with self.assertRaises(SystemExit):
                self.visit(words="role analyst " + dates)
        self.visit("2", "", KeyboardInterrupt(), words="role sm")
        self.assertEqual(before, self.file.read_bytes())
        second = Path(self.write_config("other.yaml"))
        self.visit("y", words="role scrum master --ends 2099-01-15")
        with patch.dict(os.environ, PM_CONFIG=str(second)):
            self.assertNotIn("Acting as", self.visit("", words=""))
        def competing(*_):
            self.file.write_bytes(before + b"# concurrent\n")
            return True
        from core import resources
        original_guard = resources.guard
        def change_before_lock(path):
            competing()
            return original_guard(path)
        with patch("core.resources.guard", side_effect=change_before_lock), self.assertRaises(SystemExit):
            self.visit("y", words="role back")
        self.assertTrue(self.file.read_bytes().endswith(b"# concurrent\n"))


class Continuity(Journey):
    def test_from_first_visit_through_setup_and_assessment(self):
        from commands import guided
        self.file.rename("unused.yaml")
        os.environ.pop("PM_CONFIG")
        parse = guided.project_url

        def loopback(link):
            site, key = parse(link)
            self.assertEqual(site, "https://example.atlassian.net")
            return self.jira.url, key

        with patch.dict(os.environ, APP_TOKEN="disposable"), patch("commands.guided.project_url", loopback):
            self.assertIn("What would you like to accomplish?", self.visit("", words=""))
            first = self.visit("1", "https://example.atlassian.net/browse/APS-10",
                               "y", "pm@example.com", "APP_TOKEN", "", "y", "", "")
            self.assertNotIn("disposable", first)
            self.assertNotIn("Backlog assessment", first)
            self.assertIn("Backlog assessment", self.visit("assess"))
            self.visit("setup", "2", "Routing", "rt", "1", "y", "")
            self.assertIn("Planning scope", self.visit("planning"))

    def test_repair_before_work_keeps_requested_scope(self):
        token = b'"$' + b'{ENV:NO_JOURNEY_TOKEN}"'
        self.file.write_bytes(self.file.read_bytes().replace(b'"token"', token, 1))
        with patch.dict(os.environ, FIXED_TOKEN="private-credential"), \
                patch("commands.credentials._verified_target", return_value="loopback Jira"):
            result = self.visit("2", "FIXED_TOKEN", "y", "y", words="task planning -w SDX")
        self.assertIn("Continuing the selected read", result)
        self.assertIn("Planning scope: SDX", result)
        self.assertNotIn("private-credential", result)

    def test_conflicting_and_superseded_evidence_from_task(self):
        from tests.knowledge_cases import corpus
        from tests import test_knowledge
        from core import config
        original = test_knowledge.EvidenceTests.setUp

        def prepare(f):
            original(f)
            self.file.write_text(yaml.safe_dump(dict(f.cfg, perspective="service-designer")), encoding="utf8")
            f.cfg = config.load_config(self.file)

        with patch.object(test_knowledge.EvidenceTests, "setUp", prepare), corpus():
            quartz = self.visit("1", "Quartz", "routing")
            self.assertIn("took effect", quartz)
            self.assertIn("Quartz", self.visit("saved", "investigations", "1", "1"))
            self.assertIn("conflict", self.visit("1", "Dune", "").lower())
