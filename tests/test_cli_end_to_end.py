"""End-to-end runs of the real CLI against a stand-in Jira.

Every test here shells out to `pm` exactly as a user would, with a config that
points at the fake Jira from `tests.fake_jira`. That makes these the tests that
prove the whole chain: config -> membership resolution -> generated JQL ->
paged fetch -> report on disk.

The backlog below is shaped like the one the tool is built for: Epics carry the
Component, most children carry nothing, and a few children carry a Component of
their own.
"""

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.fake_jira import FakeJira


PM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  "pm.py")

NOW = dt.datetime.now(dt.timezone.utc)


def stamp(days_ago, hour=9):
    when = (NOW - dt.timedelta(days=days_ago)).replace(hour=hour, minute=12)
    return when.strftime("%Y-%m-%dT%H:%M:%S.000+0000")


def date(days_from_now):
    return (NOW.date() + dt.timedelta(days=days_from_now)).isoformat()


def comment(days_ago, who, text):
    return {
        "created": stamp(days_ago),
        "author": {"displayName": who},
        "body": text,
    }


AC = "Acceptance criteria: the endpoint returns the current status."


def backlog():
    return [
        # --- Epics: these carry the Component that names the workstream -----
        {"key": "APS-1", "project": "APS", "issuetype": "Epic",
         "summary": "Secure exchange platform", "components": ["Secure Data Exchange"],
         "labels": ["partner-visible"],
         "status_name": "In Progress", "status_category": "In Progress",
         "duedate": date(30),
         "updated": stamp(2), "sprint": None},
        {"key": "APS-2", "project": "APS", "issuetype": "Epic",
         "summary": "Public API foundations", "components": ["API Platform"],
         "status_name": "In Progress", "status_category": "In Progress",
         "duedate": date(5),
         "updated": stamp(3), "sprint": None,
         "remote_links": [{
             "application": {"type": "com.atlassian.confluence"},
             "object": {"url": "https://example/wiki/pages/2002"},
         }]},
        {"key": "APS-3", "project": "APS", "issuetype": "Epic",
         "summary": "Housekeeping and compliance", "components": [],
         "status_name": "To Do", "status_category": "To Do",
         "updated": stamp(9), "sprint": None},

        # --- Children with no Component: membership is inherited ------------
        {"key": "APS-10", "project": "APS", "issuetype": "Story",
         "summary": "Publish exchange status endpoint", "components": [],
         "parent": "APS-1", "status_name": "In Review",
         "status_category": "In Progress", "sprint": "open",
         "assignee": "A. Lee", "story_points": 3, "description": AC,
         "updated": stamp(0), "comments": [
             comment(0, "A. Lee", "Waiting on the certificate review."),
             comment(30, "A. Lee", "Old note from last quarter."),
         ], "changelog": [
             {"created": stamp(0), "author": {"displayName": "A. Lee"},
              "items": [{"field": "status", "fromString": "To Do",
                         "toString": "In Review"}]}]},
        {"key": "APS-11", "project": "APS", "issuetype": "Task",
         "summary": "Fix stuff", "components": [], "parent": "APS-1",
         "status_name": "In Progress", "status_category": "In Progress",
         "sprint": "open", "assignee": "B. Ray", "updated": stamp(1),
         "changelog": [
             {"created": stamp(19), "author": {"displayName": "B. Ray"},
              "items": [{"field": "status", "fromString": "To Do",
                         "toString": "In Progress"}]}]},
        # A sub-task two levels below the Epic.
        {"key": "APS-12", "project": "APS", "issuetype": "Sub-task",
         "summary": "Wire retry handling into the client SDK", "components": [],
         "labels": ["internal"],
         "parent": "APS-10", "status_name": "To Do", "status_category": "To Do",
         "sprint": "open", "updated": stamp(1)},
        {"key": "APS-20", "project": "APS", "issuetype": "Story",
         "summary": "Rate limiting for public endpoints", "components": [],
         "labels": ["blocked"],
         "parent": "APS-2", "status_name": "To Do", "status_category": "To Do",
         "sprint": "open", "updated": stamp(40), "changelog": [
             {"created": stamp(40), "author": {"displayName": "C. Diaz"},
              "items": [{"field": "status", "fromString": "Backlog",
                         "toString": "To Do"}]}]},

        # --- Children that carry a Component themselves ---------------------
        # Its Epic belongs to nobody, so only its own Component finds it.
        {"key": "APS-30", "project": "APS", "issuetype": "Story",
         "summary": "Rotate exchange signing certificates",
         "components": ["Secure Data Exchange"], "parent": "APS-3",
         "status_name": "To Do", "status_category": "To Do", "sprint": "open",
         "story_points": 5, "description": AC, "duedate": date(-4),
         "updated": stamp(1)},
        # Inherits from the tagged Story above, not from any Epic.
        {"key": "APS-31", "project": "APS", "issuetype": "Sub-task",
         "summary": "Document the certificate rotation runbook",
         "components": [], "parent": "APS-30", "status_name": "To Do",
         "status_category": "To Do", "sprint": "open", "updated": stamp(1)},
        # No parent at all, and no Epic carries the ITK Component.
        {"key": "APS-40", "project": "APS", "issuetype": "Story",
         "summary": "Publish the connector template gallery",
         "components": ["Integration Toolkit"], "status_name": "To Do",
         "status_category": "To Do", "sprint": "open", "story_points": 2,
         "description": AC, "updated": stamp(5)},
        # Sits under the SDX Epic but names API Platform itself.
        {"key": "APS-50", "project": "APS", "issuetype": "Story",
         "summary": "Expose exchange metrics on the API gateway",
         "components": ["API Platform"], "parent": "APS-1",
         "status_name": "To Do", "status_category": "To Do", "sprint": "open",
         "story_points": 3, "description": AC, "updated": stamp(2)},

        # --- Finished work, outside every open scope -------------------------
        {"key": "APS-60", "project": "APS", "issuetype": "Story",
         "summary": "Retire the legacy handshake", "components": [],
         "parent": "APS-2", "status_name": "Done", "status_category": "Done",
         "sprint": None, "story_points": 1, "description": AC,
         "updated": stamp(30), "changelog": [
             {"created": stamp(45), "author": {"displayName": "C. Diaz"},
              "items": [{"field": "status", "fromString": "To Do",
                         "toString": "In Progress"}]},
             {"created": stamp(30), "author": {"displayName": "C. Diaz"},
              "items": [{"field": "status", "fromString": "In Progress",
                         "toString": "Done"}]}]},
        {"key": "APS-61", "project": "APS", "issuetype": "Story",
         "summary": "Ship the exchange retry budget", "components": [],
         "parent": "APS-1", "status_name": "Done", "status_category": "Done",
         "sprint": None, "story_points": 5, "description": AC,
         "updated": stamp(5), "comments": [
             comment(5, "A. Lee", "Shipped the retry budget."),
         ], "changelog": [
             {"created": stamp(12), "author": {"displayName": "A. Lee"},
              "items": [{"field": "status", "fromString": "To Do",
                         "toString": "In Progress"}]},
             {"created": stamp(5), "author": {"displayName": "A. Lee"},
              "items": [{"field": "status", "fromString": "In Progress",
                         "toString": "Done"}]}]},
    ]


