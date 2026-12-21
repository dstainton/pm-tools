"""`pm doctor` — verify the setup, and name the fix when something is wrong.

  pm doctor
  pm doctor --discover-fields

Checks, in order: the config, Jira credentials, every product/workstream
project, the custom-field IDs lint depends on, membership (including
unclaimed work), the project's status list, the local model, both
caches (Jira fetches and model replies), Confluence folders, and registers.

`--discover-fields` lists fields whose names look like story points, start
date, acceptance criteria or Epic Link, and prints a YAML snippet.
`--discover-fields --yes` writes a blank field ID. It does not replace one
that is already set.
"""

from contextvars import ContextVar
from core import resources, next_steps
from core.diagnostics import classify, explain
import os
import re
import sys

from core import cache as cache_core
from core import model_cache
from core import statuses as status_core
from core import config_edit
from core import filters
from core import queries
from core import migrations
from core import model as model_core
from core import products as product_core
from core import sources
from core import workstreams as ws_core


_fixes = []
_profile = ContextVar("doctor_profile", default=None)


def reset_fixes():
    """Drop commands recorded by an earlier check. `run` calls this."""
    _fixes.clear()


def _remember(command):
    if command and command not in _fixes:
        _fixes.append(command)


def _example(operation):
    cfg = _profile.get() or {}
    if not cfg.get("learn_commands", True):
        return None
    return next_steps.command(cfg, operation)


def _status_line(label, detail, status, fix="", note=""):
    """Keep the status word in column 66. A long path wraps underneath.

    `fix` is the command for a warn or FAIL. `note` is a sentence when the
    finding is not a setting this command should write.
    """
    detail = " ".join(str(detail or "").split())
    if len(detail) <= 48:
        print(f"  {label:<16}{detail:<48} {status}")
    else:
        print(f"  {label:<16}{'':<48} {status}")
        print(f"  {'':<16}{detail}")
    if status in ("warn", "FAIL") and fix:
        if fix.startswith("pm "):
            fix = _example(fix[3:])
            if not fix:
                print("Check this setting in the same profile and folder.")
                return
        print(f"  {'':<16}Run: {fix}")
        _remember(fix)
        if status == "FAIL":
            _fixes.remove(fix)
            _fixes.insert(0, fix)
    elif note:
        print(f"  {'':<16}{note}")


def _ok(label, detail):
    _status_line(label, detail, "ok")
    return 0


def _warn(label, detail, fix="", note=""):
    _status_line(label, detail, "warn", fix=fix, note=note)
    return 0


def _fail(label, detail, fix="", note=""):
    _status_line(label, detail, "FAIL", fix=fix, note=note)
    return 1


def _print_fixes():
    if not _fixes:
        return
    print("")
    print("To address these:")
    for command in _fixes:
        print(f"  {command}")


def _projects_in_play(cfg):
    """Unique Jira project keys the current workstreams will query."""
    keys = []
    seen = set()
    for ws in cfg.get("_workstreams") or cfg.get("workstreams") or []:
        project = ws_core.project_of(cfg, ws)
        if project and project not in seen:
            seen.add(project)
            keys.append(project)
    for product in product_core.listed_products(cfg):
        project = product.get("project")
        if project and project not in seen:
            seen.add(project)
            keys.append(project)
    default = (cfg.get("jira") or {}).get("project")
    if default and default not in seen:
        keys.append(default)
    return keys


def _field_by_id(fields, field_id):
    if not field_id:
        return None
    for field in fields:
        if field.get("id") == field_id:
            return field
    return None


def _check_version(cfg):
    try:
        installed = migrations.template_version()
    except OSError:
        return _warn("config version", "bundled template is missing")
    have = cfg.get("config_version")
    if not isinstance(have, int):
        have = 0
    if have < installed:
        return _fail("config version", f"{have} is behind {installed}",
                     fix="pm update --config-only")
    return _ok("config version", str(have))


