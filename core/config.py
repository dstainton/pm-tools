"""Configuration loading, shared by every command.

Reads the YAML config and expands ${ENV:VAR} placeholders found in VALUES
(not comments), so tokens can be kept in environment variables if you prefer.
A placeholder inside a block with `enabled: false` may be unset. It expands
to an empty string. Operations select the credentials they need separately.
"""

import os
import re
import sys
from typing import NamedTuple

import yaml

from core import (
    conventions, filters, fiscal, local_models, products as product_core, prompts, queries,
    workstreams as ws_core,
)
from core.paths import HOME


# Filled in memory when a block or key is absent. This does not write the file.
SECTION_DEFAULTS = {
    "model": {
        "endpoint": local_models.SHIPPED_ENDPOINT,
        "name": local_models.SHIPPED_NAME,
        "server_sampling": False,
        "api_key": "",
        "temperature": 0.4,
        "json_temperature": 0.2,
        "top_p": 0.8,
        "top_k": 20,
        "presence_penalty": 1.5,
        "max_tokens": 2048,
        "timeout": 600,
        "total_timeout": 3600,
        "enable_thinking": False,
    },
    "knowledge": {"allow_embeddings": False},
    "classification": {
        "endpoint": "http://127.0.0.1:13305/v1/embeddings",
        "model": "embed-gemma-300m-FLM",
        "task": "clustering",
        "taxonomy_version": "pm-broad-v1",
        "batch_size": 8,
        "timeout": 240,
    },
    "output": {
        "directory": HOME + "/out",
        "file": "weekly_report_{date}.md",
        "audience": "stakeholders",
        "state_file": "report_state.json",
    },
    "lint": {
        "stale_days": 14,
        "required_fields": ["parent"],
        "min_title_words": 3,
        "vague_title_alone": ["refactor", "test"],
        "story_types": ["story", "bug"],
        "estimate_types": ["story"],
        "require_acceptance_criteria": True,
        "require_estimate": True,
    },
    "review": {"batch_size": 8},
    "ready": {
        "blocking_criteria": [
            "clear-title", "has-acceptance-criteria", "has-estimate",
            "linked-to-parent", "sane-dates",
        ],
        "max_points": 8,
    },
    "daily": {"lookback_days": 1},
    "cache": {
        "enabled": True,
        "path": HOME + "/cache",
        "ttl_seconds": 300,
        "model_ttl_seconds": 604800,
    },
    "blocked": {
        "statuses": ["Blocked"],
        "labels": ["blocked"],
    },
    "today": {
        "state_file": HOME + "/today.json",
        "max_needs_you": 5,
        "max_moved": 8,
        "max_aging": 3,
        "untouched_days": 3,
    },
    "triage": {
        "unassigned_in_sprint": True,
        "blocked": True,
        "mentions_me_within_days": 3,
        "new_bugs_within_days": 1,
        "in_sprint_untouched_days": 3,
        "overdue": True,
    },
    "metrics": {"weeks": 8, "year_end": "03-31"},
    "comments": {
        "enabled": True,
        "max_per_issue": 3,
        "max_issues": 25,
        "excerpt_chars": 240,
        "report_days": 7,
        "section_chars": 6000,
    },
}


def apply_defaults(cfg):
    """Fill missing sections in memory and reject a section of the wrong type."""
    version = cfg.get("config_version")
    if version is not None and not isinstance(version, int):
        sys.exit("`config_version:` must be a whole number.")
    for key, defaults in SECTION_DEFAULTS.items():
        block = cfg.get(key)
        if block is None:
            cfg[key] = {k: (list(v) if isinstance(v, list) else v)
                        for k, v in defaults.items()}
            continue
        if not isinstance(block, dict):
            sys.exit(f"`{key}:` must be a mapping.")
        for name, value in defaults.items():
            block.setdefault(name, list(value) if isinstance(value, list) else value)
    return cfg


