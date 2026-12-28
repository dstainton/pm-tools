"""Synthetic director update with the M4 corpus and the CLI fake Jira."""
import datetime as dt
import json
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from commands import report
from core import audience, epics, knowledge, pages, registers, report_evidence, report_render, sources
from core.cache import FetchCache
from tests.test_sources import CFG, FakeResponse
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

        empty = dict(results=[], start=0, size=0)
        access = patch("core.sources.send", return_value=FakeResponse(
            dict(operation="read", restrictions=dict(user=empty, group=empty))))
        self.access = access.start()
        self.addCleanup(access.stop)

    def read(self, *keys):
        return "\n".join(report_evidence.selected(self.cfg, [self.refs[k] for k in keys]))

    def test_explicit_read_restrictions_including_ancestors(self):
        clear = self.access.return_value.json()
        for denied in ({}, {"operation": "read"}, {"operation": "update"},
                       {"operation": "read", "restrictions": {"user": {}}},
                       {"operation": "read", "restrictions": {
                           "user": dict(results=[], start=0, size=0),
                           "group": dict(results=[{"name": "restricted"}], start=0, size=1)}}):
            with self.subTest(denied=denied):
                self.access.side_effect = [FakeResponse(clear), FakeResponse(clear), FakeResponse(clear),
                                           FakeResponse(denied)]
                text = self.read("22", "23")
                self.assertIn("withheld", text)
                self.assertNotIn("Juniper", text)
                _, url = self.access.call_args.args
                self.assertTrue(url.endswith("/10/restriction/byOperation/read"))
                self.assertEqual(self.access.call_args.kwargs["params"]["expand"],
                                 "restrictions.user,restrictions.group")
        self.access.side_effect = OSError("permission unknown")
        self.assertIn("withheld", self.read("22"))

    def test_live_child_conflict_withholds_whole_selection(self):
        from core import live
        self.assertIn("manual routing", self.read("22", "23"))
        with patch("core.sources.list_confluence_comments", return_value=([dict(
                id="900", body={"storage": {"value": "Reconsidered"}})], False)):
            live.read(self.f.db, self.cfg, "page", "22")
        self.assertIn("withheld", self.read("22", "23"))
        self.assertNotIn("manual routing", self.read("22"))
        self.assertIn("automatic", self.read("23"))

    def test_project_inherited_from_product(self):
        self.f.cfg["products"][0]["project"] = "OTHER"
        self.f.sync("confluence")
        row = next(r for r in self.f.hits("Juniper", project="OTHER", workstream="W")
                   if r["source_key"] == "22")
        self.refs["22"] = row["reference"]
        with patch.dict(self.cfg, _report_stream_filter=True):
            self.assertIn("manual routing", self.read("22"))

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
            from core import private_context
            private_context.save(cfg, "question", "question", references=args.leadership_ref)
            args.leadership_ref = []
            args.leadership_selection = "question:1,2"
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
        from core import audience
        for who in ("partner", "leadership", "work"):
            self.run_pm("report", "--audience", who, "--product", "IP", "--json")
            raw = self.read_output(rf"update_ip_{audience.file_label(who)}_.*\.json")
            md = self.read_output(rf"update_ip_{audience.file_label(who)}_.*\.md")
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
        text = self.read_output(r"update_.*_leadership_.*\.md")
        self.assertIn("withheld", text)
        self.assertIn("Secure exchange platform", text)
        path = Path(self.dir, f"update_sdx_leadership_{dt.date.today()}.json")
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
        self.assertIn("coverage incomplete", self.read_output(r"update_.*_leadership_.*\.md"))
        self.assertEqual(checkpoint.read_bytes(), b'{"previous": {}}')


