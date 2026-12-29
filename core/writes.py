"""The one path that writes to Jira.

Contract, settled 2026-09-03:

* Preview the payload.
* Confirm once (`--yes` skips the prompt; `--dry-run` stops after preview).
* Send.
* Append a line to `~/.pm-tools/write-log.jsonl`.
* Nothing on this path runs on a schedule.

Non-interactive runs (tests, scripts) must pass `--yes` or `--dry-run`.
A missing TTY without `--yes` is a refused write, not a hang.
"""

from core import resources
from core.diagnostics import explain
import datetime as dt
import json
import os
import sys

import requests

from core import paths, sources


def adf_doc(text):
    """Jira Cloud comment / description body."""
    return {"type": "doc", "version": 1,
            "content": [{"type": "paragraph",
                         "content": [{"type": "text", "text": str(text)}]}]}


def preview(action):
    """Keep authenticated account identifiers private in assignment previews."""
    method = action.get("method") or "PUT"
    path = action.get("path") or ""
    print(f"Would {method} {path}")
    if action.get("key") or action.get("summary"):
        bits = [b for b in (action.get("key"), action.get("summary")) if b]
        print("  " + " — ".join(bits))
    if action.get("description"):
        print(f"  {action['description']}")
    if action.get("body") is not None:
        body = action["body"]
        if action.get("kind") in ("unassigned", "new-bug") and isinstance(body, dict):
            fields = body.get("fields") or {}
            if "assignee" in fields:
                body = dict(body, fields=dict(fields, assignee="Signed-in Jira account"))
        print("  " + json.dumps(body, indent=2).replace("\n", "\n  "))


def should_write(args, *, prompt="Send this to Jira? [Y] approves. [Enter] declines.\n"):
    """True when the user confirmed; False on --dry-run; exits if unsafe."""
    if getattr(args, "dry_run", False):
        print("\n--dry-run: nothing was sent.")
        return False
    if getattr(args, "yes", False):
        return True
    if not sys.stdin.isatty():
        sys.exit("Refusing to write: stdin is not a terminal. "
                 "Re-run with --yes to confirm, or --dry-run to preview.")
    try:
        reply = input("\n" + prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        reply = ""
    if reply in ("y", "yes"):
        return True
    print("Cancelled. Nothing was sent.")
    return False


def send_action(cfg, action):
    """Send exactly once. Preserve status, headers and bytes for the caller."""
    jira = cfg.get("jira") or {}
    if action.get("url"):
        url = action["url"]
    else:
        url = jira["base_url"].rstrip("/") + action["path"]
    method = (action.get("method") or "PUT").upper()
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if action.get("auth") == "none":
        auth = None
    else:
        service = cfg[action.get("auth", "jira")]
        auth = (service["email"], service["api_token"])
    if method not in ("PUT", "POST"):
        sys.exit(f"Unsupported write method {method}.")
    resp = sources.send(method, url, json=action.get("body") or {}, mutation=True,
                        auth=auth, headers=headers, timeout=60)
    resp.raise_for_status()
    return resp


def execute(cfg, action):
    """Jira mutations may succeed without returning content."""
    resp = send_action(cfg, action)
    if not resp.content:
        return {}
    try:
        return resp.json()
    except ValueError:
        return {}


def log_write(cfg, action, result=None, error=None, *, outcome=None):
    path = paths.write_log_path(cfg)
    record = {
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "method": action.get("method"),
        "path": action.get("path"),
        "key": action.get("key"),
        "kind": action.get("kind"),
        "ok": error is None,
    }
    if outcome:
        record["outcome"] = outcome
        record["destination"] = action["destination"]
    if error:
        record["error"] = explain(error) if isinstance(error, BaseException) else "Write unconfirmed"
    if result and isinstance(result, dict):
        if not outcome and result.get("key"):
            record["created"] = result.get("key")
        if action.get("auth") == "confluence" and str(result.get("id", "")).isdigit():
            record["published"] = result.get("id")
    with resources.guard(path, "audit log"), open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def _fill_current_user(cfg, action):
    """Replace the `(current user)` assignee placeholder with a real accountId."""
    body = action.get("body")
    if not isinstance(body, dict):
        return action
    assignee = (body.get("fields") or {}).get("assignee") or {}
    if assignee.get("accountId") != "(current user)":
        return action
    me = sources.fetch_myself(cfg["jira"])
    account = me.get("accountId")
    if not account:
        sys.exit("Could not resolve your Jira account id.")
    action = dict(action)
    body = dict(body)
    fields = dict(body.get("fields") or {})
    fields["assignee"] = {"accountId": account}
    body["fields"] = fields
    action["body"] = body
    return action


class InboxWriteError(Exception):
    """A filing attempt reached Jira or its outcome cannot be confirmed."""


def apply_action(cfg, args, action, *, before_send=None, confirmed=None):
    """Preview, confirm, send, log. Returns the response or None."""
    action = _fill_current_user(cfg, action)
    preview(action)
    if not should_write(args):
        return None
    if before_send:
        before_send(action)
    try:
        result = execute(cfg, action)
    except requests.RequestException as err:
        if action.get("kind") == "inbox-create":
            try:
                log_write(cfg, action, error=type(err).__name__)
            except (OSError, ValueError):
                raise InboxWriteError("Jira creation is uncertain and audit logging failed.") from None
            raise InboxWriteError("Could not confirm Jira creation.") from None
        log_write(cfg, action, error=err)
        sys.exit(f"Write failed: {explain(err)}")
    created = result.get("key") if isinstance(result, dict) else None
    try:
        log_write(cfg, action, result=result)
    except (OSError, ValueError, TypeError):
        if action.get("kind") != "inbox-create":
            raise
        outcome = f"Jira created {created}." if created else "Jira returned no issue key."
        raise InboxWriteError(f"{outcome} Could not save the local write log.") from None
    if confirmed:
        confirmed()
    if action.get("kind") == "inbox-create":
        # Reserve None for a non-send. JSON null after POST has no usable key.
        return {} if result is None else result
    if created:
        print(f"\nCreated {created}.")
    else:
        print("\nSent.")
    return result


def action_update_issue(key, fields, kind, summary="", description=""):
    return {
        "method": "PUT",
        "path": f"/rest/api/3/issue/{key}",
        "body": {"fields": fields},
        "key": key,
        "kind": kind,
        "summary": summary,
        "description": description,
    }


def action_comment(key, text, kind="comment", summary=""):
    return {
        "method": "POST",
        "path": f"/rest/api/3/issue/{key}/comment",
        "body": {"body": adf_doc(text)},
        "key": key,
        "kind": kind,
        "summary": summary,
        "description": "add a comment",
    }


def action_create_issue(fields, kind="create", summary=""):
    return {
        "method": "POST",
        "path": "/rest/api/3/issue",
        "body": {"fields": fields},
        "kind": kind,
        "summary": summary,
        "description": "create the issue",
    }
