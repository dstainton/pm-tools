"""Independent review regressions through the CLI, local stores and synthetic Jira."""
import datetime as dt
import json
import os
from pathlib import Path
import shlex
from unittest.mock import patch

import requests
import yaml

import pm
from commands import brief, today
from core import artifacts, config, epics, state, window
from tests import fake_jira
from tests.test_journeys import Journey


class DailyActions(Journey):
    def setUp(self):
        super().setUp()
        self.path = Path("today.json")
        self.visit(words="today -w SDX")
        self.saved = state.load_checkpoint(self.path)
        self.issue = self.issues["APS-30"]
        self.assertEqual(self.saved["actions"][0]["key"], "APS-30")
        writer = patch("core.writes.execute", return_value={})
        self.send = writer.start()
        self.addCleanup(writer.stop)

    def test_direct_guided_and_alias_share_one_attempt(self):
        self.assertIn("Cancelled", self.visit("1", "1", "n", words="task action"))
        self.assertIn("Would PUT", self.visit(words="today --do 1 --dry-run"))
        self.send.assert_not_called()
        self.visit("1", "1", "yes", words="task action")
        self.send.assert_called_once()
        action = self.send.call_args.args[1]
        self.assertEqual((action["method"], action["path"]), ("PUT", "/rest/api/3/issue/APS-30"))
        self.assertEqual(action["body"], {"fields": {"duedate": str(dt.date.today() + dt.timedelta(days=14))}})
        self.assertIn("APS-30", Path("write-log.jsonl").read_text(encoding="utf8"))
        for cmd in ("today --do 1 --yes", "do 1 --yes"):
            with self.assertRaisesRegex(SystemExit, "attempted"):
                self.visit(words=cmd)
        self.send.assert_called_once()

    def test_timeout_and_renumbering_do_not_enable_replay(self):
        self.send.side_effect = requests.Timeout()
        with self.assertRaisesRegex(SystemExit, "failed"):
            self.visit(words="do 1 --yes")
        self.assertFalse(json.loads(Path("write-log.jsonl").read_text(encoding="utf8"))["ok"])
        self.visit(words="today -w SDX")
        new = state.load_checkpoint(self.path)["actions"][0]["n"]
        with self.assertRaisesRegex(SystemExit, "attempted"):
            self.visit(words=f"do {new} --yes")
        self.send.assert_called_once()

    def test_profile_scope_actor_legacy_date_and_changed_operation(self):
        other = Path("other.yaml")
        other.write_bytes(self.file.read_bytes())
        with patch.dict(os.environ, PM_CONFIG=str(other)), self.assertRaisesRegex(SystemExit, "profile"):
            self.visit(words="do 1 --dry-run")
        with self.assertRaisesRegex(SystemExit, "scope"):
            self.visit(words="do 1 -w APS --yes")
        with patch("core.sources.fetch_myself", return_value={"accountId": "other"}):
            with self.assertRaisesRegex(SystemExit, "account"):
                self.visit(words="do 1 --yes")
        with patch("core.writes.preview") as preview:
            for change in ({"date": "2001-01-01"}, {"owner": None}, {"scope": ["APS"]},
                           {"complete": False}, {"actions": self.saved["actions"] * 2},
                           {"actions": [dict(self.saved["actions"][0], preview={"method": "DELETE"})]}):
                state.save_state(self.path, dict(self.saved, **change))
                with self.assertRaises(SystemExit):
                    self.visit(words="do 1 --yes")
            preview.assert_not_called()
        self.send.assert_not_called()

    def test_stale_issue_missing_and_incomplete_reads(self):
        with patch.dict(self.issue, duedate="2030-05-04", updated="2026-12-19T12:00:00Z"):
            for _ in range(2):
                with self.assertRaisesRegex(SystemExit, "changed"):
                    self.visit("1", "1", "yes", words="task action")
        gather = today.gather
        for mutation in ("missing", "limited", "ambiguous", "fields"):
            def changed(cfg):
                data = gather(cfg)
                items = data["open_items"]
                target = next(i for i in items if i["key"] == "APS-30")
                if mutation == "missing":
                    items.remove(target)
                if mutation == "ambiguous":
                    items.append(target)
                if mutation == "fields":
                    target["_daily_fields"] = False
                data["jira_limited"] = mutation == "limited"
                return data
            with patch("commands.today.gather", side_effect=changed), self.assertRaises(SystemExit):
                self.visit(words="today --do 1 --yes")
        self.send.assert_not_called()

    def test_replacement_during_selection_and_edit_during_approval(self):
        def replace(title, choices):
            state.save_state(self.path, dict(self.saved, generated_at="other"))
            return choices[0][1]
        with patch("commands.tasks.choose", side_effect=replace), self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words="task action")
        state.save_state(self.path, self.saved)
        def approve(_):
            self.issue["duedate"] = "2030-05-04"
            return True
        with patch("core.writes.should_write", side_effect=approve), self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words="do 1")
        self.send.assert_not_called()


