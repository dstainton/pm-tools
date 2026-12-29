"""`pm report` — the weekly state-of-product report.

Gathers per workstream, works out what changed since last week, asks the local
model to write each section, then assembles a Markdown report with a reference
table of real links.

Reads the workstream list from `cfg['_workstreams']`, which pm.py has already
narrowed if --workstream was given.
"""

from core import artifacts
from core import resources, window as periods
from core.diagnostics import explain
import datetime as dt
import re
import sys

import requests

from core import audience, checklist, citations, comments, epics, output, pages as page_core, progress, registers, report_render, sources, model, state, terminal, workstreams
from core import products as product_core


def build_report(cfg, sections, all_items, scope_note):
    today = dt.date.today().isoformat()
    audience = cfg.get("output", {}).get("audience") or "stakeholders"
    lines = [
        "# Product update",
        f"_Prepared for {audience} on {today}.{scope_note}_",
        "",
        "This snapshot covers in-sprint work, roadmap movement, decisions, "
        "dependencies, and open risks for each workstream. Every claim is "
        "tagged to a source; full links are in the reference table at the end.",
        "",
    ]

    body_by = {ws["abbrev"]: body for ws, body in sections}
    groups = product_core.group_workstreams(cfg, [ws for ws, _ in sections])
    show_products = bool(product_core.listed_products(cfg)) or len(groups) > 1

    if show_products and groups:
        lines.append("## Portfolio")
        lines.append("")
        lines.append("| Product | Workstreams | Source items |")
        lines.append("|---------|-------------|------:|")
        items_by_ws = {}
        for it in all_items:
            # ref looks like SDX-J1; fall back to counting per section order
            prefix = it.get("workstream") or ""
            items_by_ws[prefix] = items_by_ws.get(prefix, 0) + 1
        for product, streams in groups:
            abbrevs = ", ".join(ws["abbrev"] for ws in streams)
            count = sum(items_by_ws.get(ws["abbrev"], 0) for ws in streams)
            lines.append(f"| {product['name']} ({product['abbrev']}) | "
                         f"{abbrevs} | {count} |")
        lines.append("")

    printed_shared_done = False
    for product, streams in groups or [({}, [ws for ws, _ in sections])]:
        if show_products and product:
            lines.append(f"## {product['name']} ({product['abbrev']})")
            lines.append("")
            goal = checklist.product_goal(product)
            if goal:
                lines.append(f"Product Goal: {goal}")
                lines.append("")
            lines.extend(_increment_lines(cfg, product))
        elif not printed_shared_done:
            lines.extend(_increment_lines(cfg, None))
            printed_shared_done = True
        for ws in streams:
            heading = (f"### {ws['name']} ({ws['abbrev']})"
                       if show_products and product
                       else f"## {ws['name']} ({ws['abbrev']})")
            lines.append(heading)
            lines.append("")
            lines.append(body_by.get(ws["abbrev"], ""))
            lines.append("")

    # Reference table — built from the real items, so links are guaranteed.
    lines.append("## References")
    lines.append("")
    if all_items:
        lines.append("| Ref | Source | Item | Link |")
        lines.append("|-----|--------|------|------|")
        for it in all_items:
            title = it["title"].replace("|", "\\|")
            lines.append(
                f"| {it['ref']} | {it['source']} | {title} | "
                f"[{it.get('ref') or 'link'}]({it['url']}) |")
    else:
        lines.append("_No source items were gathered this week._")
    lines.append("")
    return "\n".join(lines)


def _increment_lines(cfg, product):
    """Definition of Done next to the Increment. Omitted when unset."""
    items = checklist.definition_items(cfg, product)
    if not items:
        return []
    lines = ["### Increment", "",
             "Definition of Done for this Increment:", ""]
    for item in items:
        if item.get("label"):
            lines.append(f"- {item['text']} _(label: {item['label']})_")
        else:
            lines.append(f"- {item['text']}")
    lines.append("")
    return lines


