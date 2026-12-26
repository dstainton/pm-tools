"""Historical activity, current context and local replay against loopback services."""
import datetime as dt
import json
from pathlib import Path
import shlex
from unittest.mock import patch
from urllib.parse import unquote_plus

from commands import today
from core import window
from tests import fake_jira, test_cli_end_to_end as cli
from tests.test_journeys import Journey


class HistoricalSprint(Journey):
    report = "task report -w SDX --sprint id:10 --audience pm --format both --facts"

    def setUp(self):
        super().setUp()
        self.settings(state=dict(shared_path=self.dir, local_path=self.dir),
                      today=dict(state_file=str(Path(self.dir, "today.json"))))
        records = [("early", "2026-08-26"), ("opening", "2026-08-27"),
                   ("eligible", "2026-09-06"), ("closing", "2026-09-10"),
                   ("late", "2026-09-11"), ("winter", "2026-12-18")]
        comments = [dict(cli.comment(0, "Test", name + " comment"),
                         created=day + "T23:59:59.999+0000") for name, day in records]
        self.issues["APS-10"].update(sprint="10", updated=comments[-1]["created"], comments=comments)
        self.issues["APS-1"]["created"] = "2026-12-16"
        self.issues["APS-11"].update(sprint=None, created="2026-12-16", summary="Winter backlog")
        self.issues["APS-912"] = dict(self.issues["APS-11"], key="APS-912",
                                      created="2026-09-10", summary="Closing backlog", story_points=None)
        fake_jira._Handler.backlog.append(self.issues["APS-912"])
        pages = [dict(cli.pages()[0], id=str(7000 + i), title=name + " document", when=day)
                 for i, (name, day) in enumerate(records)]
        closed = dict(fake_jira._Handler.sprints["1"][0], state="closed")
        for change in (patch.object(fake_jira._Handler, "pages", pages),
                       patch.dict(fake_jira._Handler.sprints, {"1": [closed]})):
            change.start()
            self.addCleanup(change.stop)
        self.checkpoints = {Path("report_state.json"): '{"SDX":{"_ran_at":"2026-12-17"}}',
                            Path("changes.json"): '{"_through":"2026-12-17","_sprint_goals":{"10":"Old"}}'}
        for path, content in self.checkpoints.items():
            path.write_text(content)
        self.jira.calls.clear()

    def assert_activity(self, text, comments=True):
        for name in ("opening", "eligible", "closing"):
            self.assertIn(name + " document", text)
            if comments:
                self.assertIn(name + " comment", text)
        for name in ("early", "late", "winter"):
            self.assertNotIn(name + " document", text)
            self.assertNotIn(name + " comment", text)

    def assert_read_only(self):
        for path, content in self.checkpoints.items():
            self.assertEqual(path.read_text(), content)
        self.assertEqual(list(Path().glob("changes.json.*")), [])
        for method, path, *_ in self.jira.calls:
            self.assertTrue(method == "GET" or (method == "POST" and "search/jql" in path), path)

    def test_report_and_local_replay(self):
        output = self.visit(words=self.report)
        text = next(Path().glob("update_*.md")).read_text(encoding="utf8")
        self.assert_activity(text, comments=False)
        self.assertNotIn("pm report", text)
        self.assertNotIn(self.dir, text)
        membership = [line for line in text.splitlines() if "In this Sprint" in line]
        self.assertIn("APS-10", str(membership))
        self.assertNotIn("APS-1]", str(membership))
        self.assertIn("Roadmap context", text)
        command = next(line for line in output.splitlines() if line.startswith("  pm --config")
                       and "--sources full" in line)
        self.visit(words=shlex.split(command)[1:])
        self.assertEqual(len(list(Path().rglob("update_*.json"))), 2)
        for path in Path().rglob("update_*.json"):
            raw = path.read_text(encoding="utf8")
            self.assert_activity(raw)
            data = json.loads(raw)
            self.assertEqual(data["audience"], "pm")
            self.assertEqual(data["window"]["sprint_id"], 10)
            streams = [ws for p in data["products"] for ws in p["workstreams"]]
            self.assertEqual([ws["abbrev"] for ws in streams], ["SDX"])
            items = [item for epic in streams[0]["epics"] for item in epic["items"]]
            self.assertEqual([i["key"] for i in items if i["sprint_member"]], ["APS-10"])
        self.assertTrue(any("| Epic | Item |" in p.read_text(encoding="utf8")
                            for p in Path().rglob("update_*.md")))
        self.assert_read_only()

    def test_catch_up_and_meeting(self):
        text = self.visible(words="task changes -w SDX,ITK --sprint id:10")
        self.assert_activity(text, comments=False)
        self.assertIn("Closing backlog", text)
        self.assertNotIn("Winter backlog", text)
        self.assertNotIn("New Epics", text)
        self.assertNotIn("Sprint Goal changed", text)
        self.assert_activity(self.visible(words="task meeting -w SDX --sprint id:10 --audience pm --for Board --facts"))
        queries = unquote_plus(str(self.jira.calls))
        self.assertIn('created < "2026-09-11"', queries)
        self.assertIn("lastmodified < '2026-09-11'", queries)
        self.assert_read_only()

    def test_inference_sees_only_dated_activity(self):
        self.visit(words="report -w SDX --sprint id:10 --audience pm")
        prompts = str([call[2] for call in self.jira.calls if "chat/completions" in call[1]])
        self.assert_activity(prompts)
        self.assertIn("historical status", prompts)

    def test_missing_timestamps_and_incomplete_threads(self):
        self.issues["APS-10"]["updated"] = None
        self.issues["APS-10"]["comments"].insert(0, dict(created="unknown", body="undated comment"))
        self.settings(pages={"max_pages": 2})
        output = self.visible(words=self.report)
        self.assertIn("coverage incomplete", output)
        raw = next(Path().glob("update_*.json")).read_text(encoding="utf8")
        self.assertNotIn("undated comment", raw)
        self.assertIn("eligible comment", raw)
        self.assertIn("Source coverage incomplete", raw)
        self.assert_read_only()

    def test_relative_storage_offers_guidance_only(self):
        self.settings(state=dict(local_path=".", shared_path="."))
        output = self.visit(words=self.report)
        self.assertNotIn("--sources full", output)
        self.assertIn("keep this profile", output)
        self.assert_read_only()

    def test_other_audiences_keep_period_and_recipient_privacy(self):
        for audience in ("work", "developer", "analyst", "service-designer", "partner", "leadership"):
            self.visit(words=self.report.replace("audience pm", "audience " + audience))
        for path in [*Path().glob("*.md"), *Path().glob("update_*.json")]:
            text = path.read_text(encoding="utf8")
            self.assertIn("2026-09-10", text)
            for phrase in ("late document", "winter document", "winter comment", "pm metrics",
                           "pm report", "--config", self.dir):
                self.assertNotIn(phrase, text)
        self.assert_read_only()

    def test_ambiguous_metrics_do_not_choose_the_first_sprint(self):
        first = dict(fake_jira._Handler.sprints["1"][0], state="active")
        with patch.dict(fake_jira._Handler.sprints, {"1": [first, dict(first, id=22)]}):
            screen = self.visible(words="metrics --sprint -w SDX")
        self.assertIn("multiple open Sprints", screen)
        self.assertNotIn("Ship certificate rotation", screen)
        self.assertNotIn("pm metrics", screen)

    def test_currency_and_uncertain_goals(self):
        date = dt.date(2026, 12, 19)
        row = dict(name="Sprint 42", start="2026-08-27", end="2026-09-10", state="active")
        for sprint, expected in ((row, "Still open in Jira"), (dict(row, state="future"), "Future in Jira"),
                                 (dict(row, state="closed"), "Closed in Jira"),
                                 (dict(row, end=None), "dates unverified"),
                                 (dict(row, end=str(date)), "Current by Jira")):
            bundle = dict(sprints=[sprint], open_items=[], products=1, moved=[], ready_gaps=[], opts={"max_moved": 5})
            text = today.render_screen(bundle, [], ([], 0), today=date)
            self.assertIn(expected, text)
            self.assertNotIn("Sprint ended", text)
            if sprint == row:
                self.assertIn("Planned end 2026-09-10 was 100 days ago", text)
            if window.calendar_state(sprint, date) != "current":
                self.assertIn("Confirm the current goal", text)
        bundle["sprints"] *= 2
        text = today.render_screen(bundle, [], ([], 0), today=date)
        self.assertNotIn("Not started:", text)
