"""Synthetic operational regressions. No access to live accounts."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from commands import today
from core import sources, cache, registers
from tests.fake_jira import FakeJira
from tests.test_registers import _pages


class Operations(unittest.TestCase):
    def test_counter_reserves_even_if_output_fails(self):
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d, "today.json"))
            today.save_actions(path, {"actions": [{"n": 7}]})
            a, b = [{}], [{}]
            today._reserve_numbers(path, a)
            today._reserve_numbers(path, b)
            self.assertEqual((a[0]["n"], b[0]["n"]), (8, 9))
            self.assertEqual(today.load_actions(path)["actions"], [{"n": 7}])

    def test_incomplete_day_avoids_false_all_clear(self):
        bundle = dict(products=1, open_items=[], moved=[], sprints=[], ready_gaps=[],
                      jira_limited=True, scope="APP", opts=dict(max_moved=2))
        screen = today.render_screen(bundle, [], ([], 0), width=42)
        self.assertTrue(screen.startswith("STATUS TODAY"))
        self.assertLess(screen.index("Scope | APP"), screen.index("Jira incomplete"))
        self.assertLess(screen.index("Jira incomplete"), screen.index("SPRINT GOAL"))
        self.assertIn("Scope | APP", screen)
        self.assertNotIn("Every in-scope", screen)
        self.assertNotIn("No status changes", screen)
        self.assertTrue(all(len(line) <= 42 for line in screen.splitlines()))

    def test_unconfirmed_jira_never_cached(self):
        with tempfile.TemporaryDirectory() as d:
            store = cache.FetchCache(d, 500)
            cfg = dict(base_url="https://example.org", email="a", api_token="b",
                       _report_limits=set(), _fetch_cache=store)
            for last in ({"isLast": False}, {}, {"nextPageToken": "again"}):
                cfg["_report_limits"].clear()
                response = Mock()
                response.json.return_value = dict(issues=[dict(key="APP-1")], **last)
                with patch.object(sources, "send", return_value=response):
                    sources.search_issues(cfg, "project=APP")
                self.assertIn("Jira", cfg["_report_limits"])
                self.assertEqual(store.entry_count(), 0)

    def test_pending_beyond_200(self):
        root, child = _pages()[:2]
        rows = [dict(child, id=str(i), title=f"Item {i}") for i in range(210)]
        rows[-1].update(storage="<table><tr><th>Status</th><td>Pending</td></tr></table>")
        with FakeJira([], pages=[root] + rows) as jira:
            cfg = dict(confluence=dict(base_url=jira.url + "/wiki", email="a", api_token="b"))
            reg = dict(name="Decisions", type="decision", space="APS", page_id="5000")
            record = registers.gather_one(cfg, reg, {}, {}, current_only=True)
            self.assertFalse(record["incomplete"])
            self.assertEqual(len(record["catalog"]), 210)
            self.assertIn("Pending", [r["status"] for r in record["catalog"]])


class Memory(unittest.TestCase):
    def test_global_due_deferred_completed_and_found(self):
        import io
        from contextlib import redirect_stdout
        from commands import inbox, awareness
        from pm import build_parser
        parse = build_parser().parse_args
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()) as out:
            cfg = dict(state=dict(local_path=d), _workstreams=[])
            inbox.run_note(cfg, parse(["note", "Ask supplier"]))
            inbox.run_inbox(cfg, parse(["inbox", "edit", "1", "--review", "2099-01-02"]))
            def screen(*scope):
                return " ".join(awareness.daily(cfg, parse(["today", *scope]),
                                                {"open_items": []}, [], ""))
            self.assertNotIn("Follow-up #1", screen())
            inbox.run_inbox(cfg, parse(["inbox", "edit", "1", "--due", "2020-01-01"]))
            self.assertNotIn("Global reminders", screen("-p", "P"))
            self.assertIn("Global reminders", screen())
            self.assertIn("Overdue", screen())
            self.assertNotIn("supplier", screen())
            inbox.run_inbox(cfg, parse(["inbox", "edit", "1", "--clear-follow-up"]))
            self.assertNotIn("Overdue", screen())
            inbox.run_inbox(cfg, parse(["inbox", "--find", "SUPPLIER"]))
            self.assertIn("Ask supplier", out.getvalue())


class Maintenance(unittest.TestCase):
    def test_explicit_local_schedule_and_lock(self):
        from argparse import Namespace
        from commands import mcp_server, schedule
        from core import knowledge
        with tempfile.TemporaryDirectory() as d:
            cfg = dict(state=dict(local_path=d), _config_path=str(Path(d, "a b.yaml")))
            with patch.object(schedule, "_register_windows", return_value=None):
                schedule._add(cfg, Namespace(target="knowledge", at="06:15"))
            job = schedule._store(cfg)["jobs"][0]
            self.assertIn("15 6,18 * * * pm knowledge refresh", schedule.cron_line(job))
            self.assertNotIn("knowledge", mcp_server.tool_names())
            with knowledge.writer(cfg), self.assertRaisesRegex(ValueError, "busy"):
                with knowledge.writer(cfg):
                    self.fail("overlap")

    def test_refresh_continues_and_records_outcome(self):
        from core import knowledge
        from tests import test_knowledge
        f = test_knowledge.EvidenceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.sync("jira")
        with patch("core.knowledge_sources.Feed.page", return_value=([], [0, None], 0)):
            self.assertEqual(f.sync("confluence", pages=1)["status"], "partial")
        with patch.object(knowledge, "sync", wraps=knowledge.sync) as sync:
            knowledge.refresh(f.db, f.cfg, ["jira", "confluence"], 200, False, True, lambda msg: None, mode="continue")
            self.assertEqual([c.args[2] for c in sync.call_args_list], ["confluence"])
        self.assertEqual(knowledge.last_refresh(f.db)["result"], "complete")


class Investigations(unittest.TestCase):
    def test_recheck_original_citations_and_private_context(self):
        from core import knowledge, private_context
        from commands import knowledge as cli
        from pm import build_parser
        from tests.knowledge_cases import corpus
        parse = build_parser().parse_args
        with corpus() as f:
            def run(*options):
                return cli._run(f.db, f.cfg, parse(["knowledge", *options]))
            original = run("ask", "Juniper", "--lexical", "--context", "personal view", "--save", "routing")
            refs = [c["reference"] for c in original["citations"]]
            self.assertEqual(private_context.references(f.cfg, "routing", [1, 2]), refs)
            self.assertEqual(run("resume", "routing")["resumed"]["context"], "personal view")
            self.assertEqual(run("resume", "routing", "--inspect", "1")["results"][0]["reference"], refs[0])
            self.assertFalse(f.hits("personal"))
            with patch.object(knowledge, "MAX_AGE", -1):
                self.assertFalse(run("resume", "routing", "--inspect", "1")["results"])
                self.assertFalse(run("resume", "routing")["citations"])