class CorrectionTests(unittest.TestCase):
    def test_old_low_risk_requires_explicit_request(self):
        risk = dict(title="Supplier", status="Open", high=False, updated="2020-01-01",
                    fields={"Needed from": "Leadership"}, page_id="42")
        other = dict(risk, page_id="43", title="Leadership may be interested", fields={})
        cfg = {"_report_privacy": "leadership"}
        record = dict(type="risk", catalog=[risk, other], entries=[])
        current, = report._report_registers(cfg, [record])
        text = report_render.register_block(current, "leadership")
        self.assertIn("Leadership attention requested", text)
        self.assertIn("Supplier", text)
        self.assertNotIn("interested", text)
        record["entries"] = [dict(risk, change="changed"), dict(other, change="changed")]
        current, = report._report_registers(cfg, [record])
        self.assertEqual(len(current["entries"]), 1)
        self.assertEqual(report_render.register_block(current, "leadership").count("Supplier"), 1)

    def setUp(self):
        from tempfile import TemporaryDirectory
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        ws = dict(abbrev="W", name="Routing", product="P")
        self.cfg = dict(jira=dict(CFG), model={}, sharepoint={}, workstreams=[ws], _workstreams=[ws],
                        products=[dict(abbrev="P", name="Product")], comments={"enabled": False},
                        audiences={"leadership": {"exclude_labels": ["embargo"]}},
                        output={"directory": folder.name, "audience": "Director"})
        self.cfg["jira"]["_fetch_cache"] = FetchCache(folder.name, 300)
        self.args = Namespace(audience="leadership", json=True)
        for name, result in (("core.workstreams.scope_jql", "project = APP"),
                             ("core.workstreams.get_epic_keys", []),
                             ("commands.report._append_delivery", None),
                             ("core.model.infer_leadership", "Summary"),
                             ("core.model.infer_report_section", ""),
                             ("core.pages.gather", []),
                             ("core.page_summaries.fill", None)):
            mock = patch(name, return_value=result)
            self.addCleanup(mock.stop)
            setattr(self, name.split(".")[-1], mock.start())
        self._append_delivery.side_effect = lambda cfg, text, profile: text

    def test_incomplete_pagination_below_cap_retries_and_preserves_memory(self):
        checkpoint = self.path / "report_state_leadership.json"
        original = b'{"previous": {}}'
        checkpoint.write_bytes(original)
        first = dict(issues=[dict(key="APP-1", fields={"labels": []})], isLast=False, nextPageToken="t")
        for end in (dict(issues=[dict(key="APP-2")], nextPageToken="t"),
                    dict(issues=[], nextPageToken="u"), dict(issues=[], isLast=False),
                    dict(issues=[])):
            with self.subTest(end=end), patch("core.sources.send", side_effect=[
                    FakeResponse(page) for page in [first, end, first, end]]) as read:
                report.run(self.cfg, self.args)
                self.assertEqual(read.call_count, 4)
                self.assertEqual(checkpoint.read_bytes(), original)
                self.assertIn("coverage incomplete", next(self.path.glob("*.md")).read_text(encoding="utf8"))
        self.cfg["jira"]["max_results"] = 1
        with patch("core.sources.send", return_value=FakeResponse(dict(issues=first["issues"], isLast=True))) as read:
            report.run(self.cfg, self.args)
            self.assertEqual(read.call_count, 1)
            self.assertNotEqual(checkpoint.read_bytes(), original)

    def test_restricted_raw_records_stay_out_of_report_material_and_cache(self):
        restrictions = {"read": {"user": ["private-principal"]}}
        hidden = dict(summary="Hidden milestone", issuetype={"name": "Milestone"},
                      restrictions=restrictions, duedate="2042-01-01")
        public = dict(summary="Visible commitment", issuetype={"name": "Commitment"}, labels=[],
                      issuelinks=[dict(type={"outward": "blocks"}, outwardIssue={
                          "key": "APP-2", "fields": hidden})])
        issues = [dict(key="APP-1", fields=public), dict(key="APP-2", fields=hidden)]
        raw = dict(id="42", title="Hidden page", restrictions=restrictions)
        self.gather.side_effect = lambda cfg, *a, **kw: [
            pages.normalise(item, "") for item in pages.cache_fetch(cfg, "confluence", ("test",), lambda: [raw])]
        with patch.object(sources, "send", return_value=FakeResponse(dict(issues=issues, isLast=True))) as read:
            report.run(self.cfg, self.args)
            self.assertEqual(read.call_count, 1)
        self.assertEqual(self.fill.call_args.args[1], [])
        for value in [str(self.infer_report_section.call_args), str(self.infer_leadership.call_args),
                      *(p.read_text(encoding="utf8") for p in self.path.glob("update_*"))]:
            for denied in ("Hidden", "APP-2", "2042-01-01", "blocking link", "private-principal"):
                self.assertNotIn(denied, value)
        for path in self.path.glob("*.json"):
            self.assertNotIn("private-principal", path.read_text(encoding="utf8"))

    def test_exclusions_before_material_and_shared_outputs(self):
        hidden = dict(labels=["EmBargo"], summary="Hidden milestone", issuetype={"name": "Milestone"},
                      duedate="2042-01-01", issuelinks=[])
        public = dict(summary="Visible commitment", issuetype={"name": "Commitment"}, labels=[],
                      issuelinks=[dict(type={"outward": "blocks"}, outwardIssue={
                          "key": "APP-2", "fields": hidden})])
        issues = [dict(key="APP-1", fields=public), dict(key="APP-2", fields=hidden)]
        self.gather.return_value = [dict(page_id="42", title="Hidden entry"),
                                    dict(page_id="43", ancestor_ids=["40"], title="Hidden descendant")]
        record = dict(type="risk", root=dict(page_id="40", labels=["embargo"]), entries=[],
                      catalog=[dict(page_id="42", title="Hidden entry", high=True)])
        files = [dict(source="SharePoint", title="Hidden file", labels=["embargo"])]
        with patch("core.sources.send", return_value=FakeResponse(dict(issues=issues, isLast=True))), \
                patch("core.sources.fetch_sharepoint", return_value=(files, 2)), \
                patch("core.registers.gather", return_value=([record], set())):
            report.run(self.cfg, self.args)
        self.assertEqual(self.fill.call_args.args[1], [])
        for value in [str(self.infer_report_section.call_args), str(self.infer_leadership.call_args),
                      *(p.read_text(encoding="utf8") for p in self.path.glob("update_*"))]:
            for denied in ("Hidden", "APP-2", "2042-01-01", "blocking link"):
                self.assertNotIn(denied, value)
        self.assertIn("Visible commitment", next(self.path.glob("*.md")).read_text(encoding="utf8"))


