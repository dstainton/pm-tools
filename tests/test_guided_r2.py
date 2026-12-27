"""Independent review R2. Exercise real command routes with disposable profiles."""
import datetime as dt
import json
from pathlib import Path
from unittest.mock import patch

import requests

from core import artifacts, config, output, state, window
from tests.test_journeys import Journey


class Reports(Journey):
    def create(self, command):
        before = set(Path().glob("update*.md"))
        preview = self.visit(words="report --json " + command)
        path, = set(Path().glob("update*.md")) - before
        return preview, path.read_text(encoding="utf8"), json.loads(path.with_suffix(".json").read_bytes())

    def teams(self):
        self.settings(publish=dict(teams=dict(enabled=True, webhook=self.jira.url + "/teams/webhook")))
        ack = requests.Response()
        ack.status_code, ack._content = 200, b"1"
        ack.headers["Content-Type"] = "text/plain"
        return patch("core.writes.send_action", return_value=ack)


class Disclosure(Reports):
    def test_partner_factual_and_generated_delivery(self):
        self.issues["APS-1"]["summary"] = "Review by A. Lee in Sprint 42"
        self.issues["APS-50"].update(labels=["partner-visible"], summary="Assigned to Internal Person")
        self.settings(audiences=dict(partner=dict(include_jira_links=True)))
        generated = "Review in Sprint 42\nA. Lee\nAsk Alex Example\nMorgan approved\nWork is in progress."
        with self.teams() as send, patch("core.model.infer_partner", return_value=generated) as model:
            for period in (" --sprint id:10", ""):
                for mode in (" --facts", ""):
                    with self.subTest(period=period, mode=mode):
                        model.reset_mock()
                        send.reset_mock()
                        preview, md, data = self.create("--audience partner -w SDX" + period + mode)
                        self.visit(words="saved drafts")
                        opened = self.visit(words="saved open 1")
                        sent = self.visit("yes", words="saved send 1")
                        send.assert_called_once()
                        surfaces = [preview, md, json.dumps(data), opened, sent, str(send.call_args.args[1])]
                        for text in surfaces:
                            self.assertIn("/browse/APS-1", text)
                        if mode:
                            model.assert_not_called()
                        else:
                            model.assert_called_once()
                            self.assertIn("Work is in progress.", md)
                            surfaces.append(str(model.call_args.args[1:]))
                        for text in surfaces:
                            self.assertNotRegex(text, r"(?i)a\. lee|sprint 42|internal person|alex example|morgan|id:10")
                        self.assertNotIn("sprint_id", data["window"])

    def test_pages_decisions_children_custom_sprint_and_known_names(self):
        from commands import report
        from core import audience, report_render
        cfg = dict(audiences=dict(partner=dict(include_confluence_links=True)),
                   confluence=dict(base_url="https://example.test"), _partner_private={"Blue Heron"})
        ws = dict(abbrev="SDX", product="IP")
        product = dict(name="Integration Platform", abbrev="IP")
        decision = dict(title="Decision by A. Lee", url="https://example.test/Blue%20Heron",
                        fields={"Needed from": "partner"})
        register = dict(type="decision", partner_visible=True, scope={"product": "IP"},
                        entries=[decision, dict(decision, title="Choose a date", url="https://example.test/ok")])
        labels = ["partner-visible"]
        page = dict(labels=labels, title="Blue Heron report", author="Jean Roy", summary="JEAN ROY commented")
        epic = dict(key="APP-1", labels=labels, summary="Secure exchange [more](https://staff.invalid)",
                    items=[dict(labels=labels, summary="Sprint #42", status_category="done")])
        rows = [(ws, dict(epics=[epic], items=[page], registers=[register]))]
        projected = audience.partner_rows(cfg, rows)
        facts = report._partner_facts(cfg, product, [ws], {"SDX": (ws, projected[0][1], "")})
        text = report_render.render_partner(cfg, [(product, [ws])], rows, ["Blue Heron\nJEAN ROY"], {})
        for value in (facts, text):
            self.assertNotRegex(value, r"(?i)blue|heron|jean|roy|staff\.invalid|sprint|lee")
            self.assertIn("Secure exchange", value)
        self.assertIn("[Choose a date](https://example.test/ok)", text)


