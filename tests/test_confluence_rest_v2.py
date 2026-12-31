"""Exercise real setup and knowledge adapters against synthetic Cloud responses."""
import json
import tempfile
import unittest
from unittest.mock import patch

import requests

from commands import wiki_setup
from core import confluence_v2, knowledge, knowledge_sources, queries, registers, sources
from core.diagnostics import Fault


SITE = "https://site.atlassian.net/wiki"
SPACE = dict(id="9", key="DOC", status="current")


def document(pid, **extra):
    data = dict(id=pid, spaceId="9", status="current", title="Planning " + pid,
                createdAt="2025-01-10T10:00:00Z", labels={"results": [{"name": "team"}]},
                version=dict(number=2, createdAt="2025-02-01T10:00:00Z"),
                body={"storage": {"value": "<p>Orchid plan</p>"}})
    return dict(data, **extra)


def comment(cid, **parent):
    return dict(id=cid, status="current", version=dict(number=1, createdAt="2025-02-10T10:00:00Z"),
                body={"storage": {"value": "<p>Orchid discussion</p>"}}, **parent)


def batch(*items, link=None):
    return dict(results=list(items), _links={"next": link} if link else {})


class CloudReads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.wiki = dict(base_url=SITE, email="user@example.org", api_token="fake-token",
                         scopes=[dict(type="space", space="DOC")])
        self.cfg = dict(state=dict(local_path=folder.name), confluence=self.wiki,
                        jira=dict(base_url=SITE[:-5], project="APP"), workstreams=[])
        context = knowledge.connect(self.cfg)
        self.db = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.routes = {"spaces/9": SPACE, "spaces": batch(SPACE)}
        self.calls = []
        mocked = patch("core.sources.requests.get", side_effect=self.get)
        mocked.start()
        self.addCleanup(mocked.stop)

    def get(self, url, *, auth, params, allow_redirects, **kwargs):
        self.assertFalse(allow_redirects)
        self.assertEqual(auth, (self.wiki["email"], self.wiki["api_token"]))
        self.assertTrue(url.startswith(SITE + "/api/v2/"), url)
        path = url[len(SITE + "/api/v2/"):]
        self.calls.append((path, params))
        key = (path, params["cursor"]) if "cursor" in params else path
        if "get-draft" in params:
            key = (path, "draft")
        result = self.routes[key]
        response = requests.Response()
        response.url = url + "?private-canary"
        if isinstance(result, tuple):
            result, response.headers["Link"] = result
        response.status_code = result if isinstance(result, int) else 200
        response._content = json.dumps("private-canary" if isinstance(result, int) else result).encode()
        return response

    def sync(self, **options):
        return knowledge.sync(self.db, self.cfg, "confluence", **options)

    def hits(self):
        return knowledge.retrieve(self.db, self.cfg, "Orchid", limit=30)["results"]

    def add_document(self, pid, kind="pages", **fields):
        path = kind + "/" + pid
        self.routes[path] = document(pid, **fields)
        self.routes[path + "/footer-comments"] = batch()
        self.routes[path + "/inline-comments"] = batch()

    def test_link_check_reads_only_metadata_and_checks_space_identity(self):
        for kind in ("page", "folder"):
            path = kind + "s/42"
            self.routes[path] = dict(id="42", status="current", spaceId="9", parentId="3")
            self.routes[path + "/ancestors"] = batch(dict(id="3", type="folder"))
            item = wiki_setup.read_link(self.cfg, "DOC", kind, "42")
            self.assertEqual(item["ancestors"], [dict(id="3", type="folder")])
            self.assertEqual(self.calls[-3:], [(path, {}), ("spaces/9", {}), (path + "/ancestors", {"limit": 100})])
            with self.assertRaises(Fault):
                wiki_setup.read_link(self.cfg, "OTHER", kind, "42")
            for bad in (dict(status="draft"), dict(id="2"), dict(type="database"), dict(parentId="2")):
                self.routes[path] = dict(document("42"), **bad)
                with self.assertRaises(Fault):
                    wiki_setup.read_link(self.cfg, "DOC", kind, "42")

    def test_no_folder_probe_on_permission_error_or_retired_endpoint(self):
        for status in (401, 403, 410):
            self.routes["pages/10"] = status
            with self.assertRaises(requests.HTTPError) as caught:
                sources.fetch_confluence_page(self.cfg, "10")
            self.assertEqual(caught.exception.response.status_code, status)
        self.assertEqual([path for path, _ in self.calls], ["pages/10"] * 3)

    def test_folder_checkpoint_resumes_with_direct_comments_and_inherited_scope(self):
        # Guided setup stores a team ID without a separate content type.
        self.wiki.pop("scopes")
        self.wiki.update(space="DOC", team_page_id="10")
        self.routes["pages/10"] = 404
        self.routes["folders/10"] = dict(id="10", status="current", type="folder", spaceId="9", title="Root")
        path = "folders/10/descendants"
        self.routes[path] = (batch(dict(type="page", id="11", parentId="10")),
                             '<https://other.example.org/next?cursor=a%2Bb>; rel="next"')
        self.routes[path, "a+b"] = batch(dict(type="folder", id="13"), dict(type="page", id="12"))
        for pid in ("11", "12"):
            self.add_document(pid, parentId="10")
            self.routes[f"pages/{pid}/ancestors"] = batch(dict(type="folder", id="10"))
        self.routes["pages/11/footer-comments"] = batch(comment("21", pageId="11"), link="?cursor=c")
        self.routes["pages/11/footer-comments", "c"] = batch(comment("22", pageId="11"))
        self.routes["pages/11/inline-comments"] = batch(comment("23", pageId="11"))
        first = self.sync(pages=1)
        self.assertEqual(first["status"], "partial", first)
        self.assertEqual(first["indexed"], 4)
        self.assertFalse(self.hits())
        final = self.sync(pages=1)
        self.assertEqual(final["status"], "complete", final)
        self.assertEqual(final["indexed_by_type"], {"page": 2, "comment": 3})
        self.assertEqual(len(self.hits()), 5)
        self.assertEqual([params.get("cursor") for route, params in self.calls if route == path], [None, "a+b"])
        self.assertEqual([p for p, _ in self.calls].count("pages/11"), 1)
        page = next(r for r in self.hits() if r["kind"] == "page")
        self.assertEqual(page["metadata"]["ancestor_ids"], ["10"])
        self.assertEqual(page["metadata"]["labels"], ["team"])
        self.assertEqual(page["metadata"]["revision"], 2)
        self.routes["pages/11/footer-comments"] = 403
        failed = self.sync()
        self.assertEqual(failed["status"], "restricted", failed)
        self.assertEqual((failed["operation"], failed["http_status"]), ("confluence_comments", 403))
        self.assertNotIn("private-canary", str(failed))
        self.assertFalse(self.hits())

    def test_space_pages_then_blogs_have_separate_continuations(self):
        path = "spaces/9/pages"
        self.routes[path] = batch(document("11"), link="?cursor=second")
        self.routes[path, "second"] = batch(document("12"))
        self.routes["spaces/9/blogposts"] = batch(document("13"))
        self.add_document("11", labels={"results": [], "meta": {"hasMore": True}})
        self.routes["pages/11/labels"] = batch({"name": "alpha"}, link="?cursor=two")
        self.routes["pages/11/labels", "two"] = batch({"name": "beta"})
        self.add_document("12")
        self.add_document("13", "blogposts")
        self.routes["blogposts/13/footer-comments"] = batch(comment("14", blogPostId="13"))
        for expected in ("partial", "partial", "complete"):
            state = self.sync(pages=1)
            self.assertEqual(state["status"], expected, state)
        self.assertEqual(state["indexed_by_type"], {"page": 2, "blogpost": 1, "comment": 1})
        self.assertEqual(len(self.hits()), 4)
        self.assertTrue(any(hit["metadata"].get("labels") == ["alpha", "beta"] for hit in self.hits()))
        self.assertEqual([params["keys"] for p, params in self.calls if p == "spaces"], ["DOC"] * 3)
        self.assertEqual([p for p, _ in self.calls].count("spaces/9"), 0)
        self.assertIn(("pages/11", {"body-format": "storage", "include-labels": "true"}), self.calls)

    def test_no_space_pages_still_checks_blogs(self):
        self.routes["spaces/9/pages"] = batch()
        self.routes["spaces/9/blogposts"] = batch()
        state = self.sync(pages=1)
        self.assertEqual(state["status"], "complete", state)
        self.assertEqual(state["indexed"], 0)
        self.assertEqual(len(self.calls), 3)

    def test_versioned_storage_requires_a_fresh_check_and_refreshes_comments_and_labels(self):
        self.routes["spaces/9/pages"] = batch(dict(id="11", spaceId="9", status="current", version={"number": 2}))
        self.routes["spaces/9/blogposts"] = batch()
        self.add_document("11")
        self.routes["pages/11/footer-comments"] = batch(comment("21", pageId="11"))
        self.assertEqual(self.sync()["indexed"], 2)
        self.routes["pages/11"].pop("body")
        self.routes["pages/11"]["labels"] = batch(dict(name="changed"))
        self.routes["pages/11/footer-comments"] = batch()
        self.calls.clear()
        second = self.sync(mode="incremental")
        self.assertEqual((second["status"], second["removed"]), ("complete", 1), second)
        self.assertEqual([params for route, params in self.calls if route == "pages/11"], [{"include-labels": "true"}])
        self.assertEqual(self.hits()[0]["metadata"]["labels"], ["changed"])
        self.add_document("11", version={"number": 3}, body={"storage": {"value": "<p>Updated plan</p>"}})
        self.calls.clear()
        self.assertEqual(self.sync(mode="incremental")["status"], "complete")
        self.assertEqual([params.get("body-format") for path, params in self.calls if path == "pages/11"],
                         [None, "storage"])
        self.assertFalse(self.hits())

    def test_reader_honours_direct_comment_budget_across_categories(self):
        self.routes["pages/11/footer-comments"] = batch(comment("21", pageId="11"))
        self.routes["pages/11/inline-comments"] = batch(comment("22", pageId="11"), link="?cursor=more")
        rows = list(confluence_v2.Reader(self.wiki).comments("11", "page", 25, budget=2))
        self.assertEqual([row["id"] for row in rows], ["21", "22"])
        self.assertEqual([params["limit"] for _, params in self.calls], [2, 1])

    def test_custom_filters_and_existing_offsets_retain_cql_and_verify_content_with_v2(self):
        self.add_document("11")
        for offset in (25, None):
            if offset is None:
                self.cfg["queries"] = {"confluence.space": "space = {space} AND label = 'team'"}
                queries.validate_config(self.cfg)
            reader = knowledge_sources.Feed(self.cfg, "confluence", lambda message: None)
            with patch.object(sources, "list_confluence_inventory",
                              return_value=([dict(type="page", id="11")], False)) as search:
                rows, cursor, excluded = reader.page([0, offset])
            self.assertEqual(search.call_args.kwargs["start"], offset or 0)
            self.assertEqual((len(rows), cursor, excluded), (1, None, 0))
            self.assertEqual(rows[0]["key"], "11")
        self.assertEqual([p for p, _ in self.calls].count("pages/11"), 2)

    def test_only_confirmed_drafts_are_excluded_after_a_missing_page(self):
        self.wiki.update(scopes=[dict(type="page_tree", page_id="10", space_key="DOC")])
        self.add_document("10")
        self.routes["pages/10/descendants"] = batch(dict(type="page", id="11"))
        self.routes["pages/11"] = 404
        self.routes["pages/11", "draft"] = dict(id="11", status="draft")
        state = self.sync()
        self.assertEqual(state["status"], "complete", state)
        self.assertEqual((state["indexed"], state["excluded"]), (1, 1))
        self.assertEqual(self.calls[-1], ("pages/11", {"get-draft": "true"}))
        self.routes["pages/11", "draft"] = 404
        failed = self.sync()
        self.assertEqual((failed["operation"], failed["http_status"]), ("confluence_page", 404))
        self.assertFalse(self.hits())

    def test_space_id_change_during_continuation_cannot_widen_scope(self):
        self.routes["spaces/9/pages"] = batch(document("11"), link="?cursor=next")
        self.add_document("11")
        self.assertEqual(self.sync(pages=1)["status"], "partial")
        self.routes["spaces"] = batch(dict(id="10", key="DOC"))
        failed = self.sync()
        self.assertEqual(failed["cause"], "scope")
        self.assertEqual(self.calls[-1][0], "spaces")
        self.assertFalse(self.hits())

    def test_space_by_name_follows_header_pagination(self):
        self.routes["spaces"] = (batch(SPACE), '</api/v2/spaces?cursor=two>; rel="next"')
        self.routes["spaces", "two"] = batch(dict(id="15", key="ABC", name="Other space"))
        self.assertEqual(sources.find_confluence_space(self.cfg, "other space"),
                         {"key": "ABC", "name": "Other space"})
        self.assertEqual(len(self.calls), 2)

    def test_register_title_lookup_is_bound_to_the_resolved_space(self):
        reg = dict(title="Planning 11", space="DOC")
        self.routes["spaces/9/pages"] = batch(document("11"))
        self.assertEqual(registers.resolve_root(self.cfg, reg)["page_id"], "11")
        self.assertEqual(self.calls[-1][1]["title"], reg["title"])
        self.routes["spaces/9/pages"] = batch(document("11"), link="?cursor=more")
        with self.assertRaises(ValueError):
            registers.resolve_root(self.cfg, reg)

    def test_explicit_restrictions_are_retained_without_principals(self):
        self.add_document("11", restrictions={"user": ["private-canary"]})
        raw = sources.fetch_confluence_page(self.cfg, "11")
        self.assertTrue(raw["restricted"])
        self.assertNotIn("private-canary", str(raw))

    def test_page_root_and_skipped_subtree(self):
        self.wiki.update(scopes=[dict(type="page_tree", page_id="10", space_key="DOC")], skip=["Private"])
        self.add_document("10")
        self.routes["pages/10/descendants"] = batch(dict(type="page", id="11"))
        self.add_document("11", parentId="13")
        self.routes["pages/11/ancestors"] = batch(dict(type="page", id="10"), dict(type="folder", id="13"))
        self.routes["folders/13"] = dict(id="13", status="current", title="Private", spaceId="9")
        state = self.sync()
        self.assertEqual(state["status"], "complete", state)
        self.assertEqual((state["indexed"], state["excluded"]), (1, 1))
        self.assertFalse(any(p.startswith("pages/11/") and p.endswith("comments") for p, _ in self.calls))
        self.routes["pages/11/ancestors"] = batch(dict(type="folder", id="13"))
        self.assertNotEqual(self.sync()["status"], "complete")
        self.assertFalse(self.hits())

    def test_duplicate_and_cross_page_comments_do_not_publish(self):
        self.routes["spaces/9/pages"] = batch(document("11"))
        self.routes["spaces/9/blogposts"] = batch()
        self.add_document("11")
        self.routes["pages/11/footer-comments"] = batch(comment("21", pageId="11"))
        for other in (comment("21", pageId="11"), comment("22", pageId="12")):
            self.routes["pages/11/inline-comments"] = batch(other)
            state = self.sync(restart=True)
            self.assertNotEqual(state["status"], "complete")
            self.assertEqual(state["operation"], "confluence_comments")
            self.assertFalse(self.hits())

    def test_cursor_loop_and_conflicting_next_links_are_rejected(self):
        reader = confluence_v2.Reader(self.wiki)
        self.routes["spaces"] = (batch(SPACE, link="?cursor=one"), '<?cursor=two>; rel="next"')
        with self.assertRaises(Fault):
            reader.batch("spaces", {})
        self.routes["spaces", "one"] = batch(SPACE, link="?cursor=one")
        with self.assertRaises(Fault):
            reader.batch("spaces", {}, "one")