PROJECT_COMPONENTS = {"APS": ["Secure Data Exchange", "API Platform",
                              "Integration Toolkit", "Documentation"]}


def pages():
    return [
        {"id": "1001", "space": "SDX", "labels": ["decision", "needs-pm"],
         "title": "Decision: certificate rotation cadence",
         "body": "Rotate every 90 days, automated from October.",
         "when": stamp(1)},
        {"id": "1002", "space": "SDX", "labels": ["risk"],
         "title": "Risk: HSM capacity during rotation",
         "body": "Capacity headroom is thin during the switchover window.",
         "when": stamp(2)},
        {"id": "2001", "space": "APS", "labels": ["decision"],
         "title": "Decision: rate limit defaults",
         "body": "1000 requests a minute per tenant.", "when": stamp(3)},
        {"id": "1003", "space": "SDX", "labels": [],
         "title": "SDX runbook index",
         "body": "See APS-10 for the status endpoint. "
                 + ("detail " * 500) + "Last sentence stays.",
         "when": stamp(1), "by": "Sam", "created": stamp(2)},
        {"id": "1004", "space": "SDX", "type": "blogpost", "labels": [],
         "title": "SDX weekly update", "body": "Shipped the status page.",
         "when": stamp(1)},
        {"id": "1005", "space": "SDX", "type": "database", "labels": [],
         "title": "Partner onboarding tracker", "body": "rows",
         "when": stamp(2)},
        {"id": "1006", "space": "SDX", "type": "whiteboard", "labels": [],
         "title": "SDX whiteboard must stay out", "body": "drawing",
         "when": stamp(1)},
        {"id": "2002", "space": "OPS", "labels": [],
         "title": "APS linked runbook", "body": "Linked from the epic.",
         "when": stamp(1), "by": "Sam"},
        {"id": "3001", "space": "APS", "labels": [],
         "title": "Published weekly report", "body": "our own report",
         "when": stamp(1),
         "ancestors": [{"id": "9", "title": "Weekly Reports"}]},
        {"id": "1007", "space": "SDX", "labels": ["decision"],
         "title": "Ancient decision", "body": "too old",
         "when": stamp(30)},
    ]

CONFIG = """\
# Test config for the end-to-end run. Comments here double as a check that
# `pm workstreams add` and `remove` leave them alone.
config_version: 7
model:
  endpoint: "{url}/v1/chat/completions"
  name: "fake-local"
  temperature: 0.4
  json_temperature: 0.2
  top_p: 0.8
  top_k: 20
  presence_penalty: 1.5
  max_tokens: 500
  timeout: 30
  enable_thinking: false

jira:
  base_url: "{url}"
  email: "pm@example.com"
  api_token: "token"
  project: "APS"
  fields: "summary,status,assignee,updated,duedate,priority,issuetype,labels"
  max_results: 500
  page_size: 2          # small on purpose: every fetch has to page
  story_points_field: "customfield_10016"
  start_date_field: "customfield_10015"
  acceptance_criteria_field: ""
  epic_link_field: "parent"

confluence:
  base_url: "{url}/wiki"
  email: "pm@example.com"
  api_token: "token"
  lookback_days: 7
  max_results: 10

sharepoint:
  enabled: false

lint:
  stale_days: 14
  required_fields: [parent]
  min_title_words: 3
  vague_title_terms: [fix, stuff, misc, tbd, wip]
  story_types: [story, bug]
  require_acceptance_criteria: true
  acceptance_criteria_markers: ["acceptance criteria", "given ", "when ", "then "]
  require_estimate: true

review:
  batch_size: 8

ready:
  blocking_criteria:
    - clear-title
    - has-acceptance-criteria
    - has-estimate
    - sane-dates

daily:
  lookback_days: 1

cache:
  enabled: true
  path: "cache"
  ttl_seconds: 300

today:
  state_file: "today.json"
  max_needs_you: 5
  max_moved: 8
  max_aging: 3
  untouched_days: 3

state:
  shared_path: "."
  local_path: "."

triage:
  unassigned_in_sprint: true
  blocked: true
  mentions_me_within_days: 3
  new_bugs_within_days: 1
  in_sprint_untouched_days: 3
  overdue: true

publish:
  confluence:
    enabled: true
    space: "APS"
    parent_page: "Weekly Reports"
  teams:
    enabled: true
    webhook: "{url}/teams/webhook"

metrics:
  weeks: 8

membership:
{membership}

# ----------------------------------------------------------------------------
#  Products — the section `pm products` edits
# ----------------------------------------------------------------------------
products:

  - name: "Integration Platform"
    abbrev: "IP"
    project: "APS"

# ----------------------------------------------------------------------------
#  Workstreams — the section `pm workstreams` edits
# ----------------------------------------------------------------------------
workstreams:

  - name: "Secure Data Exchange"
    abbrev: "SDX"
    product: "IP"
    components: [{sdx_component}]
    confluence_space: "SDX"
    confluence_labels: [decision, risk]

  - name: "API Platform"
    abbrev: "APS"
    product: "IP"
    components: ["API Platform"]

  - name: "Integration Toolkit"
    abbrev: "ITK"
    product: "IP"
    components: ["Integration Toolkit"]

# ----------------------------------------------------------------------------
#  Output
# ----------------------------------------------------------------------------
output:
  directory: "."
  file: "weekly_report_{{date}}.md"
  audience: "directors"
  state_file: "report_state.json"
"""


