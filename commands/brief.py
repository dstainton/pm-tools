"""`pm brief` — meeting prep for one audience, and the debrief afterwards.

Prep is deterministic: per product, what changed since you last met *that*
audience, the decisions you need from them, and the risks worth their
attention. Debrief asks the local model to turn scribbles into a decision
list and an action list; `--apply` creates the action tickets after a preview.
"""

from core import artifacts
from core import resources
from core.diagnostics import explain
import contextlib
import datetime as dt
import json
import hashlib
import os
import re
import sys

import requests

from commands import awareness, knowledge as knowledge_cli, report, today as today_cmd
from core import (
    checklist, citations, comments, conventions, filters, model, output, paths, progress, prompts, queries, registers,
    render, sources, state, terminal, workstreams, writes,
)
from core import audience as audience_core
from core import products as product_core


def _slug(name):
    text = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return text or "audience"


def _state_path(cfg, audience):
    return os.path.join(paths.briefs_dir(cfg), f"{_slug(audience)}.json")


def _meeting_path(cfg, name):
    """Retain compatible legacy memory and keep alternate selections separate."""
    primary = _state_path(cfg, name)
    previous = state.load_checkpoint(primary)
    streams = cfg.get("_workstreams") or []
    scope = {p["abbrev"]: sorted(w["abbrev"] for w in group)
             for p, group in product_core.group_workstreams(cfg, streams)}
    mismatch = previous.get("_audience", name) != name
    if "_scope" in previous:
        mismatch |= previous["_scope"] != scope
    else:
        old = {key for key in previous if not key.startswith("_")}
        groups = product_core.group_workstreams(cfg, cfg.get("workstreams", streams))
        mismatch |= bool(old and (old != set(scope) or any(
            p["abbrev"] in scope and len(group) != len(scope[p["abbrev"]]) for p, group in groups)))
    if not mismatch:
        return primary
    key = hashlib.sha256(json.dumps([name, scope], sort_keys=True).encode()).hexdigest()[:20]
    return primary + "." + key


def _as_items(issues):
    items = []
    for issue in issues:
        items.append({
            "uid": issue["key"],
            "title": issue.get("summary") or issue["key"],
            "watch": issue.get("status") or "",
            "ref": issue["key"],
            "url": issue.get("url") or "",
        })
    return items


def _needs(issues, cfg):
    rows = []
    for issue in issues:
        kind = today_cmd.classify_need(issue, untouched_days=3, cfg=cfg)
        if not kind:
            continue
        rows.append((kind, issue))
    rank = {"overdue": 0, "blocked": 1, "unassigned": 2, "untouched": 3}
    rows.sort(key=lambda r: (rank.get(r[0], 9), r[1].get("key") or ""))
    return rows[:3]


def _risk_cql(ws, cfg=None):
    """Pages the workstream labelled as risks.

    The label is the author's statement. A title that happens to contain
    the word is not, and a title that does not is still a risk page.
    """
    labels = [str(label).strip() for label in (ws.get("confluence_labels") or [])]
    wanted = str(conventions.get(cfg, "risk_label") or "risk").lower()
    risk = next((label for label in labels if label.lower() == wanted), None)
    from core import confluence_tree
    located = confluence_tree.locate_workstream(cfg, ws)
    space = located.get("space") or ws.get("confluence_space")
    if risk and space and not located.get("missing"):
        cql = queries.render(cfg, "brief.risk_pages", space=space, label=risk)
        if located.get("ancestor_id"):
            cql += " AND " + queries.render(
                cfg, "confluence.ancestor", page_id=located["ancestor_id"])
        return cql
    if located.get("missing"):
        return None
    return workstreams.confluence_cql(ws, cfg)


def _risks(cfg, ws, since=None):
    cql = _risk_cql(ws, cfg)
    if not cql:
        return []
    items, _idx = sources.fetch_confluence(
        cfg["confluence"], cql, ws["abbrev"], 1, since=since, full_cfg=cfg)
    return items[:3]


def prep_level(cfg, args, previous):
    """Profile for this brief.

    An explicit `--audience` wins. A saved leadership, partner, or pm depth
    stays with that meeting. A saved generic `work` depth does not hide the
    role's own documents.
    """
    from core import report_profiles
    if getattr(args, "audience", None):
        return report_profiles.resolve(cfg, args)
    saved_profile = (previous or {}).get("_profile")
    if saved_profile in report_profiles.PROFILES:
        return saved_profile
    saved = (previous or {}).get("_audience_level")
    if saved in ("leadership", "partner", "pm"):
        return saved
    return report_profiles.resolve(cfg, None)


