"""`pm update` — upgrade the installed code, then the config.

The code upgrade depends on how pm-tools was installed. The config upgrade
never replaces `~/.pm-tools/config.yaml`. It walks migrations until
`config_version` matches the installed template, then adds every setting
the template has and the file lacks, with the template's comment. It writes
only when that result still validates. Summarize the result, with individual
changes available using --details. `pm setup --review` steps through settings
that need a decision.

A verified pipx replacement changes files while this process still
has the old migrations loaded. After that install succeeds, this command
starts `pm update --config-only` so the new code applies the new steps.

  pm update --release
  pm update --main
  pm update --branch NAME
  pm update --wheel FILE --sha256 DIGEST --code-only
  pm update --config-only
  pm update --dry-run

This command does not load config first. A file that is one version behind
may not pass validation until the migration has run.

A block that needs the user's own details, such as SharePoint's tenant id,
is listed and not inserted. Optional keys the template only shows in a
comment (a shared Confluence space, registers, role) are not inserted
either; `pm setup --section confluence` can write the space.
"""

from contextlib import nullcontext
from functools import wraps
from core import resources, next_steps
from core.diagnostics import explain
import os
import re
import shutil
import subprocess
import sys

import yaml

from core import config as config_core
from core import config_template, terminal
from core.migrations import (MigrationError, apply_migrations,
                             bundled_template_path, read_version,
                             template_version)
from core.paths import config_file


def user_config_path(explicit=None):
    """The config `pm update` may edit. Never the bundled template."""
    if explicit:
        path = explicit
    elif os.environ.get("PM_CONFIG"):
        path = os.environ["PM_CONFIG"]
    else:
        path = config_file()
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(path):
        sys.exit(f"No config at {path}.\n"
                 "Create one with:  pm init")
    template = os.path.abspath(bundled_template_path())
    package_root = os.path.dirname(template)
    if os.path.islink(path) or _is_inside(os.path.realpath(path), os.path.realpath(package_root)):
        sys.exit(f"Refusing to edit {path}.\n"
                 "That file is part of the pm-tools install. "
                 f"Your config lives at {config_file()}.")
    return path


def _is_inside(path, folder):
    path = os.path.abspath(path)
    folder = os.path.abspath(folder)
    return path == folder or path.startswith(folder + os.sep)


def upgrade_code(dry_run=False, wheel=None, digest=None, args=None):
    from importlib.metadata import distribution
    from pathlib import Path
    import json
    import pm_install

    from importlib.metadata import PackageNotFoundError
    try:
        dist = distribution("pm-tools")
    except PackageNotFoundError:
        print("Source checkout. Use the contributor instructions for software changes.")
        return "stop"
    direct = json.loads(dist.read_text("direct_url.json") or "{}")
    if (direct.get("dir_info") or {}).get("editable"):
        print("Editable checkout. Update the checkout separately.")
        return "stop"
    pipx = shutil.which("pipx")
    owner = [pipx] if pipx else [sys._base_executable, "-m", "pipx"]
    if not Path(sys.prefix, "pipx_metadata.json").is_file():
        print("Cannot verify pipx ownership. Check pipx list. Use --config-only for settings.")
        return "stop"
    try:
        guard = nullcontext() if dry_run else resources.guard(sys.executable, "installation")
        if not wheel:
            return pm_install.remote(owner, args, expected=sys.prefix, guard=guard)
        with guard:
            pm_install.install(owner, wheel, digest, replace=True, preview=dry_run, expected=sys.prefix)
    except pm_install.FAILURES:
        print(pm_install.RECOVERY)
        return "stop"
    except (EOFError, KeyboardInterrupt):
        sys.exit("Stopped. Check pipx list before retrying.")
    return "preview" if dry_run else "replaced"


def config_only_command(args):
    """How to start the config step once the new code is on disk."""
    program = sys.argv[0] or "pm"
    if not os.path.isabs(program):
        program = shutil.which(program) or program
    command = [program, "update", "--config-only"]
    config = getattr(args, "config", None)
    if config is not None:
        command.extend(["--config", config])
    return command


def continue_with_new_code(args):
    """Migrate with the code that just got installed, not this process."""
    from pm_install import migration_recovery
    command = config_only_command(args)
    print("Checking your saved settings…", flush=True)

    try:
        # A rollback can install a version whose parser predates --details.
        # Pass this display preference to the child without changing its CLI.
        env = dict(os.environ, _PM_UPDATE_DETAILS="1") if getattr(args, "details", False) else None
        completed = subprocess.run(command, check=False, env=env)
    except OSError:
        sys.exit(migration_recovery(getattr(args, "config", None)))
    if completed.returncode:
        print(migration_recovery(getattr(args, "config", None)), file=sys.stderr)
    sys.exit(completed.returncode)


