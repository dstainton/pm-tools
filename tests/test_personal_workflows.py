"""Integrated personal workflows with synthetic records and no external writes."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import requests

from commands import awareness, brief, inbox, today
from core import knowledge, progress, sources
from pm import build_parser
from tests.knowledge_cases import corpus


class PersonalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.parse = build_parser().parse_args
        streams = [dict(abbrev="A", product="P"), dict(abbrev="B", product="Q")]
        self.cfg = dict(state=dict(local_path=temp.name), output=dict(directory=temp.name),
                        today=dict(state_file=str(self.root / "today.json")),
                        jira=dict(base_url="https://jira.example.org"),
                        products=[dict(abbrev="P", name="Pay"), dict(abbrev="Q", name="Queue")],
                        workstreams=streams, _workstreams=streams[:1])
        self.out, self.private = io.StringIO(), io.StringIO()
        for context in (redirect_stdout(self.out), redirect_stderr(self.private), progress.running()):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def test_follow_up_round_trip_and_scope(self):
        self.root.joinpath("inbox.json").write_text(
            '{"next":2,"notes":[{"n":1,"text":"old","workstream":"A"}]}')
        with patch("core.model.call_model") as model:
            inbox.run_inbox(self.cfg, self.parse(["inbox", "edit", "1", "--follow-up"]))
            inbox.run_note(self.cfg, self.parse(["note", "other", "--product", "Q", "--follow-up"]))
            inbox.run_note(self.cfg, self.parse(["note", "quick"]))
            args = self.parse(["today", "--product", "Pay"])
            self.assertEqual([n["n"] for n in awareness.notes(self.cfg, args)], [1])
            self.assertTrue(awareness.notes(self.cfg, args)[0]["follow_up"])
            inbox.run_inbox(self.cfg, self.parse(["inbox", "edit", "1", "--clear-follow-up"]))
            self.assertFalse(awareness.notes(self.cfg, args)[0]["follow_up"])
            inbox.run_inbox(self.cfg, self.parse(["inbox", "drop", "2"]))
            self.assertEqual([n["n"] for n in awareness.notes(self.cfg, self.parse(["today"]))], [1, 3])
            model.assert_not_called()

    def test_links_and_targets_from_same_request(self):
        raw = [dict(key="APP-1", fields=dict(duedate="2030-01-01", issuelinks=[
            dict(type=dict(outward="blocks"), outwardIssue=dict(key="APP-2")),
            dict(type=dict(outward="blocks"), outwardIssue=dict(key="APP-3"))])),
            dict(key="APP-2", fields=dict(issuelinks=[
                dict(type=dict(inward="is blocked by"), inwardIssue=dict(key="APP-1"))])),
            dict(key="APP-3", fields=dict(duedate="2020-01-01", status=dict(statusCategory=dict(key="done")))),
            dict(key="APP-4", fields=dict(summary="Possibly waiting for APP-5"))]
        with patch("core.sources.search_issues", return_value=raw) as search:
            items = sources.fetch_jira_detailed(self.cfg["jira"], "query", include_links=True)
            self.assertIn("issuelinks", search.call_args.kwargs["fields"])
        dates, links, warnings = awareness.delivery(self.cfg, items + items)
        self.assertEqual(len(dates), 1)
        self.assertIn("2030-01-01", dates[0])
        self.assertEqual(len(links), 1)
        self.assertIn("APP-1 blocks APP-2", links[0])
        self.assertIn("verify", links[0])
        self.assertIn("incomplete", warnings[0])

    def test_daily_catalogue_scope_cap_and_action_boundary(self):
        self.cfg["registers"] = [
            dict(type="decision", name="Team"), dict(type="risk", name="Pay", product="P"),
            dict(type="risk", name="Queue", product="Q"), dict(type="risk", name="A", workstream="A"),
            dict(type="decision", name="B", workstream="B"), dict(type="risk", name="Offline")]
        def listed(cfg, reg, root):
            self.assertTrue(progress.busy())
            if reg["name"] == "Offline":
                raise requests.Timeout
            return [dict(page_id=root + str(i), title=reg["name"] + str(i), updated="2020-01-01",
                         status=status, labels=[]) for i, status in enumerate(
                             ["Open", "Pending", "Review", "Closed"])]
        with patch("core.registers.resolve_root", side_effect=lambda cfg, r: dict(page_id=str(ord(r["name"][0])))), \
                patch("core.registers.list_entries", side_effect=listed), \
                patch("core.sources.fetch_confluence_results") as detail, \
                patch("core.workstreams.scope_jql", return_value=None):
            today.run_today(self.cfg, self.parse(["today", "--workstream", "A"]))
            screen = self.out.getvalue()
            self.assertIn("Outstanding decision (Open) | Team | Team0", screen)
            self.assertIn("Outstanding risk (Open) | A | A0", screen)
            self.assertIn("pm today --all", screen)
            self.assertNotIn("Team2", screen)
            self.assertIn("coverage incomplete", screen)
            self.assertIn("No snapshot", screen)
            self.assertFalse(progress.busy())
            self.assertEqual(json.loads((self.root / "today.json").read_text())["actions"], [])
            self.out.truncate(0)
            self.out.seek(0)
            today.run_today(self.cfg, self.parse(["today", "--all"]))
            full = self.out.getvalue()
            self.assertIn("Verify decision (Review)", full)
            self.assertIn("Pay0", full)
            for hidden in ("Team3", "Queue0", "B0"):
                self.assertNotIn(hidden, full)
            detail.assert_not_called()

    def test_leadership_brief_filters_before_drafting_and_publishing(self):
        self.cfg.update(audiences=dict(leadership=dict(exclude_labels=["staff"])),
                        cache=dict(path=str(self.root / "cache")), pages=dict(summaries=True))
        issues = [dict(key="APP-1", issuetype="Epic", summary="Public epic"),
                  dict(key="APP-2", issuetype="Epic", summary="Secret epic", labels=["staff"]),
                  dict(key="APP-3", issuetype="Epic", summary="Secret restricted epic", restricted=True),
                  dict(key="APP-4", epic="APP-2", due_date="2020-01-01", summary="Overdue")]
        docs = [dict(page_id="30", title="Secret page", restricted=True),
                dict(page_id="31", title="Secret staff page", labels=["staff"]),
                dict(page_id="32", title="Secret reserved page", ancestor_ids=["70"]),
                dict(page_id="33", title="Public decision"),
                dict(page_id="34", title="Check APP-2")]
        for page in docs:
            page.update(kind="decision", version="1", body_text=page["title"],
                        url="https://wiki.example/pages/" + page["page_id"], labels=page.get("labels", []) + ["needs-leadership"])
        entries = [dict(page_id="71", title="Secret entry", status="Open", labels=["staff"]),
                   dict(page_id="72", title="Secret restriction", status="Open", restricted=True),
                   dict(page_id="73", title="Public entry", status="Open", url="https://wiki.example/pages/73",
                        fields={"Needed from": "Leadership"})]
        record = dict(type="decision", scope={}, root=dict(page_id="70"), name="Register",
                      catalog=entries, entries=entries, total=3)
        args = self.parse(["brief", "--for", "Board", "--audience", "leadership", "--publish", "--documents"])
        with patch("core.workstreams.scope_jql", return_value="JQL"), \
                patch("core.sources.fetch_jira_detailed", return_value=issues), \
                patch("core.sources.fetch_issues_by_key", return_value=[]), \
                patch("core.sources.search_issues", return_value=[
                    dict(key="APP-9", fields=dict(parent=dict(key="APP-1"), labels=["staff"]))]), \
                patch("core.pages.gather", return_value=docs), \
                patch("core.registers.gather", return_value=([record], {"70"})), \
                patch("core.model.call_model_json", return_value=([dict(summary="Summary")], None)) as model, \
                patch("commands.publish.publish_file") as publish:
            path = brief.run(self.cfg, args)
        self.assertEqual(publish.call_args.args[2], path)
        text = Path(path).read_text(encoding="utf8")
        self.assertIn("Public decision", text)
        self.assertIn("Public entry", text)
        self.assertIn("Public epic", text)
        self.assertIn("0 / 0", text)
        self.assertNotIn("APP-2", text)
        self.assertIn("Secret page", self.private.getvalue())
        self.assertIn("Public decision", str(model.call_args_list))
        for content in (text, self.out.getvalue(), str(model.call_args_list),
                        Path(brief._state_path(self.cfg, "Board")).read_text(encoding="utf8")):
            self.assertNotIn("Secret", content)
            self.assertNotIn("APP-2", content)

    def test_meeting_checkpoint(self):
        path = Path(brief._state_path(self.cfg, "Board"))
        before = '{"_last":"2024-01-01","_profile":"leadership"}'
        path.write_text(before)
        args = self.parse(["brief", "--for", "Board"])
        with patch("core.workstreams.scope_jql", return_value=None), \
                patch("core.pages.gather", return_value=[]):
            with patch("core.terminal.show", side_effect=OSError):
                with self.assertRaises(OSError):
                    brief.run(self.cfg, args)
            self.assertEqual(path.read_text(), before)
            with patch("core.output.place", return_value=str(self.root)), self.assertRaises(SystemExit):
                brief.run(self.cfg, args)
            self.assertEqual(path.read_text(), before)
            brief.run(self.cfg, self.parse(["brief", "--for", "Board", "--since", "2024-02-01"]))
            self.assertEqual(path.read_text(), before)
            self.cfg["registers"] = [dict(type="risk", name="Offline")]
            with patch("core.registers.resolve_root", return_value=None):
                brief.run(self.cfg, args)
            self.assertEqual(path.read_text(), before)
            self.cfg["registers"] = []
            brief.run(self.cfg, args)
            self.assertNotEqual(path.read_text(), before)
            self.assertEqual(json.loads(path.read_text())["_profile"], "leadership")

    def test_topic_and_selected_notes_never_enter_files_or_prompts(self):
        with corpus() as f:
            cfg = f.cfg
            cfg["_workstreams"] = cfg["workstreams"]
            cfg["output"] = self.cfg["output"]
            inbox.run_note(cfg, self.parse(["note", "First private thought", "-w", "W", "--follow-up"]))
            inbox.run_note(cfg, self.parse(["note", "Second private thought", "-w", "W"]))
            args = self.parse(["brief", "--for", "Board", "--note", "1", "--topic", "Juniper",
                               "--lexical", "--publish"])
            # The synthetic Juniper revisions were recorded in March 2024.
            from core import state
            state.save_state(brief._state_path(cfg, "Board"), {"_last": "2024-03-01"})
            with patch("commands.publish.publish_file") as publish, patch("core.model.call_model") as model, \
                    patch("core.workstreams.scope_jql", return_value=None), \
                    patch("core.pages.gather", return_value=[]), patch("core.epics.build", return_value=[]), \
                    patch("core.registers.gather", return_value=([], set())):
                path = brief.run(cfg, args)
            model.assert_not_called()
            self.assertEqual(publish.call_args.args[2], path)
            private = self.private.getvalue()
            self.assertIn("First private thought", private)
            self.assertNotIn("Second private thought", private)
            self.assertIn("cannot replace", private)
            self.assertIn("Reference ", private)
            saved = Path(path).read_text() + Path(brief._state_path(cfg, "Board")).read_text()
            for term in ("private thought", "Juniper", "manual routing"):
                self.assertNotIn(term, saved + self.out.getvalue())
            self.assertFalse(f.hits("thought"))

    def test_decision_evidence_and_fallback(self):
        with corpus() as f:
            def lookup(topic, *flags):
                return awareness.snapshot(f.cfg, self.parse(["brief", "--topic", topic, *flags]))
            def encode(cfg, batch):
                self.assertTrue(progress.busy())
                return [[1, 0] for text in batch]
            with patch("core.knowledge_vectors.encode", side_effect=encode):
                result = lookup("Quartz", "--hybrid", "--product", "P")
                self.assertEqual(result["retrieval"], "hybrid")
                self.assertIn("took effect", str(result["conclusions"]))
                self.assertEqual(result["scope"], {"product": "P"})
            f.cfg["knowledge"] = dict(allow_embeddings=True)
            with patch("core.knowledge_vectors.encode", side_effect=requests.Timeout):
                result = lookup("Dune")
                self.assertTrue(result["fallback"])
                self.assertIn("conflict", str(result["gaps"]))
                self.assertFalse(result["conclusions"])
            with patch.object(knowledge, "MAX_AGE", -1):
                result = lookup("Juniper", "--lexical")
                self.assertFalse(result["citations"])
                self.assertIn("stale", awareness.snapshot(f.cfg, self.parse(["today"])))
            self.assertFalse(progress.busy())

    def test_register_display_once_per_scope_and_partner_exclusion(self):
        self.cfg["_workstreams"] = self.cfg["workstreams"]
        self.cfg["registers"] = [dict(name="Team", type="risk", page_id="1"),
                                 dict(name="Product", type="decision", page_id="2", product="P"),
                                 dict(name="Stream", type="risk", page_id="3", workstream="B")]
        def catalogue(cfg, reg, root):
            return [dict(page_id=root+"0", title=reg["name"]+" item", labels=[],
                         status="Open", updated="2020-01-01", version=1)]
        with patch("core.registers.resolve_root", side_effect=lambda cfg, r: dict(page_id=r["page_id"])), \
                patch("core.registers.list_entries", side_effect=catalogue), \
                patch("core.sources.fetch_confluence_results", return_value=[]), \
                patch("core.workstreams.scope_jql", return_value=None), patch("core.pages.gather", return_value=[]):
            sections, _, _ = brief.gather(self.cfg, "Board", {"start": "2025-01-01"})
        text = brief.render_prep("Board", sections, None, cfg=self.cfg)
        partner = brief.render_prep("Partner", sections, None, level="partner", cfg=self.cfg)
        for name in ("Team item", "Product item", "Stream item"):
            self.assertEqual(text.count(name), 1)
            self.assertNotIn(name, partner)
        self.assertLess(text.index("Product item"), text.index("Queue (Q)"))
        self.assertLess(text.index("Queue (Q)"), text.index("Stream item"))

    def test_plain_and_json_follow_up_privacy(self):
        inbox.run_note(self.cfg, self.parse(["note", "Private reminder", "--follow-up"]))
        with patch("core.workstreams.scope_jql", return_value=None), patch("core.model.call_model") as model:
            today.run_today(self.cfg, self.parse(["today", "--plain"]))
            self.assertIn("Follow-up #1", self.out.getvalue())
            self.assertNotIn("Private reminder", self.out.getvalue())
            today.run_today(self.cfg, self.parse(["today", "--all"]))
            self.assertIn("Private reminder", self.out.getvalue())
            with redirect_stdout(io.StringIO()) as machine:
                today.run_today(self.cfg, self.parse(["today", "--json"]))
                self.assertEqual(json.loads(machine.getvalue()), {"actions": []})
            self.assertNotIn("Private reminder", (self.root / "today.json").read_text())
            model.assert_not_called()

    def test_explicit_sprint_and_missing_work(self):
        path = Path(brief._state_path(self.cfg, "Board"))
        before = '{"_last":"2025-01-01","P":{"APP-1":{"title":"Outstanding task"}}}'
        path.write_text(before)
        self.cfg["jira"]["project"] = "APP"
        sprint = dict(name="Review 25", id=25, state="closed", start="2025-01-05", end="2025-01-19")
        with patch("core.workstreams.scope_jql", return_value=None), \
                patch("core.sources.fetch_sprints", return_value=[sprint]), \
                patch("core.pages.gather", return_value=[]), \
                patch("core.epics.build", return_value=[]):
            brief.run(self.cfg, self.parse(["brief", "--for", "Board", "--sprint", "25", "--topic", "Launch"]))
        self.assertIn("Verify status in Jira", self.out.getvalue())
        self.assertNotIn("Outstanding task", self.out.getvalue())
        self.assertNotIn("No changes detected", self.out.getvalue())
        self.assertIn("No snapshot", self.private.getvalue())
        self.assertEqual(path.read_text(), before)

    def test_portfolio_narrow_then_portfolio_keeps_comparison(self):
        streams = self.cfg["workstreams"] + [dict(abbrev="C", product="P")]
        self.cfg["workstreams"] = self.cfg["_workstreams"] = streams
        args = self.parse(["brief", "--for", "Board"])
        path = Path(brief._state_path(self.cfg, "Board"))
        status = "Open"

        def issues(jira, jql, **kwargs):
            return [dict(key=jql + "-1", summary=jql + " task", status=status)]

        with patch("core.workstreams.scope_jql", side_effect=lambda cfg, ws, name: ws["abbrev"]), \
                patch("core.sources.fetch_jira_detailed", side_effect=issues), \
                patch("core.comments.attach"), patch("core.pages.gather", return_value=[]) as pages:
            brief.run(self.cfg, args)
            original = json.loads(path.read_text())
            original["_last"] = "2025-03-01"
            path.write_text(json.dumps(original))
            before = path.read_bytes()
            status = "Review"
            for selected in ([streams[0], streams[2]], [streams[0]], streams[:2]):
                self.cfg["_workstreams"] = selected
                narrowed = Path(brief.run(self.cfg, args)).read_text(encoding="utf-8")
                self.assertIn("scope changed", narrowed)
                if streams[2] not in selected:
                    self.assertNotIn("C task", narrowed)
                self.assertEqual(path.read_bytes(), before)
            self.cfg["_workstreams"] = streams[::-1]
            result = Path(brief.run(self.cfg, args)).read_text(encoding="utf-8")
            self.assertEqual(str(pages.call_args.kwargs["window"]["start"]), "2025-03-01")
            self.assertEqual(result.count("now: Review"), 3)
            self.assertEqual(json.loads(path.read_text())["Q"]["B-1"]["watch"], "Review")
            original.pop("_scope")
            path.write_text(json.dumps(original))
            self.cfg["_workstreams"] = streams[:2]
            brief.run(self.cfg, args)
            self.assertEqual(json.loads(path.read_text()), original)

    def test_raw_page_limit_survives_exclusions_and_preserves_checkpoint(self):
        path = Path(brief._state_path(self.cfg, "Board"))
        before = '{"_last":"2025-01-01"}'
        path.write_text(before)
        self.cfg["pages"] = dict(max_pages=2, summaries=False)
        rows = [dict(id="1", title="One"), dict(id="2", title="Two")]
        with patch("core.workstreams.scope_jql", return_value=None), \
                patch("core.filters.build_cql", return_value="space = DOC"), \
                patch("core.sources.fetch_confluence_results", return_value=rows) as fetch, \
                patch("core.pages.excluded", side_effect=[True, False]):
            view = Path(brief.run(self.cfg, self.parse(["brief", "--for", "Board"])))
        self.assertEqual(fetch.call_args.kwargs["limit"], 2)
        self.assertIn("Confluence collection limit reached for A", view.read_text(encoding="utf-8"))
        self.assertIn("Meeting memory unchanged", self.out.getvalue())
        self.assertEqual(path.read_text(), before)

    def test_presentation_limit_is_disclosed_but_advances(self):
        path = Path(brief._state_path(self.cfg, "Board"))
        path.write_text('{"_last":"2025-01-01"}')
        docs = [dict(page_id=str(i), title=f"Document {i}") for i in range(7)]
        with patch("core.workstreams.scope_jql", return_value=None), \
                patch("core.pages.gather", return_value=docs), patch("core.page_summaries.fill"):
            view = Path(brief.run(self.cfg, self.parse(["brief", "--for", "Board"])))
        text = view.read_text(encoding="utf-8")
        self.assertIn("Document 4", text)
        self.assertNotIn("Document 5", text)
        self.assertIn("omits 2 collected documents", text)
        self.assertIn("Confluence changes since 2025-01-01", text)
        self.assertNotIn("Coverage incomplete", text)
        self.assertNotEqual(json.loads(path.read_text())["_last"], "2025-01-01")

    def test_both_dependency_endpoints_need_known_status(self):
        for a, b, verify in [(None, "new", "A-1"), ("indeterminate", None, "B-1"),
                             (None, None, "A-1, B-1"), ("new", "indeterminate", "")]:
            with self.subTest(a=a, b=b):
                items = [dict(key="A-1", status_category=a, links=[
                    dict(key="B-1", relation="blocks", direction="outward")]),
                    dict(key="B-1", status_category=b, links=[
                        dict(key="A-1", relation="is blocked by", direction="inward")])]
                line, = awareness.delivery(self.cfg, items)[1]
                self.assertIn("A-1 blocks B-1", line)
                if verify:
                    self.assertIn("Unconfirmed", line)
                    self.assertIn(f"verify status of {verify})", line)
                else:
                    self.assertNotIn("Unconfirmed", line)
                for item in items:
                    previous = item["status_category"]
                    item["status_category"] = "done"
                    self.assertEqual(awareness.delivery(self.cfg, items)[1], [])
                    item["status_category"] = previous

    def test_reciprocal_link_supplies_completed_status_before_deduplication(self):
        items = [dict(key="A-1", links=[dict(key="B-1", relation="blocks", direction="outward")]),
                 dict(key="B-1", status_category="new", links=[
                     dict(key="A-1", relation="is blocked by", direction="inward", status_category="done")])]
        for order in (items, items[::-1]):
            self.assertEqual(awareness.delivery(self.cfg, order)[1], [])

    def test_daily_failure_and_interruption_preserve_selections(self):
        path = self.root / "today.json"
        before = b'{"actions":[{"n":1,"key":"OLD-1"}]}'
        path.write_bytes(before)
        with patch("core.workstreams.scope_jql", return_value=None):
            for target, failure in (("commands.awareness.daily", RuntimeError),
                                    ("commands.awareness.daily", KeyboardInterrupt),
                                    ("commands.today.render_screen", ValueError)):
                with self.subTest(target=target), patch(target, side_effect=failure) as stage:
                    with self.assertRaises(failure):
                        today.run_today(self.cfg, self.parse(["today"]))
                    stage.assert_called_once()
                    self.assertEqual(path.read_bytes(), before)
            for flags in ([], ["--json"]):
                with patch.object(self.out, "flush", side_effect=BrokenPipeError):
                    with self.assertRaises(BrokenPipeError):
                        today.run_today(self.cfg, self.parse(["today"] + flags))
                self.assertEqual(path.read_bytes(), before)

    def test_atomic_action_save_failure_after_presentation(self):
        path = self.root / "today.json"
        before = b'{"actions":[{"n":1,"key":"OLD-1"}]}'
        path.write_bytes(before)
        with patch("core.workstreams.scope_jql", return_value=None):
            for target in ("json.dump", "os.fsync", "os.replace"):
                with patch(target, side_effect=OSError), redirect_stdout(io.StringIO()) as output:
                    with self.assertRaisesRegex(SystemExit, "Do not use the new numbers"):
                        today.run_today(self.cfg, self.parse(["today", "--json"]))
                self.assertEqual(json.loads(output.getvalue()), {"actions": []})
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(list(self.root.iterdir()), [path])
