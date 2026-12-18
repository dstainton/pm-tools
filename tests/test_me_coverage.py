"""Bounded personal summaries through the real CLI, file cache and a local Jira."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

from tests.fake_jira import FakeJira, _Handler
from tests.test_cli_end_to_end import CONFIG, PM


def issue(number, when, done=True):
    return dict(key=f"ALT-{number}", fields=dict(
        summary=f"Routing item {number}", updated=when, components=[dict(name="Routing")],
        resolutiondate=when if done else None, status=dict(name="Done" if done else "Open"),
        issuetype=dict(name="Story"), labels=[]))


def completed(count):
    # UTC account. The first match is within the JQL margin but outside the sprint.
    return [issue(15, "2026-12-15T08:00:00Z"), issue(13, "2026-12-13T12:00:00Z")] + [
        issue(100 + n, "2026-12-14T12:00:00Z") for n in range(count - 1)]


class AssignmentCoverage(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        sprint = dict(id=600, name="ALT Sprint 6", state="active",
                      startDate="2026-12-01T00:00:00Z", endDate="2026-12-14T23:59:59Z")
        self.server = stack.enter_context(FakeJira([], {"ALT": ["Routing"]}, sprints={"1": [sprint]}))
        self.command = [sys.executable, PM]
        self.opened, self.done = [], []
        self.faults = {}

        def search(handler, body):
            if body["fields"] == ["key"]:
                return handler._send(dict(issues=[], isLast=True))
            kind = "finished" if "resolutiondate" in body["fields"] else "open"
            rows = self.done if kind == "finished" else self.opened
            offset = int(body.get("nextPageToken", "0"))
            if (kind, offset) in self.faults:
                return handler._send(*self.faults[kind, offset])
            end = offset + body["maxResults"]
            data = dict(issues=rows[offset:end], isLast=end >= len(rows))
            if not data["isLast"]:
                data["nextPageToken"] = str(end)
            return handler._send(data)

        stack.enter_context(patch.object(_Handler, "_search", search))

    def configure(self, maximum, size):
        cfg = yaml.safe_load(CONFIG.format(url=self.server.url, membership="  inherit_from_parent: false",
                                           sdx_component='"Routing"'))
        cfg["jira"].update(max_results=maximum, page_size=size)
        cfg["products"][0]["project"] = "ALT"
        cfg["workstreams"] = [dict(cfg["workstreams"][0], abbrev="WT")]
        cfg["comments"] = dict(enabled=False)
        (self.root / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")

    def invoke(self, mode, snapshot=False):
        start = len(self.server.calls)
        env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root), PYTHONUTF8="1")
        env.pop("PM_CONFIG", None)
        window = [] if snapshot else ["--sprint", "open"]
        run = subprocess.run([*self.command, "me", "--workstream", "WT", *window, "--plain", mode],
                             cwd=self.root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        path, = self.root.glob("me_snapshot_*.md" if snapshot else "me_summary_600_*.md")
        saved = path.read_text(encoding="utf-8")
        self.assertIn(path.name, run.stdout)
        calls = self.server.calls[start:]
        queries = {"open": [], "finished": []}
        for method, url, *payload in calls:
            if method != "POST" or payload[0]["fields"] == ["key"]:
                continue
            body, = payload
            self.assertIn('project = "ALT"', body["jql"])
            self.assertIn('component IN ("Routing")', body["jql"])
            self.assertIn("currentUser()", body["jql"])
            kind = "finished" if "resolutiondate" in body["fields"] else "open"
            if kind == "finished":
                self.assertIn('resolved >= "2026-11-30"', body["jql"])
                self.assertIn('resolved < "2026-12-16"', body["jql"])
            queries[kind].append(body["maxResults"])
        return run.stdout, saved, queries

    def test_utc_margin_and_final_page_at_the_cap(self):
        for eligible, limit, size, expected, pages in [
                (1, 1, 1, 0, [1]),
                (500, 500, 100, 499, [100] * 5),
                (500, 501, 100, 500, [100] * 5 + [1]),
                (499, 500, 100, 499, [100] * 5)]:
            self.configure(limit, size)
            self.done = completed(eligible)
            for mode in ("--refresh", "--cached"):
                with self.subTest(eligible=eligible, limit=limit, mode=mode):
                    start = len(self.server.calls)
                    screen, saved, queries = self.invoke(mode)
                    live = mode == "--refresh"
                    self.assertEqual(queries["open"], [size] if live else [])
                    self.assertEqual(queries["finished"], pages if live else [])
                    # Membership, board and sprint verification remain live.
                    self.assertEqual(len(self.server.calls) - start, 3 + (1 + len(pages) if live else 0))
                    for text in (screen, saved):
                        keys = set(re.findall(r"\bALT-\d+\b", text))
                        self.assertEqual(keys, {row["key"] for row in self.done[1:expected + 1]})
                        self.assertEqual("Incomplete evidence for completed work" in text, eligible > expected)
                        if eligible > expected:
                            self.assertIn("--refresh", text)
                            self.assertNotIn("No confirmed completions", text)
                        else:
                            self.assertNotIn("Incomplete evidence", text)

    def test_open_coverage_is_independent_and_survives_reuse(self):
        self.configure(1, 1)
        self.opened = [issue(n, "2026-12-13T12:00:00Z", done=False) for n in (7, 8)]
        self.done = [issue(13, "2026-12-13T12:00:00Z")]
        for mode in ("--refresh", "--cached"):
            screen, saved, queries = self.invoke(mode)
            self.assertEqual(queries["open"], [1] if mode == "--refresh" else [])
            for text in (screen, saved):
                self.assertIn("Incomplete evidence for open assignments", text)
                self.assertNotIn("Incomplete evidence for completed work", text)
                self.assertIn("ALT-7", text)
                self.assertNotIn("ALT-8", text)
                self.assertIn("ALT-13", text)
        screen, saved, queries = self.invoke("--cached", snapshot=True)
        self.assertEqual(queries["open"], [])
        for text in (screen, saved):
            self.assertIn("Incomplete evidence for open assignments", text)
            self.assertIn("Retrieved subset", text)

    def test_interruption_keeps_findings_and_invalidates_an_older_complete_hit(self):
        self.configure(3, 1)
        screen, saved, _ = self.invoke("--refresh")
        for text in (screen, saved):
            self.assertNotIn("Incomplete evidence", text)
            self.assertIn("No confirmed completions", text)
            self.assertIn("Nothing open", text)
        self.done = [issue(n, "2026-12-13T12:00:00Z") for n in (13, 14)]
        self.faults = {("finished", 1): ({"message": "private response"}, 503),
                       ("open", 0): (dict(issues=[], isLast=False),)}
        for mode in ("--refresh", "--cached"):
            screen, saved, queries = self.invoke(mode)
            self.assertEqual(queries, {"open": [1], "finished": [1, 1]})
            for text in (screen, saved):
                self.assertIn("Incomplete evidence for completed work, open assignments", text)
                self.assertIn("ALT-13", text)
                self.assertNotRegex(text, "private response|ALT-14|Nothing open|Nothing still open")
        self.faults.clear()
        screen, saved, _ = self.invoke("--refresh")
        for text in (screen, saved):
            self.assertNotIn("Incomplete evidence", text)
            self.assertIn("ALT-14", text)

    def test_malformed_continuations_stop_with_a_partial_result(self):
        self.configure(3, 1)
        self.done = [issue(n, "2026-12-14T23:59:59Z") for n in (13, 14)]
        for page in [dict(issues=[]), dict(issues=[], isLast=True, nextPageToken="2"),
                     dict(issues=[self.done[0]], isLast=True), dict(issues=[], isLast=False, nextPageToken=42),
                     dict(issues=[self.done[1]], isLast=False, nextPageToken="1")]:
            with self.subTest(page=page):
                self.faults["finished", 1] = (page,)
                screen, saved, queries = self.invoke("--refresh")
                self.assertEqual(queries["finished"], [1, 1])
                for text in (screen, saved):
                    self.assertIn("ALT-13", text)
                    self.assertIn("Incomplete evidence for completed work", text)

    def test_list_only_cache_cannot_prove_completeness(self):
        from core import cache
        self.configure(1, 1)
        self.invoke("--refresh")
        cfg = yaml.safe_load((self.root / "config.yaml").read_text(encoding="utf-8"))
        cfg["cache"]["path"] = str(self.root / "cache")
        store = cache.attach(cfg, mode="cached")
        body, = [call[2] for call in self.server.calls
                 if call[0] == "POST" and "resolutiondate" in call[2]["fields"]]
        key = cache.cache_key("search", body["jql"], body["fields"], "changelog", 1)
        store.put(key, [])
        # Even an unexpected list under the new key must be a miss.
        for path in (self.root / "cache").glob("*.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(record["payload"], dict):
                record["payload"] = []
                path.write_text(json.dumps(record), encoding="utf-8")
        self.done = completed(1)
        screen, saved, queries = self.invoke("--cached")
        self.assertEqual(queries, {"open": [1], "finished": [1]})
        for text in (screen, saved):
            self.assertIn("Incomplete evidence for completed work", text)
        self.assertEqual(store.get(key), [])
