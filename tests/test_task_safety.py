"""Regression checks at selection, approval, persistence, and recovery boundaries."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

from commands import refine
from core import artifacts, config, resources
from tests.test_journeys import Journey


class Triage(Journey):
    def test_identity_survives_reordering_but_never_retargets(self):
        self.visit(words="triage -w APS")
        first = json.loads(Path("triage.json").read_text(encoding="utf8"))["actions"][0]
        self.assertEqual((first["key"], first["n"]), ("APS-20", 1))
        with self.assertRaisesRegex(SystemExit, "scope"):
            self.visit(words="triage --apply 1 --dry-run")
        call = "triage -w APS --apply 1 --dry-run"
        self.issues["APS-50"]["duedate"] = "2001-01-01"
        self.assertIn("APS-20", self.visit(words=call))
        with patch.dict(self.issues["APS-20"], status_category="Done"):
            with self.assertRaisesRegex(SystemExit, "missing"):
                self.visit(words=call)
        self.issues["APS-20"]["labels"] = []
        with self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words=call)
        self.visit(words="triage -w APS")
        with self.assertRaisesRegex(SystemExit, "replaced"):
            self.visit(words=call)

    def test_interrupted_approval_and_competing_list(self):
        self.visit(words="triage -w SDX")
        call = "triage -w SDX --apply 1"
        self.assertIn("Cancelled", self.visit(KeyboardInterrupt(), words=call))
        def competing(_):
            self.visit(words="triage -w APS")
            return True
        with patch("core.writes.should_write", side_effect=competing), patch("core.writes.execute") as send:
            with self.assertRaisesRegex(SystemExit, "changed"):
                self.visit(words=call)
            send.assert_not_called()

    def test_only_the_approved_item_is_attempted_once(self):
        with patch("core.writes.execute", return_value={}) as send:
            self.visit("triage", "SDX", "1", "1", "yes")
            self.assertEqual(send.call_args.args[1]["key"], "APS-30")
            with self.assertRaisesRegex(SystemExit, "attempted"):
                self.visit(words="triage -w SDX --apply 1 --yes")
            send.assert_called_once()
            self.assertIn("APS-30", Path("write-log.jsonl").read_text(encoding="utf8"))


class Preparation(Journey):
    def test_distinct_points_overlap_limits_and_separate_outputs(self):
        self.settings(ready={"blocking_criteria": []})
        result = self.visit("", words="task planning")
        self.assertIn("Shared membership APS-50", result)
        self.assertIn("Unclaimed", result)
        plan = next(Path().glob("sprint_plan*.md"))
        old = plan.read_bytes()
        self.assertIn("Point totals unverified", result)
        self.visit(words="ready")
        self.assertEqual(old, plan.read_bytes())
        self.assertTrue(list(Path().glob("ready_report*.md")))
        for issue in self.issues.values():
            issue["story_points"] = 2
        text = self.visit(words="ready --plan --refresh")
        self.assertIn("Selection: 8 items | 16 known points | 14 ready points", text)
        self.assertIn("Blocked: 1 items | 2 known points", text)
        self.assertIn("Ready to plan: 7 item(s), 14 point(s)", text)
        self.assertIn("items per week", text)
        self.file.write_bytes(self.file.read_bytes().replace(b"max_results: 500", b"max_results: 2"))
        result = self.visit(words="ready --plan -w SDX")
        self.assertIn("Incomplete coverage", result)
        self.assertIn("Incomplete coverage", next(Path().glob("sprint_plan*-v3.md")).read_text(encoding="utf8"))

    def test_readiness_only_threshold_and_suppression(self):
        self.settings(ready={"blocking_criteria": ["too-big-for-a-sprint"], "max_points": 1})
        for command in ("ready --plan", "refine --facts"):
            self.assertIn("above the sprint size of 1", self.visible(words=command + " -w ITK"))
        self.assertIn("too-big-for-a-sprint", next(Path().glob("refine_ITK*.md")).read_text(encoding="utf8"))
        self.assertIn("above the sprint size of 1", next(Path().glob("sprint_plan*.md")).read_text(encoding="utf8"))
        self.settings(ready={"blocking_criteria": ["clear-title"]})
        with patch("core.decisions.is_hidden", return_value=True):
            text = self.visit(words="refine --facts -w SDX")
        self.assertIn("clear-title", text)
        self.assertIn("hidden lint", text)

    def worksheet(self, scope="SDX"):
        self.visit(words=f"refine --facts -w {scope}")
        return next(Path().glob(f"refine_{scope}*.md"))

    def test_untouched_and_edited_worksheet_and_no_fallback(self):
        path = self.worksheet("APS")
        original = path.read_text(encoding="utf8")
        self.assertNotIn("Given ...", original)
        call = "refine -w APS --apply --dry-run"
        self.assertNotIn("Would PUT", self.visit(words=call))
        for content, warning in (("  Given ...", "placeholders"), ("## APS-999", "Unknown")):
            path.write_text(original.replace("criteria: |", "criteria: |\n" + content), encoding="utf8")
            with self.assertRaisesRegex(SystemExit, warning):
                self.visit(words=call)
        path.write_text(original.replace("criteria: |", "criteria: |\n  Returns 429 on quota."), encoding="utf8")
        self.assertIn("Returns 429", self.visit(words=call))
        self.issues["APS-20"]["parent_epic"] = "APS-1"
        self.issues["APS-20"]["parent"] = "APS-1"
        with self.assertRaisesRegex(SystemExit, "scope"):
            self.visit(words=call)

    def test_competing_edit_during_approval_and_unverified_source(self):
        path = self.worksheet()
        path.write_text(path.read_text(encoding="utf8").replace("\ntitle:", "\ntitle: Verify daily routing"),
                        encoding="utf8")
        call = "refine -w SDX --apply"
        def approve(_):
            self.issues["APS-11"]["summary"] = "Already corrected by a colleague"
            return True
        with patch("core.writes.should_write", side_effect=approve), patch("core.writes.execute") as send:
            with self.assertRaisesRegex(SystemExit, "changed"):
                self.visit(words=call)
            send.assert_not_called()
        with self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words=call + " --dry-run --refresh")
        with self.assertRaisesRegex(SystemExit, "scope"):
            self.visit(words=call.replace("SDX", "APS") + " --worksheet " + path.name)
        with patch("core.sources.fetch_jira_detailed", return_value=[]):
            with self.assertRaisesRegex(SystemExit, "missing"):
                self.visit(words=call)

    def test_partial_send_is_recorded_and_never_replayed(self):
        self.issues["APS-10"]["summary"] = "Fix"
        path = self.worksheet()
        path.write_text(path.read_text(encoding="utf8").replace("\ntitle:", "\ntitle: Verify new route"),
                        encoding="utf8")
        with patch("core.writes.execute", side_effect=[{}, requests.Timeout()]) as send:
            with self.assertRaisesRegex(SystemExit, "unconfirmed"):
                self.visit("yes", words="refine -w SDX --apply")
            with self.assertRaisesRegex(SystemExit, "attempted"):
                self.visit(words="refine -w SDX --apply --yes")
            self.assertEqual(send.call_count, 2)
        self.assertEqual(len(Path("write-log.jsonl").read_text(encoding="utf8").splitlines()), 2)

    def test_inference_cannot_add_targets_or_fields(self):
        cfg = config.load_config(self.file)
        issue = dict(key="APS-11", summary="Fix", _findings=[dict(rule="vague-title")])
        for response in (None, [{"key": "APS-30", "title": "wrong"}, {"key": "APS-11", "title": 2}]):
            with patch("core.model.call_model_json", return_value=(response, "incomplete")):
                self.assertEqual(refine._drafts(cfg, [issue]), ({}, {}))


class Files(Journey):
    def test_collision_concurrent_creation_and_interruption(self):
        cfg = config.load_config(self.file)
        args = SimpleNamespace()
        path = "daily.md"
        Path(path).write_bytes(b"keep")
        with ThreadPoolExecutor(max_workers=4) as executor:
            files = list(executor.map(lambda value: artifacts.save(cfg, args, path, str(value)), range(4)))
        self.assertEqual({Path(p).read_text(encoding="utf8") for p in files}, set("0123"))
        with self.assertRaises(KeyboardInterrupt), patch.object(resources, "commit_temp", side_effect=KeyboardInterrupt):
            artifacts.save(cfg, args, path, "lost")
        self.assertEqual(Path(path).read_bytes(), b"keep")
        self.assertEqual(len(list(Path().glob("daily*.md"))), 5)

    def test_failed_delivery_retains_exact_draft(self):
        self.settings(publish={"teams": {"enabled": True, "webhook": self.jira.url + "/teams/webhook"}})
        self.visit(words="task report --period comparison -w SDX --audience leadership --format markdown")
        path = next(Path().glob("update_*.md"))
        original = path.read_bytes()
        with patch("core.writes.send_action", side_effect=requests.Timeout()) as send:
            with self.assertRaisesRegex(SystemExit, "saved file remains"):
                self.visit("1", "y", "yes", words="task drafts")
            send.assert_called_once()
        self.assertEqual(original, path.read_bytes())
        self.assertIn(path.name, self.visit("1", "n", words="task drafts"))
        self.assertEqual(len(list(Path().glob("update_*.md"))), 1)