class CliTestCase(unittest.TestCase):
    """Shared plumbing: one fake Jira for the class, a temp home per test."""

    @classmethod
    def setUpClass(cls):
        cls.jira = FakeJira(backlog(), PROJECT_COMPONENTS, pages())
        cls.jira.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.jira.__exit__(None, None, None)

    def setUp(self):
        # Use the full profile path for command examples, even when Windows
        # supplies an 8.3 temporary directory such as RUNNER~1.
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="pm-e2e-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.write_config("config.yaml")

    def write_config(self, name, membership="  inherit_from_parent: true",
                     sdx_component='"Secure Data Exchange"'):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(CONFIG.format(url=self.jira.url, membership=membership,
                                   sdx_component=sdx_component))
        return path

    def run_pm(self, *args, config="config.yaml", expect=0):
        # cp1252 is the Windows console default. The child must still print
        # arrows; the parent reads those bytes as UTF-8.
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "cp1252"
        proc = subprocess.run(
            [sys.executable, PM, *args, "--config",
             os.path.join(self.dir, config)],
            cwd=self.dir, capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=env, timeout=120)
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, expect,
                         f"`pm {' '.join(args)}` exited "
                         f"{proc.returncode}:\n{output}")
        return output

    def read_output(self, pattern):
        matches = [f for f in os.listdir(self.dir) if re.match(pattern, f)]
        self.assertEqual(len(matches), 1,
                         f"expected one {pattern} file, found {matches}")
        with open(os.path.join(self.dir, matches[0]), "r",
                  encoding="utf-8") as fh:
            return fh.read()

    def keys_in_scope(self, abbrev, config="config.yaml"):
        """Every issue `pm ready` sees for one workstream."""
        self.run_pm("ready", "-w", abbrev, config=config)
        report = self.read_output(r"ready_report_.*\.md")
        os.remove(os.path.join(self.dir, [f for f in os.listdir(self.dir)
                                          if f.startswith("ready_report_")][0]))
        return set(re.findall(r"APS-\d+", report))


class MembershipScopeTests(CliTestCase):
    def test_inherited_and_directly_tagged_work_is_in_scope(self):
        self.assertEqual(
            self.keys_in_scope("SDX"),
            {
                "APS-10",   # no component, under the SDX epic
                "APS-11",   # ditto
                "APS-12",   # sub-task two levels under the SDX epic
                "APS-30",   # its own SDX component, under an untagged epic
                "APS-31",   # sub-task of that directly tagged story
                "APS-50",   # under the SDX epic, names API Platform itself
            })

    def test_a_workstream_with_no_tagged_epic_still_finds_its_work(self):
        # Nothing in the backlog is an ITK epic — only APS-40 carries the
        # component. Before component membership existed this came back empty.
        self.assertEqual(self.keys_in_scope("ITK"), {"APS-40"})

    def test_other_workstreams_do_not_leak_in(self):
        keys = self.keys_in_scope("APS")
        self.assertEqual(keys, {"APS-20", "APS-50"})
        self.assertNotIn("APS-60", keys)     # done, and out of the sprint

    def test_child_component_wins_reassigns_shared_work(self):
        self.write_config("strict.yaml",
                          membership="  child_component_wins: true")
        self.assertNotIn("APS-50", self.keys_in_scope("SDX", config="strict.yaml"))
        self.assertIn("APS-50", self.keys_in_scope("APS", config="strict.yaml"))


class WorkstreamsCommandTests(CliTestCase):
    def test_list_shows_every_workstream_and_its_components(self):
        out = self.run_pm("workstreams")
        for expected in ("SDX", "Secure Data Exchange", "API Platform",
                         "Integration Toolkit", "APS"):
            self.assertIn(expected, out)

    def test_check_resolves_membership_against_jira(self):
        out = self.run_pm("workstreams", "check", "--show-jql", "-w", "SDX")
        self.assertIn("connected to", out)
        self.assertIn("epics carrying the component: 1", out)
        self.assertIn("issues tagged directly: 1", out)
        self.assertIn("Setup looks good", out)
        # --show-jql exposes the generated query for a sceptical reader.
        self.assertIn('component IN ("Secure Data Exchange")', out)
        self.assertIn("parentEpic IN (APS-1)", out)

    def test_check_counts_issues_per_scope(self):
        out = self.run_pm("workstreams", "check", "-w", "ITK")
        self.assertIn("~1 issue(s)", out)

    def test_check_catches_a_mistyped_component(self):
        self.write_config("typo.yaml", sdx_component='"Secure Data Exchang"')
        out = self.run_pm("workstreams", "check", "-w", "SDX",
                          config="typo.yaml", expect=1)
        self.assertIn("does not exist in the project", out)
        self.assertIn("Did you mean: Secure Data Exchange", out)

    def test_add_then_remove_a_workstream_without_touching_comments(self):
        path = os.path.join(self.dir, "config.yaml")
        with open(path, encoding="utf-8") as fh:
            before = fh.read()

        out = self.run_pm("workstreams", "add", "--name", "Billing Platform",
                          "--abbrev", "BIL", "--components", "Billing Platform",
                          "--confluence-space", "BIL")
        self.assertIn("Added BIL", out)

        with open(path, encoding="utf-8") as fh:
            after = fh.read()
        self.assertIn("#  Workstreams — the section `pm workstreams` edits",
                      after)
        self.assertIn('audience: "directors"', after)
        self.assertIn("BIL", self.run_pm("workstreams"))

        self.run_pm("workstreams", "remove", "BIL")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)

    def test_add_refuses_a_duplicate(self):
        out = self.run_pm("workstreams", "add", "--name", "Another",
                          "--abbrev", "SDX", "--components", "X", expect=1)
        self.assertIn("already exists", out)


class LintTests(CliTestCase):
    def _findings(self):
        self.run_pm("lint", "--json")
        import json
        with open(os.path.join(self.dir, [f for f in os.listdir(self.dir)
                                          if f.startswith("lint_report_")][0]),
                  encoding="utf-8") as fh:
            return json.load(fh)

    def test_findings_land_on_the_right_issues_and_workstreams(self):
        findings = self._findings()
        by_key = {}
        for f in findings:
            by_key.setdefault(f["key"], set()).add(f["rule"])

        self.assertIn("vague-title", by_key.get("APS-11", set()))
        self.assertIn("bad-dates", by_key.get("APS-30", set()))
        self.assertIn("no-estimate", by_key.get("APS-20", set()))
        self.assertIn("missing-acceptance-criteria", by_key.get("APS-20", set()))
        self.assertEqual(
            {f["workstream"] for f in findings if f["key"] == "APS-20"}, {"APS"})

    def test_inherited_components_are_never_nagged_about(self):
        rules = {f["rule"] for f in self._findings()}
        self.assertNotIn("missing-component", rules)

    def test_epics_are_linted_but_not_asked_for_a_parent(self):
        keys = {f["key"] for f in self._findings()}
        self.assertNotIn("APS-1", keys)
        missing_epic = {f["key"] for f in self._findings()
                        if f["rule"] == "missing-parent"}
        self.assertEqual(missing_epic, {"APS-40"})   # the only orphan