def _check_config(cfg):
    path = cfg.get("_config_path") or "(unknown)"
    n_products = len(product_core.listed_products(cfg))
    n_streams = len(cfg.get("workstreams") or [])
    detail = f"{path} ({cfg.get('_selection', 'selected')}) — {n_products} product(s), {n_streams} workstream(s)"
    return _ok("config", detail)


def _check_jira(cfg):
    try:
        me = sources.fetch_myself(cfg["jira"])
    except Exception as err:                       # noqa: BLE001
        from commands import credentials
        cause = classify(err)
        if cause == "login":
            advice = credentials.advice(err) + " Choose Manage sign-ins to check or restore access."
        elif cause in ("denied", "missing"):
            advice = "Confirm the site and your permissions with the Jira administrator."
        else:
            advice = "Check network access and Jira service status, then retry."
        return _fail("jira", f"cannot connect ({explain(err)})", note=advice), None
    name = me.get("displayName") or me.get("emailAddress") or "connected"
    return _ok("jira", f"connected as {name}"), me


def _check_projects(cfg):
    problems = 0
    bits = []
    for project in _projects_in_play(cfg):
        try:
            sources.fetch_project(cfg["jira"], project)
            bits.append(f"{project} ok")
        except Exception as err:                   # noqa: BLE001
            bits.append(f"{project} unchecked. {explain(err)}")
            problems += 1
    detail = " · ".join(bits) if bits else "(no project configured)"
    if problems:
        return _fail("projects", detail, note="Check the project key and access, then retry in guided Doctor.")
    return _ok("projects", detail)


def _check_custom_fields(cfg, fields):
    jira = cfg.get("jira") or {}
    problems = 0
    first = True
    pairs = [
        ("story points", jira.get("story_points_field"), bool(jira.get("story_points_field"))),
        ("start date", jira.get("start_date_field"), False),
        ("acceptance criteria", jira.get("acceptance_criteria_field"), False),
        ("epic / parent", jira.get("epic_link_field") or "parent", False),
    ]

    def emit(fn, detail, fix=""):
        nonlocal first, problems
        label = "custom fields" if first else ""
        first = False
        problems += fn(label, detail, fix=fix) if fix else fn(label, detail)

    for name, field_id, required in pairs:
        fix = "" if field_id == "parent" else "pm doctor --discover-fields"
        if not field_id:
            emit(_fail if required else _warn, f"{name} (not configured)", fix=fix)
            continue
        if field_id == "parent" or _field_by_id(fields, field_id):
            emit(_ok, f"{name} {field_id}")
            continue
        emit(_fail if required else _warn, f"{name} {field_id}  MISSING", fix=fix)
    return problems


def _membership_jql(cfg, ws):
    if not ws_core.uses_component_scope(cfg, ws):
        return ws_core.scope_jql(cfg, ws, "lint")
    base = ws_core.membership_jql(cfg, ws, "everything")
    if not base:
        return None
    return queries.render(cfg, "doctor.membership_open", base=base)


def _check_membership(cfg):
    streams = cfg.get("_workstreams") or cfg.get("workstreams") or []
    bits = []
    claimed = set()
    jira = dict(cfg["jira"], _require_complete_keys=True)
    jira.pop("_fetch_cache", None)
    problems = 0
    for product, group in product_core.group_workstreams(cfg, streams):
        members = set()
        for ws in group:
            jql = _membership_jql(cfg, ws)
            if not jql:
                continue
            try:
                keys = sources.fetch_jira_keys(jira, jql)
            except Exception as err:               # noqa: BLE001
                bits.append(f"{ws.get('abbrev')} ERR")
                problems += 1
                _ = err
                continue
            claimed.update(keys)
            members.update(keys)
        bits.append(f"{product.get('abbrev')} {len(members)} unique")

    unclaimed = 0
    for project in _projects_in_play(cfg):
        jql = queries.render(cfg, "coverage.open_in_project", project=project)
        try:
            keys = set(sources.fetch_jira_keys(jira, jql))
        except Exception:
            problems += 1
            bits.append(f"{project} unknown")
            continue
        unclaimed += len(keys - claimed)

    if problems:
        return _fail("membership", "Incomplete counts. " + " · ".join(bits), fix="pm workstreams check")
    bits.append(f"{len(claimed)} unique overall")
    if unclaimed:
        bits.append(f"unclaimed {unclaimed}")
        _warn("membership", " · ".join(bits), fix="pm coverage")
        return problems
    return _ok("membership", " · ".join(bits) or "no workstreams")