SERVICE_NAMES = {"jira": "Jira", "confluence": "Confluence", "model": "Local AI",
                 "local_models": "Local AI server", "publish": "Teams", "sharepoint": "SharePoint"}


class MissingCredential(SystemExit):
    """Only a recognized, complete credential reference can enter recovery."""

    def __init__(self, location, variable, revision, *, removed=False):
        self.location = location
        self.variable = variable
        self.revision = revision
        label = SERVICE_NAMES[location[0]]
        if removed:
            super().__init__(f"{label} sign-in was removed. Choose Manage sign-ins to provide a replacement.")
            return
        if variable is None:
            from core.vault import HELP
            super().__init__(f"{label} sign-in unavailable. " + HELP + " Open Manage sign-ins to try again.")
            return
        reason = "empty" if variable in os.environ else "not set"
        super().__init__(f"{label} credential variable {variable} is {reason}. "
                         "Open Manage sign-ins in a private terminal to restore access.")


def credential_path(location):
    return (location in (("jira", "api_token"), ("confluence", "api_token"), ("model", "api_key"))
            or (len(location) == 4 and location[:2] == ("local_models", "endpoints")
                and isinstance(location[2], int) and location[3] == "api_key"))


ENV_ONLY = {
    ("sharepoint", "client_secret"): "SharePoint client secret",
    ("publish", "teams", "webhook"): "Teams publishing webhook",
    ("publish", "teams_webhook"): "Legacy Teams publishing webhook",
}
REMOVED = "${REMOVED}"


class SignIns(NamedTuple):
    """Checked identities can inform local status without blocking unrelated work."""
    required: tuple = ("jira",)
    inspect: tuple = ()
    registers: bool = False


STATUS = SignIns(inspect=("confluence",))
DIAGNOSTICS = SignIns(inspect=("confluence", "model", "local_models", "sharepoint", "publish"))


def require(cfg, service):
    """Fail before using a service selected after loading (e.g. a saved scope)."""
    problem = cfg.get("_unavailable", {}).get(service)
    if problem:
        location, variable, removed = problem
        raise MissingCredential(location, variable, cfg["_revision"], removed=removed)


def services(command, args):
    """Choose capabilities before expansion. Unclassified operations stay strict."""
    if command in ("today", "do", "saved"):
        return SignIns(inspect=("confluence",), registers=True)
    if command == "release-notes":
        return SignIns(("jira", "model"), ("confluence",))
    if command in ("me", "daily", "show", "assess", "lint", "metrics",
                   "sprints", "coverage", "workstreams", "products", "triage"):
        return ("jira",)
    if command == "ready":
        return ("jira", "model") if args.deep else ("jira",)
    if command in ("refine", "review") and getattr(args, "apply", False):
        return ("jira",)
    if command in ("review", "inbox"):
        return ("jira", "model")
    if command == "doctor":
        return DIAGNOSTICS
    if command in ("maintenance", "changes"):
        return STATUS
    if command in ("brief", "report", "refine", "warm"):
        required = ("jira",)
        if not (getattr(args, "facts", False) or getattr(args, "reopen", None)):
            required += ("model",)
        if getattr(args, "publish", False):
            required += ("publish",)
        if command == "refine" or getattr(args, "debrief", None):
            return required
        return SignIns(required, ("confluence", "sharepoint") if command in ("report", "warm")
                       else ("confluence",))
    if command == "publish":
        return SignIns(("jira", "publish"), ("confluence",))
    return None


def check_sources(cfg, *, report=False):
    """Require protected inputs only for selected streams, before any fetch."""
    if not cfg.get("_unavailable"):
        return
    from core import confluence_tree
    streams = cfg["_workstreams"]
    if report and any(ws.get("sharepoint_query") for ws in streams):
        require(cfg, "sharepoint")
    if "confluence" in cfg["_unavailable"]:
        docs = ("confluence_space", "confluence_page", "confluence_page_id", "confluence_cql")
        groups = product_core.group_workstreams(cfg, streams)
        if (cfg.get("registers") or confluence_tree.has_team_page(cfg)
                or any(row.get(key) for row in streams + [p for p, _ in groups] for key in docs)):
            require(cfg, "confluence")