class DailyTests(CliTestCase):
    @classmethod
    def setUpClass(cls):
        data = backlog()
        next(issue for issue in data if issue["key"] == "APS-11")["labels"] = ["blocked"]
        cls.jira = FakeJira(data, PROJECT_COMPONENTS, pages())
        cls.jira.__enter__()

    def test_label_only_blocker_reaches_screen_and_file(self):
        shown = self.run_pm("daily", "-w", "SDX", "--plain", "--print")
        for text in (shown, self.read_output(r"daily_.*\.md")):
            section = text.upper().split("CONFIRMED BLOCKER MARKERS")[1].split("IN PROGRESS NOW")[0]
            self.assertIn("APS-11", section)

    def test_movement_and_work_in_progress(self):
        before = len(self.jira.calls)
        self.run_pm("daily", "-w", "SDX")
        fresh = self.jira.calls[before:]
        report = self.read_output(r"daily_.*\.md")
        self.assertIn("APS-10", report)
        self.assertIn("To Do → In Review", report)
        self.assertIn("A. Lee", report)
        self.assertIn("Waiting on the certificate review.", report)
        self.assertNotIn("Old note from last quarter.", report)
        self.assertIn("APS-11", report)              # in progress now
        self.assertNotIn("APS-20", report)           # moved 40 days ago
        self.assertFalse(any(
            c[0] == "POST" and "/v1/chat/completions" in c[1] for c in fresh))

    def test_widening_the_window_picks_up_older_moves(self):
        self.run_pm("daily", "--days", "60", "-w", "APS")
        report = self.read_output(r"daily_.*\.md")
        self.assertIn("APS-20", report)
        self.assertIn("Backlog → To Do", report)


class ReportTests(CliTestCase):
    def test_weekly_report_is_written_with_real_links(self):
        before = len(self.jira.calls)
        out = self.run_pm("report", "-w", "SDX")
        self.assertIn("Done. Report written to", out)
        posts = [c for c in self.jira.calls[before:]
                 if c[0] == "POST" and "/v1/chat/completions" in c[1]]
        import json
        blob = json.dumps(posts)
        self.assertIn("Waiting on the certificate review.", blob)
        self.assertNotIn("Old note from last quarter.", blob)
        with open(os.path.join(self.dir, "report_state.json"),
                  encoding="utf-8") as fh:
            saved = json.load(fh)
        self.assertIn("_ran_at", saved["SDX"])

        report = self.read_output(r"update_.*\.md")
        self.assertIn("Fake model reply for the end-to-end test", report)
        self.assertIn("## Sources", report)
        self.assertNotIn("## References", report)
        self.assertIn("**[APS-1 Secure exchange platform](", report)
        self.assertIn(f"{self.jira.url}/browse/APS-10", report)
        self.assertIn(f"{self.jira.url}/browse/APS-1", report)
        self.assertTrue(os.path.exists(os.path.join(self.dir,
                                                    "report_state.json")))

    def test_confluence_decisions_are_gathered_from_space_and_labels(self):
        self.run_pm("report", "-w", "SDX")
        report = self.read_output(r"update_.*\.md")
        self.assertIn("Decision: certificate rotation cadence", report)
        self.assertIn("Risk: HSM capacity during rotation", report)
        # The other workstream's space stays out of it.
        self.assertNotIn("Decision: rate limit defaults", report)

    def test_warm_then_leadership_makes_no_new_model_calls(self):
        self.run_pm("warm", "--report", "--audience", "pm,leadership", "-w", "SDX")
        before = [c for c in self.jira.calls
                  if c[0] == "POST" and "/v1/chat/completions" in c[1]]
        self.run_pm("report", "--audience", "leadership", "-w", "SDX")
        after = [c for c in self.jira.calls
                 if c[0] == "POST" and "/v1/chat/completions" in c[1]]
        self.assertEqual(len(after), len(before))

    def test_leadership_hides_child_keys_and_names(self):
        self.run_pm("report", "--audience", "leadership", "--product", "IP")
        report = self.read_output(r"update_.*_leadership_.*\.md")
        self.assertIn("## Summary", report)
        self.assertIn("### Headline", report)
        self.assertIn("Signal", report)
        self.assertNotIn("A. Lee", report)
        self.assertNotIn("APS-10", report)
        self.assertNotIn("Aging in", report)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "report_state.json")))
        self.assertTrue(os.path.exists(os.path.join(
            self.dir, "report_state_leadership.json")))

    def test_partner_report_names_only_visible_epics(self):
        self.run_pm("report", "--audience", "partner", "--product", "IP")
        report = self.read_output(r"update_.*_partner_.*\.md")
        self.assertIn("Secure exchange platform", report)
        self.assertNotIn("Public API foundations", report)
        self.assertNotIn("A. Lee", report)
        self.assertNotIn("http", report)

    def test_second_run_reports_what_changed(self):
        self.run_pm("report", "-w", "SDX")
        out = self.run_pm("report", "-w", "SDX")
        self.assertIn("changes: 0 new", out)


class CoverageTests(CliTestCase):
    def test_coverage_exits_when_work_is_unclaimed(self):
        out = self.run_pm("coverage", expect=1)
        self.assertIn("APS-3", out)
        self.assertIn("APS-50", out)
        self.assertIn("Documentation", out)


class ReadyTests(CliTestCase):
    def test_gate_names_the_blocking_gaps(self):
        self.run_pm("ready", "-w", "SDX")
        report = self.read_output(r"ready_report_.*\.md")
        self.assertIn("working agreement", report)
        self.assertIn("🔴 Not ready", report)
        self.assertIn("APS-11", report)              # vague title
        self.assertIn("sane-dates", report)          # APS-30's past due date
        self.assertIn("🟢 Ready", report)
        self.assertIn("APS-10", report)


class ReviewTests(CliTestCase):
    def test_review_runs_against_the_local_model(self):
        out = self.run_pm("review", "titles", "-w", "SDX")
        self.assertIn("issues reviewed", out)
        report = self.read_output(r"review_titles_.*\.md")
        self.assertIn("Nothing flagged", report)     # the fake model returns []


