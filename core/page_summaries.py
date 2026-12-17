"""One cached sentence per Confluence page version."""

from core import resources
import datetime as dt
import hashlib
import json
import os

from core import cache as cache_core
from core import model, model_cache, pages, progress, prompts


PAGE_KINDS = ("decision", "risk", "dependency", "requirement", "design",
              "meeting", "status", "other")


def store_path(cfg):
    folder = os.path.join(cache_core.settings(cfg)["path"], "pages")
    os.makedirs(folder, exist_ok=True)
    return folder


def _record_path(cfg, page):
    account = cfg.get("confluence") or {}
    settings = cfg.get("model") or {}
    identity = model_cache.make_key(settings, prompts.get(cfg, "pages.summary"), "",
                                    settings.get("json_temperature", 0.2))
    key = cache_core.cache_key("page-summary", identity, account.get("base_url"), account.get("email"),
                               account.get("api_token"), page.get("page_id"), page.get("version"),
                               page.get("title"), page.get("body_text"))
    return os.path.join(store_path(cfg), key + ".json")


def load(cfg, page):
    path = _record_path(cfg, page)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def save(cfg, page, record):
    path = _record_path(cfg, page)
    with resources.guard(path, "cached result"), resources.replacement(path) as fh:
        json.dump(record, fh)


def summarise(cfg, page, refresh=False):
    """{"summary", "kind"}. A stored version is reused unless refresh is set."""
    if page.get("title_only"):
        return {"summary": "", "kind": ""}
    if not refresh:
        stored = load(cfg, page)
        if stored:
            return {"summary": stored.get("summary") or "", "kind": stored.get("kind") or ""}
    opts = pages.page_settings(cfg)
    body = (page.get("body_text") or "")[: int(opts.get("summary_chars") or 6000)]
    user = (
        f"Page {page.get('page_id')}, version {page.get('version')} ({page.get('type') or 'page'})\n"
        f"Title: {page.get('title') or ''}\n"
        f"Labels: {', '.join(page.get('labels') or [])}\n\n"
        f"Text:\n{body}\n\n"
        f"{prompts.get(cfg, 'pages.tail')}"
    )
    data, _err = model.call_model_json(
        cfg.get("model") or {}, prompts.get(cfg, "pages.summary"), user)
    if not data:
        return {"summary": "", "kind": ""}
    row = data[0] if isinstance(data[0], dict) else {}
    summary = str(row.get("summary") or "")[:240]
    kind = str(row.get("kind") or "")
    if kind not in PAGE_KINDS:
        kind = "other"
    record = {"summary": summary, "kind": kind,
              "model": (cfg.get("model") or {}).get("name") or "",
              "stored_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    if summary:
        save(cfg, page, record)
    return {"summary": summary, "kind": kind}


def pick_epic(cfg, page, candidates):
    """One listed Epic key, or '' . Stored beside the summary."""
    keys = [row.get("key") for row in candidates if row.get("key")]
    if not keys or not page.get("summary"):
        return ""
    digest = hashlib.sha256(",".join(keys).encode("utf-8")).hexdigest()[:12]
    if model.facts_only(cfg):
        return ""
    path = _record_path(cfg, page) + f"-epic-{digest}.json"
    try:
        with open(path, encoding="utf-8") as fh:
            stored = json.load(fh)
        if stored.get("epic") in keys or stored.get("epic") == "":
            return stored.get("epic") or ""
    except (OSError, ValueError):
        stored = None
    lines = "\n".join(f"- {row.get('key')}: {row.get('summary') or ''}" for row in candidates if row.get("key"))
    user = (
        f"Epics:\n{lines}\n\n"
        f"Page: {page.get('title') or ''}\n"
        f"Summary: {page.get('summary') or ''}\n\n"
        f"{prompts.get(cfg, 'pages.tail')}"
    )
    data, _err = model.call_model_json(
        cfg.get("model") or {}, prompts.get(cfg, "pages.epic_match"), user)
    chosen = ""
    if data and isinstance(data[0], dict):
        chosen = str(data[0].get("epic") or "")
    if chosen not in keys:
        chosen = ""
    with resources.guard(path, "cached result"), resources.replacement(path) as fh:
        json.dump({"epic": chosen}, fh)
    return chosen


def apply_kind(page):
    """Label kind wins, then the summary kind, then other. A blog stays an update."""
    if not page.get("kind"):
        page["kind"] = page.get("_summary_kind") or "other"
    if page.get("type") == "blogpost" and page.get("kind") == "other":
        page["kind"] = "update"
    return page


def fill(cfg, pages_in, budget=None):
    """Summarise newest first. Returns how many model calls were made."""
    opts = pages.page_settings(cfg)
    if model.facts_only(cfg) or not opts.get("summaries"):
        return 0
    cap = opts["max_summaries"] if budget is None else budget
    ordered = sorted(pages_in, key=lambda page: page.get("updated") or "", reverse=True)
    calls = 0
    needing = [page for page in ordered
               if not page.get("title_only") and load(cfg, page) is None]
    done = 0
    for page in ordered:
        if page.get("title_only"):
            continue
        stored = load(cfg, page)
        if stored:
            page["summary"] = stored.get("summary") or ""
            page["_summary_kind"] = stored.get("kind") or ""
            apply_kind(page)
            continue
        if calls >= cap or model.facts_only(cfg):
            page["summary"] = ""
            page["unsummarised"] = True
            continue
        done += 1
        label = "Summarising document"
        if len(needing) > 1:
            label += f" ({done} of {len(needing)})"
        progress.start(label)
        before = load(cfg, page)
        result = summarise(cfg, page)
        if before is None:
            calls += 1
        page["summary"] = result.get("summary") or ""
        if not page["summary"]:
            page["unsummarised"] = True
        page["_summary_kind"] = result.get("kind") or ""
        apply_kind(page)
    if any(p.get("unsummarised") for p in ordered):
        cfg.setdefault("model", {})["_missing_summaries"] = True
    return calls
