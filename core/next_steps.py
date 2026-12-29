"""Render fixed command fragments with a pinned profile in either supported shell."""
import os
import re

from core import paths


def automatic(path, operation=None):
    """Only omit a pin if the same settings win normal discovery here."""
    pin = os.environ.get("PM_CONFIG")
    if pin is None:
        # Setup and update normally select home even when a project file
        # would win discovery for a read. A replay must keep the same target.
        cwd = operation not in ("setup", "update", "init") and os.path.isfile("config.yaml")
        pin = "config.yaml" if cwd else paths.config_file()
    return bool(pin) and os.path.abspath(os.path.expanduser(pin)) == os.path.abspath(path)


def command(cfg, operation, *, portable=False):
    if operation is None or paths.depends_on_folder(cfg):
        return None
    path = cfg.get("_config_path")
    home = os.path.abspath(os.path.expanduser(paths.config_file()))
    if not path or (automatic(path, operation.partition(" ")[0]) and
                    (os.path.abspath(path) == home or cfg.get("_journey") and not portable)):
        return ("pm " + operation).rstrip()
    path = os.path.abspath(path)
    # Single quotes have the same meaning in PowerShell and POSIX for this subset.
    # Never try to escape shell syntax, terminal controls or embedded quotes.
    if not re.fullmatch(r"[A-Za-z0-9_./ :\\-]+", path):
        return None
    return f"pm --config '{path}' {operation}".rstrip()


def suggest(cfg, purpose, operation):
    if cfg.get("learn_commands") is False:
        return
    example = command(cfg, operation)
    if example:
        if cfg.get("_journey"):
            purpose = "Optional next step. " + purpose
        from core import terminal
        print(purpose + "\n  " + terminal.emphasis(example, terminal.capabilities(), command=True))
    elif paths.depends_on_folder(cfg):
        print(f"{purpose}. Return to the original folder with this profile. "
              "Storage is relative. Check the saved item there before acting.")
    else:
        print(f"{purpose} with the same profile and scope. Use pm help for syntax.")


def scoped(args, operation, *, retry=False, period=False, policy=True):
    """Carry the selected daily scope and read policy into a related read."""
    if retry:
        operation += " --refresh"
    keys = ("product", "workstream") + (("since", "sprint") if period else ())
    for key in keys:
        value = getattr(args, key, None)
        if value is not None:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _:.,/-]*", value):
                return None
            operation += f" --{key} '{value}'"
    if retry or not policy:
        return operation
    for key in ("cached", "refresh"):
        if getattr(args, key, False):
            operation += " --" + key
    return operation


def recovery(cfg, purpose, operation):
    """Keep the recovery instruction when teaching is off or replay is unsafe."""
    from core import terminal
    lines = [purpose]
    example = command(cfg, operation, portable=True)
    if example and cfg.get("learn_commands", True) and not cfg.get("_scheduled"):
        lines.append("  " + terminal.emphasis(example, terminal.capabilities(), command=True))
    elif not example:
        lines.append("Use the original folder, profile, and selection.")
    return lines