class ProductTests(CliTestCase):
    def test_list_shows_the_product_and_its_workstreams(self):
        out = self.run_pm("products")
        self.assertIn("IP", out)
        self.assertIn("Integration Platform", out)
        self.assertIn("SDX", out)
        self.assertIn("APS", out)
        self.assertIn("ITK", out)

    def test_product_filter_keeps_only_that_product(self):
        out = self.run_pm("lint", "--json", "--product", "IP")
        self.assertIn("(scope: product IP)", out)
        import json
        with open(os.path.join(self.dir, [f for f in os.listdir(self.dir)
                                          if f.startswith("lint_report_")][0]),
                  encoding="utf-8") as fh:
            findings = json.load(fh)
        self.assertTrue(findings)
        self.assertTrue(all(f["workstream"] in {"SDX", "APS", "ITK"}
                            for f in findings))

    def test_unknown_product_fails_loudly(self):
        out = self.run_pm("lint", "--product", "NOPE", expect=1)
        self.assertIn("Unknown product", out)
        self.assertIn("IP", out)

    def test_product_and_workstream_compose(self):
        out = self.run_pm("ready", "--product", "IP", "-w", "ITK")
        self.assertIn("product IP", out)
        report = self.read_output(r"ready_report_.*\.md")
        self.assertIn("APS-40", report)
        self.assertNotIn("APS-10", report)

    def test_unassigned_workstream_is_isolated_by_product_filter(self):
        self.run_pm("workstreams", "add", "--name", "Orphan Docs",
                    "--abbrev", "DOC", "--components", "Documentation")
        out = self.run_pm("workstreams", "--product", "UNASSIGNED")
        self.assertIn("DOC", out)
        self.assertNotIn("SDX", out.split("Abbrev", 1)[-1]
                         if "Abbrev" in out else out)

        isolated = self.run_pm("ready", "--product", "UNASSIGNED")
        self.assertIn("DOC", isolated)
        report = self.read_output(r"ready_report_.*\.md")
        self.assertNotIn("APS-10", report)

    def test_add_then_remove_a_product_without_touching_comments(self):
        path = os.path.join(self.dir, "config.yaml")
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
        out = self.run_pm("products", "add", "--name", "Billing Platform",
                          "--abbrev", "BILL", "--project", "BILL")
        self.assertIn("Added BILL", out)
        with open(path, encoding="utf-8") as fh:
            after = fh.read()
        self.assertIn("#  Products — the section `pm products` edits", after)
        self.assertIn("BILL", self.run_pm("products"))
        self.run_pm("products", "remove", "BILL")
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)

    def test_cannot_remove_a_product_workstreams_still_name(self):
        out = self.run_pm("products", "remove", "IP", expect=1)
        self.assertIn("still name it", out)

    def test_workstreams_add_tags_a_product(self):
        self.run_pm("products", "add", "--name", "Billing Platform",
                    "--abbrev", "BILL", "--project", "BILL")
        self.run_pm("workstreams", "add", "--name", "Invoicing",
                    "--abbrev", "INV", "--components", "Billing Platform",
                    "--product", "BILL")
        listed = self.run_pm("workstreams", "--product", "BILL")
        self.assertIn("INV", listed)
        self.assertNotIn("SDX", listed)

    def test_weekly_report_has_a_portfolio_section(self):
        self.run_pm("report", "--product", "IP")
        report = self.read_output(r"update_.*\.md")
        self.assertIn("## At a glance", report)
        self.assertIn("Integration Platform (IP)", report)


class DoctorTests(CliTestCase):
    def test_doctor_reports_each_check(self):
        out = self.run_pm("doctor")
        for label in ("config", "jira", "projects", "custom fields",
                      "membership", "model", "cache"):
            self.assertIn(label, out)
        self.assertIn("Setup looks good", out)
        self.assertIn("Test PM", out)
        self.assertIn("unclaimed", out)

    def test_discover_fields_prints_a_snippet(self):
        out = self.run_pm("doctor", "--discover-fields")
        self.assertIn("customfield_10016", out)
        self.assertIn("Story Points", out)
        self.assertIn("Suggested snippet", out)


class CacheTests(CliTestCase):
    def test_second_lint_reuses_the_cache(self):
        self.run_pm("lint", "--json", "-w", "ITK")
        searches = [c for c in self.jira.calls
                    if c[0] == "POST" and "search/jql" in c[1]]
        first = len(searches)
        self.assertGreater(first, 0)
        self.run_pm("lint", "--json", "-w", "ITK")
        searches = [c for c in self.jira.calls
                    if c[0] == "POST" and "search/jql" in c[1]]
        self.assertEqual(len(searches), first)

    def test_refresh_hits_jira_again(self):
        self.run_pm("lint", "--json", "-w", "ITK")
        searches = [c for c in self.jira.calls
                    if c[0] == "POST" and "search/jql" in c[1]]
        first = len(searches)
        self.run_pm("lint", "--json", "-w", "ITK", "--refresh")
        searches = [c for c in self.jira.calls
                    if c[0] == "POST" and "search/jql" in c[1]]
        self.assertGreater(len(searches), first)


class TodayTests(CliTestCase):
    def test_today_numbers_actions_and_do_previews(self):
        out = self.run_pm("today")
        self.assertIn("NEEDS YOU", out)
        self.assertIn("MOVED SINCE YESTERDAY", out)
        self.assertIn("AGING", out)
        self.assertIn("REFINEMENT GAPS", out)
        self.assertIn("SPRINT RECORD", out)
        self.assertIn("Ship certificate rotation", out)
        self.assertIn("Not started:", out)
        self.assertIn("Blocked:", out)
        self.assertIn("APS-30", out)                 # overdue
        self.assertIn("pm do", out)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "today.json")))

        self.assertIn("original folder", out)
        self.assertNotIn(" do 1 --dry-run", out)
        self.assertIn("Would PUT", self.run_pm("do", "1", "--dry-run"))

    def test_absolute_daily_continuation_from_another_folder(self):
        import shlex
        from pathlib import Path
        profile = Path(self.dir, "config.yaml")
        original = profile.read_text(encoding="utf-8")
        selected = original.replace('state_file: "today.json"', "state_file: " + json.dumps(str(profile.parent / "today.json")))
        for key in ("shared_path", "local_path"):
            selected = selected.replace(key + ': "."', key + ": " + json.dumps(self.dir))
        profile.write_text(selected, encoding="utf-8")
        out = self.run_pm("today")
        before = len([c for c in self.jira.calls if c[0] == "PUT"])
        command = next(l for l in out.splitlines() if l.startswith("  pm ") and " do 1 --dry-run" in l)
        arguments = shlex.split(command)[1:]
        self.assertEqual(arguments[:2], ["--config", os.path.join(self.dir, "config.yaml")])
        with tempfile.TemporaryDirectory() as other:
            foreign = Path(other, "today.json")
            foreign.write_text("{}")
            result = subprocess.run([sys.executable, PM, *arguments], cwd=other, capture_output=True,
                                    encoding="utf-8", timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(foreign.read_text(), "{}")
            preview = result.stdout
        self.assertIn("Would PUT", preview)
        self.assertIn("--dry-run: nothing was sent.", preview)
        self.assertIn("/rest/api/3/issue/", preview)
        puts = [c for c in self.jira.calls if c[0] == "PUT"]
        self.assertEqual(len(puts), before)

    def test_today_json_prints_only_json_on_stdout(self):
        proc = subprocess.run(
            [sys.executable, PM, "today", "--json", "-w", "SDX", "--config",
             os.path.join(self.dir, "config.yaml")],
            cwd=self.dir, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["actions"])
        self.assertEqual(payload["actions"][0]["n"], 1)
        self.assertIn("Gathering today's picture", proc.stderr)
        self.assertIn("(scope: SDX)", proc.stderr)
        self.assertNotIn("NEEDS YOU", proc.stdout + proc.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "today.json")))

    def test_do_without_confirm_refuses_to_write(self):
        self.run_pm("today")
        out = self.run_pm("do", "1", expect=1)
        self.assertIn("Refusing to write", out)

    def test_do_without_today_explains_itself(self):
        out = self.run_pm("do", "1", expect=1)
        self.assertIn("pm today", out)

    def test_today_respects_product_filter(self):
        out = self.run_pm("today", "--product", "IP", "-w", "SDX")
        self.assertIn("APS-30", out)
        self.assertNotIn("APS-20", out)              # APS workstream


