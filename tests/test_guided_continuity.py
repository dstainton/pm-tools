"""Public command outcomes and retained selections on a disposable profile."""
import datetime as dt
import os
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

    def test_every_help_path_remains_offline_with_learning_off(self):
        self.settings(learn_commands=False)
        before = self.file.read_bytes()
        with patch("core.sources.send", side_effect=AssertionError), patch("core.vault.backend", side_effect=AssertionError):
            for group, keys in enumerate(tasks.PURPOSES.values(), 1):
                for i, key in enumerate(keys.split()):
                    answers = ["1", str(group)] + ["m"] * (i // 6) + [str(i % 6 + 1)]
                    self.assertIn("pm task " + key, self.visit(*answers, words="task help"))
            for answers in (["2"], ["3"], ["4", "triage"], ["5"], ["6"]):
                self.visit(*answers, words="task help")
        self.assertEqual(before, self.file.read_bytes())

    def test_menu_styles_and_destinations(self):
        with patch.dict(os.environ, TERM="xterm", TERM_PROGRAM="vscode", NO_COLOR="", FORCE_HYPERLINK="1"):
            menu = self.visit("")
            self.assertIn("\x1b[1;33m11.\x1b[0m Get help", menu)
            self.assertIn("\x1b[1;33m[Enter]", menu)
            planning = self.visit("planning", "SDX")
            self.assertIn("\x1b[1;36mpm ", planning)
            self.assertIn("\x1b]8;;file:", planning)
        plain = self.visit("planning", "SDX")
        self.assertNotIn("\x1b", plain)
        self.assertIn("<file:", plain)

    def test_back_and_retry_keep_task_search(self):
        with patch("core.sources.send", side_effect=AssertionError):
            shown = self.visit("/planning", "/nomatch", "1", "b", "q", words="task find")
            self.assertEqual(shown.count("Results for planning"), 3)
            self.assertIn("No match for nomatch", shown)
            self.assertEqual(self.visit("2", "b", "").count("What would you like to accomplish?"), 2)

    def test_unavailable_inbox_does_not_hide_other_groups(self):
        with patch("commands.inbox._load", side_effect=SystemExit("Unreadable")):
            counts = self.visit(words="saved list")
            self.assertIn("unavailable notes", counts)
            self.assertIn("0 drafts", counts)
            self.assertIn("This group is unavailable", self.visit("3", words="task saved"))
            self.assertIn("No saved drafts", self.visit("4", words="task saved"))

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
        self.assertEqual(shown.count("later until " + str(until)), 1)
        self.assertIn("today #1 / triage #1", shown)
        for route in ("today", "triage"):
            self.assertIn("later until " + str(until), self.visit(words="saved actions -w SDX --from-list " + route))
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
        self.assertIn("Blocked: 1 item | 3 known points", text)
        self.assertIn("Needs refinement: 2 items | 2 known points", text)
        self.assertIn("Distinct completions: 43", text)
        self.assertEqual([0]*7 + [43], [row["done"] for row in weeks])


class SavedWork(Journey):
    def test_two_plans_and_original_revision(self):
        import re
        self.visit(words="task planning -w SDX")
        path, = Path().glob("sprint_plan*.md")
        original = path.read_text(encoding="utf8")
        listing = self.visit(words="saved drafts -w SDX --kind planning")
        pin = re.search(r"--revision=\w+", listing)[0]
        self.visit(words="ready --plan -w SDX")
        self.assertTrue(path.with_stem(path.stem + "-v2").is_file())
        with self.assertRaisesRegex(SystemExit, "list changed"):
            self.visit(words="saved open 1 -w SDX --kind planning " + pin)
        with patch("core.sources.send", side_effect=AssertionError):
            with self.assertRaisesRegex(SystemExit, "list changed"):
                self.visit(words="saved open 1 -w SDX --kind planning")
            self.visit(words="saved drafts -w SDX --kind planning")
            text = self.visit(words="saved open 2 -w SDX --kind planning")
            self.assertIn(original.strip(), text)
            self.assertIn("No matching", self.visit(words="saved drafts -w ITK"))
            with self.assertRaises(SystemExit):
                self.visit(words="saved send 2 -w SDX --kind planning")

    def test_alias_cannot_change_planning_distribution_eligibility(self):
        self.visit(words="ready --plan -w SDX")
        path, = Path().glob("sprint_plan*.md")
        os.link(path, "alias.md")
        with patch("commands.publish.publish_file", side_effect=AssertionError):
            with self.assertRaisesRegex(SystemExit, "saved drafts"):
                self.visit(words="publish alias.md --dry-run")

    def test_saved_work_shortcut_uses_role_number(self):
        self.settings(perspective="service-designer")
        self.assertIn("6. Return to saved work", self.visit(""))
        out = self.visit(words="task report -w SDX --audience developer --format markdown --period comparison --facts")
        self.assertIn("Return to saved work (6)", out)

    def test_pairs_and_comparison(self):
        import json
        day = dt.date.today()
        md = Path(f"update_sdx_product-management_{day}.md")
        self.visit("SDX", "pm", "", "both", words="task report --facts")
        previous = md.read_bytes()
        memory = Path("report_state.json").read_bytes()
        self.assertEqual(json.loads(md.with_suffix(".json").read_bytes())["markdown"].splitlines(),
                         md.read_text(encoding="utf8").splitlines())
        collision = md.with_stem(md.stem + "-v2").with_suffix(".json")
        collision.write_bytes(b"mine")
        self.visit(words=f"report -w SDX --facts --json --since {day}")
        self.assertEqual(md.read_bytes(), previous)
        self.assertEqual(collision.read_bytes(), b"mine")
        self.assertEqual(memory, Path("report_state.json").read_bytes())
        version = md.with_stem(md.stem + "-v3")
        for path in (version, version.with_suffix(".json")):
            self.assertTrue(path.is_file())
        self.visit(words="saved drafts -w SDX --companion")
        output = self.visit(words="saved open 2 -w SDX --companion")
        self.assertIn('"audience": "pm"', output)
        with self.assertRaises(SystemExit):
            self.visit(words="saved send 1 --companion")
        self.assertIn(md.absolute().as_uri(), self.visit(words="task overview -w SDX --period comparison --facts"))

    def test_private_multiple_selection_by_date_and_scope(self):
        import json
        for name, scope in [("First", "SDX"), ("Second", "SDX"), ("Hidden", "ITK"), ("Outside", "SDX")]:
            self.visit(words=f"note {name}Canary --follow-up -w {scope}")
        inbox = Path("inbox.json")
        stored = json.loads(inbox.read_bytes())
        stored["notes"][0].update(at="2024-03-07", due=str(dt.date.today()))
        stored["notes"][3].update(at="2024-03-07")
        inbox.write_text(json.dumps(stored), encoding="utf8")
        before = inbox.read_bytes()
        output = self.visit("SDX", "Board", "3", str(dt.date.today()), "pm", "", "1,2", "meeting",
                            words="task meeting --facts")
        self.assertIn("FirstCanary", output)
        self.assertIn("SecondCanary", output)
        self.assertNotIn("OutsideCanary", output)
        self.assertNotIn("HiddenCanary", output)
        self.assertNotIn("Canary", next(Path().glob("brief_*.md")).read_text(encoding="utf8"))
        self.assertIn("SecondCanary", self.visit(words="brief --reopen meeting"))
        self.assertEqual(inbox.read_bytes(), before)
        self.assertIn("meeting", self.visit(words="saved list -w SDX"))
        self.assertNotIn("Board", self.visit(words="saved list -w ITK"))


class Compatibility(Journey):
    def test_settings_review_can_stop_without_filling_defaults(self):
        original = self.file.read_bytes()
        for answers in (["m", "11", "q"], ["m", "11", "", "q", ""]):
            with patch("commands.credentials.hidden", side_effect=lambda prompt: input(prompt)):
                self.assertIn("Nothing was written.", self.visit(*answers, words="task settings"))
            self.assertEqual(self.file.read_bytes(), original)

    def test_saved_review_preserves_list_and_workstream(self):
        self.visit(words="today -w SDX")
        self.visit(words="triage -w SDX")
        until = str(dt.date.today() + dt.timedelta(days=2))
        self.visit("1", "2", until, "y", words="task action -w SDX")
        self.assertEqual(self.visit(words="saved actions -w SDX").count("later until " + until), 1)
        with patch("core.writes.execute", side_effect=AssertionError):
            self.assertIn("Would PUT", self.visit("1", "1", "n", words="task action"))
            self.assertIn("Would PUT", self.visit(words="triage --apply 1 --dry-run -w SDX"))

    def test_legacy_triage_can_be_previewed_and_rechecked(self):
        self.visit(words="triage -w SDX")
        path = Path("triage.json")
        current = state.load_checkpoint(path)
        legacy = {k: current[k] for k in ("date", "generated_at", "binding", "actions")}
        for row in legacy["actions"]:
            row.pop("revision")
        state.save_state(path, legacy)
        self.assertIn("Would PUT", self.visit(words="triage -w SDX --apply 1 --dry-run"))
        self.visit(words="triage -w SDX")
        self.assertEqual([r["n"] for r in state.load_checkpoint(path)["actions"]],
                         [r["n"] for r in legacy["actions"]])

    def test_missing_discussion_cannot_retire_a_condition(self):
        import requests
        with patch("core.sources.fetch_issue_links", side_effect=requests.Timeout):
            self.assertIn("Incomplete triage", self.visit(words="triage -w SDX"))
        with self.assertRaisesRegex(SystemExit, "Stale"):
            self.visit(words="triage -w SDX --apply 1 --dry-run")

    def test_software_targets_only_previewed_before_consent(self):
        from commands import update
        original = self.file.read_bytes()
        with patch.object(update, "upgrade_code", return_value="preview") as upgrade:
            for answers, expected in [(("1",), "release"), (("2",), "main"),
                                      (("3", "feat/check"), "branch")]:
                self.visit(*answers, "", words="task software")
                self.assertTrue(upgrade.call_args.kwargs["dry_run"])
                self.assertTrue(getattr(upgrade.call_args.kwargs["args"], expected))
        self.assertEqual(upgrade.call_count, 3)
        self.assertEqual(original, self.file.read_bytes())

    def test_shared_decision_requires_link_and_explicit_request(self):
        from commands import report
        entry = dict(title="Request for Leadership", url="https://wiki.example/pages/53",
                     fields={"Needed from": "Business analyst"})
        self.assertFalse(report.requested(entry, "leadership"))
        self.assertTrue(report.requested(entry, "analyst"))
        self.assertFalse(report.requested(dict(entry, url=""), "analyst"))
        self.assertFalse(report.requested(dict(entry, fields={}, labels=["no-leadership"]), "leadership"))

    def test_reports_for_each_audience(self):
        from core import audience
        for who in tasks.AUDIENCES:
            with self.subTest(audience=who):
                self.visit(words=f"task report --audience {who} -w SDX --period comparison --facts --format both")
                path, = Path().glob(f"update_sdx_{audience.file_label(who)}_*.md")
                self.assertTrue(path.with_suffix(".json").is_file())
                self.assertIn(path.name, self.visit(words=f"saved drafts --audience {who} -w SDX"))
                if who != "pm":
                    for file in (path, path.with_suffix(".json")):
                        self.assertNotIn("A. Lee", file.read_text(encoding="utf8"))

    def test_find_routes_to_every_task_without_running_a_search_result(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from commands import maintenance
        for group, keys in enumerate(tasks.PURPOSES.values(), 1):
            for i, key in enumerate(keys.split()):
                answers = [str(group)] + ["m"] * (i // 6) + [str(i % 6 + 1)]
                with self.subTest(task=key), redirect_stdout(StringIO()), patch("builtins.input", side_effect=answers), \
                        patch.object(maintenance, "invoke", side_effect=AssertionError):
                    self.assertEqual(tasks.find(), key)
        self.assertIn("Results for planning", self.visit("/planning", "q", words="task find"))
