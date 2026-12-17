"""Rehearse an isolated pipx install in CI. Run before any editable install."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as tmp:
        home = Path(tmp).resolve()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home),
                   PIPX_HOME=str(home / "pipx"), PIPX_BIN_DIR=str(home / "bin"),
                   PIPX_MAN_DIR=str(home / "man"), PIPX_DEFAULT_PYTHON=sys.executable)
        env.pop("PM_CONFIG", None)
        env["PATH"] = str(home / "bin") + os.pathsep + env["PATH"]

        def run(*args):
            return subprocess.run(args, cwd=home, env=env, check=True, stdout=subprocess.PIPE,
                                  encoding="utf-8", errors="replace", timeout=240).stdout

        if os.name == "nt":
            # Pre-set the disposable application directory on PATH to avoid persistent changes.
            helper = ["pwsh", "-NoProfile", "-File", str(root / "install.ps1"), "-FromPath"]
            assert "pm-tools is ready" in run(*helper)
        else:
            run(sys.executable, "-m", "pipx", "install", str(root))
        app = home / "bin" / ("pm.exe" if os.name == "nt" else "pm")
        assert app.is_file() and shutil.which("pm", path=env["PATH"])
        assert "pm setup --guided" in run(str(app), "help")
        profile = home / ".pm-tools" / "config.yaml"
        assert not profile.exists()
        run(str(app), "init")
        original = profile.read_bytes()
        if os.name == "nt":
            assert "Nothing installed or removed" in run(*helper)
        run(str(app), "update", "--config-only", "--dry-run")
        assert profile.read_bytes() == original
        print("Verified installed command, guided setup discovery, and settings preservation.")


if __name__ == "__main__":
    check()