def _check_model(cfg):
    if "model" in cfg.get("_unavailable", {}):
        return _fail("model", "Local AI sign-in unavailable. Choose Manage sign-ins to restore it.")
    model_cfg = cfg.get("model") or {}
    if model_cfg.get("enabled") is False or model_cfg.get("endpoint") == "" and not model_cfg.get("name"):
        return _ok("model", "Optional chat off. Choose Local AI in settings to enable it.")
    if model_cfg.get("endpoint") and not model_cfg.get("name"):
        return _warn("model", "choose an installed chat model", fix="pm setup --section model")
    if not model_cfg.get("endpoint"):
        return _warn("model", "no model.endpoint configured",
                     fix="pm setup --section model")
    try:
        timeout = min(30, float(model_cfg.get("timeout", 30)))
        if timeout <= 0:
            raise ValueError
    except (ValueError, TypeError):
        return _warn("model", "Check model.timeout. Use a positive number of seconds.")
    ok, detail = model_core.ping(dict(model_cfg, timeout=timeout))
    name = model_cfg.get("name") or "model"
    text = f"{name} {detail}"
    return _ok("model", text) if ok else _warn(
        "model", text, fix="pm setup --section model")


def _check_cache(cfg):
    path, count, state = cache_core.status_line(cfg)
    detail = f"{path}, {count} entries, {state}"
    model_path, model_count, model_state = model_cache.status_line(
        cfg.get("model") or {})
    if model_path:
        detail += f"; model {model_count} {model_state}"
    if state == "disabled":
        return _warn(
            "cache", detail,
            note="Set cache.enabled: true to turn it back on. This check does not write it.")
    return _ok("cache", detail)


def _check_statuses(cfg):
    """How many statuses resolved to a category, and where we fell back."""
    projects = _projects_in_play(cfg)
    if not projects:
        return _ok("statuses", "no projects")
    bits = []
    fallback = 0
    for project in projects:
        _index, detail = status_core.load_index(cfg["jira"], project)
        if detail.startswith("unavailable"):
            fallback += 1
            bits.append(f"{project} name fallback")
        else:
            bits.append(f"{project} {detail}")
    text = " · ".join(bits)
    if fallback:
        return _warn("statuses", text + " — nothing to write", fix="pm doctor")
    return _ok("statuses", text)


FIELD_HINTS = (
    ("story_points_field", re.compile(r"story\s*point", re.I)),
    ("start_date_field", re.compile(r"start\s*date", re.I)),
    ("acceptance_criteria_field", re.compile(r"acceptance\s*criteria", re.I)),
    ("epic_link_field", re.compile(r"epic\s*link", re.I)),
)


def _discover_fields(cfg, fields, write):
    print("\nField discovery:\n")
    suggested = {}
    for key, pattern in FIELD_HINTS:
        if key == "epic_link_field":
            continue
        matches = [f for f in fields if pattern.search(f.get("name") or "")]
        print(f"  {key}:")
        if not matches:
            print("    (none whose name looks like it)")
            continue
        for field in matches[:8]:
            print(f"    {field.get('id')}    {field.get('name')}")
        suggested[key] = matches[0].get("id")
    if suggested:
        print("\n  Suggested snippet:")
        for key, value in suggested.items():
            print(f'    {key}: "{value}"')
    print("\n  Current Jira Cloud hierarchy uses parent, not Epic Link.")
    print('  Leave epic_link_field: "parent" unless you still need the legacy field.')
    if not suggested:
        return
    path = cfg.get("_config_path")
    if not path or not os.path.exists(path):
        print("\n  No config file to update.")
        return
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    preview = text
    notes = []
    for key, value in suggested.items():
        preview, status = config_edit.set_jira_field_if_blank(preview, key, value)
        if status == "written":
            notes.append(f"{key} -> {value}")
        elif status == "kept":
            notes.append(f"{key} already set; left unchanged")
    for note in notes:
        print(f"  {note}")
    if not write:
        print("\n  Nothing was written. Re-run with --yes to fill blank IDs.")
        return
    if preview == text:
        print("\n  No blank field IDs to write.")
        return
    resources.save_settings(path, preview, text, cfg.get("_revision"))
    print(f"\n  Wrote blank field IDs in {path}.")


