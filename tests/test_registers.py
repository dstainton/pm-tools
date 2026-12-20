"""Decision, risk and ADR registers."""

import datetime as dt
import unittest

from core import config, registers
from tests.fake_jira import FakeJira


def _storage(status, extra=""):
    return (
        "<table><tr><th>Status</th><td>"
        f'<ac:structured-macro ac:name="status">'
        f'<ac:parameter ac:name="title">{status}</ac:parameter>'
        "</ac:structured-macro></td></tr>"
        "<tr><th>Owner</th><td>Dana</td></tr>"
        f"{extra}</table>"
    )


def _pages():
    day = lambda n: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=n)).strftime(
        "%Y-%m-%dT%H:%M:%S.000+0000")
    child = lambda pid, title, when, created, status, body: {
        "id": pid, "space": "APS", "title": title, "type": "page",
        "when": when, "created": created, "body": body, "by": "Dana",
        "storage": _storage(status),
        "ancestors": [{"id": "5000", "title": "Decision log"}],
    }
    return [
        {"id": "5000", "space": "APS", "title": "Decision log", "type": "page",
         "when": day(1), "by": "Dana", "body": "summary"},
        child("5001", "DEC-014 Rotate certificates every 90 days", day(1), day(1),
              "ACCEPTED", "Certificates rotate every 90 days. See APS-1."),
        child("5002", "DEC-013 Rate limit defaults", day(40), day(40), "Accepted", "old"),
        child("5003", "DEC-011 Tenant rate limits", day(2), day(40), "ACCEPTED", "1000 a minute"),
        {"id": "6000", "space": "APS", "title": "Risk register", "type": "page",
         "when": day(2), "body": "risks"},
        {"id": "6001", "space": "APS", "title": "RISK-007 HSM capacity during rotation",
         "type": "page", "when": day(2), "created": day(2), "by": "Sam",
         "body": "Capacity headroom is thin.",
         "storage": _storage("Open", "<tr><th>Rating</th><td>High</td></tr>"),
         "ancestors": [{"id": "6000", "title": "Risk register"}]},
    ]