class OperationalRestrictionTests(unittest.TestCase):
    restrictions = {"read": {"user": ["private-principal"]}}

    def test_confluence_pages_and_register_catalogue(self):
        raw = dict(id="42", title="Restricted decision", labels=["partner-visible"],
                   restrictions=self.restrictions, version={"number": 1, "when": "2020-01-01"})
        page = pages.normalise(raw, "")
        reg = dict(type="decision", name="Choices", page_id="40", partner_visible=True)
        root = dict(id="40", title="Choices")
        with patch.object(sources, "fetch_confluence_page", return_value=root), \
                patch.object(sources, "fetch_confluence_results", side_effect=[[raw], []]):
            record = registers.gather_one({}, reg, {"start": dt.date(2025, 1, 1)}, {})
        for item in (page, record["catalog"][0]):
            self.assertIs(item.get("restricted"), True)
            self.assertNotIn("private-principal", str(item))
        for privacy in ("partner", "leadership"):
            cfg = {"_report_privacy": privacy}
            self.assertFalse(report._report_pages(cfg, [page]))
            self.assertFalse(report._report_registers(cfg, [record])[0]["catalog"])
            restricted_root = pages.normalise(dict(root, restricted=True), "")
            self.assertFalse(report._report_registers(cfg, [dict(record, root=restricted_root)]))

    def test_jira_restrictions_survive_report_normalization(self):
        fields = dict(labels=["partner-visible"], issuetype={"name": "Epic"}, summary="Hidden Epic")
        linked = dict(key="APP-9", fields=dict(restrictions=self.restrictions))
        public = dict(key="APP-3", fields=dict(summary="Public", issuelinks=[
            dict(type={"outward": "blocks"}, outwardIssue=linked)]))
        raw = [dict(key="APP-1", fields=fields, restricted=True),
               dict(key="APP-2", fields=dict(fields, restrictions=self.restrictions)), public]
        with patch.object(sources, "search_issues", return_value=raw):
            items, _ = sources.fetch_jira(dict(CFG, _report_links=True), "project = APP", "W", 1)
        self.assertNotIn("private-principal", str(items))
        for item in items[:2]:
            self.assertIs(item.get("restricted"), True)
        self.assertIs(items[2]["links"][0].get("restricted"), True)
        for privacy in ("partner", "leadership"):
            visible = report._visible_issues({"_report_privacy": privacy}, items)
            self.assertEqual([item["key"] for item in visible], ["APP-3"])
            self.assertFalse(visible[0]["links"])

    def test_supporting_epic_reads_honour_top_level_and_field_restrictions(self):
        parent = dict(key="APP-1", restrictions=self.restrictions,
                      fields=dict(issuetype={"name": "Epic"}, summary="Hidden parent"))
        child = dict(key="APP-2", fields=dict(parent={"key": "APP-1"}, restricted=True))
        cfg = report._report_config({"jira": dict(CFG)}, "leadership")
        with patch.object(sources, "fetch_issues_by_key", return_value=[parent]):
            _, facts = epics.parent_map(cfg, [{"key": "APP-2", "parent": "APP-1"}], ["Epic"])
        self.assertNotIn("APP-1", facts)
        with patch.object(sources, "search_issues", return_value=[child]):
            counts = epics.child_counts(cfg, ["APP-1"], cfg)
        self.assertEqual(counts["APP-1"]["total"], 0)
