"""pm changes: catch-up facts, memory, and progress."""

import datetime as dt
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from commands import changes
from core import metrics, progress


TODAY = dt.date(2026, 12, 1)
START = dt.date(2026, 11, 24)
SPRINT = {"id": 10, "name": "Sprint 42", "goal": "Ship the export",
          "start": "2026-11-20", "state": "active"}


def issue(key, created, summary="Work", sprint_to=None, sprint_from=None,
          when=None, issuetype="Story", epic="APS-1", points=3):
    transitions = []
    if sprint_to is not None or sprint_from is not None:
        transitions.append({
            "field": "sprint",
            "from": sprint_from or "",
            "to": sprint_to or "",
            "from_id": "",
            "to_id": "",
            "when": (when or created).isoformat(),
        })
    return {
        "key": key,
        "summary": summary,
        "url": f"https://example.test/browse/{key}",
        "created": created.isoformat(),
        "issuetype": issuetype,
        "epic": epic,
        "story_points": points,
        "transitions": transitions,
    }


class SprintWindowTests(unittest.TestCase):
    def test_window_splits_created_pulled_and_left(self):
        old = issue("APS-OLD", dt.date(2026, 1, 1))
        created = issue("APS-NEW", dt.date(2026, 11, 30), sprint_to="Sprint 42")
        pulled = issue("APS-PULL", dt.date(2026, 1, 1), sprint_to="Sprint 42",
                       when=dt.date(2026, 11, 30))
        left = issue("APS-LEFT", dt.date(2026, 1, 1), sprint_from="Sprint 42",
                     when=dt.date(2026, 11, 28))
        found = metrics.sprint_window_changes(
            [old, created, pulled, left], SPRINT, START, TODAY)
        self.assertEqual(found["created"], ["APS-NEW"])
        self.assertEqual(found["pulled"], ["APS-PULL"])
        self.assertEqual(found["left"], ["APS-LEFT"])

    def test_the_open_sprint_is_not_all_new(self):
        old = issue("APS-OLD", dt.date(2026, 1, 1), summary="Already there")
        new = issue("APS-NEW", dt.date(2026, 11, 30), summary="Just filed")
        grouped = changes.commitment_changes(
            [old, new], SPRINT, START, TODAY, ["APS-OLD", "APS-NEW"])
        self.assertEqual([row["key"] for row in grouped["created"]], ["APS-NEW"])
        self.assertEqual(grouped["pulled"], [])
        self.assertEqual(grouped["left"], [])


class RecordTests(unittest.TestCase):
    def test_open_decision_waits_and_is_not_repeated(self):
        entry = {"type": "decision", "change": "new", "title": "Keep the log",
                 "status": "Proposed", "url": "https://example.test/pages/1",
                 "summary": "Keep seven years."}
        self.assertEqual(changes.classify_record(entry), "waiting")
        text = changes.render({
            "label": "last 7 days",
            "generated": "2026-12-01",
            "waiting": [{"workstream": "SDX", "text": changes.record_sentence(entry, "waiting")}],
            "records": [],
            "pages": [],
            "created": [], "pulled": [], "left": [], "goal_changes": [],
            "epics": [], "demand": [], "demand_count": 0,
            "no_epic": 0, "no_estimate": 0, "unclaimed": 0,
        })
        self.assertEqual(text.count("Keep the log"), 1)
        self.assertIn("## Waiting on you", text)
        self.assertNotIn("## The record", text)
        self.assertIn("Proposed", text)

    def test_missing_status_is_a_record_not_waiting(self):
        entry = {"type": "decision", "change": "new", "title": "Untitled",
                 "status": "", "url": ""}
        self.assertEqual(changes.classify_record(entry), "record")
        self.assertIn("Status not recorded", changes.record_sentence(entry, "record"))

    def test_reword_is_not_a_record_change(self):
        entry = {"type": "decision", "change": "changed", "title": "Keep the log",
                 "status": "Accepted", "status_was": "Accepted"}
        self.assertIsNone(changes.classify_record(entry))

    def test_a_reworded_decision_is_a_page_and_a_reworded_risk_is_silent(self):
        waiting, records, pages, seen = [], [], [], set()
        changes._take_record(
            {"type": "decision", "change": "changed", "title": "Keep the log",
             "status": "Accepted", "status_was": "Accepted", "page_id": "1",
             "url": "https://example.test/1"},
            "SDX", {}, {}, {}, waiting, records, pages, seen)
        self.assertEqual(waiting, [])
        self.assertEqual(records, [])
        self.assertIn("Changed decision", pages[0]["text"])
        changes._take_record(
            {"type": "risk", "change": "changed", "title": "Cutoff",
             "status": "Open", "status_was": "Open", "page_id": "2", "high": False},
            "SDX", {}, {}, {}, waiting, records, pages, seen)
        self.assertEqual(len(pages), 1)
        self.assertEqual(records, [])

    def test_an_unknown_estimate_field_is_not_a_missing_estimate(self):
        self.assertFalse(changes._no_estimate({"story_points": None}, False))
        self.assertTrue(changes._no_estimate({"story_points": None}, True))

    def test_accepted_decision_and_high_risk(self):
        accepted = {"type": "decision", "change": "changed", "title": "Keep the log",
                    "status": "Accepted", "status_was": "Proposed"}
        self.assertEqual(changes.classify_record(accepted), "record")
        self.assertIn("Was Proposed, now Accepted",
                      changes.record_sentence(accepted, "record"))
        risk = {"type": "risk", "change": "changed", "title": "Cutoff",
                "status": "Open", "status_was": "Open", "high": True,
                "was_high": False}
        self.assertEqual(changes.classify_record(risk), "waiting")
        self.assertIn("Was not high", changes.record_sentence(risk, "waiting"))

    def test_new_adr_is_a_record(self):
        entry = {"type": "adr", "change": "new", "title": "Use the queue",
                 "status": "Proposed"}
        self.assertEqual(changes.classify_record(entry), "record")

    def test_quiet_morning_has_status_and_no_empty_groups(self):
        text = changes.render({
            "label": "since 2026-11-20",
            "generated": "2026-12-01",
            "waiting": [], "records": [], "pages": [],
            "created": [], "pulled": [], "left": [], "goal_changes": [],
            "epics": [], "demand": [], "demand_count": 0,
            "no_epic": 0, "no_estimate": 0, "unclaimed": 0,
        })
        self.assertIn("Nothing changed in the checked period.", text)
        self.assertEqual([line for line in text.splitlines() if line.startswith("## ")], ["## Catch-up status"])
        self.assertNotIn("0 pages", text)


