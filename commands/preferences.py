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


def learning(default=True, *, connecting=False):
    from commands import setup
    setup._explain("", "You can see the commands behind your menu choices as pm-tools runs them.",
                   "You do not need to type them. Hiding them does not change what runs.",
                   "You can change this later in settings.")
    return maintenance.choose("Would you like to learn pm-tools commands?",
                              [("Yes, show me the commands", True), ("No, keep them hidden", False)],
                              default=default, finish="choose option 1. [Q] cancels setup" if connecting else None)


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
                            ["Create personal settings for this device. No service will be connected."],
                            decision="Save your command display preference on this device?"):
            return
    else:
        save(path, raw, "learn_commands", args.learning == "on")
    print("Commands will be shown." if args.learning == "on" else "Commands will stay hidden.")


def show(cfg, words, *, sequence=None):
    """Only render portable, repeatable commands. Omit the entire line on sensitive input."""
    if not cfg.get("learn_commands", True) or not credentials.private():
        return
    from core.next_steps import automatic
    from core import terminal
    if sequence != "next":
        print("\nRunning these pm-tools commands for you" if sequence == "start"
              else "\nRunning this pm-tools command for you")
    private_flags = ("--reopen", "--topic=", "--for=", "--save", "--question=", "--document=",
                     "--url=", "--title=", "--context=", "--token", "--api-key", "--worksheet=", "--out=")
    private = any(w.startswith(private_flags) or re.fullmatch("[a-f0-9]{32}", w) for w in words)
    if "--yes" in words or private or (words[0] == "knowledge" and any(
            action in words for action in ("ask", "resume", "forget", "show"))):
        action = words[0]
        if action == "knowledge":
            action += " " + next((w for w in words if w in ("ask", "resume", "forget", "show")), "")
        # Show only the command actually dispatched. Values entered at the
        # prompt stay out of shell history. Do not teach an approval override.
        if "--yes" in words or action not in ("brief", "saved", "knowledge ask"):
            print(f"  {action.strip()} (private arguments withheld)")
            return
        masked = {"--for": "Meeting", "--topic": "Question", "--save": "New name",
                  "--save-private": "New name", "--note": "Note number", "--reopen": "Saved name"}
        parts = ["pm"]
        if cfg.get("_config_path") and not automatic(cfg["_config_path"], words[0]):
            parts.extend(["--config", "(Read-Host 'Settings path')"])
        previous = None
        for index, word in enumerate(words):
            flag, sep, value = word.partition("=")
            if action == "knowledge ask" and index == len(words) - 1:
                parts.append("(Read-Host 'Question')")
            elif previous == "--reopen":
                parts.append("(Read-Host 'Saved name')")
            elif flag in masked and sep:
                parts.append("('" + flag + "=' + (Read-Host '" + masked[flag] + "'))")
            elif (word.startswith(private_flags) and word != "--reopen") or not re.fullmatch(r"[\w./:=+,-]+", word):
                print(f"  {action.strip()} (private arguments withheld)")
                return
            else:
                parts.append(word)
            previous = word
        print("PowerShell equivalent with private prompts. Private values withheld.")
        print("  " + terminal.emphasis(" ".join(parts), terminal.capabilities(), command=True))
        return
    args = ["pm"]
    path = cfg.get("_config_path")
    if path and not automatic(path, words[0]):
        args.extend(["--config", str(path)])
    args.extend(words)
    if any(not re.fullmatch(r"[A-Za-z0-9_./:= +,@\\-]+", w) for w in args):
        print("Running a command. Some details cannot be shown safely.")
        return
    print("PowerShell")
    if paths.depends_on_folder(cfg) or (path and not automatic_local(cfg) and "--config" not in args):
        print("Use the same folder and settings if you try it later.")
    line = " ".join("'" + w + "'" if any(c in w for c in " ,@\\") else w for w in args)
    print("  " + terminal.emphasis(line, terminal.capabilities(), command=True))


def settings(cfg):
    from commands.maintenance import choose
    connected = has_project(cfg)
    from core import working, report_profiles, knowledge_sources
    from commands.tasks import AUDIENCES
    role = working.resolve(cfg)
    def count(key):
        return str(len(cfg.get(key) or []))
    rows = [
        ("Change my working role", "role", working.NAMES[role.effective]),
        ("Show the commands pm-tools runs for me", "learning", "on" if cfg.get("learn_commands", True) else "off"),
        ("Connect Jira or review a Jira space", "setup", ", ".join(knowledge_sources.projects(cfg)) or "no space"),
        ("Check, replace, or remove a sign-in", "signin", "Jira configured" if connected else "no Jira connection"),
        ("Manage Confluence pages and registers", "page", "connected" if cfg.get("confluence") else "not configured"),
        ("Manage folders pm-tools can search", "folder", count("file_roots")),
        ("View or add products", "product", count("products")),
        ("View or add workstreams", "workstream", count("workstreams")),
        ("Set up or turn off local AI", "model",
         "drafting " + ("on" if (cfg.get("model") or {}).get("enabled") else "off") +
         ", embedding search " + ("on" if (cfg.get("knowledge") or {}).get("allow_embeddings") else "off")),
        ("Choose the usual audience for updates", "audience", AUDIENCES[report_profiles.resolve(cfg, None)]),
        ("Review new or changed settings", "review", "version " + str(cfg.get("config_version", "unknown"))),
        ("See where settings and work are stored", "details", "storage locations")]
    while True:
        choice = choose("Manage settings and connections", [(label + " | " + value, key)
                        for label, key, value in rows], continuous=True)
        try:
            return _setting(cfg, choice, connected)
        except maintenance.Back as stop:
            if stop.args != ("back",):
                raise


def _setting(cfg, choice, connected):
    from commands.maintenance import choose, invoke
    if choice == "learning":
        enabled = learning(cfg.get("learn_commands", True))
        if not maintenance.consent("Show commands for this profile?" if enabled else "Hide commands for this profile?"):
            return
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
            ("A Confluence page or folder", "page"), ("A decision or risk register", "register")])
    if choice in ("product", "workstream"):
        for row in cfg.get(choice + "s") or []:
            print(maintenance.cli._safe(f"{row['abbrev']}  {row.get('name', '')}  {row.get('product') or ''}"))
        if not maintenance.consent("Add a " + choice + " to this profile?"):
            return
    return invoke(cfg, "setup", "--change", choice)
