"""`pm setup` — fill in the config one step at a time.

Writes the local file only. Jira and Confluence are read to check an
answer, never to change them. Switching an existing model needs approval.
When stdin is not a terminal, this names the flags and stops.
"""

from core import resources
from core.diagnostics import explain
import os
import re
import sys
import webbrowser

from commands import init as init_cmd
from core import config_edit
from core import local_models
from core import migrations
from core import sources
from core.paths import config_file


TOKEN_PAGE = "https://id.atlassian.com/manage-profile/security/api-tokens"


def _tty():
    try:
        if not sys.stdin.isatty():
            return False
        if sys.platform == "win32":
            # Windows treats NUL (subprocess.DEVNULL) as a character device,
            # so isatty() alone can incorrectly report interactive input.
            import ctypes
            import msvcrt
            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
            mode = ctypes.c_ulong()
            return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
        return True
    except (AttributeError, OSError, ValueError):
        return False


def _ask(prompt):
    print(prompt, end="", flush=True)
    return input("").strip()


def _dest(args):
    path = getattr(args, "path", None) or os.path.expanduser(config_file())
    return os.path.expanduser(path)


def _read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


_JIRA_STARTER = {
    "base_url": "https://<YOUR_ORG>.atlassian.net",
    "api_token": "<YOUR_JIRA_API_TOKEN>",
    "email": "<YOUR_LOGIN_EMAIL>",
}


def _set_jira(text, key, value):
    return config_edit.set_scalar(text, "jira", key, value, replace=(_JIRA_STARTER.get(key),))


def _flags_help():
    return (
        "stdin is not a terminal, so `pm setup` will not prompt.\n"
        "  pm setup --site dpdd --email you@example.com "
        "--token-env JIRA_TOKEN --project APS --yes\n"
        "  pm setup --section model --model-endpoint http://127.0.0.1:11434/v1 "
        "--model-name qwen3.5:2b\n"
        "  pm setup --section confluence --confluence-space \"POSM Chapter\" "
        "--confluence-team-page \"API Program Services (APS) Team\"\n"
        "One section later:  pm setup --section jira|model|workstreams|confluence|registers\n"
        "  pm setup --section confluence --workstream SDX --confluence-page \"Secure Data Exchange\"\n"
        "  pm setup --section confluence --drop-content-type blogpost\n"
        "  pm setup --section registers --register-type risk --register-name \"IP risks\" "
        "--register-title Risks --under \"Integration Platform\" --product IP\n"
        "A non-interactive run never installs Ollama or Lemonade."
    )


def _confluence_hint():
    return (
        "Confluence is optional. One space shared by several teams:\n"
        "  pm setup --section confluence --confluence-space \"POSM Chapter\" "
        "--confluence-team-page \"API Program Services (APS) Team\"\n"
        "A folder under the team page whose title names a product or\n"
        "workstream is found by itself. Set confluence_page on a product or\n"
        "workstream when the title is different, or pass --confluence-page\n"
        "to pm products add / pm workstreams add.\n"
        "A space on its own still reads that whole space.\n"
        "One folder:  pm setup --section confluence --workstream SDX\n"
        "  or  pm setup --section confluence --product IP --confluence-page \"Title\"\n"
        "A rejected content type:  pm setup --section confluence "
        "--drop-content-type blogpost\n"
        "Registers are optional:  pm setup --section registers\n"
        "Leave the prompts blank to keep registers off."
    )


def _real(value):
    text = str(value or "").strip()
    if not text:
        return False
    if text.startswith("<") and text.endswith(">"):
        return False
    return True


def _jira_cfg(text_path):
    """Best-effort jira block for a live check. Missing values stay blank."""
    import yaml
    with open(text_path, "r", encoding="utf-8") as fh:
        loaded = yaml.safe_load(fh) or {}
    jira = loaded.get("jira") if isinstance(loaded.get("jira"), dict) else {}
    token = str(jira.get("api_token") or "")
    if token.startswith("${ENV:") and token.endswith("}"):
        token = os.environ.get(token[6:-1], "")
    return {
        "base_url": jira.get("base_url") or "",
        "email": jira.get("email") or "",
        "api_token": token,
        "project": jira.get("project") or "",
    }


