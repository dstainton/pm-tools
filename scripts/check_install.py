"""Run the wheel lifecycle outside the checkout using a disposable pipx home."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(candidate=None, baseline=None):
    with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as tmp:
        home = Path(tmp).resolve()
        bin_dir = home / "bin"
        bin_dir.mkdir()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home),
                   PIPX_HOME=str(home / "pipx"), PIPX_BIN_DIR=str(bin_dir),
                   PIPX_MAN_DIR=str(home / "man"), PIPX_DEFAULT_PYTHON=sys.executable,
                   APP_TOKEN="synthetic", PYTHONUTF8="1")
        for key in ("PM_CONFIG", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(key, None)
        env["PATH"] = os.pathsep.join([str(bin_dir)] + [
            p for p in env["PATH"].split(os.pathsep) if not shutil.which("pm", path=p)])

        def run(*args, fail=False):
            result = subprocess.run(args, cwd=home, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                                    encoding="utf-8", errors="replace", timeout=300)
            if bool(result.returncode) != fail:
                raise AssertionError(f"{args[0]} exit {result.returncode}: {result.stdout} {result.stderr}")
            return result.stdout

        if not candidate:
            run(sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", tmp, str(ROOT))
            candidate, = home.glob("pm_tools-*.whl")
        version = candidate.name.split("-")[1]
        print(candidate.name, digest(candidate), sys.platform, flush=True)
        windows = os.name == "nt"
        app = bin_dir / ("pm.exe" if windows else "pm")

        def install(path, replace=False, fail=False):
            if windows:
                args = ["pwsh", "-NoProfile", "-File", ROOT / "install.ps1",
                        "-Wheel", path, "-Sha256", digest(path)] + (["-Replace"] if replace else [])
            else:
                args = [sys.executable, ROOT / "pm_install.py", path, "--sha256", digest(path)]
                if replace:
                    args.append("--replace")
            return run(*args, fail=fail)

        def uninstall():
            run(sys.executable, "-m", "pipx", "uninstall", "pm-tools")
            assert not os.path.lexists(app)

        def launches(expected):
            for name in ("pm", "pm-tools"):
                if windows:
                    output = run("pwsh", "-NoProfile", "-Command", f"(Get-Command {name}).Source; {name} --version")
                else:
                    output = run("sh", "-c", f"command -v {name} && {name} --version")
                assert str(bin_dir) in output and "pm-tools " + expected in output, output
                executable = bin_dir / (name + (".exe" if windows else ""))
                assert "pm setup --guided" in run(executable, "help")
                assert "number (required)" in run(executable, "do", "-h")
            venv = home / "pipx" / "venvs" / "pm-tools"
            assert (venv / "share" / "pm-tools" / "config.yaml").is_file()
            assert list(venv.rglob("register-pm-task.ps1"))

        def terminal(*args):
            import pty
            import select
            master, slave = pty.openpty()
            try:
                started = time.monotonic()
                proc = subprocess.Popen([app, *args], cwd=home, env=env, stdin=slave, stdout=slave, stderr=slave)
                output = bytearray()
                try:
                    # Drain while running. The baseline help can fill a macOS
                    # terminal buffer and block the child before it exits.
                    while proc.poll() is None:
                        if time.monotonic() - started >= 12:
                            raise subprocess.TimeoutExpired(proc.args, 12)
                        if select.select([master], [], [], 0.05)[0]:
                            output.extend(os.read(master, 32768))
                    while select.select([master], [], [], 0)[0]:
                        output.extend(os.read(master, 32768))
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                text = output.decode()
                code = proc.returncode
                assert code == 0, text
                print(f"{args} {time.monotonic()-started:.3f}s {len(text.splitlines())} lines", flush=True)
                return text
            finally:
                os.close(master)
                os.close(slave)

        # A foreign executable, including one in the desired pipx bin, must survive.
        app.write_bytes(b"foreign launcher")
        install(candidate, fail=True)
        assert app.read_bytes() == b"foreign launcher"
        app.rename(home / "foreign")
        first = baseline or candidate
        install(first)
        if not windows:
            text = terminal()
            assert ("usage: pm" if baseline else "No project connected") in text
        shadow = home / "shadow"
        shadow.mkdir()
        other = shadow / app.name
        other.write_bytes(b"unrelated")
        other.chmod(0o700)
        saved_path = env["PATH"]
        env["PATH"] = str(shadow) + os.pathsep + saved_path
        install(first, fail=True)
        env["PATH"] = saved_path
        assert other.read_bytes() == b"unrelated"
        assert "Nothing installed or removed" in install(first)
        if windows:
            assert "Nothing installed or removed" in run(
                "powershell", "-NoProfile", "-File", ROOT / "install.ps1",
                "-Wheel", first, "-Sha256", digest(first))
        profile = home / ".pm-tools" / "config.yaml"
        assert not profile.exists()
        run(app, "init")
        if not windows and not baseline:
            assert "Sample settings" in terminal()
        profile.write_text("""# retained
