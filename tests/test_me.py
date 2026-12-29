"""`pm me`: a snapshot, a window summary, and the colleague gate."""

import datetime as dt
import os
import tempfile
import unittest
from argparse import Namespace
from unittest.mock import patch

from commands import me


class _Today(dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 9, 28)


def _cfg(role="developer"):
    return {
        "role": role,
        "jira": {"project": "APS", "base_url": "https://example.atlassian.net"},
        "workstreams": [{
            "name": "Secure Data Exchange",
            "abbrev": "SDX",
            "components": ["Secure Data Exchange"],
        }],
    }


def _open_issues():
    return [
        {
            "key": "APS-2",
            "summary": "In the stream",
            "status": "In Progress",
            "status_category": "indeterminate",
            "issuetype": "Story",
            "components": ["Secure Data Exchange"],
            "updated": "2026-09-27T00:00:00.000+0000",
            "labels": [],
        },
        {
            "key": "APS-3",
            "summary": "No component",
            "status": "To Do",
            "status_category": "new",
            "issuetype": "Story",
            "components": [],
            "updated": "2026-09-01T00:00:00.000+0000",
            "labels": [],
        },
    ]


def _finished():
    return [{
        "key": "APS-9",
        "summary": "Shipped",
        "resolutiondate": "2026-09-20T12:00:00Z",
        "status": "Done",
        "status_category": "done",
        "issuetype": "Story",
        "components": ["Secure Data Exchange"],
        "updated": "2026-09-20T00:00:00.000+0000",
        "comments": ["2026-09-20 Dana: shipped"],
    }]


class MeTests(unittest.TestCase):
    def _args(self, folder, **overrides):
        values = dict(who=None, since=None, days=None, sprint=None, summary=False,
                      audience=None, out=folder)
        values.update(overrides)
        return Namespace(**values)

    def test_same_day_update_has_no_negative_age(self):
        updated = dt.datetime(2026, 9, 28, 14).astimezone()
        self.assertEqual(me._days_since({"updated": updated.isoformat()}, _Today.today()), 0)

    def test_snapshot_lists_open_work_and_skips_memory_and_the_model(self):
        calls = []

        def detailed(_jira, jql):
            calls.append(jql)
            return _open_issues()

        with tempfile.TemporaryDirectory() as folder, \
                patch("commands.me.dt.date", _Today), \
                patch("commands.me.sources.fetch_jira_detailed", side_effect=detailed), \
                patch("commands.me.sources.fetch_jira_keys", return_value=["APS-2"]), \
                patch("commands.me.sources.fetch_active_sprints", return_value=[{
                    "name": "Sprint 139", "goal": "Ship the export", "id": 139}]), \
                patch("core.state.save_state") as save, \
                patch("core.model.call_model") as model:
            me.run(_cfg(), self._args(folder))
            model.assert_not_called()
            save.assert_not_called()
            self.assertTrue(any("currentUser()" in jql for jql in calls))
            self.assertTrue(any("statusCategory != Done" in jql for jql in calls))
            path = os.path.join(folder, "me_snapshot_2026-09-28.md")
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        self.assertIn("No direct component match", text)
        self.assertIn("APS-3", text)
        self.assertIn("APS-2", text)
        self.assertIn("Sprint 139", text)
        self.assertIn("Ship the export", text)
        self.assertIn("Snapshot.", text)

    def test_a_sprint_summary_and_a_day_window_leave_memory_alone(self):
        def detailed(_jira, jql, **options):
            if "statusCategory = Done" in jql:
                return _finished()
            return _open_issues()

        def sprints(_jira, _project, states=None):
            return [{
                "id": 139, "name": "Sprint 139", "state": "active",
                "start": "2026-09-15", "end": "2026-09-28",
            }]

        with tempfile.TemporaryDirectory() as folder, \
                patch("commands.me._utc_today", _Today.today), \
                patch("commands.me.sources.fetch_jira_detailed", side_effect=detailed), \
                patch("core.sources.fetch_sprints", side_effect=sprints), \
                patch("commands.me.comments.attach") as attach, \
                patch("core.state.save_state") as save:
            me.run(_cfg(), self._args(folder, sprint="open"))
            attach.assert_called()
            self.assertTrue(attach.call_args.kwargs.get("author"))
            save.assert_not_called()
            path = os.path.join(folder, "me_summary_139_2026-09-28.md")
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        self.assertIn("Finished", text)
        self.assertIn("APS-9", text)
        self.assertIn("Still open", text)
        self.assertIn("APS-2", text)
        self.assertIn("Dana", text)

        with tempfile.TemporaryDirectory() as folder, \
                patch("commands.me._utc_today", _Today.today), \
                patch("commands.me.sources.fetch_jira_detailed", side_effect=detailed) as fetch, \
                patch("commands.me.comments.attach"), \
                patch("core.state.save_state") as save:
            me.run(_cfg(), self._args(folder, days=14))
            save.assert_not_called()
            joined = " ".join(call.args[1] for call in fetch.call_args_list)
            self.assertIn('resolved >= "2026-09-13"', joined)
            with open(os.path.join(folder, "me_summary_2026-09-14_2026-09-28.md"),
                      encoding="utf-8") as fh:
                text = fh.read()
        self.assertIn("Finished", text)
        self.assertIn("Still open", text)

    def test_who_resolves_for_pm_and_is_refused_for_work(self):
        def detailed(_jira, jql):
            self.assertIn('assignee = "abc"', jql)
            return _open_issues()

        with tempfile.TemporaryDirectory() as folder, \
                patch("commands.me.dt.date", _Today), \
                patch("commands.me.sources.fetch_jira_detailed", side_effect=detailed), \
                patch("commands.me.sources.fetch_jira_keys", return_value=[]), \
                patch("commands.me.sources.fetch_active_sprints", return_value=[]), \
                patch("commands.me.sources.resolve_assignee",
                      return_value={"accountId": "abc", "displayName": "A. Lee"}):
            me.run(_cfg("pm"), self._args(folder, who="A. Lee"))
            with open(os.path.join(folder, "me_snapshot_2026-09-28.md"),
                      encoding="utf-8") as fh:
                self.assertIn("# A. Lee's work", fh.read())

        with self.assertRaises(SystemExit) as caught:
            me.run(_cfg("developer"), self._args(folder, who="A. Lee"))
        self.assertIn("product manager", str(caught.exception))

        calls = []

        def own(_jira, jql):
            calls.append(jql)
            return []

        with tempfile.TemporaryDirectory() as folder, \
                patch("commands.me.dt.date", _Today), \
                patch("commands.me.sources.fetch_jira_detailed", side_effect=own), \
                patch("commands.me.sources.fetch_jira_keys", return_value=[]), \
                patch("commands.me.sources.fetch_active_sprints", return_value=[]):
            me.run(_cfg("developer"), self._args(folder))
        self.assertTrue(any("currentUser()" in jql for jql in calls))


