"""Review stable Confluence bindings from private guided Doctor."""
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import yaml

from commands import guided, maintenance, setup
from core import (config, config_patch, confluence_tree as tree, diagnostics, discovery_inventory, knowledge,
                  registers, resources, sources)


def parse_link(url, wiki):
    """Use the browser address for identity only. Reads always use the approved site."""
    site, path = guided.cloud_url(url)
    if site + "/wiki" != wiki.rstrip("/").lower():
        sys.exit("This link is on a different site. Copy a link from the approved Confluence site for this profile.")
    if path.startswith("/wiki/x/"):
        sys.exit("This is a short sharing link. Open it in a browser, wait for the page to load, "
                 "then copy the full address from the address bar.")
    match = re.fullmatch(r"/wiki/spaces/([A-Za-z0-9_~-]+)/(pages|folders?)/([1-9][0-9]*)(?:/.*)?", path)
    if not match:
        sys.exit("Copy the full browser address including /wiki/spaces/SPACE/pages/123 "
                 "or /wiki/spaces/SPACE/folder/123.")
    return match.groups()


def read_link(cfg, space, target, pid):
    raw = sources.fetch_confluence_page(knowledge._uncached(cfg), pid, content_type=target,
                                        metadata_only=True, raise_on_missing=True)
    if (not raw or str(raw.get("id")) != pid or (raw.get("space") or {}).get("key") != space
            or raw.get("status", "current") != "current" or raw.get("type", "page") != target):
        raise diagnostics.Fault("missing")
    return raw


def advice(error, *, account=False):
    """Only fixed guidance and the numeric HTTP status may leave a failed check."""
    from commands import credentials
    code = getattr(getattr(error, "response", None), "status_code", None)
    if type(code) is not int or not 300 <= code <= 599:
        code = None
    cause = diagnostics.classify(error)
    if code and code < 400:
        message = ("Confluence redirected the request. pm stopped without following it. "
                   "Check the site with your administrator.")
    elif code == 400:
        message = "Confluence rejected the request. Share the failed step and code when asking for help."
    elif code == 410:
        message = ("Confluence no longer serves this request. The link may still work in your browser. "
                   "Share the failed step and code when asking for help.")
    elif account and cause == "missing":
        message = "The account check was unavailable on this site. Confirm the Confluence site with your administrator."
    elif cause in ("record", "unknown"):
        message = "pm could not verify the response. Share the failed step when asking for help. Keep your token private."
    else:
        message = credentials.advice(error)
    if account:
        message += " The page or folder has not been checked."
    return (f"HTTP {code}. " if code else "") + message


def resolve(cfg, url, parent=None):
    block = cfg.get("confluence") or {}
    space, section, pid = parse_link(url, block.get("base_url", ""))
    target = section.rstrip("s")
    try:
        raw = read_link(cfg, space, target, pid)
        if parent and parent not in [str(row["id"]) for row in raw.get("ancestors", [])]:
            sys.exit("This link is outside the intended parent. Confirm the hierarchy or use an independent scope.")
    except Exception as error:
        sys.exit(f"Confluence {target} check failed. {advice(error)} Settings unchanged.")
    return space, pid, raw.get("title") or target


def _parent(cfg, kind, row):
    if kind == "workstreams":
        product = tree.product_of(cfg, row)
        if product and (product.get("confluence_page") or product.get("confluence_page_id")):
            parent = tree.locate_product(cfg, product)
            if parent.get("ancestor_id"):
                return parent["ancestor_id"]
            sys.exit("Repair the product link first.")
    if kind in ("products", "workstreams") and tree.has_team_page(cfg):
        parent = tree.team_root_id(cfg)
        if not parent:
            sys.exit("Repair the team link first.")
        return parent
    if kind == "registers" and (row.get("under") or row.get("under_id")):
        parent = registers._resolve_under(cfg, row, row.get("space") or tree.team_space(cfg))
        if not parent:
            sys.exit("Register parent unavailable. Confirm the parent before replacing the register.")
        return str(parent)


def _select(cfg):
    options = [("Team root", ("team", None))]
    for key, label in (("products", "Product"), ("workstreams", "Workstream"),
                       ("registers", "Register")):
        for i, row in enumerate(cfg.get(key) or []):
            options.append((f"{label} {row.get('name') or row.get('abbrev')}", (key, i)))
    for i, row in enumerate((cfg.get("confluence") or {}).get("scopes") or []):
        options.append((f"Collection scope {i+1} in {row.get('space_key') or row.get('space') or 'default space'}",
                        ("scopes", i)))
    return maintenance.choose("Choose a page, folder or register to check", options)


