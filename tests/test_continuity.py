"""Public command outcomes and retained selections on a disposable profile."""
import datetime as dt
from pathlib import Path
from unittest.mock import patch
import unittest

from commands import tasks
from core import actions, state
from tests.test_journeys import Journey


class Navigation(Journey):
    def test_catalogue_and_offline_routes(self):
        keys = [k for group in tasks.PURPOSES.values() for k in group.split()]
        self.assertEqual(len(keys), 32)
        self.assertCountEqual(keys, tasks.TASKS)
        before = self.file.read_bytes()
        with patch("core.sources.send", side_effect=AssertionError):
            for route in ("", "task", "today --guided"):
                menu = self.visit("", words=route)
                self.assertIn("11. Get help", menu)
                self.assertIn("Enter a number to continue.\n", menu)
            self.assertIn("12. See where", self.visit("m", "", words="task settings"))
            self.assertIn("pm task planning", self.visit("1", "2", "1", words="task help"))
            self.assertIn("Scrum Master", self.visit("3", "4", "", words="role"))
            self.assertIn("Nothing changed", self.visit("", words="role analyst --usual"))
        self.assertEqual(before, self.file.read_bytes())

    def test_explicit_space_and_audience(self):
        with self.assertRaises(SystemExit) as unclaimed:
            self.visit(words="coverage --project=APS")
        self.assertEqual(unclaimed.exception.code, 1)
        with patch("commands.coverage.inspect_project", side_effect=AssertionError), self.assertRaises(SystemExit):
            self.visit(words="coverage --project=UNKNOWN")
        for audience in tasks.AUDIENCES:
            import yaml
            self.visit(audience, "y", words="setup --change audience")
            cfg = yaml.safe_load(self.file.read_bytes())
            self.assertEqual(cfg["role"], audience)
            self.assertEqual(cfg["perspective"], "pm")

    def test_shared_reminder_and_uncertain_attempt(self):
        import requests
        self.visit(words="today -w SDX")
        self.visit(words="triage -w SDX")
        until = dt.date.today() + dt.timedelta(days=6)
        self.visit(words=f"saved actions 1 -w SDX --from-list today --decision later --until {until}")
        shown = self.visit(words="saved actions -w SDX")
        self.assertEqual(shown.count("later until " + str(until)), 2)
        self.visit(words="saved actions 1 -w SDX --from-list triage --decision outstanding")
        with patch("core.writes.execute", side_effect=requests.Timeout) as send:
            with self.assertRaisesRegex(SystemExit, "failed"):
                self.visit(words="do 1 --yes")
            with self.assertRaisesRegex(SystemExit, "attempted"):
                self.visit(words="triage -w SDX --apply 1 --yes")
            send.assert_called_once()


class Retention(unittest.TestCase):
    def test_scoped_rechecks_and_recurrence(self):
        def row(n, key, work="RT"):
            return dict(n=n, key=key, workstream=work, kind="blocked", description="blocked",
                        source=key, verified=True)
        common = dict(actor="account", owner="profile", complete=True, scope=["RT"], date="2026-12-26")
        first = dict(common, actions=[row(17, "APP-1"), row(18, "APP-2"), row(19, "APP-3", "OTHER")])
        def numbered(rows):
            for r in rows:
                r["n"] = next(numbers)
        numbers = iter([20, 21])
        for _ in range(2):
            check = dict(common, actions=[row(1, "APP-4"), row(2, "APP-2")])
            actions.reconcile(first, check, {"APP-1": "clear", "APP-2": "blocked",
                                             "APP-4": "blocked"}, numbered)
            self.assertEqual([r["n"] for r in check["actions"]], [20, 18])
            self.assertEqual(check["retained"]["17"]["status"], "closed")
            self.assertEqual(check["retained"]["19"]["row"], row(19, "APP-3", "OTHER"))
            first = check
        partial = dict(common, actions=[])
        actions.reconcile(first, partial, {}, numbered)
        self.assertEqual(partial["retained"]["18"]["status"], "unverified")
        again = dict(common, actions=[row(1, "APP-1")])
        change = actions.reconcile(partial, again, {"APP-1": "blocked"}, numbered)
        self.assertIn("#17", change["APP-1"])
        self.assertEqual(again["actions"][0]["n"], 21)


class Planning(unittest.TestCase):
    def test_by_epic_and_calendar_week(self):
        from commands import ready

        items = [dict(key=f"APS-{n}", story_points=points, status="Blocked" if n == 2 else "Open",
                      epic="APS-21") for n, points in enumerate([2, 3, 3, 2, None])]
        verdicts = [dict(key=item["key"], ready=n < 3) for n, item in enumerate(items)]
        def done(n):
            return dict(key=f"D-{n}", status_category="done", updated="2026-12-21", story_points=1)
        weeks = ready.delivery_history([[done(n) for n in range(28)], [done(n) for n in range(27, 43)]],
                                       dt.date(2026, 12, 24))
        text = ready.render_plan(dict(jira=dict(base_url="https://example.org")),
                                 [(dict(abbrev="API"), verdicts, items)], weeks)
        self.assertIn("Selection: 5 items | 10 known points | 5 ready points | 1 missing", text)
        self.assertIn("Blocked: 1 items | 3 known points", text)
        self.assertIn("Needs refinement: 2 items | 2 known points", text)
        self.assertIn("Distinct completions: 43", text)
        self.assertEqual([0]*7 + [43], [row["done"] for row in weeks])
