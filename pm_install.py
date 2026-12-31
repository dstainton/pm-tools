"""Install pm-tools from a stable release, development branch or reviewed package."""
import argparse
from contextlib import contextmanager, nullcontext
import io
import tarfile
import tempfile
from urllib import request, parse, error
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import textwrap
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
            if info.get("url", "").removesuffix(".git") == "https://github.com/dstainton/pm-tools":
                package["_commit"] = (info.get("vcs_info") or {}).get("commit_id")
            archive = info.get("archive_info") or {}
            package["_digest"] = (archive.get("hashes") or {}).get("sha256") or (
                archive.get("hash") or "").removeprefix("sha256=")
            origin = Path(str(package["package_or_url"]))
            if (origin.parent.parent == folder.parents[1] / "pm-builds"
                    and re.fullmatch("[a-f0-9]{40}-[a-f0-9]{64}", origin.parent.name)
                    and origin.parent.name[41:] == package["_digest"]):
                package["_commit"] = origin.parent.name[:40]
    return bin_dir, package


def warn_downgrade(installed, target):
    """Installer has only the standard library. Compare supported release forms."""
    def order(version):
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?", version)
        if match:
            return (*map(int, match.groups()[:3]), ("a", "b", "rc", None).index(match[4]), int(match[5] or 0))
    before, after = order(installed), order(target)
    if before and after and before > after:
        print(f"Downgrade from {installed} to {target}. Older software may be unable to read newer settings or data.")
        return True
    return False