def gather(cfg, audience_name, window=None, author=True):
    from core import window as periods
    streams = cfg.get("_workstreams") or []
    prev = state.load_checkpoint(cfg.get("_meeting_path") or _state_path(cfg, audience_name))
    explicit = (window or {}).get("explicit")
    last = prev.get("_last")
    groups = product_core.group_workstreams(cfg, streams)
    scope = {p["abbrev"]: sorted(ws["abbrev"] for ws in group) for p, group in groups}
    snapshot = {"_scope": scope}
    # Old snapshots identify products but cannot distinguish sibling streams.
    if "_scope" in prev:
        changed_scope = prev["_scope"] != scope
    else:
        prior_products = {key for key in prev if not key.startswith("_")}
        configured = product_core.group_workstreams(cfg, cfg.get("workstreams", streams))
        partial_product = any(len(scope[p["abbrev"]]) < len(group) for p, group in configured
                              if p["abbrev"] in scope)
        changed_scope = bool(prior_products and (prior_products != set(scope) or partial_product))
    cfg["_brief_scope_changed"] = changed_scope
    limited = set()
    privacy = cfg.get("_report_privacy")
    jira_limits = cfg.get("_report_limits", set())
    cfg["jira"] = dict(cfg["jira"], _report_limits=jira_limits)
    sections = []
    cfg["_brief_incomplete"] = False
    seen = 0
    for product, group in groups:
        product_issues = []
        private_issues = []
        product_pages = []
        for ws in group:
            seen += 1
            name = progress.numbered(seen, len(streams), f"{ws.get('name')} ({ws.get('abbrev')})")
            progress.start(f"{name} — reading Jira")
            jql = workstreams.scope_jql(cfg, ws, "lint")
            if jql and (window or {}).get("sprint_id"):
                jql = f"({jql}) AND sprint = {int(window['sprint_id'])}"
            issues = (sources.fetch_jira_detailed(cfg["jira"], jql, include_links=True)
                      if jql else [])
            if jira_limits:
                cfg["_brief_incomplete"] = True
            if privacy:
                private_issues.extend(today_cmd._tag_issue(i, ws, product) for i in issues)
                # Detailed Jira reads call the parent field "epic". Strip denied
                # parents and links on copies, preserving the private delivery view.
                issues = report._visible_issues(cfg, [dict(i, parent=i.get("epic")) for i in issues])
                for issue in issues:
                    issue["epic"] = issue.pop("parent")
            cutoff = comments.audience_cutoff(last, comments.settings(cfg))
            before = None
            if explicit:
                cutoff, before = periods.comment_bounds(window)
            comments.attach(cfg, cfg["jira"], issues, cutoff, author=author, before=before)
            for issue in issues:
                issue["workstream"] = ws["abbrev"]
                product_issues.append(today_cmd._tag_issue(issue, ws, product))
            from core import pages as page_core
            progress.start(f"{name} — reading Confluence")
            try:
                pages = page_core.gather(cfg, ws, window=window or {}, limited=limited)
                product_pages.extend(pages)
            except (requests.RequestException, OSError, ValueError):
                cfg["_brief_incomplete"] = True
        items = _as_items(product_issues)
        from core import epics as epic_core
        epic_rows = []
        for ws in group:
            ws_issues = [issue for issue in product_issues if issue.get("workstream") == ws["abbrev"]]
            report_items = []
            for issue in ws_issues:
                report_items.append({
                    "source": "Jira", "key": issue["key"], "uid": issue["key"],
                    "summary": issue.get("summary") or "",
                    "issuetype": issue.get("issuetype") or "",
                    "status": issue.get("status") or "",
                    "status_category": issue.get("status_category") or "",
                    "parent": issue.get("epic"),
                    **audience_core.restriction_flag(issue),
                    "labels": list(issue.get("labels") or []),
                    "due": issue.get("due_date") or "",
                    "updated": str(periods.parse_date(issue.get("updated")) or ""),
                    "url": issue.get("url") or "",
                })
            epic_rows.extend(epic_core.build(cfg, ws, report_items, window, ([], [], [])))
        if privacy == "leadership":
            opts = audience_core.settings(cfg)[privacy]
            epic_rows = [e for e in epic_rows if audience_core.leadership_visible(e, opts)]
            visible_keys = {e["key"] for e in epic_rows if e.get("key")}
            for issue in product_issues:
                if issue.get("epic") not in visible_keys:
                    issue["epic"] = None
        key = product.get("abbrev") or "UNASSIGNED"
        prev_snap = prev.get(key) or {}
        first = key not in prev
        new, changed, dropped = state.compute_changes(prev_snap, items)
        if changed_scope:
            dropped = []
        outside = bool(dropped and (window or {}).get("sprint_id"))
        if outside:
            # Keep the warning without copying old details across Sprint boundaries.
            dropped = []
        change = state.build_change_block(new, changed, dropped, first, meeting=True)
        if explicit:
            new, changed, dropped = [], [], []
            change = "Only dated comments and latest document edits are shown as activity. Historical status unverified."
        if outside:
            warning = "Earlier work is absent from this Sprint view. Verify status in Jira."
            change += "\n" + warning
        snapshot[key] = state.snapshot_items(items)
        sections.append({
            "streams": {ws["abbrev"] for ws in group},
            "product": product,
            "issues": product_issues,
            "private_issues": private_issues if privacy else product_issues,
            "needs": _needs(product_issues, cfg),
            "change": change,
            "explicit": explicit,
            "first": first,
            "risks": [],
            "pages": product_pages,
            "page_start": (window or {}).get("start"),
            "epics": epic_rows,
            "registers": [],
            "new": len(new),
            "changed": len(changed),
            "dropped": len(dropped),
        })
    cfg["_brief_page_limits"] = sorted(limited)
    if limited or jira_limits or cfg.get("_dropped_content_types"):
        cfg["_brief_incomplete"] = True
    reserved = set()
    found = awareness.scoped_registers(cfg, window, prev, reserved=reserved)
    from core import page_summaries
    registered = {str(row["page_id"]) for r in found
                  for row in [r["root"], *r.get("snapshot_catalog", r["catalog"]), *r["entries"]]}
    if cfg.get("_workstream_filter"):
        registered.update(reserved)
    if privacy:
        found = report._report_registers(cfg, found, reserved)
        cfg["_register_memory"] = registers.snapshot(found)
    if cfg.get("_draft_audience"):
        found = [report.attributed(record, cfg["_draft_audience"]) for record in found]
    for section in sections:
        docs = section["pages"]
        section["documents"] = [p for p in docs if str(p["page_id"]) not in registered
                                and not (cfg.get("_workstream_filter") and
                                         registered.intersection(p.get("ancestor_ids") or []))]
        visible = report._report_pages(cfg, section["documents"], reserved)
        section["document_count"] = len({str(p["page_id"]) for p in visible})
        # Filtering must not widen the original five-page model input.
        section["pages"] = [p for p in docs[:5] if p in visible]
        drafts = section["pages"]
        if privacy == "leadership":
            names, keys = _leadership_scope([section])
            drafts = [p for p in drafts if not audience_core.redact(
                " ".join(str(p.get(k) or "") for k in ("title", "labels", "body_text")), names, keys)[1]]
        page_summaries.fill(cfg, drafts)
        for record in found:
            scope = record["scope"]
            if (scope.get("product") == section["product"]["abbrev"]
                    or scope.get("workstream") in section["streams"]):
                section["registers"].append(record)
        section["risks"] = [page for page in section["pages"]
                            if (page.get("kind") or "").lower() == "risk"][:3]
    if sections:
        sections[0]["team_registers"] = [r for r in found if not r["scope"]]
    snapshot["_registers"] = registers.saved_memory(cfg, found)
    snapshot["_last"] = dt.date.today().isoformat()
    snapshot["_audience"] = audience_name
    progress.finish()
    return sections, snapshot, last


