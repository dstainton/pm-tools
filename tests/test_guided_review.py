"""Independent review regressions. All services and storage are disposable."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import time
import unittest
from unittest.mock import patch

import yaml

from core import state, window
from tests.test_journeys import Journey


class Disclosure(Journey):
    def mixed(self):
        cfg = yaml.safe_load(self.file.read_bytes())
        cfg["products"].append(dict(name="HiddenProduct", abbrev="ST"))
        cfg["workstreams"][2]["product"] = "ST"
        self.settings(**cfg)
        self.issues["APS-1"]["summary"] = "Exchange [staff](https://staff.invalid/private) https://hr.invalid/a APS-55"

    def test_partner_filters_before_summary_export_and_send(self):
        self.mixed()
        with patch("core.model.infer_partner", return_value="Update https://staff.invalid APS-55") as model:
            preview = self.visit(words="report --audience partner --json")
        self.assertEqual(model.call_count, 1)
        path, = Path().glob("update*partner*.md")
        with patch("commands.publish.publish_file") as send:
            self.visit(words="saved send 1")
        for text in (model.call_args.args[2], preview, path.read_text(encoding="utf8"),
                     path.with_suffix(".json").read_text(encoding="utf8"), send.call_args.kwargs["prepared"]):
            self.assertNotRegex(text, "HiddenProduct|staff.invalid|hr.invalid|APS-55")
            self.assertIn("Exchange", text)
        self.assertNotIn("ITK", json.loads(Path("report_state_partner.json").read_bytes()))

    def test_explicit_links_and_empty_result(self):
        self.mixed()
        self.settings(audiences=dict(partner=dict(include_jira_links=True)))
        self.visit(words="report --facts --audience partner --json")
        path, = Path().glob("update*partner*.md")
        text = path.read_text(encoding="utf8")
        self.assertIn("/browse/APS-1", text)
        self.assertNotIn("staff.invalid", text)
        self.assertIn("No work marked for partners", self.visit(words="report -w ITK --facts --audience partner"))
        with self.assertRaises(SystemExit):
            self.visit(words="saved send 1 -w ITK")


class Calendar(unittest.TestCase):
    def test_offset_and_date_only(self):
        west, east = (dt.timezone(dt.timedelta(hours=h)) for h in (-8, 9))
        for value, zone, expected in (
            ("2026-12-27T04:18:00Z", west, "2026-12-26"),
            ("2026-12-27T07:59:59+0000", west, "2026-12-26"),
            ("2026-12-27T08:00:00+00:00", west, "2026-12-27"),
            ("2026-12-26T16:00:00Z", east, "2026-12-27"),
            ("2026-12-26", west, "2026-12-26"),
            ("2026-12-26T00:00:00Z", dt.timezone.utc, "2026-12-26")):
            self.assertEqual(str(window.parse_date(value, zone)), expected)

    @unittest.skipUnless(hasattr(time, "tzset"), "process timezone requires tzset")
    def test_local_day_at_both_dst_transitions(self):
        try:
            with patch.dict(os.environ, TZ="America/Los_Angeles"):
                time.tzset()
                for day, hours in [(dt.date(2026, 3, 8), 23), (dt.date(2026, 11, 1), 25)]:
                    period = dict(start=day, end=day)
                    start, end = window.comment_bounds(period)
                    self.assertEqual(end-start, dt.timedelta(hours=hours))
                    self.assertTrue(window.contains(period, start))
                    self.assertTrue(window.contains(period, end-dt.timedelta(seconds=1)))
                    self.assertFalse(window.contains(period, end))
                    self.assertFalse(window.contains(period, start-dt.timedelta(seconds=1)))
        finally:
            time.tzset()


class Periods(Journey):
    def test_note_and_same_day_comparison_before_any_read(self):
        self.visit(words="note DayCanary --follow-up -w SDX")
        self.assertIn("DayCanary", self.visit(words=f"saved notes -w SDX --for=Board --since={dt.date.today()}"))
        for task, command, pattern in [
            ("report -w SDX --audience leadership", "report -w SDX --audience leadership --facts", "update*leadership*.md"),
            ("meeting -w SDX --for Board", "brief --for Board -w SDX --facts", "brief*.md"),
            ("changes -w SDX", "changes -w SDX", "changes*.md")]:
            self.visit(words=command)
            path, = Path().glob(pattern)
            with patch("core.sources.send", side_effect=AssertionError):
                out = self.visit("q", words="task " + task)
            before = out.split("Which period?")[0]
            self.assertIn(path.absolute().as_uri(), before)
            self.assertIn(str(dt.date.today()), before)
        self.visit(words="report -w SDX --audience leadership --facts")
        self.assertIn("SDX from " + str(dt.date.today()), next(Path().glob("*leadership*-v2.md")).read_text(encoding="utf8"))


class Planning(Journey):
    def test_otherwise_ready_blocked_candidate(self):
        self.issues["APS-10"]["labels"] = ["blocked"]
        shown = self.visit(words="task planning -w SDX")
        self.assertIn("3 ready, 1 blocked", shown)
        path, = Path().glob("sprint_plan*.md")
        text = path.read_text(encoding="utf8")
        self.assertIn("Blocked: 1 item | 3 known points | 0 ready points", text)
        self.assertNotIn("APS-10", text.split("### 🟢 Ready")[-1])
        self.assertIn("Resolve the Jira blocker", text)
        self.assertIn(text.strip(), self.visit(words="saved open 1"))

