"""M6 regressions use only local synthetic data."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pm
from core import config, decisions, diagnostics, paths
from tests import test_knowledge as fixtures


class Integrity(unittest.TestCase):
    def test_missing_pin(self):
        with patch.dict(os.environ, PM_CONFIG="missing.yml"):
            for pin in ("missing.yml", None, ""):
                with self.assertRaises(SystemExit):
                    pm.resolve_config_path(pin)

    def test_conflicting_alias(self):
        with self.assertRaises(SystemExit):
            config._validate_confluence_tree({"confluence": {"team_page_id": "1", "root_page_id": "2"}})

    def test_damaged(self):
        with tempfile.TemporaryDirectory() as root:
            cfg = {"state": {"local_path": root, "shared_path": root}}
            p = Path(paths.decisions_path(cfg))
            for data in (b"{", b'{"decisions":[{}]}', b'{"decisions":[],"decisions":[]}'):
                p.write_bytes(data)
                with self.assertRaises(SystemExit):
                    decisions.record(cfg, "accept", "APP-1", "ok")
                self.assertEqual(p.read_bytes(), data)

    def test_diagnostics(self):
        for kind in (ValueError, TimeoutError, OSError):
            self.assertNotIn("CANARY", diagnostics.explain(kind("CANARY")))


class Collection(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.EvidenceTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def test_duplicate_after_resume(self):
        f = self.f
        for repeated in [fixtures.issue(), dict(fixtures.issue(), id="other"),
                         dict(fixtures.issue("APP-2"), id="APP-1")]:
            with patch("core.discovery_jira_checkpoint.issue_page",
                       side_effect=[(f.issues, "next"), ([repeated], None)]):
                self.assertEqual(f.sync(pages=1, restart=True)["status"], "partial")
                self.assertEqual(f.sync()["status"], "unavailable")
                self.assertFalse(f.hits())

    def test_outside_team(self):
        f = self.f
        del f.cfg["confluence"]["scopes"]
        f.cfg["confluence"].update(space="DOC", team_page_id="11")
        self.assertEqual(f.sync("confluence")["status"], "unavailable")
        self.assertFalse(f.hits())

    def test_stage_and_retention(self):
        f = self.f
        with patch("core.sources.send", side_effect=TimeoutError("CANARY")):
            state = f.sync()
        self.assertEqual(state["cause"], "timeout")
        self.assertIn("expires", state)
        self.assertNotIn("CANARY", str(state))

    def test_unknown_membership(self):
        from commands import doctor
        with patch.object(doctor, "_projects_in_play", return_value=["APP"]), \
                patch("core.queries.render", return_value="mock"), \
                patch("core.sources.fetch_jira_keys", side_effect=TimeoutError):
            self.assertTrue(doctor._check_membership({"jira": {}}))

    def test_resize(self):
        from core import progress
        with patch("shutil.get_terminal_size", return_value=os.terminal_size((11, 10))), \
                patch.dict(progress._state, raw=None, width=100):
            self.assertLessEqual(len(progress._line("very long " * 10, " 2s")), 10)

    def test_rate_limit_survives_invocation(self):
        import requests
        response = requests.Response()
        response.status_code = 429
        response.headers["Retry-After"] = "300"
        with patch("core.sources.send", side_effect=requests.HTTPError(response=response)) as send:
            state = self.f.sync()
            self.assertIn("retry_at", state)
            self.f.sync(restart=True)
            self.assertEqual(send.call_count, 1)

    def test_bounded_read_only(self):
        from core import http
        import requests
        with patch("core.http.requests.request", side_effect=requests.Timeout) as call, \
                patch("core.http.time.sleep"):
            for method, count in [("PUT", 1), ("POST", 1), ("GET", 2)]:
                call.reset_mock()
                with self.assertRaises(requests.Timeout):
                    http.bounded_reads(http.send)(method, "https://example.test/issue")
                self.assertEqual(call.call_count, count)


class Concurrency(unittest.TestCase):
    def test_processes(self):
        import json
        import subprocess
        import sys
        code = """
