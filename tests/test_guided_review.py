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
        cfg["workstreams"][2].update(product="ST", name="PrivateStream")
        self.settings(**cfg)
        self.issues["APS-1"]["summary"] = "Exchange [staff](https://staff.invalid/private) https://hr.invalid/a APS-55"

    def test_partner_filters_before_summary_export_and_send(self):
        self.mixed()
        with patch("core.model.infer_partner", return_value="Update https://staff.invalid APS-55") as model:
            preview = self.visit(words="report --audience partner --json")
        self.assertEqual(model.call_count, 1)
        path, = Path().glob("update*partner*.md")
        self.visit(words="saved drafts")
        with patch("commands.publish.publish_file") as send:
            self.visit(words="saved send 1")
        for text in (model.call_args.args[2], preview, path.read_text(encoding="utf8"),
                     path.with_suffix(".json").read_text(encoding="utf8"), send.call_args.kwargs["prepared"]):
            self.assertNotRegex(text, "HiddenProduct|PrivateStream|ITK|staff.invalid|hr.invalid|APS-55")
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
        self.visit(words="saved drafts -w ITK")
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
        self.visit(words="saved drafts")
        self.assertIn(text.strip(), self.visit(words="saved open 1"))



class Actions(Journey):
    def test_one_decision_until_material_change(self):
        for op in ("today", "triage"):
            self.visit(words=op + " -w SDX --refresh")
        self.assertIn("4 outstanding actions", self.visit(words="saved list -w SDX"))
        out = self.visit(words="saved actions -w SDX")
        self.assertEqual(len(re.findall(r"^\d+ ", out, re.M)), 4)
        self.assertIn("today #1 / triage #1", out)
        self.visit(words="saved actions 1 --from-list today --decision dismiss -w SDX")
        self.issues["APS-30"].update(summary="Spelling only", updated="2026-11-22T05:00:00Z")
        with self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words="do 1 --dry-run")
        self.visit(words="today --refresh -w SDX")
        self.assertIn("today #1 / triage #1 | Spelling only | dismiss", self.visit(words="saved actions -w SDX"))
        self.assertIn("3 outstanding actions", self.visit(words="saved list -w SDX"))
        self.issues["APS-30"]["duedate"] = "2020-01-02"
        self.visit(words="triage --refresh -w SDX")
        self.assertIn("4 outstanding actions", self.visit(words="saved list -w SDX"))
        with self.assertRaises(SystemExit):
            self.visit(words="triage --apply 1 -w SDX --dry-run")

    def test_resolution_and_recurrence_cross_lists(self):
        for op in ("triage", "today"):
            self.visit(words=op + " -w SDX --refresh")
        self.visit(words="saved actions 1 --from-list today --decision handled -w SDX")
        old = self.issues["APS-30"]["duedate"]
        self.issues["APS-30"].update(duedate=None, assignee="Person")
        self.visit(words="triage --refresh -w SDX")
        self.assertNotIn("APS-30", self.visit(words="saved actions -w SDX"))
        self.issues["APS-30"].update(duedate=old, assignee=None)
        self.visit(words="today --refresh -w SDX")
        self.assertIn("4 outstanding actions", self.visit(words="saved list -w SDX"))
        with self.assertRaisesRegex(SystemExit, "closed"):
            self.visit(words="do 1 --dry-run")

    def test_compatible_direct_and_guided_reviews(self):
        with patch("core.writes.execute", side_effect=AssertionError):
            for source, scope in (("-w SDX", "--product=IP"), ("--product=IP", "-w SDX")):
                self.visit(words="today --refresh " + source)
                self.assertIn("Would PUT", self.visit(words="do 1 --dry-run " + scope))
                self.assertIn("Would PUT", self.visit("1", "1", "1", "n", words="task saved " + scope))
                with self.assertRaisesRegex(SystemExit, "scope"):
                    self.visit(words="do 1 --dry-run -w ITK")
            self.visit(words="triage --refresh --product=IP")
            item = next(a for a in state.load_checkpoint("triage.json")["actions"] if a["key"] == "APS-50")
            for ws in ("SDX", "APS"):
                self.assertIn("Would PUT", self.visit(words=f"triage --apply {item['n']} --dry-run -w {ws}"))
            self.issues["APS-50"]["components"] = []
            with self.assertRaisesRegex(SystemExit, "membership"):
                self.visit(words=f"triage --apply {item['n']} --dry-run -w APS")