def apply_known(text, args):
    """Write only the flags that were passed, and only into blank fields."""
    notes = []
    site = getattr(args, "site", None)
    if site:
        url = site if site.startswith("http") else f"https://{site}.atlassian.net"
        text, status = _set_jira(text, "base_url", url)
        notes.append(f"jira.base_url {status}")
    email = getattr(args, "email", None)
    if email:
        text, status = _set_jira(text, "email", email)
        notes.append(f"jira.email {status}")
    env_name = getattr(args, "token_env", None)
    token = getattr(args, "token", None)
    if env_name:
        text, status = _set_jira(text, "api_token", "${{ENV:{0}}}".format(env_name))
        notes.append(f"jira.api_token {status}" + (f" (env {env_name})" if status == "written" else ""))
    elif token:
        text, status = _set_jira(text, "api_token", token)
        notes.append(f"jira.api_token {status}")
    project = getattr(args, "project", None)
    if project:
        text, status = _set_jira(text, "project", project)
        notes.append(f"jira.project {status}")
    endpoint = getattr(args, "model_endpoint", None)
    name = getattr(args, "model_name", None)
    key_env = getattr(args, "model_api_key_env", None)
    api_key = getattr(args, "model_api_key", None)
    if key_env:
        api_key = "${{ENV:{0}}}".format(key_env)
    if endpoint or name or api_key:
        from core import config_template as ct
        saved = ct.load(text).get("model") or {}
        if ((endpoint and saved.get("endpoint") and local_models.chat_url(endpoint) != saved["endpoint"])
                or (name and saved.get("name") and name != saved["name"])
                or (endpoint and not saved.get("endpoint") and saved.get("api_key"))):
            notes.append("Existing model settings kept. Use pm setup --section model to switch.")
            return apply_confluence_settings(text, args)[0], notes
        if not migrations.has_top_level(text, "model"):
            text = migrations.insert_missing_block(
                text, "model", [], before_key="jira")
        if endpoint:
            text, status = config_edit.set_scalar(
                text, "model", "endpoint", local_models.chat_url(endpoint),
                replace=(local_models.SHIPPED_ENDPOINT,))
            notes.append(f"model.endpoint {status}")
        if name:
            text, status = config_edit.set_scalar(
                text, "model", "name", name,
                replace=(local_models.SHIPPED_NAME,))
            notes.append(f"model.name {status}")
        if api_key:
            text, status = config_edit.set_scalar(
                text, "model", "api_key", api_key)
            if key_env:
                notes.append(f"model.api_key {status} (env {key_env})")
            else:
                notes.append(f"model.api_key {status}")
    text, extra = apply_confluence_settings(text, args)
    notes.extend(extra)
    return text, notes


def _ask_confluence(text, args):
    """Ask for the shared space, the team page, and folder titles. Blank answers skip."""
    import yaml
    loaded = yaml.safe_load(text) or {}
    block = loaded.get("confluence") if isinstance(loaded.get("confluence"), dict) else {}
    print("Confluence")
    print("  One space shared by several teams, or a space on each workstream.")
    print("  Leave a prompt blank to skip it. A value already set is left alone.")
    if not _real(block.get("space")) and not getattr(args, "confluence_space", None):
        space = _ask("Shared space key or name, for example POSM Chapter (blank to skip): ")
        if space:
            args.confluence_space = space
    has_team_page = _real(block.get("team_page")) or _real(block.get("root_title"))
    if (getattr(args, "confluence_space", None) or _real(block.get("space"))) \
            and not has_team_page \
            and not getattr(args, "confluence_team_page", None):
        root = _ask("Your team page title (blank to skip): ")
        if root:
            args.confluence_team_page = root
    if not (getattr(args, "confluence_space", None) or _real(block.get("space"))):
        return
    matched = _matched_folders(text, args)
    pages = []
    for kind, rows in (("product", loaded.get("products") or []),
                       ("workstream", loaded.get("workstreams") or [])):
        for row in rows:
            if not isinstance(row, dict) or not row.get("abbrev"):
                continue
            if _real(row.get("confluence_page")) or _real(row.get("confluence_page_id")) \
                    or _real(row.get("confluence_space")) or row.get("confluence_page") is False:
                continue
            found = matched.get((kind, row["abbrev"]))
            if found:
                print(f'  {kind} {row["abbrev"]}: found "{found}" under the team page.')
                continue
            title = _ask(f"{kind} {row['abbrev']} folder title (blank to skip): ")
            if title:
                pages.append((kind, row["abbrev"], title))
    if pages:
        args.confluence_pages = pages


def _confluence_login(text, args):
    """`(wiki url, email, token)` from the flags, then the jira block."""
    import yaml
    loaded = yaml.safe_load(text) or {}
    jira = loaded.get("jira") if isinstance(loaded.get("jira"), dict) else {}
    site = getattr(args, "site", None)
    if site:
        wiki = site if str(site).startswith("http") else f"https://{site}.atlassian.net"
        wiki = wiki.rstrip("/")
        if not wiki.endswith("/wiki"):
            wiki += "/wiki"
    else:
        base = str(jira.get("base_url") or "").rstrip("/")
        wiki = (base + "/wiki") if _real(base) and not base.endswith("/wiki") else base
    email = getattr(args, "email", None) or (jira.get("email") if _real(jira.get("email")) else "")
    token = ""
    if getattr(args, "token_env", None):
        token = "${{ENV:{0}}}".format(args.token_env)
    elif getattr(args, "token", None):
        token = args.token
    elif _real(jira.get("api_token")):
        token = jira.get("api_token")
    return wiki, email, token