class ProfessionalWork(Journey):
    def test_issue_input_retains_scope_and_can_cancel(self):
        self.settings(perspective="developer")
        text = self.visible("issue", "SDX", "key", "bad", "ITK-1", "APS-20", "APS-11")
        self.assertIn("configured project", text)
        self.assertIn("Parent: APS-1", text)
        self.assertIn("Stopped", self.visit("issue", "SDX", "key", "ITK-1", "q"))
        with self.assertRaisesRegex(SystemExit, "configured project"):
            self.visit(words="task issue --issue ITK-1 -w SDX")

    def test_planning_resolves_parents_without_losing_membership(self):
        text = self.visible(words="ready --plan")
        plan = next(Path().glob("sprint_plan*.md")).read_text(encoding="utf8")
        plan = plan.split("### By Epic")[1].split("### Recent throughput")[0]
        for title, child, parent in (("APS-1", "APS-12", "APS-10"), ("APS-3", "APS-31", "APS-30")):
            section = plan.split("**[" + title + "]", 1)[1].split("**[", 1)[0]
            self.assertIn(child, section)
            self.assertNotIn("**[" + parent + "]", plan)
            self.assertIn(title, text)
        self.assertIn("Shared membership APS-50", text)
        self.assertIn("Parent: APS-10", self.visit(words="show APS-12"))
        with patch("core.sources.fetch_issues_by_key", return_value=[]):
            self.assertIn("Epic unverified", self.visible(words="task planning -w SDX"))
        self.assertIn("Epic unverified", next(Path().glob("*plan*-v2.md")).read_text(encoding="utf8"))

    def test_unknown_restricted_cross_project_and_conflicting_parents(self):
        cfg = config.load_config(self.file)
        cfg["_workstreams"] = cfg["workstreams"]
        issue = dict(key="APS-1", issuetype="Story", _parent_known=True)
        self.assertEqual(epics.planning_ancestry(cfg, [issue])["APS-1"], "No Epic")
        with patch("core.sources.fetch_issues_by_key") as fetch:
            for rows in ([dict(issue, epic="OTHER-1")], [dict(issue, _parent_known=False)],
                         [issue, dict(issue, epic="APS-4")], [dict(issue, epic="APS-1")]):
                self.assertEqual(epics.planning_ancestry(cfg, rows)["APS-1"], "Epic unverified")
            fetch.assert_not_called()
            fetch.return_value = [dict(key="APS-2", restricted=True, fields={"issuetype": {"name": "Epic"}})]
            self.assertEqual(epics.planning_ancestry(cfg, [dict(issue, epic="APS-2")])["APS-1"], "Epic unverified")

    def test_agreement_and_factual_advice_across_profiles(self):
        self.settings(ready={"blocking_criteria": ["too-big-for-a-sprint"], "max_points": 1})
        with patch("core.decisions.is_hidden", return_value=True):
            for command, expected in (("today", "1 of 1"), ("ready --plan", "0 ready"),
                                      ("refine --facts", "above the sprint size of 1")):
                self.assertIn(expected, self.visible(words=command + " -w ITK"))
        folder = str(Path.cwd())
        self.settings(state=dict(local_path=folder, shared_path=folder),
                      today=dict(state_file=str(Path("today.json").absolute())))
        alt = Path("Alternate settings.yaml").absolute()
        alt.write_bytes(self.file.read_bytes())
        with patch.dict(os.environ, PM_CONFIG=str(alt)), patch("commands.refine._drafts") as model:
            for task in ("planning", "refinement"):
                result = self.visit(words="task " + task + " -w SDX,ITK --facts")
                self.assertNotIn("for a judgement", result)
                command = next(l for l in result.splitlines() if l.startswith("  pm ") and "--workstream" in l)
                args = pm.build_parser().parse_args(shlex.split(command)[1:])
                self.assertEqual((pm.resolve_config_path(pm.selected_config(args)), args.workstream), (str(alt), "SDX,ITK"))
                if task == "refinement":
                    self.assertTrue(args.facts)
            model.assert_not_called()
        for path in Path().glob("*.md"):
            self.assertNotIn("pm refine", path.read_text(encoding="utf8"))

    def test_missing_estimate_and_incomplete_coverage_are_explicit(self):
        self.settings(ready={"blocking_criteria": ["too-big-for-a-sprint"], "max_points": 1})
        # Change the actual profile, keeping runtime adapter settings out of it.
        jira = yaml.safe_load(self.file.read_bytes())["jira"]
        jira["story_points_field"] = ""
        self.settings(jira=jira)
        for cmd, reason in (("today", "readiness unconfirmed"), ("ready --plan", "Cannot verify Sprint size"),
                            ("refine --facts", "Cannot verify Sprint size")):
            self.assertIn(reason, self.visible(words=cmd + " -w ITK"))
        self.settings(jira=dict(jira, max_results=2))
        for cmd, reason in (("today", "Jira incomplete"), ("ready --plan", "Incomplete coverage"),
                            ("refine --facts", "Incomplete coverage")):
            result = self.visible(words=cmd + " -w SDX")
            self.assertIn(reason, result)
            self.assertNotIn("Every in-scope item meets", result)

    def test_role_changes_keep_edits_and_recheck_material_settings(self):
        self.visit("2", "", "", "y", words="role analyst")
        self.visit(words="task refinement -w SDX")
        self.visit(words="triage -w SDX")
        path = next(Path().glob("refine_SDX*.md"))
        path.write_text(path.read_text(encoding="utf8").replace("\ntitle:", "\ntitle: Confirm routing rules"),
                        encoding="utf8")
        original = path.read_bytes()
        with patch("core.writes.execute") as writer:
            for change in (None, "back", "usual", "expired"):
                if change == "back":
                    self.visit("y", words="role back")
                if change == "usual":
                    self.visit("3", "y", words="role developer")
                if change == "expired":
                    self.settings(acting_role="analyst 2020-01-01 2020-01-02")
                text = self.visit("1", "yes", "n", words="task drafts")
                self.assertIn("Would PUT", text)
                self.assertIn("Confirm routing rules", text)
                self.assertEqual(path.read_bytes(), original)
                self.assertIn("Would", self.visit(words="triage -w SDX --apply 1 --dry-run"))
            def approve(_):
                self.settings(perspective="analyst")
                return True
            with patch("core.writes.should_write", side_effect=approve), self.assertRaisesRegex(SystemExit, "changed"):
                self.visit(words="refine -w SDX --apply")
            prior = self.file.read_bytes()
            self.settings(jira=dict(yaml.safe_load(prior)["jira"], api_token="different"))
            with self.assertRaisesRegex(SystemExit, "configuration"):
                self.visit(words="refine -w SDX --apply --yes")
            self.file.write_bytes(prior)
            self.settings(ready=dict(max_points=1))
            with self.assertRaisesRegex(SystemExit, "configuration"):
                self.visit(words="refine -w SDX --apply --yes")
            writer.assert_not_called()