def load_config(path, *, services=None):
    """Read the YAML config and expand any ${ENV:VAR} placeholders."""
    try:
        with open(path, "rb") as fh:
            return parse_config(fh.read(), path, services=services)
    except OSError:
        sys.exit(f"Cannot read configuration at {path}. Check access and YAML formatting.")


def parse_config(raw, path, *, local=False, services=None):
    """Apply the same expansion and validation to a proposed in-memory edit."""
    import hashlib
    revision = hashlib.sha256(raw).hexdigest()
    try:
        data = yaml.safe_load(raw.decode("utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        sys.exit(f"Cannot read configuration at {path}. Check access and YAML formatting.")

    required, inspect = services, ()
    if isinstance(services, SignIns):
        required, inspect = services.required, services.inspect
        if services.registers and isinstance(data, dict) and data.get("registers"):
            required += ("confluence",)
    unavailable = {}

    def walk(node, optional=False, location=()):
        if isinstance(node, dict):
            # A switched-off feature (Teams, SharePoint) can name a secret
            # it does not need yet. `pm products` must not demand it.
            here = optional or node.get("enabled") is False
            return {k: walk(v, here, location + (k,)) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v, optional, location + (i,)) for i, v in enumerate(node)]
        if isinstance(node, str):
            credential = credential_path(location) or location in ENV_ONLY
            if credential and required is not None and location[0] not in required + inspect:
                # Omitted credentials must never be supplied to a different service.
                return ""

            def missing(variable=None, removed=False):
                if location[0] in inspect and location[0] not in required:
                    unavailable[location[0]] = (location, variable, removed)
                    return ""
                raise MissingCredential(location, variable, revision, removed=removed) from None

            if credential and node == REMOVED:
                if local:
                    return node
                if optional:
                    return ""
                return missing(removed=True)
            if "${STORE:" in node:
                from core import vault
                if not credential_path(location) or not vault.REFERENCE.fullmatch(node):
                    sys.exit("Invalid sign-in reference. Check the selected profile.")
                if local or optional:
                    return node if local else ""
                block = data
                for part in location[:-1]:
                    block = block[part]
                try:
                    return vault.fetch(path, location, block, node)
                except vault.Unavailable:
                    return missing()
            def sub(match):
                var = match.group(1)
                value = os.environ.get(var)
                if (not optional and credential and match.group() == node
                        and not (value or "").strip()):
                    if local:
                        return node
                    return missing(var)
                if value is None:
                    if optional:
                        return ""
                    sys.exit(f"Config refers to ${{ENV:{var}}} but that "
                             f"environment variable is not set.")
                return value
            return re.sub(r"\$\{ENV:([A-Za-z0-9_]+)\}", sub, node)
        return node

    original = data
    data = walk(data)
    if not isinstance(data, dict):
        sys.exit("Config must be a YAML mapping.")
    # Both credential references and expanded values matter. Presentation alone
    # may change between sessions. During approval the entire file stays pinned.
    material = [{k: v for k, v in settings.items() if k not in ("perspective", "acting_role", "learn_commands")}
                for settings in (original, data)]
    data["_proposal_revision"] = hashlib.sha256(yaml.safe_dump(material).encode()).hexdigest()
    data.pop("_unavailable", None)
    if unavailable:
        data["_unavailable"] = unavailable
    if services is not None:
        data["_credential_services"] = services
    data["_revision"] = revision
    data["_config_path"] = os.path.abspath(path)
    apply_defaults(data)
    validate(data)
    from core import working
    try:
        working.resolve(data)
    except (ValueError, AttributeError, TypeError):
        sys.exit("Check acting_role. Use a working role, start date, and end date or open.")
    return data


def _validate_conventions(cfg):
    block = cfg.get("conventions")
    if block is None:
        return
    if not isinstance(block, dict):
        sys.exit("`conventions:` must be a mapping.")
    for key, value in block.items():
        if key not in conventions.DEFAULTS:
            sys.exit(f"Unknown conventions key `{key}`. "
                     f"Valid: {', '.join(sorted(conventions.DEFAULTS))}.")
        default = conventions.DEFAULTS[key]
        if isinstance(default, list):
            items = [value] if isinstance(value, str) else value
            if not isinstance(items, list) or not items or not all(
                    isinstance(item, str) and item.strip() for item in items):
                sys.exit(f"`conventions.{key}` must be a non-empty list of names.")
        elif not isinstance(value, str) or not str(value).strip():
            sys.exit(f"`conventions.{key}` must be a non-empty string.")


def _apply_convention_prompts(cfg):
    """Prompt lists follow conventions unless the prompt override set them."""
    resolved = cfg.get("_prompts") or {}
    mapping = {
        "brief.debrief": ("action_types", "action_issuetypes"),
        "inbox.file_note": ("note_types", "note_issuetypes"),
    }
    for prompt_id, (value_name, convention_key) in mapping.items():
        record = resolved.get(prompt_id)
        if not record or "values" in (record.get("parts") or []):
            continue
        value = conventions.get(cfg, convention_key)
        if isinstance(value, str):
            value = [value]
        record["values"][value_name] = list(value)


def _validate_page_id(label, value):
    if value is None:
        return
    if isinstance(value, int):
        return
    if isinstance(value, str) and value.isdigit():
        return
    sys.exit(f"{label} must be a page id.")


def _validate_confluence_ref(label, entry):
    page = entry.get("confluence_page")
    if page is not None and page is not False and not isinstance(page, str):
        sys.exit(f"{label}: `confluence_page` must be a page title, or false.")
    space = entry.get("confluence_space")
    if space is not None and not isinstance(space, str):
        sys.exit(f"{label}: `confluence_space` must be text.")
    if "confluence_page_id" in entry:
        _validate_page_id(f"{label}: `confluence_page_id`", entry.get("confluence_page_id"))


def _validate_registers(cfg):
    raw = cfg.get("registers")
    if raw is None:
        return
    if not isinstance(raw, list):
        sys.exit("`registers:` must be a list.")
    products = {p.get("abbrev") for p in (cfg.get("products") or []) if isinstance(p, dict)}
    streams = {w.get("abbrev") for w in (cfg.get("workstreams") or []) if isinstance(w, dict)}
    team_space = ((cfg.get("confluence") or {}).get("space")
                  if isinstance(cfg.get("confluence"), dict) else "")
    for reg in raw:
        if not isinstance(reg, dict):
            sys.exit("`registers:` entries must be mappings.")
        name = reg.get("name") or "register"
        if reg.get("type") not in ("decision", "risk", "adr"):
            sys.exit(f'Register "{name}": type must be decision, risk, or adr.')
        if not reg.get("name"):
            sys.exit("Each register needs a name.")
        space = reg.get("space") or team_space
        if not reg.get("page_id") and not (space and reg.get("title")):
            sys.exit(f'Register "{name}": set page_id, or both space and title. '
                     f"space may be omitted when confluence.space is set.")
        if reg.get("product") and reg.get("workstream"):
            sys.exit(f'Register "{name}": set product or workstream, not both.')
        if reg.get("product") and reg["product"] not in products:
            sys.exit(f'Register "{name}": unknown product {reg["product"]}.')
        if reg.get("workstream") and reg["workstream"] not in streams:
            sys.exit(f'Register "{name}": unknown workstream {reg["workstream"]}.')
        if reg.get("type") == "risk" and reg.get("partner_visible"):
            sys.exit(f'Register "{name}": a risk register cannot be partner_visible.')
        if reg.get("depth") not in (None, "descendants", "children"):
            sys.exit(f'Register "{name}": depth must be descendants or children.')
        if reg.get("split") not in (None, "label"):
            sys.exit(f'Register "{name}": split must be label.')
        if reg.get("split") == "label" and reg.get("workstream"):
            sys.exit(f'Register "{name}": split: label replaces a fixed workstream. '
                     f"Set product, or leave both off.")
        if reg.get("under") is not None and not isinstance(reg.get("under"), str):
            sys.exit(f'Register "{name}": under must be a page title.')
        if "under_id" in reg:
            _validate_page_id(f'Register "{name}": under_id', reg.get("under_id"))
        highlight = reg.get("highlight")
        if highlight is not None:
            if not isinstance(highlight, dict) or not isinstance(highlight.get("field"), str):
                sys.exit(f'Register "{name}": highlight needs a field and a list of values.')
            if not isinstance(highlight.get("values"), list):
                sys.exit(f'Register "{name}": highlight values must be a list.')


def _validate_audiences(cfg):
    block = cfg.get("audiences")
    if block is None:
        return
    if not isinstance(block, dict):
        sys.exit("`audiences:` must be a mapping.")
    if "default" in block and block["default"] not in ("pm", "work", "leadership", "partner"):
        sys.exit("`audiences.default` must be pm, work, leadership, or partner.")
    for key in ("pm", "work", "leadership", "partner"):
        section = block.get(key)
        if section is None:
            continue
        if not isinstance(section, dict):
            sys.exit(f"`audiences.{key}` must be a mapping.")
    if "warm" in block and not isinstance(block["warm"], list):
        sys.exit("`audiences.warm` must be a list.")
    if isinstance(block.get("warm"), list):
        bad = [item for item in block["warm"] if item not in ("pm", "work", "leadership", "partner")]
        if bad:
            sys.exit(f"`audiences.warm` has unknown shape {bad[0]}.")


def _validate_role(cfg):
    role = cfg.get("role")
    if role is None:
        return
    from core import audience
    if role not in audience.ROLES:
        names = ", ".join(audience.ROLES)
        sys.exit(f"`role` must be one of: {names}.")


def _validate_me(cfg):
    block = cfg.get("me")
    if block is None:
        return
    if not isinstance(block, dict):
        sys.exit("`me:` must be a mapping.")
    summary = block.get("summary", "sprint")
    if summary == "sprint":
        return
    if isinstance(summary, bool) or not isinstance(summary, int) or summary < 1:
        sys.exit("`me.summary` must be sprint or a number of days.")


def _aliases(block, *pairs):
    for first, second in pairs:
        if block.get(first) and block.get(second) and str(block[first]) != str(block[second]):
            sys.exit(f"Conflicting Confluence settings {first} and {second}. Confirm the intended root.")


def _validate_confluence_tree(cfg):
    block = cfg.get("confluence")
    if not isinstance(block, dict):
        return
    _aliases(block, ("team_page_id", "root_page_id"), ("team_page", "root_title"))
    for key in ("space", "team_page", "root_title"):
        if block.get(key) is not None and not isinstance(block.get(key), str):
            sys.exit(f"`confluence.{key}` must be text.")
    for key in ("team_page_id", "root_page_id"):
        if key in block:
            _validate_page_id(f"`confluence.{key}`", block.get(key))
    scopes = block.get("scopes")
    if scopes is not None:
        if not isinstance(scopes, list):
            sys.exit("`confluence.scopes` must be a list.")
        for index, scope in enumerate(scopes):
            label = f"confluence.scopes[{index}]"
            if not isinstance(scope, dict):
                sys.exit(f"{label} must be a mapping.")
            _aliases(scope, ("space", "space_key"), ("page_id", "root_page_id"), ("title", "root_title"))
            kind = scope.get("type")
            if kind not in ("space", "page_tree"):
                sys.exit(f"{label}.type must be space or page_tree.")
            space = scope.get("space_key") or scope.get("space") or block.get("space")
            if kind == "space" and not space:
                sys.exit(f"{label} requires a space_key.")
            if kind == "page_tree" and not (scope.get("page_id") or
                                             scope.get("root_page_id") or
                                             scope.get("title") or
                                             scope.get("root_title")):
                sys.exit(f"{label} requires a page_id or title.")
            for key in ("page_id", "root_page_id"):
                if key in scope:
                    _validate_page_id(f"{label}.{key}", scope[key])
    skip = block.get("skip")
    if skip is not None and not (
            isinstance(skip, list) and all(isinstance(item, (str, int)) for item in skip)):
        sys.exit("`confluence.skip` must be a list of page titles or page ids.")


def _validate_metrics(cfg):
    block = cfg.get("metrics")
    if block is None:
        return
    if not isinstance(block, dict):
        sys.exit("`metrics:` must be a mapping.")
    if block.get("year_end") not in (None, ""):
        try:
            fiscal.canonical(block.get("year_end"))
        except ValueError as err:
            sys.exit(str(err))


def validate(cfg):
    """Check the whole config before a single Jira call is made.

    Everything a typo can break — products, workstream definitions, scope
    options, membership settings — is caught here, with a message that names
    the fix.
    """
    if not isinstance(cfg.get("learn_commands", True), bool):
        sys.exit("Choose true or false for learn_commands.")
    _validate_membership(cfg)
    _validate_products(cfg)
    _validate_workstreams(cfg)
    _validate_ready(cfg)
    _validate_blocked(cfg)
    _validate_model_budget(cfg)
    _validate_definition_of_done("Config", cfg.get("definition_of_done"))
    _validate_audiences(cfg)
    _validate_role(cfg)
    _validate_me(cfg)
    _validate_confluence_tree(cfg)
    _validate_registers(cfg)
    from core import dispositions
    try:
        dispositions.validate(cfg)
    except ValueError as exc:
        sys.exit(str(exc))
    queries.validate_config(cfg)
    filters.validate_config_scopes(cfg)
    prompts.validate_config(cfg)
    _validate_metrics(cfg)
    _validate_conventions(cfg)
    _apply_convention_prompts(cfg)


def _validate_products(cfg):
    """Product abbreviations must be unique; `UNASSIGNED` is reserved."""
    entries = cfg.get("products")
    if entries is None:
        return
    if not isinstance(entries, list):
        sys.exit("`products:` must be a YAML list of products.")

    seen = {}
    for product in entries:
        if not isinstance(product, dict):
            sys.exit("Each product must be a mapping with `name` and `abbrev`.")
        label = product.get("abbrev") or product.get("name") or "(unnamed)"
        if not product.get("abbrev"):
            sys.exit(f"Product {label} needs an `abbrev` "
                     f"(the short name you pass to --product).")
        key = product["abbrev"].lower()
        if key == product_core.UNASSIGNED_ABBREV.lower():
            sys.exit(f"Product abbrev {product['abbrev']} is reserved for "
                     f"workstreams that do not name a product.")
        if key in seen:
            sys.exit(f"Two products share the abbrev {product['abbrev']}. "
                     f"Abbreviations must be unique.")
        seen[key] = True
        if not product.get("name"):
            sys.exit(f"Product {label} needs a `name`.")
        _validate_confluence_ref(f"Product {label}", product)
        goal = product.get("product_goal")
        if goal is not None and not isinstance(goal, str):
            sys.exit(f"Product {label}: `product_goal:` must be text.")
        _validate_definition_of_done(
            f"Product {label}", product.get("definition_of_done"))
        scopes = product.get("scopes")
        if scopes is not None and not isinstance(scopes, dict):
            sys.exit(f"Product {label}: `scopes:` must be a mapping of "
                     f"scope name to options.")


def _label(ws):
    return ws.get("abbrev") or ws.get("name") or "(unnamed)"


def _validate_workstreams(cfg):
    """Every workstream needs a name, an abbreviation and a way to be found."""
    if cfg.get("local_only") is True and not cfg.get("jira") and not cfg.get("workstreams"):
        cfg["workstreams"] = []
        return
    entries = cfg.get("workstreams") or []
    if not entries and cfg.get("workstreams") in (None, []):
        jira = cfg.get("jira") or {}
        if isinstance(jira, dict) and all(isinstance(jira.get(k), str) and jira[k].strip()
                                         for k in ("project", "email", "base_url", "api_token")):
            cfg["workstreams"] = []
            return
    if not entries:
        sys.exit("No workstreams configured. Add one with:\n"
                 "  pm workstreams add --name \"My Stream\" --abbrev MS "
                 "--components \"My Component\"")

    seen = {}
    for ws in entries:
        name = _label(ws)
        if not ws.get("abbrev"):
            sys.exit(f"Workstream {name} needs an `abbrev` "
                     f"(the short name you pass to --workstream).")
        key = ws["abbrev"].lower()
        if key in seen:
            sys.exit(f"Two workstreams share the abbrev {ws['abbrev']}. "
                     f"Abbreviations must be unique.")
        seen[key] = True

        components = ws.get("components", ws.get("epic_components"))
        if components is not None and not isinstance(components, (list, str)):
            sys.exit(f"Workstream {name}: `components` must be a YAML list of "
                     f"Component names.")

        product = (ws.get("product") or "").strip()
        if product:
            if product.lower() == product_core.UNASSIGNED_ABBREV.lower():
                sys.exit(f"Workstream {name}: `product: {product}` is reserved. "
                         f"Leave `product:` off to land in Unassigned.")
            if product_core.resolve_product(cfg, product) is None:
                available = ", ".join(p["abbrev"] for p in
                                      product_core.listed_products(cfg))
                if not available:
                    sys.exit(f"Workstream {name} names product {product}, but "
                             f"no products: are configured. Add it with:  "
                             f"pm products add --name ... --abbrev ...")
                sys.exit(f"Workstream {name} names unknown product {product}. "
                         f"Available: {available}.")

        mode = (cfg.get("membership") or {}).get("by") or "component"
        anchor_key = {"label": "labels", "field": "field_values"}.get(mode, "components")
        has_anchor = bool(ws_core.anchor_values(cfg, ws))
        has_legacy_jql = any(ws.get(f) for fields in
                             ws_core.LEGACY_FIELDS.values() for f in fields)

        if has_anchor and not ws_core.project_of(cfg, ws):
            sys.exit(f"Workstream {name} lists {anchor_key} but no project. "
                     f"Set `project:` on the workstream, or `jira.project` "
                     f"once for all of them.")
        if not has_anchor and not has_legacy_jql:
            sys.exit(f"Workstream {name} has no `{anchor_key}:` and no legacy "
                     f"JQL, so pm cannot tell which issues belong to it.")
        _validate_confluence_ref(f"Workstream {name}", ws)


def _validate_membership(cfg):
    block = cfg.get("membership")
    if block is None:
        return
    if not isinstance(block, dict):
        sys.exit("`membership:` must be a mapping of settings.")
    unknown = sorted(set(block) - set(ws_core.DEFAULT_MEMBERSHIP))
    if unknown:
        sys.exit(f"Unknown membership setting(s): {', '.join(unknown)}. "
                 f"Valid: {', '.join(sorted(ws_core.DEFAULT_MEMBERSHIP))}.")
    by = str(block.get("by") or "component").strip().lower()
    if by not in ("component", "label", "field"):
        sys.exit("`membership.by` must be component, label, or field.")
    if by == "field" and not str(block.get("field") or "").strip():
        sys.exit("`membership.field` is required when `membership.by` is field.")
    if by == "label" and block.get("child_component_wins"):
        sys.exit("`membership.child_component_wins` cannot be used with "
                 "`membership.by: label`. A child always carries other labels, "
                 "so \"has none of its own\" cannot be expressed.")


def _validate_ready(cfg):
    block = cfg.get("ready")
    if block is None:
        return
    points = block.get("max_points", 8)
    if isinstance(points, bool) or not isinstance(points, (int, float)):
        sys.exit("`ready.max_points` must be a number (default 8).")
    if points <= 0:
        sys.exit("`ready.max_points` must be greater than zero.")
    criteria = block.get("blocking_criteria")
    if criteria is not None and not isinstance(criteria, list):
        sys.exit("`ready.blocking_criteria` must be a list.")


def _name_list(block, key):
    value = block.get(key)
    if value is None:
        return
    if isinstance(value, str):
        return
    if not isinstance(value, list) or not all(
            isinstance(item, str) and item.strip() for item in value):
        sys.exit(f"`blocked.{key}` must be a list of names.")


def _validate_blocked(cfg):
    block = cfg.get("blocked")
    if block is None:
        return
    if not isinstance(block, dict):
        sys.exit("`blocked:` must be a mapping of statuses and labels.")
    _name_list(block, "statuses")
    _name_list(block, "labels")


def _validate_model_budget(cfg):
    block = cfg.get("model") or {}
    total = block.get("total_timeout")
    if total is None:
        return
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total < 0:
        sys.exit("`model.total_timeout` must be a number of seconds, 0 or more.")
    ttl = (cfg.get("cache") or {}).get("model_ttl_seconds")
    if ttl is None:
        return
    if isinstance(ttl, bool) or not isinstance(ttl, (int, float)) or ttl < 0:
        sys.exit("`cache.model_ttl_seconds` must be a number of seconds, 0 or more.")


def _validate_definition_of_done(label, raw):
    """A printed checklist: text, or text plus an optional Jira label."""
    if raw is None:
        return
    if not isinstance(raw, list):
        sys.exit(f"{label}: `definition_of_done:` must be a list.")
    for item in raw:
        if isinstance(item, str) and item.strip():
            continue
        if isinstance(item, dict) and str(item.get("text") or "").strip():
            mark = item.get("label")
            if mark is not None and not isinstance(mark, str):
                sys.exit(f"{label}: Definition of Done `label:` must be text.")
            continue
        sys.exit(f"{label}: Definition of Done lines are text, or "
                 f"`text:` plus an optional `label:`.")


def filter_workstreams(cfg, selector):
    """Narrow cfg['workstreams'] to those named in `selector`.

    `selector` is a comma-separated string of abbreviations or full names
    (case-insensitive), e.g. "SDX" or "Secure Data Exchange". Returns the
    filtered list. Exits with a helpful message if a name doesn't match any
    workstream, so a typo fails loudly rather than silently doing nothing.
    """
    if not selector:
        return cfg["workstreams"]

    wanted = [s.strip().lower() for s in selector.split(",") if s.strip()]
    by_abbrev = {}
    by_name = {}
    for ws in cfg["workstreams"]:
        by_abbrev[ws["abbrev"].lower()] = ws
        if ws.get("name"):
            by_name.setdefault(ws["name"].lower(), ws)

    resolved, unknown = [], []
    for wanted_name in wanted:
        if wanted_name in by_abbrev:
            resolved.append(by_abbrev[wanted_name])
        elif wanted_name in by_name:
            resolved.append(by_name[wanted_name])
        else:
            unknown.append(wanted_name)
    if unknown:
        available = ", ".join(ws["abbrev"] for ws in cfg["workstreams"])
        sys.exit(f"Unknown workstream(s): {', '.join(unknown)}. "
                 f"Available: {available}.")

    return resolved