def _matched_folders(text, args):
    """`{(kind, abbrev): folder title}` found under the team page. Empty when offline."""
    import yaml
    from core import confluence_tree
    loaded = yaml.safe_load(text) or {}
    block = dict(loaded.get("confluence") or {}) if isinstance(loaded.get("confluence"), dict) else {}
    wiki, email, token = _confluence_login(text, args)
    for key, value in (("base_url", wiki), ("email", email), ("api_token", token)):
        if not _real(block.get(key)) and value:
            block[key] = value
    token = str(block.get("api_token") or "")
    if token.startswith("${ENV:") and token.endswith("}"):
        block["api_token"] = os.environ.get(token[6:-1], "")
    if getattr(args, "confluence_space", None) and not _real(block.get("space")):
        block["space"] = args.confluence_space
    if getattr(args, "confluence_team_page", None) and not (
            _real(block.get("team_page")) or _real(block.get("root_title"))):
        block["team_page"] = args.confluence_team_page
    if not all(_real(block.get(key)) for key in ("base_url", "email", "api_token")):
        return {}
    cfg = {"confluence": block,
           "products": [p for p in loaded.get("products") or [] if isinstance(p, dict)],
           "workstreams": [w for w in loaded.get("workstreams") or [] if isinstance(w, dict)]}
    if not confluence_tree.has_team_page(cfg):
        return {}
    out = {}
    try:
        if not confluence_tree.team_root_id(cfg):
            return {}
        print(f"  Space {confluence_tree.team_space(cfg)}; looking for folders under the team page.")
        for kind, rows, locate in (("product", cfg["products"], confluence_tree.locate_product),
                                   ("workstream", cfg["workstreams"], confluence_tree.locate_workstream)):
            for row in rows:
                if not row.get("abbrev") or not confluence_tree.can_match(row):
                    continue
                located = locate(cfg, row)
                if located.get("how") == "matched":
                    out[(kind, row["abbrev"])] = located.get("title") or ""
    except Exception as exc:                                  # noqa: BLE001
        print(f"  Could not read the team page yet: {explain(exc)}")
        return {}
    return out


def apply_confluence_settings(text, args):
    """Write a shared space, the team page, and folder titles when blank."""
    notes = []
    space = getattr(args, "confluence_space", None)
    root = getattr(args, "confluence_team_page", None)
    pages = getattr(args, "confluence_pages", None) or []
    if not (space or root or pages):
        return text, notes
    import yaml
    loaded = yaml.safe_load(text) or {}
    block = loaded.get("confluence") if isinstance(loaded.get("confluence"), dict) else {}
    wiki, email, token = _confluence_login(text, args)
    placeholders = {
        "base_url": ("https://<YOUR_ORG>.atlassian.net/wiki",),
        "email": ("<YOUR_LOGIN_EMAIL>",),
        "api_token": ("<YOUR_CONFLUENCE_API_TOKEN>",),
    }
    for key, value in (("base_url", wiki), ("email", email), ("api_token", token)):
        if not value:
            continue
        text, status = config_edit.set_scalar(
            text, "confluence", key, value, replace=placeholders[key])
        notes.append(f"confluence.{key} {status}")
    if space:
        text, status = config_edit.set_scalar(text, "confluence", "space", space)
        notes.append(f"confluence.space {status}")
    if root and _real(block.get("root_title")):
        notes.append("confluence.team_page kept (root_title is set)")
    elif root:
        text, status = config_edit.set_scalar(text, "confluence", "team_page", root)
        notes.append(f"confluence.team_page {status}")
    for kind, abbrev, title in pages:
        list_key = "products" if kind == "product" else "workstreams"
        text, status = config_edit.set_entry_scalar(
            text, list_key, abbrev, "confluence_page", title)
        notes.append(f"{list_key} {abbrev} confluence_page {status}")
    return text, notes


def _list_key(kind):
    return "products" if kind == "product" else "workstreams"


def _loaded(text):
    import yaml
    loaded = yaml.safe_load(text) or {}
    return loaded if isinstance(loaded, dict) else {}


def _row(loaded, kind, abbrev):
    for row in loaded.get(_list_key(kind)) or []:
        if isinstance(row, dict) and str(row.get("abbrev") or "").lower() == str(abbrev).lower():
            return row
    return None


def _locate_quiet(loaded, kind, row):
    """The folder for this entry, or {} when Confluence cannot be read."""
    from core import confluence_tree
    block = loaded.get("confluence") if isinstance(loaded.get("confluence"), dict) else {}
    if not all(_real(block.get(key)) for key in ("base_url", "email", "api_token")):
        return {}
    cfg = {
        "confluence": block,
        "products": [p for p in loaded.get("products") or [] if isinstance(p, dict)],
        "workstreams": [w for w in loaded.get("workstreams") or [] if isinstance(w, dict)],
    }
    try:
        if kind == "product":
            return confluence_tree.locate_product(cfg, row) or {}
        return confluence_tree.locate_workstream(cfg, row) or {}
    except Exception as exc:                                  # noqa: BLE001
        print(f"  Could not read Confluence ({explain(exc)}).")
        return {}


def plan_folder(row, located, located_without_space, space_is_team=False):
    """What to change for one product or workstream folder.

    `delete-space` drops `confluence_space` when that key makes the entry
    read the shared space and a folder is already named for it, or when a
    page title has to replace that whole-space read. `set-page` asks for
    `confluence_page`. A private space is left in place.
    """
    if row.get("confluence_cql"):
        return []
    if (row.get("confluence_space") and not located.get("ancestor_id")
            and located_without_space.get("ancestor_id")):
        return ["delete-space"]
    if located.get("ancestor_id") and not located.get("missing"):
        return []
    if not located and not located_without_space:
        return ["set-page"]
    actions = ["set-page"]
    if space_is_team and row.get("confluence_space"):
        actions.append("delete-space")
    return actions