class Membership(Journey):
    routes = {"today": "do 4", "triage": "triage --apply 6"}

    def review(self, scope):
        for route in self.routes:
            self.visit(words=route + " --refresh " + scope)

    def test_alternating_scopes_and_removal_across_lists(self):
        self.review("--product=IP")
        self.visit(words="saved actions 4 --from-list today --decision handled -w APS")
        for narrow, other in [("SDX", "APS"), ("APS", "SDX"), ("SDX", "APS")]:
            self.review("-w " + narrow)
            with self.subTest(narrow=narrow):
                listing = self.visit(words="saved actions -w " + other)
                self.assertEqual(listing.count("today #4 / triage #6"), 1)
                self.assertIn("handled", listing)
                self.assertIn("earlier membership", listing)
                self.assertNotIn("APS-40", listing)
                for route, command in self.routes.items():
                    listing = self.visit(words=f"saved actions -w {other} --from-list {route}")
                    self.assertIn("APS-50", listing)
                    with patch("core.writes.execute", side_effect=AssertionError):
                        self.assertIn("Would PUT", self.visit(words=command + " --dry-run -w " + other))
                    with self.assertRaisesRegex(SystemExit, "scope"):
                        self.visit(words=command + " --dry-run -w ITK")
        self.visit(words="saved actions 6 --from-list triage --decision outstanding -w APS")
        self.assertIn("Would PUT", self.visit("1", "2", "1", "n", words="task saved -w APS"))
        self.issues["APS-50"]["components"] = []
        for command in self.routes.values():
            with self.assertRaises(SystemExit), patch("core.writes.execute", side_effect=AssertionError):
                self.visit(words=command + " --yes -w APS")
        self.visit(words="today --refresh --product=IP")
        self.assertNotIn("APS-50", self.visit(words="saved actions -w APS"))
        self.assertIn("today #4 / triage #6", self.visit(words="saved actions -w SDX"))
        for command in self.routes.values():
            with self.assertRaisesRegex(SystemExit, "scope"):
                self.visit(words=command + " --dry-run -w APS")

    def test_partial_read_and_recovery(self):
        from core import sources
        self.review("--product=IP")
        read = sources.fetch_jira_detailed

        def limited(jira, *args, **kwargs):
            jira["_report_limits"].add("partial")
            return read(jira, *args, **kwargs)

        with patch("core.sources.fetch_jira_detailed", side_effect=limited):
            self.review("-w SDX")
        listing = self.visit(words="saved actions -w APS")
        self.assertRegex(listing, r"today #4 / triage #6 .*unverified.*APS-50")
        for command in self.routes.values():
            with self.assertRaises(SystemExit):
                self.visit(words=command + " --dry-run -w APS")
        self.review("-w SDX")
        for command in self.routes.values():
            self.assertIn("Would PUT", self.visit(words=command + " --dry-run -w APS"))


