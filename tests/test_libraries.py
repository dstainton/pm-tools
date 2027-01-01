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