class Copies(Journey):
    def test_new_save_and_unavailable_files(self):
        self.visit(words="ready --plan -w SDX")
        with self.assertRaisesRegex(SystemExit, "saved drafts"):
            self.visit(words="saved open 1")
        self.visit(words="saved drafts")
        path, = Path().glob("sprint_plan*.md")
        self.visit(words="ready --plan -w ITK")
        with self.assertRaisesRegex(SystemExit, "list changed"):
            self.visit(words="saved open 1")
        self.visit(words="saved drafts")
        path.unlink()
        with self.assertRaisesRegex(SystemExit, "list changed"):
            self.visit(words="saved open 1")
        self.assertIn("unavailable", self.visit(words="saved drafts -w SDX"))
        path.write_bytes(b"replacement")
        with self.assertRaisesRegex(SystemExit, "unavailable"):
            self.visit(words="saved open 1 -w SDX")

    def test_race_during_read_and_modified_companion(self):
        self.visit(words="report --facts -w SDX --json")
        path, = Path().glob("update*.json")
        self.visit(words="saved drafts")
        from commands import saved
        read = saved.files
        def race(*args):
            rows = read(*args)
            path.write_bytes(b"{}")
            return rows
        with patch("commands.saved.files", side_effect=race), patch("commands.publish.publish_file") as send:
            with self.assertRaisesRegex(SystemExit, "list changed"):
                self.visit(words="saved send 1")
            send.assert_not_called()
        self.assertIn("unavailable", self.visit(words="saved drafts --companion"))
        with self.assertRaisesRegex(SystemExit, "unavailable"):
            self.visit(words="saved open 1 --companion")

    def test_filter_then_companion_or_new_update(self):
        self.visit(words="report --facts --json --audience leadership --since=2025-01-01 -w SDX")
        original, = Path().glob("update*.md")
        before = original.read_bytes()
        self.visit(words="ready --plan -w ITK")
        with patch("core.sources.send", side_effect=AssertionError):
            out = self.visit("f", "3", "SDX", "1", "json", words="task drafts")
        self.assertIn('"audience": "leadership"', out)
        self.assertEqual(list(Path().glob("update*.md")), [original])
        with patch("commands.publish.publish_file", side_effect=AssertionError):
            out = self.visit("1", "fresh", words="task drafts --kind report")
        for value in ("--workstream=SDX", "--audience=leadership", "--facts", "--json", "--since=2025-01-01"):
            self.assertIn(value, out)
        self.assertEqual(before, original.read_bytes())
        self.assertEqual(len(list(Path().glob("update*leadership*"))), 4)



class Distribution(Journey):
    mixed = Disclosure.mixed

    def test_incomplete_evidence_blocks_send(self):
        import requests
        self.mixed()
        with patch("commands.report._attach_product_pages", side_effect=requests.Timeout):
            out = self.visit(words="report --facts --json --audience partner")
        self.assertIn("Source coverage incomplete", out)
        self.assertNotRegex(out, "staff.invalid|HiddenProduct|PrivateStream")
        self.visit(words="saved drafts")
        with patch("core.writes.send_action", side_effect=AssertionError), self.assertRaisesRegex(SystemExit, "complete"):
            self.visit(words="saved send 1")

    def test_partner_webhook(self):
        import requests
        self.mixed()
        self.settings(publish={"teams": {"enabled": True, "webhook": self.jira.url + "/teams/webhook"}})
        self.visit(words="report --facts --json --audience partner")
        self.visit(words="saved drafts")
        ack = requests.Response()
        ack.status_code, ack._content = 200, b"1"
        ack.headers["Content-Type"] = "text/plain"
        with patch("core.writes.send_action", return_value=ack) as send:
            out = self.visit("yes", words="saved send 1")
        send.assert_called_once()
        payload = str(send.call_args.args[1])
        self.assertIn("Exchange", payload)
        self.assertNotRegex(out + payload, "HiddenProduct|PrivateStream|ITK|staff.invalid|hr.invalid|APS-55")


class LocalEvening(Journey):
    @unittest.skipUnless(hasattr(time, "tzset"), "Requires a selectable local time zone")
    def test_evening_follow_up_and_comparison(self):
        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                fixed = cls(2026, 12, 27, 4, 18, tzinfo=dt.timezone.utc)
                return fixed.astimezone(tz) if tz else fixed.astimezone().replace(tzinfo=None)

        class Day(dt.date):
            @classmethod
            def today(cls):
                return cls(2026, 12, 26)

        try:
            with patch.dict(os.environ, TZ="America/Vancouver"), patch.object(dt, "datetime", Clock), patch.object(dt, "date", Day):
                time.tzset()
                self.visit(words="note DayCanary --follow-up -w SDX")
                self.assertIn("DayCanary", self.visit(words="saved notes -w SDX --for=Board --since=2026-12-26"))
                for _ in range(2):
                    self.visit(words="report --audience leadership --facts -w SDX")
                path, = Path().glob("update*leadership*-v2.md")
                self.assertIn("SDX from 2026-12-26", path.read_text(encoding="utf8"))
        finally:
            time.tzset()


