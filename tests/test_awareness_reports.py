"""Report outcomes on synthetic sources, files, and terminal streams."""
from contextlib import redirect_stdout, redirect_stderr
import io
import os
from pathlib import Path
import shlex
import tempfile
import unittest
from unittest.mock import patch

import pm
from commands import changes, maintenance, today
from core import locations, next_steps, render, terminal
from tests.test_changes import _cfg
from tests.test_journeys import Journey
from tests.test_terminal import _Tty


class Presentation(unittest.TestCase):
    def test_resizing_linked_text_and_plain_fallback(self):
        cfg = {"jira": {"base_url": "https://example.test"}}
        ref = locations.issue_references(cfg, [{"key": "APP-125", "links": [{"key": "APP-126"}]}])
        line = "APP-125 blocks APP-126"
        with patch.dict(os.environ, TERM="xterm", FORCE_HYPERLINK="1"), redirect_stdout(_Tty()):
            os.environ.pop("NO_COLOR", None)
            linked = ref(line)
            self.assertEqual(linked.count("\033]8;;https"), 2)
            self.assertEqual(terminal._width(linked), len(line))
            self.assertEqual(terminal._width("界e\u0301"), 3)
            self.assertIn("\033", locations.sprint(cfg, dict(name="Spring", id=23)))
            self.assertIn("\\item.md\033", locations.file(Path("folder", "item.md")))
            for size in (120, 60, 80, 120):
                with patch.dict(os.environ, COLUMNS=str(size)):
                    text = terminal.display("  12. " + linked + " 界e\u0301" * 42, render.terminal_width())
                    self.assertTrue(all(terminal._width(row) <= size for row in text.splitlines()))
                    self.assertTrue(all(row.startswith("      ") for row in text.splitlines()[1:]))
                    self.assertEqual(text.count("界"), 42)
            with patch.dict(os.environ, NO_COLOR="1"):
                self.assertNotIn("\033", ref(line))
                self.assertEqual(ref(line).count("<https:"), 2)
        self.assertEqual(ref(line).count("<https:"), 2)

    def test_long_folder_address_keeps_the_purpose_together(self):
        address = "file:///C:/Users/RUNNER~1/AppData/Local/Temp/tmp12345678/plans"
        cfg = {"file_roots": [{"name": "Plans", "path": "plans"}]}
        with patch.dict(os.environ, COLUMNS="80", NO_COLOR="1"), redirect_stdout(_Tty()) as out, \
                patch.object(maintenance.health, "inspect", return_value={}), \
                patch.object(locations, "file", return_value=locations.link("plans", address, plain=True)), \
                patch.object(maintenance.setup, "_ask", side_effect=["1", ""]):
            with self.assertRaises(maintenance.Back):
                maintenance.folders(cfg)
        self.assertIn("Purpose: unspecified", out.getvalue())
        self.assertIn(address, out.getvalue())

    def test_retry_preserves_selection_and_learning_preference(self):
        parser = pm.build_parser()
        cfg = {"_config_path": str(Path("Review profile.yaml").absolute())}
        for flag, value in (("--sprint", "id:10"), ("--since", "2026-11-01")):
            args = parser.parse_args(["changes", "-p", "IP", "-w", "Secure Data Exchange", flag, value, "--cached"])
            op = next_steps.scoped(args, "changes", retry=True, period=True)
            retry = parser.parse_args(shlex.split(next_steps.command(cfg, op))[1:])
            self.assertEqual((retry.product, retry.workstream), ("IP", "Secure Data Exchange"))
            self.assertEqual(getattr(retry, flag[2:]), value)
            self.assertTrue(retry.refresh)
            self.assertFalse(retry.cached)
            self.assertEqual(next_steps.recovery(dict(cfg, learn_commands=False), "Check access.", op),
                             ["Check access."])

    def test_period_counts_and_missing_coverage(self):
        item = dict(key="APP-20", url="https://jira/browse/APP-20", summary="Complete title", workstream="A")
        data = dict(created=[item]*19, pulled=[item]*71, left=[item]*25, demand_count=10,
                    no_estimate=8, no_epic=1, demand=[dict(item, missing_epic=True, missing_points=True)],
                    unclaimed=40, errors=["Missing register"], records=[dict(text="Proposed decision")])
        md = changes.render(data)
        for expected in ("115 sprint entries", "Created in the sprint (19)", "Added from existing work (71)",
                         "Removed from the sprint (25)", "10 new issues", "8 have no estimate",
                         "1 has no Epic", "40 new issues", "An issue can lack both"):
            self.assertIn(expected, md)
        self.assertEqual(md.count("[APP-20]"), 116)
        self.assertLess(md.index("Proposed decision"), md.index("## Sprint changes"))
        self.assertLess(md.index("## Sprint changes"), md.index("## New work"))
        for phrase in ("Not saved", "0 pages", "0 waiting", "Nothing changed"):
            self.assertNotIn(phrase, md)
            self.assertNotIn(phrase, changes.render({"errors": ["Denied"]}))

    def test_catch_up_layout_resizes_without_losing_entries(self):
        url = "https://example.test/browse/APP-22"
        issue = dict(key="APP-22", url=url, workstream="API",
                     summary="Confirm " + "service requirements " * 7 + "before release")
        goal = "1. " + "Check capacity " * 6 + "\n2. Agree on timing"
        data = dict(created=[issue], left=[dict(issue, workstream="UI")],
                    goal_changes=[dict(name="[June](https://example.test/sprint)", goal=goal)],
                    demand_count=2, demand=[dict(issue, missing_points=True)], no_estimate=1)
        args = pm.build_parser().parse_args(["changes"])
        for width in (120, 60, 80, 120):
            with patch.dict(os.environ, COLUMNS=str(width), TERM="xterm", FORCE_HYPERLINK="1"), \
                    redirect_stdout(_Tty()) as output:
                os.environ.pop("NO_COLOR", None)
                changes._show({}, args, data)
            text = output.getvalue()
            self.assertTrue(all(terminal._width(line) <= width for line in text.splitlines()))
            self.assertEqual(text.count("\033]8;;" + url), 3)
            self.assertEqual(text.count(render.hyperlink("APP-22", url)), 3)
            self.assertIn("    2. Agree on timing", text)
            self.assertIn("\n  CREATED IN THE SPRINT (1)\n    ", text)
            self.assertIn("UI | Confirm", text)
            self.assertIn("No estimate", text)
            rows = text.splitlines()
            first = next(i for i, line in enumerate(rows) if "API | Confirm" in line)
            self.assertTrue(rows[first + 1].startswith(" " * 19))
            self.assertNotIn("RECOVERY OPTIONS", text)
        with redirect_stdout(io.StringIO()) as output:
            changes._show({}, args, data)
        self.assertNotIn("\033", output.getvalue())
        self.assertEqual(output.getvalue().count(url), 3)
        self.assertIn("### Created in the sprint (1)", changes.render(data))

    def test_partial_and_interrupted_output(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()) as output, \
                redirect_stderr(io.StringIO()) as err:
            cfg = _cfg(d)
            path = Path(d, "changes.json")
            path.write_bytes(b'{"_through":"2026-10-21"}')
            args = pm.build_parser().parse_args(["changes"])
            with patch.object(changes, "gather", return_value=dict(errors=["Denied"], records=[dict(text="Decision")])):
                changes.run(cfg, args)
            text = output.getvalue()
            self.assertIn("Partial report saved", text)
            self.assertIn("pm changes --refresh", text)
            positions = [text.index(label) for label in ("CATCH-UP STATUS", "  LIMITATIONS",
                         "    - Denied", "  RECOVERY OPTIONS", "      pm doctor", "      pm changes --refresh",
                         "DECISIONS AND RISKS", "SAVED REPORT")]
            self.assertEqual(positions, sorted(positions))
            self.assertLess(text.index("CATCH-UP STATUS"), text.index("DECISIONS AND RISKS"))
            self.assertLess(text.index("DECISIONS AND RISKS"), text.index("SAVED REPORT"))
            md = next(Path(d).glob("*.md")).read_text(encoding="utf8")
            for leak in ("pm doctor", "pm changes", "file:", "Not saved", d):
                self.assertNotIn(leak, md)
            self.assertIn("Partial results", md)
            output.seek(0)
            output.truncate()
            with patch.object(changes, "gather", return_value={}), patch.object(terminal, "show", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    changes.run(cfg, args)
            self.assertIn("Inspect any retained output", err.getvalue())
            with patch.object(changes, "gather", return_value={}), patch.object(
                    changes.output, "place", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    changes.run(cfg, args)
            self.assertIn("No new report. Comparison date unchanged.", err.getvalue())
            self.assertNotIn("SAVED REPORT", output.getvalue())
            self.assertEqual(path.read_bytes(), b'{"_through":"2026-10-21"}')


class CatchUpJourney(Journey):
    def test_explicit_period_direct_and_guided(self):
        command = "changes -w APS --since 2026-09-01 --plain"
        for route in (command, "task " + command):
            with patch.dict(os.environ, COLUMNS="60"):
                text = self.visit(words=route)
            self.assertIn("CATCH-UP STATUS\n  Generated", text)
            self.assertIn("  Comparison period | 2026-09-01", text)
            self.assertIn("  Selected work | IP/APS", text)
            self.assertIn("  LIMITATIONS", text)
            self.assertIn("SAVED REPORT\n  Report saved |", text)
            self.assertIn("  Previous catch-up comparison unchanged.", text)
            self.assertNotIn("\033", text)
        self.assertFalse(list(Path().glob("changes.json*")))


class DailyOrder(Journey):
    def test_partial_status_separates_live_reads_from_local_checks(self):
        cfg = dict(_workstreams=[dict(abbrev="AB", product="IP")], products=[dict(abbrev="IP", name="Example")],
                   file_roots=[dict(name="Team Plans")])
        args = pm.build_parser().parse_args(["today"])
        coverage = {
            "jira": dict(status="stale", cause="connection", stage="project", stalls=3,
                         last_complete="2026-10-12T09:08Z"),
            "confluence": dict(status="stale", cause="connection", stage="inventory", stalls=3,
                               last_complete="2026-10-12T09:12Z"),
            "files:Team Plans": dict(status="stale", cause="denied", stage="inventory"),
        }
        bundle = dict(coverage=coverage, review_only=True, jira_limited=True, actor="test",
                      limitations=["  Register coverage incomplete."] * 2)
        with patch("core.knowledge.boundary", return_value="sample"), patch("core.health._timer", return_value=None), \
                patch("core.health.read", return_value={}):
            for learning in (True, False):
                cfg["learn_commands"] = learning
                lines = today._status(cfg, args, bundle, "Last refresh incomplete.")
                text = "\n".join(lines)
                order = ["Read directly", "LOCAL KNOWLEDGE", "LIMITATIONS", "RECOVERY OPTIONS"]
                self.assertEqual([text.index(h) for h in order], sorted(text.index(h) for h in order))
                self.assertIn("Jira | Last verified 2026-10-12 09:08 UTC", text)
                self.assertIn("Confluence | Last verified 2026-10-12 09:12 UTC", text)
                self.assertEqual(text.count("3 attempts without progress"), 2)
                self.assertEqual(text.count("Register coverage incomplete"), 1)
                self.assertIn("Access denied during the inventory check", text)
                self.assertIn("Retry Today without refreshing local knowledge.", text)
                self.assertEqual("pm knowledge diagnose --folder 'Team Plans'" in text, learning)

    def test_review_list_and_aging_wrap_under_the_summary(self):
        bundle = dict(open_items=[], moved=[], ready_gaps=[], sprints=[], products=1, opts={"max_moved": 4},
                      review_only=True, jira_limited=True)
        action = dict(n=99, key="APP-1245", summary="Verify " + "requirements " * 10 + "today",
                      product="IP", workstream="AB", tags="Story, blocked", description="Check progress",
                      preview={"method": "POST"}, status="In Progress")
        rows = [action, dict(action, n=100, key="APP-22", preview=None)]
        for width in (60, 80, 120):
            text = today.render_screen(bundle, rows, ([dict(issue=action, age=122)], 1), width=width)
            self.assertNotIn("MOVED SINCE YESTERDAY (0)", text)
            self.assertEqual(text.count("Review only"), 1)
            self.assertIn("No Jira change", text)
            for block in text.split(" Verify ")[1:3]:
                self.assertTrue(block.splitlines()[1].startswith(" " * 15))
            self.assertIn("Last updated 122 days ago.\n           Verify", text)
            self.assertTrue(all(terminal._width(line) <= width for line in text.splitlines()))

    def test_reminder_order_and_expanded_text(self):
        self.visit(words="note Reminder --follow-up")
        self.issues["APS-30"]["summary"] = "Review " * 15 + "last word"
        for width in (60, 80, 120):
            with patch.dict(os.environ, COLUMNS=str(width)):
                text = self.visible(words="today --plain")
                labels = ("STATUS TODAY", "MY FOLLOW-UPS", "SPRINT RECORD", "CURRENT MATTERS",
                          "MOVED SINCE YESTERDAY", "NEEDS YOU", "REFINEMENT GAPS", "AGING")
                offsets = [text.index(label) for label in labels]
                self.assertEqual(offsets, sorted(offsets))
                self.assertIn("last word", text)
                self.assertNotIn("\033", text)
        self.visit(words="inbox edit 1 --review 2099-01-01")
        self.assertNotIn("MY FOLLOW-UPS", self.visit(words="today"))