def _sample_url(section):
    return next((issue.get("url") for issue in section.get("issues") or []
                 if issue.get("url")), "")


def _epic_url(cfg, section, epic):
    key = epic.get("key") if isinstance(epic, dict) else epic
    if isinstance(epic, dict) and epic.get("url"):
        return epic["url"]
    if not citations.is_issue_key(key):
        return ""
    return render.browse_url(cfg, key, _sample_url(section))


def _epic_ref(cfg, section, epic, summary=True):
    """`[KEY](url) Summary` for an Epic dict, or a linked key on its own."""
    if isinstance(epic, dict):
        text = epic.get("summary") if summary else ""
        return render.issue_link(epic.get("key"), text, _epic_url(cfg, section, epic))
    return render.markdown_link(epic, _epic_url(cfg, section, epic)) or str(epic)


def _issue_ref(issue):
    return render.markdown_link(issue.get("key"), issue.get("url"))


def _link_tags(cfg, section, text):
    """`[APS-10]` tags in the change block become links to the issue."""
    cmap = {}
    for issue in section.get("issues") or []:
        if issue.get("key"):
            cmap[issue["key"]] = (issue["key"], issue.get("url")
                                  or render.browse_url(cfg, issue["key"]))
    for key in re.findall(r"\[([A-Z][A-Z0-9]+-\d+)\]", text or ""):
        cmap.setdefault(key, (key, render.browse_url(cfg, key, _sample_url(section))))
    linked, _removed = citations.resolve(text or "", cmap)
    return linked


def _leadership_scope(sections):
    names = {i.get("assignee") for s in sections for i in s.get("private_issues", [])}
    keys = {e["key"] for s in sections for e in s.get("epics", []) if e.get("key")}
    return names, keys


