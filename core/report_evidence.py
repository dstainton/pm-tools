"""Checked, explicitly reviewed Confluence excerpts for the leadership file only."""

import datetime as dt
import re
import sqlite3
from pathlib import Path

import requests

from core import answers, audience, knowledge, knowledge_sources, pages, paths, progress, sources, workstreams


def _scope(cfg, row):
    for project, product, stream in sorted(row["scopes"], key=lambda scope: not scope[2]):
        for ws in cfg["_workstreams"]:
            if product and product != ws.get("product"):
                continue
            if stream and stream != ws["abbrev"]:
                continue
            if project and project != workstreams.project_of(cfg, ws):
                continue
            if stream or (product and not cfg.get("_report_stream_filter")):
                return stream or product
    return None


def _eligible(cfg, row):
    meta = row["metadata"]
    key = row["source_key"]
    if (row["kind"] != "page" or not key.isdecimal() or not _scope(cfg, row)
            or meta["body_empty"] or meta["body_format"] != "storage"
            or not meta["revision"] or not row["structure"]
            or meta["labels"] != ["leadership-visible"]
            or audience.excluded(meta, audience.settings(cfg)["leadership"])):
        return False
    raw = row["raw"]
    if cfg.get("_report_cached"):
        return False
    live = sources.fetch_confluence_page(knowledge._uncached(cfg), key)
    if not live:
        return False
    for page in (raw, live):
        labels = page["metadata"]["labels"]
        if (page.get("status") != "current" or page.get("restrictions")
                or page.get("restricted") or labels.get("_links", {}).get("next")
                or [item["name"] for item in labels["results"]] != meta["labels"]
                or pages.excluded(pages.normalise(page, ""), cfg)):
            return False
    # Direct read restrictions do not establish inherited page access.
    ancestors = live.get("ancestors")
    if not isinstance(ancestors, list) or ancestors != raw.get("ancestors"):
        return False
    for page_id in [key] + [a["id"] for a in ancestors]:
        if not sources.confluence_read_unrestricted(cfg, page_id):
            return False
    # Compare the original storage, including changes without a version bump.
    _, blocks, _ = knowledge_sources._blocks(live)
    return (knowledge.digest(blocks) == knowledge.digest(row["structure"])
            and all(raw[k] == live[k] for k in ("id", "type", "title", "ancestors"))
            and raw["space"]["key"] == live["space"]["key"]
            and live["version"]["number"] == meta["revision"]
            and live["body"]["storage"]["value"] == raw["body"]["storage"]["value"])


def _plain(value):
    text = " ".join(str(value).split())
    if any(ord(c) < 32 or 0x202a <= ord(c) <= 0x202e for c in text) or re.search(r"\b[A-Z][A-Z0-9]+-\d+\b|://|@", text):
        raise ValueError("Check excerpt for internal references")
    return re.sub(r"([\\`*_{}\[\]()<>#!|&~])", r"\\\1", text)


def _lines(cfg, rows, names):
    citations = [answers._citation(row, [], i) for i, row in enumerate(rows, 1)]
    lines = ["## Reviewed decision context", "",
             "Recorded status and excerpts from selected revisions only. Confirm applicability before acting.", ""]
    for row, item in zip(rows, citations):
        if item["truncated"] or item["location"] == "table" or not item["quote"]:
            raise ValueError("No short passage")
        props = item["properties"]
        fields = [props.get("Status") or "Decision status unknown"]
        if item.get("updated_at"):
            fields.append(f"modified {item['updated_at'][:10]}")
        for field in ("Authority", "Effective date", "Effective"):
            if props.get(field):
                fields.append(f"{field} {props[field]}")
        excerpt = " ".join([item["title"], item["quote"], *fields])
        if any(name and name != "Unassigned" and name in excerpt for name in names):
            raise ValueError("Personal attribution")
        title = _plain(item["title"])
        lines.append(f"- [{item['number']}] {_plain(_scope(cfg, row))} | {_plain(', '.join(fields))} | "
                     f"[{title} (page {item['source_key']}, revision {item['revision']})]({item['url']}) "
                     f"| {item['location']}, checked {dt.date.today()}. “{_plain(item['quote'])}”")
    findings, gaps = answers._decisions(rows, citations, dt.date.today())
    lines.extend(f"- {line}" for line in findings + gaps)
    return lines


def selected(cfg, references, names=()):
    """Treat the selection as one comparison. Never silently drop a conflicting side."""
    progress.start("Checking selected leadership evidence")
    try:
        if not (Path(paths.local_dir(cfg)) / "knowledge.sqlite").is_file():
            raise ValueError("Missing snapshot")
        rows = []
        with knowledge.connect(cfg) as db:
            for ref in dict.fromkeys(references):
                result = knowledge.retrieve(db, cfg, reference=ref, source="confluence")
                if not result["results"] or not _eligible(cfg, result["results"][0]):
                    raise ValueError("Unavailable selection")
                rows.append(result["results"][0])
                progress.note(f"{len(rows)} checked")
            # A concurrent refresh or purge may have invalidated an earlier selection.
            for row in rows:
                if not knowledge.retrieve(db, cfg, reference=row["reference"], source="confluence")["results"]:
                    raise ValueError("Selection changed")
        return _lines(cfg, rows, names)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, sqlite3.Error,
            OSError, requests.RequestException):
        return ["## Evidence limitation", "",
                "Selected context withheld. Check permissions, scope, revision and excerpt, "
                "then review pm knowledge status. No comparison was made."]
    finally:
        progress.finish()
