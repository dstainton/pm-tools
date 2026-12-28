"""Report period and file-integrity regressions using only disposable services."""
import datetime as dt
import json
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import unquote_plus

import requests
import yaml

from core import artifacts, config, resources, state, window
from tests import fake_jira, test_cli_end_to_end as cli
from tests.test_journeys import Journey


class Calendar(dt.date):
    day_number = 27

    @classmethod
    def today(cls):
        return cls(2026, 12, cls.day_number)


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        instant = cls(2026, 12, Calendar.day_number, 17, tzinfo=dt.timezone.utc)
        return instant.astimezone(tz) if tz else instant.astimezone().replace(tzinfo=None)


class ReportJourney(Journey):
    report = "report -w SDX --audience pm --facts --json --refresh"
    memory = Path("report_state.json")

    def setUp(self):
        super().setUp()
        self.pages = []
        for change in (patch.object(fake_jira._Handler, "pages", self.pages),
                       patch.object(dt, "datetime", Clock), patch.object(dt, "date", Calendar),
                       patch.object(Calendar, "day_number", 27)):
            change.start()
            self.addCleanup(change.stop)

    def add(self, space, title, day, **extras):
        page = dict(cli.pages()[0], id=str(1001 + len(self.pages)), space=space, title=title,
                    when=day, **extras)
        self.pages.append(page)
        return page

    def run_report(self, command=None, answers=()):
        before = set(Path().glob("update*.md"))
        self.jira.calls.clear()
        terminal = self.visit(*answers, words=command or self.report)
        path, = set(Path().glob("update*.md")) - before
        self.queries = [unquote_plus(path).split("cql=")[1].split("&")[0]
                        for _, path, *_ in self.jira.calls if "cql=" in path]
        return terminal, path.read_text(encoding="utf8"), json.loads(path.with_suffix(".json").read_bytes())

    def assert_query(self, space, start):
        queries = [q for q in self.queries if f'space = "{space}"' in q and "lastmodified <" in q]
        self.assertEqual(len(queries), 1, self.queries)
        self.assertIn(f"lastmodified >= '{start}'", queries[0])
        self.assertIn("lastmodified < '2026-12-28'", queries[0])