class Periods(Journey):
    meeting = "task meeting -w SDX --audience pm --for Board"
    report = "task report -w SDX --audience pm --format both"

    def test_overdue_sprint_choice_cancel_return_and_reopen(self):
        self.assertIn("past its planned end", self.visible(words="task scrum -w SDX"))
        self.assertIn("past its planned end", self.visible("2", "q", words=self.report))
        self.assertFalse(list(Path().glob("update_*")))
        self.assertIn("Explicit window", self.visit("2", "", "date", "2026-09-01", words=self.report))
        self.assertFalse(Path("report_state.json").exists())
        result = self.visible("2", "1", words=self.meeting + " --save board")
        self.assertIn("2026-08-27 to 2026-09-10", result)
        self.assertIn("past its planned end", result)
        saved = state.load_checkpoint("private/saved-board.json")
        self.assertEqual(saved["period"], {"kind": "sprint", "sprint_id": 10,
                                         "start": "2026-08-27", "end": "2026-09-10"})
        old = dict(fake_jira._Handler.sprints["1"][0], state="closed")
        new = dict(old, state="active", name="Sprint 43", id=11)
        with patch.dict(fake_jira._Handler.sprints, {"1": [new, old]}):
            output = self.visible(words="brief --reopen board")
            self.assertIn("Sprint 42 | ID 10 | 2026-08-27 to 2026-09-10 | Closed in Jira", output)
            self.assertNotIn("Sprint 43", output)
            old["endDate"] = "2026-09-09"
            with self.assertRaisesRegex(SystemExit, "changed"):
                self.visit(words="brief --reopen board")
        with patch.dict(fake_jira._Handler.sprints, {"1": [new]}), self.assertRaises(SystemExit):
            self.visit(words="brief --reopen board")
        self.assertFalse(list(Path("briefs").glob("*.json")))

    def test_current_ambiguous_undated_and_legacy(self):
        now = dt.date.today()
        row = dict(id=11, name="Review", state="active", start=str(now), end=str(now))
        self.assertIn("Current", window.currency(row))
        with patch("core.sources.fetch_sprints", return_value=[row]):
            self.assertIn("Current by Jira", self.visible("2", "1", words=self.report))
        with patch("core.sources.fetch_sprints", return_value=[row, dict(row, id=12)]):
            self.assertIn("Which Jira Sprint", self.visit("2", "q", words=self.report))
            with self.assertRaisesRegex(SystemExit, "ambiguous"):
                self.visit(words=self.report + " --sprint open")
        for rows in ([], [dict(row, end=None)], [dict(row, state="closed")]):
            with patch("core.sources.fetch_sprints", return_value=rows):
                self.assertIn("could not be verified", self.visit("2", "q", words=self.meeting))
        self.visit(words=self.meeting + " --since 2026-02-01 --save older")
        path = Path("private/saved-older.json")
        self.assertIn("since 2026-02-01", self.visit(words="brief --reopen older"))
        data = state.load_checkpoint(path)
        data.pop("period")
        state.save_state(path, data)
        self.assertIn("No Sprint assumed", self.visit(words="brief --reopen older"))


