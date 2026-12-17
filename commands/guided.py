"""Guided setup keeps the proposed configuration in memory through approval."""

import getpass
import hashlib
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

import yaml

from commands import setup
from commands.knowledge import _safe
from core import config, config_edit, diagnostics, migrations, progress, registers, resources, sources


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
    if not setup._confirm_write(args, [_safe(f"Settings file: {path}"), *map(_safe, preview)]):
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
    if setup._tty() and not args.yes and setup._ask(
            "Is this the approved site and project for your sign-in? [y/N] ").lower() not in ("y", "yes"):
        print("Stopped before sign-in. Run pm setup --guided to try another link.")
        return False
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
    except Exception as err:
        hint = (" Check the site and project permissions." if diagnostics.classify(err)
                in ("denied", "missing", "unknown", "record") else "")
        sys.exit(f"Cannot verify Jira access. {diagnostics.explain(err)}{hint} "
                 "Nothing saved. Retry with pm setup --guided.")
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
        print("Project saved. Access verified.")
        return text.encode("utf-8")
    return False


def _choose(question, choices):
    """Numbered options keep source identifiers out of the questions."""
    if not choices:
        sys.exit("No choices available. Check Jira components and project access.")
    print(question)
    for i, (label, _) in enumerate(choices, 1):
        print(f"  {i}. {_safe(label)}")
        if i % 10 == 0 and i < len(choices):
            answer = setup._ask("Choose a number, or press Enter for more: ")
            if answer:
                break
    else:
        answer = setup._ask("Number (Enter to cancel): ")
    if not answer or answer.casefold() == "q":
        sys.exit("Cancelled this step. Resume with pm setup --guided.")
    if not answer.isdecimal() or len(answer) > 9 or not 1 <= int(answer) <= i:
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

    print("A product groups related workstreams for reporting." if kind == "product" else
          "A workstream is a group of Jira issues you want to follow together.")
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
        settings = membership.membership_settings(cfg)
        mode = settings["by"]
        _, product = _scope(cfg, product_only=True)
        if product:
            entry["product"] = product
            preview.append(f"Product: {product}")
        project = membership.project_of(cfg, entry)
        can_switch = not cfg.get("workstreams") and not settings["child_component_wins"]
        if mode == "component":
            progress.start(f"Reading Jira components for {project}")
            try:
                names = sources.fetch_project_components(cfg["jira"], project)
            except Exception:
                print("Cannot list components. Check project access in pm doctor --guided.")
                names = []
            finally:
                progress.finish()
            choices = [(name, name) for name in names if name and "${ENV:" not in name]
            if can_switch:
                choices.append(("Use an existing Jira label instead", None))
            if not choices:
                sys.exit("No available component. Keep using pm assess for the project. Nothing saved.")
            component = _choose("Which component groups these issues in Jira?", choices)
            if component:
                entry["components"] = [component]
                preview.append(f"Jira project {project}, component: {component}")
            else:
                mode = "label"
                expected = yaml.safe_load(text)
                expected["membership"] = dict(expected.get("membership") or {}, by="label")
                text = config_edit.ensure_block(text, "membership")
                text, status = config_edit.set_scalar(text, "membership", "by", "label", replace={"component"})
                if status != "written" or yaml.safe_load(text) != expected:
                    sys.exit("Cannot safely change membership. Nothing saved.")
                preview.append("Use labels for all workstreams in these settings.")
        if mode in ("label", "field"):
            what = "label" if mode == "label" else "value of " + settings["field"]
            value = _field(f"Exact Jira {what} on the issues to follow: ")
            entry["labels" if mode == "label" else "field_values"] = [value]
            preview.append(f"Jira project {project}, {what}: {value}")
            # Check a typed value before committing a membership rule for the whole profile.
            probe = dict(cfg, membership=dict(settings, by=mode))
            progress.start("Checking for matching Jira issues")
            try:
                from commands import doctor
                query = doctor._membership_jql(probe, dict(entry))
                if not query or not sources.fetch_jira_keys(dict(cfg["jira"], _require_complete_keys=True), query):
                    sys.exit("No matching open issues. Check the spelling or use pm assess. Nothing saved.")
            except Exception:
                sys.exit("Cannot verify membership. Check access in pm doctor --guided. Nothing saved.")
            finally:
                progress.finish()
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