class TodayWriteTests(CliTestCase):
    def test_do_yes_writes_the_due_date(self):
        self.run_pm("today")
        out = self.run_pm("do", "1", "--yes")
        self.assertIn("Sent.", out)
        puts = [c for c in self.jira.calls if c[0] == "PUT"]
        self.assertTrue(puts)
        self.assertIn("duedate", (puts[-1][2].get("fields") or {}))
        log = os.path.join(self.dir, "write-log.jsonl")
        self.assertTrue(os.path.exists(log))
        with open(log, encoding="utf-8") as fh:
            self.assertIn("APS-30", fh.read())


class LintDecisionTests(CliTestCase):
    def _findings(self, *extra):
        self.run_pm("lint", "--json", *extra)
        import json
        files = [f for f in os.listdir(self.dir)
                 if f.startswith("lint_report_") and f.endswith(".json")]
        with open(os.path.join(self.dir, files[0]), encoding="utf-8") as fh:
            return json.load(fh)

    def test_snooze_hides_a_finding_until_all(self):
        before = {f["key"] for f in self._findings() if f["rule"] == "vague-title"}
        self.assertIn("APS-11", before)
        out = self.run_pm("lint", "--snooze", "APS-11", "--until", "14d",
                          "--why", "cosmetic, agreed with A. Lee")
        self.assertIn("Remembered: snooze APS-11", out)
        self.assertIn("hidden", out)
        after = {f["key"] for f in self._findings()}
        self.assertNotIn("APS-11", after)
        shown = {f["key"] for f in self._findings("--all")}
        self.assertIn("APS-11", shown)

    def test_assign_hides_and_writes_assignee(self):
        out = self.run_pm("lint", "--assign", "APS-20", "--to", "dana",
                          "--why", "Dana will refine the AC", "--yes")
        self.assertIn("Remembered: assign APS-20", out)
        self.assertIn("Sent.", out)
        puts = [c for c in self.jira.calls if c[0] == "PUT"
                and "APS-20" in c[1]]
        self.assertTrue(puts)
        self.assertEqual(
            (puts[-1][2].get("fields") or {}).get("assignee"),
            {"accountId": "dana"})
        keys = {f["key"] for f in self._findings()}
        self.assertNotIn("APS-20", keys)


class TriageTests(CliTestCase):
    def test_triage_lists_and_apply_dry_run_sends_nothing(self):
        out = self.run_pm("triage")
        self.assertIn("TRIAGE", out)
        self.assertIn("APS-30", out)
        self.assertIn("pm help triage", out)
        self.assertIn("Return to this folder, profile, and scope", out)
        self.assertNotIn("pm triage --apply 1", out)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "triage.json")))
        before = len([c for c in self.jira.calls if c[0] == "PUT"])
        preview = self.run_pm("triage", "--apply", "1", "--dry-run")
        self.assertTrue("Would PUT" in preview or "Would POST" in preview)
        self.assertIn("nothing was sent", preview)
        puts = [c for c in self.jira.calls if c[0] == "PUT"]
        self.assertEqual(len(puts), before)

    def test_triage_apply_yes_writes(self):
        self.run_pm("triage")
        out = self.run_pm("triage", "--apply", "1", "--yes")
        self.assertIn("Sent.", out)
        puts = [c for c in self.jira.calls if c[0] == "PUT"]
        self.assertTrue(puts)


class RefineTests(CliTestCase):
    def setUp(self):
        super().setUp()
        # `pm refine --apply` rewrites the summary on the shared fake. A clear
        # title is no longer a lint finding, so put the short title back.
        for issue in self.jira.server.RequestHandlerClass.backlog:
            if issue["key"] == "APS-11":
                issue["summary"] = "Fix stuff"

    def test_refine_writes_a_worksheet_with_drafts(self):
        out = self.run_pm("refine", "-w", "SDX")
        self.assertIn("Drafts in refine_SDX_", out)
        text = self.read_output(r"refine_SDX_.*\.md")
        self.assertIn("## APS-11", text)
        self.assertIn("title: Fix retry handling in the exchange client", text)

    def test_refine_apply_writes_kept_fields(self):
        self.run_pm("refine", "-w", "SDX")
        out = self.run_pm("refine", "--apply", "-w", "SDX", "--yes")
        self.assertIn("Sent.", out)
        puts = [c for c in self.jira.calls if c[0] == "PUT"
                and "APS-11" in c[1]]
        self.assertTrue(puts)
        self.assertEqual(
            (puts[-1][2].get("fields") or {}).get("summary"),
            "Fix retry handling in the exchange client")

    def test_bare_apply_skips_workstreams_without_a_worksheet(self):
        self.run_pm("refine", "-w", "SDX")
        out = self.run_pm("refine", "--apply", "--yes")
        self.assertIn("Sent.", out)
        self.assertIn("no worksheet; skipped.", out)
        self.assertNotIn("No worksheet at", out)

    def test_apply_uses_an_earlier_days_worksheet(self):
        self.run_pm("refine", "-w", "SDX")
        today = self.read_output(r"refine_SDX_.*\.md")
        for name in os.listdir(self.dir):
            if re.match(r"refine_SDX_.*\.md", name):
                os.remove(os.path.join(self.dir, name))
        with open(os.path.join(self.dir, "refine_SDX_2026-01-05.md"), "w",
                  encoding="utf-8") as fh:
            fh.write(today)
        out = self.run_pm("refine", "--apply", "-w", "SDX", "--yes")
        self.assertIn("refine_SDX_2026-01-05.md", out)
        self.assertIn("Sent.", out)

    def test_apply_with_no_worksheet_explains_itself(self):
        out = self.run_pm("refine", "--apply", "-w", "SDX", expect=1)
        self.assertIn("No refine worksheet for SDX", out)

    def test_review_alias_prints_a_deprecation_note(self):
        out = self.run_pm("review", "titles", "-w", "SDX")
        self.assertIn("deprecated alias", out)


