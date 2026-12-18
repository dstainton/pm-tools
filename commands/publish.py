"""Publish a Markdown file to Confluence and/or a Teams webhook.

Config (`publish:`) can enable one, the other, or both. Every send uses the
shared write path: preview, one confirm, a line in the write log.
Nothing on this path runs on a schedule.
"""

from core.diagnostics import explain
import hashlib
import html
from urllib.parse import urlsplit
import os
import re
import sys

import requests

from core import writes


def settings(cfg):
    block = cfg.get("publish") if isinstance(cfg.get("publish"), dict) else {}
    conf = block.get("confluence") if isinstance(block.get("confluence"), dict) else {}
    teams = block.get("teams") if isinstance(block.get("teams"), dict) else {}
    # A webhook string at the top level is the older sketch.
    webhook = teams.get("webhook") or block.get("teams_webhook") or ""
    return {
        "confluence_enabled": bool(conf.get("enabled", bool(conf.get("space")))),
        "space": conf.get("space") or "",
        "parent_page": conf.get("parent_page") or "",
        "teams_enabled": bool(teams.get("enabled", bool(webhook))),
        "webhook": webhook,
    }


_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _inline(text):
    """Escape text, then keep Markdown links and bold."""
    parts = []
    pos = 0
    for match in _LINK.finditer(text or ""):
        parts.append(_bold(html.escape(text[pos:match.start()])))
        label = html.escape(match.group(1))
        url = html.escape(match.group(2), quote=True)
        parts.append(f'<a href="{url}">{label}</a>')
        pos = match.end()
    parts.append(_bold(html.escape((text or "")[pos:])))
    return "".join(parts)


def _bold(text):
    return _BOLD.sub(r"<strong>\1</strong>", text)


def markdown_to_storage(text):
    """Small Markdown → Confluence storage conversion (headings, lists, code)."""
    chunks = []
    in_list = False
    in_code = False
    code_lines = []
    for raw in (text or "").splitlines():
        if raw.strip().startswith("```"):
            if in_code:
                body = html.escape("\n".join(code_lines))
                chunks.append(f"<ac:structured-macro ac:name=\"code\">"
                              f"<ac:plain-text-body><![CDATA[{body}]]>"
                              f"</ac:plain-text-body></ac:structured-macro>")
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(raw)
            continue
        if raw.startswith("# "):
            if in_list:
                chunks.append("</ul>")
                in_list = False
            chunks.append(f"<h1>{_inline(raw[2:].strip())}</h1>")
        elif raw.startswith("## "):
            if in_list:
                chunks.append("</ul>")
                in_list = False
            chunks.append(f"<h2>{_inline(raw[3:].strip())}</h2>")
        elif raw.startswith("### "):
            if in_list:
                chunks.append("</ul>")
                in_list = False
            chunks.append(f"<h3>{_inline(raw[4:].strip())}</h3>")
        elif raw.startswith("##### "):
            if in_list:
                chunks.append("</ul>")
                in_list = False
            chunks.append(f"<h5>{_inline(raw[6:].strip())}</h5>")
        elif raw.startswith("#### "):
            if in_list:
                chunks.append("</ul>")
                in_list = False
            chunks.append(f"<h4>{_inline(raw[5:].strip())}</h4>")
        elif raw.startswith("|") and "|" in raw[1:]:
            if in_list:
                chunks.append("</ul>")
                in_list = False
            cells = [_inline(cell.strip()) for cell in raw.strip().strip("|").split("|")]
            if set(raw.replace("|", "").replace("-", "").replace(":", "").strip()) == set():
                continue
            tag = "td"
            chunks.append("<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>")
        elif raw.startswith("- ") or raw.startswith("* "):
            if not in_list:
                chunks.append("<ul>")
                in_list = True
            chunks.append(f"<li>{_inline(raw[2:].strip())}</li>")
        elif not raw.strip():
            if in_list:
                chunks.append("</ul>")
                in_list = False
        else:
            if in_list:
                chunks.append("</ul>")
                in_list = False
            chunks.append(f"<p>{_inline(raw)}</p>")
    if in_list:
        chunks.append("</ul>")
    return "\n".join(chunks) or "<p></p>"