def _prompt_report(cfg, only=None):
    """Print prompt sources. Returns 1 when an id is unknown."""
    from core import prompts
    if only and only != "all":
        if only not in prompts.PROMPTS:
            print(f"Unknown prompt {only}. Known: {', '.join(sorted(prompts.PROMPTS))}",
                  file=sys.stderr)
            return 1
        entry = prompts.PROMPTS[only]
        record = prompts.effective(cfg, only)
        print(record["text"], end="" if record["text"].endswith("\n") else "\n")
        print(f"source: {prompts.source(cfg, only)}", file=sys.stderr)
        print(entry["explain"], file=sys.stderr)
        names = prompts._known(entry)
        print("placeholders: " + ", ".join(sorted(names)), file=sys.stderr)
        if record["source"] != "built-in":
            print("Built-in:", file=sys.stderr)
            print(entry["text"], file=sys.stderr)
        return 0
    print("Prompts (built-in unless marked)")
    for prompt_id, entry in prompts.PROMPTS.items():
        record = prompts.effective(cfg, prompt_id)
        mark = record["source"]
        if record["parts"]:
            mark = f"{record['source']} ({', '.join(record['parts'])})"
        print(f"  {prompt_id:<22} {mark:<28} {entry['used_by']}")
        based = record.get("based_on")
        replaced = "text" in record["parts"] or "file" in record["parts"]
        if replaced and (based is None or based < entry["version"]):
            shown = "unset" if based is None else based
            print(f"                        ! the built-in prompt changed "
                  f"(version {entry['version']}) since this override "
                  f"(based_on {shown}). Compare: pm doctor --prompts {prompt_id}")
    return 0


def _query_report(cfg, only=None):
    from core import queries, workstreams
    if only and only != "all":
        if only not in queries.QUERIES and only not in (cfg.get("_queries") or {}):
            print(f"Unknown query {only}.", file=sys.stderr)
            return 1
        print(queries.template(cfg, only))
        return 0
    print("Queries (built-in unless marked)")
    texts = cfg.get("_queries") or {}
    for qid in sorted(texts):
        origin = queries.source(cfg, qid)
        print(f"  {qid:<28} {origin:<10} {texts[qid]}")
    for ws in cfg.get("_workstreams") or []:
        print(ws.get("abbrev") or ws.get("name"))
        from core import filters
        for scope_name in sorted(filters.SCOPE_INCLUDES):
            try:
                jql = workstreams.scope_jql(cfg, ws, scope_name)
                count = sources.approximate_count(cfg["jira"], jql) if jql else 0
                print(f"  {scope_name} scope          ok   {count} issues")
            except Exception as err:  # noqa: BLE001
                print(f"  {scope_name} scope          FAIL  {explain(err)}")
    return 0


def _shell_arg(value):
    text = str(value)
    if not text or re.search(r"[\s\"']", text):
        return '"' + text.replace('"', '\\"') + '"'
    return text


