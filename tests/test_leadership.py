"""Synthetic director update with the M4 corpus and the CLI fake Jira."""
import datetime as dt
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from commands import report
from core import audience, knowledge, report_evidence, report_render
from tests.knowledge_cases import corpus
from tests.test_cli_end_to_end import CliTestCase


class SelectionTests(unittest.TestCase):
    def setUp(self):
        context = corpus()
        f = self.f = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.cfg = dict(f.cfg, _workstreams=f.cfg["workstreams"])
        for key in ("20", "21", "22", "23", "31", "32"):
            f.pages[key].update(status="current", metadata={"labels": {"results": [
                {"name": "leadership-visible"}]}})
        f.pages["23"]["version"] = {"number": 3, "when": "2025-02-02"}
        f.sync("confluence")
        self.refs = {r["source_key"]: r["reference"] for q in ("Quartz", "Juniper", "Dune", "Orchid")
                     for r in f.hits(q) if r["kind"] == "page"}

    def read(self, *keys):
        return "\n".join(report_evidence.selected(self.cfg, [self.refs[k] for k in keys]))

    def test_recorded_status_and_replacement(self):
        text = self.read("22", "23")
        for fact in ("manual routing", "Accepted", "automatic", "Proposed", "cannot replace",
                     "page 23, revision 3", "block 1", "pageId=22"):
            self.assertIn(fact, text)
        self.assertIn("took effect on 2025-03-01", self.read("20", "21"))
        self.assertIn("unconfirmed", self.read("21"))
        self.assertIn("conflict", self.read("31", "32"))

    def test_one_failed_reference_withholds_entire_comparison(self):
        def withheld(*keys):
            text = self.read(*keys)
            self.assertIn("withheld", text)
            for word in ("Juniper", "Orchid", "pageId", "Record", "routing"):
                self.assertNotIn(word, text)

        withheld("22", "11")
        with patch.object(knowledge, "MAX_AGE", -1):
            withheld("22")
        with patch.dict(self.cfg, _workstreams=[dict(abbrev="X", product="Y")]):
            withheld("22")
        with patch.dict(self.cfg, audiences={"leadership": {"exclude_labels": ["leadership-visible"]}}):
            withheld("22")
        for change in (dict(restrictions={"read": True}), dict(version={"number": 4}),
                       dict(status="draft"), dict(ancestors=[]), dict(metadata={"labels": {"results": []}})):
            with patch.dict(self.f.pages["23"], change):
                withheld("22", "23")
        with patch("core.sources.fetch_confluence_page", side_effect=OSError("private")):
            withheld("22")
        knowledge.purge(self.f.db)
        withheld("22")

    def test_progress_surrounds_live_check_and_failure(self):
        from core import progress
        stages = []

        def unavailable(cfg, key):
            self.assertTrue(progress.busy())
            stages.append(key)
            raise OSError("private failure")

        with patch("core.sources.fetch_confluence_page", side_effect=unavailable):
            self.assertIn("withheld", self.read("22"))
        self.assertEqual(stages, ["22"])
        self.assertFalse(progress.busy())

    def test_exclusions_and_operational_overlap(self):
        cfg = dict(self.cfg, _report_privacy="leadership")
        hidden = dict(title="Secret", labels=["leadership-visible"])
        self.assertFalse(report._report_pages(cfg, [hidden]))
        record = dict(type="decision", catalog=[hidden], entries=[hidden], snapshot_catalog=[hidden])
        self.assertNotIn("Secret", str(report._report_registers(cfg, [record])))
        with patch.dict(self.cfg, _report_cached=True):
            self.assertIn("withheld", self.read("22"))
        with patch.dict(self.cfg, _report_stream_filter=True, _workstreams=[dict(abbrev="Y", product="P")]):
            self.assertIn("withheld", self.read("22"))
        with patch.dict(self.f.pages["22"]["metadata"]["labels"], results=[{"name": "leadership-visible"},
                                                                          {"name": "restricted"}]):
            self.assertIn("withheld", self.read("22"))

    def test_reviewed_report_uses_no_new_model_input_or_private_preparation(self):
        from argparse import Namespace
        cfg = dict(self.cfg, output={"directory": str(self.f.path), "audience": "Director"},
                   model={}, sharepoint={})
        args = Namespace(audience="leadership", json=True, publish=True,
                         leadership_ref=[self.refs["22"], self.refs["23"]],
                         confirm_leadership_sharing=True)
        row = dict(first_run=True, items=[], new=[], changed=[], dropped=[], epics=[],
                   snapshot={}, change_block="First run")
        cfg["_workstreams"] = [dict(cfg["workstreams"][0], name="Routing")]
        with patch("commands.report.prepare", return_value=row), \
                patch("core.registers.gather", return_value=([], set())), \
                patch("core.model.infer_report_section", return_value="") as section, \
                patch("core.model.infer_leadership", return_value="Generated review") as summary, \
                patch("commands.report._append_delivery", side_effect=lambda cfg, text, profile: text), \
                patch("commands.publish.publish_file") as publish, \
                patch("commands.inbox._load", side_effect=AssertionError("private")):
            report.run(cfg, args)
        path = Path(publish.call_args.args[2])
        for file in (path, path.with_suffix(".json")):
            text = file.read_text(encoding="utf-8")
            self.assertIn("cannot replace", text)
            self.assertIn("Generated review", text)
        self.assertNotIn("Juniper", str(section.call_args) + str(summary.call_args))
        self.assertNotIn("Juniper", (self.f.path / "report_state_leadership.json").read_text())


