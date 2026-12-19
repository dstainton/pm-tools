"""The provenance decision must precede any pipx mutation."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pm_install


class BackendTests(unittest.TestCase):
    def test_reject_incompatible_before_preview_or_replacement(self):
        with patch.dict(os.environ, PIPX_DEFAULT_BACKEND="uv"), \
                patch("pm_install.check_wheel", return_value=(Path("local.whl"), "1")), \
                patch("pm_install.ownership", return_value=(Path("."), {})), \
                patch("subprocess.run") as run:
            for preview in (True, False):
                with self.assertRaisesRegex(SystemExit, "backend"):
                    pm_install.install(["pipx"], "local.whl", "a"*64, replace=True, preview=preview)
            run.assert_not_called()

    def test_pip_selection_and_unknown_capability(self):
        with patch.dict(os.environ, PIPX_DEFAULT_BACKEND="pip"), patch("subprocess.check_output") as command:
            command.return_value = "--backend {pip,uv}"
            self.assertEqual(pm_install.backend_args(["pipx"]), ["--backend", "pip"])
            command.side_effect = ["no switch", "1.8.0", "no switch", "2.0.0"]
            self.assertEqual(pm_install.backend_args(["pipx"]), [])
            with self.assertRaises(SystemExit):
                pm_install.backend_args(["pipx"])

    def test_recorded_uv_environment_is_never_forced(self):
        with tempfile.TemporaryDirectory() as tmp, patch("pm_install.location", return_value=Path(tmp)):
            folder = Path(tmp, "venvs", "pm-tools")
            folder.mkdir(parents=True)
            data = json.dumps(dict(backend="uv", main_package={}))
            metadata = folder / "pipx_metadata.json"
            metadata.write_text(data)
            with self.assertRaisesRegex(SystemExit, "backend"):
                pm_install.ownership(["pipx"])
            self.assertEqual(metadata.read_text(), data)