import sys
from types import SimpleNamespace
from commands import inbox
from core import decisions, model_cache
root, n = sys.argv[1:]
cfg = {"state": {"local_path": root}}
inbox.run_note(cfg, SimpleNamespace(text=[n]))
decisions.record(cfg, "accept", "APP-" + n, "ok")
for i in range(10):
    model_cache.store({"_model_cache_path": root}, "same", "", 0, n)
"""
        with tempfile.TemporaryDirectory() as root:
            jobs = [subprocess.Popen([sys.executable, "-c", code, root, str(i)],
                                     stdout=subprocess.DEVNULL) for i in range(4)]
            self.assertEqual([job.wait(timeout=60) for job in jobs], [0]*4)
            notes = json.loads(Path(root, "inbox.json").read_text())["notes"]
            self.assertEqual([n["n"] for n in notes], [1, 2, 3, 4])
            self.assertEqual(len(decisions.load({"state": {"local_path": root}})["decisions"]), 4)
            self.assertEqual(len(list(Path(root).glob("*.json"))), 3)

    def test_conflict(self):
        from core import resources
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "settings")
            path.write_text("external")
            with self.assertRaises(SystemExit):
                resources.save_settings(path, "overwrite", "original")
            with self.assertRaises(OSError):
                with resources.replacement(path) as file:
                    file.write("partial")
                    raise OSError
            self.assertEqual(path.read_text(), "external")


class Stewardship(unittest.TestCase):
    def test_decline_and_recovery(self):
        from core import health
        f = fixtures.EvidenceTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.assertNotIn("decline", f.sync())
        f.comments = []
        self.assertIn("decline", f.sync())
        with patch("core.sources.send", side_effect=TimeoutError):
            failed = f.sync()
            self.assertEqual(f.sync()["stalls"], 2)
        states = {"jira": failed}
        health.defer(f.cfg, health.concerns(f.cfg, states))
        self.assertIn("withheld", health.summary(f.cfg, states))
        self.assertTrue(f.sync()["recovered"])
        self.assertFalse(f.sync()["recovered"])

    def test_timer_status(self):
        from commands import schedule
        from core import health
        from datetime import datetime, timezone
        with tempfile.TemporaryDirectory() as root:
            cfg = dict(state=dict(local_path=root), _config_path="cfg")
            self.assertFalse(health.automation(cfg))
            job = dict(name="knowledge", args=["--scheduled", "--config", "cfg"],
                       created="2025-01-01T00:00:00+00:00")
            schedule._save(cfg, dict(jobs=[job]))
            self.assertIn("unconfirmed", health.automation(cfg, datetime(2025,1,2,tzinfo=timezone.utc)))
            schedule._save(cfg, dict(jobs=[dict(job, registration="failed")]))
            self.assertIn("failed", health.automation(cfg))


class GuidedMaintenance(unittest.TestCase):
    def test_approval_and_cancellation(self):
        from commands import maintenance
        f = fixtures.EvidenceTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        import yaml
        from core import config
        profile = f.path / "config.yaml"
        profile.write_text(yaml.safe_dump(f.cfg))
        f.cfg = config.load_config(profile)
        with patch.object(maintenance, "consent", return_value=False):
            maintenance.verify(f.cfg, "jira")
        self.assertEqual(maintenance.health.inspect(f.cfg)["jira"]["status"], "not collected")
        with patch.object(maintenance, "consent", return_value=True):
            maintenance.verify(f.cfg, "jira")
        self.assertEqual(maintenance.health.inspect(f.cfg)["jira"]["status"], "complete")

    def test_patch_preserves_login_and_comments(self):
        from core import config_patch
        import yaml
        original = "jira:\n  api_token: ${ENV:SECRET} # keep\nfile_roots: [] # user\n"
        changed = config_patch.change(original, ["file_roots"], [dict(name="Test")])
        self.assertIn("api_token: ${ENV:SECRET} # keep", changed)
        self.assertIn("# user", changed)
        self.assertEqual(yaml.safe_load(changed)["file_roots"][0]["name"], "Test")

    def test_no_unattended_prompts(self):
        from commands import maintenance
        with patch("commands.setup._tty", return_value=False), self.assertRaises(SystemExit):
            maintenance.run({}, object())


class WikiRepair(unittest.TestCase):
    def test_scope_link(self):
        from commands import wiki_setup
        base = "https://site.atlassian.net/wiki"
        cfg = {"confluence": {"base_url": base}}
        with patch("core.sources.fetch_confluence_page", return_value=fixtures.page("11", "")) as read:
            with self.assertRaises(SystemExit):
                wiki_setup.resolve(cfg, "https://other.atlassian.net/wiki/spaces/DOC/pages/11")
            read.assert_not_called()
            url = base + "/spaces/DOC/pages/11/old-title"
            self.assertEqual(wiki_setup.resolve(cfg, url, "10")[1], "11")
            for change in [dict(status="archived"), dict(id="22"), dict(ancestors=[])]:
                read.return_value = dict(fixtures.page("11", ""), **change)
                with self.assertRaises(SystemExit):
                    wiki_setup.resolve(cfg, url, "10")
            read.return_value = fixtures.page("11", "", type="folder")
            self.assertEqual(wiki_setup.resolve(cfg, url.replace("/pages/", "/folders/"))[1], "11")
            folder = url.replace("/pages/", "/folder/")
            self.assertEqual(wiki_setup.resolve(cfg, folder, "10")[1], "11")
            with self.assertRaises(SystemExit):
                wiki_setup.resolve(cfg, url)
            read.reset_mock()
            for path in ("DOC/folder/0", "DOC/folder/wrong", "DOC/file/11", "DOC/folder/"):
                with self.assertRaises(SystemExit):
                    wiki_setup.resolve(cfg, base + "/spaces/" + path)
            read.assert_not_called()

    def test_redirect(self):
        import requests
        from core import sources
        with patch("core.sources.requests.get") as get:
            get.return_value.status_code = 302
            with self.assertRaises(requests.HTTPError):
                sources.send("GET", "https://example.test", auth=("test","test"))
            self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_replacement_same_title(self):
        f = fixtures.EvidenceTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.cfg["confluence"]["scopes"] = [dict(type="page_tree", title="Policy 10", space="DOC")]
        with patch("core.sources.search_confluence_by_title", return_value=[{"id":"10"}]) as search, \
                patch("core.sources.list_confluence_page_descendants", return_value=([], None)):
            self.assertEqual(f.sync("confluence")["status"], "complete")
            search.return_value = [{"id":"11"}]
            f.pages["11"]["title"] = "Policy 10"
            for restart in (False, True):
                self.assertEqual(f.sync("confluence", restart=restart)["status"], "unavailable")


class Dependencies(unittest.TestCase):
    def test_unrelated_binding_preserves_continuation(self):
        f = fixtures.EvidenceTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        stream = f.cfg["workstreams"][0]
        with patch("core.discovery_jira_checkpoint.issue_page",
                   side_effect=[(f.issues, "next"), ([fixtures.issue("APP-2")], None)]) as read:
            self.assertEqual(f.sync(pages=1)["status"], "partial")
            stream["confluence_page_id"] = "12"
            self.assertEqual(f.sync()["committed"], 6)
            self.assertEqual(read.call_args.args[3], "next")
        ref = f.hits()[0]["reference"]
        stream["confluence_page_id"] = "10"
        self.assertTrue(f.hits(reference=ref))
        stream["components"] = ["Different"]
        self.assertFalse(f.hits(reference=ref))

    def test_file_scope(self):
        from tests import test_file_sources
        f = test_file_sources.Library()
        self.addCleanup(f.doCleanups)
        f.setUp()
        (f.folder / "plain.txt").write_text("Orchid")
        self.assertEqual(f.sync()["indexed"], 1)
        f.cfg["products"][0].update(confluence_page_id="80")
        self.assertTrue(f.find("Orchid"))
        f.cfg["file_roots"][0]["workstream"] = ""
        self.assertFalse(f.find("Orchid"))

    def test_legacy_not_restamped(self):
        f = fixtures.EvidenceTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.sync()
        with f.db:
            f.db.execute("UPDATE scans SET boundary='old'")
        self.assertFalse(f.hits())


class WindowsSafety(unittest.TestCase):
    def test_ambiguous_states(self):
        import stat
        from types import SimpleNamespace
        from core import file_sources as files
        for flags, reason in [(0x40000, "recall or offline"), (0x80400, "pinned reparse unverified"),
                              (0x100000, "unpinned"), (0x400, "unverified reparse")]:
            info = SimpleNamespace(st_file_attributes=flags, st_mode=stat.S_IFDIR)
            self.assertTrue(files._unsafe(info))
            self.assertEqual(files.availability(info), reason)

    @unittest.skipUnless(os.name == "nt", "native Win32 only")
    def test_handle(self):
        from core import file_sources as files
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "Test.txt")
            path.write_bytes(b"Local")
            stamp = files._stamp(files._check(path))
            self.assertEqual(files._read(path, stamp, 128), b"Local")
            path.write_bytes(b"Other bytes")
            with self.assertRaises(files.InventoryChanged):
                files._read(path, stamp, 128)


class Intentions(unittest.TestCase):
    def test_every_example_parses(self):
        import shlex
        from core import helptext
        parser = pm.build_parser()
        for entry in helptext.CATALOGUE.values():
            for example in entry["examples"]:
                with self.subTest(example=example):
                    args = parser.parse_args(shlex.split(example)[1:])
                    self.assertFalse(getattr(args, "publish", False))

    def test_reopen_by_recognition(self):
        from commands import intentions, maintenance
        from core import private_context
        with tempfile.TemporaryDirectory() as root:
            cfg = dict(state=dict(local_path=root))
            private_context.save(cfg, "hard_to_recall", "meeting", audience="Project review")
            label, name, kind = private_context.catalogue(cfg)[0]
            self.assertIn("Project review", label)
            with patch.object(intentions, "maintenance", cli=maintenance.cli, Back=maintenance.Back) as menu:
                menu.choose.side_effect = ["saved", (label, name, kind), True]
                menu.invoke.side_effect = [(private_context.catalogue(cfg), [], [], 0, 0), None]
                intentions.resume(cfg)
                self.assertEqual([item.args for item in menu.invoke.call_args_list], [
                    (cfg, "saved", "list"), (cfg, "brief", "--reopen", "hard_to_recall")])

    def test_private_follow_up_without_shell_history(self):
        from core import migrations
        from commands import inbox
        import yaml
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "config.yaml")
            cfg = dict(config_version=migrations.template_version(), state=dict(local_path=root),
                       jira=dict(base_url="https://example.test", email="a", api_token="fake", project="APP"),
                       workstreams=[])
            path.write_text(yaml.safe_dump(cfg))
            with patch("commands.setup._tty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                    patch("sys.stderr.isatty", return_value=True), \
                    patch("commands.setup._ask", side_effect=["Check prototype"]), \
                    patch("core.sources.send") as send:
                pm._main(["--config", str(path), "note", "--follow-up"])
                send.assert_not_called()
            self.assertTrue(inbox._load(cfg)["notes"][0]["follow_up"])


class GuidedJourney(unittest.TestCase):
    def setUp(self):
        import yaml
        from core import migrations
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "config.yaml"
        jira = dict(base_url="https://site.atlassian.net", email="a", api_token="fake", project="APP")
        data = dict(config_version=migrations.template_version(), state=dict(local_path=str(self.root / "state")),
                    jira=jira, confluence=dict(base_url=jira["base_url"]+"/wiki", email="a",
                                              api_token="fake", team_page_id="99", space="DOC"), workstreams=[])
        self.path.write_text("# user comment\n" + yaml.safe_dump(data))
        self.cfg = config.load_config(self.path)

    def test_repair_and_collect(self):
        import json
        import requests
        from commands import wiki_setup
        from core import health
        page = dict(id="10", title="Team", spaceId="20", status="current")
        reads = []

        def get(url, *, params, **kwargs):
            path = url.split("/wiki/api/v2/")[1]
            reads.append(path)
            data = {"pages/10": page, "spaces/20": dict(id="20", key="DOC"),
                    "pages/10/descendants": {"results": []},
                    "pages/10/footer-comments": {"results": []},
                    "pages/10/inline-comments": {"results": []}}[path]
            if params.get("body-format") == "storage" and path == "pages/10":
                data = dict(page, body={"storage": {"value": "<p>Hello</p>"}}, labels={"results": []})
            response = requests.Response()
            response.status_code = 200
            response._content = json.dumps(data).encode()
            return response

        with patch("commands.setup._tty", return_value=True), \
                patch("commands.setup._ask", side_effect=["1","1","2","https://site.atlassian.net/wiki/spaces/DOC/pages/10","y","y"]), \
                patch("core.sources.requests.get", side_effect=get):
            wiki_setup.manage(self.cfg)
            from commands import maintenance
            maintenance.verify(config.load_config(self.path), "confluence")
        self.assertIn("pages/10/footer-comments", reads)
        self.assertIn("pages/10/inline-comments", reads)
        current = config.load_config(self.path)
        self.assertEqual(health.inspect(current)["confluence"]["status"], "complete")
        self.assertEqual(current["confluence"]["team_page_id"], "10")
        self.assertIn("# user comment", self.path.read_text())

    def test_add_then_stop(self):
        from commands import maintenance
        from core import health
        folder = self.root / "library"
        folder.mkdir()
        (folder / "test.txt").write_text("Orchid")
        answers = [str(folder), "c", "2", "Plans", "", "y", "y"]
        with patch("commands.setup._tty", return_value=True), patch("commands.setup._ask", side_effect=answers):
            maintenance.folders(self.cfg)
            maintenance.verify(config.load_config(self.path), "files:Plans")
        current = config.load_config(self.path)
        self.assertEqual(health.inspect(current)["files:Plans"]["indexed"], 1)
        with patch("commands.setup._tty", return_value=True), patch("commands.setup._ask", side_effect=["1", "2", "y"]):
            maintenance.folders(current)
        self.assertNotIn("files:Plans", health.inspect(config.load_config(self.path)))

    def test_json_error_never_formats_untrusted_value(self):
        from commands import knowledge
        from contextlib import redirect_stdout
        import io
        stream = io.StringIO()
        with patch("commands.knowledge._run", side_effect=ValueError("CANARY")), redirect_stdout(stream), \
                self.assertRaises(SystemExit):
            knowledge.run(self.cfg, pm.build_parser().parse_args(["knowledge","status","--json"]))
        self.assertNotIn("CANARY", stream.getvalue())

    def test_settings_changed_before_sync(self):
        from core import knowledge
        self.path.write_text("# someone else edited")
        with knowledge.connect(self.cfg) as db, patch("core.sources.send") as send:
            self.assertEqual(knowledge.sync(db, self.cfg, "jira")["status"], "settings changed")
            send.assert_not_called()

    def test_legacy_identity_history_is_private(self):
        from core import health
        self.assertTrue(health.same_binding(self.cfg, ["CANARY"], "1234"))
        self.assertFalse(health.same_binding(self.cfg, ["CANARY"], "2345"))
        self.assertNotIn("CANARY", health.path(self.cfg).read_text())