if __name__ == "__main__":
    unittest.main()


class ScopeTests(unittest.TestCase):
    def test_scoped_window_and_ambiguity(self):
        from pathlib import Path
        cfg = _cfg()
        cfg["products"] = [dict(abbrev="P", project="ALT")]
        ws = cfg["workstreams"][0]
        ws.update(product="P", abbrev="WT", _membership="project = ALT")
        cfg["_workstreams"] = [ws]
        sprint = dict(id=19, state="active", name="ALT Sprint", start="2026-12-14", end="2026-12-28")
        with tempfile.TemporaryDirectory() as folder, patch("core.sources.fetch_sprints", return_value=[sprint]) as sp, \
                patch("commands.me.sources.fetch_jira_detailed", return_value=[]) as fetch, \
                patch("commands.me.comments.attach"), patch("commands.me.workstreams.selected_membership", return_value="project = ALT"):
            for select in (dict(workstream="WT", sprint="open"), dict(product="P", summary=True),
                           dict(workstream="WT", sprint="19")):
                sp.reset_mock()
                me.run(cfg, MeTests()._args(folder, **select))
                self.assertEqual([c.args[1] for c in sp.call_args_list], ["ALT"])
                query = fetch.call_args.args[1]
                self.assertIn("ALT", query)
                self.assertIn('resolved >= "2026-12-13"', query)
                self.assertIn("ALT Sprint", next(Path(folder).glob("*.md")).read_text(encoding="utf-8"))
            for rows in ([], [sprint, dict(sprint, id=20, name="Other")]):
                sp.return_value = rows
                fetch.reset_mock()
                with self.assertRaises(SystemExit):
                    me.run(cfg, MeTests()._args(folder, workstream="WT", sprint="open"))
                fetch.assert_not_called()

    def test_card_markers_and_personal_rules(self):
        from commands import daily
        from core import sources, blocked
        cfg = _cfg()
        cfg["blocked"] = dict(statuses=["Waiting"], labels=["hold"])
        ws = cfg["workstreams"][0]
        rows = [{"key": "APS-2", "fields": {"status": {"name": "Unblocked"}, "labels": ["hold"]}}]
        with patch("core.sources.search_issues", return_value=rows) as search:
            cards = sources.fetch_jira_cards(cfg["jira"], "query")
            self.assertIn("labels", search.call_args.kwargs["fields"])
        self.assertTrue(blocked.is_blocked(cards[0], cfg))
        self.assertTrue(blocked.is_blocked({"status": "Waiting"}, cfg))
        self.assertTrue(blocked.is_blocked({"status": "Blocked"}))
        self.assertFalse(blocked.is_blocked({"status": "Unblocked", "labels": []}))
        self.assertTrue(blocked.unavailable({"status": "Open"}, cfg))
        self.assertFalse(blocked.unavailable({"status": "Open", "labels": []}, cfg))
        text = daily.build_markdown(cfg, [(ws, [], cards)], 1, "workstream")
        self.assertIn("APS-2", text.split("### In progress now")[0])
        issues = _open_issues()
        issues[0]["labels"] = ["hold"]
        issues[1].pop("labels")
        report = me.render_snapshot(cfg, issues, None, _Today.today(), None)
        self.assertIn("1 blocked", report)
        import io
        from contextlib import redirect_stdout
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as shown, \
                patch("core.sources.fetch_jira_detailed", return_value=issues), \
                patch("core.sources.fetch_jira_keys", return_value=[]), \
                patch("core.sources.fetch_active_sprints", return_value=[]):
            me.run(cfg, MeTests()._args(folder))
            for result in (shown.getvalue(), next(Path(folder).glob("*.md")).read_text(encoding="utf-8")):
                self.assertIn("1 blocked", result)
                self.assertIn("blocker check unavailable", result)
        self.assertIn("unavailable", report)
        self.assertFalse(blocked.is_blocked(cards[0], {"blocked": {"statuses": [], "labels": []}}))


