"""Manage one profile's usual role and optional inclusive date interval."""
import datetime as dt
from pathlib import Path
import sys
from types import SimpleNamespace

from commands import credentials, home, maintenance, preferences, setup
from core import resources, working
from core.working import NAMES


def _dates(today, role):
    def read(label, default, earliest):
        while True:
            answer = setup._ask(label + "\nType another date as YYYY-MM-DD. [B] goes back. [Q] cancels. ")
            if answer.casefold() == "b":
                raise maintenance.Back("back")
            if answer.casefold() == "q":
                raise maintenance.Back
            if not answer:
                return default
            try:
                value = working.date(answer)
                if earliest is None or value >= earliest:
                    return value
                print(f"Choose {earliest} or later.")
            except ValueError:
                print("Enter a calendar date such as 2027-01-15.")
    while True:
        start = read(f"When will you start as {role}? Press [Enter] for today, {today}.", today, None)
        try:
            return start, read("What is your last day in this role? Press [Enter] for no end date.", None, max(today, start))
        except maintenance.Back as stop:
            if stop.args != ("back",):
                raise


def run(path, args):
    name = working.normalize(" ".join(args.name))
    dated = args.starts is not None or args.ends is not None
    if (dated and (args.once or args.usual)) or (name == "back" and (dated or args.once or args.usual)):
        sys.exit("Choose one role change at a time.")
    if name and name not in NAMES and name != "back":
        sys.exit("Unknown working role. Choose " + ", ".join(NAMES.values()) + ".")
    path = Path(path)
    cfg = preferences.profile(str(path) if path.exists() else None)
    raw = path.read_bytes() if path.exists() else None
    resources.check(path, cfg["_revision"])
    guided = not name or (name != "back" and not (args.once or args.usual or dated))
    today = dt.date.today()
    current = working.resolve(cfg, today=today)
    interactive = credentials.private() and not args.yes
    if guided:
        print("Effective role: " + NAMES[current.effective] + ".")
        print(current.reminder(cfg) if current.cover else "Your usual role is " + NAMES[current.usual] + ".")
    requested = name
    while True:
        name = requested
        if not name:
            if not interactive:
                sys.exit("Open pm role in a terminal or supply a role and how to use it.")
            if current.cover and not (dated or args.once or args.usual):
                label = "Return to " + NAMES[current.usual] if current.active else "Cancel scheduled coverage"
                name = maintenance.choose("Manage coverage", [(label, "back"), ("Choose another role", "")])
            if not name:
                name = maintenance.choose("Choose a working role", [
                    (title + (" (current)" if key == current.effective else ""), key)
                    for key, title in NAMES.items()])
        try:
            mode = _choose_mode(cfg, args, name, dated, current, guided, interactive, today)
        except maintenance.Back as stop:
            if stop.args != ("back",) or requested:
                raise
            continue
        if mode is None:
            return
        break
    if mode == "once":
        if raw is None:
            print("Your role for this visit is " + NAMES[name] + ".")
            return home.run(None, name, journey=args.journey)
        return home.run(str(path), name, journey=args.journey)
    if not interactive and not args.yes:
        sys.exit("Review the role change in a terminal or explicitly confirm with --yes.")
    def save(key, value, message):
        print("Proposed change. " + message)
        if interactive and not maintenance.consent("Save this role change for this profile?"):
            print("Nothing changed.")
            return
        if cfg.get("_starter"):
            from commands import guided as onboarding
            from core import migrations
            if path.resolve() == Path(migrations.bundled_template_path()).resolve():
                sys.exit("Leave the installation folder and start from your home folder.")
            text = f"config_version: {migrations.template_version()}\nlocal_only: true\nworkstreams: []\n{key}: {value}\n"
            approval = args if raw else SimpleNamespace(yes=True)
            if not onboarding._save(path, raw, text, approval, ["Create personal settings on this device."]):
                return
        else:
            preferences.save(path, raw, key, value)
        print("Role settings saved.")
        if key == "perspective":
            print("Your usual role is now " + NAMES[value] + ".")

    if mode == "back":
        return save("acting_role", "none", "Cancel coverage and return to " + NAMES[current.usual] + ".")
    if mode == "usual":
        if current.cover:
            print("Existing coverage stays in effect for its scheduled dates.")
        return save("perspective", name, "Your usual role will be " + NAMES[name] + ".")
    if current.cover:
        if not getattr(args, "replace", False):
            sys.exit("An assignment already exists. Use pm role back with this profile first or review --replace.")
        print("Replacing coverage. " + current.reminder(cfg))
    if dated:
        try:
            start = working.date(args.starts) if args.starts is not None else today
            end = working.date(args.ends) if args.ends is not None else None
        except ValueError:
            sys.exit("Use valid local calendar dates in YYYY-MM-DD form.")
        if end and end < max(start, today):
            sys.exit("End date must be on or after the start and today.")
    else:
        start, end = _dates(today, NAMES[name])
    value = f"{name} {start} {end or 'open'}"
    message = working.resolve(dict(cfg, acting_role=value), today=today).reminder(cfg)
    if end and end < dt.date.max:
        message += f" Usual role resumes on {end + dt.timedelta(days=1)}."
    return save("acting_role", value, message)


def _choose_mode(cfg, args, name, dated, current, guided, interactive, today):
    if name == "back":
        if not current.cover:
            print("No current or scheduled assignment. Nothing changed.")
            return
        mode = "back"
    elif args.once or args.usual or dated:
        mode = "once" if args.once else "usual" if args.usual else "cover"
    elif interactive:
        mode = maintenance.choose("How would you like to use " + NAMES[name] + "?", [
            ("One-time overview", "once"), ("Temporarily cover this role", "cover"),
            ("Make this my usual role", "usual"), ("Choose one task in this role", "task")])
    else:
        sys.exit("Use --once, --usual, --starts, or --ends. Saving without a terminal needs --yes.")
    if mode == "task":
        maintenance.invoke(cfg, "task", "--perspective", name)
        return
    if guided and interactive:
        flags = []
        if mode == "cover" and not dated:
            start, end = _dates(today, NAMES[name])
            flags = ["--starts", str(start)] + (["--ends", str(end)] if end else [])
        elif mode == "cover":
            flags = [f"--{k}={getattr(args, k)}" for k in ("starts", "ends") if getattr(args, k)]
        elif mode != "back":
            flags = ["--" + mode]
        if mode == "cover" and current.cover:
            flags.append("--replace")
        maintenance.invoke(cfg, "role", name, *flags)
        return
    return mode