def _check_optional_sources(cfg):
    from core import confluence_tree
    block = cfg.get("confluence") or {}
    scoped = any(row.get(key) for kind in ("products", "workstreams")
                 for row in cfg.get(kind) or []
                 for key in ("confluence_space", "confluence_page", "confluence_page_id", "confluence_cql"))
    configured = cfg.get("registers") or block.get("scopes") or scoped or confluence_tree.has_team_page(cfg) or block.get("space")
    if not configured and not any(block.get(key) for key in ("base_url", "email", "api_token")):
        return 0
    if not all(block.get(key) for key in ("base_url", "email", "api_token")):
        return _fail("confluence", "Missing Confluence site, email or token for configured sources",
                     fix="pm setup --section confluence")
    if not configured:
        try:
            sources.fetch_confluence_spaces(block)
        except Exception as error:
            from commands import credentials
            return _fail("confluence", credentials.advice(error), fix="pm doctor --guided",
                         note="Choose s to check or restore sign-in.")
        return _ok("confluence", "Login verified. No documentation or registers selected")
    if block.get("scopes"):
        from core import discovery_inventory, knowledge
        clean = knowledge._uncached(cfg)
        for i, entry in enumerate(discovery_inventory._scopes(clean), 1):
            try:
                if entry["type"] == "space":
                    if not sources.find_confluence_space(clean, entry["space"]):
                        raise ValueError
                else:
                    binding, page = discovery_inventory._resolve(clean, entry)
                    if (str(page["id"]) != binding["root_id"] or page.get("status", "current") != "current"
                            or not (page.get("space") or {}).get("key")):
                        raise ValueError
            except Exception as error:
                return _fail("Confluence scope", f"Root {i} could not be verified. {explain(error)}",
                             fix="pm doctor --guided")
    if block.get("space") and not confluence_tree.has_team_page(cfg):
        try:
            if not sources.find_confluence_space(cfg, block["space"]):
                return _fail("confluence", "Configured space not found", fix="pm setup --section confluence")
        except Exception:
            return _fail("confluence", "Cannot check configured space", fix="pm setup --section confluence")
    try:
        problems = _check_confluence(cfg)
    except Exception:
        problems = _fail("confluence", "Cannot locate configured documentation. Check access and settings",
                         fix="pm setup --section confluence")
    if cfg.get("registers"):
        problems += _check_registers(cfg)
    return problems


def _page_accessible(cfg, page_id, space):
    try:
        page = sources.fetch_confluence_page(cfg, page_id)
        return (bool(page) and str(page.get("id")) == str(page_id)
                and (page.get("space") or {}).get("key") == space)
    except Exception:
        return False