def apply_folder_actions(text, kind, abbrev, actions, page_title):
    """Apply a folder plan. Returns (text, notes, preview)."""
    notes, preview = [], []
    list_key = _list_key(kind)
    if "delete-space" in actions:
        text, status = config_edit.delete_entry_scalar(
            text, list_key, abbrev, "confluence_space")
        notes.append(f"{list_key} {abbrev} confluence_space {status}")
        if status == "removed":
            preview.append(f"{list_key} {abbrev}: remove confluence_space")
    if "set-page" in actions and page_title:
        text, status = config_edit.set_entry_scalar(
            text, list_key, abbrev, "confluence_page", page_title, overwrite=True)
        notes.append(f"{list_key} {abbrev} confluence_page {status}")
        if status == "written":
            preview.append(f'{list_key} {abbrev} confluence_page: "{page_title}"')
    return text, notes, preview


def _confirm_write(args, preview):
    """True when the preview should be written. A pipe needs --yes."""
    if not preview:
        print("Nothing to write.")
        return False
    print("Would write:")
    for line in preview:
        print(f"  {line}")
    if getattr(args, "yes", False):
        return True
    if not _tty():
        print("Re-run with --yes to write this.")
        return False
    reply = _ask("Write this? [y/N] ")
    if reply.lower() in ("y", "yes"):
        return True
    print("Cancelled. Nothing was written.")
    return False


def _run_folder(args, dest, text):
    """Set one folder title, or remove a whole-space key, then return."""
    kind = "workstream" if getattr(args, "workstream", None) else "product"
    abbrev = getattr(args, "workstream", None) or getattr(args, "product", None)
    loaded = _loaded(text)
    row = _row(loaded, kind, abbrev)
    if row is None:
        sys.exit(f"No {kind} {abbrev}.")
    located = _locate_quiet(loaded, kind, row)
    trial = dict(row)
    trial.pop("confluence_space", None)
    without = _locate_quiet(loaded, kind, trial) if row.get("confluence_space") else {}
    shared = str((loaded.get("confluence") or {}).get("space") or "")
    own = str(row.get("confluence_space") or "")
    space_is_team = bool(own and shared and own.lower() == shared.lower())
    if located.get("space") and shared and str(located["space"]).lower() == shared.lower():
        space_is_team = True
    actions = plan_folder(row, located, without, space_is_team=space_is_team)
    if not actions and not getattr(args, "confluence_page", None):
        title = located.get("title") or abbrev
        print(f"{kind} {abbrev} already has a folder ({title}). Nothing to write.")
        return
    if getattr(args, "confluence_page", None):
        if "set-page" not in actions:
            actions.append("set-page")
    page = getattr(args, "confluence_page", None)
    if "set-page" in actions and not page:
        if not _tty():
            print(f"Pass the folder title:\n"
                  f"  pm setup --section confluence --{kind} {abbrev} "
                  f"--confluence-page \"Title\" --yes")
            return
        page = _ask(f"{kind} {abbrev} folder title (blank to skip): ")
        if not page:
            print("Skipped. Nothing was written.")
            return
    updated, notes, preview = apply_folder_actions(text, kind, abbrev, actions, page)
    if updated == text:
        print("Nothing to write.")
        for note in notes:
            print(f"  {note}")
        return
    if not _confirm_write(args, preview):
        return
    resources.save_settings(dest, updated, text)
    print(f"Updated {dest}")
    for note in notes:
        print(f"  {note}")


def _run_drop_type(args, dest, text):
    """Drop one rejected Confluence content type from the list that holds it."""
    name = str(getattr(args, "drop_content_type", "") or "").strip()
    if not name:
        return False
    updated, status, key = text, "absent", ""
    for key in ("content_types", "title_only_types"):
        updated, status = config_edit.drop_flow_item(text, "confluence", key, name)
        if status != "absent":
            break
    if status == "refused":
        sys.exit(f"confluence.content_types would be empty. Leave {name} or "
                 f"set another type first.")
    if status == "missing":
        sys.exit("No confluence: block to edit.")
    if status == "absent":
        sys.exit(f"{name} is not in confluence.content_types or title_only_types.")
    preview = [f"confluence.{key}: drop {name}"]
    if not _confirm_write(args, preview):
        return True
    resources.save_settings(dest, updated, text)
    print(f"Updated {dest}")
    print(f"  confluence.{key} removed {name}")
    return True


def _register_lines(entry, indent="  "):
    def quoted(value):
        return '"' + str(value).replace('"', '\\"') + '"'

    lines = [f"{indent}- type: {entry['type']}",
             f"{indent}  name: {quoted(entry['name'])}"]
    if entry.get("space"):
        lines.append(f"{indent}  space: {quoted(entry['space'])}")
    if entry.get("page_id"):
        lines.append(f"{indent}  page_id: {quoted(entry['page_id'])}")
    if entry.get("title"):
        lines.append(f"{indent}  title: {quoted(entry['title'])}")
    if entry.get("under"):
        lines.append(f"{indent}  under: {quoted(entry['under'])}")
    if entry.get("product"):
        lines.append(f"{indent}  product: {entry['product']}")
    if entry.get("workstream"):
        lines.append(f"{indent}  workstream: {entry['workstream']}")
    return lines


