"""Guided setup keeps the proposed configuration in memory through approval."""

from core import resources
import getpass
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

import yaml

from commands import setup
from core import config, config_edit, migrations, progress, registers, sources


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
    browse = re.fullmatch(r"/browse/([A-Za-z][A-Za-z0-9_]*)(?:-[0-9]+)?/?", path)
    if browse:
        return site, browse[1].upper()
    match = re.fullmatch(
        r"/(?:jira/(?:software|core|servicedesk)/(?:c/)?)?projects"
        r"/([A-Za-z][A-Za-z0-9_]*)(?:/.*)?", path)
    if not match:
        sys.exit("Open the project in Jira and copy its link. Use /projects/KEY or an issue link like /browse/KEY-123.")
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
    if original:
        from core import knowledge, knowledge_sources
        before, after = [config.apply_defaults(yaml.safe_load(v)) for v in (original, text)]
        sources = sorted(set(knowledge_sources.configured(before) + knowledge_sources.configured(after)))
        affected = [s for s in sources if knowledge.boundary(before, s) != knowledge.boundary(after, s)]
        if affected:
            preview = [*preview, "Recheck or stop collection for " + ", ".join(affected) + "."]
    if not setup._confirm_write(args, [f"Settings file: {path}", *preview]):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
            temp = Path(fh.name)
            fh.write(text.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        with resources.guard(path):
            resources.editable(path)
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
    # Keep updates from supplying example field IDs for an unverified site.
    jira.update(story_points_field="", start_date_field="")
    text = yaml.safe_dump(dict(config_version=migrations.template_version(), jira=jira),
                          sort_keys=False) + "workstreams:\n"
    preview = [f"Jira: {site}", f"Project: {project}", "Email: [hidden]",
               "Token: [environment variable]" if env else "Token: [hidden, stored in file]"]
    if original is not None:
        preview.insert(0, "Replace the untouched starter template, including sample workstreams.")
    if _save(path, original, text, args, preview):
        print("Project saved. Run pm doctor, then pm assess.")


def _choose(question, choices):
    """Numbered options keep source identifiers out of the questions."""
    if not choices:
        sys.exit("No choices available. Check Jira components and project access.")
    print(question)
    for i, (label, _) in enumerate(choices, 1):
        print(f"  {i}. {label}")
        if i % 10 == 0 and i < len(choices):
            answer = setup._ask("Choose a number, or press Enter for more: ")
            if answer:
                break
    else:
        answer = setup._ask("Number (Enter to cancel): ")
    if not answer:
        sys.exit("Cancelled. Nothing saved.")
    if not answer.isdecimal() or not 1 <= int(answer) <= i:
        sys.exit("Choose a listed number. Nothing saved.")
    return choices[int(answer) - 1][1]


def _scope(cfg, product_only=False):
    choices = [("No product" if product_only else "Whole team", (None, None))]
    for kind in ("product",) if product_only else ("product", "workstream"):
        for row in cfg.get(kind + "s") or []:
            choices.append((f"{kind.title()} {row.get('name')} ({row['abbrev']})",
                            (kind, row["abbrev"])))
    return _choose("Where does this belong?", choices) if len(choices) > 1 else (None, None)


def _field(prompt):
    value = _answer(None, prompt)
    if not value or "${ENV:" in value or any(ord(c) < 32 for c in value):
        sys.exit("Use a plain name. Nothing saved.")
    return value


def _portfolio(text, cfg, kind):
    from commands import products, workstreams
    from core import workstreams as membership

    entry = {"name": _field(f"{kind.title()} name: "),
             "abbrev": _field("Short name for commands (for example BILL): ").upper()}
    if not re.fullmatch(r"[A-Z][A-Z0-9_-]*", entry["abbrev"]):
        sys.exit("Start the short name with a letter. Use letters, digits, hyphens or underscores.")
    preview = [f"Add {kind}: {entry['name']} ({entry['abbrev']})"]
    key = kind + "s"
    text = _list_block(text, key)
    if kind == "product":
        updated = products.add_entry_to_text(text, entry)
    else:
        if membership.membership_settings(cfg)["by"] != "component":
            sys.exit("This guide supports component membership only. Nothing saved.")
        _, product = _scope(cfg, product_only=True)
        if product:
            entry["product"] = product
            preview.append(f"Product: {product}")
        project = membership.project_of(cfg, entry)
        progress.start(f"Reading Jira components for {project}")
        try:
            names = sources.fetch_project_components(cfg["jira"], project)
        except Exception:
            sys.exit("Cannot read components. Check project access with pm doctor. Nothing saved.")
        finally:
            progress.finish()
        choices = [(name, name) for name in names if name]
        component = _choose("Which Jira component identifies this workstream?", choices)
        if "${ENV:" in component:
            sys.exit("Unsupported component name. Nothing saved.")
        entry["components"] = [component]
        preview.append(f"Jira project {project}, component: {component}")
        updated = workstreams.add_entry_to_text(text, entry)
    _check_append(text, updated, key, entry)
    return updated, preview


def _list_block(text, key):
    # Avoid creating a second YAML key alongside an inline list.
    data = yaml.safe_load(text)
    if data.get(key) == []:
        text = re.sub(rf"^{key}:[ \t]*\[\]", f"{key}:", text, flags=re.M)
    if key in data and config_edit.find_block(text.splitlines(), key)[0] is None:
        sys.exit(f"Cannot safely extend this {key} layout. Nothing saved.")
    return config_edit.ensure_block(text, key)


def _check_append(text, updated, key, entry):
    expected = yaml.safe_load(text)
    expected[key] = (expected.get(key) or []) + [entry]
    if yaml.safe_load(updated) != expected:
        sys.exit("Cannot preserve the settings with this edit. Nothing saved.")


def _documentation(text, cfg, kind):
    url = _field("Paste the Confluence page link: ")
    site, path = cloud_url(url)
    match = re.fullmatch(r"/wiki/spaces/([A-Za-z0-9_~-]+)/(?:pages|folders)/([0-9]+)(?:/.*)?", path)
    if not match or site != cfg["jira"]["base_url"].rstrip("/").lower():
        sys.exit("Use a /wiki/spaces/SPACE/pages/123 link on the configured Jira Cloud site.")
    space, page_id = match.groups()
    raw = yaml.safe_load(text)
    block = cfg.get("confluence") or {}
    wiki = site + "/wiki"
    if block.get("base_url") and block["base_url"].rstrip("/") != wiki:
        sys.exit("The configured Confluence site differs. Nothing saved.")
    if not block.get("base_url"):
        if setup._ask(f"Use your Jira login to check {wiki}? [y/N] ").lower() not in ("y", "yes"):
            sys.exit("Cancelled. Nothing saved.")
        if "confluence" not in raw:
            text += "\nconfluence:\n"
        for key, value in (("base_url", wiki), ("email", raw["jira"]["email"]),
                           ("api_token", raw["jira"]["api_token"])):
            text, status = config_edit.set_scalar(text, "confluence", key, value)
            if status != "written":
                sys.exit("Cannot safely set the Confluence login. Nothing saved.")
        block = dict(cfg["jira"], base_url=wiki)
    progress.start(f"Checking Confluence page access in {space}")
    try:
        probe = dict(cfg, confluence=block)
        page = sources.fetch_confluence_page(probe, page_id)
        if (not page or page.get("status", "current") != "current"
                or page.get("type", "page") != ("folder" if "/folders/" in path else "page")
                or str(page.get("id")) != page_id
                or (page.get("space") or {}).get("key") != space):
            raise ValueError
    except Exception:
        sys.exit("Cannot verify this page. Check the space, page link and permissions. Nothing saved.")
    finally:
        progress.finish()
    scope, code = _scope(cfg)
    if scope and kind != "register":
        from commands.wiki_setup import _parent
        parent = _parent(probe, scope+"s", setup._row(cfg, scope, code))
        if parent and parent not in [str(a.get("id")) for a in page.get("ancestors", [])]:
            sys.exit("Page outside the expected hierarchy. Nothing saved.")
    preview = [f"Confluence page: {site}{path}",
               f"Scope: {scope or 'team'} {code or ''}", "Login: [hidden]"]
    if kind == "register":
        category = _choose("Register type", [("Risks", "risk"), ("Decisions", "decision"),
                                              ("Architecture decisions", "adr")])
        name = _field("Register name: ")
        if any(row["name"].casefold() == name.casefold() for row in cfg.get("registers") or []):
            sys.exit("That register name already exists. Nothing saved.")
        entry = {"name": name, "type": category, "page_id": page_id, "space": space}
        progress.start("Checking access to register entries")
        try:
            entries = registers.list_entries(probe, entry, page_id)
        except Exception:
            sys.exit("Cannot read register entries. Check Confluence search access. Nothing saved.")
        finally:
            progress.finish()
        if not entries:
            preview.append("No visible entries. Check the parent page and permissions.")
        if scope:
            entry[scope] = code
        text = _list_block(text, "registers")
        updated, _, _ = setup.apply_register(text, entry)
        _check_append(text, updated, "registers", entry)
        return updated, preview + [f"Add {category} register: {name}"]
    if scope:
        row = setup._row(cfg, scope, code)
        if row.get("confluence_page") is False or any(
                row.get(k) for k in ("confluence_page", "confluence_page_id", "confluence_cql")):
            sys.exit("This scope already has a documentation source. Nothing saved.")
        for field, value in (("confluence_space", space), ("confluence_page_id", page_id)):
            if row.get(field) == value:
                continue
            text, status = config_edit.set_entry_scalar(text, scope + "s", code, field, value)
            if status != "written":
                sys.exit("Cannot change an existing page or space. Nothing saved.")
    else:
        if any(block.get(k) for k in ("team_page", "team_page_id", "root_title", "root_page_id")):
            sys.exit("A team page already exists. Nothing saved.")
        for field, value in (("space", space), ("team_page_id", page_id)):
            if block.get(field) == value:
                continue
            text, status = config_edit.set_scalar(text, "confluence", field, value)
            if status != "written":
                sys.exit("Cannot change an existing page or space. Nothing saved.")
    return text, preview


def _refine(args, path, original):
    if args.project_url or args.yes or not setup._tty():
        sys.exit("Settings already exist. Run pm setup --guided interactively to add a scope.")
    cfg = config.load_config(path)
    if not (cfg.get("jira") or {}).get("base_url"):
        sys.exit("Set up Jira before adding a scope. Nothing saved.")
    kind = _choose("What would you like to add?", [
        ("Product", "product"), ("Workstream", "workstream"),
        ("Documentation page", "page"), ("Register", "register")])
    text = original.decode("utf-8")
    if kind in ("product", "workstream"):
        updated, preview = _portfolio(text, cfg, kind)
    else:
        updated, preview = _documentation(text, cfg, kind)
    if _save(path, original, updated, args, preview):
        print("Saved. Run pm doctor to check access or pm setup --guided to add another scope.")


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
            return _refine(args, path, original)
        _start(args, path, original)
    except (EOFError, KeyboardInterrupt):
        sys.exit("Cancelled. No settings saved.")
    except ValueError:
        sys.exit("Cannot add that setting. Check for a duplicate short name or invalid value. Nothing saved.")
    except (OSError, yaml.YAMLError):
        sys.exit("Cannot read or save settings. Check the file and folder permissions.")
