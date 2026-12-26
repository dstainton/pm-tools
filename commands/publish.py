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

from core import artifacts, resources, state, writes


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


def _validate_destination(url, *, teams=False):
    """Reject unusable or unsafe destinations before even looking up a page."""
    try:
        if not isinstance(url, str):
            raise ValueError
        site = urlsplit(url)
        host = (site.hostname or "").rstrip(".")
        local = host in ("localhost", "127.0.0.1", "::1")
        if (not host or (site.scheme != "https" and not (local and site.scheme == "http"))
                or site.username is not None or site.port == 0 or site.netloc.endswith(":")
                or re.search(r"[\s\\<>#\x00-\x1f\x7f]", url) or "pending-configuration" in url.lower()
                or "${" in url or (not teams and "?" in url)
                or re.search(r"%(?![0-9a-fA-F]{2})", url)
                or "%" in host or ".." in host
                or teams and (not site.path.strip("/") or host in ("outlook.office.com", "webhook.office.com")
                              or host == "outlook.office365.com" or host.endswith(".webhook.office.com"))):
            raise ValueError
        requests.Request("POST", url).prepare()
    except (TypeError, ValueError, AttributeError, requests.RequestException):
        name = "Teams webhook (legacy connectors retired)" if teams else "Confluence site"
        sys.exit(f"Check the configured {name}. Nothing sent. The saved file remains available.")


def _failure(data):
    return isinstance(data, dict) and (any(data.get(key) for key in (
        "error", "errors", "errorMessages", "errorMessage", "errorCode"))
        or data.get("success") is False or data.get("ok") is False
        or data.get("status") in ("failed", "error", "Failed")
        or str(data.get("statusCode", "")).startswith(("4", "5")))


def _labels_confirmed(data, requested):
    if not isinstance(data, dict) or _failure(data):
        return False
    rows = data.get("results")
    if not isinstance(rows, list) or data.get("size", len(rows)) != len(rows):
        return False
    names = set()
    for row in rows:
        if (not isinstance(row, dict) or _failure(row) or not isinstance(row.get("name"), str)
                or not isinstance(row.get("prefix"), str)):
            return False
        if row["prefix"] == "global":
            names.add(row["name"])
    return all(label["name"] in names for label in requested)


def _confirmation(action, response):
    """Only return validated identifiers. Never retain an arbitrary response."""
    kind = action["kind"]
    mime = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    try:
        data = response.json()
    except (ValueError, RecursionError):
        data = None
    if _failure(data):
        return "failure", None
    if kind == "publish-teams" and mime != "text/html" and re.search(
            rb"\b(error|failed|failure|denied|invalid|throttled|forbidden)\b", response.content, re.I):
        return "failure", None
    if response.status_code == 202:
        return "accepted", None
    if response.status_code != 200:
        return "uncertain", None
    if kind == "publish-teams":
        # The legacy text webhook acknowledged with a literal 1. A workflow
        # trigger accepting a request gives no proof of a Teams post.
        if mime == "text/plain" and response.content.strip() == b"1":
            return "success", {}
        return "uncertain", None
    if mime != "application/json" or not isinstance(data, dict):
        return "uncertain", None
    body = action["body"]
    if kind == "publish-confluence-label":
        return ("success", {}) if _labels_confirmed(data, body) else ("uncertain", None)
    page_id = str(data.get("id", ""))
    version = data.get("version")
    if (not re.fullmatch("[1-9][0-9]*", page_id) or data.get("type") != "page"
            or data.get("status", "current") != "current" or data.get("title") != body["title"]
            or not isinstance(data.get("space"), dict) or data["space"].get("key") != body["space"]["key"]
            or not isinstance(version, dict) or type(version.get("number")) is not int
            or version["number"] != body.get("version", {}).get("number", 1)
            or action["method"] == "PUT" and page_id != action["path"].split("/")[-1]):
        return "uncertain", None
    requested = body.get("metadata", {}).get("labels")
    if requested:
        metadata = data.get("metadata")
        if not isinstance(metadata, dict) or not _labels_confirmed(metadata.get("labels"), requested):
            return "uncertain", {"id": page_id}
    return "success", {"id": page_id}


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
                or _failure(data)):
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
            "url": f"{base}/rest/api/content/{page_id}?expand=space,version",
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
        "url": f"{base}/rest/api/content?expand=space,version,metadata.labels",
        "path": "/wiki/rest/api/content",
        "body": body,
        "auth": "confluence",
        "kind": "publish-confluence",
        "summary": title,
        "description": f"create Confluence page in {opts['space']}",
    }


def teams_action(opts, title, markdown):
    # Preserve the existing text payload. No workflow or card conversion.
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


def _check_destinations(cfg, text):
    # A missing link cannot be repaired by guessing an issue's site or a page ID.
    from core import citations, knowledge_sources
    if re.search(r"(?i)file://|\]\((?!https?://)[^)]*\)|(?:^|\s)(?:[A-Za-z]:\\|/(?:Users|home|tmp)/)", text):
        sys.exit("Remove private paths or repair incomplete links before sharing. Nothing sent.")
    for match in _LINK.finditer(text):
        url = match[2]
        try:
            site = urlsplit(url)
            valid = (site.scheme in ("http", "https") and site.hostname and site.username is None
                     and not any(c.isspace() or not c.isprintable() for c in url))
        except ValueError:
            valid = False
        if not valid:
            sys.exit("A link is incomplete or unsafe. Check the original destination. Nothing sent.")
    projects = set(knowledge_sources.projects(cfg))
    remaining = citations._MD_LINK.sub("", text)
    if any(key.split("-")[0] in projects for key in citations._BARE_KEY.findall(remaining)):
        sys.exit("A Jira reference has no verified link. Review the issue and prepare a fresh draft. Nothing sent.")