class ReportTests(CliTestCase):
    def test_shared_json_has_only_audience_material(self):
        self.run_pm("note", "--follow-up", "Private follow-up")
        for who in ("partner", "leadership", "work"):
            self.run_pm("report", "--audience", who, "--product", "IP", "--json")
            raw = self.read_output(rf"weekly_report_{who}_.*\.json")
            md = self.read_output(rf"weekly_report_{who}_.*\.md")
            data = json.loads(raw)
            self.assertEqual(data["audience"], who)
            self.assertTrue(any(s.get("tables") for s in data["sections"]))
            self.assertIn("Secure exchange platform", raw)
            for section in data["sections"]:
                for line in section["lines"]:
                    self.assertIn(line, md)
            hidden = ["A. Lee", "Private follow-up", "body_text", "updated_by"]
            if who != "work":
                hidden += ["APS-10"]
            if who == "partner":
                hidden += ["Public API foundations", "http", "APS-1"]
            for word in hidden:
                self.assertNotIn(word, raw + md)

    def test_missing_optional_snapshot_and_checkpoint(self):
        args = ["report", "--audience", "leadership", "--leadership-ref", "0"*64,
                "--confirm-leadership-sharing", "--json", "-w", "SDX"]
        checkpoint = Path(self.dir, "report_state_leadership.json")
        previous = b'{"other": {}}'
        checkpoint.write_bytes(previous)
        self.run_pm(*args, "--since", "2025-01-01")
        self.assertEqual(checkpoint.read_bytes(), previous)
        text = self.read_output(r"weekly_report_leadership_.*\.md")
        self.assertIn("withheld", text)
        self.assertIn("Secure exchange platform", text)
        path = Path(self.dir, f"weekly_report_leadership_{dt.date.today()}.json")
        path.rename(path.with_suffix(".old"))
        path.mkdir()
        self.run_pm(*args, expect=1)
        self.assertEqual(checkpoint.read_bytes(), previous)

    def test_scope_guards(self):
        for who, flags in (("partner", ["--confirm-leadership-sharing"]), ("leadership", [])):
            result = self.run_pm("report", "--audience", who, "--leadership-ref", "private", *flags, expect=1)
            self.assertIn("checking permission", result)

    def test_explicit_targets_and_unconfirmed_child_link(self):
        row = dict(first_run=False, dropped=[1], new=[], changed=[], items=[
            dict(source="Jira", key="APP-1", status_category="indeterminate", links=[]),
            dict(source="Jira", key="APP-2", epic="APP-1", issuetype="Milestone", due="2027-01-01",
                 status_category="new", summary="Pilot", links=[
                     dict(direction="outward", relation="blocks", key="OTHER-5")])])
        text = str(report._leadership_facts({}, row, {"APP-1"}))
        for word in ("Unconfirmed", "Work under APP-1 blocks", "Pilot", "2027-01-01", "absent"):
            self.assertIn(word, text)
        self.assertNotIn("APP-2", text)
        self.assertNotIn("OTHER-5", text)

    def test_old_request_is_distinct_from_general_open_work(self):
        entry = dict(status="Pending", title="Old review", fields={"Needed from": "Leadership"})
        record = dict(type="decision", catalog=[entry, dict(entry, title="Other", fields={},
                                                           labels=["no-leadership"])])
        text = report_render.register_block(record, "leadership")
        self.assertEqual(text.count("Leadership attention requested"), 1)
        self.assertEqual(text.count("Outstanding decision"), 2)
        opts = audience.settings({})["partner"]
        denied = dict(labels=["internal", "partner-visible"])
        self.assertFalse(audience.partner_visible_page(denied, opts))
        self.assertFalse(audience.partner_visible_epic(denied, dict(partner_visible=True), opts))

    def test_capped_report_does_not_advance(self):
        path = Path(self.dir, "config.yaml")
        path.write_text(path.read_text(encoding="utf-8").replace("max_results: 500", "max_results: 1"),
                        encoding="utf-8")
        checkpoint = Path(self.dir, "report_state_leadership.json")
        checkpoint.write_bytes(b'{"previous": {}}')
        self.run_pm("report", "--audience", "leadership", "-w", "SDX")
        self.assertIn("coverage incomplete", self.read_output(r"weekly_report_leadership_.*\.md"))
        self.assertEqual(checkpoint.read_bytes(), b'{"previous": {}}')