def _register_from_args(args):
    scope_product = getattr(args, "product", None)
    scope_stream = getattr(args, "workstream", None)
    if scope_product and scope_stream:
        sys.exit("A register sets product or workstream, not both.")
    return {
        "type": (getattr(args, "register_type", None) or "").strip().lower(),
        "name": (getattr(args, "register_name", None) or "").strip(),
        "title": (getattr(args, "register_title", None) or "").strip(),
        "under": (getattr(args, "under", None) or "").strip(),
        "page_id": str(getattr(args, "page_id", None) or "").strip(),
        "product": (scope_product or "").strip(),
        "workstream": (scope_stream or "").strip(),
    }


def _scope_field(text, abbrev):
    """`workstream` or `product`, matching an abbrev already in the config."""
    loaded = _loaded(text)
    target = str(abbrev).lower()
    for row in loaded.get("workstreams") or []:
        if isinstance(row, dict) and str(row.get("abbrev") or "").lower() == target:
            return "workstream"
    return "product"


def _known_register(text, entry):
    """Copy type and scope from a register with this name. Page fields stay blank."""
    if not entry["name"]:
        return
    loaded = _loaded(text)
    for reg in loaded.get("registers") or []:
        if not isinstance(reg, dict):
            continue
        if str(reg.get("name") or "").lower() != entry["name"].lower():
            continue
        if not entry["type"] and reg.get("type"):
            entry["type"] = str(reg["type"])
        if not entry["product"] and reg.get("product"):
            entry["product"] = str(reg["product"])
        if not entry["workstream"] and reg.get("workstream"):
            entry["workstream"] = str(reg["workstream"])
        return


def _ask_register(text, entry):
    """Fill a blank register from prompts. An empty type leaves registers off."""
    if not entry["type"]:
        entry["type"] = _ask("Type (decision, risk, or adr, blank to skip): ").lower()
    if not entry["type"]:
        return False
    if not entry["name"]:
        entry["name"] = _ask("Name: ")
    _known_register(text, entry)
    if not entry["page_id"] and not entry["title"]:
        entry["page_id"] = _ask("Page id (blank to use a title): ")
    if not entry["page_id"] and not entry["title"]:
        entry["title"] = _ask("Title: ")
    if entry["title"] and not entry["under"]:
        entry["under"] = _ask("Page it sits under (blank if the title is unique): ")
    if not entry["product"] and not entry["workstream"]:
        scope = _ask("Product or workstream abbrev (blank for the portfolio): ")
        if scope:
            entry[_scope_field(text, scope)] = scope
    return True


def apply_register(text, entry):
    """Add a register, or fill page_id / title / under on one with the same name.

    Returns (text, notes, preview).
    """
    from core import config as config_core
    notes, preview = [], []
    loaded = _loaded(text)
    existing = [reg for reg in loaded.get("registers") or []
                if isinstance(reg, dict)
                and str(reg.get("name") or "").lower() == entry["name"].lower()]
    if existing:
        updated = text
        for field in ("page_id", "title", "under", "type"):
            if not entry.get(field):
                continue
            updated, status = config_edit.set_named_scalar(
                updated, "registers", entry["name"], field, entry[field], overwrite=True)
            notes.append(f"registers {entry['name']} {field} {status}")
            if status == "written":
                preview.append(f"registers {entry['name']} {field}: {entry[field]}")
        if entry.get("product") or entry.get("workstream"):
            field = "product" if entry.get("product") else "workstream"
            updated, status = config_edit.set_named_scalar(
                updated, "registers", entry["name"], field, entry[field], overwrite=True)
            notes.append(f"registers {entry['name']} {field} {status}")
            if status == "written":
                preview.append(f"registers {entry['name']} {field}: {entry[field]}")
    else:
        updated = config_edit.append_mapping(
            text, "registers", _register_lines(entry), create=True, before_key="prompts")
        notes.append(f"registers {entry['name']} added")
        preview.extend(_register_lines(entry))
    check = _loaded(updated)
    config_core._validate_registers(check)
    return updated, notes, preview


def _register_usage():
    return (
        "Registers are optional. Leave them off, or pass:\n"
        "  pm setup --section registers --register-type risk "
        "--register-name \"IP risks\" --register-title Risks "
        "--under \"Integration Platform\" --product IP --yes\n"
        "  pm setup --section registers --register-type adr "
        "--register-name ADRs --page-id 234567 --workstream SDX --yes"
    )


def _run_registers(args, dest, text):
    entry = _register_from_args(args)
    _known_register(text, entry)
    incomplete = not entry["type"] or not entry["name"] or not (entry["page_id"] or entry["title"])
    if _tty() and not getattr(args, "yes", False) and incomplete:
        if not entry["type"] and not entry["name"]:
            print("Registers are optional. Leave the first prompt blank to keep them off.")
        if not _ask_register(text, entry):
            print("Left registers unchanged.")
            return
    if not entry["type"] or not entry["name"] or not (entry["page_id"] or entry["title"]):
        print(_register_usage())
        return
    if entry["type"] not in ("decision", "risk", "adr"):
        sys.exit("Register type must be decision, risk, or adr.")
    try:
        updated, notes, preview = apply_register(text, entry)
    except Exception as exc:                                  # noqa: BLE001
        sys.exit(f"Could not write the register: {explain(exc)}")
    if updated == text:
        print("Nothing to write.")
        for note in notes:
            print(f"  {note}")
        return
    if not _confirm_write(args, preview):
        return
    resources.save_settings(dest, updated, text)
    print(f"Updated {dest}")
    for note in notes:
        print(f"  {note}")


