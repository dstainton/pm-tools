"""Profile-local choices and the protected display of actual command arguments."""
import os
from pathlib import Path
import re
from types import SimpleNamespace
import sys

import yaml

from commands import credentials, maintenance
from core import config, migrations, paths, resources


def has_project(cfg):
    """A saved scope is distinct from a successful live connection."""
    from core import knowledge_sources
    return bool(cfg.get("jira") and (knowledge_sources.projects(cfg) or cfg.get("workstreams")))


def profile(explicit):
    """Resolve like the dispatcher. Never create settings to open a menu."""
    import pm
    pin = explicit if explicit is not None else os.environ.get("PM_CONFIG")
    home = Path(paths.config_file()).expanduser()
    path = Path(pm.resolve_config_path(explicit)) if (
        pin is not None or Path("config.yaml").exists() or home.exists()) else home
    raw = path.read_bytes() if path.exists() else None
    if raw is None or migrations.is_starter(raw):
        return {"_config_path": str(path), "_revision": resources.revision(path),
                "_starter": True, "workstreams": []}
    cfg = config.parse_config(raw, path, local=True)
    cfg["_selection"] = ("--config" if explicit is not None else "PM_CONFIG" if pin is not None
                         else "home" if path == home else "working folder")
    return cfg


def automatic_local(cfg):
    path = Path(cfg["_config_path"])
    return path == Path(paths.config_file()).expanduser() or path == Path(migrations.bundled_template_path())


def learning(default=True):
    print("You can watch pm-tools run commands and try them yourself later.")
    return maintenance.choose("Would you like to learn pm-tools commands?",
                              [("Yes, show me the commands", True), ("No, keep them hidden", False)],
                              default=default)


def save(path, raw, key, value):
    from core import config_template
    data = yaml.safe_load(raw)
    text = raw.decode().replace("\r\n", "\n")
    literal = {True: "true", False: "false"}.get(value, value)
    updated = (config_template.set_value(text, (key,), value) if key in data else
               text.rstrip() + "\n" + key + ": " + literal + "\n")
    if not updated or yaml.safe_load(updated) != dict(data, **{key: value}):
        sys.exit("Cannot change this preference safely. Your settings are unchanged.")
    config.parse_config(updated.encode(), path, local=True)
    import hashlib
    resources.save_settings(path, updated, text, expected=hashlib.sha256(raw).hexdigest())


def run(cfg, args):
    from commands import guided
    if not credentials.private() and not args.yes:
        sys.exit("To change preferences without a terminal, confirm with --yes.")
    path = Path(cfg["_config_path"])
    raw = guided._read(path)
    resources.check(path, cfg["_revision"])
    if cfg.get("_starter"):
        if path.resolve() == Path(migrations.bundled_template_path()).resolve():
            sys.exit("Leave the installation folder and try again from your home folder.")
        text = f"config_version: {migrations.template_version()}\nlocal_only: true\nworkstreams: []\n"
        if not guided._save(path, raw, text + "learn_commands: " +
                            ("true" if args.learning == "on" else "false") + "\n",
                            args if raw else SimpleNamespace(yes=True),
                            ["Create personal settings for this device. No service will be connected."]):
            return
    else:
        save(path, raw, "learn_commands", args.learning == "on")
    print("Commands will be shown." if args.learning == "on" else "Commands will stay hidden.")


def show(cfg, words):
    """Only render portable, repeatable commands. Omit the entire line on sensitive input."""
    if not cfg.get("learn_commands", True) or not credentials.private():
        return
    from core.next_steps import automatic
    private_flags = ("--reopen", "--topic=", "--for=", "--save", "--question=", "--document=",
                     "--url=", "--title=", "--context=", "--token", "--api-key", "--worksheet=", "--out=")
    private = any(w.startswith(private_flags) or re.fullmatch("[a-f0-9]{32}", w) for w in words)
    if "--yes" in words or private or (words[0] == "knowledge" and any(
            action in words for action in ("ask", "resume", "forget", "show"))):
        action = words[0]
        if action == "knowledge":
            action += " " + next((w for w in words if w in ("ask", "resume", "forget", "show")), "")
        print(f"Running {action.strip()} for you. Private details or approval withheld. This is not a complete command.")
        return
    args = ["pm"]
    path = cfg.get("_config_path")
    if path and not automatic(path, words[0]):
        args.extend(["--config", str(path)])
    args.extend(words)
    if any(not re.fullmatch(r"[A-Za-z0-9_./:= +,@\\-]+", w) for w in args):
        print("Running a command. Some details cannot be shown safely.")
        return
    print("\nRunning this for you. No typing needed.")
    if paths.depends_on_folder(cfg) or (path and not automatic_local(cfg) and "--config" not in args):
        print("Use the same folder and settings if you try it later.")
    print("  " + " ".join("'" + w + "'" if any(c in w for c in " ,@\\") else w for w in args))


def settings(cfg):
    from commands.maintenance import choose, invoke
    connected = has_project(cfg)
    rows = [("Choose my working role", "role"), ("Show or hide commands", "learning"),
            ("Connect Jira or change project settings", "setup"),
            ("Manage sign-ins and move passwords out of settings", "signin"),
            ("Connect Confluence or a register", "page"), ("Manage approved folders", "folder"),
            ("Add a product", "product"), ("Add a workstream", "workstream"),
            ("Choose local AI", "model"), ("Set the usual report audience", "audience"),
            ("Review other settings", "review"), ("Check settings and storage locations", "details")]
    choice = choose("What would you like to change?", rows)
    if choice == "learning":
        enabled = learning(cfg.get("learn_commands", True))
        return invoke(cfg, "preferences", "--learning", "on" if enabled else "off")
    if choice == "details":
        return invoke(cfg, "maintenance", "settings")
    if choice == "role":
        return invoke(cfg, "role")
    if choice == "setup":
        return invoke(cfg, "setup", "--guided")
    if not connected:
        print("Connect your project to continue. You can cancel without saving.")
        invoke(cfg, "setup", "--guided", "--connect-only")
        cfg = profile(cfg["_config_path"] if cfg["_revision"] else None)
        if not has_project(cfg):
            return
    if choice == "signin":
        return invoke(cfg, "signin")
    if choice == "review":
        return invoke(cfg, "setup", "--review")
    if choice == "page":
        choice = choose("What would you like to connect?", [
            ("A Confluence page", "page"), ("A decision or risk register", "register")])
    return invoke(cfg, "setup", "--change", "role" if choice == "audience" else choice)
