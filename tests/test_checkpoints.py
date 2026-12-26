import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import state
from tests.test_cli_end_to_end import CliTestCase


class CheckpointTests(unittest.TestCase):
    def test_failed_checkpoint_preserves_previous_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            path.write_bytes(b'{"old": true}')
            for target in ("json.dump", "os.fsync", "os.replace"):
                with self.subTest(target=target), patch(target, side_effect=OSError()):
                    with self.assertRaisesRegex(SystemExit, "Previous memory unchanged"):
                        state.save_state(path, {"new": True})
                    self.assertEqual(path.read_bytes(), b'{"old": true}')
                    self.assertEqual(list(path.parent.iterdir()), [path])

    def test_invalid_checkpoint_is_not_a_first_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.json"
            path.write_bytes(b"[]")
            with self.assertRaisesRegex(SystemExit, "Cannot read"):
                state.load_checkpoint(path)


class RequiredOutputTests(CliTestCase):
    def test_unwritable_local_outputs_preserve_checkpoint(self):
        day = dt.date.today()
        for cmd, name, output in [
            ("report", "report_state.json", f"update_sdx_product-management_{day}.md"),
            ("report", "report_state.json", f"update_sdx_product-management_{day}.json"),
            ("changes", "changes.json", f"changes_{day}.md"),
        ]:
            with self.subTest(output=output):
                checkpoint = Path(self.dir, name)
                checkpoint.write_bytes(b'{"other": {}}')
                blocked = Path(self.dir, output)
                blocked.mkdir()
                flags = ["--json"] if output.endswith(".json") else []
                out = self.run_pm(cmd, "-w", "SDX", *flags, expect=1)
                self.assertIn("Previous memory unchanged", out)
                self.assertEqual(checkpoint.read_bytes(), b'{"other": {}}')
                if cmd == "changes":
                    self.assertFalse(list(Path(self.dir).glob("changes.json.*")))
                blocked.rmdir()