class InboxTests(CliTestCase):
    def test_note_then_inbox_create(self):
        out = self.run_pm("note", "customer wants an SSO audit export")
        self.assertIn("Captured #1", out)
        before = len(self.jira.calls)
        listed = self.run_pm("inbox")
        self.assertIn("#1", listed)
        self.assertIn("customer wants an SSO audit export", listed)
        self.assertNotIn("Export the SSO audit log", listed)
        self.assertFalse(any("/chat/completions" in path for _, path, *_ in self.jira.calls[before:]))
        self.assertIn("Export the SSO audit log", self.run_pm("inbox", "--suggest"))
        created = self.run_pm("inbox", "create", "1", "--yes")
        self.assertIn("Created APS-", created)
        posts = [c for c in self.jira.calls if c[0] == "POST"
                 and c[1].rstrip("/") == "/rest/api/3/issue"]
        self.assertTrue(posts)
        empty = self.run_pm("inbox")
        self.assertIn("Inbox is empty", empty)

    def test_inbox_drop(self):
        self.run_pm("note", "scratch this later")
        out = self.run_pm("inbox", "drop", "1")
        self.assertIn("Dropped #1", out)
        self.assertIn("Inbox is empty", self.run_pm("inbox"))

    def test_inbox_create_dry_run_sends_nothing(self):
        self.run_pm("note", "do not create this")
        before = [c for c in self.jira.calls if c[0] == "POST"
                  and c[1].rstrip("/") == "/rest/api/3/issue"]
        out = self.run_pm("inbox", "create", "1", "--dry-run")
        self.assertIn("nothing was sent", out)
        posts = [c for c in self.jira.calls if c[0] == "POST"
                 and c[1].rstrip("/") == "/rest/api/3/issue"]
        self.assertEqual(len(posts), len(before))


class ProductCheckTests(CliTestCase):
    def test_products_check_uses_the_team_project(self):
        out = self.run_pm("products", "check")
        self.assertIn("Team project: APS", out)
        self.assertIn("components name products and workstreams", out)
        self.assertIn("Setup looks good", out)


class MetricsTests(CliTestCase):
    def test_metrics_counts_done_work_and_writes_json(self):
        out = self.run_pm("metrics", "--weeks", "8", "-w", "SDX")
        self.assertIn("DELIVERY METRICS", out)
        self.assertIn("SDX", out)
        self.assertIn("Throughput by week", out)
        text = self.read_output(r"metrics_.*\.md")
        self.assertIn("APS-11", text)   # aging in-flight work
        payload = self.run_pm("metrics", "--json", "--weeks", "8", "-w", "APS")
        self.assertIn("metrics_", payload)
        import json
        files = [f for f in os.listdir(self.dir)
                 if f.startswith("metrics_") and f.endswith(".json")]
        with open(os.path.join(self.dir, files[0]), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["weeks"], 8)
        done = sum(b["done"] for b in data["products"][0]["workstreams"][0]["throughput"])
        self.assertGreaterEqual(done, 1)


class BriefTests(CliTestCase):
    def test_brief_is_per_audience(self):
        out = self.run_pm("brief", "--for", "standup", "--product", "IP", "-w", "SDX")
        self.assertIn("BRIEF \u2014 STANDUP", out)
        self.assertIn("first time with this audience", out)
        # A pipe is not a terminal: the key is followed by its address.
        self.assertIn(f"APS-10 <{self.jira.url}/browse/APS-10> — ", out)
        self.assertNotIn("## ", out)
        brief_file = self.read_output(r"brief_standup_.*\.md")
        self.assertIn(f"[APS-10]({self.jira.url}/browse/APS-10) — ", brief_file)
        self.assertIn("Waiting on the certificate review.", out)
        self.assertNotIn("Old note from last quarter.", out)
        self.assertTrue(os.path.exists(
            os.path.join(self.dir, "briefs", "standup.json")))
        second = self.run_pm("brief", "--for", "standup", "-w", "SDX")
        self.assertIn("since ", second)

    def test_named_window_does_not_move_brief_memory(self):
        memory = os.path.join(self.dir, "briefs", "review.json")
        out = self.run_pm("brief", "--for", "review", "--since", "2026-01-05", "-w", "SDX")
        self.assertIn("does not move the memory of when you last met review", out)
        self.assertFalse(os.path.exists(memory))
        self.run_pm("brief", "--for", "review", "-w", "SDX")
        with open(memory, encoding="utf-8") as fh:
            saved = fh.read()
        self.run_pm("brief", "--for", "review", "--since", "2026-01-05", "-w", "SDX")
        with open(memory, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), saved)

    def test_debrief_extracts_and_apply_dry_run_creates_nothing(self):
        notes = os.path.join(self.dir, "notes.md")
        with open(notes, "w", encoding="utf-8") as fh:
            fh.write("We agreed to rotate certificates by 17 Sep.\n")
        out = self.run_pm("brief", "--debrief", notes, "--for", "standup")
        self.assertIn("Rotate certificates by 17 Sep", out)
        self.assertIn("Book the rotation window", out)
        before = [c for c in self.jira.calls if c[0] == "POST"
                  and str(c[1]).rstrip("/") == "/rest/api/3/issue"]
        preview = self.run_pm("brief", "--debrief", notes, "--apply", "--dry-run")
        self.assertIn("nothing was sent", preview)
        after = [c for c in self.jira.calls if c[0] == "POST"
                 and str(c[1]).rstrip("/") == "/rest/api/3/issue"]
        self.assertEqual(len(after), len(before))