def _cfg(folder):
    ws = {"name": "Secure Data Exchange", "abbrev": "SDX",
          "components": ["Secure Data Exchange"], "project": "APS"}
    other = {"name": "API Platform", "abbrev": "APS",
             "components": ["API Platform"], "project": "APS"}
    return {
        "jira": {"project": "APS", "base_url": "https://example.test",
                 "story_points_field": "customfield_10016"},
        "workstreams": [ws, other],
        "_workstreams": [ws, other],
        "membership": {"by": "component", "epic_types": ["Epic"],
                       "inherit_from_parent": True},
        "pages": {"enabled": False},
        "comments": {"report_days": 7},
        "state": {"local_path": folder},
        "output": {"directory": folder},
    }


class GatherTests(unittest.TestCase):
    def _keys(self, cfg, jql):
        text = jql.lower()
        if "opensprints" in text:
            return ["APS-OLD", "APS-NEW"]
        if "sprint is empty" in text:
            return ["APS-BACK"]
        if "futuresprints" in text:
            return ["APS-FUT"]
        if "statuscategory" in text:
            return ["APS-NEW", "APS-BACK", "APS-FUT", "APS-LONE"]
        return []

    def _detailed(self, cfg, jql):
        return [
            issue("APS-EPIC", dt.date(2026, 11, 28), summary="Audit export",
                  issuetype="Epic", epic=None, points=None),
            issue("APS-BACK", dt.date(2026, 11, 28), summary="No parent",
                  epic=None, points=None),
            issue("APS-FUT", dt.date(2026, 11, 29), summary="Later",
                  epic="APS-EPIC", points=None),
            issue("APS-OK", dt.date(2026, 11, 29), summary="Estimated",
                  epic="APS-EPIC", points=5),
        ]

    def _history(self, cfg, jql):
        return [
            issue("APS-OLD", dt.date(2026, 1, 1), summary="Already there"),
            issue("APS-NEW", dt.date(2026, 11, 30), summary="Just filed"),
            issue("APS-PULL", dt.date(2026, 1, 1), summary="Brought in",
                  sprint_to="Sprint 42", when=dt.date(2026, 11, 30)),
            issue("APS-LEFT", dt.date(2026, 1, 1), summary="Taken out",
                  sprint_from="Sprint 42", when=dt.date(2026, 11, 28)),
        ]

    def test_gather_splits_sprint_demand_and_unclaimed(self):
        cfg = _cfg(tempfile.gettempdir())
        window = {"start": START, "end": TODAY, "explicit": False, "label": "last 7 days"}
        with patch("commands.changes.sources.fetch_sprints", return_value=[SPRINT]), \
                patch("commands.changes.sources.fetch_jira_history", side_effect=self._history), \
                patch("commands.changes.sources.fetch_jira_keys", side_effect=self._keys), \
                patch("commands.changes.sources.fetch_jira_detailed", side_effect=self._detailed):
            payload = changes.gather(cfg, window, {})
        self.assertEqual([row["key"] for row in payload["created"]], ["APS-NEW", "APS-NEW"])
        # Two workstreams each report the same mocked history.
        self.assertEqual(sorted({row["key"] for row in payload["created"]}), ["APS-NEW"])
        self.assertIn("APS-PULL", [row["key"] for row in payload["pulled"]])
        self.assertIn("APS-LEFT", [row["key"] for row in payload["left"]])
        self.assertNotIn("APS-OLD", [row["key"] for row in payload["created"]])
        self.assertIn("APS-EPIC", [row["key"] for row in payload["epics"]])
        listed = {row["key"] for row in payload["demand"]}
        self.assertIn("APS-BACK", listed)
        self.assertIn("APS-FUT", listed)
        self.assertNotIn("APS-OK", listed)
        self.assertGreaterEqual(payload["demand_count"], 2)
        self.assertGreaterEqual(payload["unclaimed"], 1)
        text = changes.render(payload)
        self.assertIn("SDX:", text)
        self.assertIn("APS:", text)
        self.assertIn("No Epic", text)
        self.assertIn("No estimate", text)
        self.assertIn("Future sprint", text)
        self.assertIn("Without a matching workstream", text)
        self.assertIn(f"{payload['unclaimed']} new issues match no workstream.", text)
        self.assertEqual(text.count("Audit export"), 2)

    def test_another_workstream_is_not_called_unclaimed(self):
        cfg = _cfg(tempfile.gettempdir())
        cfg["_workstreams"] = cfg["_workstreams"][:1]
        window = {"start": START, "end": TODAY, "explicit": True, "label": "last 7 days"}

        def keys(cfg, jql):
            text = jql.lower()
            if "statuscategory" in text:
                return ["APS-8", "APS-99"]
            if "api platform" in text and "created >=" in text:
                return ["APS-99"]
            return []

        with patch("commands.changes.sources.fetch_sprints", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_history", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_keys", side_effect=keys), \
                patch("commands.changes.sources.fetch_jira_detailed", return_value=[]):
            payload = changes.gather(cfg, window, {})
        self.assertEqual(payload["unclaimed"], 1)

    def test_goal_change_needs_a_stored_goal(self):
        cfg = _cfg(tempfile.gettempdir())
        window = {"start": START, "end": TODAY, "explicit": False, "label": "since last run"}
        previous = {"_through": "2026-11-24", "_sprint_goals": {"10": "Old goal"}}
        with patch("commands.changes.sources.fetch_sprints", return_value=[SPRINT]), \
                patch("commands.changes.sources.fetch_jira_history", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_keys", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_detailed", return_value=[]), \
                patch("core.workstreams.sources.fetch_jira_keys", return_value=[]):
            payload = changes.gather(cfg, window, previous)
        self.assertEqual(payload["goal_changes"][0]["goal"], "Ship the export")
        with patch("commands.changes.sources.fetch_sprints", return_value=[SPRINT]), \
                patch("commands.changes.sources.fetch_jira_history", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_keys", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_detailed", return_value=[]), \
                patch("core.workstreams.sources.fetch_jira_keys", return_value=[]):
            first = changes.gather(cfg, window, {})
        self.assertEqual(first["goal_changes"], [])
        self.assertEqual(first["sprint_goals"]["10"], "Ship the export")

    def test_register_status_and_labelled_page(self):
        cfg = _cfg(tempfile.gettempdir())
        cfg["_workstreams"] = cfg["_workstreams"][:1]
        window = {"start": START, "end": TODAY, "explicit": True, "label": "since 2026-11-01"}
        record = {
            "type": "decision",
            "scope": {"workstream": "SDX"},
            "reg": {},
            "root": {"page_id": "9"},
            "catalog": [],
            "entries": [{
                "page_id": "10",
                "title": "Keep the log",
                "url": "https://example.test/pages/10",
                "change": "changed",
                "status": "Accepted",
                "status_was": "Proposed",
                "labels": ["decision"],
                "version": 2,
            }],
            "removed": [],
        }
        page = {
            "page_id": "11",
            "title": "Requirement update",
            "url": "https://example.test/pages/11",
            "labels": ["requirement"],
            "is_new": False,
            "version": 3,
            "kind": "",
        }
        with patch("commands.changes.sources.fetch_sprints", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_history", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_keys", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_detailed", return_value=[]), \
                patch("commands.changes.registers.gather", return_value=([record], {"10"})), \
                patch("commands.changes.pages.gather", return_value=[page]), \
                patch("core.workstreams.sources.fetch_jira_keys", return_value=[]):
            payload = changes.gather(cfg, window, {})
        self.assertTrue(any("Keep the log" in row["text"] for row in payload["records"]))
        self.assertFalse(any("Keep the log" in row["text"] for row in payload["pages"]))
        self.assertTrue(any("Requirement update" in row["text"] for row in payload["pages"]))

    def test_progress_starts_before_the_fetch(self):
        cfg = _cfg(tempfile.gettempdir())
        cfg["_workstreams"] = cfg["_workstreams"][:1]
        window = {"start": START, "end": TODAY, "explicit": True, "label": "last 7 days"}
        buf = io.StringIO()
        seen = []

        def history(cfg, jql):
            seen.append("Reading the open sprint" in buf.getvalue())
            return []

        with redirect_stdout(buf), \
                patch("commands.changes.sources.fetch_sprints", return_value=[SPRINT]), \
                patch("commands.changes.sources.fetch_jira_history", side_effect=history), \
                patch("commands.changes.sources.fetch_jira_keys", return_value=[]), \
                patch("commands.changes.sources.fetch_jira_detailed", return_value=[]), \
                patch("core.workstreams.sources.fetch_jira_keys", return_value=[]):
            changes.gather(cfg, window, {})
            progress.finish()
        self.assertTrue(seen and seen[0])


class MemoryTests(unittest.TestCase):
    def test_filtered_catch_up_preserves_unexamined_changes(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            cfg = _cfg(folder)
            for stream, product in zip(cfg["workstreams"], ("P", "Q")):
                stream["product"] = product
            starts = []
            seen = []

            def gather(config, window, previous):
                starts.append(window["start"])
                examined = [ws["product"] for ws in config["_workstreams"]]
                if "Q" in examined and window["start"] <= dt.date(2026, 11, 26) <= window["end"]:
                    seen.append("Q changed on November 26")
                return {}

            class Clock(dt.date):
                day_number = 24

                @classmethod
                def today(cls):
                    return cls(2026, 11, cls.day_number)

            def run(day, filtered=False, **kwargs):
                Clock.day_number = day
                cfg["_workstreams"] = cfg["workstreams"][:1] if filtered else cfg["workstreams"]
                changes.run(cfg, SimpleNamespace(product="P" if filtered else None, **kwargs))

            with patch.object(dt, "date", Clock), patch.object(changes, "gather", side_effect=gather):
                run(24)
                run(27, True)
                run(28, True, since="2026-11-10")
                run(29)
                run(30, True)
            self.assertEqual(seen, ["Q changed on November 26"])
            self.assertEqual([day.day for day in starts[1:]], [24, 10, 24, 27])

    def test_plain_run_saves_and_since_does_not(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: None)
        cfg = _cfg(folder)
        cfg["workstreams"] = cfg["_workstreams"] = cfg["_workstreams"][:1]
        quiet = patch.multiple(
            "commands.changes.sources",
            fetch_sprints=lambda *a, **k: [],
            fetch_jira_history=lambda *a, **k: [],
            fetch_jira_keys=lambda *a, **k: [],
            fetch_jira_detailed=lambda *a, **k: [],
        )
        with quiet, patch("core.workstreams.sources.fetch_jira_keys", return_value=[]):
            changes.run(cfg, SimpleNamespace(since=None, sprint=None, days=None, weeks=None, out=folder))
        path = os.path.join(folder, "changes.json")
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
        self.assertEqual(saved["_through"], dt.date.today().isoformat())
        with quiet, patch("core.workstreams.sources.fetch_jira_keys", return_value=[]):
            changes.run(cfg, SimpleNamespace(
                since="2026-11-01", sprint=None, days=None, weeks=None, out=folder))
        with open(path, encoding="utf-8") as fh:
            again = json.load(fh)
        self.assertEqual(again["_through"], saved["_through"])
        files = [name for name in os.listdir(folder) if name.startswith("changes_")]
        self.assertTrue(files)

    def test_a_failed_read_does_not_save(self):
        folder = tempfile.mkdtemp()
        cfg = _cfg(folder)
        cfg["_workstreams"] = cfg["_workstreams"][:1]

        def down(*args, **kwargs):
            raise RuntimeError("jira down")

        with patch("commands.changes.sources.fetch_sprints", side_effect=down):
            with self.assertRaises(SystemExit):
                changes.run(cfg, SimpleNamespace(
                    since=None, sprint=None, days=None, weeks=None, out=folder))
        self.assertFalse(any(name.startswith("changes.json") for name in os.listdir(folder)))


if __name__ == "__main__":
    unittest.main()
