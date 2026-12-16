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
            def screen():
                return " ".join(awareness.daily(cfg, parse(["today", "-p", "P"]),
                                                {"open_items": []}, [], ""))
            self.assertNotIn("Follow-up #1", screen())
            inbox.run_inbox(cfg, parse(["inbox", "edit", "1", "--due", "2020-01-01"]))
            self.assertIn("Global reminders", screen())
            self.assertIn("Overdue", screen())
            self.assertNotIn("supplier", screen())
            inbox.run_inbox(cfg, parse(["inbox", "edit", "1", "--clear-follow-up"]))
            self.assertNotIn("Overdue", screen())
            inbox.run_inbox(cfg, parse(["inbox", "--find", "SUPPLIER"]))
            self.assertIn("Ask supplier", out.getvalue())