def _leadership_prep(section, cfg=None):
    """Epic table, decisions the room must make, and counts owed per Epic."""
    lines = [
        "| Epic | Status | Progress | Signal | Target |",
        "|------|--------|---------:|--------|--------|",
    ]
    for epic in section.get("epics") or []:
        if not epic.get("key"):
            continue
        signal = epic.get("signal") or ""
        reason = epic.get("signal_reason") or ""
        if signal == "At risk" and reason:
            signal = f"{signal} — {reason}"
        lines.append(
            f"| {_epic_ref(cfg, section, epic)} | {epic.get('status') or ''} | "
            f"{epic.get('children_done') or 0} / {epic.get('children_total') or 0} | "
            f"{signal} | {epic.get('due') or '—'} |"
        )
    lines.append("")
    lines.append("### Decisions you need from the room")
    lines.append("")
    decisions = [page for page in section.get("pages") or []
                 if (page.get("kind") or "").lower() == "decision"]
    at_risk = [epic for epic in section.get("epics") or []
               if epic.get("key") and epic.get("signal") == "At risk"]
    if not decisions and not at_risk:
        lines.append("_Nothing waiting on this room._")
    for page in decisions:
        lines.append(f"- {render.markdown_link(page.get('title') or 'page', page.get('url'))}")
    for epic in at_risk:
        lines.append(f"- {_epic_ref(cfg, section, epic)} is at risk.")
    lines.append("")
    lines.append("### What you owe the room")
    lines.append("")
    owed = [(kind, issue) for kind, issue in section["needs"] if kind in ("overdue", "blocked")]
    if not owed:
        lines.append("_Nothing you owe this room._")
    by_epic = {}
    for kind, issue in owed:
        by_epic.setdefault(issue.get("epic") or "Not under an Epic", []).append(kind)
    for epic, kinds in by_epic.items():
        overdue = kinds.count("overdue")
        blocked = kinds.count("blocked")
        lines.append(f"- {_epic_ref(cfg, section, epic)}: {overdue} overdue, {blocked} blocked.")
    lines.append("")
    _document_notice(lines, section, decisions)
    from core.report_render import SIGNAL_FOOTER
    lines.append(SIGNAL_FOOTER)
    lines.append("")
    return lines


def _partner_prep(cfg, section):
    """Visible Epics and the overdue or blocked items inside them."""
    opts = audience_core.settings(cfg)["partner"]
    lines = []
    visible_keys = set()
    for epic in section.get("epics") or []:
        if not epic.get("key"):
            continue
        if not audience_core.partner_visible_epic(epic, {}, opts):
            continue
        name = epic.get("summary") or epic["key"]
        lines.append(f"**{render.markdown_link(name, _epic_url(cfg, section, epic))}**")
        lines.append("")
        visible_keys.add(epic["key"])
        for item in epic.get("items") or []:
            if audience_core.excluded(item, opts):
                continue
            lines.append(f"- {render.markdown_link(item.get('summary') or item.get('key'), item.get('url'))}")
            if item.get("key"):
                visible_keys.add(item["key"])
        lines.append("")
    lines.append("### What you owe the room")
    lines.append("")
    owed = [(kind, issue) for kind, issue in section.get("needs") or []
            if kind in ("overdue", "blocked") and not audience_core.excluded(issue, opts)
            and (issue.get("key") in visible_keys or issue.get("epic") in visible_keys)]
    if not owed:
        lines.append("_Nothing you owe this room._")
    for kind, issue in owed:
        name = issue.get("summary") or issue.get("key")
        lines.append(f"- {render.markdown_link(name, issue.get('url'))} ({kind})")
    lines.append("")
    return lines


def _document_notice(lines, section, shown):
    omitted = section.get("document_count", 0) - len({p["page_id"] for p in shown if "page_id" in p})
    if omitted > 0:
        start = section.get("page_start")
        when = f" since {start}" if start else " in this window"
        noun = "document" if omitted == 1 else "documents"
        lines.extend([f"This view omits {omitted} collected {noun}. "
                      f"Review this product's Confluence changes{when}, sorted by last modified.", ""])