def _catalog(text):
    from core import config_template as ct
    cfg = ct.load(text)
    settings = local_models.settings(cfg)
    current = cfg.get("model") or {}
    rows = []
    if current.get("endpoint"):
        rows.append(dict(name="Current", endpoint=current["endpoint"], api_key=current.get("api_key")))
    rows.extend(settings["endpoints"])
    endpoints = {}
    for row in rows:
        if not isinstance(row, dict) or not row.get("endpoint"):
            continue
        base = sources.models_url(str(row["endpoint"])).removesuffix("/models")
        if not local_models.local_base(base):
            continue
        if base == "http://127.0.0.1:13305/api/v1":
            # Old catalogues predate the shorter Lemonade base path.
            endpoints.setdefault(local_models.LEMONADE, dict(name="Lemonade", endpoint=local_models.LEMONADE))
        endpoints.setdefault(base, dict(name=row.get("name") or base, endpoint=base,
                                        api_key=row.get("api_key") or ""))
    return list(endpoints.values()), settings["recommendations"]


def _print_scan(found, hw, recommendations, current):
    def memory(value):
        return f"{value:.1f} GiB" if value is not None else "unknown"

    print(f"{hw['system']} {hw['arch']} | RAM {memory(hw['ram'])} | available {memory(hw['free'])}")
    print("GPU and memory", ", ".join(hw["gpus"]) or "unknown")
    print("AMD NPU", hw["npu"] or "unknown")
    if current.get("name"):
        print("Current chat model", current["name"], "(keep it if it works)")
    if not found:
        print("No local server answered.")
    else:
        print("Local servers and installed models. Listing does not test generation.")
    for number, provider in enumerate(found, 1):
        print(f"  {number}  {provider['name']}  {provider['endpoint']}")
        models = provider["models"]
        oversized = provider.get("oversized", [])
        eligible = [name for name in models if name not in oversized]
        preferred, note = local_models.suggest(eligible, recommendations, hw)
        selected = local_models.chat_url(provider["endpoint"]) == current.get("endpoint")
        if note:
            print("    " + note)
        for name in models:
            label = "(recommended)" if name == preferred else ""
            if selected and current.get("name") == name:
                label = "(current)"
            if name in oversized or ("qwen4" in name.lower() and "bf16" in name.lower()):
                label += " (large build, check memory separately)"
            print("    Chat", name, label)
        for name in provider.get("embeddings", []):
            print("    Embedding", name)
    print(f"For a new installation, consider {hw['preferred']} if supported.")
    print("Keep an approved working model first. On tight memory choose a small model or stay factual.")
    print("Use only approved local models. Check for remote routing in the server.")


def _number(raw, options):
    while raw:
        if raw.isdecimal() and len(raw) <= 5 and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        print("That number is not in the list. Nothing saved.")
        if not options or not (_tty() and sys.stdout.isatty()):
            break
        raw = _ask("Choose a listed number or press Enter to go back: ")
    return None


def _offer_install():
    print("1  Ollama\n2  Lemonade Server")
    kind = _number(_ask("Server to install (Enter cancels): "), ["ollama", "lemonade"])
    if not kind:
        return False
    plan = local_models.installer(kind)
    print(plan["display"])
    print(plan["docs"])
    if not plan["command"]:
        print("Check the installer size and disk space first. Runtimes can take several GB.")
        print(plan["after"])
        return False
    print("The server and runtime can take several GB. Check free disk space and installation permissions.")
    print("Model downloads require separate approval.")
    if _ask("Type yes to run this official installer: ").lower() != "yes":
        print("Did not install a local server.")
        return False
    try:
        code = local_models.run_install(plan)
    except OSError:
        code = 1
    if code:
        print("Installation failed. Check permissions and follow the provider instructions.")
    print(plan["after"])
    return code == 0


def _select_model(provider, hw, embeddings):
    installed = provider.get("embeddings" if embeddings else "models", [])
    choices = [(name, None) for name in installed]
    choices.extend((name, size) for name, size in local_models.downloads(provider, hw, embeddings)
                   if name not in installed and name + ":latest" not in installed)
    if not choices:
        print("No matching local model. Settings unchanged. Start one in the server and choose Local AI again.")
        return
    print("Choose an embedding model for retrieval." if embeddings else "Choose a chat model for drafting.")
    for i, (name, size) in enumerate(choices, 1):
        detail = f"download about {size} GB" if size else "installed"
        if i == 1 and not installed:
            detail += " (suggested download)"
        print(f"  {i}  {name}  {detail}")
    chosen = _number(_ask("Model number (Enter cancels): "), choices)
    if not chosen:
        return
    name, size = chosen
    if not size:
        return name
    print(f"Download {name} from the provider registry to this computer, about {size} GB.")
    print("Allow at least that much disk plus temporary space. Runtime and context need extra memory.")
    if "lowmem" in name.lower():
        print("LowMem still needs about 16 GB available for full speed, including CPU work.")
    if _ask("Type yes to download now: ").lower() != "yes":
        print("Download cancelled.")
        return
    print("Downloading. Large models may take a long time. Check the server for progress.", flush=True)
    try:
        local_models.pull(provider, name, hw, embeddings)
        scanned = local_models.probe([provider])
        if scanned:
            for model in scanned[0].get("embeddings" if embeddings else "models", []):
                if model in (name, name + ":latest"):
                    return model
    except (OSError, ValueError):
        pass
    print("Download unconfirmed. Check the server and free space before repeating setup.")