config_version: 7
jira: {base_url: https://example.invalid, project: APP, email: user@example.invalid, api_token: '${ENV:APP_TOKEN}'}
workstreams:
  - {abbrev: RT, name: Routing, components: [Routing]}
role: partner
custom: 17
""", encoding="utf-8")
        st = profile.parent
        env["PM_CONFIG"] = str(profile)
        run(app, "note", "--follow-up", "synthetic")
        (st / "private").mkdir(exist_ok=True)
        for name, value in {
            "today.json": {"actions": [{"n": 27}]},
            "changes.json": {"_through": "2026-01-01"},
            "private/saved-routing.json": {"kind": "question", "question": "routing"},
            "report_state.json": {"RT": {"last": "2026-01-01"}},
            "schedule.json": {"jobs": [{"name": "today", "kind": "weekday", "time": "08:00",
                                         "command": "today", "days": ["Mon"]}]},
        }.items():
            (st / name).write_text(json.dumps(value))
        run(app, "knowledge", "status", "--json")

        def retained():
            return {p.relative_to(st): digest(p) for p in st.rglob("*") if p.is_file() and "locks" not in p.parts}

        old = retained()
        if baseline:
            if not windows:
                terminal()
            install(candidate, replace=True)
        launches(version)
        assert retained() == old
        if not windows:
            terminal()
            for view in ("mixed", "pm", "developer", "scrum-master", "analyst", "service-designer"):
                print(terminal("--perspective", view))
        assert retained() == old
        assert "synthetic" in run(app, "--config", profile, "inbox", "list", "1")
        assert "08:00" in run(app, "schedule")
        assert "Target " + version in run(app, "update", "--wheel", candidate, "--sha256", digest(candidate),
                                          "--code-only", "--dry-run")
        run(app, "update", "--config-only", "--dry-run")
        run(app, "update", "--wheel", candidate, "--sha256", "0"*64, "--code-only", fail=True)
        assert retained() == old
        # Reproduce an interruption after the old launcher was moved out of place.
        parked = app.with_name("parked")
        app.rename(parked)
        install(candidate, replace=True, fail=True)
        parked.rename(app)
        launches(version)
        if baseline:
            if windows:
                install(baseline, replace=True)
            else:
                run(app, "update", "--wheel", baseline, "--sha256", digest(baseline), "--code-only")
            assert "synthetic" in run(app, "inbox")
            install(candidate, replace=True)
        uninstall()
        assert retained() == old
        install(candidate)
        launches(version)
        assert retained() == old
        assert "synthetic" in run(app, "inbox")
        uninstall()
        print("Lifecycle and retained data verified.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--baseline", type=Path)
    options = parser.parse_args()
    check(*(p.resolve() if p else None for p in (options.wheel, options.baseline)))