def _points(text, cfg):
    """Allow a verified field selection without guessing from another Jira site."""
    from commands import doctor
    current = cfg["jira"].get("story_points_field")
    if current:
        print("Story points already use", _safe(current), "Check access with pm doctor --guided.")
        return
    progress.start("Looking for numeric story point fields in Jira")
    try:
        fields = sources.fetch_fields(cfg["jira"])
    except Exception:
        sys.exit("Cannot read Jira fields. Check access with pm doctor --guided. Nothing saved.")
    finally:
        progress.finish()
    pattern = dict(doctor.FIELD_HINTS)["story_points_field"]
    choices = [(f"{field['name']} ({field['id']})", field["id"]) for field in fields
               if pattern.search(field.get("name") or "")
               and (field.get("schema") or {}).get("type") == "number"
               and re.fullmatch("customfield_[0-9]+", field.get("id") or "")]
    if not choices:
        print("No matching numeric field. Confirm the field name and ID with your Jira administrator.")
        return
    field = _choose("Choose the field your team uses. If unsure, press Enter to stop.", choices)
    updated, status = config_edit.set_jira_field_if_blank(text, "story_points_field", field)
    expected = yaml.safe_load(text)
    expected["jira"]["story_points_field"] = field
    if status != "written" or yaml.safe_load(updated) != expected:
        sys.exit("Cannot safely change the field. Nothing saved.")
    return updated, [f"Read estimates from {field} across all configured Jira projects."]


def _role(text, cfg):
    from core import config_template as ct
    role = _choose("Choose the default for help and reports. Current: " + (cfg.get("role") or "automatic"), [
        ("Product management", "pm"), ("Business analysis", "analyst"),
        ("Development", "developer"), ("Service design", "service-designer"),
        ("Leadership report", "leadership"), ("Partner report", "partner")])
    expected = dict(yaml.safe_load(text), role=role)
    updated = (ct.set_value(text, ("role",), role) if "role" in yaml.safe_load(text)
               else text.rstrip("\n") + "\nrole: " + role + "\n")
    if not updated or yaml.safe_load(updated) != expected:
        sys.exit("Cannot safely update this role. Nothing saved.")
    return updated, ["Default help and report profile: " + role]


def _daily(cfg):
    from commands import doctor, maintenance
    print("Checking which open Jira issues belong to each workstream.")
    jira = dict(cfg["jira"], _require_complete_keys=True)
    try:
        for row in cfg["workstreams"]:
            name = _safe(row["abbrev"])
            progress.start("Checking " + name)
            query = doctor._membership_jql(cfg, row)
            keys = sources.fetch_jira_keys(jira, query) if query else []
            progress.finish()
            print(f"{name} matches {len(set(keys))} open issues.")
    except Exception as error:
        progress.finish()
        print(diagnostics.explain(error), "Membership incomplete. Check access with pm doctor --guided.")
        return
    if not cfg["jira"].get("story_points_field"):
        print("Estimates are unverified. Choose More options in setup to connect Jira story points.")
    if maintenance.consent("Open Today for these workstreams and save a new daily list?"):
        resources.check(cfg["_config_path"], cfg["_revision"])
        maintenance.invoke(cfg, "today", "--plain")
        print("Next time, run pm today to see your list and choose a task.")


def _assessment(cfg):
    from commands import maintenance
    project = cfg["jira"].get("project")
    scope = _safe(project) if project else "your configured projects"
    print(f"Assess {scope}. Read Jira issues and save a local report in "
          f"{_safe(cfg['output']['directory'])}. This replaces today's assessment there.")
    if maintenance.consent("Run the assessment now?"):
        resources.check(cfg["_config_path"], cfg["_revision"])
        maintenance.invoke(cfg, "assess", *(["--project=" + project] if project else []))
        print("Check coverage before acting on a gap. You can stop here or set up Today.")


def _more():
    from commands import maintenance
    options = [("Local AI for drafts or meaning-based search", "model"),
               ("Add or manage approved document folders", "folder"),
               ("Collect or verify one approved source for search", "verify"),
               ("Choose default help and report style", "role"),
               ("Review optional automation", "timer"),
               ("Connect Jira story points", "points"),
               ("Assess the Jira project", "assess")]
    return maintenance.choose("Optional setup", options)