def _read(cfg, source, fallback, function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (requests.RequestException, OSError, ValueError):
        if "_report_limits" not in cfg:
            raise
        cfg["_report_limits"].add(source)
        progress.note(f"{source} unavailable. Check access and retry with --refresh.")
        return fallback


def _report_config(cfg, privacy):
    # Keep report-only coverage tracking out of knowledge settings and other commands.
    limits = set()
    opts = audience.settings(cfg)[privacy]
    if privacy == "leadership":
        opts["exclude_labels"] = sorted(audience.LEADERSHIP_EXCLUSIONS.union(opts.get("exclude_labels") or []))
    jira = dict(cfg["jira"], _report_limits=limits, _report_opts=opts if opts.get("exclude_labels") else None)
    return dict(cfg, jira=jira, _report_privacy=privacy, _report_limits=limits)


def _visible_issues(cfg, issues):
    privacy = cfg.get("_report_privacy", "leadership")
    opts = audience.settings(cfg)[privacy]
    if privacy == "partner":
        audience.remember_private(cfg, issues)
    if privacy == "leadership":
        visible = [item for item in issues if audience.leadership_visible(item, opts)]
    else:
        visible = [item for item in issues if not audience.excluded(item, opts)]
    keys = {item.get("key") for item in visible}
    hidden = {item.get("key") for item in issues} - keys
    for item in visible:
        if "links" in item:
            item["links"] = [link for link in item["links"]
                             if link.get("key") not in hidden and audience.leadership_visible(link, opts)
                             and (not opts.get("exclude_labels") or link.get("key") in keys)]
        if item.get("parent") in hidden:
            item["parent"] = None
    return visible


def requested(entry, who):
    """Only a linked, explicit request can call for an audience decision."""
    if not re.match(r"^https?://[^/\s]+/", entry.get("url") or ""):
        return False
    roles = {who, audience.file_label(who)}
    for key, value in (entry.get("fields") or {}).items():
        if str(key).strip().casefold() in {"needed from", "decision by", "input from", "escalate to"}:
            if str(value).strip().casefold().replace(" ", "-") in roles:
                return True
    if who == "leadership" and report_render._marked_for(entry, who):
        return True
    tags = {str(tag).strip().casefold() for tag in entry.get("labels") or []}
    return any({f"needs-{r}", f"{r}-needed", f"{r}-decision"} & tags for r in roles)


def attributed(record, who):
    if record["type"] != "decision":
        return record
    output = dict(record)
    for field in ("catalog", "entries", "removed"):
        output[field] = [item for item in record.get(field, []) if requested(item, who)]
    output["total"] = len(output["catalog"])
    return output


def _report_pages(cfg, pages, reserved=None):
    privacy = cfg.get("_report_privacy")
    who = cfg.get("_draft_audience")
    if privacy == "partner":
        audience.remember_private(cfg, pages)
    if who:
        pages = [p for p in pages if str(p.get("kind", "")).casefold() != "decision" or requested(p, who)]
    if cfg.get("_register_incomplete") and privacy in ("leadership", "partner"):
        # Unidentified register entries must never fall through to general summaries.
        pages = [p for p in pages if p.get("source") == "SharePoint"]
    if reserved and privacy in ("leadership", "partner"):
        pages = [page for page in pages if page.get("source") == "SharePoint"
                 or (str(page.get("page_id")) not in reserved
                     and not any(str(pid) in reserved for pid in page.get("ancestor_ids") or []))]
    if privacy == "partner":
        opts = audience.settings(cfg)["partner"]
        return [page for page in pages if audience.partner_visible_page(page, opts)]
    if privacy == "leadership":
        opts = audience.settings(cfg)["leadership"]
        return [page for page in pages if audience.leadership_visible(page, opts)
                and not (page.get("source") == "SharePoint" and opts.get("exclude_labels")
                         and page.get("labels") is None)]
    return pages


def _report_registers(cfg, records, skip_ids=None):
    privacy = cfg.get("_report_privacy")
    if privacy not in ("leadership", "partner"):
        return records
    opts = audience.settings(cfg)[privacy]
    # Reserve the whole register path before audience filtering. An older page
    # can reappear through a space search, a product folder or a Jira link.
    reserved = {str(reg["page_id"]) for reg in cfg.get("registers") or [] if reg.get("page_id")}
    for record in records:
        for field in ("catalog", "entries", "removed", "snapshot_catalog"):
            reserved.update(str(page["page_id"]) for page in record.get(field, []) if page.get("page_id"))
        root = record.get("root") or {}
        if root.get("page_id"):
            reserved.add(str(root["page_id"]))
    if skip_ids is not None:
        skip_ids.update(reserved)

    def visible(page):
        if privacy == "partner":
            return not audience.excluded(page, opts)
        return audience.leadership_visible(page, opts)

    # A sparse change row must not override an exclusion on the catalogue (or vice versa).
    denied = {str(page["page_id"]) for record in records
              for field in ("catalog", "entries", "snapshot_catalog")
              for page in record.get(field, []) if page.get("page_id") and not visible(page)}
    selected = []
    for record in records:
        if privacy == "partner":
            if not record.get("partner_visible") or record["type"] != "decision":
                continue
        else:
            if record["type"] not in ("decision", "risk"):
                continue
        if not visible(record.get("root") or {}):
            continue
        safe = dict(record)
        safe.pop("snapshot_catalog", None)
        for field in ("catalog", "entries", "removed"):
            safe[field] = [page for page in record.get(field, [])
                           if visible(page) and str(page.get("page_id")) not in denied]
        safe["total"] = len(safe["catalog"])
        if privacy == "leadership" and record["type"] == "risk":
            safe["entries"] = [e for e in safe["entries"]
                               if report_render.leadership_risk(e) or e.get("change") == "new"]
        selected.append(safe)
    return selected


def _leadership_facts(cfg, row, epic_keys):
    """Only name Epic endpoints. Never turn a child link into an Epic dependency."""
    from commands import awareness

    issues = _visible_issues(cfg, [item for item in row["items"] if item.get("source") == "Jira"])
    by_key = {item["key"]: item for item in issues}

    def label(key):
        if key in epic_keys:
            return key
        parent = by_key.get(key, {}).get("epic")
        if parent in epic_keys:
            return f"Work under {parent}"
        return "Other Jira work" if key in by_key else "Work outside this view"

    lines = []
    if row.get("period_note"):
        lines.append("- Current commitments. No checkpoint comparison.")
    elif row["first_run"]:
        lines.append("- First Jira snapshot. No prior comparison.")
    else:
        when = f" ({row['compared_from']})" if row.get("compared_from") else ""
        lines.append(f"- Jira changes since the previous report for this workstream{when}:")
        changes = [f"{item['key']} moved from {old or 'unknown'} to {item['watch']}"
                   for item, old in row["changed"] if item.get("key") in epic_keys]
        changes.extend(f"{item['key']} newly listed" for item in row["new"]
                       if item.get("key") in epic_keys)
        lines.extend(f"  - {change}" for change in changes or ["No Epic status or listing additions observed."])
        if row["dropped"]:
            lines.append("- Previously listed material absent. Verify status at source.")
    targets = []
    for key, item in by_key.items():
        if item.get("status_category") == "done" or key in epic_keys:
            continue
        kind = str(item.get("issuetype") or "").casefold()
        if kind in ("milestone", "commitment"):
            targets.append(f"{kind.title()} | {label(key)} | {item.get('summary') or 'Untitled'} "
                           f"| {item.get('status') or 'status unknown'} | target {item.get('due') or 'unknown'}")
    _, links, gaps = awareness.delivery(cfg, issues, link_label=label)
    for facts in (sorted(targets), list(dict.fromkeys(links))):
        lines.extend(f"- {fact}" for fact in facts[:5])
        if len(facts) > 5:
            lines.append(f"- {len(facts) - 5} more. Check Jira for the remaining records.")
    lines.extend(f"- {gap}" for gap in gaps)
    return lines


def _comparison_window(window, prepared, partner):
    """Separate the retrieval horizon from the comparisons readers actually see."""
    if window["explicit"]:
        return window
    comparisons = []
    for ws, row in prepared:
        start = row.get("compared_from") or None
        entry = dict(start=start, first_look=bool(row["first_run"]))
        if not partner:
            entry["workstream"] = ws["abbrev"]
        comparisons.append(entry)
    starts = {entry["start"] for entry in comparisons}
    common = next(iter(starts)) if len(starts) == 1 else None
    result = dict(window, start=common, comparisons=comparisons)
    if partner and comparisons:
        labels = [("From " + c["start"] if c["start"] else
                   "First look" if c["first_look"] else "Previous date unavailable") for c in comparisons]
        result["label"] = "Through " + str(window["end"]) + ". " + ", ".join(dict.fromkeys(labels))
    return result


def _shared_export(who, window, report):
    """Only distribute sections that survived audience rendering and redaction."""
    sections = []
    for line in report.splitlines():
        heading, space, title = line.partition(" ")
        if space and heading in ("#", "##", "###", "####"):
            sections.append({"heading": title, "level": len(heading), "lines": []})
        else:
            if not sections:
                sections.append({"heading": "", "level": 0, "lines": []})
            sections[-1]["lines"].append(line)
    for section in sections:
        lines = section["lines"]
        for i, line in enumerate(lines):
            if i and re.fullmatch(r"\|[ :|-]+\|", line) and lines[i-1].startswith("|"):
                table = {"columns": terminal._split_row(lines[i-1]), "rows": []}
                for data in lines[i+1:]:
                    if not data.startswith("|"):
                        break
                    table["rows"].append(terminal._split_row(data))
                section.setdefault("tables", []).append(table)
    period = {k: window.get(k) for k in ("label", "start", "end", "explicit")}
    if "comparisons" in window:
        period["comparisons"] = window["comparisons"]
    return {"audience": who, "window": period, "sections": sections}


def prepare(cfg, ws, previous, window=None, skip_ids=None, progress_label=None,
            author=True):
    """Items and the change block `pm report` will send. Writes nothing."""
    prefix = ws["abbrev"]
    if "_report_starts" not in (window or {}):
        window = periods.report_collection(window or periods.resolve(cfg), previous, [ws])
    window = periods.for_scope(window, [prefix])
    compared_from = window.get("_report_starts", {}).get(prefix)
    label = progress_label or f"{ws.get('name') or prefix} ({prefix})"

    def phase(name):
        progress.start(f"{label} — {name}")

    idx = 1
    overrides = None
    if window and window.get("sprint_id"):
        overrides = {"sprint": window["sprint_id"]}
    phase("reading Jira")
    sprint_jql = workstreams.scope_jql(cfg, ws, "report", overrides=overrides)
    roadmap_jql = workstreams.scope_jql(cfg, ws, "roadmap")
    jira = dict(cfg["jira"], _report_links=cfg.get("_report_privacy") == "leadership")
    from core import filters
    component_scope = workstreams.uses_component_scope(cfg, ws)
    if overrides and sprint_jql and not component_scope:
        sprint_jql = f"({sprint_jql}) AND sprint = {int(overrides['sprint'])}"
    scope = filters.scope_options(cfg, ws, "report", overrides) if component_scope else (overrides or {})
    sprint = scope.get("sprint")
    confirmed = str(sprint).strip().lower() == "open" or str(sprint).isdigit()
    by_key = {}
    for origin, jql in (("report", sprint_jql), ("roadmap", roadmap_jql)):
        got, idx = sources.fetch_jira(jira, jql, prefix, idx)
        for issue in got:
            row = by_key.setdefault(issue["key"], issue)
            row.setdefault("query_sources", []).append(origin)
            row["sprint_member"] = confirmed and "report" in row["query_sources"]
    items = list(by_key.values())
    if cfg.get("_report_privacy"):
        items = _visible_issues(cfg, items)
    idx = 1
    explicit = (window or {}).get("explicit")
    before = None
    prev_snapshot = previous.get(prefix, {}) if isinstance(previous, dict) else {}
    if not isinstance(prev_snapshot, dict):
        prev_snapshot = {}
    if explicit:
        cutoff, before = periods.comment_bounds(window)
    else:
        cutoff = comments.report_cutoff(prev_snapshot, comments.settings(cfg))
        if compared_from and periods.bounded(window):
            # Comments have exact instants. A legacy date alone means local midnight.
            start, before = periods.comment_bounds(window)
            if len(str(prev_snapshot.get("_ran_at"))) == 10:
                cutoff = start
    phase("reading Confluence")
    got = _read(cfg, "Confluence", [], page_core.gather, cfg, ws, window=window, skip_ids=skip_ids,
                limited=cfg.get("_report_limits"))
    from core import page_summaries
    got = _report_pages(cfg, got, skip_ids)
    if cfg.get("_report_privacy") != "partner":
        page_summaries.fill(cfg, got)
    items += got
    idx = 1
    sharepoint = cfg.get("sharepoint") or {}
    if sharepoint.get("enabled") and ws.get("sharepoint_query"):
        phase("reading SharePoint")
    dated = bool(explicit or compared_from)
    got, idx = _read(cfg, "SharePoint", ([], idx), sources.fetch_sharepoint,
                     dict(sharepoint, _report_limits=cfg.get("_report_limits"), _explicit_period=dated),
                     ws.get("sharepoint_query"), prefix, idx)
    if dated:
        got = [page for page in got if page_core.in_period(page, window["start"], window, cfg.get("_report_limits"))]
    items += _report_pages(cfg, got)
    first_run = prefix not in previous
    for item in items:
        item["workstream"] = prefix
    docs = [it for it in items if it.get("source") != "Jira"]
    citations.assign_doc_tags(docs)
    jira_items = [it for it in items if it.get("source") == "Jira"]
    if jira_items and comments.settings(cfg).get("enabled"):
        phase("reading comments")
    comments.attach(
        cfg, cfg.get("jira") or {}, jira_items,
        cutoff, author=author, before=before)
    note = ""
    if explicit:
        new, changed, dropped = [], [], []
        note = (f"Activity from {window['start']} through {window['end']} includes dated comments "
                "and latest document edits only. Jira status, roadmap, child totals and outstanding "
                "matters are current. Earlier revisions and historical status are unverified.")
    else:
        new, changed, dropped = state.compute_changes(prev_snapshot, items)
    change_block = note or state.build_change_block(new, changed, [], first_run)
    if dropped:
        change_block += "\nPreviously listed material absent. Status unconfirmed."
    epic_rows = epics.build(cfg, ws, items, window, (new, changed, dropped))
    page_core.map_to_epics(
        [it for it in items if it.get("source") == "Confluence"], epic_rows,
        cfg=cfg)
    progress.finish()
    return {
        "items": items,
        "period_note": note,
        "change_block": change_block,
        "snapshot": state.snapshot_items(items),
        "first_run": first_run,
        "compared_from": str(compared_from or ""),
        "new": new,
        "changed": changed,
        "dropped": dropped,
        "epics": epic_rows,
        "loose_pages": [it for it in items
                        if it.get("source") == "Confluence" and not it.get("epic")
                        and not it.get("product_only")],
    }


def _seen_page_ids(prepared):
    seen = set()
    for _ws, row in prepared:
        for item in row.get("items") or []:
            if item.get("page_id"):
                seen.add(str(item["page_id"]))
    return seen


def _inside(page, folder_ids):
    return any(str(a) in folder_ids for a in page.get("ancestor_ids") or [])


def _page_owners(rows, codes, window):
    # A parent shown for context alone cannot establish membership. For an
    # Epic owned in several selected streams use its earliest comparison.
    targets = {}
    owner = {}
    ordered = sorted(codes, key=lambda code: periods.for_scope(window, [code]).get("start") or dt.date.max)
    for code in ordered:
        for epic in rows[code].get("epics") or []:
            key = epic.get("key")
            if key and epic.get("in_scope") and key not in targets:
                targets[key] = epic
                owner[key] = code
    return next(iter(ordered), None), list(targets.values()), owner


def _shared_pages(cfg, found, epics, owner, window, skip_ids):
    """A shared search spans the group. Only attach activity in the owning period."""
    from core import page_summaries
    found = _report_pages(cfg, found, skip_ids)
    # Stage deterministic links before attaching anything to model inputs or
    # exported Epic facts. Inference cannot establish workstream membership.
    page_core.map_to_epics(found, [dict(e, pages=[]) for e in epics], cfg=cfg, infer=False)
    targets = {e["key"]: e for e in epics}
    eligible = []
    for page in found:
        key = page.get("epic")
        code = owner.get(key)
        if code:
            period = periods.for_scope(window, [code])
            if periods.bounded(period) and not page_core.in_period(
                    page, period["start"], period, cfg.get("_report_limits")):
                continue
            targets[key].setdefault("pages", []).append(page)
        elif cfg.get("_workstream_filter"):
            continue
        eligible.append((page, code))
    if cfg.get("_report_privacy") != "partner":
        page_summaries.fill(cfg, [page for page, _ in eligible])
    return eligible


def _attach_product_pages(cfg, groups, prepared, window, skip_ids):
    """Pages from a product space or folder, attached to the owning workstream.

    A product folder is read once. Pages already gathered for a workstream,
    or kept inside a workstream folder, are left to that workstream. A
    product that only sets `confluence_space` still contributes the whole
    space. Only product-wide reviews keep unattributed pages. Those pages
    are listed under the product using the earliest applicable comparison.
    """
    from core import confluence_tree
    from core import pages as page_core
    by_abbrev = {ws["abbrev"]: row for ws, row in prepared}
    seen = _seen_page_ids(prepared)
    stream_folders = set(confluence_tree.folder_ids(cfg, "workstream"))
    for product, streams in groups:
        if not streams:
            continue
        located = confluence_tree.locate_product(cfg, product)
        has_page = product.get("confluence_page") or product.get("confluence_page_id")
        if has_page and (located.get("missing") or not located.get("ancestor_id")):
            cfg.setdefault("_report_limits", set()).add(product.get("abbrev"))
            continue
        if located.get("ancestor_id") and located.get("space"):
            fake_ws = {
                "abbrev": product.get("abbrev") or "",
                "confluence_space": located["space"],
                "confluence_page_id": located["ancestor_id"],
                "confluence_labels": [],
                "product": product.get("abbrev") or "",
            }
        else:
            space = product.get("confluence_space")
            if not space:
                continue
            fake_ws = {
                "abbrev": product.get("abbrev") or "",
                "confluence_space": space,
                "confluence_labels": [],
                "product": product.get("abbrev") or "",
            }
        codes = [ws["abbrev"] for ws in streams]
        shared = periods.for_scope(window, codes)
        first, epics, owner = _page_owners(by_abbrev, codes, window)
        found = page_core.gather(
            cfg, fake_ws, product=product, epics=epics, window=shared, skip_ids=skip_ids,
            limited=cfg.get("_report_limits"))
        # A shared product root is not a dedicated workstream folder.
        dedicated = stream_folders - {located.get("ancestor_id")}
        found = [page for page in found if not _inside(page, dedicated)
                 and str(page.get("page_id") or "") not in seen]
        for page, target in _shared_pages(cfg, found, epics, owner, window, skip_ids):
            if str(page.get("page_id") or "") in seen:
                continue
            seen.add(str(page.get("page_id") or ""))
            if not target:
                page["product_only"] = True
                target = first
            row = by_abbrev[target]
            row["items"].append(page)
            if page.get("product_only"):
                row.setdefault("product_pages", []).append(page)
            elif page.get("epic"):
                pass
            else:
                row.setdefault("loose_pages", []).append(page)
        for ws in streams:
            row = by_abbrev[ws["abbrev"]]
            docs = [it for it in row["items"] if it.get("source") != "Jira"]
            citations.assign_doc_tags(docs)
            loose = [it for it in docs if it.get("source") == "Confluence"
                     and not it.get("epic") and not it.get("product_only")]
            row["loose_pages"] = loose


def _product_pages(prepared, streams):
    abbrevs = {ws["abbrev"] for ws in streams}
    return [item for ws, row in prepared if ws["abbrev"] in abbrevs
            for item in row.get("items") or [] if item.get("product_only")]


def _has_team_page(cfg):
    from core import confluence_tree
    return confluence_tree.has_team_page(cfg)


def _will_read_product_pages(cfg):
    """True when a product folder, or a product space, will be read."""
    from core import confluence_tree
    team = confluence_tree.has_team_page(cfg)
    for product in cfg.get("products") or []:
        if not isinstance(product, dict):
            continue
        if (product.get("confluence_space") or product.get("confluence_page")
                or product.get("confluence_page_id")):
            return True
        if team and confluence_tree.can_match(product):
            return True
    return False


def team_pages(cfg, prepared, window, skip_ids):
    """Changed pages under the team page that sit in no product or workstream folder.

    A page an in-scope Epic owns joins that workstream instead. The rest are
    marked `team_only` and listed once, near the top of the report.
    """
    from core import confluence_tree
    from core import pages as page_core
    if not confluence_tree.has_team_page(cfg):
        return []
    root = confluence_tree.team_root_id(cfg)
    space = confluence_tree.team_space(cfg)
    if not root or not space:
        cfg.setdefault("_report_limits", set()).add("TEAM")
        return []
    folders = set(confluence_tree.folder_ids(cfg))
    folders.discard(root)
    seen = _seen_page_ids(prepared)
    by_abbrev = {ws["abbrev"]: row for ws, row in prepared}
    _, epics, owner = _page_owners(by_abbrev, by_abbrev, window)
    fake_ws = {"abbrev": "TEAM", "confluence_space": space,
               "confluence_page_id": root, "confluence_labels": []}
    found = page_core.gather(
        cfg, fake_ws, epics=None, window=periods.for_scope(window, by_abbrev), skip_ids=skip_ids,
        limited=cfg.get("_report_limits"))
    found = [page for page in found if not _inside(page, folders)
             and str(page.get("page_id") or "") not in seen
             and str(page.get("page_id") or "") != root]
    team = []
    for page, target in _shared_pages(cfg, found, epics, owner, window, skip_ids):
        if target:
            row = by_abbrev[target]
            row["items"].append(page)
            continue
        page["team_only"] = True
        team.append(page)
    return team


def section_material(cfg, row, names=True):
    """The exact text `pm report` and `pm warm` send for one workstream."""
    from core import pages as page_core
    opts = page_core.settings(cfg)
    entries = []
    abbrev = None
    for epic in row.get("epics") or []:
        for item in epic.get("items") or []:
            if item.get("workstream"):
                abbrev = item["workstream"]
                break
    epic_keys = {epic.get("key") for epic in row.get("epics") or [] if epic.get("key")}
    for record in row.get("registers") or []:
        scope = record.get("scope") or {}
        if scope.get("workstream") and scope.get("workstream") != abbrev:
            continue
        if scope.get("product"):
            # Product and portfolio entries join this section only when an
            # Epic in this workstream owns them.
            pass
        elif scope.get("workstream") and scope.get("workstream") != abbrev:
            continue
        for entry in record.get("entries") or []:
            matched = entry.get("epic") if entry.get("epic") in epic_keys else ""
            if not matched:
                for key in entry.get("keys") or []:
                    if key in epic_keys:
                        matched = key
                        break
            if scope.get("product") or not scope:
                if not matched:
                    continue
            copied = dict(entry)
            copied["epic"] = matched
            entries.append(copied)
    return model.build_grouped_material(
        row.get("epics") or [],
        row.get("loose_pages") or [],
        comment_budget=comments.settings(cfg)["section_chars"],
        page_budget=opts["section_chars"],
        register_entries=entries,
        names=names,
    )


def _audience_summaries(cfg, groups, prepared, sections, who):
    """One model call per product. Leadership may cite Epics, not child keys."""
    from core import prompts
    by_ws = {ws["abbrev"]: (ws, row, body) for (ws, row), (_w, body) in zip(prepared, sections)}
    summaries = []
    roles = ("waiting", "risks", "dependencies")
    role_names = [prompts.heading(cfg, "report.section", role) for role in roles]
    for product, streams in groups:
        facts = []
        allowed = []
        docs = []
        for ws in streams:
            row = by_ws.get(ws["abbrev"], (None, {}, ""))[1]
            body = by_ws.get(ws["abbrev"], (None, {}, ""))[2]
            for epic in row.get("epics") or []:
                if not epic.get("key"):
                    continue
                if who == "partner" and not audience.partner_visible_epic(
                        epic, ws, audience.settings(cfg)["partner"]):
                    continue
                allowed.append(epic["key"])
                done = epic.get("children_done") or 0
                total = epic.get("children_total") or 0
                due = f" | due {epic['due']}" if epic.get("due") else ""
                signal = epic.get("signal") or ""
                reason = epic.get("signal_reason") or ""
                if signal == "At risk" and reason:
                    signal = f"{signal}: {reason}"
                facts.append(
                    f"- [{epic['key']}] {epic.get('summary')} | {ws['abbrev']} | "
                    f"{epic.get('status')} | {done} of {total} done{due} | {signal}"
                )
            for item in row.get("items") or []:
                if item.get("source") == "Jira":
                    continue
                kind = (item.get("kind") or "").lower()
                if kind in ("decision", "risk", "dependency") or item.get("is_new"):
                    docs.append(item)
        if who == "partner" and not facts:
            continue
        from core import checklist
        goal = checklist.product_goal(product) or "none"
        if who == "partner":
            text = _partner_facts(cfg, product, streams, by_ws)
        else:
            text = f"Product Goal: {goal}\n\nEpics:\n" + ("\n".join(facts) or "- none")
        if who == "leadership":
            if docs:
                lines = []
                for page in docs[:5]:
                    summary = f" {page['summary']}" if page.get("summary") else ""
                    lines.append(
                        f"- [{page.get('ref') or 'D?'}] {page.get('kind') or page.get('type')}: "
                        f"{page.get('title')}.{summary}"
                    )
                text += "\n\nDocuments:\n" + "\n".join(lines)
            reg_lines = []
            scoped = report_render.leadership_registers(
                _register_records_from(prepared), product, streams)
            for record in scoped:
                for entry in record.get("entries") or []:
                    if entry.get("change") not in ("new", "changed"):
                        continue
                    reg_lines.append(
                        f"- [{entry.get('ref') or 'D?'}] {record.get('type')}, "
                        f"{entry.get('change')}, {entry.get('status') or ''}: "
                        f"{entry.get('title')}. {entry.get('summary') or ''}".rstrip()
                    )
                    if entry.get("ref"):
                        allowed.append(entry["ref"])
            if reg_lines:
                text += "\n\nRegisters:\n" + "\n".join(reg_lines)
            team = []
            for ws in streams:
                body = by_ws.get(ws["abbrev"], (None, {}, ""))[2]
                pulled = report_render.extract_sections(body, role_names)
                waiting_name = prompts.heading(cfg, "report.section", "waiting")
                for name in role_names:
                    chunk = report_render.strip_links(pulled.get(name) or "")
                    if not chunk:
                        continue
                    if name == waiting_name:
                        team.append(
                            f"{ws['abbrev']}, open decisions not marked for leadership: {chunk}")
                    else:
                        team.append(f"{ws['abbrev']}, {name}: {chunk}")
            if team:
                text += "\n\nFrom the team reports:\n" + "\n".join(team)
            marked = []
            other = []
            for record in scoped:
                if record.get("type") != "decision":
                    continue
                for entry in record.get("entries") or []:
                    if (entry.get("change") not in ("new", "changed")
                            or registers.disposition("decision", entry.get("status")) != "outstanding"):
                        continue
                    line = (
                        f"- [{entry.get('ref') or 'D?'}] {entry.get('title')}. "
                        f"{entry.get('summary') or ''}".rstrip()
                    )
                    if report_render._marked_for(entry, "leadership"):
                        marked.append(line)
                    else:
                        other.append(line)
            text += "\n\nDecisions marked for leadership:\n" + ("\n".join(marked) or "- none")
            if other:
                text += ("\n\nOther open decisions (not marked for leadership):\n"
                         + "\n".join(other[:8]))
        if prepared and prepared[0][1].get("period_note"):
            text = prepared[0][1]["period_note"] + "\n" + text
        if model.facts_only(cfg):
            summaries.append("")
            continue
        model.tick(cfg["model"],
                   f"{product.get('abbrev') or 'product'} — writing the summary")
        if who == "leadership":
            body = model.infer_leadership(cfg["model"], product, text, cfg=cfg)
            base = ((cfg.get("jira") or {}).get("base_url") or "").rstrip("/")
            cite = {key: (key, f"{base}/browse/{key}") for key in allowed if "-" in str(key) and not str(key).startswith("D")}
            for page in docs:
                if page.get("ref"):
                    cite[page["ref"]] = (page.get("title") or page["ref"], page.get("url") or "")
            body, removed = citations.resolve(body, cite)
            body = citations.link_keys(body, cite)
            if removed:
                print(f"  ({product.get('abbrev')}: {removed} citation removed — not in the material)")
        else:
            product = dict(name=audience.partner_text(product.get("name"), cfg) or "Work")
            facts = audience.partner_text(text, cfg)
            narrative = model.infer_partner(cfg["model"], product, facts, cfg={"_prompts": cfg.get("_prompts")})
            body = audience.partner_narrative(narrative, facts, cfg)
        summaries.append(body)
    return summaries


def _partner_facts(cfg, product, streams, by_ws):
    """Feature names, status phrases, and progress. No keys or team names."""
    opts = audience.settings(cfg)["partner"]
    lines = [f"Product: {audience.partner_text(product.get('name'), cfg)}", "", "Features:"]
    docs = []
    for ws in streams:
        row = by_ws.get(ws["abbrev"], (None, {}, ""))[1]
        for epic in row.get("epics") or []:
            if not epic.get("key"):
                continue
            if not audience.partner_visible_epic(epic, ws, opts):
                continue
            total = epic.get("children_total") or 0
            done = epic.get("children_done") or 0
            phrase = {"new": "Planned", "done": "Delivered"}.get(
                (epic.get("status_category") or "").lower(), "In progress")
            target = periods.parse_date(epic.get("due")) if opts.get("show_target_dates") else None
            due = f" | target {target}" if target else ""
            count = f"{done} of {total} items complete" if total else "no backlog items"
            lines.append(f"- {epic.get('summary') or 'Feature'} | {phrase} | {count}{due}")
            titles = []
            for item in epic.get("items") or []:
                if not audience.partner_visible_epic(item, ws, opts):
                    continue
                if (item.get("status_category") or "").lower() == "done":
                    titles.append(audience.partner_text(item.get("summary"), cfg))
            if titles:
                lines.append("  Currently done: " + ", ".join(titles))
        for item in row.get("items") or []:
            if item.get("source") == "Jira":
                continue
            if audience.partner_visible_page(item, opts):
                docs.append(item)
    if not any(line.startswith("- ") for line in lines):
        lines.append("- none")
    if docs:
        lines.append("")
        lines.append("Documents:")
        for page in docs[:5]:
            summary = f" {page['summary']}" if page.get("summary") else ""
            lines.append(f"- {page.get('title') or 'page'}.{summary}")
    return "\n".join(lines)


def stamp_register_entries(row):
    """Attach matched register entries to the Epic that owns them."""
    by_key = {epic.get("key"): epic for epic in row.get("epics") or [] if epic.get("key")}
    abbrev = ""
    for epic in row.get("epics") or []:
        for item in epic.get("items") or []:
            if item.get("workstream"):
                abbrev = item["workstream"]
                break
    for record in row.get("registers") or []:
        scope = record.get("scope") or {}
        if scope.get("workstream") and abbrev and scope.get("workstream") != abbrev:
            continue
        for entry in record.get("entries") or []:
            matched = entry.get("epic") if entry.get("epic") in by_key else ""
            if not matched:
                for key in entry.get("keys") or []:
                    if key in by_key:
                        matched = key
                        break
            if not matched:
                continue
            copied = dict(entry)
            copied["register_type"] = record.get("type")
            by_key[matched].setdefault("register_entries", []).append(copied)


def _dependency_lines(cfg, prepared):
    """Blocker links for items already marked blocked. Capped inside collect."""
    from core import dependencies
    issues = []
    known = set()
    for _ws, row in prepared:
        for epic in row.get("epics") or []:
            if epic.get("key"):
                known.add(epic["key"])
            for item in epic.get("items") or []:
                known.add(item.get("key"))
                issues.append(item)
        for item in row.get("items") or []:
            if item.get("key"):
                known.add(item["key"])
                if item.get("source") == "Jira":
                    issues.append(item)
    try:
        rows = dependencies.collect(cfg, issues, limit=15)
    except Exception:                              # noqa: BLE001
        return []
    return dependencies.lines_for(rows, known)


def _append_delivery(cfg, report, profile):
    mode = (profile or {}).get("metrics") or "none"
    if mode == "none":
        return report
    try:
        from commands import metrics as metrics_cmd
        opts = metrics_cmd.settings(cfg)
        today = dt.date.today()
        if mode == "headline":
            progress.start("Measuring delivery")
            extra = metrics_cmd.render_headline(
                metrics_cmd.gather(cfg, opts["weeks"]), opts["weeks"],
                year_end=opts["year_end"], today=today)
        elif mode == "sprint":
            progress.start("Measuring the open sprint")
            sprint_name, groups = metrics_cmd.gather_sprint(cfg)
            extra = metrics_cmd.render_sprint_context(
                sprint_name, groups, year_end=opts["year_end"])
        elif mode == "pulse":
            progress.start("Measuring delivery")
            extra = metrics_cmd.render_pulse(
                metrics_cmd.gather(cfg, opts["weeks"]), opts["weeks"],
                year_end=opts["year_end"], today=today)
        else:
            return report
    except Exception as exc:                              # noqa: BLE001
        print(f"Delivery note skipped: {explain(exc)}")
        return report + "\nDelivery metrics unavailable. Review metrics for the same scope and period.\n"
    return report.rstrip() + "\n\n" + extra


def _known_issues(prepared):
    """{key: (key, url)} for every Jira issue and Epic the report gathered."""
    known = {}
    for _ws, row in prepared:
        for item in row.get("items") or []:
            if item.get("source") == "Jira" and item.get("key") and item.get("url"):
                known[item["key"]] = (item["key"], item["url"])
        for epic in row.get("epics") or []:
            if epic.get("key") and epic.get("url"):
                known.setdefault(epic["key"], (epic["key"], epic["url"]))
    return known


def _register_records_from(prepared):
    for _ws, row in prepared:
        if row.get("registers"):
            return row["registers"]
    return []


def _facts(row):
    if row.get("period_note"):
        return "Current Jira context and dated activity. No checkpoint comparison."
    if row["first_run"]:
        return "First snapshot. No prior comparison."
    return (f"Observed changes | {len(row['new'])} newly listed, "
            f"{len(row['changed'])} changed, {len(row['dropped'])} absent. "
            "Check absent records at source.")


def _source_advice(cfg, args, who, window):
    """Only teach a replay when it stays local and leaves comparison history intact."""
    from core import next_steps, report_profiles
    if (report_profiles.privacy(who) != "pm" or report_profiles.sources_mode(who, args) == "full"
            or getattr(args, "publish", False)):
        return
    shortcut = None
    if (window.get("explicit") and model.facts_only(cfg) and cfg.get("_config_path")
            and not getattr(args, "out", None)):
        period = (f"--sprint id:{int(window['sprint_id'])}" if window.get("sprint_id")
                  else f"--since {window['start']}")
        operation = f"report --facts --audience {who} {period} --sources full"
        if getattr(args, "json", False):
            operation += " --json"
        if getattr(args, "plain", False):
            operation += " --plain"
        # Replaying a historical report in another folder must keep its profile.
        shortcut = next_steps.command(cfg, next_steps.scoped(args, operation), portable=True)
    if shortcut:
        print("For a new factual draft with full source tables, check the period and use\n  " + shortcut)
    else:
        print("For full source tables, keep this profile, folder, scope, audience and drafting mode. "
              "Choose an explicit period to leave comparison history unchanged.")


def run(cfg, args):
    from core import health
    if health.limited(cfg, args):
        args.knowledge_limited = True
        print("Local knowledge may be incomplete. Check originals before relying on absence.", file=sys.stderr)
    """Entry point called by pm.py."""
    selected = cfg["_workstreams"]

    from core import report_profiles
    profile_id = report_profiles.resolve(cfg, args)
    profile = report_profiles.get(profile_id)
    who = profile_id
    print(f"Preparing a local draft for {who}. Review before distribution.", flush=True)
    privacy = profile["privacy"]
    if privacy == "partner" and getattr(args, "publish", False):
        sys.exit("Read a partner report before it leaves. "
                 "Review the saved draft in this profile before approving distribution.")
    refs = getattr(args, "leadership_ref", None) or []
    confirmed = getattr(args, "confirm_leadership_sharing", False)
    selection = getattr(args, "leadership_selection", None)
    if selection:
        from core import private_context
        if refs or privacy != "leadership" or not confirmed:
            sys.exit("Use --leadership-selection without --leadership-ref, only with --audience leadership "
                     "and --confirm-leadership-sharing after review.")
        try:
            name, positions = selection.split(":")
            refs = private_context.references(cfg, name, [int(n) for n in positions.split(",")])
        except (ValueError, KeyError, TypeError):
            sys.exit("Check the saved question and original numbers. Use --leadership-selection NAME:1,2.")
    if refs or confirmed:
        if privacy != "leadership" or not confirmed or not 1 <= len(refs) <= 5:
            sys.exit("Use one to five --leadership-ref selections with --audience leadership "
                     "and --confirm-leadership-sharing only after checking permission.")
        evidence_cfg = dict(cfg, workstreams=[dict(w) for w in cfg["workstreams"]],
                            _report_cached=bool(getattr(args, "cached", False)),
                            _report_stream_filter=bool(getattr(args, "workstream", None)))
    cfg = model.optional_drafting(_report_config(cfg, privacy), args)
    cfg["_draft_audience"] = who
    cfg["_products"] = [p for p, _ in product_core.group_workstreams(cfg, selected)]
    state_path = audience.state_path(cfg, who, args)
    expected = resources.revision(state_path)
    previous = state.load_checkpoint(state_path)
    new_state = dict(previous)   # keep untouched workstreams' memory intact

    projects = []
    for ws in selected:
        project = workstreams.project_of(cfg, ws)
        if project and project not in projects:
            projects.append(project)
    try:
        window = periods.resolve(
            cfg, args, default_start=None, projects=projects)
    except periods.WindowError as exc:
        sys.exit(str(exc))

    if window.get("sprint_id"):
        sprint_name = window["label"]
        if privacy == "partner":
            cfg["_partner_private"] = {window["label"]}
            window["label"] = f"Activity from {window['start']} to {window['end']}"
        else:
            window["label"] = periods.describe(window)
    if not window["explicit"]:
        window["label"] = "Changes since the last comparison for each workstream or first look"
    if cfg.get("registers"):
        progress.start("Reading registers")
    collection = periods.report_collection(window, previous, selected)
    found_registers, skip_ids = registers.gather(cfg, collection, previous, tolerate_errors=True)
    register_memory = registers.saved_memory(cfg, found_registers)
    cfg.pop("_register_memory", None)
    if privacy == "partner":
        audience.remember_private(cfg, found_registers)
    found_registers = [attributed(record, who) for record in _report_registers(cfg, found_registers, skip_ids)]
    prepared = []
    total = len(selected)
    for index, ws in enumerate(selected, 1):
        # Eligibility is unknown until this read finishes. Do not preview internal scope names.
        label = ("Checking partner eligibility" if privacy == "partner" else
                 progress.numbered(index, total, f"{ws['name']} ({ws['abbrev']})"))
        row = prepare(cfg, ws, previous, collection, skip_ids=skip_ids,
                      progress_label=label, author=report_profiles.names_people(who))
        row["registers"] = found_registers
        stamp_register_entries(row)
        if privacy != "partner" and not window["explicit"] and not row["first_run"]:
            print(f"  changes: {len(row['new'])} new, "
                  f"{len(row['changed'])} changed, "
                  f"{len(row['dropped'])} dropped")
        prepared.append((ws, row))
        snapshot = dict(row["snapshot"])
        snapshot["_ran_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        new_state[ws["abbrev"]] = snapshot

    groups = product_core.group_workstreams(cfg, [ws for ws, _row in prepared])
    team = []
    if len(selected) == len(cfg["workstreams"]) and _has_team_page(cfg):
        progress.start("Reading team pages")
        team = _read(cfg, "Confluence", [], team_pages, cfg, prepared, collection, skip_ids)
    if _will_read_product_pages(cfg):
        progress.start("Reading product pages")
    _read(cfg, "Confluence", None, _attach_product_pages, cfg, groups, prepared, collection, skip_ids)

    if privacy == "partner":
        prepared = audience.partner_rows(cfg, prepared)
        names = cfg["_partner_private"]
        groups = product_core.group_workstreams(cfg, [ws for ws, _ in prepared])
        visible_codes = {ws["abbrev"] for ws, _ in prepared}
        new_state = dict(previous, **{code: new_state[code] for code in visible_codes})

    sections = []
    all_items = []
    section_roles = report_profiles.sections(who)
    if section_roles and not model.facts_only(cfg):
        model.announce(cfg["model"], len(prepared), "Drafting the report")

    for ws, row in prepared:
        if not section_roles or model.facts_only(cfg):
            sections.append((ws, _facts(row) if section_roles else ""))
            all_items += row["items"]
            continue
        model.tick(cfg["model"],
                   f"{ws['abbrev']} — writing the section, "
                   f"{len(row['items'])} items")
        body = model.infer_report_section(
            cfg["model"], cfg["output"]["audience"],
            ws, row["items"], row["change_block"],
            comment_budget=comments.settings(cfg)["section_chars"],
            cfg=cfg, material=section_material(
                cfg, row, names=report_profiles.names_people(who)),
            section_roles=section_roles)
        if model.facts_only(cfg):
            body = _facts(row)
        elif body:
            body = "_Generated draft for review._\n\n" + body
        cmap = citations.citation_map(row["items"])
        body, removed = citations.resolve(body, cmap)
        body = citations.link_keys(body, cmap)
        if removed:
            print(f"  ({ws['abbrev']}: {removed} citation removed — not in the material)")
            noun = "citation" if removed == 1 else "citations"
            verb = "it was" if removed == 1 else "they were"
            body = body.rstrip() + f"\n\n_{removed} {noun} removed: {verb} not in the material._\n"
        sections.append((ws, body))
        all_items += row["items"]

    if window.get("explicit"):
        print(f"Window: {window['label']} (this run does not move the "
              "last-report memory).")
    else:
        # `_registers` is not a workstream abbrev; state walks abbrevs only.
        new_state["_registers"] = {**(previous.get("_registers") or {}),
                                   **register_memory}

    scope_note = ""
    if len(selected) < len(cfg["workstreams"]):
        scope_note = (" Scope: "
                      + ", ".join(w["abbrev"] for w in selected) + ".")

    base = ((cfg.get("jira") or {}).get("base_url") or "").rstrip("/")
    for _ws, row in prepared:
        for epic in row.get("epics") or []:
            if epic.get("key") and not epic.get("url") and base:
                epic["url"] = f"{base}/browse/{epic['key']}"
    window = _comparison_window(window, prepared, privacy == "partner")
    if privacy == "leadership":
        summaries = _audience_summaries(cfg, groups, prepared, sections, privacy)
        epic_keys = {e["key"] for _, row in prepared for e in row["epics"] if e.get("key")}
        for _, row in prepared:
            row["leadership_facts"] = _leadership_facts(cfg, row, epic_keys)
        report = report_render.render_leadership(cfg, groups, prepared, summaries, window)
        if not found_registers:
            report += "\nNo in-scope registers available. Decisions and risks may be missing.\n"
    elif privacy == "partner":
        opts = audience.settings(cfg)["partner"]
        visible = [e for _, row in prepared for e in row["epics"]]
        summaries = _audience_summaries(cfg, groups, prepared, sections, privacy)
        report = report_render.render_partner(cfg, groups, prepared, summaries, window)
        allowed = {epic["key"] for epic in visible} if opts.get("include_jira_links") else set()
        report, removed = audience.redact(report, names, allowed, drop_all_keys=not opts.get("include_jira_links"))
        if removed:
            print(f"{removed} line{'s' if removed != 1 else ''} removed")
    else:
        dependency_lines = _dependency_lines(cfg, prepared)
        report = report_render.render_pm(
            cfg, groups, prepared, sections, window, scope_note, who=who,
            team_pages=team, sources=report_profiles.sources_mode(who, args),
            dependencies=dependency_lines)
    notice = model.drafting_notice(cfg)
    if notice:
        report = report.replace("\n", "\n\n" + notice + "\n\n", 1)
    limitations = []
    if cfg.get("_register_incomplete"):
        limitations.append("Coverage incomplete. Confirm outstanding requests before sharing." if privacy == "partner"
                           else "Register coverage incomplete. Some decisions or risks may be missing. Check access and search limits.")
    if window["explicit"]:
        period_note = prepared[0][1]["period_note"] if prepared else "Historical status unverified."
        if privacy == "partner":
            period_note = "Activity in the selected period. Status reflects the current check."
        report = report.replace("\n", "\n\n" + period_note + "\n", 1)
    else:
        if privacy != "partner":
            report = report.replace("\n", "\n\nJira status, roadmap and outstanding items reflect the current check.\n", 1)
        report = _append_delivery(cfg, report, profile)
    limited = cfg["_report_limits"] or cfg.get("_dropped_content_types")
    if limited:
        limitations.append("Source coverage incomplete. Check Jira, Confluence and configured document sources.")
        if privacy != "partner":
            limitations.append("Check access and limits for " + ", ".join(sorted(map(str, limited))) + ".")
    if limitations:
        report = report.replace("\n", "\n\n" + "\n".join(limitations) + "\n", 1)
    if privacy != "partner":
        known = _known_issues(prepared)
        if privacy == "leadership":
            known = {key: value for key, value in known.items() if key in epic_keys}
        report = citations.link_keys(report, known)
    if privacy == "leadership":
        names = {item.get(field) for _, row in prepared for item in row["items"]
                 for field in ("assignee", "updated_by")}
        child_keys = {item["key"] for _, row in prepared for item in row["items"]
                      if item.get("key")} - epic_keys
        report = "\n".join(line for line in report.splitlines()
                           if not child_keys.intersection(re.findall(r"\b[A-Z][A-Z0-9]+-\d+\b", line))
                           and not any(n and n != "Unassigned" and n in line for n in names))
        if refs:
            from core import report_evidence
            report += "\n\n" + "\n".join(report_evidence.selected(evidence_cfg, refs, names)) + "\n"
    from core import locations
    comparisons = {}
    starts = []
    for ws, row in prepared:
        code = ws["abbrev"]
        comparisons[code] = new_state[code]["_ran_at"]
        start = row.get("compared_from") or ("first look" if row["first_run"] else "previous date unavailable")
        if not window["explicit"]:
            prior = (previous.get(code) or {})
            token = prior.get("_ran_at") if isinstance(prior, dict) else None
            if privacy != "partner":
                print(f"{code} | " + artifacts.previous_link(cfg, "report", code, token, start))
            starts.append(f"{code} from {start}")
    if privacy != "partner":
        scope = ", ".join(starts or comparisons)
        report = report.replace("\n", f"\n\nWorkstreams | {scope}\n", 1)
        if window["sprint_id"]:
            sprint = locations.sprint(cfg, {"id": window["sprint_id"], "name": sprint_name}, markdown=True)
            report = report.replace("\n", "\n" + sprint + "\n", 1)
    naming = dict(cfg)
    if getattr(args, "product", None) and not getattr(args, "workstream", None):
        naming["_work_code"] = "-".join(p["abbrev"] for p, streams in groups)
    out_path = output.place(
        cfg, audience.output_name(naming, who, dt.date.today().isoformat()),
        getattr(args, "out", None))
    advance = bool(prepared) and not (window.get("explicit") or limited or cfg.get("_register_incomplete"))
    companion_text = None
    if getattr(args, "json", False):
        import json
        if privacy != "pm":
            payload = _shared_export(who, window, report)
        else:
            payload = {"audience": who, "window": window, "products": [], "markdown": report,
                       "team_pages": team}
            if window["explicit"]:
                payload["period_note"] = period_note
            for product, streams in groups:
                block = {"abbrev": product.get("abbrev") or "", "workstreams": [],
                         "pages": _product_pages(prepared, streams)}
                for ws in streams:
                    row = next(r for w, r in prepared if w["abbrev"] == ws["abbrev"])
                    section = next((body for w, body in sections if w["abbrev"] == ws["abbrev"]), "")
                    block["workstreams"].append({
                        "abbrev": ws["abbrev"],
                        "epics": row.get("epics") or [],
                        "pages": [it for it in row["items"] if it.get("source") != "Jira"
                                  and not it.get("product_only")],
                        "section": section,
                    })
                payload["products"].append(block)
        if privacy == "pm" and (notice or limited or cfg.get("_register_incomplete")):
            payload["warnings"] = ([notice] if notice else []) + (
                ["Source coverage incomplete."] if limited or cfg.get("_register_incomplete") else [])
        companion_text = json.dumps(payload, default=str, indent=2)
    with artifacts.draft(cfg, args, out_path, "report", who, window.get("label"),
                         state_path, expected, new_state if advance else None,
                         comparisons=comparisons if advance else {}, limited=bool(limitations),
                         content_id=artifacts.digest(report),
                         expected_files=artifacts.report_revisions(report, companion_text),
                         partner_reviewed=privacy == "partner" and bool(prepared),
                         repeat=None if refs or selection else dict(
                             since=getattr(args, "since", None),
                             sprint=("id:" + str(window["sprint_id"])) if window.get("sprint_id") else None,
                             sources=getattr(args, "sources", None), facts=bool(getattr(args, "facts", False)),
                             cached=bool(getattr(args, "cached", False)), product=getattr(args, "product", None),
                             workstream=getattr(args, "workstream", None))) as out_path:
        with output.required_file(out_path, state_path) as fh:
            fh.write(report)

        if companion_text is not None:
            json_path = artifacts.companion(out_path)
            with output.required_file(json_path, state_path) as fh:
                fh.write(companion_text)
        if cfg.get("_register_incomplete"):
            print("Register coverage incomplete. Previous report memory unchanged.")
        elif limited:
            print("Source coverage incomplete. Previous report memory unchanged.")
        calls = int((cfg.get("model") or {}).get("_calls") or 0)
        hits = int((cfg.get("model") or {}).get("_cache_hits") or 0)
        if not getattr(args, "journey", False):
            print(f"{calls} model call(s), {hits} already cached.")
        if not getattr(args, "result_json", False):
            shown, rest = (report, 0) if getattr(args, "journey", False) else terminal.preview(report)
            print()
            terminal.show(shown, args)
            if rest:
                print(f"\n({rest} more lines in the file.)")
        sys.stdout.flush()
    plain = getattr(args, "plain", False)
    print("\nDone. Report written to: " + locations.file(out_path, plain))
    if getattr(args, "json", False):
        print("Companion JSON: " + locations.file(json_path, plain))
    if getattr(args, "result_json", False):
        from pathlib import Path
        args.result = dict(markdown=str(Path(out_path).absolute()), audience=who,
                           limited=bool(limited or cfg.get("_register_incomplete")))
        if args.json:
            args.result["json"] = str(Path(json_path).absolute())
    if advance:
        print("Report comparison saved for this audience.")
    elif window.get("explicit"):
        print("Explicit window. Report comparison unchanged.")
    if cfg.get("learn_commands", True):
        _source_advice(cfg, args, who, window)
    if getattr(args, "publish", False):
        from commands import publish as pub
        if limitations:
            sys.exit("Incomplete report saved locally. Restore coverage before publishing.")
        print("Local report complete. Starting external publishing.")
        pub.publish_file(cfg, args, out_path, prepared=report,
                         labels=["pm-report", f"pm-audience-{who}"])