class Navigation(Journey):
    def test_search_and_back(self):
        with patch("core.sources.send", side_effect=AssertionError):
            out = self.visit("/update", "q", words="task find")
            for title in ("Prepare an update", "Refresh sources", "Update pm-tools software"):
                self.assertIn(title, out)
            self.assertIn("Review today", self.visit("/today", "q", words="task find"))
        out = self.visit("SDX", "pm", "b", "Leadership", "3", "b", "", "b", "", "both",
                         words="task report --facts")
        self.assertEqual(out.count("Which work?"), 1)
        self.assertEqual(out.count("Who will read this?"), 2)
        self.assertEqual(out.count("Which period?"), 4)
        self.assertIn("--workstream=SDX", out)
        self.assertIn("--audience=leadership", out)
        self.assertEqual(len(list(Path().glob("update*.md"))), 1)

    def test_settings_and_folder_choices(self):
        from commands import maintenance
        from contextlib import redirect_stdout
        from io import StringIO
        choices = [(str(i), i) for i in range(1, 13)]
        for number in range(1, 13):
            for page in ([], ["m"]):
                with patch("builtins.input", side_effect=page + [str(number)]), redirect_stdout(StringIO()) as output:
                    self.assertEqual(maintenance.choose("Settings", choices, continuous=True), number)
                self.assertIn("Showing 1 to 6 of 12", output.getvalue())
                self.assertIn("[M] to see 7 to 12", output.getvalue())
        self.assertIn("12. See where", self.visit("/storage", "12", words="task settings"))
        roots = [dict(name="Plans", path=self.dir, workstream="SDX")]
        with patch.object(maintenance.health, "inspect", return_value={}), patch.object(maintenance, "invoke") as call:
            for answers, action in [(["1", "1"], "folder"), (["1", "2"], "stop-folder"), (["2"], "folder")]:
                with patch("builtins.input", side_effect=answers), redirect_stdout(StringIO()) as out:
                    maintenance.folders(dict(file_roots=roots))
                if answers[0] == "1":
                    for detail in ("Purpose: unspecified", Path(self.dir).as_uri(), "Coverage: SDX"):
                        self.assertIn(detail, out.getvalue())
                for label in ("Status: not collected", "Add a folder"):
                    self.assertIn(label, out.getvalue())
                self.assertEqual(call.call_args.args[2], action)

    def test_styled_prompts_and_dispatched_operations(self):
        # A Windows CI console can reject virtual-terminal mode. Model a known
        # capable terminal explicitly, then opt out on the same terminal.
        with patch.dict(os.environ, TERM="xterm", TERM_PROGRAM="vscode", NO_COLOR="", COLUMNS="60"):
            out = self.visit("q", words="task settings")
            for value in ("[M]", "/word", "[Enter]", "1.", "7 to 12"):
                self.assertIn("\x1b[1;33m" + value, out)
            out = self.visit("1", "n", words="task triage -w SDX")
            self.assertIn("Running these pm-tools commands for you", out)
            self.assertLess(out.index(" show "), out.index(" triage --apply"))
            self.assertIn("\x1b[1;36mpm ", out)
            with patch.dict(os.environ, NO_COLOR="1"):
                plain = self.visit("q", words="task settings")
                self.assertNotIn("\x1b", plain)
                for value in ("[M]", "/word", "[Enter]", "1.", "7 to 12"):
                    self.assertIn(value, plain)
        self.settings(learn_commands=False)
        self.assertNotIn("commands for you", self.visit("1", "n", words="task triage -w SDX"))

    def test_private_links_and_period_titles(self):
        self.visit(words="note APS-30 and APS-30 --follow-up -w SDX")
        text = self.visit(words="brief --for=Board --audience pm -w SDX --facts --note=1")
        private = text.split("PRIVATE PREPARATION")[-1].split("End of private")[0]
        self.assertGreaterEqual(private.count("APS-30 <"), 3)
        self.assertIn("/browse/APS-1>", private)
        self.assertNotIn("PRIVATE", next(Path().glob("brief*.md")).read_text(encoding="utf8"))
        for who in ("pm", "leadership", "partner"):
            self.visit(words=f"report --since=2026-01-01 --facts --audience {who} -w SDX")
            label = "product-management" if who == "pm" else who
            draft, = Path().glob(f"update*_{label}_*.md")
            self.assertNotIn("Weekly", draft.read_text(encoding="utf8").splitlines()[0])



    def test_nested_back_without_new_reads_or_saves(self):
        before = self.file.read_bytes()
        with patch("core.sources.send", side_effect=AssertionError):
            for answers, words, title in [
                    (("1", "1", "b", "b", "q"), "task help", "Get help"),
                    (("2", "b", "q"), "task settings", "Manage settings and connections"),
                    (("1", "b", "q"), "task refresh", "Refresh information"),
                    (("3", "b", "q"), "role", "Choose a working role"),
                    (("SDX", "Board", "", "pm", "b", "q"), "task meeting --facts", "Who will read this?")]:
                self.assertEqual(self.visit(*answers, words=words).count(title), 2)
        self.assertEqual(before, self.file.read_bytes())

    def test_folders_through_settings(self):
        import tempfile
        storage = tempfile.TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        root = Path(storage.name, "plans")
        root.mkdir()
        original = root / "review.txt"
        original.write_bytes(b"Plans")
        self.visit("6", str(root), "c", "2", "Plans", "", "y", "n", words="task settings")
        out = self.visit("6", "1", "2", "y", words="task settings")
        for value in ("Purpose: unspecified", root.as_uri(), "Remove this folder", "Collection stopped"):
            self.assertIn(value, out)
        self.assertEqual(original.read_bytes(), b"Plans")
        self.assertFalse(yaml.safe_load(self.file.read_bytes()).get("file_roots"))
