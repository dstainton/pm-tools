"""Workstream selection must survive shared reads, preparation and delivery."""
import json
from pathlib import Path
from unittest.mock import patch

import requests
import yaml

from core import state
from tests import fake_jira
from tests.test_guided_r3 import Calendar, ReportJourney


class SharedEvidence(ReportJourney):
    partner = Path("report_state_partner.json")
    markers = ("SiblingChange", "EarlierSibling", "SelectedChange", "UnattributedProduct")

    def setUp(self):
        super().setUp()
        self.cfg = yaml.safe_load(self.file.read_bytes())
        for ws in self.cfg["workstreams"]:
            ws["confluence_space"] = ws["abbrev"]
        self.cfg["products"][0]["confluence_space"] = "IP"
        self.cfg.update(cache=dict(enabled=False),
                        publish=dict(teams=dict(enabled=True, webhook=self.jira.url + "/teams/webhook")))
        self.settings(**self.cfg)
        self.issues["APS-2"]["labels"] = ["partner-visible"]
        self.prior = {"SDX": {"_ran_at": "2026-12-13"}, "APS": {"_ran_at": "2026-12-26"}}
        for path in (self.memory, self.partner):
            state.save_state(path, self.prior)

    def shared(self, **options):
        for name, key, day in zip(self.markers, ("APS-2", "APS-2", "APS-1", ""), (25, 16, 16, 25)):
            self.add("IP", (name + " " + key).strip(), f"2026-12-{day}", body="Decision " + key,
                     labels=["partner-visible"], **options)

    def check_titles(self, expected, *surfaces):
        for text in surfaces:
            self.assertEqual([name for name in self.markers if name in text], expected)

    def test_product_and_single_workstream_from_equivalent_completed_reports(self):
        # Start from real saved reports for each audience. A calendar day in
        # this fixture is the same in UTC and Vancouver.
        for path in (self.memory, self.partner):
            path.unlink()
        for day, code in ((13, "SDX"), (26, "APS")):
            Calendar.day_number = day
            for who in ("pm", "partner"):
                self.visit(words=f"report --facts --audience {who} -w {code} --json --refresh")
        Calendar.day_number = 27
        self.shared()
        history = self.memory.read_bytes()
        partner_before = self.partner.read_bytes()
        aps = state.load_checkpoint(self.memory)["APS"]
        _, md, data = self.run_report(self.report.replace("-w SDX", "--product IP"))
        self.check_titles(["SelectedChange", "UnattributedProduct"], md, json.dumps(data))
        self.assert_query("IP", "2026-12-13")
        for command, answers in ((self.report, ()), ("task", ("4", "SDX", "pm", "", "both"))):
            self.memory.write_bytes(history)
            out, md, data = self.run_report(command, answers)
            self.assert_query("IP", "2026-12-13")
            self.check_titles(["SelectedChange"], md, json.dumps(data))
            self.assertNotRegex(out, "SiblingChange|EarlierSibling|UnattributedProduct")
            if answers:
                self.assertIn("SelectedChange", out)
            checkpoint = state.load_checkpoint(self.memory)
            self.assertEqual(checkpoint["APS"], aps)
            self.assertNotIn("ITK", checkpoint)
            self.assertEqual(self.partner.read_bytes(), partner_before)
        self.memory.write_bytes(history)
        before = set(Path().glob("*.md"))
        out = self.visit("6", "SDX", "", words="")
        path, = set(Path().glob("*.md")) - before
        self.check_titles(["SelectedChange"], out, path.read_text(encoding="utf8"))
        self.assertEqual(state.load_checkpoint(self.memory)["APS"], aps)

    def test_partner_preview_reopen_and_approved_delivery(self):
        self.shared()
        self.add("IP", "Unmarked APS-1", "2026-12-22")
        pm_before = self.memory.read_bytes()
        with patch("core.model.infer_partner", return_value="A factual update.") as infer, \
                patch("core.page_summaries.fill") as fill:
            out, md, data = self.run_report("task", ("4", "SDX", "partner", "", "both"))
        fill.assert_not_called()
        infer.assert_called_once()
        self.assertIn("SelectedChange", str(infer.call_args.args[1:]))
        self.visit(words="saved drafts")
        opened = self.visit(words="saved open 1")
        self.visit(words="saved drafts --companion")
        companion = self.visit(words="saved open 1 --companion")
        self.visit(words="saved drafts")
        ack = requests.Response()
        ack.status_code, ack._content = 200, b"1"
        ack.headers["Content-Type"] = "text/plain"
        with patch("core.writes.send_action", return_value=ack) as send:
            sent = self.visit("yes", words="saved send 1")
            send.assert_called_once()
        surfaces = [out, md, json.dumps(data), opened, companion, sent, str(send.call_args.args[1])]
        self.check_titles(["SelectedChange"], *surfaces)
        self.assertNotRegex(" ".join(surfaces + [str(infer.call_args.args[1:])]),
                            "Unmarked|SiblingChange|EarlierSibling|UnattributedProduct")
        self.assertEqual(self.memory.read_bytes(), pm_before)
        self.assertEqual(state.load_checkpoint(self.partner)["APS"], self.prior["APS"])

    def test_aps_period_and_contextual_parent_do_not_establish_ownership(self):
        self.shared()
        # APS contains work referring to APS-1, but does not own that Epic.
        self.add("IP", "OtherOwner APS-1", "2026-12-27")
        self.add("IP", "Recent APS-2", "2026-12-27")
        _, md, data = self.run_report(self.report.replace("-w SDX", "-w APS"))
        self.assert_query("IP", "2026-12-26")
        self.check_titles([], md, json.dumps(data))
        for text in (md, json.dumps(data)):
            self.assertNotIn("OtherOwner", text)
            self.assertIn("Recent", text)
        self.assertEqual(state.load_checkpoint(self.memory)["SDX"], self.prior["SDX"])

    def test_date_sprint_and_product_folder_before_page_or_section_summary(self):
        self.cfg["products"][0]["confluence_page_id"] = "1001"
        self.settings(**self.cfg)
        self.add("IP", "Platform", "2026-12-15")
        self.shared(ancestors=[{"id": "1001"}])
        self.add("IP", "Unknown APS-999", "2026-12-25", ancestors=[{"id": "1001"}])
        before = self.memory.read_bytes()
        sprint = dict(id=10, name="Winter", state="active", startDate="2026-12-13", endDate="2026-12-27")
        for suffix in (" --since 2026-12-13", " --sprint id:10"):
            with patch.object(fake_jira._Handler, "sprints", {"default": [sprint]}), \
                    patch("core.page_summaries.fill") as fill, \
                    patch("core.page_summaries.pick_epic", return_value="APS-1") as guess, \
                    patch("core.model.infer_report_section", return_value="Update") as section:
                out, md, data = self.run_report(self.report.replace("--facts", "") + suffix)
            self.assert_query("IP", "2026-12-13")
            self.assertIn("ancestor", str(self.queries))
            self.assertNotIn('space = "APS"', str(self.queries))
            self.assertNotIn('space = "ITK"', str(self.queries))
            guess.assert_not_called()
            section.assert_called_once()
            summarized = str([call.args[1] for call in fill.call_args_list])
            material = str(section.call_args.args[3:]) + str(section.call_args.kwargs["material"])
            self.check_titles(["SelectedChange"], md, json.dumps(data), summarized, material)
            self.assertNotIn("Unknown APS-999", out + md + json.dumps(data) + summarized + material)
            self.assertEqual(before, self.memory.read_bytes())


    def test_sole_member_team_pages_and_direct_links_require_positive_evidence(self):
        # Counting streams would treat an explicit selection as a portfolio.
        self.cfg["workstreams"] = self.cfg["workstreams"][:1]
        self.cfg["confluence"].update(team_page_id="1001", space="HQ")
        self.settings(**self.cfg)
        self.add("HQ", "Team", "2026-12-15")
        self.add("HQ", "GeneralTeam", "2026-12-23", ancestors=[{"id": "1001"}])
        self.add("HQ", "TeamForExchange APS-1", "2026-12-24", ancestors=[{"id": "1001"}])
        linked = self.add("IP", "LinkedDesign", "2026-12-25")
        self.add("IP", "ChildDesign", "2026-12-25", ancestors=[{"id": linked["id"]}])
        self.add("IP", "UnrelatedDesign", "2026-12-25")
        self.issues["APS-1"]["remote_links"] = [
            dict(application=dict(type="com.atlassian.confluence"),
                 object=dict(url="https://example/wiki/pages/" + linked["id"]))]
        _, md, data = self.run_report()
        for text in (md, json.dumps(data)):
            self.assertNotRegex(text, "UnrelatedDesign|GeneralTeam")
            for name in ("LinkedDesign", "ChildDesign", "TeamForExchange"):
                self.assertIn(name, text)
        _, md, _ = self.run_report(self.report.replace("-w SDX", "") + " --since 2026-12-13")
        self.assertIn("GeneralTeam", md)
        self.assertIn("UnrelatedDesign", md)

    def test_confirmed_overlap_uses_earliest_selected_owner_once(self):
        self.issues["APS-1"]["components"].append("API Platform")
        self.add("IP", "JointDesign APS-1", "2026-12-16")
        self.add("IP", "Unassigned", "2026-12-16")
        for selector, visible in (("SDX", True), ("APS", False), ("APS,SDX", True)):
            state.save_state(self.memory, self.prior)
            _, md, data = self.run_report(self.report.replace("-w SDX", "-w " + selector))
            self.assertEqual("JointDesign" in md, visible)
            rows = data["products"][0]["workstreams"]
            self.assertEqual(sum(p["title"] == "JointDesign APS-1" for r in rows for p in r["pages"]), int(visible))
            self.assertNotIn("Unassigned", json.dumps(data["products"][0]["pages"]))

    def test_shared_space_cannot_bypass_scope_in_brief_reopen_or_report(self):
        for ws in self.cfg["workstreams"]:
            ws["confluence_space"] = "IP"
        self.settings(**self.cfg)
        self.shared()
        _, md, data = self.run_report()
        self.check_titles(["SelectedChange"], md, json.dumps(data))
        with patch("core.page_summaries.fill") as fill:
            out = self.visit(words="brief -w SDX --facts --for Board --since 2026-12-13 --save-private Review")
            brief, = Path().rglob("*board*.md")
            reopened = self.visit(words="brief --reopen Review")
        self.check_titles(["SelectedChange"], brief.read_text(encoding="utf8"), out, reopened,
                          str([call.args[1] for call in fill.call_args_list]))

    def test_split_and_unsplit_registers_cannot_leak_through_space_or_memory(self):
        self.add("IP", "Register", "2026-12-23")
        for title, labels in (("PortfolioRisk", []), ("ExchangeRisk", ["SDX"]),
                              ("ApiRisk", ["APS"]), ("AmbiguousRisk", ["APS", "SDX"])):
            self.add("IP", title, "2026-12-24", labels=labels, ancestors=[{"id": "1001"}])
        reg = dict(type="risk", product="IP", name="Risks", space="IP", page_id="1001")
        self.settings(registers=[reg])
        _, md, data = self.run_report(self.report + " --since 2026-12-13")
        self.assertNotRegex(md + json.dumps(data), "PortfolioRisk|ExchangeRisk|ApiRisk|AmbiguousRisk")
        self.assertNotIn("ancestor = 1001", str(self.queries))
        self.settings(registers=[dict(reg, split="label")])
        previous = {"title": "Earlier observation", "labels": ["APS"], "version": 1}
        state.save_state(self.memory, dict(self.prior, _registers={"risk:1001": {"1004": previous}}))
        _, md, data = self.run_report()
        out = self.visit(words="brief -w SDX --facts --for Board --since 2026-12-13")
        for text in (md, json.dumps(data), out):
            self.assertNotRegex(text, "PortfolioRisk|ApiRisk|AmbiguousRisk|Earlier observation")
            self.assertIn("ExchangeRisk", text)
        history = state.load_checkpoint(self.memory)["_registers"]["risk:1001"]
        self.assertEqual(set(history), {"1003", "1004"})
        self.assertEqual(history["1004"], previous)
        self.assertEqual(history["1003"]["title"], "ExchangeRisk")


    def test_earlier_shared_report_stays_private_and_product_filter_is_distinct(self):
        from core import artifacts, config
        self.cfg["workstreams"] = self.cfg["workstreams"][:1]
        self.settings(**self.cfg)
        self.shared()
        self.visit(words="report --facts --audience partner --product IP --json --refresh")
        self.assertIn("No matching", self.visit(words="saved drafts -w SDX"))
        self.visit(words="report --facts --audience partner -w SDX --json --refresh")
        self.assertIn("1 report", self.visit(words="saved drafts -w SDX"))
        # Recreate the previous catalogue format without changing either file.
        root = artifacts.folder(config.load_config(self.file))
        for path in root.glob("item-*.json"):
            item = state.load_checkpoint(path)
            if item["workstream_only"]:
                del item["workstream_only"]
                state.save_state(path, item)
        before = {p: p.read_bytes() for p in Path().glob("update*")}
        self.assertIn("Private only", self.visit(words="saved drafts"))
        self.assertIn("Private only", self.visit(words="saved open 1"))
        with patch("core.writes.send_action") as send:
            with self.assertRaisesRegex(SystemExit, "unverified"):
                self.visit(words="saved send 1")
        send.assert_not_called()
        self.assertEqual(before, {p: p.read_bytes() for p in before})