def manage(cfg):
    path = Path(cfg["_config_path"])
    original = path.read_bytes()
    resources.check(path, cfg["_revision"])
    text = original.decode("utf-8")
    raw = yaml.safe_load(text)
    block = raw.get("confluence") or {}
    mode = maintenance.choose("Confluence", [("Check, replace or stop using a saved location", "edit"),
                                             ("Add a page or folder to the team, a product or a workstream", "add"),
                                             ("Add a decision, risk or architecture register", "registers"),
                                             ("Add an independent collection tree", "scopes")])
    if not (cfg.get("confluence") or {}).get("base_url"):
        if mode in ("add", "registers"):
            # First connection must follow the same verified, service-specific
            # credential save as initial setup. Never copy Jira's stored value.
            return maintenance.invoke(cfg, "setup", "--change", "register" if mode == "registers" else "page")
        sys.exit("Add a team page first to confirm the Confluence connection.")
    if mode in ("add", "edit"):
        kind, index = _select(cfg)
    else:
        kind, index = mode, None
    if kind == "team":
        target, row = ["confluence"], block
    elif kind == "scopes":
        target = ["confluence", "scopes"]
        row = (block.get("scopes") or [])[index] if index is not None else {}
    else:
        target = [kind]
        row = raw[kind][index] if index is not None else {}
    keys = {"team": ["team_page", "team_page_id", "root_page_id", "root_title"],
            "scopes": ["page_id", "root_page_id", "title", "root_title", "space", "space_key"],
            "registers": ["page_id", "title", "space"]}.get(
                kind, ["confluence_space", "confluence_page", "confluence_page_id", "confluence_cql"])
    current = {k: row[k] for k in keys if row.get(k)}
    preview = ["Binding " + kind, "Current " + str(current or "none")]
    remove = False
    if current:
        print(maintenance.cli._safe(preview[-1]))
        choice = maintenance.choose("This Confluence location", [("Verify current collection", "verify"),
                                                      ("Replace using a link", "replace"), ("Stop using this location", "remove")])
        if choice == "verify":
            return maintenance.finish_check(maintenance.verify(cfg, "confluence"))
        remove = choice == "remove"
    updates = {k: None for k in keys if k in row}
    if remove:
        preview.append("Stop this location. Overlapping scopes may still collect its content. "
                       "Retained copies and saved selections are separate.")
        if kind in ("products", "workstreams"):
            updates["confluence_page"] = False
        if kind == "team":
            updates["space"] = None
    else:
        config.require(cfg, "confluence")
        url = setup._ask("Paste the full page or folder URL ")
        space, pid, title = resolve(cfg, url, _parent(cfg, kind, row))
        preview.append(f"Collect {title} in {space}, stable ID {pid}, including authorized descendants.")
        if kind == "team":
            updates.update(team_page_id=pid, space=space)
        elif kind == "scopes":
            updates.update(type="page_tree", page_id=pid, space_key=space)
        elif kind == "registers":
            updates.update(page_id=pid, space=space)
            if index is None:
                updates["type"] = maintenance.choose("Register", [("Decisions", "decision"), ("Risks", "risk"),
                                                                 ("Architecture decisions", "adr")])
                updates["name"] = setup._ask("Register name ") or title
                if any(r["name"].casefold() == updates["name"].casefold() for r in cfg.get("registers") or []):
                    sys.exit("This name already exists. Choose the existing register to replace it.")
                scope, code = guided._scope(cfg)
                if scope:
                    updates[scope] = code
            if not registers.list_entries(cfg, dict(row, **updates), pid):
                preview.append("No entries visible. Confirm access and the intended register.")
        else:
            updates.update(confluence_page_id=pid, confluence_space=space)
    if kind in ("scopes", "registers"):
        entries = list((block if kind == "scopes" else raw).get(kind) or [])
        if remove:
            entries.pop(index)
        elif index is None:
            if kind == "scopes" and block.get("scopes") is None:
                preview.append("This explicit list replaces implicit collection. Only the listed trees will be collected.")
            entries.append(updates)
        else:
            entries[index] = dict(row, **updates)
        text = config_patch.change(text, target, entries)
    else:
        for key, value in updates.items():
            text = config_patch.change(text, target + ([] if kind=="team" else [index]) + [key], value)
    proposed = yaml.safe_load(text)
    before, after = discovery_inventory._scopes(raw), discovery_inventory._scopes(proposed)
    if remove and any(s["type"] == "space" and s not in before for s in after):
        sys.exit("Stopping this location would start collecting a whole space. Select explicit collection trees first.")
    preview.append(f"Inventory roots {len(before)} to {len(after)}. Explicit scopes take precedence.")
    _commit(cfg, path, original, text, preview)


def _commit(cfg, path, original, updated, preview):
    preview += ["Confluence evidence and register reports need verification. Jira and file scans keep their scope.",
                "Scheduled reads and authorised local embeddings follow the new scope. No source content is edited."]
    if guided._save(path, original, updated, SimpleNamespace(yes=False),
                    [maintenance.cli._safe(v) for v in preview], decision="Save these Confluence settings?"):
        print("Binding saved. Confluence requires a fresh check.")
        import hashlib
        maintenance.after_save(cfg, hashlib.sha256(updated.encode()).hexdigest(), "confluence")