def _model_settings(text, values):
    """Preview and replace the selection together, including any key change."""
    from core import config_template as ct
    updated = text
    for key, value in values.items():
        section, field = key.split(".")
        path = (section, field)
        if not migrations.has_top_level(updated, section):
            updated = migrations.insert_missing_block(updated, section, [], before_key="jira")
        updated = ct.set_value(updated, path, value) or ct.add_key(updated, path, value)
        if not updated or ct.lookup(ct.load(updated), path) != ("yes", value):
            print("Could not safely edit this layout. Settings unchanged. Check", key)
            return text
        print(" ", key, ct.shown(value, path) if field != "api_key" else ("set" if value else "cleared"))
    if _ask("Type yes to save these settings: ").lower() == "yes":
        return updated
    print("Settings unchanged. Any completed downloads remain installed.")
    return text


def _discover_models(text, interactive, guided=False):
    from core import config_template as ct
    endpoints, recommendations = _catalog(text)
    current = ct.load(text).get("model") or {}
    print("Checking local servers and hardware. No model will run.", flush=True)
    found = local_models.probe(endpoints)
    hw = local_models.hardware(found)
    _print_scan(found, hw, recommendations, current)
    if not interactive:
        print("Did not install a local server. Run pm setup --section model in a terminal to choose.")
        return text
    print("Enter keeps current settings. With no model, use pm report --facts and lexical search.")
    while True:
        retry = "R to scan again, " if guided else ""
        raw = _ask(f"Chat server number, E for embeddings, {retry}I to install a server, or OFF to disable inference: ").lower()
        if guided and raw == "r":
            found = local_models.probe(endpoints)
            hw = local_models.hardware(found)
            _print_scan(found, hw, recommendations, current)
            continue
        if guided and raw and not found and raw not in ("off", "i"):
            print("Start an approved server and choose R. Enter goes back. Settings unchanged.")
            continue
        break
    if raw == "off":
        print("Turn off chat and evidence embeddings. The chat key will be cleared.")
        return _model_settings(text, {"model.endpoint": "", "model.name": "", "model.api_key": "",
                                      "knowledge.allow_embeddings": False})
    if raw == "i":
        if not _offer_install():
            return text
        found = local_models.probe(endpoints)
        hw = local_models.hardware(found)
        _print_scan(found, hw, recommendations, current)
        if not found:
            return text
        raw = _ask("Chat server number or E for embeddings (Enter cancels): ").lower()
    embeddings = raw == "e"
    if embeddings and not found:
        print("Start an approved local embedding server and repeat setup.")
        return text
    if embeddings:
        raw = _ask("Embedding server number (Enter cancels): ")
    provider = _number(raw, found)
    if not provider:
        return text
    base = provider["endpoint"]
    if embeddings and ("localhost" in base or "/api/" in base or provider.get("api_key")):
        print("Use a private numeric loopback /v1 endpoint without a key for embeddings.")
        return text
    name = _select_model(provider, hw, embeddings)
    if not name:
        return text
    if embeddings:
        print("Hybrid search sends questions and authorized evidence to this local model.")
        print("It stores passage vectors locally. Enter keeps retrieval lexical.")
        enabled = _ask("Type yes only if authorized to enable evidence embeddings: ").lower() == "yes"
        return _model_settings(text, {"classification.endpoint": base + "/embeddings",
                                      "classification.model": name, "knowledge.allow_embeddings": enabled})
    endpoint = local_models.chat_url(base)
    if endpoint == current.get("endpoint") and name == current.get("name"):
        print("Already selected. Settings unchanged.")
        return text
    key = provider.get("api_key") or ""
    print("A provider switch uses only the selected server's key.")
    env = _ask("Optional key environment variable name (Enter uses the server's configured key): ")
    while env:
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env) and os.getenv(env, "").strip():
            key = "${ENV:" + env + "}"
            break
        print("Use an existing non-empty environment variable for the key. Settings unchanged.")
        if not guided:
            return text
        env = _ask("Retry the variable name or press Enter to cancel: ")
        if not env:
            return text
    values = {"model.endpoint": endpoint, "model.name": name, "model.api_key": key}
    if "qwen4" in name.lower() or "qwen3.5" in name.lower():
        print("Use the server's sampling profile. Your numeric tuning stays in the file.")
        values["model.server_sampling"] = True
    return _model_settings(text, values)


