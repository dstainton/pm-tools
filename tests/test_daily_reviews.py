"""Daily review journeys against the same synthetic Jira and private stores as the CLI."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pm
from core import actions, sources, state
from tests.test_journeys import Journey


class AssigneeReviews(Journey):
    def setUp(self):
        super().setUp()
        self.settings(today=dict(state_file="today.json", max_needs_you=10))
        self.issue = self.issues["APS-20"]
        self.issue.update(assignee="Test PM", account_id="test-pm")
        self.inactive = self.issues["APS-11"]
        self.inactive.update(assignee="New name", account_id="test-pm",
                             updated="2021-01-01T00:00:00.000+0000")
        self.advice = {"APS-20": "Review the blocker and the expected resolution date.",
                       "APS-11": "Review progress and decide what to do next."}
        writer = patch("core.writes.execute", return_value={})
        self.send = writer.start()
        self.addCleanup(writer.stop)

    def row(self, route, key="APS-20"):
        saved = state.load_checkpoint(Path(route + ".json"))
        return next(r for r in saved["actions"] if r["key"] == key)

    def test_self_both_routes_and_json(self):
        for command in ("today", "today --all", "triage"):
            route = command.split()[0]
            text = self.visible(words=command)
            for key, advice in self.advice.items():
                self.assertIn(advice, text)
                row = self.row(route, key)
                self.assertIsNone(row["preview"])
                self.assertIn(key, row["url"])
                for op in (["do", "today --do"] if route == "today" else ["triage --apply"]):
                    with self.assertRaisesRegex(SystemExit, advice):
                        self.visit(words=f"{op} {row['n']} --yes")
        self.assertIn("Review only", self.visible(words="saved actions"))
        with redirect_stdout(io.StringIO()) as out:
            pm._main(["today", "--json", "--all"])
        self.assertNotIn("test-pm", out.getvalue())
        rows = [r for r in json.loads(out.getvalue())["actions"] if r["key"] in self.advice]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["preview"] is None for r in rows))
        self.send.assert_not_called()

    def test_equal_names_different_accounts_and_approval(self):
        self.issue["account_id"] = "colleague"
        self.assertIn("ask Test PM for an ETA", self.visible(words="today -w APS"))
        n = self.row("today")["n"]
        self.assertIn("Cancelled", self.visit("n", words=f"do {n}"))
        self.send.assert_not_called()
        self.visit("y", words=f"do {n}")
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[1]["path"], "/rest/api/3/issue/APS-20/comment")

    def test_unassigned_and_missing_evidence(self):
        del self.issue["account_id"]
        for route in ("today", "triage"):
            self.visit(words=f"{route} -w APS")
            self.assertIsNone(self.row(route)["preview"])
            self.assertIn("Check the assignment", self.row(route)["description"])
            with patch.dict(self.issue, assignee=None):
                self.visit(words=f"{route} -w APS")
                self.assertEqual(self.row(route)["preview"]["method"], "POST")
            with patch("core.sources.fetch_myself", return_value={}):
                with patch.dict(self.issue, account_id="other"):
                    self.visit(words=f"{route} -w APS")
                    self.assertIsNone(self.row(route)["preview"])
        self.send.assert_not_called()

    def test_reassignment_before_preview_and_during_approval_after_restart(self):
        for route, op in (("today", "do"), ("triage", "triage --apply")):
            for key, issue in (("APS-20", self.issue), ("APS-11", self.inactive)):
                issue["account_id"] = "other"
                self.visit(words=route)
                row = self.row(route, key)
                self.assertEqual(row["preview"]["method"], "POST")
                command = f"{op} {row['n']}"
                issue["account_id"] = "test-pm"
                with patch("core.writes.preview") as preview, self.assertRaisesRegex(SystemExit, self.advice[key]):
                    self.visit(words=command + " --yes")
                preview.assert_not_called()
                issue["account_id"] = "other"

                def approve(_):
                    issue["account_id"] = "test-pm"
                    return True

                with patch("core.writes.should_write", side_effect=approve) as approval:
                    with self.assertRaisesRegex(SystemExit, self.advice[key]):
                        self.visit(words=command)
                    approval.assert_called_once()
        self.send.assert_not_called()

    def test_shared_scopes_name_change_and_material_change(self):
        self.issue["components"] = ["Secure Data Exchange", "API Platform"]
        self.visit(words="today --all -p IP")
        n = self.row("today")["n"]
        self.assertEqual(set(state.load_checkpoint("today.json")["memberships"]["APS-20"]), {"APS", "SDX"})
        self.visit(words=f"saved actions {n} --from-list today --decision dismiss")
        self.issue["assignee"] = "Renamed"
        for scope in ("APS", "SDX"):
            self.visit(words="today -w " + scope)
            self.assertEqual(self.row("today")["n"], n)
            self.assertIn("dismiss", self.visit(words="saved actions -w " + scope))
        self.issue["account_id"] = "another"
        self.visit(words="today -w APS")
        self.assertNotEqual(self.row("today")["n"], n)
        self.send.assert_not_called()

    def test_missing_malformed_and_conflicting_assignment(self):
        cfg = dict(base_url="https://example.test", _proposal_fields=True, _readiness=True)
        rows = sources.fetch_jira_detailed(cfg, "", raw_issues=[
            dict(key="APS-20", fields=f) for f in ({}, {"assignee": "unexpected"},
                                                  {"assignee": {"accountId": "other"}},
                                                  {"assignee": {"accountId": "test-pm"}})])
        for row in rows:
            row["_actor"] = actions.account("test-pm")
        for row in rows[:2]:
            self.assertEqual(row["assignee"], "Assignment unknown")
            self.assertIsNone(row["_assignment"])
        actions.reconcile_assignments(rows[2:])
        for row in rows:
            self.assertIn("Check the assignment", actions.follow_up("blocked", row))

    def test_guided_and_cached_review(self):
        for words, answers in (("today --guided", ("day", "APS", "")), ("task triage -w APS", ("1",))):
            self.assertIn(self.advice["APS-20"], self.visible(*answers, words=words))
        cached = self.visible(words="today --cached -w APS")
        self.assertIn("Review only", cached)
        self.assertNotIn("--dry-run", cached)
        self.send.assert_not_called()
