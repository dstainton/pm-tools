"""Private synthetic libraries. Never use a person's documents or an active provider."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import file_sources, knowledge
from tests import test_file_sources


class Resources(unittest.TestCase):
    def test_opening_an_existing_index_preserves_bytes_until_a_folder_scan(self):
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"state": {"local_path": tmp}}
            path = Path(tmp, "knowledge.sqlite")
            with knowledge.connect(cfg) as db, db:
                # The previous release had no folder staging tables.
                db.execute("DROP TABLE IF EXISTS folder_queue")
                db.execute("DROP TABLE IF EXISTS folder_stage")
            before = path.read_bytes()
            with knowledge.connect(cfg) as db:
                knowledge.status(db, cfg, ["jira"])
            self.assertEqual(before, path.read_bytes())
            with knowledge.connect(cfg) as db:
                self.assertEqual(knowledge.purge(db), 0)
                self.assertFalse(db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name IN ('folder_stage','folder_queue')"
                ).fetchone())

    def test_low_space_pauses_before_content_and_continues(self):
        lib = test_file_sources.Library()
        lib.setUp()
        self.addCleanup(lib.doCleanups)
        (lib.folder / "plan.txt").write_text("Orchid")
        with patch("shutil.disk_usage", return_value=SimpleNamespace(free=1024)), \
                patch.object(file_sources, "_read", side_effect=AssertionError):
            stopped = knowledge.sync(lib.db, lib.cfg, "files:Plans")
        self.assertEqual(stopped["cause"], "storage")
        self.assertEqual(stopped["status"], "unavailable")
        self.assertFalse(lib.find("Orchid"))
        result = lib.sync()
        self.assertEqual(result["started"], stopped["started"])
        self.assertEqual(result["indexed"], 1)

    def test_reserve_includes_requested_working_space(self):
        with patch("shutil.disk_usage", return_value=SimpleNamespace(free=257 * 1024 ** 2)):
            file_sources.check_space({})
            with self.assertRaises(file_sources.StoragePressure):
                file_sources.check_space({}, 2 * 1024 ** 2)


class Managed(unittest.TestCase):
    def setUp(self):
        self.lib = lib = test_file_sources.Library()
        lib.setUp()
        self.addCleanup(lib.doCleanups)
        self.root = lib.cfg["file_roots"][0]
        self.root.update(collection="managed", max_files="auto", max_mb="auto")
        self.first = lib.folder / "a.txt"
        self.second = lib.folder / "b.txt"
        self.first.write_text("Orchid")
        self.second.write_text("Kitchen")

    def test_interrupted_first_inventory_rolls_back_staging_schema(self):
        with patch("core.library._list", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.lib.sync()
        self.assertFalse(self.lib.db.execute(
            "SELECT 1 FROM sqlite_master WHERE name IN ('folder_stage','folder_queue')"
        ).fetchone())
        self.assertEqual(self.lib.sync()["indexed"], 2)

    def test_stage_is_private_and_prior_is_rechecked(self):
        lib = self.lib
        first = lib.sync(pages=2)
        self.assertEqual(first["status"], "partial")
        self.assertNotIn("a.txt", str(first))
        self.assertFalse(lib.find("Orchid"))
        complete = lib.sync()
        self.assertEqual(complete["file_changes"], {"new": 2})
        self.first.write_text("Thistle")
        partial = lib.sync(pages=2)
        self.assertTrue(partial["prior_available"])
        self.assertEqual(lib.find("Kitchen")[0]["verified_since"], complete["started"])
        self.assertFalse(lib.find("Thistle"))
        self.assertFalse(lib.find("Orchid"))
        self.assertEqual(lib.sync()["file_changes"], {"unchanged": 1, "updated": 1})
        self.assertTrue(lib.find("Thistle"))
        self.assertEqual(lib.sync()["file_changes"], {"unchanged": 2})

    def test_mid_scan_mutation_rechecks_only_affected_documents(self):
        lib = self.lib
        lib.sync(pages=2)
        self.first.unlink()
        self.second.write_text("Sunflower")
        (lib.folder / "third.txt").write_text("Third")
        with patch.object(file_sources.subprocess, "run", wraps=file_sources.subprocess.run) as run:
            result = lib.sync()
        self.assertEqual(run.call_count, 2)
        self.assertEqual(result["indexed"], 2)
        self.assertFalse(lib.find("Kitchen"))
        self.assertTrue(lib.find("Sunflower"))
        self.second.unlink()
        self.assertEqual(lib.sync()["removed"], 1)
        self.assertFalse(lib.find("Sunflower"))

    def test_interrupted_publish_reuses_work_and_purge_clears_staging(self):
        lib = self.lib
        with patch.object(knowledge, "_put", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                lib.sync()
        self.assertFalse(lib.find("Orchid"))
        with patch.object(file_sources, "_read", side_effect=AssertionError):
            self.assertEqual(lib.sync()["indexed"], 2)
        self.assertTrue(lib.find("Orchid"))
        lib.sync(pages=1)
        knowledge.purge(lib.db)
        for table in ("folder_stage", "folder_queue", "evidence"):
            self.assertEqual(lib.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    def test_expiry_scope_and_revocation(self):
        lib = self.lib
        lib.sync()
        lib.sync(pages=1)
        with lib.db:
            row = knowledge._scan(lib.db, lib.cfg, "files:Plans")
            row["watermark"] = "2001-02-01T01:00:00+00:00"
            knowledge._save(lib.db, "files:Plans", knowledge.boundary(lib.cfg, "files:Plans"), row)
        self.assertFalse(lib.find("Orchid"))
        self.root["exclude"].append("a.txt")
        self.assertEqual(lib.sync()["indexed"], 1)
        self.assertFalse(lib.find("Orchid"))
        lib.cfg["file_roots"].clear()
        self.assertFalse(lib.find("Kitchen"))

    def test_queued_folder_vanishes_without_losing_other_work(self):
        from core import library
        sub = self.lib.folder / "temporary"
        sub.mkdir()
        with patch.object(library, "DIRECTORIES", 1):
            self.assertEqual(self.lib.sync(pages=1)["status"], "partial")
        sub.rmdir()
        result = self.lib.sync()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["indexed"], 2)

    def test_same_references_and_scope_as_the_original_collector(self):
        lib = self.lib
        lib.sync()
        managed = lib.find("Orchid", workstream="W")[0]["reference"]
        self.assertFalse(lib.find("Orchid", project="OTHER"))
        self.root.pop("collection")
        self.root.update(max_files=1000, max_mb=8)
        self.assertFalse(lib.find("Orchid"))
        lib.sync()
        self.assertEqual(lib.find("Orchid", workstream="W")[0]["reference"], managed)

    def test_limits_and_isolated_failure(self):
        self.root.update(max_files=1)
        with patch.object(file_sources, "_read", side_effect=AssertionError):
            self.assertNotEqual(knowledge.sync(self.lib.db, self.lib.cfg, "files:Plans")["status"], "complete")
        self.root.update(max_files=1000000)
        self.first.write_bytes(b"\xff")
        result = self.lib.sync()
        self.assertEqual(result["indexed"], 1)
        self.assertEqual(result["files"]["skipped_files"], 1)
        self.assertTrue(self.lib.find("Kitchen"))


class CloudFiles(unittest.TestCase):
    def test_no_attribute_only_exception(self):
        from core import onedrive as cloud
        from pathlib import Path
        trial = Path("OneDrive", "pm-residency-test")
        local = trial / cloud.LOCAL
        self.assertFalse(cloud.permitted(local))
        with patch.object(cloud, "_cloud") as api:
            with self.assertRaises(PermissionError):
                cloud.check(local, 0x80400, 0x9000001a)
            api.assert_not_called()
        with patch.object(cloud, "_trial") as scope:
            scope.get.return_value = (trial.parent, trial)
            self.assertTrue(cloud.permitted(local))
            self.assertFalse(cloud.permitted(trial / cloud.ONLINE))
            self.assertFalse(cloud.permitted(trial / "other.txt"))
            self.assertFalse(cloud.permitted(trial.parent / cloud.LOCAL))
            with patch.object(cloud, "_root_id", side_effect=(123, 456)), \
                    patch.object(cloud, "_cloud", return_value=lambda *args: 9):
                with self.assertRaises(PermissionError):
                    cloud.check(local, 0x80400, 0x9000001a)

    def test_unsafe_tags_flags_and_unknown_states_are_rejected(self):
        from core import onedrive as cloud
        tag = 0x9000001a
        cloud._eligible(0x80400, tag, 9)
        cloud._eligible(0x431, tag, 2)
        for flags in (0x1000, 0x40000, 0x400000, 0x100000):
            with self.assertRaises(PermissionError):
                cloud._eligible(0x80400 | flags, tag, 9)
        for other in (0, 0xa0000003, 0xa000000c, 0x90000018):
            with self.assertRaises(PermissionError):
                cloud._eligible(0x80400, other, 9)
        for state in (0, 1, 8, 25, 41, 0xffffffff):
            with self.assertRaises(PermissionError):
                cloud._eligible(0x80400, tag, state)

    def test_complete_on_disk_interval_required_on_handle(self):
        import ctypes
        from core import onedrive as cloud
        for start, size, status, allowed in [(0, 20, 0, True), (0, 19, 0, False),
                                            (1, 20, 0, False), (0, 20, 1, False)]:
            def query(handle, kind, offset, length, buffer, capacity, returned):
                self.assertEqual((kind, offset, length), (1, 0, 20))
                buffer[0], buffer[1] = start, size
                ctypes.cast(returned, cloud.w.LPDWORD)[0] = capacity
                return status
            with patch.object(cloud, "check"), patch.object(cloud, "_confirmed"), \
                    patch.object(cloud, "_cloud", return_value=query):
                if allowed:
                    cloud.resident(1, None, 0x80400, 0x9000001a, 20)
                else:
                    with self.assertRaises(PermissionError):
                        cloud.resident(1, None, 0x80400, 0x9000001a, 20)


class DocumentLimits(unittest.TestCase):
    def setUp(self):
        self.lib = lib = test_file_sources.Library()
        lib.setUp()
        self.addCleanup(lib.doCleanups)
        self.root = lib.cfg["file_roots"][0]
        self.root.update(collection="managed", max_files="auto", max_mb="auto")

    def test_media_is_not_inflated_and_retrieval_streams_the_verified_file(self):
        from scripts.measure_documents import document
        lib = self.lib
        path = lib.folder / "deck.pptx"
        document(path, min(33, file_sources.format_limit("pptx")) * file_sources.MIB)
        with patch.object(file_sources, "_read", side_effect=AssertionError):
            self.assertEqual(lib.sync()["indexed"], 1)
            self.assertTrue(lib.find("Orchid"))
            with patch.object(file_sources.subprocess, "run", side_effect=AssertionError):
                self.assertEqual(lib.sync()["unchanged"], 1)
        self.root.update(max_mb=8)
        self.assertFalse(lib.find("Orchid"))
        self.assertEqual(lib.sync()["files"]["size"], 1)

    def test_oversized_xml_and_media_relationship_do_not_publish_partial_text(self):
        import zipfile
        lib = self.lib
        with zipfile.ZipFile(lib.folder / "unsafe.docx", "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"<w>Orchid" + bytes(13 * file_sources.MIB))
        test_file_sources.package(lib.folder / "unsafe.pptx", {
            "ppt/presentation.xml": '<p xmlns="s" xmlns:r="r"><sldIdLst><sldId r:id="r"/></sldIdLst></p>',
            "ppt/_rels/presentation.xml.rels": '<R><r Id="r" Type="slide" Target="media/image.jpg"/></R>',
            "ppt/media/image.jpg": '<s xmlns="s"><p><t>Orchid</t></p></s>'})
        self.assertEqual(lib.sync()["files"]["unreadable"], 2)
        self.assertFalse(lib.find("Orchid"))

    def test_limits_apply_before_open_and_are_format_specific(self):
        lib = self.lib
        for fmt in file_sources.FORMATS:
            path = lib.folder / ("doc." + fmt)
            expected = file_sources.format_limit(fmt) if fmt in file_sources.FORMAT_MB else 8
            self.assertEqual(file_sources.byte_limit(self.root, path), expected * file_sources.MIB)
            with path.open("wb") as handle:
                handle.truncate(expected * file_sources.MIB + 1)
        with patch.object(file_sources, "_opened", side_effect=AssertionError):
            self.assertEqual(lib.sync()["files"]["size"], len(file_sources.FORMATS))

    def test_timeout_discards_the_document_and_keeps_its_neighbours(self):
        lib = self.lib
        for name in ("a.txt", "b.txt"):
            (lib.folder / name).write_text("Orchid")
        run = file_sources.subprocess.run

        def timeout(command, **kwargs):
            if timeout.first:
                timeout.first = False
                raise file_sources.subprocess.TimeoutExpired(command, 15)
            return run(command, **kwargs)
        timeout.first = True
        with patch.object(file_sources.subprocess, "run", timeout):
            self.assertEqual(lib.sync()["indexed"], 1)
        self.assertEqual(len(lib.find("Orchid")), 1)


class FolderWorkflow(unittest.TestCase):
    def setUp(self):
        import pm
        self.parser = pm.build_parser()
        fixture = test_file_sources.Library()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.folder = fixture.folder
        self.source = "files:Project notes"
        self.cfg = fixture.cfg
        self.db = fixture.db
        self.root = dict(test_file_sources.root(self.folder), name="Project notes",
                         product=None, workstream=None, collection="managed", max_files="auto", max_mb="auto")
        self.cfg.update(file_roots=[self.root])
        self.document = self.folder / "private-canary.txt"
        self.document.write_text("Orchid")

    def command(self, *options):
        from contextlib import redirect_stdout, redirect_stderr
        import io
        import os
        from commands import knowledge as cli
        from tests.test_terminal import _Tty
        args = self.parser.parse_args(["knowledge", *options])
        with patch.dict(os.environ, NO_COLOR="1", COLUMNS="60"), redirect_stdout(_Tty()) as out, \
                redirect_stderr(io.StringIO()):
            data = cli._run(self.db, self.cfg, args)
            from commands import knowledge_status
            knowledge_status.show(self.cfg, args, data)
        text = out.getvalue()
        self.assertNotIn("private-canary", text)
        self.assertNotIn("Orchid", text)
        for line in text.splitlines():
            if not line.strip().startswith("pm "):
                self.assertLessEqual(len(line), 60, line)
        return data["coverage"][self.source], " ".join(text.split())

    def test_resume_and_report_across_cli_and_status(self):
        scope = ["sync", "--folder", "Project notes"]
        result, output = self.command(*scope, "--pages", "1")
        self.assertEqual(result["status"], "partial")
        self.assertIn("Progress saved", output)
        self.assertIn("pm knowledge sync --folder 'Project notes' --continue", output)
        self.assertNotIn("diagnose", output)
        self.assertNotIn("indexed", output)
        result, output = self.command(*scope, "--continue")
        self.assertIn("1 new, 0 updated, 0 unchanged", output)
        self.assertEqual(result["indexed"], 1)
        self.command(*scope, "--pages", "1")
        result, output = self.command("status", "--source", "files", "--details")
        self.assertTrue(result["prior_available"])
        self.assertIn("Search rechecks each match", output)
        self.document.write_text("Updated plan")
        result, output = self.command(*scope, "--continue")
        self.assertIn("0 new, 1 updated, 0 unchanged", output)
        self.assertEqual(result["status"], "complete")

    def test_expired_reference_reused_only_after_verification(self):
        from datetime import datetime, timezone, timedelta
        scope = ["sync", "--folder", "Project notes"]
        self.command(*scope)
        before = self.db.execute("SELECT reference FROM evidence").fetchone()[0]
        with self.db:
            row = knowledge._scan(self.db, self.cfg, self.source)
            old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
            row.update(started=old, watermark=old, finished=old)
            knowledge._save(self.db, self.source, knowledge.boundary(self.cfg, self.source), row)
        result, _ = self.command(*scope, "--pages", "1")
        self.assertFalse(result.get("prior_available"))
        self.assertFalse(knowledge.retrieve(self.db, self.cfg, reference=before)["results"])
        with patch.object(file_sources.subprocess, "run", side_effect=AssertionError):
            result, output = self.command(*scope, "--continue")
        self.assertEqual(result["unchanged"], 1)
        self.assertTrue(knowledge.retrieve(self.db, self.cfg, reference=before)["results"])

    def test_automatic_batches_keep_scheduled_and_explicit_budgets(self):
        from core import library
        with patch.object(library, "BATCH", 1):
            for i in range(22):
                (self.folder / f"part{i}.txt").write_text("Synthetic example")
            result, _ = self.command("sync", "--folder", "Project notes")
            self.assertGreater(result["pages"], 20)
            self.assertEqual(result["indexed"], 23)
            result, _ = self.command("sync", "--folder", "Project notes", "--pages", "1")
            self.assertEqual(result["status"], "partial")
            result = knowledge.refresh(self.db, self.cfg, [self.source], 1, False, True, lambda _: None)
            self.assertEqual(result[self.source]["scanned"], 1)
            self.assertEqual(result[self.source]["status"], "partial")

    def test_failures_keep_their_own_recovery(self):
        scope = ["sync", "--folder", "Project notes"]
        with patch.object(file_sources, "check_space", side_effect=file_sources.StoragePressure):
            result, output = self.command(*scope)
        self.assertEqual(result["cause"], "storage")
        self.assertIn("Check free space", output)
        self.assertNotIn("diagnose", output)
        self.assertIn("--continue", output)
        result, _ = self.command(*scope, "--continue")
        self.assertEqual(result["indexed"], 1)
        with patch.object(file_sources, "_read", side_effect=PermissionError):
            result, output = self.command(*scope)
        self.assertEqual(result["status"], "restricted")
        self.assertFalse(result.get("prior_available"))
        self.assertIn("diagnose --folder", output)
        self.assertFalse(knowledge.retrieve(self.db, self.cfg, "Orchid")["results"])
