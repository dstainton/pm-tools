"""Synthetic organizational evidence, independent of operational and discovery stores."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
import yaml

from core import knowledge as k, knowledge_sources as feed, migrations
from tests.fake_jira import FakeJira
from tests.test_discovery_jira_checkpoint import Response


ORIGINAL_KEYS = feed.sources.fetch_jira_keys


def issue(key="APP-1", title="Orchid routing"):
    return {"key": key, "id": key, "fields": {
        "project": {"key": key.split("-")[0]}, "summary": title,
        "description": {"content": [{"type": "text", "text": "Use routing rules"}]},
        "updated": "2025-02-01", "status": {"name": "Open"}, "labels": ["legacy"]}}


def page(pid, html, **extra):
    return dict({"id": pid, "space": {"key": "DOC"}, "type": "page", "title": "Policy " + pid,
                 "ancestors": [{"id": "10"}] if pid != "10" else [],
                 "body": {"storage": {"value": html}},
                 "version": {"number": 1, "when": "2024-03-01"}}, **extra)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.cfg = {"state": {"local_path": folder.name},
                    "jira": dict(base_url="https://example.org", project="APP", email="a", api_token="fake"),
                    "confluence": dict(base_url="https://example.org/wiki", email="a", api_token="fake",
                                       scopes=[dict(type="space", space="DOC")]),
                    "products": [dict(abbrev="P", name="New product")],
                    "workstreams": [dict(abbrev="W", product="P", components=["Routing"],
                                         confluence_page_id="10", confluence_space="DOC")],
                    "registers": [dict(type="decision", page_id="10", name="Choices", product="P")]}
        context = k.connect(self.cfg)
        self.db = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.issues = [issue()]
        self.pages = {
            "10": page("10", "<p>Log</p>"),
            "11": page("11", "<h2>Orchid</h2><p>Keep</p><table><tr><th>Status</th><td>Accepted</td></tr>"
                       "<tr><th>Authority</th><td>Board</td></tr><tr><th>Effective</th><td>2024</td></tr></table>"),
            "12": page("12", "<p>Orchid: remove</p><table><tr><th>Status</th><td>Proposed</td></tr></table>",
                       version=dict(number=2, when="2025-01-01")),
            "13": page("13", "<p>Orchid replacement</p><table><tr><th>Supersedes</th><td>11</td></tr></table>"),
            "14": page("14", "<script>hidden</script>"),
            "15": page("15", "<p>Orchid news</p>", type="blogpost", ancestors=[])}
        self.comments = [dict(id="4", body="Orchid comment", created="2025-01-01")]
        self.events = [dict(id="7", created="2023-01-01", items=[
            dict(field="Component", fromString="Orchid", toString="New name")])]
        self.mock("sources.send", side_effect=self.send)
        self.keys = self.mock("sources.fetch_jira_keys", return_value=["APP-1"])
        self.mock("sources.fetch_confluence_page", side_effect=lambda cfg, pid: self.pages.get(pid))
        self.mock("sources.list_confluence_inventory", side_effect=lambda *a, **kw: (
            list(self.pages.values()) + [self.pages["11"], {"type": "embed"}], False))
        self.mock("sources.list_confluence_comments", side_effect=lambda cfg, pid, **kw: (
            [page("60", "<p>Orchid reply</p>")] if pid == "11" else [], False))

    def mock(self, name, **kwargs):
        mock = patch("core." + name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def send(self, method, url, **kwargs):
        if method == "POST":
            return Response({"issues": self.issues, "isLast": True})
        if url.endswith("/comment"):
            return Response({"comments": self.comments, "total": len(self.comments)})
        if url.endswith("/changelog"):
            return Response({"values": self.events, "isLast": True})
        raise AssertionError("Unexpected source")

    def sync(self, name="jira", **kwargs):
        return k.sync(self.db, self.cfg, name, **kwargs)

    def hits(self, query="Orchid", **kwargs):
        return k.retrieve(self.db, self.cfg, query, limit=40, **kwargs)["results"]

    def test_unified_coverage_traceability_and_history(self):
        self.assertEqual(self.sync()["indexed"], 3)
        stats = self.sync("confluence")
        self.assertEqual(stats["status"], "complete")
        self.assertEqual(stats["scanned"], stats["retrieved"] + stats["duplicates"] + stats["excluded"])
        self.assertEqual((stats["indexed"], stats["empty"], stats["duplicates"], stats["excluded"]),
                         (7, 1, 2, 1))
        hits = self.hits()
        self.assertEqual(len(hits), 8)
        self.assertEqual({row["kind"] for row in hits}, {"issue", "event", "comment", "page", "blogpost"})
        self.assertEqual(len(self.hits(source="jira")), 3)
        self.assertEqual(len(self.hits(workstream="W", product="P", project="APP")), 7)
        self.assertFalse(self.hits(project="OTHER"))
        self.assertFalse(self.hits(workstream="UNSET"))
        event = next(r for r in hits if r["kind"] == "event")
        self.assertEqual(event["metadata"]["event_at"], "2023-01-01")
        self.assertTrue(event["metadata"]["historical"])
        docs = {r["source_key"]: r for r in hits if r["kind"] == "page"}
        self.assertEqual(docs["11"]["metadata"]["properties"],
                         dict(Status="Accepted", Authority="Board", Effective="2024"))
        self.assertEqual(docs["12"]["metadata"]["properties"]["Status"], "Proposed")
        self.assertEqual(docs["13"]["metadata"]["properties"]["Supersedes"], "11")
        detail = self.hits(reference=docs["11"]["reference"])[0]
        self.assertIn(["h2", "Orchid"], detail["structure"])
        self.assertEqual(detail["raw"], self.pages["11"])
        self.assertFalse(self.hits("hidden"))
        self.assertEqual(self.hits(reference=event["reference"], source="confluence"), [])

    def test_empty_bodies_searchable_by_title_or_metadata_and_exact_lookup(self):
        self.pages["14"]["title"] = "Titleonly"
        self.pages["16"] = page("16", "", title="", metadata={"labels": {"results": [{"name": "Tagonly"}]}})
        self.pages["17"] = page("17", "<script>unreadable</script>", title="")
        stats = self.sync("confluence")
        self.assertEqual((stats["empty"], stats["metadata_only"], stats["unindexed"]), (3, 2, 1))
        self.assertEqual(stats["committed"], stats["indexed"] + stats["unindexed"])
        for term in ("Titleonly", "Tagonly"):
            hit, = self.hits(term)
            self.assertTrue(hit["metadata"]["body_empty"])
            self.assertIn(term, hit["metadata_match"])
            self.assertEqual(hit["passage"], "")
            detail, = self.hits(reference=hit["reference"])
            self.assertEqual(detail["passage"], "")
            self.assertEqual(detail["structure"], [])
        self.assertFalse(self.hits("unreadable"))
        ref, = self.db.execute("""SELECT reference FROM evidence
            LEFT JOIN discovery_fts_documents USING(doc_id) WHERE kind IS NULL""").fetchone()
        detail, = self.hits(reference=ref)
        self.assertEqual(detail["raw"], self.pages["17"])
        self.assertIn("pageId=17", detail["url"])
        self.assertFalse(self.hits(reference=ref, project="OTHER"))
        self.assertEqual(self.sync("confluence")["empty"], 3)
        self.cfg["confluence"]["api_token"] = "changed"
        self.assertFalse(self.hits(reference=ref))

    def test_private_question_does_not_inherit_a_whole_product_space(self):
        from types import SimpleNamespace
        from commands import awareness

        self.cfg["products"][0]["confluence_space"] = "DOC"
        ws = self.cfg["workstreams"][0]
        ws.pop("confluence_page_id")
        self.cfg["_workstreams"] = [ws]
        self.cfg["registers"] = []

        def question(**selection):
            args = SimpleNamespace(topic="Orchid", retrieval="lexical", **selection)
            return awareness.snapshot(self.cfg, args)["citations"]

        # Reproduce the earlier index before applying the new scope check.
        with patch("core.confluence_tree.shared_location", return_value=False):
            self.assertEqual(self.sync("confluence")["status"], "complete")
            self.assertTrue(question(workstream="W"))
        self.assertFalse(question(workstream="W"))
        self.assertEqual(self.sync("confluence")["status"], "complete")
        self.assertFalse(question(workstream="W"))
        self.assertTrue(question(product="P"))
        ws["confluence_page_id"] = "10"
        self.assertEqual(self.sync("confluence")["status"], "complete")
        self.assertTrue(question(workstream="W"))
        self.assertFalse(self.hits("news", workstream="W"))

    def test_membership_failures_withhold_scoped_results(self):
        self.sync()
        self.assertTrue(self.hits(product="P"))
        self.keys.side_effect = ORIGINAL_KEYS
        first = dict(issues=[{"key": "APP-1"}], nextPageToken="next")
        end = dict(issues=[], isLast=True)
        for pages in ([first, dict(first, nextPageToken="different")],
                      [first, dict(issues=[{"key": "APP-2"}], nextPageToken="next")],
                      [end, end, first, dict(issues=[], isLast=False)], [first, dict(issues=[], nextPageToken="another")],
                      [first, dict(issues=[{"key": "APP-1"}], isLast=True)],
                      [dict(issues=[{}], isLast=True)], [dict(issues=[], isLast=False)],
                      [dict(issues=[])], [dict(issues=[], nextPageToken=42)],
                      [first, requests.ConnectionError("interrupted")]):
            with self.subTest(pages=pages), patch("core.sources.send", side_effect=[
                    Response({"issues": self.issues, "isLast": True}), *[Response(r) if isinstance(r, dict) else r for r in pages]]):
                self.assertEqual(self.sync()["status"], "unavailable")
                result = k.retrieve(self.db, self.cfg, "Orchid", workstream="W")
                self.assertIn("membership", result["coverage"]["jira"]["reason"])
                self.assertFalse(result["results"])

    def test_complete_membership_uses_every_page(self):
        self.keys.side_effect = ORIGINAL_KEYS
        empty = Response(dict(issues=[], isLast=True))
        with patch("core.sources.send", side_effect=[
                Response({"issues": self.issues, "isLast": True}), empty, empty,
                Response(dict(issues=[{"key": "APP-2"}], nextPageToken="next", isLast=False)),
                Response(dict(issues=[{"key": "APP-1"}], isLast=True)),
                Response(dict(comments=[], total=0)), Response(dict(values=[], isLast=True))]):
            self.assertEqual(self.sync()["status"], "complete")
        self.assertTrue(self.hits(workstream="W", product="P"))

    def test_membership_parent_cap_is_visible(self):
        self.cfg["membership"] = dict(inherit_from_parent=True, max_parent_keys=1)
        self.keys.return_value = ["APP-1", "APP-2"]
        self.assertIn("max_parent_keys", self.sync()["reason"])
        self.assertFalse(self.hits(product="P"))

    def test_incremental_changes_and_removal(self):
        self.sync()
        old = self.hits("routing")[0]["reference"]
        with patch("core.discovery_fts._put", side_effect=AssertionError):
            self.assertEqual(self.sync()["unchanged"], 3)
        self.issues[0]["fields"]["summary"] = "Renamed"
        self.issues.append(issue("APP-2", "Another"))
        self.comments.clear()
        stats = self.sync()
        self.assertEqual(stats["removed"], 1)
        self.assertFalse(self.hits(reference=old))
        self.assertFalse(self.hits("comment"))
        self.assertEqual(len(self.hits("Another")), 1)
        self.assertFalse(self.hits("Another", product="P"))

    def test_refresh_hydrates_only_new_issues_and_rechecks_comments(self):
        self.sync()
        rows = [issue(key) for key in ("APP-1", "APP-2")]
        for row in rows:
            del row["fields"]["description"]
        self.comments.clear()
        with patch.object(feed.discovery_jira_checkpoint, "issue_page", return_value=(rows, None)), \
                patch("core.sources.search_issues", return_value=dict(
                    complete=True, issues=[issue("APP-2", "Fresh")])) as changed:
            self.assertEqual(self.sync()["unchanged"], 2)
            self.assertIn("APP-2", changed.call_args.args[1])
            self.assertNotIn("APP-1", changed.call_args.args[1])
        self.assertTrue(self.hits("Fresh"))
        self.assertFalse(self.hits("comment"))

    def test_versioned_body_reuse_and_comment_removal(self):
        self.sync("confluence")
        rows = [{key: v for key, v in raw.items() if key != "body"} for raw in self.pages.values()]
        with patch("core.sources.list_confluence_inventory", return_value=(rows, False)), \
                patch("core.sources.fetch_confluence_page", return_value=self.pages["14"]) as fetch, \
                patch("core.sources.list_confluence_comments", return_value=([], False)):
            self.assertEqual(self.sync("confluence")["removed"], 1)
            fetch.assert_called_once_with(self.cfg, "14")
        self.assertTrue(self.hits("replacement"))
        self.assertFalse(self.hits("reply"))

    def test_same_timestamp_uses_only_previous_description(self):
        self.sync()
        row = issue(title="Revised")
        del row["fields"]["description"], row["fields"]["labels"], row["fields"]["status"]
        with patch.object(feed.discovery_jira_checkpoint, "issue_page", return_value=([row], None)):
            self.assertEqual(self.sync()["status"], "complete")
        hit = self.hits("Revised")[0]
        detail = self.hits(reference=hit["reference"])[0]
        self.assertIn("description", detail["metadata"]["reused_content"])
        self.assertNotIn("labels", detail["raw"]["fields"])
        self.assertFalse(self.hits("legacy"))
        self.assertFalse(self.hits("Open"))
        self.assertTrue(self.hits("rules"))

    def test_same_version_drops_omitted_metadata_and_refreshes_rendered_text(self):
        self.pages["11"]["metadata"] = {"labels": {"results": [{"name": "obsolete"}]}}
        self.pages["11"]["body"]["view"] = {"value": "obsolete render"}
        self.pages["14"]["body"]["view"] = {"value": "oldmacro"}
        self.sync("confluence")
        self.assertTrue(self.hits("obsolete"))
        self.pages["14"]["body"]["view"]["value"] = "newmacro"
        rows = [{k: v for k, v in raw.items() if k not in ("metadata", "body", "ancestors")}
                for raw in self.pages.values()]
        with patch("core.sources.list_confluence_inventory", return_value=(rows, False)):
            self.assertEqual(self.sync("confluence")["status"], "complete")
            self.assertTrue(self.hits("newmacro"))
            self.assertFalse(self.hits("oldmacro"))
            self.assertFalse(self.hits("obsolete"))
            match = self.hits("Keep")[0]
            detail = self.hits(reference=match["reference"])[0]
            self.assertNotIn("view", detail["raw"]["body"])
            self.assertIn("storage", detail["metadata"]["reused_content"])
            self.assertFalse(self.hits("Keep", workstream="W"))
            with patch("core.sources.fetch_confluence_page", side_effect=ConnectionError()):
                self.assertEqual(self.sync("confluence")["status"], "unavailable")
            self.assertFalse(self.hits("newmacro"))

    def test_published_v2_and_draft_exclusion(self):
        rows = [dict(id=str(i), type="page", space=dict(key="DOC", id="7")) for i in range(20, 24)]
        rows[-1]["status"] = "draft"
        current = dict(id="20", title="Recovered", spaceId="7", status="current",
                       body={"storage": {"value": "Publishedtext"}}, version={"number": 4})
        with patch("core.sources.list_confluence_inventory", return_value=(rows, False)), \
                patch("core.sources.fetch_confluence_page_v2", side_effect=[
                    current, None, dict(id="21", status="draft", title="Drafttext"),
                    dict(id="22", status="draft", title="Drafttext")]) as v2:
            state = self.sync("confluence")
            self.assertEqual((state["status"], state["excluded"], state["indexed"]), ("complete", 3, 1))
            self.assertEqual(v2.call_args_list[2].kwargs, {"get_draft": True})
            self.assertEqual(v2.call_count, 4)
        hit, = self.hits("Publishedtext")
        self.assertEqual(hit["metadata"]["revision"], 4)
        self.assertTrue(hit["metadata"]["recovered_v2"])
        self.assertFalse(self.hits("Drafttext"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM evidence").fetchone()[0], 1)

    def test_v2_tree_recovery_and_conflicting_scope(self):
        self.cfg["confluence"]["scopes"] = [dict(type="page_tree", page_id="10", space="DOC")]
        self.pages["10"]["space"]["id"] = "7"
        current = dict(id="20", spaceId="7", parentId="10", status="current",
                       body={"storage": {"value": "Recovered"}})
        with patch("core.sources.list_confluence_page_descendants",
                   return_value=([dict(id="20", type="page", parentId="10")], None)):
            with patch("core.sources.fetch_confluence_page_v2", return_value=current):
                self.assertEqual(self.sync("confluence")["status"], "complete")
                self.assertTrue(self.hits("Recovered", workstream="W"))
            for bad in (None, dict(current, status="archived"), dict(current, id="21"),
                        dict(current, parentId="33"), dict(current, spaceId="9"), dict(current, body={})):
                with self.subTest(bad=bad), patch("core.sources.fetch_confluence_page_v2", return_value=bad):
                    self.assertEqual(self.sync("confluence", restart=True)["status"], "unavailable")
                    self.assertFalse(self.hits("Recovered"))

    def test_checkpoint_write_failure_rolls_back_the_page(self):
        self.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON scans
            WHEN NEW.state LIKE '%"status": "complete"%'
            BEGIN SELECT RAISE(ABORT,'disk'); END""")
        state = self.sync()
        self.assertEqual((state["status"], state["uncommitted"], state["pages"]), ("unavailable", 3, 0))
        self.assertEqual(self.db.execute("SELECT count(*) FROM evidence").fetchone()[0], 0)
        self.db.execute("DROP TRIGGER fail")
        self.assertEqual(self.sync()["indexed"], 3)

    def test_two_project_isolation(self):
        self.cfg["products"].append(dict(abbrev="O", project="OTHER"))
        with patch.object(feed.discovery_jira_checkpoint, "issue_page", side_effect=[
                ([issue()], None), ([issue("OTHER-1")], None)]):
            self.assertEqual(self.sync()["indexed"], 6)
        self.assertEqual(len(self.hits(project="OTHER")), 3)
        self.assertFalse(self.hits(project="OTHER", workstream="W"))
        ref = self.hits(project="APP")[0]["reference"]
        self.assertFalse(self.hits(reference=ref, project="OTHER"))

    def test_resume_after_cap_and_interrupt(self):
        with patch.object(feed.discovery_jira_checkpoint, "issue_page", side_effect=[
                ([issue()], "next"), KeyboardInterrupt(), ([issue("APP-2")], None)]) as fetch:
            self.assertEqual(self.sync(pages=1)["status"], "partial")
            self.assertFalse(self.hits())
            with self.assertRaises(KeyboardInterrupt):
                self.sync()
            self.assertEqual(self.sync()["committed"], 6)
            self.assertEqual([c.args[3] for c in fetch.call_args_list], [None, "next", "next"])
        self.assertEqual(len(self.hits()), 6)

    def test_fail_closed_access_and_atomic_index_recovery(self):
        self.sync()
        old = self.hits("routing")[0]["reference"]
        self.issues[0]["fields"]["summary"] = "Modified"
        with patch("core.discovery_fts._structure", side_effect=sqlite3.OperationalError("disk")):
            self.assertEqual(self.sync()["status"], "unavailable")
        self.assertFalse(self.hits())
        self.assertEqual(self.db.execute("SELECT count(*) FROM evidence WHERE reference=?", (old,)).fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM discovery_fts WHERE discovery_fts MATCH 'Modified'").fetchone()[0], 0)
        with patch("core.sources.send", side_effect=ConnectionError("private")):
            self.assertNotIn("private", str(self.sync()))
        self.assertEqual(self.sync()["indexed"], 3)
        denial = requests.Response()
        denial.status_code = 403
        with patch("core.sources.send", side_effect=requests.HTTPError(response=denial)):
            self.assertEqual(self.sync()["status"], "restricted")
        self.assertFalse(self.hits("Modified"))
        self.assertEqual(k.purge(self.db), 3)
        for table in ("evidence", "discovery_fts", "discovery_fts_documents", "discovery_source_structure",
                      "discovery_labels_fts", "memberships", "scans"):
            self.assertEqual(self.db.execute("SELECT count(*) FROM " + table).fetchone()[0], 0)

    def test_instance_settings_and_expiry(self):
        self.sync()
        self.cfg["jira"]["base_url"] = "https://other.example.org"
        self.assertFalse(self.hits())
        self.sync()
        self.assertTrue(all(row["url"].startswith("https://other.") for row in self.hits()))
        with patch.object(k, "MAX_AGE", -1):
            self.assertFalse(self.hits())
        self.cfg["products"][0]["name"] = "Renamed"
        self.assertFalse(self.hits())
        self.cfg.pop("jira")
        self.assertFalse(self.hits())

    def test_tree_overlap_short_fallback_and_unbounded_sections(self):
        self.cfg["confluence"]["scopes"].append(dict(type="page_tree", page_id="10", space="DOC"))
        self.pages["14"]["body"]["view"] = {"value": "<h2>Overview</h2><p>Hi</p>" +
                                            "<p>long content</p>" * 3000 + "<p>Lastword</p>"}
        with patch("core.sources.list_confluence_page_descendants", return_value=([self.pages["11"]], None)):
            self.assertEqual(self.sync("confluence")["duplicates"], 5)
        hit = self.hits("Lastword")[0]
        self.assertEqual(hit["metadata"]["body_format"], "view")
        self.assertEqual(len(self.hits(reference=hit["reference"])[0]["structure"]), 3003)

    def test_invalid_query_and_paging(self):
        self.sync()
        for query in ("", "++", "a " * 30):
            with self.assertRaises(ValueError):
                self.hits(query)
        first = k.retrieve(self.db, self.cfg, "orchid", limit=1)
        second = k.retrieve(self.db, self.cfg, "orchid", limit=1, offset=1)
        self.assertTrue(first["more"])
        self.assertNotEqual(first["results"], second["results"])
        self.assertFalse(self.hits('OR * NOT : "'))

    def test_legacy_database_and_private_notes_are_untouched(self):
        for name in ("discovery_jira.sqlite", "discovery_confluence.sqlite", "inbox.json"):
            path = self.path / name
            if name.endswith("sqlite"):
                with sqlite3.connect(path) as legacy:
                    legacy.execute("CREATE TABLE retained AS SELECT 'privatenote' AS text")
                legacy.close()
            else:
                path.write_text('["privatenote"]')
            before = path.read_bytes()
            self.sync()
            self.assertFalse(self.hits("privatenote"))
            k.purge(self.db)
            self.assertEqual(path.read_bytes(), before)


class CliTests(unittest.TestCase):
    def test_project_only_offline_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.yaml"
            def run(*args, code=0):
                result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "pm.py"),
                                         "knowledge", *args, "--config", str(path)],
                                        cwd=folder, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, code, result.stderr + result.stdout)
                return result
            with FakeJira([dict(key="APP-1", project="APP", summary="Orchid", updated="2025-02-01")]) as jira:
                path.write_text(yaml.safe_dump(dict(config_version=migrations.template_version(),
                    state=dict(local_path=folder),
                    jira=dict(base_url=jira.url, email="fake", api_token="private-token", project="APP"))))
                check = run("sync", "--json")
                self.assertIn("Collecting jira", check.stderr)
                self.assertEqual(json.loads(check.stdout)["coverage"]["jira"]["indexed"], 1)
                self.assertEqual(json.loads(run("sync", "--json").stdout)["coverage"]["jira"]["unchanged"], 1)
                self.assertFalse(any("chat/completions" in request[1] for request in jira.calls))
            results = run("search", "Orchid", "--json")
            ref = json.loads(results.stdout)["results"][0]["reference"]
            self.assertNotIn("private-token", results.stdout)
            self.assertIn("APP-1", run("show", ref).stdout)
            self.assertIn("No matching", run("search", "Absent").stdout)
            self.assertIn("error", json.loads(run("search", "***", "--json", code=2).stdout))
            self.assertIn("confirm", run("purge", code=2).stderr)
            self.assertIn("Unexpected", run("purge", "jira", "--yes", code=2).stderr)
            self.assertIn("Removed 1", run("purge", "--yes").stdout)