def render_prep(audience, sections, last, level="pm", cfg=None):
    today = dt.date.today()
    since = f"since {last}" if last else "first time with this audience"
    if any(section.get("explicit") for section in sections):
        since = "selected period"
    lines = [
        f"# Brief — {audience}",
        f"_{today.strftime(f'%A {today.day} %B')} · {since}_",
        "",
    ]
    if level == "partner":
        lines.append("_Prep for a partner meeting — internal, do not forward._")
        lines.append("")
    for section in sections:
        product = section["product"]
        lines.append(f"## {product.get('name')} ({product.get('abbrev')})")
        lines.append("")
        goal = checklist.product_goal(product)
        if goal:
            lines.append(f"Product Goal: {goal}")
            lines.append("")
        if level == "leadership":
            lines.extend(_leadership_prep(section, cfg))
            from core import report_render
            if section.get("registers"):
                report_render.append_registers(
                    lines, section["registers"], level, "", lambda scope: True)
            continue
        if level == "partner":
            lines.extend(_partner_prep(cfg, section))
            continue
        lines.append("### What changed")
        lines.append("")
        lines.append(_link_tags(cfg, section, section["change"]))
        notes = []
        for issue in section["issues"]:
            for line in issue.get("comments") or []:
                notes.append(f"- {_issue_ref(issue)} — {line}")
        if notes:
            lines.append("")
            lines.extend(notes)
        lines.append("")
        owed = [(k, i) for k, i in section["needs"]
                if k in ("overdue", "blocked")]
        needed = [(k, i) for k, i in section["needs"]
                  if k not in ("overdue", "blocked")]
        focus = {"work": "Blockers and next steps", "analyst": "Requirements and open questions",
                 "developer": "Technical dependencies and blockers",
                 "service-designer": "Research and service changes"}
        lines.append("### " + focus.get(level, "What you owe the room"))
        lines.append("")
        if level == "leadership":
            overdue = sum(1 for kind, _issue in section["needs"] if kind == "overdue")
            blocked = sum(1 for kind, _issue in section["needs"] if kind == "blocked")
            lines.append(f"- {overdue} overdue, {blocked} blocked.")
        elif not owed:
            lines.append("_Nothing you owe this room._")
        else:
            for kind, issue in owed:
                if level == "partner":
                    lines.append(f"- {issue.get('summary')} ({kind})")
                else:
                    lines.append(
                        f"- {_issue_ref(issue)}: {issue.get('summary')} "
                        f"({kind} — {today_cmd.describe_action(kind, issue)})")
        lines.append("")
        lines.append("### Current issues to review")
        lines.append("")
        if not needed:
            lines.append("_Nothing waiting on this room._")
        for kind, issue in needed:
            lines.append(
                f"- {_issue_ref(issue)}: {issue.get('summary')} "
                f"({kind} — {today_cmd.describe_action(kind, issue)})")
        lines.append("")
        from core import render as render_core
        if section["risks"]:
            lines.extend(["### Risks", ""])
        for risk in section["risks"]:
            title = risk.get("title") or "page"
            link = render_core.markdown_link(title, risk.get("url"))
            sentence = risk.get("summary") or sources.short(risk.get("detail") or "", 200)
            lines.append(f"- {link}" + (f" — {sentence}" if sentence else ""))
        lines.append("")
        docs = section.get("pages") or []
        chosen = []
        from core import report_profiles
        profile = (report_profiles.get(level)
                   if level in report_profiles.PROFILES else None)
        if profile and profile.get("brief_documents") and docs:
            hints = profile.get("brief_doc_hints") or ()
            chosen = [page for page in docs if report_profiles.page_matches(page, hints)]
            if not hints:
                chosen = list(docs)
            elif profile.get("id") == "service-designer":
                rest = [page for page in docs if page not in chosen]
                chosen = chosen + rest[:2]
            if chosen:
                lines.append(f"### {profile.get('brief_doc_heading') or 'Documents changed'}")
                lines.append("")
                for page in chosen[:8]:
                    title = page.get("title") or "page"
                    link = render_core.markdown_link(title, page.get("url"))
                    summary = page.get("summary") or ""
                    lines.append(f"- {link}" + (f" — {summary}" if summary else ""))
                lines.append("")
        _document_notice(lines, section, section["risks"] + chosen[:8])
        from core import report_render
        report_render.append_registers(lines, section.get("registers"), level, "",
                                       lambda scope: True, fold_current=True)
    if level != "partner" and sections and sections[0].get("team_registers"):
        lines.extend(["## Team", ""])
        report_render.append_registers(lines, sections[0]["team_registers"], level, "",
                                       lambda scope: True, fold_current=True)
    if cfg and cfg.get("_separate_scope"):
        lines.append("Meeting scope changed. Separate comparison history for this selection.")
    elif cfg and cfg.get("_brief_scope_changed"):
        lines.append("Meeting scope changed. Verify the selection before comparing.")
    if cfg and cfg.get("_brief_page_limits") and level != "partner":
        streams = ", ".join(cfg["_brief_page_limits"])
        start = sections[0].get("page_start") if sections else None
        period = f"since {start}" if start else "for the full period"
        lines.append(f"Confluence collection limit reached for {streams}. Earlier changes may be missing. "
                     f"Review Confluence changes {period}, sorted by last modified.")
    if cfg and (cfg.get("_register_incomplete") or cfg.get("_brief_incomplete")):
        lines.insert(2, "Coverage incomplete. Decisions or changes may be missing. "
                        "Check Jira and Confluence before relying on this comparison.")
    text = "\n".join(lines)
    if level == "partner":
        return text
    if level == "leadership":
        # A visible title or register line can still name a hidden Jira item.
        text, removed = audience_core.redact(text, *_leadership_scope(sections))
        if removed:
            text += "\nSome lines were omitted for this audience. Check the sources privately."
    known = {issue["key"]: (issue["key"], issue["url"])
             for section in sections for issue in section.get("issues") or []
             if issue.get("key") and issue.get("url")}
    return citations.link_keys(text, known)


