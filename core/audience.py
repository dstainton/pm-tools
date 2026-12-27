"""Privacy for a report: who may be named, and what a partner may see.

Shapes: pm (names people), work (the same facts without names), leadership,
partner. The report a role receives lives in `core.report_profiles`.
`--audience` still overrides that profile for one run.
"""

import os
import re

from core import output


SHAPES = ("pm", "work", "leadership", "partner")
LEVELS = SHAPES

ROLES = {
    "work": "work",
    "pm": "pm",
    "leadership": "leadership",
    "partner": "partner",
    "analyst": "work",
    "developer": "work",
    "service-designer": "work",
}

DEFAULTS = {
    "default": "pm",
    "warm": ["pm"],
    "pm": {"name": "Product management"},
    "work": {"name": "Team"},
    "leadership": {"name": "Leadership", "at_risk_due_days": 14},
    "partner": {
        "name": "Partners",
        "epic_labels": ["partner-visible"],
        "page_labels": ["partner-visible"],
        "exclude_labels": ["internal"],
        "include_jira_links": False,
        "include_confluence_links": False,
        "show_target_dates": False,
    },
}


def settings(cfg):
    block = cfg.get("audiences") if isinstance(cfg.get("audiences"), dict) else {}
    out = {
        "default": block.get("default") or DEFAULTS["default"],
        "warm": list(block.get("warm") or DEFAULTS["warm"]),
    }
    for level in LEVELS:
        merged = dict(DEFAULTS[level])
        override = block.get(level) if isinstance(block.get(level), dict) else {}
        merged.update(override)
        out[level] = merged
    return out


def names_people(shape):
    """Only the product-management report names assignees and authors."""
    return shape == "pm"


def resolve_shape(cfg, args):
    """`--audience`, else `role`, else `audiences.default`, else pm."""
    chosen = getattr(args, "audience", None) if args is not None else None
    if not chosen:
        role = cfg.get("role") if isinstance(cfg, dict) else None
        role = role.strip() if isinstance(role, str) else ""
        if role:
            chosen = ROLES.get(role)
            if chosen is None:
                names = ", ".join(ROLES)
                raise SystemExit(f"Unknown role {role}. Use one of: {names}.")
        else:
            chosen = settings(cfg)["default"] or "pm"
    if chosen not in SHAPES:
        raise SystemExit(
            f"Unknown audience {chosen}. Use one of: {', '.join(SHAPES)}.")
    return chosen


def level(cfg, args):
    return resolve_shape(cfg, args)


def display_name(cfg, who):
    return settings(cfg).get(who, {}).get("name") or who


def state_path(cfg, who, args):
    name = (cfg.get("output") or {}).get("state_file") or "report_state.json"
    if who != "pm":
        root, ext = os.path.splitext(name)
        name = f"{root}_{who}{ext or '.json'}"
    return output.place(cfg, name, getattr(args, "out", None) if args else None)


def file_label(who):
    return {"pm": "product-management", "work": "team", "analyst": "business-analyst"}.get(who, who)


def output_name(cfg, who, date):
    template = (cfg.get("output") or {}).get("file") or "weekly_report_{date}.md"
    if template == "weekly_report_{date}.md" and cfg.get("_workstreams"):
        streams = cfg["_workstreams"]
        code = cfg.get("_work_code") or (
            streams[0]["abbrev"] if len(streams) == 1 else "all-workstreams")
        if len(streams) > 1 and len(streams) != len(cfg.get("workstreams", [])) and code == "all-workstreams":
            code = "-".join(w["abbrev"] for w in streams)
        code = re.sub("[^a-z0-9-]+", "-", str(code).lower()).strip("-") or "selection"
        return f"update_{code}_{file_label(who)}_{date}.md"
    if "{audience}" in template:
        return template.format(date=date, audience=who)
    if who == "pm":
        return template.format(date=date)
    if "{date}" in template:
        return template.format(date=f"{who}_{date}")
    root, ext = os.path.splitext(template.format(date=date))
    return f"{root}_{who}{ext}"


def partner_visible_epic(epic, ws, opts):
    if excluded(epic, opts):
        return False
    labels = {str(label).lower() for label in (epic.get("labels") or [])}
    wanted = {str(label).lower() for label in (opts.get("epic_labels") or [])}
    if labels & wanted:
        return True
    return bool((ws or {}).get("partner_visible"))


