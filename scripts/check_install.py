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

        def run(*args, fail=False, cwd=home):
            result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, stdin=subprocess.DEVNULL,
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
                os.write(master, b"\n")  # Exit the interactive task menu without choosing work.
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
        if windows and not baseline:
            # Control only GitHub resolution and build. Exercise the actual PowerShell
            # wrapper, Python installer, pipx, launchers and session/user PATH.
            shutil.copyfile(ROOT / "install.ps1", home / "install.ps1")
            (home / "pm_install.py").write_text(f"""
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, {str(ROOT)!r})
import pm_install
with patch.object(pm_install, "resolve", side_effect=lambda name: (name or "v0.18.0", "a"*40)), patch.object(
        pm_install, "prepare", return_value=(Path({str(first)!r}), {digest(first)!r})):
    pm_install.main()
""", encoding="utf8")
            for target, name in ((["-Main"], "main"), (["-Release"], "v0.18.0"),
                                 (["-Branch", "feat/product-wide-usability-realignment"],
                                  "feat/product-wide-usability-realignment")):
                preview = run("pwsh", "-NoProfile", "-File", home / "install.ps1", *target, "-Preview")
                assert "Selected " + name + " at " in preview and "Preview only" in preview
                assert not app.exists()
            saved_path = env["PATH"]
            env["PATH"] = saved_path.split(os.pathsep, 1)[1]
            env["PM_CONFIG"] = str(home / "unselected.yaml")
            selected = home / "custom profile.yaml"
            selected.write_text("config_version: 7\nworkstreams: []\njira: {base_url: https://example.invalid, "
                                "project: APP, email: user@example.invalid, api_token: synthetic}\n", encoding="utf8")
            run("pwsh", "-NoProfile", "-Command", """
$ErrorActionPreference = "Stop"
$before = [Environment]::GetEnvironmentVariable("Path", "User")
if ($env:Path.Split(';') -contains $env:PIPX_BIN_DIR) { throw "Expected a fresh PATH" }
foreach ($key in "Branch","Config","Wheel") {
    $options = @{}
    $options[$key] = ""
    try { & ./install.ps1 @options -SessionOnly -Yes -Replace }
    catch [System.Management.Automation.ParameterBindingException] { continue }
    throw "Empty selection accepted"
}
& ./install.ps1 -Main -SessionOnly -Yes -Replace -Config "custom profile.yaml"
if ($before -cne [Environment]::GetEnvironmentVariable("Path", "User")) { throw "User PATH changed" }
foreach ($name in "pm","pm-tools") {
    if ((Get-Command $name).Source -ne (Join-Path $env:PIPX_BIN_DIR "$name.exe")) { throw "Wrong launcher" }
    & $name --version
    if ($LASTEXITCODE) { throw "Session launcher failed" }
}
""")
            assert "output:" in selected.read_text(encoding="utf8")
            assert not Path(env.pop("PM_CONFIG")).exists()
            env["PATH"] = saved_path
        else:
            install(first)
        if not windows:
            text = terminal()
            assert ("usage: pm" if baseline else "What would you like to accomplish?") in text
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
            assert "Capture a thought" in terminal()
            assert "Sample settings" in terminal("overview")
        profile = profile.with_name("selected profile.yaml")
        profile.write_text("""# retained
config_version: 7
jira: {base_url: https://example.invalid, project: APP, email: user@example.invalid, api_token: '${ENV:APP_TOKEN}'}
workstreams:
  - {abbrev: RT, name: Routing, components: [Routing]}
  - {abbrev: EX, name: Export, components: [Export]}
role: partner
custom: 17
""", encoding="utf-8")
        st = profile.parent
        env["PM_CONFIG"] = str(profile)
        if baseline:
            run(app, "note", "--follow-up", "synthetic")
        else:
            # A different automatic profile requires an explicit pin.
            env.pop("PM_CONFIG")
            output = run(app, "--config", profile, "note", "synthetic")
            command, = [line.strip() for line in output.splitlines() if "--follow-up" in line]
            assert command == f"pm --config '{profile}' inbox edit 1 --follow-up", command
            # Execute the reviewed synthetic line in a new shell in another folder.
            shell = ["pwsh", "-NoProfile", "-Command"] if windows else ["sh", "-c"]
            run(*shell, command, cwd=shadow)
            env["PM_CONFIG"] = str(profile)
        interpreter = home / "pipx/venvs/pm-tools" / ("Scripts/python.exe" if windows else "bin/python")

        def installed_check(mode):
            run(interpreter, "-I", "-X", "utf8", ROOT / "scripts/check_retained.py", mode)

        installed_check("seed")
        run(app, "knowledge", "ask", "routing", "--workstream", "RT", "--source", "jira",
            "--project", "APP", "--lexical", "--save", "routing", "--json")

        def usable(stage):
            installed_check("verify")
            for args in ((), ("--config", profile)):
                note = run(app, *args, "inbox", "list", "1")
                assert "synthetic" in note and "Private follow-up" in note, note
            resumed = json.loads(run(app, "knowledge", "resume", "routing", "--json"))
            assert resumed["scope"] == {"workstream": "RT", "project": "APP", "source": "jira"}, resumed
            assert resumed["citations"] and resumed["resumed"]["question"] == "routing"
            # The baseline can preview its old unbound row. Newer readers must
            # retain the bytes and numbers but refuse to treat it as approved evidence.
            if baseline and stage in ("Before replacement", "Rejected backend", "Rollback"):
                assert "APP-1" in run(app, "do", "27", "--dry-run")
            else:
                run(app, "do", "27", "--dry-run", fail=True)
            run(app, "do", "26", "--dry-run", fail=True)
            assert "08:00" in run(app, "schedule")
            print(stage, "retained work usable", flush=True)

        usable("Before replacement")

        def retained():
            return {p.relative_to(st): digest(p) for p in st.rglob("*") if p.is_file() and "locks" not in p.parts}

        old = retained()
        # Reject even an explicitly approved replacement with a non-pip backend.
        metadata = home / "pipx/venvs/pm-tools/pipx_metadata.json"
        protected = [metadata, interpreter, app, bin_dir / ("pm-tools.exe" if windows else "pm-tools")]
        before = [digest(path) for path in protected]
        original_backend = env.get("PIPX_DEFAULT_BACKEND")
        env["PIPX_DEFAULT_BACKEND"] = "uv"
        install(candidate, replace=True, fail=True)
        if original_backend is None:
            env.pop("PIPX_DEFAULT_BACKEND")
        else:
            env["PIPX_DEFAULT_BACKEND"] = original_backend
        assert before == [digest(path) for path in protected] and retained() == old
        usable("Rejected backend")
        assert retained() == old
        if baseline:
            if not windows:
                terminal()
            install(candidate, replace=True)
            usable("Upgrade")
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
            run(app, "update", "--wheel", baseline, "--sha256", digest(baseline), "--code-only")
            usable("Rollback")
            assert retained() == old
            install(candidate, replace=True)
            usable("Second upgrade")
        uninstall()
        assert retained() == old
        install(candidate)
        launches(version)
        assert retained() == old
        usable("Reinstall")
        assert retained() == old
        uninstall()
        print("Lifecycle and retained data verified.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--baseline", type=Path)
    options = parser.parse_args()
    check(*(p.resolve() if p else None for p in (options.wheel, options.baseline)))