def _private_prep(cfg, args, sections, privacy, evidence):
    """Keep private context out of Markdown, comparison state and publishing."""
    selected = getattr(args, "note", None) or []
    if privacy == "partner" and not (selected or evidence or getattr(args, "documents", False)):
        return
    with contextlib.redirect_stdout(sys.stderr):
        print("\nPRIVATE PREPARATION | Do not distribute. Excluded from the brief file.")
        from core import locations
        issues = [i for section in sections for i in section.get("private_issues", section["issues"])]
        linked = locations.issue_references(cfg, issues)
        if privacy != "partner":
            dates, links, warnings = awareness.delivery(cfg, issues)
            print(awareness.freshness(cfg))
            for line in dates + links + warnings:
                print(linked(knowledge_cli._safe(line)))
        if getattr(args, "documents", False):
            print("Collected documents | check original revisions before relying on them.")
            for section in sections:
                for doc in section.get("documents", []):
                    title = knowledge_cli._safe(f"{doc.get('title')} | page {doc.get('page_id')} "
                                                f"revision {doc.get('version') or 'unknown'}")
                    print(locations.link(linked(title), doc.get("url"), plain=True))
                    for line in (doc.get("body_text") or doc.get("detail") or "No readable text.").splitlines():
                        print(linked(knowledge_cli._safe(line)))
            if cfg.get("_brief_incomplete") or cfg.get("_register_incomplete"):
                print("Coverage incomplete. Check unavailable documents directly.")
        if selected:
            try:
                active = {n["n"]: n for n in awareness.notes(cfg, args)}
            except SystemExit:
                print("Inbox unavailable. Check this profile’s inbox.")
            else:
                for number in dict.fromkeys(selected):
                    note = active.get(number)
                    if note:
                        label = "Follow-up" if note.get("follow_up") else "Note"
                        print(f"{label} #{number} | " + linked(knowledge_cli._safe(note["text"])))
                    else:
                        print(f"Note #{number} unavailable in this scope. Check this profile’s inbox.")
        if isinstance(evidence, list):
            for result in evidence:
                knowledge_cli._print_answer(result)
        elif isinstance(evidence, dict):
            knowledge_cli._print_answer(evidence)
        elif evidence:
            print(evidence)
        print("End of private preparation.", flush=True)


def meeting_window(cfg, args, previous):
    from core import window as window_core
    try:
        projects = []
        if getattr(args, "sprint", None) is not None:
            progress.start("Finding the meeting sprint")
            projects = dict.fromkeys(workstreams.project_of(cfg, ws) for ws in cfg["_workstreams"])
        return window_core.resolve(cfg, args, default_start=window_core.parse_date(previous.get("_last")),
                                     projects=[p for p in projects if p])
    except window_core.WindowError as exc:
        sys.exit(str(exc))


def run_prep(cfg, args):
    from core import config, health
    config.check_sources(cfg)
    if health.limited(cfg, args):
        print("Local knowledge may be incomplete. Check originals before relying on absence.", file=sys.stderr)
    audience = getattr(args, "for_audience", None) or getattr(args, "for", None)
    if not audience:
        sys.exit("Which audience? e.g.  pm brief --for \"Monthly portfolio review\"")
    cfg = model.optional_drafting(cfg, args)
    checkpoint = _meeting_path(cfg, audience)
    cfg["_meeting_path"] = checkpoint
    cfg["_separate_scope"] = checkpoint != _state_path(cfg, audience)
    expected = resources.revision(checkpoint)
    previous = state.load_checkpoint(checkpoint)
    level = prep_level(cfg, args, previous)
    from core import report_profiles
    privacy = (report_profiles.privacy(level)
               if level in report_profiles.PROFILES else level)
    print(f"Preparing the brief for {audience} ({level}) ...")
    from core import window as window_core
    args.activity_window = window = meeting_window(cfg, args, previous)
    period = dict(kind="sprint" if window["sprint_id"] else "since" if args.since else "comparison",
                  start=str(window["start"]), end=str(window["end"]), sprint_id=window["sprint_id"])
    if window["sprint_id"]:
        if getattr(args, "_saved_period", period) != period:
            sys.exit("Saved Sprint dates or identity changed. Review Jira and prepare a new brief.")
        window["label"] = window_core.describe(window)
    # Component membership resolution mutates the live workstream dictionaries.
    # Preserve the original settings for M4 verification just before display.
    evidence_cfg = dict(cfg, workstreams=[dict(w) for w in cfg.get("workstreams", [])])
    if privacy in ("leadership", "partner"):
        cfg = report._report_config(cfg, privacy)
    cfg["_draft_audience"] = level
    sections, snapshot, last = gather(
        cfg, audience, window, author=audience_core.names_people(privacy))
    text = render_prep(audience, sections, last, level, cfg=cfg)
    if privacy == "partner" and getattr(args, "publish", False):
        sys.exit("Partner meeting briefs are for internal preparation only.")
    label = window["label"]
    if window["sprint_id"]:
        from core import locations
        label = locations.sprint(cfg, dict(name=label, id=window["sprint_id"]), markdown=True)
    text = text.replace("\n", f"\n\nPrepared {dt.date.today()} | {report_profiles.display_name(cfg, level)}"
                        + f"\nPeriod | {label} ({window['start']} to {window['end']})"
                        + "\nCurrent status and outstanding matters are checked at preparation time.\n", 1)
    if getattr(args, "reopen", None):
        for line in text.splitlines():
            print(knowledge_cli._safe(line))
        evidence = awareness.snapshot(evidence_cfg, args) if args.topic else None
        _private_prep(cfg, args, sections, privacy, evidence)
        return
    notice = model.drafting_notice(cfg)
    if notice:
        text = text.replace("\n", "\n\n" + notice + "\n\n", 1)
    snapshot["_audience_level"] = privacy
    snapshot["_profile"] = level
    token = dt.datetime.now(dt.timezone.utc).isoformat()
    snapshot["_comparison_id"] = token
    if not window["explicit"] and last:
        print("Previous meeting | " + artifacts.previous_link(
            cfg, "brief", audience, previous.get("_comparison_id"), str(last)))
    path = output.place(
        cfg, f"brief_{_slug(audience)}_{'partner-internal' if level == 'partner' else audience_core.file_label(level)}_{dt.date.today()}.md",
        getattr(args, "out", None))
    advance = not (window.get("explicit") or cfg.get("_brief_scope_changed")
                   or cfg.get("_register_incomplete") or cfg.get("_brief_incomplete"))
    with artifacts.draft(cfg, args, path, "brief", level, window.get("label"),
                         checkpoint, expected, snapshot if advance else None, meeting=audience,
                         comparisons={audience: token} if advance else {}) as path:
        with output.required_file(path, checkpoint) as fh:
            fh.write(text)
        terminal.show(text, args)
        evidence = awareness.snapshot(evidence_cfg, args) if getattr(args, "topic", None) else None
        _private_prep(cfg, args, sections, privacy, evidence)
        if getattr(args, "save_private", None):
            from core import private_context
            private_context.save(cfg, args.save_private, "meeting", audience=audience, profile=level,
                                 product=args.product, workstream=args.workstream, topic=args.topic,
                                 note=args.note, since=args.since, period=period,
                                 streams=sorted(w["abbrev"] for w in cfg["_workstreams"]))
            print("Private selection saved. Reopen it from Saved work in this profile.", file=sys.stderr, flush=True)
        sys.stdout.flush()
        if window and window.get("explicit"):
            print(f"Window: {window['label']} (this run does not move the "
                  f"memory of when you last met {audience}).")
        elif cfg.get("_brief_scope_changed"):
            print("Different meeting scope. Meeting memory unchanged.")
        elif cfg.get("_register_incomplete") or cfg.get("_brief_incomplete"):
            print("Incomplete source coverage. Meeting memory unchanged.")
    from core import locations
    print("\nBrief written to: " + locations.file(path, getattr(args, "plain", False)))
    if getattr(args, "publish", False):
        if cfg.get("_brief_incomplete") or cfg.get("_register_incomplete"):
            sys.exit("Incomplete brief saved locally. Restore coverage before publishing.")
        from commands import publish as pub
        public_args = type(args)(**{k: v for k, v in vars(args).items()
                                   if k not in ("topic", "note", "retrieval", "documents", "save_private", "reopen")})
        pub.publish_file(cfg, public_args, path, prepared=text, title=f"{audience} — {dt.date.today().isoformat()}",
                         labels=["pm-report", "pm-brief"])
    return path