class RegisterTests(unittest.TestCase):
    def setUp(self):
        self.jira = FakeJira([], pages=_pages())
        self.jira.__enter__()
        self.addCleanup(lambda: self.jira.__exit__(None, None, None))
        self.cfg = {
            "jira": {"base_url": self.jira.url, "email": "a", "api_token": "t",
                     "project": "APS"},
            "confluence": {"base_url": self.jira.url + "/wiki", "email": "a",
                           "api_token": "t", "max_results": 50},
            "products": [{"abbrev": "IP"}],
            "workstreams": [{"abbrev": "SDX"}],
            "_products": [{"abbrev": "IP"}],
            "_workstreams": [{"abbrev": "SDX"}],
            "registers": [
                {"type": "decision", "name": "Decision log", "space": "APS",
                 "title": "Decision log", "product": "IP", "fields": ["Owner"]},
                {"type": "risk", "name": "Risk register", "space": "APS",
                 "title": "Risk register", "product": "IP",
                 "fields": ["Owner", "Rating"],
                 "highlight": {"field": "Rating", "values": ["High", "Critical"]}},
            ],
        }
        self.window = {"start": dt.date.today() - dt.timedelta(days=7)}

    def test_new_changed_and_removed(self):
        previous = {"_registers": {"decision:5000": {
            "5003": {"title": "DEC-011 Tenant rate limits", "version": 1, "status": "Proposed"},
            "5009": {"title": "DEC-009 Legacy key escrow", "version": 1, "status": "Accepted"},
            "5002": {"title": "DEC-013 Rate limit defaults", "version": 1, "status": "Accepted"},
        }}}
        found, skip = registers.gather(self.cfg, self.window, previous)
        decision = next(row for row in found if row["type"] == "decision")
        by_title = {row["title"]: row for row in decision["entries"]}
        self.assertEqual(by_title["DEC-014 Rotate certificates every 90 days"]["change"], "new")
        self.assertEqual(by_title["DEC-011 Tenant rate limits"]["change"], "changed")
        self.assertEqual(by_title["DEC-011 Tenant rate limits"]["status_was"], "Proposed")
        self.assertNotIn("DEC-013 Rate limit defaults", by_title)
        self.assertEqual(decision["removed"][0]["page_id"], "5009")
        self.assertIn("5000", skip)
        self.assertIn("5001", skip)
        risk = next(row for row in found if row["type"] == "risk")
        self.assertTrue(risk["entries"][0]["high"])
        self.assertEqual(risk["entries"][0]["change"], "new")

    def test_explicit_window_keeps_current_catalogue_separate(self):
        end = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=3)
        period = dict(start=end - dt.timedelta(days=37), end=end, explicit=True)
        previous = {"_registers": {"decision:5000": {
            "5002": {"status": "Pending"}, "5009": {"title": "Gone"}}}}
        found, _ = registers.gather(self.cfg, period, previous)
        decision, risk = (next(r for r in found if r["type"] == kind) for kind in ("decision", "risk"))
        self.assertEqual([e["page_id"] for e in decision["entries"]], ["5002"])
        self.assertFalse(decision["entries"][0]["status_was"])
        self.assertFalse(decision["root"]["edited_in_window"])
        self.assertFalse(decision["removed"])
        self.assertFalse(risk["entries"])
        self.assertEqual(risk["catalog"][0]["status"], "Open")
        self.assertFalse(risk["incomplete"])

    def test_properties_reads_a_status_macro(self):
        html = _storage("ACCEPTED")
        self.assertEqual(registers.properties(html, ["Status", "Owner"])["Status"], "Accepted")
        self.assertEqual(registers.properties(html, ["Status", "Owner"])["Owner"], "Dana")
        self.assertEqual(registers.properties(html, ["Missing"]), {})

    def test_missing_summary_page_returns_none(self):
        reg = {"type": "adr", "name": "Architecture decisions", "space": "APS",
               "title": "Missing", "page_id": ""}
        self.assertIsNone(registers.gather_one(self.cfg, reg, self.window, {}))

    def test_explicit_window_snapshot_is_callers_job(self):
        found, _skip = registers.gather(self.cfg, self.window, {})
        snap = registers.snapshot(found)
        self.assertIn("5001", snap["decision:5000"])
        self.assertIn("5002", snap["decision:5000"])

    def test_risk_cannot_be_partner_visible(self):
        cfg = {"products": [{"abbrev": "IP", "name": "IP"}],
               "workstreams": [{"name": "S", "abbrev": "SDX", "components": ["A"]}],
               "registers": [{"type": "risk", "name": "Risk register",
                              "space": "APS", "title": "Risk register",
                              "partner_visible": True}]}
        with self.assertRaises(SystemExit) as caught:
            config._validate_registers(cfg)
        self.assertIn("cannot be partner_visible", str(caught.exception))