class LocalDrafts(Journey):
    report = "task report -w SDX --audience pm --format both --period comparison"
    meeting = "task meeting -w SDX --audience pm --for Board --period comparison"

    def test_unusable_catalogue_and_recovery(self):
        Path("drafts").write_text("existing")
        for task in (self.report, self.meeting):
            with self.assertRaisesRegex(SystemExit, "storage"):
                self.visit(words=task)
        self.assertFalse(Path("report_state.json").exists())
        self.assertFalse(list(Path("briefs").glob("*.json")))
        self.assertEqual(Path("drafts").read_text(), "existing")
        Path("drafts").rename("prior")
        self.assertIn("comparison saved", self.visit(words=self.report))
        self.assertIn("Brief written", self.visit(words=self.meeting))
        cfg = config.load_config(self.file)
        self.assertEqual(len(artifacts.catalogue(cfg, {"brief", "report"})), 2)

    def test_failed_registration_preserves_history_existing_pairs_and_retry(self):
        self.visit(words=self.report)
        self.visit(words=self.meeting)
        cfg = config.load_config(self.file)
        checkpoint = Path(brief._state_path(cfg, "Board"))
        paths = [Path("report_state.json"), checkpoint, *Path().glob("update_*"), *Path().glob("brief_*")]
        original = {p: p.read_bytes() for p in paths}
        save = state.save_state
        def failed(path, *args, **kwargs):
            if Path(path).name.startswith("item-"):
                raise OSError()
            return save(path, *args, **kwargs)
        for task in (self.report, self.meeting):
            with patch("core.state.save_state", side_effect=failed), self.assertRaisesRegex(SystemExit, "storage"):
                self.visit(words=task)
        for p, data in original.items():
            self.assertEqual(p.read_bytes(), data)
        self.assertEqual(len(artifacts.catalogue(cfg, {"report", "brief"})), 2)
        for task in (self.report, self.meeting):
            self.visit(words=task)
        for ext in ("json", "md"):
            self.assertEqual(len(list(Path().glob("update_*." + ext))), 3)
        self.assertEqual(len(artifacts.catalogue(cfg, {"report", "brief"})), 4)

    def test_interrupted_json_never_registers_a_pair(self):
        self.visit(words=self.report)
        prior = Path("report_state.json").read_bytes()
        from core import output
        write = output.required_file
        def interrupt(path, checkpoint):
            if path.endswith(".json"):
                raise KeyboardInterrupt
            return write(path, checkpoint)
        with patch("core.output.required_file", side_effect=interrupt):
            result = self.visit(words=self.report)
        self.assertIn("Inspect any retained output", result)
        self.assertNotIn("Done. Report", result)
        self.assertEqual(Path("report_state.json").read_bytes(), prior)
        self.assertEqual(len(artifacts.catalogue(config.load_config(self.file), {"report"})), 1)
        self.visit(words=self.report)
        self.assertEqual(len(list(Path().glob("update_*.json"))), 2)
        self.assertEqual(len(list(Path().glob("update_*.md"))), 3)

    def test_interrupt_and_comparison_conflict(self):
        path = Path("report_state.json")
        self.visit(words=self.report)
        old = path.read_bytes()
        with patch("core.terminal.show", side_effect=KeyboardInterrupt):
            self.assertIn("Draft incomplete", self.visit(words=self.report))
        self.assertEqual(path.read_bytes(), old)
        with patch("core.terminal.show", side_effect=lambda *a: path.write_text('{"another": {}}')):
            with self.assertRaisesRegex(SystemExit, "changed"):
                self.visit(words=self.report)
        self.assertEqual(state.load_checkpoint(path), {"another": {}})
