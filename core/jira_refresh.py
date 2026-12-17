"""Bulk revalidation, never an updated-time authorization shortcut."""
import re
from urllib.parse import quote

from core import discovery_jira_inventory, sources
from core.diagnostics import Fault

FIELDS = discovery_jira_inventory.FIELDS + ["description"]
BATCH = 100
KEY = re.compile(r"[A-Z][A-Z0-9_]*-[1-9][0-9]*")


def issue(jira, key):
    if not KEY.fullmatch(key):
        raise Fault("scope")
    response = sources.send("GET", sources._api(jira, "issue/" + quote(key, safe="")),
                            params={"fields": ",".join(FIELDS)}, auth=sources._auth(jira),
                            headers={"Accept": "application/json"}, timeout=60)
    response.raise_for_status()
    row = response.json()
    check(row, key)
    return row


def check(row, key):
    if (not row.get("id") or row.get("key") != key or not KEY.fullmatch(key)
            or (row["fields"].get("project") or {}).get("key") != key.rsplit("-", 1)[0]):
        raise Fault("scope", "Jira identity or project changed")


def _expanded(page, field):
    """Accept one explicit, complete window only. Fall back on any ambiguity."""
    if not isinstance(page, dict):
        return None
    rows = page.get(field)
    if (not isinstance(rows, list) or type(page.get("total")) is not int
            or page.get("startAt") != 0 or page["total"] != len(rows)
            or page.get("isLast") is False or page.get("nextPage")
            or any(not r.get("id") for r in rows)
            or len({str(r["id"]) for r in rows}) != len(rows)):
        return None
    return rows


def bulk(jira, inventory, *, by_key=False):
    """Reconcile by stable identity, irrespective of response order."""
    if not inventory:
        return []
    expected = {str(r["id"]): r["key"] for r in inventory if r.get("id")}
    if by_key:
        expected = {r["key"]: r["key"] for r in inventory}
    if len(expected) != len(inventory) or len(inventory) > BATCH:
        raise Fault("pagination", "Jira batch")
    response = sources.send("POST", sources._api(jira, "issue/bulkfetch"),
                            json=dict(issueIdsOrKeys=list(expected), fields=FIELDS + ["comment"],
                                      expand=["changelog"]), auth=sources._auth(jira),
                            headers={"Accept": "application/json"}, timeout=60)
    if getattr(response, "status_code", 200) in (404, 405, 501):
        # Deployments without this capability must prove every identity
        # through the original, independently authorized search route.
        if any(not KEY.fullmatch(key) for key in expected.values()):
            raise Fault("scope")
        jql = "key IN (" + ", ".join(expected.values()) + ")"
        fallback = sources.search_issues(jira, jql, fields=FIELDS, max_items=0, with_metadata=True)
        if not fallback["complete"]:
            raise Fault("pagination")
        rows = []
        for row in fallback["issues"]:
            if row["key"] != expected.pop(row["key"] if by_key else str(row["id"]), None):
                raise Fault("scope")
            rows.append((row, {}))
        if expected:
            raise Fault("missing")
        return rows
    response.raise_for_status()
    payload = response.json()
    if payload.get("issueErrors") or not isinstance(payload.get("issues"), list):
        raise Fault("record", "Jira batch errors")
    result = []
    for item in payload["issues"]:
        key = expected.pop(item["key"] if by_key else str(item["id"]), None)
        if not key:
            raise Fault("pagination", "Jira batch identity")
        check(item, key)
        fields = dict(item["fields"])
        comments = _expanded(fields.pop("comment", None), "comments")
        history = _expanded(item.get("changelog"), "histories")
        # Never embed private child data inside an issue revision.
        row = {k: item[k] for k in ("id", "key", "self") if k in item}
        row["fields"] = fields
        result.append((row, dict(comment=comments, event=history)))
    if expected:
        raise Fault("missing", "Jira batch incomplete")
    return result