class Completion(Reports):
    command = "--audience partner -w SDX --facts"
    checkpoint = Path("report_state_partner.json")

    def test_checkpoint_failure_restart_retry_and_explicit_period(self):
        save = state.save_state
        with self.teams() as send:
            self.create(self.command)
            before = self.checkpoint.read_bytes()

            def fail(path, *args, **kwargs):
                if Path(path).name == self.checkpoint.name:
                    raise OSError("No space")
                return save(path, *args, **kwargs)

            with patch("core.state.save_state", side_effect=fail), self.assertRaisesRegex(SystemExit, "storage"):
                self.create(self.command)
            self.assertEqual(before, self.checkpoint.read_bytes())
            previous = {path: path.read_bytes() for path in Path().glob("update*")}
            self.assertEqual(len(previous), 4)
            self.assertIn("Incomplete save", self.visit(words="saved drafts"))
            self.assertIn("Private only", self.visit(words="saved open 1"))
            with self.assertRaisesRegex(SystemExit, "Incomplete"):
                self.visit(words="saved send 1")
            preview = self.visit("1", "json", words="task drafts")
            self.assertIn("Private only", preview)
            self.assertNotIn("Review distribution", preview)
            self.assertIn('"audience": "partner"', preview)
            with self.assertRaisesRegex(SystemExit, "saved drafts"):
                self.visit(words="publish " + str(next(Path().glob("*-v2.md"))))
            send.assert_not_called()
            self.create(self.command + " --since 2025-12-31")
            self.assertEqual(before, self.checkpoint.read_bytes())
            self.visit(words="saved drafts")
            self.visit("yes", words="saved send 1")
            with self.assertRaisesRegex(SystemExit, "attempted"):
                self.visit("yes", words="saved send 1")
            send.assert_called_once()
            self.create(self.command)
            self.assertNotEqual(before, self.checkpoint.read_bytes())
            self.assertEqual(previous, {p: p.read_bytes() for p in previous})
            self.assertEqual(len(artifacts.catalogue(config.load_config(self.file), {"report"})), 3)
            self.assertIn("Incomplete save", self.visit(words="saved drafts"))
            with self.assertRaisesRegex(SystemExit, "Incomplete"):
                self.visit(words="saved send 3")
            self.visit("yes", words="saved send 4")
            self.assertEqual(send.call_count, 2)

    def test_interruption_at_each_boundary(self):
        from core import resources
        self.create(self.command)
        before = self.checkpoint.read_bytes()
        write, save, replace = output.required_file, state.save_state, resources.commit_temp

        def interrupt_file(path, checkpoint):
            if str(path).endswith(stage):
                raise KeyboardInterrupt
            return write(path, checkpoint)

        def interrupt_catalogue(path, item, **kwargs):
            if stage == "catalogue" and item.get("receipt"):
                raise KeyboardInterrupt
            return save(path, item, **kwargs)

        def interrupt_commit(temp, path):
            if stage == "commit" and Path(path).name == self.checkpoint.name:
                # A separate reader sees a registered pair before comparison commit.
                self.assertIn("Incomplete save", self.visit(words="saved drafts"))
                with self.assertRaisesRegex(SystemExit, "Incomplete"):
                    self.visit(words="saved send 1")
                raise KeyboardInterrupt
            replace(temp, path)

        with self.teams() as send:
            for stage in (".md", ".json", "catalogue", "commit"):
                with self.subTest(stage=stage), patch("core.output.required_file", side_effect=interrupt_file), \
                        patch("core.state.save_state", side_effect=interrupt_catalogue), \
                        patch("core.resources.commit_temp", side_effect=interrupt_commit):
                    preview = self.visit(words="task report --format both --period comparison " + self.command)
                    self.assertIn("Draft incomplete", preview)
                    self.assertNotIn("Done. Report", preview)
                    self.assertEqual(self.checkpoint.read_bytes(), before)
                    self.assertEqual(len(artifacts.catalogue(config.load_config(self.file), {"report"})), 1)
                    if stage != ".md":
                        self.assertIn("Incomplete save", self.visit(words="saved drafts"))
                        with self.assertRaisesRegex(SystemExit, "Incomplete"):
                            self.visit(words="saved send 1")
            send.assert_not_called()

    def test_interrupt_after_atomic_commit_reports_actual_status(self):
        save = state.save_state

        def after(path, data, **kwargs):
            save(path, data, **kwargs)
            if Path(path).name == self.checkpoint.name:
                raise KeyboardInterrupt

        with patch("core.state.save_state", side_effect=after):
            out = self.visit(words="task report --format both --period comparison " + self.command)
        self.assertIn("saved before interruption", out)
        self.assertNotIn("Draft incomplete", out)
        self.assertIn("SDX", state.load_checkpoint(self.checkpoint))
        self.assertEqual(len(artifacts.catalogue(config.load_config(self.file), {"report"})), 1)

    def test_changed_markdown_cannot_acquire_approval_during_preview(self):
        def change(*args):
            next(Path().glob("update*.md")).write_text("Other content", encoding="utf8")

        with self.teams() as send, patch("core.terminal.show", side_effect=change):
            with self.assertRaisesRegex(SystemExit, "changed"):
                self.create(self.command)
            self.assertFalse(self.checkpoint.exists())
            self.assertIn("Incomplete save", self.visit(words="saved drafts"))
            with self.assertRaises(SystemExit):
                self.visit(words="saved send 1")
            send.assert_not_called()


