"""Guided setup keeps the proposed configuration in memory through approval."""

import getpass
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

import yaml

from commands import setup
from core import config, migrations, progress, sources


def cloud_url(url):
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        sys.exit("Invalid link. Copy the full HTTPS URL from your browser.")
    if (parsed.scheme != "https" or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*\.atlassian\.net", parsed.netloc, re.I | re.ASCII)):
        sys.exit("Use an HTTPS link to your Jira Cloud site (your-site.atlassian.net).")
    return "https://" + parsed.netloc.lower(), parsed.path


def project_url(url):
    site, path = cloud_url(url)
    match = re.fullmatch(
        r"/(?:(?:jira/(?:software|core|servicedesk)/(?:c/)?)?projects|browse)"
        r"/([A-Za-z][A-Za-z0-9_]*)(?:/.*)?", path)
    if not match:
        sys.exit("Open the project in Jira and copy its link. Look for /projects/KEY or /browse/KEY.")
    return site, match[1].upper()


def _answer(value, prompt):
    if not value and setup._tty():
        value = setup._ask(prompt)
    if not value:
        sys.exit("Missing answer. Nothing saved. Run pm setup --guided in a terminal.")
    return value.strip()


def _read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _save(path, original, text, args, preview):
    config.validate(config.apply_defaults(yaml.safe_load(text)))
    if not setup._confirm_write(args, [f"Settings file: {path}", *preview]):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
            temp = Path(fh.name)
            fh.write(text.encode("utf-8"))
        if _read(path) != original:
            sys.exit("Settings changed during setup. Nothing saved. Review the file and try again.")
        os.replace(temp, path)
        temp = None
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    return True


def _start(args, path, original):
    site, project = project_url(_answer(args.project_url, "Paste your Jira Cloud project link: "))
    if args.site or args.project or args.token:
        sys.exit("Use the project link alone for scope and --token-env for credentials.")
    print(f"Check the destination before continuing: {site}, project {project}")
    email = _answer(args.email, "Atlassian email: ")
    if not re.fullmatch(r"[^@\s$]+@[^@\s$]+", email):
        sys.exit("Enter your Atlassian email address. Nothing saved.")
    env = args.token_env
    if not env and setup._tty() and not args.yes:
        env = setup._ask("Token environment variable (Enter to paste a token privately): ")
    if env:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env) or not os.getenv(env):
            sys.exit("Token variable missing or empty. Check --token-env. Nothing saved.")
        token = os.environ[env]
    elif setup._tty() and not args.yes:
        print(f"Get an approved API token at {setup.TOKEN_PAGE}")
        token = getpass.getpass("API token (stored in the local settings file if approved): ").strip()
        if not token or "${ENV:" in token:
            sys.exit("No usable token. Nothing saved.")
    else:
        sys.exit("Supply --token-env with the name of your Jira token variable.")
    jira = dict(base_url=site, project=project, email=email, api_token=token)
    progress.start(f"Checking Jira login and access to {project} at {site}")
    try:
        user = sources.fetch_myself(jira)
        found = sources.fetch_project(jira, project)
        if not user or found.get("key") != project:
            raise ValueError
    except Exception:
        sys.exit("Cannot verify Jira access. Check the link, login, token and project permissions. "
                 "Nothing saved.")
    finally:
        progress.finish()
    if env:
        jira["api_token"] = "${ENV:" + env + "}"
    text = yaml.safe_dump(dict(config_version=migrations.template_version(), jira=jira),
                          sort_keys=False) + "workstreams:\n"
    preview = [f"Jira: {site}", f"Project: {project}", "Email: [hidden]",
               "Token: [environment variable]" if env else "Token: [hidden, stored in file]"]
    if original is not None:
        preview.insert(0, "Replace the untouched starter template, including sample workstreams.")
    if _save(path, original, text, args, preview):
        print("Project saved. Run pm doctor, then pm assess.")


def run(args, dest):
    if args.section or args.review or args.all:
        sys.exit("Run guided setup separately from section or review commands.")
    path = Path(dest).absolute()
    try:
        if path.is_symlink():
            sys.exit("Use --path with the original settings file instead of a link.")
        original = _read(path)
        template = Path(migrations.bundled_template_path())
        if path.resolve() == template.resolve():
            sys.exit("Choose a personal path. The bundled template cannot be edited.")
        if original is not None and original != template.read_bytes():
            sys.exit("Settings already exist. Use pm doctor or choose a new file with --path.")
        _start(args, path, original)
    except (EOFError, KeyboardInterrupt):
        sys.exit("Cancelled. No settings saved.")
    except (OSError, yaml.YAMLError, UnicodeError):
        sys.exit("Cannot read or save settings. Check the file and folder permissions.")