def _check_confluence(cfg):
    import datetime as dt
    from core import confluence_tree, filters, pages
    team = _check_team_page(cfg)
    problems = int(confluence_tree.has_team_page(cfg) and not team)
    for ws in cfg.get("workstreams") or []:
        abbrev = ws.get("abbrev") or "?"
        folder = f"pm setup --section confluence --workstream {_shell_arg(abbrev)}"
        located = confluence_tree.locate_workstream(cfg, ws)
        space = located.get("space") or ""
        page_id = ws.get("confluence_page_id")
        if located.get("missing") or (page_id and not _page_accessible(cfg, page_id, space)):
            named = ws.get("confluence_page") or ws.get("confluence_page_id")
            problems += _fail("confluence", f"{abbrev} page {named} was not found or inaccessible", fix=folder)
            continue
        if not space and not ws.get("confluence_cql"):
            product = confluence_tree.product_of(cfg, ws)
            if team and product and confluence_tree.locate_product(cfg, product).get("ancestor_id"):
                _ok("confluence",
                    f"{abbrev}: no folder under the team page is named for it, "
                    f"so its pages are listed under product {product.get('abbrev')}")
            elif team:
                _warn("confluence",
                      f"{abbrev}: no folder under the team page is named for it",
                      fix=folder)
            else:
                _warn("confluence",
                      f"{abbrev} has no confluence_space or confluence_page",
                      fix="pm setup --section confluence")
            continue
        if (team and not located.get("ancestor_id") and not ws.get("confluence_cql")
                and space == confluence_tree.team_space(cfg)):
            _warn("confluence",
                  f"{abbrev} reads all of {space}, including other teams",
                  fix=folder)
        try:
            opts = pages.page_settings(cfg)
            types = list(opts["content_types"]) + list(opts["title_only_types"])
            since = (dt.date.today() - dt.timedelta(days=7)).isoformat()
            accepted = []
            for content_type in types:
                one = filters.build_cql(ws, cfg, scope="space", types=[content_type])
                try:
                    sources.fetch_confluence_results(cfg, one, since=since, limit=1)
                    accepted.append(content_type)
                except Exception as err:  # noqa: BLE001
                    if "400" in str(err):
                        problems += _fail(
                            "confluence", f"{abbrev} type {content_type} was rejected",
                            fix="pm setup --section confluence "
                                f"--drop-content-type {_shell_arg(content_type)}")
                    else:
                        problems += _fail("confluence", f"{abbrev} cannot read {content_type}", fix="pm doctor")
                        break
            if len(accepted) != len(types):
                continue
            cql = filters.build_cql(ws, cfg, scope="space", types=accepted or types)
            found = sources.fetch_confluence_results(cfg, cql, since=since, limit=5) if cql else []
            _ok("confluence",
                f"{abbrev} {_where(located, space)}: {len(found)} page(s) in 7 days")
        except Exception:
            problems += _fail("confluence", f"{abbrev} search failed", fix="pm doctor")
    for product in cfg.get("products") or []:
        if not isinstance(product, dict):
            continue
        label = product.get("abbrev") or "?"
        named = product.get("confluence_page") or product.get("confluence_page_id")
        if not named and not team:
            continue
        located = confluence_tree.locate_product(cfg, product)
        folder = f"pm setup --section confluence --product {_shell_arg(label)}"
        page_id = product.get("confluence_page_id")
        if named and (located.get("missing") or not located.get("ancestor_id") or
                      (page_id and not _page_accessible(cfg, page_id, located["space"]))):
            problems += _fail("confluence", f"product {label} page {named} was not found or inaccessible", fix=folder)
            continue
        if not located.get("ancestor_id"):
            if confluence_tree.can_match(product):
                _warn("confluence",
                      f"product {label}: no folder under the team page is named for it",
                      fix=folder)
            continue
        _ok("confluence",
            f"product {label} {_where(located, located.get('space') or '')}")
    return problems


def _where(located, space):
    """`in SPACE`, or the folder and how it was found."""
    if not located.get("ancestor_id"):
        return f"space {space}"
    title = located.get("title") or located["ancestor_id"]
    how = {"matched": "matched by name", "title": "named in config",
           "page id": "page id"}.get(located.get("how"), "")
    return f'folder "{title}" ({how})' if how else f'folder "{title}"'


def _check_team_page(cfg):
    """Print the space and team page. True when a team page was found."""
    from core import confluence_tree
    if not confluence_tree.has_team_page(cfg):
        return False
    raw = str((cfg.get("confluence") or {}).get("space") or "")
    space = confluence_tree.team_space(cfg)
    if not space:
        _fail("confluence", f'space "{raw}" was not found. Use the space key',
              fix="pm setup --section confluence")
        return False
    if raw != space:
        _ok("confluence", f'space "{raw}" is {space}')
    root = confluence_tree.team_root_id(cfg)
    label = confluence_tree.team_page_title(cfg) or confluence_tree.team_page_setting_id(cfg)
    if not root or (confluence_tree.team_page_setting_id(cfg) and not _page_accessible(cfg, root, space)):
        _fail("confluence", f'team page "{label}" was not found or inaccessible in {space}',
              fix="pm setup --section confluence")
        return False
    try:
        below = sources.list_confluence_children(cfg, space, root)
    except Exception:
        _fail("confluence", "Cannot list children of the team page", fix="pm setup --section confluence")
        return False
    _ok("confluence",
        f'team page "{label}": {len(below)} page(s) and folder(s) directly under it')
    return True


