"""Private synthetic libraries. Never use a person's documents or an active provider."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import file_sources, knowledge
from tests import test_file_sources


class Resources(unittest.TestCase):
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