def _refine(args, path, original, first=False):
    from commands import maintenance

    if args.yes or not setup._tty() or (args.project_url and not first):
        sys.exit("Settings already exist. Run pm setup --guided interactively to add a scope.")
    continuous = sys.stdout.isatty()
    while True:
        resources.editable(path)
        cfg = config.load_config(path)
        if not (cfg.get("jira") or {}).get("base_url"):
            sys.exit("Set up Jira before adding a scope. Nothing saved.")
        if cfg["_revision"] != hashlib.sha256(original).hexdigest():
            sys.exit("Settings changed. Reopen guided setup before continuing.")
        streams = cfg["workstreams"]
        print(_safe(f"Using {path} • Jira {cfg['jira'].get('project', '')} • "
                    f"{len(cfg.get('products') or [])} products • {len(streams)} workstreams"))
        if first:
            kind = "assess"
            first = False
        else:
            if streams:
                print("Choose 5 to check membership and open Today.")
            else:
                print("Choose 2 for Today. A workstream groups issues. Add a product first only "
                      "if you want to group workstreams.")
            choices = [("Add a product", "product"), ("Add a workstream", "workstream"),
                       ("Connect a Confluence page", "page"), ("Add a decision or risk register", "register"),
                       ("Check membership and open Today", "daily") if streams else
                       ("Assess the Jira project", "assess"),
                       ("More options: AI, folders, search, reports, automation, and estimates", "more")]
            try:
                kind = maintenance.choose("Continue setup or press Enter to finish", choices)
                if kind == "more":
                    try:
                        kind = _more()
                    except maintenance.Back:
                        continue
            except maintenance.Back:
                print("Setup closed. Use pm today for tasks or pm setup --guided to continue.")
                return
        resources.check(path, cfg["_revision"])
        if kind in ("product", "workstream", "page", "register", "role", "points"):
            text = original.decode("utf-8")
            if kind in ("product", "workstream"):
                updated, preview = _portfolio(text, cfg, kind)
            elif kind == "role":
                updated, preview = _role(text, cfg)
            elif kind == "points":
                result = _points(text, cfg)
                if not result:
                    return
                updated, preview = result
            else:
                updated, preview = _documentation(text, cfg, kind)
            if not _save(path, original, updated, args, preview):
                return
            print("Saved. You can return with pm setup --guided.")
            original = updated.encode("utf-8")
            if continuous and kind == "workstream":
                resources.check(path, hashlib.sha256(original).hexdigest())
                _daily(config.load_config(path))
                return
        elif kind == "daily":
            _daily(cfg)
            return
        elif kind == "assess":
            _assessment(cfg)
        else:
            try:
                if kind == "model":
                    maintenance.invoke(cfg, "setup", "--section", "model")
                elif kind == "verify":
                    from core import knowledge_sources
                    source = maintenance.choose("Which source may be copied and indexed locally?",
                                               [(s, s) for s in knowledge_sources.configured(cfg)])
                    resources.check(path, cfg["_revision"])
                    maintenance.verify(cfg, source)
                else:
                    maintenance.action(cfg, kind, [], {})
            except maintenance.Back:
                pass
            original = path.read_bytes()
        if not continuous:
            return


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
        # A Windows copy from pm init may use CRLF even when the wheel ships LF.
        # Compare only for recognition. Atomic save still checks the original bytes.
        if original is not None and original.replace(b"\r\n", b"\n") != template.read_bytes().replace(b"\r\n", b"\n"):
            return _refine(args, path, original)
        saved = _start(args, path, original)
        if saved:
            if args.guided and setup._tty() and sys.stdout.isatty() and not args.yes:
                _refine(args, path, saved, first=True)
            else:
                print("Run pm assess for your project or pm setup --guided to continue.")
    except (EOFError, KeyboardInterrupt):
        sys.exit("Setup stopped. Earlier approved steps remain saved. Resume with pm setup --guided.")
    except diagnostics.InputError as error:
        sys.exit(str(error))
    except ValueError:
        sys.exit("Cannot add that setting. Check for a duplicate short name or invalid value. Nothing saved.")
    except (OSError, yaml.YAMLError):
        sys.exit("Cannot read or save settings. Check the file and folder permissions.")