class ReportingWindow(unittest.TestCase):
    first = dict(id=138, name="ALT Sprint 7", state="closed", start="2026-06-01", end="2026-06-14")
    second = dict(id=905, name="ALT Sprint 138", state="closed", start="2026-12-14", end="2026-12-28")

    def select(self, token, rows):
        from core import window
        with patch("core.sources.fetch_sprints", return_value=rows) as lookup:
            result = window.resolve(_cfg(), Namespace(sprint=token), projects=["ALT"], strict_sprint=True)
            self.assertEqual(lookup.call_args.args[1], "ALT")
            return result["sprint_id"]

    def test_collision(self):
        from core.window import WindowError
        for rows in ([self.first, self.second], [self.second, self.first]):
            with self.subTest(rows=rows), self.assertRaisesRegex(WindowError, "ambiguous.*id:138.*id:905"):
                self.select("138", rows)
        for token, expected in [("id:138", 138), ("name:ALT Sprint 138", 905),
                                ("ALT Sprint 138", 905), ("7", 138), ("905", 905), ("last", 905)]:
            with self.subTest(token=token):
                self.assertEqual(self.select(token, [self.first, self.second, self.first]), expected)

    def test_last_and_missing_dates(self):
        from core.window import WindowError
        tied = dict(self.first, end=self.second["end"])
        for rows in ([tied, self.second], [self.second, tied], [dict(tied, end=None), self.second]):
            with self.subTest(rows=rows), self.assertRaises(WindowError):
                self.select("last", rows)
        for dates in (dict(start=None), dict(end=None), dict(end="2026-01-01"), dict(end="invalid")):
            with self.subTest(dates=dates), self.assertRaises(WindowError):
                self.select("7", [dict(self.first, **dates)])

    def test_window_evidence(self):
        import io
        from contextlib import redirect_stdout
        from pathlib import Path
        from unittest.mock import Mock
        cfg = _cfg()
        cfg["jira"].update(email="user", api_token="fake")
        cfg["comments"] = {"max_per_issue": 1}
        sprint = dict(self.second, start="2026-12-01", end="2026-12-14", state="active")
        stamps = ["2026-11-30T23:59:59Z", "2026-12-01T00:00:00Z", "2026-12-14T12:00:00Z",
                  "2026-12-14T18:59:59-0500", "2026-12-15T00:00:00Z", "2026-12-17T00:00:00Z"]
        opened = [dict(_open_issues()[0], key=f"ALT-{i}", updated=t) for i, t in enumerate(stamps)]
        finished = [dict(_finished()[0], key=f"DONE-{i}", resolutiondate=t, updated=t) for i, t in enumerate(stamps)]
        def thread(method, url, params, **kwargs):
            response = Mock()
            start = params["startAt"]
            rows = [dict(created=stamps[i], body=f"note-{i}") for i in (5, 4, 3, 0)] if "ALT-5/" in url else []
            response.json.return_value = dict(comments=rows[start:start+2], startAt=start, total=len(rows))
            return response
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as shown, \
                patch("core.sources.fetch_sprints", return_value=[sprint]), \
                patch("core.sources.fetch_jira_detailed", side_effect=[opened, finished]) as fetch, \
                patch("core.sources.send", side_effect=thread), patch("core.state.save_state") as save:
            me.run(cfg, MeTests()._args(folder, summary=True))
            save.assert_not_called()
            saved = next(Path(folder).glob("*.md")).read_text(encoding="utf-8")
            query = fetch.call_args.args[1]
            with self.subTest(query=query):
                self.assertIn('resolved >= "2026-11-30"', query)
                self.assertIn('resolved < "2026-12-16"', query)
            for text in (saved, shown.getvalue()):
                updates = text.upper().split("UPDATED AND STILL OPEN")[1].split("STILL OPEN")[0]
                with self.subTest(activity=updates):
                    self.assertNotIn("ALT-5", updates)
                    self.assertIn("ALT-5", text)
                    for i in range(6):
                        self.assertEqual(f"ALT-{i}" in updates, i in (1, 2, 3))
                        self.assertEqual(f"DONE-{i}" in text, i in (1, 2, 3))
                with self.subTest(notes=text[-130:]):
                    self.assertNotIn("note-5", text)
                    self.assertIn("note-3", text)
                    self.assertNotIn("note-0", text)

    def test_inherited_project_stops_before_search_and_accepts_an_explicit_id(self):
        cfg = _cfg()
        cfg["products"] = [dict(abbrev="P", project="ALT")]
        ws = cfg["workstreams"][0]
        ws.update(product="P", abbrev="WT")
        cfg["_workstreams"] = [ws]
        with tempfile.TemporaryDirectory() as folder, \
                patch("core.sources.fetch_sprints", return_value=[self.second, self.first]) as lookup, \
                patch("core.sources.fetch_jira_detailed", return_value=[]) as fetch, \
                patch("commands.me.workstreams.selected_membership", return_value="project = ALT"):
            with self.assertRaisesRegex(SystemExit, "ambiguous"):
                me.run(cfg, MeTests()._args(folder, workstream="WT", sprint="138"))
            fetch.assert_not_called()
            self.assertEqual(lookup.call_args.args[1], "ALT")
            me.run(cfg, MeTests()._args(folder, workstream="WT", sprint="id:905"))
            self.assertTrue(all("project = ALT" in call.args[1] for call in fetch.call_args_list))
            self.assertIn('resolved < "2026-12-30"', fetch.call_args.args[1])
            self.assertTrue(fetch.call_args.kwargs["include_resolution"])

    def test_real_field_mapping_and_sprint_offset(self):
        from core import sources
        from unittest.mock import Mock
        cfg = dict(_cfg()["jira"], email="mock", api_token="mock", _utc_sprints=True)
        with patch("core.sources._paged_values", side_effect=[
                [{"id": 1}], [{"id": 3, "startDate": "2026-11-30T20:00:00-0500",
                               "endDate": "2026-12-15T01:00:00+0200"}]]):
            sprint, = sources.fetch_sprints(cfg, "ALT")
            self.assertEqual((sprint["start"], sprint["end"]), ("2026-12-01", "2026-12-14"))
        stamp = "2026-12-14T12:00:00Z"
        with patch("core.sources.search_issues", return_value=[dict(key="ALT-1", fields=dict(resolutiondate=stamp))]) as search:
            issue, = sources.fetch_jira_detailed(cfg, "query", include_resolution=True)
            self.assertIn("resolutiondate", search.call_args.kwargs["fields"])
            self.assertEqual(issue["resolutiondate"], stamp)
        from core import comments
        response = Mock()
        response.json.return_value = dict(comments=[{"created": stamp, "body": "visible"}], total=1)
        cfg["_report_limits"] = set()
        issues = [dict(key="ALT-2", updated="2026-12-17"), dict(key="ALT-1", updated=stamp)]
        with patch("core.sources.send", return_value=response) as send:
            comments.attach({"comments": {"max_issues": 1}}, cfg, issues,
                            sources.parse_timestamp("2026-12-01"), before=sources.parse_timestamp("2026-12-15"))
            self.assertEqual(send.call_count, 1)
            self.assertIn("ALT-1", send.call_args.args[1])
            self.assertIn("Jira comments", cfg["_report_limits"])