def run(args):
    if getattr(args, "guided", False) or getattr(args, "project_url", None) is not None:
        from commands import guided
        from core import progress
        with progress.running():
            guided.run(args, _dest(args))
        return
    section = getattr(args, "section", None)
    interactive = _tty() and not getattr(args, "yes", False)
    if getattr(args, "all", False) and not getattr(args, "review", False):
        sys.exit("--all goes with --review:  pm setup --review --all")
    if getattr(args, "review", False):
        if section:
            sys.exit("Choose one of --review or --section.")
        from commands import setup_review
        setup_review.run(args, _dest(args), interactive)
        return
    if not interactive and not any([
            getattr(args, "site", None), getattr(args, "email", None),
            getattr(args, "token_env", None), getattr(args, "token", None),
            getattr(args, "project", None), getattr(args, "model_endpoint", None),
            getattr(args, "model_name", None),
            getattr(args, "model_api_key", None),
            getattr(args, "model_api_key_env", None),
            getattr(args, "confluence_space", None),
            getattr(args, "confluence_team_page", None),
            section]):
        sys.exit(_flags_help())

    dest = _dest(args)
    # Preview a first model scan without creating settings or a review record.
    preview = section == "model" and not os.path.exists(dest)
    if not preview and not os.path.exists(dest):
        init_cmd.run(type("A", (), {"path": dest, "force": False})())
    original = text = _read(migrations.bundled_template_path() if preview else dest)
    if section == "registers":
        _run_registers(args, dest, text)
        return
    if getattr(args, "drop_content_type", None):
        _run_drop_type(args, dest, text)
        return
    if section == "confluence" and (getattr(args, "workstream", None)
                                    or getattr(args, "product", None)):
        if getattr(args, "workstream", None) and getattr(args, "product", None):
            sys.exit("Pass --workstream or --product, not both.")
        _run_folder(args, dest, text)
        return
    ask_jira = section in (None, "jira", "workstreams", "confluence")
    if interactive and ask_jira and getattr(args, "open_browser", True):
        from core import config_template
        saved = config_template.load(text).get("jira") or {}
        needs_site = not saved.get("base_url") or saved["base_url"] == _JIRA_STARTER["base_url"]
        needs_token = not saved.get("api_token") or saved["api_token"] == _JIRA_STARTER["api_token"]
        if needs_site and not getattr(args, "site", None):
            args.site = _ask("Jira site name (such as juniper): ")
        if needs_site or needs_token:
            site = (args.site or "") if needs_site else saved["base_url"]
            if not site:
                sys.exit("A Jira site is needed. Use pm setup --guided to connect a project.")
            url = site if site.startswith("http") else f"https://{site}.atlassian.net"
            from urllib.parse import urlsplit
            try:
                origin = urlsplit(url)
                if (origin.scheme != "https" or not origin.hostname or origin.username is not None
                        or origin.query or origin.fragment or "\\" in url or not url.isprintable()):
                    raise ValueError
            except ValueError:
                sys.exit("Check the HTTPS Jira site address before entering credentials.")
            if _ask(f"Use https://{origin.netloc} for Jira sign-in? [y/N] ").lower() not in ("y", "yes"):
                print("Stopped before sign-in.")
                return
        if needs_token and not (getattr(args, "token_env", None) or getattr(args, "token", None)):
            print(f"Opening the API token page:\n  {TOKEN_PAGE}")
            try:
                webbrowser.open(TOKEN_PAGE)
            except OSError as exc:
                print(f"Could not open a browser ({explain(exc)}). Open that page yourself.")
            env_name = _ask("Env var for the token (blank to paste it): ")
            if env_name:
                args.token_env = env_name
            else:
                from commands import credentials
                args.token = credentials.hidden("API token (saved locally in plain text): ")
        if not _real(saved.get("email")) and not getattr(args, "email", None):
            args.email = _ask("Atlassian email: ")

    discover = section == "model" or (interactive and section is None)
    if discover:
        text = _discover_models(text, interactive and not any(
            getattr(args, k, None) for k in ("model_endpoint", "model_name", "model_api_key", "model_api_key_env")))

    if interactive and section in (None, "confluence"):
        _ask_confluence(text, args)

    text, notes = apply_known(text, args)
    if section == "model" and text == original:
        for note in notes:
            print(note)
        print("No settings changed.")
        return
    if preview:
        if os.path.exists(dest):
            sys.exit("A config appeared during setup. Check it and repeat setup.")
        init_cmd.run(type("A", (), {"path": dest, "force": False})())
    resources.save_settings(dest, text, original)
    print(f"Updated {dest}")
    for note in notes:
        print(f"  {note}")

    if getattr(args, "project", None) or (interactive and section in (None, "jira", "workstreams")):
        try:
            jira = _jira_cfg(dest)
            if jira["base_url"] and jira["api_token"]:
                me = sources.fetch_myself(jira)
                print(f"  Jira says hello, {me.get('displayName') or 'there'}.")
                if not jira["project"]:
                    projects = sources.fetch_projects(jira)
                    shown = ", ".join(p["key"] for p in projects[:12])
                    print(f"  Projects you can see: {shown}")
        except Exception as exc:                              # noqa: BLE001
            print(f"  Could not verify Jira yet: {explain(exc)}")

    if not discover and getattr(args, "model_endpoint", None):
        endpoint = getattr(args, "model_endpoint", None) or ""
        key_env = getattr(args, "model_api_key_env", None)
        if key_env:
            key = os.environ.get(key_env, "")
        else:
            key = local_models.expand_secret(getattr(args, "model_api_key", None))
        if endpoint:
            try:
                ids = sources.fetch_model_ids(endpoint, api_key=key)
                print("  Models: " + ", ".join(ids[:12]))
            except Exception as exc:                          # noqa: BLE001
                print(f"  Could not list models: {explain(exc)}")

    print("Next: pm doctor")
    if section:
        print(f"Section: {section}")
    if section == "confluence" and not interactive \
            and not getattr(args, "confluence_space", None) \
            and not getattr(args, "confluence_team_page", None) \
            and not getattr(args, "confluence_pages", None):
        print(_confluence_hint())