class PublishTests(CliTestCase):
    @classmethod
    def setUpClass(cls):
        parent = {"id": "4500", "space": "APS", "title": "Weekly Reports"}
        cls.jira = FakeJira(backlog(), PROJECT_COMPONENTS, pages() + [parent])
        cls.jira.__enter__()

    def test_publish_brief_keeps_personal_preparation_private(self):
        self.run_pm("note", "private-brief-marker")
        before = len(self.jira.calls)
        self.run_pm("brief", "--for", "review", "-w", "SDX", "--note", "1",
                    "--facts", "--publish", "--yes")
        sends = [c for c in self.jira.calls[before:] if c[0] in ("POST", "PUT")
                 and ("/content" in c[1] or "/webhook" in c[1])]
        self.assertGreaterEqual(len(sends), 2)
        self.assertNotIn("private-brief-marker", str(sends))


    def test_publish_dry_run_hits_neither_destination(self):
        path = os.path.join(self.dir, "update.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# Weekly State-of-Product Report\n\nHello directors.\n")
        before = list(self.jira.calls)
        out = self.run_pm("publish", path, "--dry-run")
        self.assertIn("Would POST", out)
        self.assertIn("nothing was sent", out)
        new = self.jira.calls[len(before):]
        posts = [c for c in new if c[0] == "POST"]
        self.assertEqual(posts, [])

    def test_publication_stops_and_keeps_the_file_across_all_entry_points(self):
        from pathlib import Path
        from unittest.mock import patch
        from tests.fake_jira import _Handler

        root = Path(self.dir)
        review = root / "review.md"
        review.write_text("# Review\n\nPublic summary", encoding="utf-8")
        settings = root / "config.yaml"
        valid = settings.read_text(encoding="utf-8")
        original = _Handler._send

        def respond(handler, payload, status=200, mime="application/json"):
            if handler.path == "/teams/webhook" and mode == "error":
                return original(handler, "Microsoft Teams endpoint returned HTTP error 429 secret-body",
                                mime="text/plain")
            if handler.path.endswith("/label") and mode == "signin":
                return original(handler, "<html>secret-body</html>", mime="text/html")
            return original(handler, payload, status, mime)

        with patch.object(_Handler, "_send", respond):
            for args in [("publish", str(review)), ("report", "-w", "SDX", "--facts", "--publish"),
                         ("brief", "--for", "Scope", "-w", "SDX", "--facts", "--publish")]:
                for mode in ("invalid", "preview", "error", "signin"):
                    if mode == "signin" and args[0] == "publish":
                        continue  # Standalone files do not request labels.
                    with self.subTest(entry=args[0], mode=mode):
                        settings.write_text(valid.replace(self.jira.url + "/teams/webhook", "pending-configuration")
                                            if mode == "invalid" else valid, encoding="utf-8")
                        before = len(self.jira.calls)
                        output = self.run_pm(*args, "--dry-run" if mode == "preview" else "--yes",
                                             expect=0 if mode == "preview" else 1)
                        sent = [path for method, path, *_ in self.jira.calls[before:]
                                if method in ("POST", "PUT") and path.startswith(("/wiki/", "/teams/"))]
                        self.assertNotRegex(output, "secret-body|pending-configuration|/teams/webhook")
                        if mode in ("invalid", "preview"):
                            self.assertEqual(sent, [])
                        elif mode == "error":
                            self.assertEqual(sent.count("/teams/webhook"), 1)
                            self.assertIn("publish-teams: failure", output)
                        else:
                            self.assertEqual(len(sent), 2)
                            self.assertTrue(sent[-1].endswith("/label"))
                            self.assertIn("publish-confluence-label: uncertain", output)
                        if mode in ("error", "signin"):
                            self.assertIn("saved file remains available", output)
                        self.assertEqual(review.read_text(encoding="utf-8"), "# Review\n\nPublic summary")

    def test_report_publish_yes_sends_to_confluence_and_teams(self):
        out = self.run_pm("report", "-w", "SDX", "--publish", "--yes")
        self.assertIn("Sent (publish-confluence)", out)
        self.assertIn("Sent (publish-teams)", out)
        conf = [c for c in self.jira.calls if c[0] in ("POST", "PUT")
                and "/wiki/rest/api/content" in str(c[1])]
        teams = [c for c in self.jira.calls if c[0] == "POST"
                 and "/teams/webhook" in str(c[1])]
        self.assertTrue(conf)
        self.assertTrue(teams)


class ScheduleTests(CliTestCase):
    def test_add_list_remove_and_refuse_writes(self):
        out = self.run_pm("schedule", "add", "today", "--at", "08:30")
        self.assertIn("Scheduled today", out)
        listed = self.run_pm("schedule")
        self.assertIn("today", listed)
        self.assertIn("08:30", listed)
        refused = self.run_pm("schedule", "add", "do", "--at", "09:00", expect=1)
        self.assertIn("not safe unattended", refused)
        self.run_pm("schedule", "remove", "today")
        empty = self.run_pm("schedule")
        self.assertIn("No scheduled commands", empty)


class FakeJiraTimeTests(unittest.TestCase):
    def test_offset_without_a_colon_is_comparable(self):
        from tests.fake_jira import _parse_jira_time
        stamp = _parse_jira_time("2026-09-22T09:12:03.000+0000")
        cutoff = dt.datetime(2026, 9, 22, 9, 12, 3, tzinfo=dt.timezone.utc)
        self.assertEqual(stamp, cutoff)
        self.assertGreater(stamp, cutoff - dt.timedelta(days=1))


if __name__ == "__main__":
    unittest.main()


class McpServerTests(CliTestCase):
    def _session(self, *messages):
        proc = subprocess.run(
            [sys.executable, PM, "mcp", "--yes-i-understand", "--config",
             os.path.join(self.dir, "config.yaml")],
            input="\n".join(json.dumps(m) for m in messages) + "\n",
            cwd=self.dir, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def test_tools_call_runs_the_command(self):
        replies = self._session(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "today", "arguments": {"workstream": "SDX"}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "lint", "arguments": {"workstream": "SDX"}}},
        )
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])
        today = replies[1]["result"]
        self.assertFalse(today.get("isError"), today)
        self.assertIn("actions", json.loads(today["content"][0]["text"]))
        lint = replies[2]["result"]
        self.assertFalse(lint.get("isError"), lint)
        self.assertIn("APS-", lint["content"][0]["text"])

    def test_tools_call_refuses_unknown_arguments_and_writes(self):
        replies = self._session(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "today", "arguments": {"since": "2026-01-01"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "refine", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "lint", "arguments": {"workstream": "--fix"}}},
        )
        self.assertTrue(replies[0]["result"]["isError"])
        self.assertIn("does not take since", replies[0]["result"]["content"][0]["text"])
        self.assertTrue(replies[1]["result"]["isError"])
        self.assertTrue(replies[2]["result"]["isError"])
        puts = [c for c in self.jira.calls if c[0] in ("PUT", "POST") and "/search" not in c[1]]
        self.assertEqual(puts, [])


class ChangesCommandTests(CliTestCase):
    def test_changes_writes_a_file(self):
        out = self.run_pm("changes", "-w", "SDX")
        self.assertIn("SAVED REPORT", out)
        self.assertIn("Report saved | changes_", out)
        self.assertIn("Catch-up comparison saved for this scope", out)
        text = self.read_output(r"changes_.*\.md")
        self.assertIn("# Changes", text)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "changes.json")))
        self.assertEqual(len([n for n in os.listdir(self.dir) if n.startswith("changes.json.")]), 1)