def partner_visible_page(page, opts):
    if excluded(page, opts):
        return False
    labels = {str(label).lower() for label in (page.get("labels") or [])}
    wanted = {str(label).lower() for label in (opts.get("page_labels") or [])}
    return bool(labels & wanted)


def partner_text(value):
    """Free text never grants permission to share a link or an internal identifier."""
    import html
    from urllib.parse import unquote
    text = html.unescape(unquote(str(value or "")))
    text = re.sub(r"(?i)\[([^\]\n]+)\]\([^\n)]*\)", r"\1", text)
    text = re.sub(r"(?i)<[^>\n]*>|(?:\w+:(?://|\\\\)|//|www\.|mailto:|file:)\S+", "", text)
    text = re.sub(r"(?i)(?:\b[\w.+-]+@)?\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b\S*", "", text)
    text = re.sub(r"\b[A-Z][A-Z0-9]+-\d+\b", "", text)
    return re.sub(r"[\[\]<>|\x00-\x09\x0b-\x1f]", " ", text).strip()


def partner_rows(cfg, rows):
    """Project only marked content before forming product groups and model inputs."""
    opts = settings(cfg)["partner"]
    result = []
    for ws, row in rows:
        epics = [dict(e, summary=partner_text(e.get("summary")) or "Feature")
                 for e in row.get("epics", []) if e.get("key") and partner_visible_epic(e, ws, opts)]
        pages = [dict(item, title=partner_text(item.get("title")) or "Document",
                      summary=partner_text(item.get("summary")))
                 for item in row.get("items", []) if item.get("source") != "Jira" and partner_visible_page(item, opts)]
        records = []
        for record in row.get("registers") or []:
            scope = record.get("scope") or {}
            if (record.get("type") != "decision" or not record.get("partner_visible")
                    or scope.get("product") not in (None, "", ws.get("product"))
                    or scope.get("workstream") not in (None, "", ws["abbrev"])):
                continue
            entries = [dict(entry, title=partner_text(entry.get("title"))) for entry in record.get("entries", [])
                       if not excluded(entry, opts)]
            if entries:
                records.append(dict(record, entries=entries))
        if epics or pages or any((r.get("scope") or {}).get("workstream") or
                                 (r.get("scope") or {}).get("product") for r in records):
            result.append((ws, dict(row, epics=epics, items=pages, registers=records)))
    return result


def redact(text, names, allowed_keys, drop_all_keys=False):
    """Drop lines that name a person or a key that is not allowed."""
    kept = []
    removed = 0
    key_re = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
    name_set = {name for name in names if name and name not in ("Unassigned",)}
    for line in (text or "").splitlines():
        if any(name in line for name in name_set):
            removed += 1
            continue
        keys = key_re.findall(line)
        if drop_all_keys and keys:
            removed += 1
            continue
        if any(key not in allowed_keys for key in keys):
            removed += 1
            continue
        kept.append(line)
    return "\n".join(kept), removed


LEADERSHIP_EXCLUSIONS = {"leadership-visible", "private", "restricted", "confidential"}


def leadership_visible(page, opts):
    labels = {str(label).casefold() for label in page.get("labels") or []}
    # A reviewed excerpt must never be included automatically as an operational summary.
    return not labels.intersection(LEADERSHIP_EXCLUSIONS) and not excluded(page, opts)


def restriction_flag(*records):
    """Carry only explicit restrictions. Missing information makes no access claim."""
    if any(row and (row.get("restricted") or row.get("restrictions")) for row in records):
        return {"restricted": True}
    return {}


def report_cache_record(value):
    """Minimize restriction data in operational responses before caching."""
    if isinstance(value, list):
        return [report_cache_record(row) for row in value]
    if not isinstance(value, dict):
        return value
    result = dict(value)
    for key in ("restricted", "restrictions"):
        result.pop(key, None)
    result.update(restriction_flag(value))
    for key in ("fields", "parent", "issuelinks", "inwardIssue", "outwardIssue", "metadata", "ancestors"):
        if key in result:
            result[key] = report_cache_record(result[key])
    return result


def excluded(item, opts):
    if restriction_flag(item):
        return True
    labels = {str(label).casefold() for label in item.get("labels") or []}
    return bool(labels.intersection(str(label).casefold() for label in opts.get("exclude_labels") or []))
