"""Install a reviewed local wheel using the selected account's pipx."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import BadZipFile, ZipFile


def check_wheel(path, digest):
    wheel = Path(path).resolve(strict=True)
    match = re.fullmatch(r"pm_tools-([0-9][a-z0-9.]+)-py3-none-any\.whl", wheel.name)
    if not match or not digest or hashlib.sha256(wheel.read_bytes()).hexdigest() != digest.lower():
        sys.exit("Check the pm-tools wheel name and SHA-256 with its supplier. Nothing installed.")
    version = match[1]
    with ZipFile(wheel) as archive:
        required = {f"pm_tools-{version}.dist-info/METADATA", "commands/register-pm-task.ps1",
                    f"pm_tools-{version}.data/data/share/pm-tools/config.yaml", "pm.py"}
        if required.difference(archive.namelist()):
            sys.exit("Incomplete wheel. Ask for a reviewed build.")
        from email.parser import BytesParser
        meta = BytesParser().parsebytes(archive.read(f"pm_tools-{version}.dist-info/METADATA"))
        if meta["Name"] != "pm-tools" or meta["Version"] != version:
            sys.exit("Wheel identity mismatch. Check the supplied version.")
    return wheel, version


def location(pipx, key):
    value = subprocess.check_output([*pipx, "environment", "--value", key], text=True).strip()
    if not value or not Path(value).is_absolute():
        sys.exit("Cannot locate pipx directories. Check pipx environment.")
    return Path(value)


def backend_args(pipx):
    """Choose pip for this invocation only. Existing venv metadata wins in pipx."""
    if os.environ.get("PIPX_DEFAULT_BACKEND", "").strip() not in ("", "pip"):
        sys.exit("Unsupported pipx backend. Use a pip-backed environment. Nothing replaced.")
    options = subprocess.check_output([*pipx, "install", "--help"], text=True)
    if "--backend" in options:
        return ["--backend", "pip"]
    # Before selectable backends, pipx used pip exclusively.
    version = subprocess.check_output([*pipx, "--version"], text=True).strip()
    if re.fullmatch(r"1\.[0-8]\.\d+", version):
        return []
    sys.exit("Cannot verify the pipx backend. Check your pipx version. Nothing replaced.")


def ownership(pipx, expected=None):
    folder = location(pipx, "PIPX_HOME") / "venvs" / "pm-tools"
    bin_dir = location(pipx, "PIPX_BIN_DIR")
    installed = os.path.lexists(folder)
    if expected and (not installed or folder.resolve() != Path(expected).resolve()):
        sys.exit("This interpreter is outside the selected pipx installation. No replacement.")
    package = {}
    if installed:
        if folder.is_symlink():
            sys.exit("Linked environment. Check pipx ownership.")
        metadata = folder / "pipx_metadata.json"
        if metadata.is_symlink() or not metadata.is_file():
            sys.exit("Missing pipx ownership. Ask the installation owner before replacing anything.")
        record = json.loads(metadata.read_text(encoding="utf-8"))
        if record.get("backend", "pip") != "pip":
            sys.exit("Existing pipx backend cannot verify the wheel digest. Keep this environment intact.")
        package = record["main_package"]
        suffix = ".exe" if os.name == "nt" else ""
        if (package["package"] != "pm-tools" or package.get("suffix") or package.get("pinned")
                or set(package["apps"]) != {"pm" + suffix, "pm-tools" + suffix}
                or record.get("injected_packages") or package.get("include_dependencies")
                or set(package.get("pip_args") or []) - {"--force-reinstall"}):
            sys.exit("Customized or ambiguous environment. Review pipx list before replacing it.")
    for name in ("pm", "pm-tools"):
        filename = name + (".exe" if os.name == "nt" else "")
        app = bin_dir / filename
        resolved = shutil.which(name)
        if resolved and Path(resolved).absolute() != app.absolute():
            sys.exit(f"Another {name} is first on PATH. Check command locations. Nothing replaced.")
        if installed:
            target = folder / ("Scripts" if os.name == "nt" else "bin") / filename
            if (not target.is_file() or not app.is_file() or target.is_symlink()
                    or not (app.samefile(target) or os.name == "nt" and not app.is_symlink()
                            and app.read_bytes() == target.read_bytes())):
                sys.exit(f"Cannot confirm ownership of {name}. Check pipx list and PATH.")
        elif os.path.lexists(app):
            sys.exit(f"Existing {name} launcher. Nothing replaced.")
    if installed:
        libraries = [folder / "Lib" / "site-packages"] if os.name == "nt" else list(
            (folder / "lib").glob("python*/site-packages"))
        direct = [p for lib in libraries for p in lib.glob("pm_tools-*.dist-info/direct_url.json")]
        if len(direct) == 1:
            info = json.loads(direct[0].read_text(encoding="utf-8"))
            if (info.get("dir_info") or {}).get("editable"):
                sys.exit("Editable installation. Update the checkout separately.")
            archive = info.get("archive_info") or {}
            package["_digest"] = (archive.get("hashes") or {}).get("sha256") or (
                archive.get("hash") or "").removeprefix("sha256=")
    return bin_dir, package


def install(pipx, wheel, digest, *, replace=False, preview=False, expected=None):
    wheel, version = check_wheel(wheel, digest)
    backend = backend_args(pipx)
    bin_dir, current = ownership(pipx, expected)
    if current:
        origin = str(current["package_or_url"])
        safe = (Path(origin).name if re.fullmatch(r"pm_tools-[0-9a-z.]+-py3-none-any\.whl", Path(origin).name)
                else "legacy source")
        print(f"Installed {current['package_version']} from {safe}")
        if re.fullmatch("[0-9a-f]{64}", current.get("_digest") or ""):
            print("Installed SHA-256 " + current["_digest"])
        if not replace and (current["package_version"] != version or current.get("_digest") != digest.lower()):
            sys.exit("Review the installed version first. Use --replace for upgrade or rollback.")
    print("Installation backend: pip")
    print(f"Target {version} from {wheel.name} (SHA-256 {digest.lower()})", flush=True)
    if preview:
        print("Preview only. Settings and software unchanged.")
        return
    if not current or replace:
        print("Installing in an isolated pipx environment. Existing working data stays in place.", flush=True)
        subprocess.run([*pipx, "install", *backend, *(["--force"] if current else []), str(wheel)], check=True)
    else:
        print("Version already installed. Nothing installed or removed.")
    _, after = ownership(pipx)
    if after.get("package_version") != version or after.get("_digest") != digest.lower():
        sys.exit("Version or installed wheel checksum mismatch. Check pipx list and restore your previous wheel.")
    with ZipFile(wheel) as archive:
        supports_version = "pm_install.py" in archive.namelist()
    for name in ("pm", "pm-tools"):
        app = bin_dir / (name + (".exe" if os.name == "nt" else ""))
        if supports_version:
            reported = subprocess.check_output([str(app), "--version"], text=True)
            if reported.strip() != "pm-tools " + version:
                sys.exit("Incorrect launcher version. Check pipx list.")
        result = subprocess.check_output([str(app), "help", "all"], text=True, encoding="utf-8")
        if "pm doctor" not in result or "pm setup" not in result:
            sys.exit("Cannot verify both commands. Check pipx list.")
    if not all(shutil.which(name) for name in ("pm", "pm-tools")):
        print(f"Add this directory to your user PATH and open a new terminal: {bin_dir}")
    print("pm-tools is ready. Open pm")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel")
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        install([sys.executable, "-m", "pipx"], args.wheel, args.sha256,
                replace=args.replace, preview=args.dry_run)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.CalledProcessError):
        sys.exit("Installation incomplete. Check pipx list and permissions. Keep your settings and previous wheel.")


if __name__ == "__main__":
    main()