def _catalogue(cfg):
    streams = cfg.get("workstreams") or []
    return "Workstreams: " + ", ".join(
        f"{w['abbrev']} ({w.get('product') or 'UNASSIGNED'})" for w in streams)


def _parse_debrief(raw):
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        return {"decisions": [], "actions": []}
    try:
        data = json.loads(raw[start:end + 1])
    except ValueError:
        return {"decisions": [], "actions": []}
    if not isinstance(data, dict):
        return {"decisions": [], "actions": []}
    return {
        "decisions": data.get("decisions") or [],
        "actions": data.get("actions") or [],
    }


def render_debrief(audience, notes_name, extracted):
    lines = [
        f"# Debrief — {audience}",
        f"_From {notes_name} on {dt.date.today().isoformat()}_",
        "",
        "## Decisions",
        "",
    ]
    if not extracted["decisions"]:
        lines.append("_None extracted._")
    for item in extracted["decisions"]:
        owner = f" — {item['owner']}" if item.get("owner") else ""
        lines.append(f"- {item.get('text')}{owner}")
    lines.append("")
    lines.append("## Actions")
    lines.append("")
    if not extracted["actions"]:
        lines.append("_None extracted._")
    for item in extracted["actions"]:
        bits = [item.get("title") or ""]
        if item.get("owner"):
            bits.append(item["owner"])
        if item.get("workstream"):
            bits.append(item["workstream"])
        lines.append("- " + " · ".join(bits))
    lines.append("")
    lines.append("Review the actions privately. Use --apply with the same debrief, profile, and scope "
                 "to preview ticket creation.")
    return "\n".join(lines)


def _action_ticket(cfg, item):
    ws = None
    abbrev = item.get("workstream") or ""
    if abbrev:
        ws = next((w for w in (cfg.get("workstreams") or [])
                   if w["abbrev"].lower() == str(abbrev).lower()), None)
    project = (workstreams.project_of(cfg, ws) if ws
               else (cfg.get("jira") or {}).get("project"))
    fields = {
        "project": {"key": project},
        "summary": item.get("title") or "Follow-up",
        "issuetype": {"name": item.get("issuetype") or conventions.get(cfg, "action_issuetype")},
        "description": writes.adf_doc(
            f"From debrief. Owner: {item.get('owner') or 'unassigned'}."),
    }
    if ws:
        comps = workstreams.components_of(ws)
        if comps:
            fields["components"] = [{"name": c} for c in comps]
    return writes.action_create_issue(
        fields, kind="debrief-action", summary=fields["summary"])