def _check_registers(cfg):
    from core import registers
    raw = cfg.get("registers") or []
    if not raw:
        example = _example("setup --section registers")
        _ok("registers", "none configured. You can leave them off." +
            (f" Run: {example} to add one." if example else ""))
        return 0
    problems = 0
    for reg in registers.settings(cfg):
        name = reg.get("name") or reg.get("type")
        command = ("pm setup --section registers --register-name "
                   + _shell_arg(name))
        try:
            root = registers.resolve_root(cfg, reg)
            if not root:
                problems += _fail("registers", f"{name}: summary page missing or in the wrong space",
                                  fix=command)
                continue
            listed = registers.list_entries(cfg, reg, root["page_id"])
        except Exception:
            problems += _fail("registers", f"{name}: cannot read summary or entries", fix=command)
            continue
        if not listed:
            _warn("registers", f"{name}: no visible entries. Check the parent and permissions", fix=command)
            continue
        field = reg.get("status_field") or "Status"
        with_status = sum(bool(row.get("status")) for row in listed)
        _ok("register access", f"{name} has {len(listed)} visible entries")
        (_ok if with_status == len(listed) else _warn)(
            "register fields", f"{name} has {with_status} with {field}")
    return problems


def run(cfg, args):
    if getattr(args, "guided", False):
        from commands import maintenance
        return maintenance.run(cfg, args)
    prompt_id = getattr(args, "prompts", None)
    if prompt_id is not None:
        sys.exit(_prompt_report(cfg, prompt_id))
    token = _profile.set(cfg)
    try:
        return _checks(cfg, args)
    finally:
        _profile.reset(token)


def _checks(cfg, args):
    reset_fixes()
    print("Doctor\n")
    problems = 0
    problems += _check_version(cfg)
    problems += _check_config(cfg)
    from core import health
    summary = health.summary(cfg)
    if summary:
        print(summary)
    from core import prompts as prompt_core
    overridden = sum(1 for pid in prompt_core.PROMPTS
                     if prompt_core.source(cfg, pid) != "built-in")
    query_over = sum(1 for origin in (cfg.get("_query_sources") or {}).values()
                     if origin != "built-in")
    print(f"Prompts: {len(prompt_core.PROMPTS) - overridden} built-in, "
          f"{overridden} overridden · Queries: {query_over} overridden")

    if getattr(args, "queries", None) is not None:
        status, _me = _check_jira(cfg)
        if status:
            print("\nStopped before further checks. Try again in guided Doctor.")
            _print_fixes()
            sys.exit(1)
        sys.exit(_query_report(cfg, args.queries))

    status, _me = _check_jira(cfg)
    problems += status
    if status:
        print("\nStopped before further checks. Try again in guided Doctor.")
        _print_fixes()
        sys.exit(1)

    problems += _check_projects(cfg)
    if not cfg.get("workstreams") and not getattr(args, "discover_fields", False):
        optional = _check_optional_sources(cfg)
        _print_fixes()
        if problems:
            sys.exit(1)
        if optional:
            print("Jira project access verified. Optional source checks failed. You can still assess the project.")
            sys.exit(1)
        print("Project access verified. You can assess the project without a workstream or model.")
        return

    try:
        fields = sources.fetch_fields(cfg["jira"])
    except Exception as err:                       # noqa: BLE001
        problems += _fail("custom fields", f"could not list fields ({explain(err)})",
                          fix="pm doctor")
        fields = []
    else:
        problems += _check_custom_fields(cfg, fields)

    problems += _check_membership(cfg)
    problems += _check_statuses(cfg)
    problems += _check_model(cfg)
    problems += _check_cache(cfg)
    problems += _check_optional_sources(cfg)

    if getattr(args, "discover_fields", False):
        if fields:
            _discover_fields(cfg, fields, getattr(args, "yes", False))
        else:
            print("\nCannot discover fields — the field list did not load.")

    _print_fixes()
    print("")
    if problems:
        print(f"{problems} check(s) failed. The lines above name the command.")
        sys.exit(1)
    print("Setup looks good.")