def install(pipx, wheel, digest, *, replace=False, preview=False, expected=None, reviewed=None, details=False):
    wheel, version = check_wheel(wheel, digest)
    backend = backend_args(pipx)
    bin_dir, current = ownership(pipx, expected)
    if reviewed is not None and reviewed != current:
        sys.exit("Installation changed during preparation. Review the target again.")
    # Only the in-app GitHub update has already shown the reviewed source.
    # Keep the full package identity for local wheels and standalone installs.
    show_package = details or expected is None or reviewed is None
    if current and show_package:
        origin = str(current["package_or_url"])
        safe = (Path(origin).name if re.fullmatch(r"pm_tools-[0-9a-z.]+-py3-none-any\.whl", Path(origin).name)
                else "legacy source")
        print(f"Installed {current['package_version']} from {safe}")
        if re.fullmatch("[0-9a-f]{64}", current.get("_digest") or ""):
            print("Installed SHA-256 " + current["_digest"])
    if current:
        warn_downgrade(current["package_version"], version)
        if not replace and (current["package_version"] != version or current.get("_digest") != digest.lower()):
            sys.exit("Review the installed version first. Use --replace for upgrade or rollback.")
    if show_package:
        print("Installation backend: pip")
        print(f"Target {version} from {wheel.name} (SHA-256 {digest.lower()})", flush=True)
    if preview:
        print("Preview only. Settings and software unchanged.")
        return
    if not current or replace:
        print("Installing in an isolated pipx environment. Existing working data stays in place."
              if show_package else f"Installing pm-tools {version}…", flush=True)
        with free_launcher(bin_dir, expected):
            subprocess.run([*pipx, "install", *backend, *(["--force"] if current else []), str(wheel)],
                           check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    else:
        print("Version already installed. Nothing installed or removed.")
    _, after = ownership(pipx)
    if after.get("package_version") != version or after.get("_digest") != digest.lower():
        sys.exit("Version or installed wheel checksum mismatch. Check pipx list and restore your previous wheel.")
    with ZipFile(wheel) as archive:
        supports_version = "pm_install.py" in archive.namelist()
    verify_launchers(bin_dir, version, supports_version)
    if not all(shutil.which(name) for name in ("pm", "pm-tools")):
        print(f"Add this directory to your user PATH and open a new terminal: {bin_dir}")
    if expected is None:
        print("pm-tools is ready. Open pm")
    elif reviewed is None:
        print(f"Installed pm-tools {version}. Both commands passed verification.")


def verify_launchers(bin_dir, version, supports_version):
    for name in ("pm", "pm-tools"):
        app = bin_dir / (name + (".exe" if os.name == "nt" else ""))
        if supports_version:
            reported = subprocess.check_output([str(app), "--version"], text=True)
            if reported.strip() != "pm-tools " + version:
                sys.exit("Incorrect launcher version. Check pipx list.")
        result = subprocess.check_output([str(app), "help", "all"], text=True, encoding="utf-8")
        if "pm doctor" not in result or "pm setup" not in result:
            sys.exit("Cannot verify both commands. Check pipx list.")


def targets(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--release", action="store_true", help="Latest stable release")
    group.add_argument("--main", action="store_true", help="Development version on main")
    group.add_argument("--branch", help="Development branch name, including slashes")
    parser.add_argument("--yes", action="store_true", help="Approve the explicit software target without prompting")


@contextmanager
def free_launcher(bin_dir, expected):
    """Windows keeps the running executable locked. Park it and give pipx an identical idle copy."""
    if os.name != "nt" or not expected:
        yield
        return
    active = Path(sys.argv[0]).with_suffix(".exe").resolve()
    if active not in [(bin_dir / name).resolve() for name in ("pm.exe", "pm-tools.exe")]:
        sys.exit("Start the update from the installed pm or pm-tools launcher.")
    with tempfile.NamedTemporaryFile(dir=active.parent, suffix=".old", delete=False) as handle:
        parked = Path(handle.name)
    try:
        active.replace(parked)
    except OSError:
        parked.unlink()
        sys.exit("Windows could not move the busy launcher. Close other sessions or use the installer.")
    try:
        shutil.copy2(parked, active)
        yield
    finally:
        if not active.exists():
            parked.replace(active)
        else:
            # The old image is released when this command returns to its parent.
            subprocess.Popen([sys._base_executable, "-I", "-c",
                              "import os,sys,time\nfor _ in range(120):\n"
                              " try: os.unlink(sys.argv[1]); break\n except OSError: time.sleep(1)",
                              str(parked)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)


REPO = "dstainton/pm-tools"
API = "https://api.github.com/repos/" + REPO
LIMIT = 32 * 1024 * 1024


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    try:
        with request.build_opener(NoRedirect).open(url, timeout=30) as response:
            data = response.read(LIMIT + 1)
    except error.HTTPError as exc:
        if exc.code == 404:
            sys.exit("Release or branch unavailable. Check the name and repository access.")
        sys.exit("GitHub refused the request. Check access or rate limits and retry later.")
    except OSError:
        sys.exit("Cannot reach GitHub. Check your connection or ask IT for a reviewed package.")
    if len(data) > LIMIT:
        sys.exit("Unexpected download size. Nothing installed.")
    return data


def api(path):
    return json.loads(fetch(API + path))


def commit(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{40}", value):
        sys.exit("Cannot verify the repository commit.")
    return value


def branch_name(value):
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}", value) or ".." in value
            or re.fullmatch("[0-9a-fA-F]{40}", value)
            or any(not part or part.startswith(".") or part.endswith((".", ".lock"))
                   for part in value.split("/"))):
        sys.exit("Use a branch name with letters, digits, hyphens, underscores, dots or slashes.")
    return value


def resolve(branch=None):
    if branch is not None:
        data = api("/branches/" + parse.quote(branch_name(branch), safe=""))
        if data["name"] != branch:
            sys.exit("Branch changed. Choose the exact name again.")
        return branch, commit(data["commit"]["sha"])
    release = api("/releases/latest")
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        sys.exit("Cannot verify the latest stable release.")
    ref = api("/git/ref/tags/" + tag)
    if ref["ref"] != "refs/tags/" + tag:
        sys.exit("Unexpected release reference.")
    obj = ref["object"]
    if obj["type"] == "tag":
        annotated = api("/git/tags/" + commit(obj["sha"]))
        if annotated["tag"] != tag:
            sys.exit("Release tag mismatch.")
        obj = annotated["object"]
    if obj["type"] != "commit":
        sys.exit("Release does not identify a commit.")
    return tag, commit(obj["sha"])


def unpack(data, root, sha):
    # Never extract links, devices, absolute paths or Windows streams.
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as archive:
        if archive.pax_headers.get("comment") != sha:
            sys.exit("Repository archive does not match the selected commit.")
        size = 0
        for index, item in enumerate(archive):
            top, *parts = item.name.split("/")
            size += item.size
            if (top != "pm-tools-" + sha or index > 10000 or size > 4 * LIMIT
                    or not (item.isdir() or item.isfile())
                    or any(not p or p.endswith((" ", ".")) or "\\" in p or ":" in p
                           or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", p) for p in parts)):
                sys.exit("Unsafe or unexpected repository archive.")
            target = root.joinpath(*parts)
            if item.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)


def prepare(pipx, sha, version):
    print("Downloading the selected commit and preparing pm-tools…", flush=True)
    data = fetch(f"https://codeload.github.com/{REPO}/tar.gz/{commit(sha)}")
    base = location(pipx, "PIPX_HOME") / "pm-builds"
    base.mkdir(mode=0o700, exist_ok=True)
    if base.is_symlink():
        sys.exit("Use a private installation folder without links.")
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        root = Path(tmp, "source")
        unpack(data, root, sha)
        subprocess.run([sys.executable, "-I", "-m", "pip", "--no-input", "wheel",
                        "--no-deps", "-w", tmp, str(root)], cwd=tmp, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wheel, = Path(tmp).glob("*.whl")
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        _, built = check_wheel(wheel, digest)
        if version and version != built:
            sys.exit("Built version differs from the selected release. Nothing replaced.")
        folder = base / (sha + "-" + digest)
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink():
            sys.exit("Unsafe package folder.")
        return wheel.replace(folder / wheel.name), digest


def choose_branch():
    print("1. Latest release\n2. Main branch\n3. Named branch")
    while True:
        choice = input("Choose 1, 2 or 3. Press [Enter] to cancel. ").strip()
        if choice in ("", "1", "2", "3", "q", "Q"):
            break
        print("Choose one of the three numbers shown.")
    if choice == "1":
        return None
    if choice == "2":
        return "main"
    if choice == "3":
        name = input("Branch name, [?] to list or [Enter] to cancel. ").strip()
        if name == "?":
            names = [row["name"] for row in api("/branches?per_page=100")]
            for i, value in enumerate(names, 1):
                print(i, ascii(value))
            name = input("Number or exact branch name: ").strip()
            if name.isdecimal() and len(name) < 4 and 1 <= int(name) <= len(names):
                name = names[int(name)-1]
        if name:
            return name
    raise SystemExit("Cancelled. Nothing changed.")


def remote(pipx, args, *, expected=None, guard=None):
    explicit = args.release or args.main or args.branch is not None
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()
    if (args.yes and not explicit) or (not interactive and not (args.dry_run or args.yes and explicit)):
        sys.exit("Choose --release, --main or --branch NAME with --yes or --dry-run.")
    backend_args(pipx)
    bin_dir, current = ownership(pipx, expected)
    details = getattr(args, "details", False)
    brief = expected is not None and not details
    width = max(40, min(80, shutil.get_terminal_size().columns))

    def explain(message):
        print(textwrap.fill(message, width=width) if interactive else message)

    print("Update pm-tools" if current else "Install pm-tools")
    if current:
        origin = current.get("_commit") or ("local package" if current.get("_digest") else "unknown source")
        if brief and current.get("_commit"):
            origin = origin[:8]
        print("Installed", current["package_version"], "from", origin)
    branch = "main" if args.main else args.branch
    if expected and not explicit and not args.dry_run:
        branch = choose_branch()
    print("Checking GitHub…", flush=True)
    name, sha = resolve(branch)
    if brief:
        print(f"Selected  {name}\nCommit    {sha}\n")
    else:
        print("Selected", name, "at", sha)
    if branch is not None:
        explain("Development code can change or break. Only install a branch you trust.")
    same = current.get("_commit") == sha
    if same and not getattr(args, "replace", False):
        if not args.dry_run:
            verify_launchers(bin_dir, current["package_version"], bool(expected))
        print("Already current. Software and settings unchanged.")
        return "preview" if args.dry_run else "current"
    if current:
        if not expected and not args.replace and not args.dry_run:
            sys.exit("Already installed. Use pm update or review --replace for this installation.")
        if branch is not None or not warn_downgrade(current["package_version"], name[1:]):
            explain("This may install an older version that cannot read newer settings or data.")
    if brief:
        print()
    explain("pm will build the GitHub code using your configured package index.")
    explain("Your working files will stay in place.")
    if (expected or current) and not args.code_only:
        explain("pm will update your settings file and fill in missing defaults if needed.")
    elif args.code_only:
        print("Your settings will stay unchanged.")
    if args.dry_run:
        print("Preview only. Nothing changed.")
        return "preview"
    question = ("\nInstall this version? [Y] Install  [Enter] Cancel " if brief
                else "Continue? Press [Y] for yes or [Enter] for no. ")
    if not args.yes and input(question).strip().casefold() not in ("y", "yes"):
        raise SystemExit("Cancelled. Nothing changed.")
    with guard if guard is not None else nullcontext():
        wheel, digest = prepare(pipx, sha, name[1:] if branch is None else None)
        options = dict(replace=bool(current), expected=expected, reviewed=current)
        if details:
            options["details"] = True
        install(pipx, wheel, digest, **options)
    if brief:
        print("Software installed. Both pm and pm-tools passed verification.")
    else:
        print("Verified both launchers for", name, sha)
    return "replaced"


FAILURES = (OSError, ValueError, KeyError, TypeError, BadZipFile, tarfile.TarError, subprocess.CalledProcessError)
RECOVERY = ("Installation incomplete. Check Python, pipx list, network and permissions. "
            "Retry the reviewed installer or restore your previous package with --replace.")


def migration_recovery(config):
    """Only suggest a copyable command when the exact profile is safe in both shells."""
    path = os.path.abspath(os.path.expanduser(config if config is not None else "~/.pm-tools/config.yaml"))
    if re.fullmatch(r"[A-Za-z0-9_./ :\\-]+", path):
        advice = f"Retry with pm --config '{path}' update --config-only"
    else:
        advice = f"Retry with --config selecting {ascii(path)} and update --config-only."
    return "Software installed. Check settings and permissions. " + advice


def migration_profile(args):
    if args.config is not None and (not args.config.strip() or args.wheel or args.code_only or not args.replace):
        sys.exit("Choose a non-empty --config path only for a GitHub replacement with settings migration.")
    if args.wheel or not args.replace or args.code_only:
        return None
    pin = args.config if args.config is not None else os.environ.get("PM_CONFIG")
    if pin is None:
        path = Path.home() / ".pm-tools/config.yaml"
        if not os.path.lexists(path):
            return None
    else:
        path = Path(os.path.abspath(os.path.expanduser(pin)))
    if path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK):
        sys.exit("Check the selected settings path before replacement. No other profile was used.")
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    targets(parser)
    parser.add_argument("wheel", nargs="?")
    parser.add_argument("--sha256")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--code-only", action="store_true", help="Leave existing settings untouched")
    parser.add_argument("--config", help="Existing settings to migrate after a GitHub replacement")
    parser.add_argument("--session-only", action="store_true", help="Leave persistent PATH unchanged")
    args = parser.parse_args()
    if args.branch is not None:
        branch_name(args.branch)
    config = migration_profile(args)
    if bool(args.wheel) != bool(args.sha256) or args.wheel and (args.release or args.main or args.branch is not None):
        parser.error("Use a wheel with --sha256 separately from GitHub targets.")
    pipx = [sys.executable, "-m", "pipx"]
    try:
        if args.wheel:
            install(pipx, args.wheel, args.sha256, replace=args.replace, preview=args.dry_run)
        else:
            if not args.main and args.branch is None:
                if args.yes and not args.release:
                    parser.error("Give an explicit target with --yes.")
                args.release = True
            if os.name != "nt" and shutil.which("pipx"):
                pipx = [shutil.which("pipx")]
            elif subprocess.call([*pipx, "--version"], stderr=subprocess.DEVNULL):
                if args.dry_run or not (sys.stdin.isatty() and sys.stdout.isatty()) or args.yes:
                    sys.exit("Ask IT for Python 3.9+ with pip and pipx for this account.")
                if input("Install pipx for this account using pip? Press [Y] for yes or [Enter] for no. ").strip().lower() not in ("y", "yes"):
                    sys.exit("Cancelled.")
                subprocess.run([sys.executable, "-m", "pip", "--no-input", "install", "--quiet", "--user", "pipx"], check=True)
            status = remote(pipx, args)
            if status == "replaced" and config is not None:
                try:
                    app = location(pipx, "PIPX_BIN_DIR") / ("pm.exe" if os.name == "nt" else "pm")
                    code = subprocess.call([str(app), "update", "--config-only", "--config", config])
                except (OSError, subprocess.CalledProcessError):
                    sys.exit(migration_recovery(config))
                if code:
                    sys.exit(migration_recovery(config))
            if not args.dry_run and not args.session_only and not all(shutil.which(n) for n in ("pm", "pm-tools")):
                subprocess.run([*pipx, "ensurepath"], check=True)
                print("Open a new terminal to run pm.")
    except FAILURES:
        sys.exit(RECOVERY)
    except (KeyboardInterrupt, EOFError):
        sys.exit("Stopped. Check pipx list before retrying.")


if __name__ == "__main__":
    main()