def run_debrief(cfg, args):
    notes = getattr(args, "debrief", None)
    if not notes or not os.path.exists(notes):
        sys.exit(f"No notes file at {notes!r}.")
    audience = getattr(args, "for_audience", None) or "meeting"
    with open(notes, encoding="utf-8") as fh:
        text = fh.read()
    progress.start(f"Writing the debrief for {audience}")
    raw = model.call_model(
        cfg["model"], prompts.get(cfg, "brief.debrief"),
        f"{_catalogue(cfg)}\n\nNotes:\n{text}\n\nReturn the JSON object now.")
    extracted = _parse_debrief(raw)
    out = output.place(
        cfg, f"debrief_{_slug(audience)}_{dt.date.today().isoformat()}.md",
        getattr(args, "out", None))
    body = render_debrief(audience, notes, extracted)
    out = artifacts.save(cfg, args, out, body)
    terminal.show(body, args)
    print(f"\nDone. Debrief written to: {out}")
    if not getattr(args, "apply", False):
        return
    actions = [_action_ticket(cfg, item) for item in extracted["actions"]
               if item.get("title")]
    if not actions:
        print("Nothing to create.")
        return
    print(f"\n{len(actions)} ticket(s) to create\n")
    for action in actions:
        writes.preview(action)
        print("")
    if not writes.should_write(args):
        return
    for action in actions:
        try:
            result = writes.execute(cfg, action)
            writes.log_write(cfg, action, result=result)
            if result.get("key"):
                print(f"Created {result['key']}.")
        except Exception as err:                   # noqa: BLE001
            writes.log_write(cfg, action, error=err)
            sys.exit(f"Write failed: {explain(err)}")


def _reopen(cfg, args):
    from core import private_context, knowledge
    if any(getattr(args, k, None) for k in ("publish", "apply", "debrief", "out", "save_private",
                                           "workstream", "product", "topic", "note", "for_audience",
                                           "since", "sprint", "audience", "retrieval")):
        sys.exit("Use pm brief --reopen NAME alone. This is private and read-only.")
    saved = private_context.load(cfg, args.reopen, "meeting")
    cfg = knowledge._uncached(cfg)
    cfg["_workstreams"] = [w for w in cfg["workstreams"] if w["abbrev"] in saved["streams"]]
    if sorted(w["abbrev"] for w in cfg["_workstreams"]) != saved["streams"]:
        sys.exit("Meeting scope changed. Prepare a new brief.")
    args.for_audience, args.audience = saved["audience"], saved["profile"]
    args.product, args.workstream = saved["product"], saved["workstream"]
    cfg["_workstream_filter"] = bool(args.workstream)
    args.note, args.topic, args.since = saved["note"], saved["topic"], saved["since"]
    period = saved.get("period")
    if period is None:
        print("Legacy selection. Only the stored start date is known. No Sprint assumed.", file=sys.stderr)
    elif period["kind"] == "sprint":
        args.since = None
        args.sprint = "id:" + str(period["sprint_id"])
        args._saved_period = period
    elif period["kind"] == "comparison":
        args.since = None
        print("Refreshing the comparison from current meeting history.", file=sys.stderr)
    elif period["kind"] != "since" or args.since != period["start"]:
        sys.exit("Cannot verify the saved meeting period. Prepare a new brief.")
    args.documents = args.facts = True
    args.retrieval = "lexical"
    with contextlib.redirect_stdout(sys.stderr):
        print(knowledge_cli._safe(f"Private selection from {saved['saved']}. Rechecking current sources, "
                                  "not reproducing the historical brief."))
        return run_prep(cfg, args)


def run(cfg, args):
    if getattr(args, "reopen", None):
        try:
            return _reopen(cfg, args)
        except (ValueError, OSError, KeyError):
            sys.exit("Cannot reopen private preparation. Check its name, settings and local storage.")
    if getattr(args, "facts", False):
        if getattr(args, "debrief", None) or getattr(args, "retrieval", None) == "hybrid":
            sys.exit("Use --facts for preparation without --debrief or --hybrid.")
        if getattr(args, "topic", None):
            args.retrieval = "lexical"
    if getattr(args, "retrieval", None) and not getattr(args, "topic", None):
        sys.exit("Use --lexical or --hybrid with --topic.")
    if getattr(args, "debrief", None):
        if any(getattr(args, key, None) for key in ("topic", "note", "documents", "save_private")):
            sys.exit("Use --topic and --note for preparation only.")
        return run_debrief(cfg, args)
    try:
        return run_prep(cfg, args)
    except (OSError, ValueError):
        if getattr(args, "save_private", None):
            sys.exit("Could not finish preparation. Check storage or choose another private name.")
        raise