class Periods(Reports):
    def test_first_look_and_same_local_day_all_audiences(self):
        for who in ("pm", "leadership", "work", "developer", "analyst", "service-designer", "partner"):
            args = "-w SDX --facts --audience " + who
            with self.subTest(audience=who):
                preview, md, data = self.create(args)
                period = data["window"]
                self.assertIsNone(period["start"])
                first, = period["comparisons"]
                self.assertTrue(first["first_look"])
                self.assertIsNone(first["start"])
                for content in (preview, md):
                    self.assertIn("first look", content.lower())
                suffix = "_" + who if who != "pm" else ""
                memory = Path("report_state" + suffix + ".json")
                previous = state.load_checkpoint(memory)["SDX"]["_ran_at"]
                start = str(window.parse_date(previous))
                preview, md, data = self.create(args)
                period = data["window"]
                self.assertEqual(period["start"], start)
                row, = period["comparisons"]
                self.assertEqual(row["start"], start)
                self.assertFalse(row["first_look"])
                self.assertEqual(row.get("workstream"), "SDX" if who != "partner" else None)
                self.assertIn("from " + start, md.lower())
                self.assertIn(start, preview)
                if who == "partner":
                    self.assertNotIn("SDX", json.dumps(data))
                self.assertNotEqual(previous, state.load_checkpoint(memory)["SDX"]["_ran_at"])

    def test_partner_mixed_history_only_describes_eligible_work(self):
        self.issues["APS-2"]["labels"] = ["partner-visible"]
        state.save_state("report_state_partner.json", {"SDX": {"_ran_at": "2025-01-01"},
                                                     "ITK": {"_ran_at": "2024-01-01"}})
        preview, md, data = self.create("--product IP --facts --audience partner")
        self.assertIsNone(data["window"]["start"])
        self.assertEqual(data["window"]["comparisons"], [
            dict(start="2025-01-01", first_look=False), dict(start=None, first_look=True)])
        for text in (preview, md, json.dumps(data)):
            self.assertIn("2025-01-01", text)
            self.assertIn("First look", text)
        self.assertNotRegex(json.dumps(data), "ITK|APS|SDX|2024-01-01")

    def test_mixed_dates_local_calendar_and_explicit_periods(self):
        for who in ("leadership", "partner"):
            args = "--product IP --facts --audience " + who
            checkpoint = Path("report_state_" + who + ".json")
            stamp = "2025-01-01T02:15:00Z"
            state.save_state(checkpoint, {"SDX": {"_ran_at": stamp}})
            start = str(window.parse_date(stamp))
            preview, md, data = self.create(args)
            comparisons = data["window"]["comparisons"]
            self.assertIn(start, md)
            self.assertIn(start, preview)
            if who == "partner":
                self.assertNotRegex(json.dumps(data), r"SDX|APS|ITK|workstream")
                self.assertEqual(comparisons, [dict(start=start, first_look=False)])
            else:
                self.assertIsNone(data["window"]["start"])
                self.assertEqual({c["workstream"]: c["start"] for c in comparisons},
                                 {"SDX": start, "APS": None, "ITK": None})
                self.assertEqual(sum(c["first_look"] for c in comparisons), 2)
                saved = state.load_checkpoint(checkpoint)
                saved["APS"]["_ran_at"] = "2025-02-02"
                state.save_state(checkpoint, saved)
                _, md, data = self.create(args)
                self.assertIn("APS from 2025-02-02", md)
                self.assertIsNone(data["window"]["start"])
                self.assertFalse(any(c["first_look"] for c in data["window"]["comparisons"]))
            before = checkpoint.read_bytes()
            for period in ("--since 2025-01-01", "--sprint id:10"):
                preview, md, data = self.create(args + " " + period)
                window_data = data["window"]
                self.assertTrue(window_data["explicit"])
                self.assertNotIn("comparisons", window_data)
                self.assertIn(window_data["start"], md)
                self.assertIn(window_data["start"], preview)
                self.assertIn(window_data["end"], md)
                if period.startswith("--since"):
                    self.assertEqual(window_data["start"], "2025-01-01")
                elif who == "partner":
                    self.assertNotRegex(json.dumps(data), r"(?i)sprint|id:10")
                self.assertEqual(checkpoint.read_bytes(), before)