class OutstandingTests(unittest.TestCase):
    def test_older_open_and_unknown_are_separate_from_changes(self):
        from commands import changes
        from core import report_render
        pages = _pages()
        pages[2]["storage"] = _storage("Proposed")
        pages[-1].update(when=pages[2]["when"], created=pages[2]["created"], storage="")
        with FakeJira([], pages=pages) as jira:
            cfg = {"confluence": {"base_url": jira.url + "/wiki", "email": "a", "api_token": "t"},
                   "registers": [{"type": "decision", "name": "Log", "page_id": "5000"},
                                 {"type": "risk", "name": "Risk", "page_id": "6000"}]}
            previous = {"_registers": {"risk:6000": {"6001": {"status": "Closed"}}}}
            found, _ = registers.gather(cfg, {"start": dt.date.today() - dt.timedelta(days=7)}, previous)
        self.assertEqual(len(found), 2)
        self.assertFalse(any(r["page_id"] in ("5002", "6001") for record in found
                             for r in record["entries"]))
        current = [line for record in found for line in report_render.current_register_lines(record, "pm")]
        output = changes.render({"current_registers": current})
        self.assertIn("Outstanding decision (Proposed)", output)
        self.assertIn("Unknown risk status", output)
        self.assertIn("DEC-013", output)
        self.assertNotIn("DEC-014", output)
        self.assertIn("Nothing changed", output)
        self.assertIn("DEC-013", report_render.register_block(found[0]))
        self.assertNotIn("DEC-013", report_render.register_block(found[0], "partner"))

    def test_leadership_reads_old_highlight_without_requiring_display_field(self):
        from core import report_render
        pages = _pages()
        pages[-1].update(when=pages[2]["when"], created=pages[2]["created"])
        with FakeJira([], pages=pages) as jira:
            cfg = {"confluence": {"base_url": jira.url + "/wiki", "email": "a", "api_token": "t"},
                   "registers": [{"type": "risk", "name": "Risk", "page_id": "6000",
                                  "highlight": {"field": "Rating", "values": ["High"]}}]}
            found, _ = registers.gather(cfg, {"start": dt.date.today() - dt.timedelta(days=7)}, {})
        self.assertFalse(found[0]["entries"])
        self.assertIn("RISK-007", report_render.register_block(found[0], "leadership"))

    def test_current_leadership_item_keeps_change_once_without_altering_pm_output(self):
        from core import report_render
        item = dict(page_id="42", title="Capacity", high=True, status="Open")
        record = dict(type="risk", catalog=[item], entries=[
            dict(item, change="changed", status_was="Pending", fields={"Owner": "Private"})])
        text = report_render.register_block(record, "leadership")
        self.assertEqual(text.count("Capacity"), 1)
        self.assertIn("Outstanding risk (Open)", text)
        self.assertIn("changed this period, previously Pending", text)
        self.assertNotIn("Private", text)
        self.assertNotIn("Period changes", text)
        self.assertIn("Period changes", report_render.register_block(record, "pm"))

    def test_leadership_covers_each_visible_scope_once(self):
        from core import report_render
        a, b = {"abbrev": "A"}, {"abbrev": "B"}
        groups = [({"name": "First", "abbrev": "P"}, [a]),
                  ({"name": "Second", "abbrev": "Q"}, [b])]
        records = []
        for label, scope in [("Team", {}), ("Product", {"product": "P"}),
                             ("Stream", {"workstream": "B"}), ("Hidden", {"workstream": "C"}),
                             ("Outside", {"product": "R"})]:
            for kind in ("decision", "risk"):
                title = label + " " + kind
                records.append(dict(type=kind, name=label, scope=scope, entries=[], catalog=[
                    dict(page_id=title, title=title, status="Open", high=True, updated="2001-01-01",
                         fields={"Owner": "Private"})]))
        records[1]["catalog"].append(dict(title="Low priority", status="Open", high=False))
        records[0]["catalog"].extend(records[2]["catalog"])
        records.append(dict(type="adr", name="Restricted ADR", scope={"product": "P"}))
        found = registers.dedupe_entries(records)
        rows = [(ws, {"registers": found}) for ws in (a, b)]
        text = report_render.render_leadership({}, groups, rows, [], {"start": dt.date.today()})
        for kind in ("decision", "risk"):
            for label in ("Team", "Product", "Stream"):
                self.assertEqual(text.count(label + " " + kind), 1)
        first, second = text.split("## Second")
        self.assertNotIn("Stream decision", first)
        self.assertNotIn("Product decision", second)
        for hidden in ("Hidden", "Outside", "Private", "Low priority", "Restricted ADR"):
            self.assertNotIn(hidden, text)

    def test_limit_cannot_establish_removal(self):
        from unittest.mock import patch
        from core import report_render
        with FakeJira([], pages=_pages()) as jira, patch.object(registers, "CATALOG_LIMIT", 1):
            cfg = {"confluence": {"base_url": jira.url + "/wiki", "email": "a", "api_token": "t"},
                   "registers": [{"type": "decision", "name": "Log", "page_id": "5000"}]}
            found, _ = registers.gather(cfg, {}, {"_registers": {"decision:5000": {"old": {}}}})
        self.assertTrue(cfg["_register_incomplete"])
        self.assertEqual(found[0]["removed"], [])
        self.assertIn("Coverage incomplete", report_render.register_block(found[0]))


if __name__ == "__main__":
    unittest.main()