def _delivery(cfg, path, text, action, result=None):
    """Reserve the exact file and destination before a request, including uncertain sends."""
    key = artifacts.digest([resources.canonical(path), text, action["kind"], action["destination"]])
    index = artifacts.folder(cfg) / "distribution.json"
    index.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with resources.guard(index, "distribution"):
        data = state.load_checkpoint(index)
        if result is None and data.get(key) not in (None, "failure"):
            sys.exit(f"{action['destination']} already attempted ({data[key]}). "
                     "Check the destination and audit log. Complete only missing steps there.")
        data[key] = result or "uncertain"
        state.save_state(index, data)


def publish_file(cfg, args, path, title=None, labels=None, *, prepared=None):
    if not path or not os.path.exists(path):
        sys.exit(f"No file at {path!r} to publish.")
    with open(path, encoding="utf-8") as fh:
        markdown = fh.read()
    if prepared is not None and prepared != markdown:
        sys.exit("Report changed before publishing. Review the saved file first.")
    _check_destinations(cfg, markdown)
    title = title or os.path.basename(path)
    # First heading wins as the page title when the caller did not set one.
    if title == os.path.basename(path):
        match = re.search(r"^#\s+(.+)$", markdown, re.M)
        if match:
            title = match.group(1).strip()
    opts = settings(cfg)
    if opts["teams_enabled"]:
        _validate_destination(opts["webhook"], teams=True)
    if opts["confluence_enabled"]:
        from core import config
        config.require(cfg, "confluence")
        if not isinstance(cfg.get("confluence"), dict) or not isinstance(opts["parent_page"], str):
            sys.exit("Check Confluence settings. Nothing sent.")
        _validate_destination(_confluence_base(cfg))
        if any(not isinstance(value, str) or not value.strip() or not value.isprintable() for value in (
                opts["space"], cfg["confluence"].get("email"), cfg["confluence"].get("api_token"))):
            sys.exit("Check Confluence space and sign-in. Nothing sent.")
    cfg = dict(cfg, confluence=dict(cfg.get("confluence") or {}))
    secrets = [opts["webhook"]] + [(cfg.get(name) or {}).get("api_token") for name in ("jira", "confluence")]
    if any(value and any(str(value) in str(field) for field in (markdown, title, path, opts["space"], labels))
           for value in secrets):
        sys.exit("Possible service credential in the reviewed file. Remove it before publishing. Nothing sent.")
    actions = []
    if opts["confluence_enabled"]:
        actions.append(confluence_action(cfg, opts, title, markdown, labels=labels))
    if opts["teams_enabled"]:
        actions.append(teams_action(opts, title, markdown))
    if not actions:
        sys.exit("Nothing to publish. Enable publish.confluence and/or "
                 "publish.teams in config.")
    from core import locations
    print(f"Publishing {locations.file(path)} ({len(actions)} destination(s))\n")
    operations = []
    destinations = []
    for action in actions:
        if action["kind"] == "publish-teams":
            token = hashlib.sha256(action["url"].encode()).hexdigest()[:12]
            destination = f"Teams (configured webhook {token})"
            print("Legacy connectors retired. Text webhook only. Workflow delivery cannot be verified.")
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
    prompt = "Send this file to " + " and ".join(destinations) + "? Press [Y] for yes or [Enter] for no. "
    if not writes.should_write(args, prompt=prompt):
        return []
    if cfg.get("_config_path") and cfg.get("_revision"):
        resources.check(cfg["_config_path"], cfg["_revision"])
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
        if prepared is not None:
            _delivery(cfg, path, markdown, action)
        try:
            outcome, result = _confirmation(action, writes.send_action(cfg, action))
            if outcome != "success":
                error = {"accepted": "Accepted but delivery unconfirmed.",
                         "failure": "The service reported a failure.",
                         "uncertain": "The response did not confirm delivery."}[outcome]
                if result:
                    error = "Page confirmed. Labels unconfirmed."
        except (requests.RequestException, KeyboardInterrupt, ValueError) as err:
            error = err
            code = getattr(getattr(err, "response", None), "status_code", None)
            outcome = ("failure" if isinstance(code, int) and 400 <= code < 500 and code != 408
                       else "uncertain")
        try:
            writes.log_write(cfg, action, result=result, error=error, outcome=outcome)
            if prepared is not None:
                _delivery(cfg, path, markdown, action, outcome)
        except (OSError, ValueError, SystemExit):
            sys.exit(f"{kind}: {outcome}. Could not save the audit entry. {recovery}")
        if error is not None:
            reason = error if isinstance(error, str) else explain(error)
            sys.exit(f"{kind}: {outcome}. {reason} {recovery}")
        print(f"Sent ({kind}).")
        results.append(result)
    return results


def run(cfg, args):
    path = getattr(args, "file", None)
    if not path:
        sys.exit("Which file? e.g.  pm publish weekly_report_2026-09-03.md")
    # A generated copy must retain its original eligibility and audience.
    if str(path).lower().endswith(".json"):
        sys.exit("Companion data is for local use only.")
    # A second spelling or filesystem link must not change the original eligibility.
    if os.path.islink(path):
        sys.exit("Review the original file before publishing. Nothing sent.")
    for pointer in artifacts.folder(cfg).glob("item-*.json"):
        record = state.load_checkpoint(pointer)
        for name in ("path", "companion"):
            original = record.get(name)
            if not original:
                continue
            try:
                same = os.path.samefile(path, original)
            except FileNotFoundError:
                continue
            except OSError:
                sys.exit("Cannot verify the saved file. Check local access. Nothing sent.")
            if same:
                sys.exit("Use pm saved drafts to review this copy. Only complete audience reports are eligible.")
    publish_file(cfg, args, path)
