"""Manage one profile's usual role and optional inclusive date interval."""
import datetime as dt
from pathlib import Path
import sys

import yaml

from commands import credentials, guided, home, maintenance, setup
from core import config, config_template, migrations, resources, working
from core.working import NAMES


def _dates(today):
    def read(label, default, earliest):
        while True:
            answer = setup._ask(label + " (YYYY-MM-DD, q cancels) ")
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
    start = read(f"Start [today, {today}]", today, None)
    return start, read("End [no end date]", None, max(today, start))


def _save(path, raw, args, value, message):
    data = yaml.safe_load(raw)
    text = raw.decode()
    updated = (config_template.set_value(text, ("acting_role",), value) if "acting_role" in data
               else text.rstrip() + "\nacting_role: " + value + "\n")
    if not updated or yaml.safe_load(updated) != dict(data, acting_role=value):
        sys.exit("Cannot update the assignment safely. Nothing saved.")
    if guided._save(path, raw, updated, args, [message, "Audience, scope, and access stay the same."]):
        print("Saved. " + message)


def run(path, args):
    name = working.normalize(" ".join(args.name))
    dated = args.starts is not None or args.ends is not None
    if (dated and (args.once or args.usual)) or (name == "back" and (dated or args.once or args.usual)):
        sys.exit("Choose one role change at a time.")
    if name and name not in NAMES and name != "back":
        sys.exit("Unknown working role. Choose " + ", ".join(NAMES.values()) + ".")
    path = Path(path)
    raw = path.read_bytes()
    if migrations.is_starter(raw):
        sys.exit("Connect your project before saving a role. Use guided setup.")
    cfg = config.parse_config(raw, path, local=True)
    today = dt.date.today()
    current = working.resolve(cfg, today=today)
    interactive = credentials.private() and not args.yes
    if current.cover:
        print(current.reminder(cfg))
    else:
        print("Usual role: " + NAMES[current.usual])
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
    if name == "back":
        if not current.cover:
            print("No current or scheduled assignment. Nothing changed.")
            return
        mode = "back"
    elif args.once or args.usual or dated:
        mode = "once" if args.once else "usual" if args.usual else "cover"
    elif interactive:
        mode = maintenance.choose("How would you like to use " + NAMES[name] + "?", [
            ("Just this once", "once"), ("Temporarily cover this role", "cover"),
            ("Make this my usual role", "usual")])
    else:
        sys.exit("Use --once, --usual, --starts, or --ends. Saving without a terminal needs --yes.")
    if mode == "once":
        return home.run(str(path), name)
    if not interactive and not args.yes:
        sys.exit("Review the role change in a terminal or explicitly confirm with --yes.")
    resources.editable(str(path))
    if mode == "back":
        return _save(path, raw, args, "none", "Coverage cancelled. Working as " + NAMES[current.usual] + ".")
    if mode == "usual":
        if current.cover:
            print("Existing coverage stays in effect for its scheduled dates.")
        args.save_view = name
        return guided._perspective(path, raw, args)
    if current.cover:
        sys.exit("An assignment already exists. Use pm role back with this profile first.")
    if dated:
        try:
            start = working.date(args.starts) if args.starts is not None else today
            end = working.date(args.ends) if args.ends is not None else None
        except ValueError:
            sys.exit("Use valid local calendar dates in YYYY-MM-DD form.")
        if end and end < max(start, today):
            sys.exit("End date must be on or after the start and today.")
    else:
        start, end = _dates(today)
    value = f"{name} {start} {end or 'open'}"
    message = working.resolve(dict(cfg, acting_role=value), today=today).reminder(cfg)
    if end and end < dt.date.max:
        message += f" Usual role resumes on {end + dt.timedelta(days=1)}."
    return _save(path, raw, args, value, message)