class Retrieval(ReportJourney):
    def test_long_and_short_history_from_real_first_report(self):
        page = self.add("SDX", "Original", "2026-12-11")
        for first, edited, included in [(13, 16, True), (26, 23, False)]:
            with self.subTest(first=first):
                Calendar.day_number = first
                self.run_report()
                start = f"2026-12-{first}"
                self.assertEqual(str(window.parse_date(state.load_checkpoint(self.memory)["SDX"]["_ran_at"])), start)
                title = f"Decision: winter milestone {edited}"
                page.update(title=title, version=2, when=f"2026-12-{edited}T19:00:00Z")
                Calendar.day_number = 27
                for suffix in ("", " --since " + start):
                    previous = self.memory.read_bytes()
                    out, md, data = self.run_report(self.report + suffix)
                    self.assert_query("SDX", start)
                    self.assertIn(start, out)
                    self.assertIn(start, md)
                    self.assertEqual(data["window"]["start"], start)
                    self.assertIn("current", md.lower())
                    self.assertEqual(title in md, included)
                    self.assertEqual(title in json.dumps(data), included)
                    self.assertEqual(title in self.memory.read_text(encoding="utf8"), included)
                    self.assertEqual(previous == self.memory.read_bytes(), bool(suffix))
                    self.assertNotIn("Source coverage incomplete", out)

    def test_first_look_seven_days_long_absence_and_audience(self):
        self.add("SDX", "Prior decision", "2026-11-11")
        self.add("SDX", "Opening day", "2026-12-20")
        self.add("SDX", "Later edit", "2026-12-28")
        _, md, data = self.run_report()
        self.assert_query("SDX", "2026-12-20")
        self.assertTrue(data["window"]["comparisons"][0]["first_look"])
        self.assertIsNone(data["window"]["start"])
        self.assertIn("Opening day", md)
        self.assertNotRegex(md, "Prior decision|Later edit")
        state.save_state(self.memory, {"SDX": {"_ran_at": "2026-12-20"}})
        _, md, data = self.run_report()
        self.assert_query("SDX", "2026-12-20")
        self.assertFalse(data["window"]["comparisons"][0]["first_look"])
        self.assertEqual(data["window"]["start"], "2026-12-20")
        before = self.memory.read_bytes()
        state.save_state("report_state_leadership.json", {"SDX": {"_ran_at": "2026-11-01"}})
        terminal, md, data = self.run_report(self.report.replace("audience pm", "audience leadership"))
        self.assert_query("SDX", "2026-11-01")
        self.assertIn("2026-11-01", terminal)
        self.assertIn("2026-11-01", md)
        self.assertEqual(data["window"]["start"], "2026-11-01")
        self.assertEqual(self.memory.read_bytes(), before)

    def test_mixed_periods_shared_pages_and_epics(self):
        cfg = yaml.safe_load(self.file.read_bytes())
        for ws in cfg["workstreams"]:
            ws["confluence_space"] = ws["abbrev"]
        cfg["products"][0]["confluence_space"] = "IP"
        cfg["confluence"].update(team_page_id="1001", space="HQ")
        self.settings(**cfg)
        self.add("HQ", "Team", "2026-10-03")
        self.add("HQ", "Team activity", "2026-12-15", ancestors=[{"id": "1001"}])
        self.add("HQ", "Stale team APS-2", "2026-12-15", ancestors=[{"id": "1001"}])
        self.add("IP", "Shared design", "2026-12-17")
        self.add("IP", "Stale product APS-2", "2026-12-16")
        self.add("IP", "Eligible design APS-1", "2026-12-16")
        self.add("SDX", "Earlier SDX", "2026-12-16")
        self.add("APS", "Outside APS", "2026-12-23")
        self.add("ITK", "Earlier ITK", "2026-12-17")
        state.save_state(self.memory, {"SDX": {"_ran_at": "2026-12-13"}, "APS": {"_ran_at": "2026-12-26"}})
        out, md, data = self.run_report("report --audience pm --facts --json --refresh")
        for space, start in [("SDX", 13), ("APS", 26), ("ITK", 20), ("IP", 13), ("HQ", 13)]:
            self.assert_query(space, f"2026-12-{start}")
        for key, day in [("APS-1", 13), ("APS-2", 26)]:
            self.assertRegex(str(self.jira.calls), rf'{key}\)\).*?resolved >= "2026-12-{day}"')
        for text in (md, json.dumps(data)):
            self.assertNotRegex(text, "Stale team|Stale product|Outside APS|Earlier ITK")
            for name in ("Earlier SDX", "Shared design", "Team activity", "Eligible design"):
                self.assertIn(name, text)
        self.assertNotIn("_report_starts", json.dumps(data))
        self.assertIsNone(data["window"]["start"])
        self.assertIn("first look", out.lower())

    def test_local_midnight_and_guided_routes_leave_other_histories_alone(self):
        self.settings(cache=dict(enabled=False))
        self.visit(words="brief -w SDX --for Board --facts")
        self.visit(words="changes -w SDX")
        other = {p: p.read_bytes() for p in [*Path("briefs").glob("*.json"), *Path().glob("changes.json*")]}
        self.assertGreaterEqual(len(other), 2)
        stamp = "2026-12-14T04:18:00Z"
        expected = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()
        self.add("SDX", "Boundary update", stamp)
        for answers in (("4", "SDX", "pm", "", "both"), ("6", "SDX", "")):
            state.save_state(self.memory, {"SDX": {"_ran_at": stamp}})
            with self.subTest(option=answers[0]):
                before = set(Path().glob("update*.md"))
                self.jira.calls.clear()
                out = self.visit(*answers, words="")
                path, = set(Path().glob("update*.md")) - before
                self.assertIn("lastmodified >= '" + expected + "'", unquote_plus(str(self.jira.calls)))
                self.assertIn(expected, out)
                self.assertIn("Boundary update", path.read_text(encoding="utf8"))
                self.assertEqual(other, {p: p.read_bytes() for p in other})

    def test_incomplete_undated_and_interrupted_reads_preserve_prior_comparison(self):
        state.save_state(self.memory, {"SDX": {"_ran_at": "2026-12-13"}})
        before = self.memory.read_bytes()
        self.add("SDX", "Unverified date", "unknown")
        out, md, data = self.run_report()
        self.assertIn("coverage incomplete", out.lower())
        self.assertNotIn("Unverified date", md)
        self.assertEqual(self.memory.read_bytes(), before)
        with patch("core.sources.fetch_confluence_results", side_effect=requests.Timeout):
            out, md, data = self.run_report()
            self.assertIn("coverage incomplete", md.lower())
            self.assertEqual(self.memory.read_bytes(), before)
        with patch("core.sources.fetch_confluence_results", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            self.run_report()
        self.assertEqual(self.memory.read_bytes(), before)

    def test_split_register_retains_current_status_separate_from_activity(self):
        from core import registers
        cfg = config.load_config(self.file)
        cfg["_workstreams"] = cfg["workstreams"]
        cfg["registers"] = [dict(name="Decisions", type="decision", page_id="1001", split="label")]
        self.add("DEC", "Register", "2026-12-18")
        for code in ("SDX", "APS"):
            self.add("DEC", code + " decision", "2026-12-16", labels=[code], ancestors=[{"id": "1001"}])
        previous = {"SDX": {"_ran_at": "2026-12-13"}, "APS": {"_ran_at": "2026-12-26"}}
        period = window.report_collection(window.resolve(cfg), previous, cfg["_workstreams"])
        self.jira.calls.clear()
        records, _ = registers.gather(cfg, period, previous)
        queries = unquote_plus(str(self.jira.calls))
        self.assertIn("lastmodified >= '1970-01-01'", queries)  # current catalogue
        self.assertIn("lastmodified >= '2026-12-13'", queries)
        by_code = {r["scope"]["workstream"]: r for r in records}
        self.assertEqual([r["title"] for r in by_code["SDX"]["entries"]], ["SDX decision"])
        self.assertEqual(by_code["APS"]["entries"], [])
        self.assertFalse(by_code["APS"]["root"]["edited_in_window"])
        self.assertEqual(by_code["APS"]["catalog"][0]["title"], "APS decision")
        self.assertFalse(cfg["_register_incomplete"])

    def test_sharepoint_uses_established_period_instead_of_configured_lookback(self):
        from commands import report
        from core import sources
        cfg = config.load_config(self.file)
        cfg["sharepoint"] = dict(enabled=True, site_path="example", lookback_days=7, max_results=10)
        ws = dict(cfg["workstreams"][0], sharepoint_query="reports")
        files = [dict(id=str(i), name=name, lastModifiedDateTime=stamp)
                 for i, (name, stamp) in enumerate([("early", "2026-12-12T15:00:00Z"),
                                                    ("middle", "2026-12-16T17:00:00Z"),
                                                    ("recent", "2026-12-23T20:00:00Z"),
                                                    ("later", "2026-12-28T19:00:00Z")])]
        send = sources.send

        def simulated(method, url, **kwargs):
            if not url.startswith("https://graph.microsoft.com/"):
                return send(method, url, **kwargs)
            response = requests.Response()
            response.status_code = 200
            response._content = json.dumps(dict(id="site", value=files)).encode()
            return response

        with patch("core.sources.get_graph_token", return_value="synthetic"), \
                patch("core.sources.send", side_effect=simulated):
            for start, titles in [("2026-12-13", ["middle", "recent"]), ("2026-12-26", [])]:
                result = report.prepare(report._report_config(cfg, "pm"), ws, {"SDX": {"_ran_at": start}},
                                        window.resolve(cfg))
                self.assertEqual([i["title"] for i in result["items"] if i["source"] == "SharePoint"], titles)


class PairIntegrity(Journey):
    report = "report -w SDX --audience partner --facts"
    paired = report + " --json"
    memory = Path("report_state_partner.json")

    def setUp(self):
        super().setUp()
        self.settings(publish={"teams": {"enabled": True, "webhook": self.jira.url + "/teams/webhook"}})
        ack = requests.Response()
        ack.status_code, ack._content = 200, b"1"
        ack.headers["Content-Type"] = "text/plain"
        call = patch("core.writes.send_action", return_value=ack)
        self.send = call.start()
        self.addCleanup(call.stop)
        self.visit(words=self.paired)
        self.originals = {p: p.read_bytes() for p in Path().glob("update*")}
        self.checkpoint = self.memory.read_bytes()

    def check_private(self, number=1):
        listing = self.visit(words="saved drafts")
        self.assertIn("Incomplete save", listing)
        with self.assertRaises(SystemExit):
            self.visit(words=f"saved send {number}")
        self.send.assert_not_called()
        self.assertEqual(self.memory.read_bytes(), self.checkpoint)
        self.assertEqual(self.originals, {p: p.read_bytes() for p in self.originals})
        self.assertEqual(len(artifacts.catalogue(config.load_config(self.file), {"report"})), 1)

    def test_preview_replacement_truncation_damage_and_recovery(self):
        for mode in ("wrong audience", "truncated", "corrupt", "missing", "both"):
            with self.subTest(mode=mode):
                before = set(Path().glob("update*"))

                def tamper(*args):
                    path, = set(Path().glob("update*.json")) - before
                    if mode == "missing":
                        path.unlink()
                    elif mode == "wrong audience":
                        replacement = path.with_suffix(".other")
                        replacement.write_bytes(b'{"audience":"leadership"}')
                        replacement.replace(path)
                    else:
                        path.write_bytes(b"" if mode == "truncated" else b"{")
                    if mode == "both":
                        path.with_suffix(".md").write_bytes(b"Other report")

                with patch("core.terminal.show", side_effect=tamper), self.assertRaisesRegex(SystemExit, "changed"):
                    self.visit(words=self.paired)
                self.check_private()
                self.assertIn("Private only", self.visit(words="saved open 1"))
                self.assertNotIn("Review distribution", self.visit("1", "", words="task drafts"))
        retained = {path: path.read_bytes() for path in Path().glob("update*")}
        self.visit(words=self.paired)
        self.assertEqual(retained, {path: path.read_bytes() for path in retained})
        self.assertNotEqual(self.memory.read_bytes(), self.checkpoint)
        self.visit(words="saved drafts")
        with self.assertRaisesRegex(SystemExit, "Incomplete"):
            self.visit(words="saved send 2")
        self.send.assert_not_called()
        self.visit("yes", words="saved send 1")
        self.send.assert_called_once()

    def test_change_during_registration_checkpoint_and_atomic_replacement(self):
        save, commit = state.save_state, resources.commit_temp
        for stage in ("registration", "checkpoint", "rename", "interrupted rename"):
            with self.subTest(stage=stage):
                before = set(Path().glob("update*.json"))

                def change():
                    path, = set(Path().glob("update*.json")) - before
                    path.write_bytes(b"{}")

                def concurrent(path, data, **options):
                    if ((stage == "registration" and data.get("receipt"))
                            or (stage == "checkpoint" and Path(path).name == self.memory.name)):
                        change()
                    return save(path, data, **options)

                injected = False

                def race(temp, path):
                    nonlocal injected
                    if stage.endswith("rename") and Path(path).name == self.memory.name and not injected:
                        injected = True
                        change()
                        commit(temp, path)
                        if stage.startswith("interrupted"):
                            raise KeyboardInterrupt
                    else:
                        commit(temp, path)

                with patch("core.state.save_state", side_effect=concurrent), \
                        patch("core.resources.commit_temp", side_effect=race), \
                        self.assertRaisesRegex(SystemExit, "changed"):
                    self.visit(words=self.paired)
                self.check_private()

    def test_change_immediately_after_explicit_registration(self):
        commit = resources.commit_temp

        def race(temp, path):
            commit(temp, path)
            if Path(path).name.startswith("item-"):
                record = state.load_checkpoint(path)
                if record.get("complete"):
                    Path(record["companion"]).write_bytes(b"{}")

        with patch("core.resources.commit_temp", side_effect=race), self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words=self.paired + " --since 2026-12-13")
        self.check_private()
        self.assertIn("Private only", self.visit(words="saved open 1"))

    def test_explicit_pair_and_markdown_only(self):
        explicit = self.paired + " --since 2026-12-13"

        def tamper(*args):
            path, = set(Path().glob("update*.json")) - self.originals.keys()
            path.write_bytes(b"")

        with patch("core.terminal.show", side_effect=tamper), self.assertRaisesRegex(SystemExit, "changed"):
            self.visit(words=explicit)
        self.check_private()
        self.visit(words=explicit)
        self.assertEqual(self.checkpoint, self.memory.read_bytes())
        self.visit(words="saved drafts")
        self.visit("yes", words="saved send 1")
        self.send.assert_called_once()
        self.visit(words=self.report)
        self.assertNotEqual(self.checkpoint, self.memory.read_bytes())
        self.visit(words="saved drafts")
        self.visit("yes", words="saved send 1")
        self.assertEqual(self.send.call_count, 2)