def _confluence_base(cfg):
    return (cfg.get("confluence") or {}).get("base_url") or ""


def find_page(cfg, space, title):
    base = _confluence_base(cfg).rstrip("/")
    service = cfg.get("confluence") or {}
    if not all((base, space, title, service.get("email"), service.get("api_token"))):
        sys.exit("Check the Confluence site, account, space and page title. Nothing sent.")
    site = urlsplit(base)
    if not site.hostname or site.username or site.password or site.query or site.fragment:
        sys.exit("Check the configured Confluence site. Nothing sent.")
    try:
        resp = requests.get(
            f"{base}/rest/api/content", allow_redirects=False,
            params={"spaceKey": space, "title": title, "type": "page", "expand": "version,space"},
            auth=(service["email"], service["api_token"]),
            headers={"Accept": "application/json"}, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        rows = data["results"]
        if (resp.status_code != 200 or not isinstance(rows, list) or len(rows) > 1
                or data.get("start", 0) != 0 or data.get("_links", {}).get("next")
                or any(data.get(key, len(rows)) != len(rows) for key in ("size", "totalSize", "total"))
                or data.get("errors") or data.get("errorMessages")):
            raise ValueError
        if not rows:
            return None
        page = rows[0]
        if (not re.fullmatch(r"[1-9][0-9]*", str(page["id"])) or page["title"] != title
                or page["space"]["key"] != space or page.get("type", "page") != "page"
                or page.get("status", "current") != "current"):
            raise ValueError
        return page
    except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
        sys.exit("Could not verify a unique Confluence destination. Check access, space and title. "
                 "Nothing sent. The saved file remains available.")


def find_parent(cfg, space, parent_title):
    if not parent_title:
        return None
    return find_page(cfg, space, parent_title)


def _label_body(labels):
    return [{"prefix": "global", "name": name} for name in (labels or []) if name]


def confluence_action(cfg, opts, title, markdown, labels=None):
    base = _confluence_base(cfg).rstrip("/")
    if not base:
        sys.exit("publish.confluence needs confluence.base_url.")
    if not opts["space"]:
        sys.exit("publish.confluence.space is empty.")
    storage = markdown_to_storage(markdown)
    existing = find_page(cfg, opts["space"], title)
    body = {
        "type": "page",
        "title": title,
        "space": {"key": opts["space"]},
        "body": {"storage": {"value": storage, "representation": "storage"}},
    }
    follow = None
    if existing:
        current = existing.get("version")
        if not isinstance(current, dict) or type(current.get("number")) is not int or current["number"] < 1:
            sys.exit("Cannot verify the Confluence page version. Nothing sent.")
        version = current["number"] + 1
        body["version"] = {"number": version}
        page_id = existing.get("id")
        if labels:
            follow = {
                "method": "POST",
                "url": f"{base}/rest/api/content/{page_id}/label",
                "path": f"/wiki/rest/api/content/{page_id}/label",
                "body": _label_body(labels),
                "auth": "confluence",
                "kind": "publish-confluence-label",
                "summary": title,
                "description": f"label Confluence page {page_id}",
            }
        return {
            "method": "PUT",
            "url": f"{base}/rest/api/content/{page_id}",
            "path": f"/wiki/rest/api/content/{page_id}",
            "body": body,
            "auth": "confluence",
            "kind": "publish-confluence",
            "summary": title,
            "description": f"update Confluence page in {opts['space']}",
            "follow": follow,
        }
    if labels:
        body["metadata"] = {"labels": _label_body(labels)}
    parent = find_parent(cfg, opts["space"], opts["parent_page"])
    if opts["parent_page"] and not parent:
        sys.exit("Configured Confluence parent not found. Nothing sent. Check the space and parent title.")
    if parent:
        body["ancestors"] = [{"id": parent["id"]}]
    return {
        "method": "POST",
        "url": f"{base}/rest/api/content",
        "path": "/wiki/rest/api/content",
        "body": body,
        "auth": "confluence",
        "kind": "publish-confluence",
        "summary": title,
        "description": f"create Confluence page in {opts['space']}",
    }


def teams_action(opts, title, markdown):
    if not opts["webhook"]:
        sys.exit("publish.teams.webhook is empty.")
    # Incoming webhooks accept a simple text card.
    text = f"**{title}**\n\n{markdown}"
    return {
        "method": "POST",
        "url": opts["webhook"],
        "path": "Teams webhook (address hidden)",
        "body": {"text": text},
        "auth": "none",
        "kind": "publish-teams",
        "summary": title,
        "description": "post to the Teams webhook",
    }


def publish_file(cfg, args, path, title=None, labels=None, *, prepared=None):
    if not path or not os.path.exists(path):
        sys.exit(f"No file at {path!r} to publish.")
    with open(path, encoding="utf-8") as fh:
        markdown = fh.read()
    if prepared is not None and prepared != markdown:
        sys.exit("Report changed before publishing. Review the saved file first.")
    title = title or os.path.basename(path)
    # First heading wins as the page title when the caller did not set one.
    if title == os.path.basename(path):
        match = re.search(r"^#\s+(.+)$", markdown, re.M)
        if match:
            title = match.group(1).strip()
    cfg = dict(cfg, confluence=dict(cfg.get("confluence") or {}))
    opts = settings(cfg)
    secrets = [opts["webhook"]] + [(cfg.get(name) or {}).get("api_token") for name in ("jira", "confluence")]
    if any(value and str(value) in markdown for value in secrets):
        sys.exit("Possible service credential in the reviewed file. Remove it before publishing. Nothing sent.")
    actions = []
    if opts["confluence_enabled"]:
        actions.append(confluence_action(cfg, opts, title, markdown, labels=labels))
    if opts["teams_enabled"]:
        actions.append(teams_action(opts, title, markdown))
    if not actions:
        sys.exit("Nothing to publish. Enable publish.confluence and/or "
                 "publish.teams in config.")
    print(f"Publishing {path} ({len(actions)} destination(s))\n")
    operations = []
    destinations = []
    for action in actions:
        if action["kind"] == "publish-teams":
            token = hashlib.sha256(action["url"].encode()).hexdigest()[:12]
            destination = f"Teams (configured webhook {token})"
        else:
            site = urlsplit(_confluence_base(cfg))
            destination = f"Confluence {site.netloc} / {opts['space']}"
        print(destination)
        destinations.append(destination)
        for step in (action, action.get("follow")):
            if step:
                step["destination"] = destination
                operations.append(step)
                writes.preview(step)
        print("")
    prompt = "Send this file to " + " and ".join(destinations) + "? [y/N] "
    if not writes.should_write(args, prompt=prompt):
        return []
    with open(path, encoding="utf-8") as fh:
        if fh.read() != markdown:
            sys.exit("The file changed during approval. Nothing sent. Review it again.")
    results = []
    recovery = ("The saved file remains available. Check the audit log and each destination. "
                "Do not repeat successful sends. Verify uncertain delivery before retrying. "
                "Complete only missing steps at the destination.")
    for action in operations:
        kind = action["kind"]
        error = None
        result = None
        outcome = "success"
        try:
            result = writes.execute(cfg, action)
            if kind == "publish-confluence":
                page_id = str(result.get("id", "")) if isinstance(result, dict) else ""
                if not page_id.isdecimal() or (action["method"] == "PUT"
                                              and page_id != action["path"].split("/")[-1]):
                    raise requests.HTTPError("Page identity unconfirmed")
        except (requests.RequestException, KeyboardInterrupt) as err:
            error = err
            code = getattr(getattr(err, "response", None), "status_code", None)
            outcome = ("failure" if isinstance(code, int) and 400 <= code < 500 and code != 408
                       else "uncertain")
        try:
            writes.log_write(cfg, action, result=result if not error else None, error=error, outcome=outcome)
        except (OSError, ValueError, SystemExit):
            sys.exit(f"{kind}: {outcome}. Could not save the audit entry. {recovery}")
        if error is not None:
            sys.exit(f"{kind}: {outcome}. {explain(error)} {recovery}")
        print(f"Sent ({kind}).")
        results.append(result)
    return results


def run(cfg, args):
    path = getattr(args, "file", None)
    if not path:
        sys.exit("Which file? e.g.  pm publish weekly_report_2026-09-03.md")
    publish_file(cfg, args, path)