def _safe_settings(operation):
    """Parser and migration exceptions can contain complete source lines."""
    @wraps(operation)
    def checked(*args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except (yaml.YAMLError, MigrationError, UnicodeError, OSError, ValueError,
                KeyError, TypeError, RecursionError):
            sys.exit("Cannot read or migrate these settings. Check YAML, permissions and version.")
    return checked


def bring_up_to_date(text, template_text, migrations, target):
    """Migrate, then add every setting the template has and `text` lacks.

    Returns (text, fill) where fill is (added, needs_details, by_hand).
    """
    original = text
    if read_version(text) < target:
        text = apply_migrations(text, migrations, target)
    text, _added, needs, by_hand = config_template.fill_missing(text, template_text)
    added = config_template.newly_present(original, text, template_text)
    return text, (added, needs, by_hand)


def review_report(text, template_text, record, fill=((), (), ())):
    """What the user should hear about, given a file after the update."""
    added, needs, by_hand = fill
    report = config_template.compare(text, template_text, record)
    report.new = [p for p in report.new
                  if not any(p[:len(n)] == tuple(n) for n in needs)]
    report.added = list(added)
    report.needs_details = [p for p in needs
                            if config_template.unseen(p, template_text, record)]
    report.by_hand = list(by_hand)
    return report


@_safe_settings
def upgrade_config(path, dry_run=False, migrations=None, target=None,
                   template_path=None, args=None):
    """Migrate `path` and fill in missing settings. True when the file changes."""
    from core.migrations import MIGRATIONS
    if migrations is None:
        migrations = MIGRATIONS
    template_path = template_path or bundled_template_path()
    if target is None:
        target = template_version(template_path)
    with open(template_path, "r", encoding="utf-8") as fh:
        template_text = fh.read()
    with resources.guard(path):
        resources.editable(path)
        with open(path, "r", encoding="utf-8") as fh:
            original = fh.read()
        version = read_version(original)
        record = config_template.read_record(path)
        first_record = record is None
        if first_record:
            record = config_template.assumed_record(original, template_text)
        try:
            updated, fill = bring_up_to_date(original, template_text, migrations, target)
        except MigrationError as err:
            sys.exit(f"Could not upgrade {path}: {explain(err)}\n"
                     "The file was not changed.")
        changed = updated != original
        report = review_report(updated, template_text, record, fill)

        if dry_run:
            if changed:
                print(f"Would update {path}:")
                if version != target:
                    print(f"Settings version {version} to {target}.")
                for label, items in (("Would add", report.added),
                                     ("Needs details", report.needs_details),
                                     ("Review by hand", report.by_hand),
                                     ("Changed defaults", [item["path"] for item in report.changed])):
                    if items:
                        print(label + ": " + ", ".join(map(config_template.dotted, items)))
                next_steps.suggest({"_config_path": path, "learn_commands": config_template.load(original).get("learn_commands", True)},
                                   "Values and comments hidden. Review after updating",
                                   "setup --review")
            else:
                print(f"Would not change {path}.")
            return False

        if changed:
            if not _valid(updated):
                return False
            _atomic_write(path, updated)
        if first_record:
            config_template.write_record(path, record)
    _tell(report, template_text, updated, path, args, version, target, changed)
    return changed


def _line(message):
    print(terminal.display("  " + terminal.safe_text(message), terminal.capabilities().width))


def _guide(cfg, purpose, action):
    for line in next_steps.recovery(cfg, purpose, action):
        print(terminal.display("  " + line, terminal.capabilities().width))


def _tell(report, template_text, text, path, args, version, target, changed):
    # Direct callers of upgrade_config historically receive the full report.
    details = (args is None or getattr(args, "details", False)
               or os.environ.get("_PM_UPDATE_DETAILS") == "1")
    settings = config_template.load(text)
    print("\nSETTINGS UPDATED" if changed else "\nSETTINGS UNCHANGED")
    _line(path)
    if version < target:
        _line(f"Updated the settings format from version {version} to {target}.")
    elif details:
        _line(f"Settings format version {version}.")
    if report.added and not details:
        count = len(report.added)
        _line("Filled in one missing default." if count == 1 else
              f"Added defaults for {count} missing settings and groups.")
    if report.added and version == target:
        _line("Kept your existing values.")
    if not changed:
        _line("Your file is current and has every setting this version ships."
              if details and report.empty() else "Your settings format is current.")
    _line("The update left your inbox notes untouched.")
    if settings.get("products") or settings.get("workstreams"):
        products = len(settings.get("products") or [])
        streams = len(settings.get("workstreams") or [])
        _line(f"This profile has {products} product{'s' if products != 1 else ''} and "
              f"{streams} workstream{'s' if streams != 1 else ''}.")
    if details:
        body = config_template.summary(report, template_text, settings)
        if body.strip():
            print("\nSETTING DETAILS")
            terminal.show(body, args)
    else:
        if report.by_hand:
            _line("Could not add these settings automatically. Compare them with the template.")
            for key in report.by_hand:
                _line("  " + config_template.dotted(key))
        if report.needs_details:
            _line("Skipped optional settings that need your own information.")
        if report.changed:
            _line("Some defaults changed. Your file kept its existing values.")
        if report.renamed:
            _line("Some older setting names still work but have new names.")
        if report.unknown:
            count = len(report.unknown)
            _line(f"This version ignores {count} saved setting{'s' if count != 1 else ''}.")
        if report.added and settings.get("learn_commands", True):
            _line("Use --details during an update to see each change.")
    if config_template.pending(report):
        print("\nSETTINGS TO REVIEW")
        _guide(dict(settings, _config_path=path), "Review each setting and choose what to keep.", "setup --review")


def _valid(text):
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as err:
        sys.exit(f"Refusing to write: the upgrade is not valid YAML ({explain(err)}).\n"
                 "The file was not changed.")
    if not isinstance(data, dict):
        sys.exit("Refusing to write: the upgrade is not a config mapping.\n"
                 "The file was not changed.")
    try:
        config_core.validate(data)
    except SystemExit:
        sys.exit("Refusing to write invalid settings. The file was not changed.")
    return True


def _atomic_write(path, text):
    folder = os.path.dirname(path) or "."
    with resources.replacement(path) as fh:
        fh.write(text)


@_safe_settings
def preflight(path):
    """Older settings may only validate after their documented migrations."""
    from core.migrations import MIGRATIONS
    with open(path, encoding="utf-8") as fh:
        original = fh.read()
    with open(bundled_template_path(), encoding="utf-8") as fh:
        updated, _ = bring_up_to_date(original, fh.read(), MIGRATIONS, template_version(bundled_template_path()))
    _valid(updated)


def _next_step(cfg):
    """Separate an optional first scan from problems with existing sources."""
    from core import health, knowledge_sources

    site = (cfg.get("jira") or {}).get("base_url")
    streams = len(cfg.get("workstreams") or [])
    configured = (site and not config_template.has_placeholder(site)
                  and any(not config_template.has_placeholder(p) for p in knowledge_sources.projects(cfg)))
    uncollected = set()
    deferred = False
    try:
        coverage = health.inspect(cfg)
        checks = []
        for item in health.concerns(cfg, coverage):
            source = coverage.get(item.source, {})
            if (item.kind == "verification" and not item.until and not source.get("cause")
                    and source.get("status") == "not collected"):
                uncollected.add(item.source)
            else:
                checks.append(item)
        warning = health.describe(checks)
        deferred = bool(checks and checks[0].until)
    except Exception:
        warning = "Could not check local search or schedules. Check them before relying on them."

    ai_off = not ((cfg.get("model") or {}).get("endpoint")
                  or (cfg.get("knowledge") or {}).get("allow_embeddings"))
    search_optional = uncollected and not warning
    if ai_off or search_optional:
        print("\nOPTIONAL FEATURES")
        if ai_off:
            _line("Local AI is off. You can use reports without it.")
        if search_optional:
            if "jira" in uncollected and configured:
                _line("Local search is optional. Reports can read Jira directly.")
            else:
                _line("You can set up local search later.")
    if warning:
        print("\nLOCAL CHECKS")
        _line(warning)
    print("\nNEXT STEP")
    if warning and not deferred:
        purpose, action = "Open guided Doctor to review these checks.", "doctor --guided"
    elif not configured:
        purpose, action = "Connect your Jira project in guided setup.", "setup --guided"
    elif not streams:
        purpose, action = "In guided setup, choose Add a workstream for Today.", "setup --guided"
    else:
        purpose, action = "Open the task menu when you are ready.", ""
    _guide(cfg, purpose, action)


def run(args):
    code_only = getattr(args, "code_only", False)
    config_only = getattr(args, "config_only", False)
    dry_run = getattr(args, "dry_run", False)
    if code_only and config_only:
        sys.exit("Choose one of --code-only or --config-only.")

    wheel = getattr(args, "wheel", None)
    digest = getattr(args, "sha256", None)
    remote = getattr(args, "release", False) or getattr(args, "main", False) or getattr(args, "branch", None) is not None
    if remote and (config_only or wheel):
        sys.exit("Choose a GitHub target separately from --config-only or a local wheel.")
    if bool(wheel) != bool(digest) or config_only and wheel:
        sys.exit("Use --wheel and --sha256 together for a software update.")
    if not config_only:
        outcome = upgrade_code(dry_run=dry_run, wheel=wheel, digest=digest, args=args)
        if outcome == "stop":
            sys.exit(1)
        if code_only or outcome in ("preview", "current"):
            if not code_only and wheel:
                print("After replacement the new code will apply settings. Use --code-only to separate review.")
            return
        if outcome == "replaced":
            if not (getattr(args, "config", None) or "PM_CONFIG" in os.environ or
                    os.path.exists(os.path.expanduser(config_file()))):
                print("No saved settings found. Open pm to start setup.")
                return
            continue_with_new_code(args)
    if code_only:
        return

    path = user_config_path(getattr(args, "config", None))
    upgrade_config(path, dry_run=dry_run, args=args)
    if not dry_run and os.path.isfile(path):
        _next_step(config_core.load_config(path, services=config_core.STATUS))
