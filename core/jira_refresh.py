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
    if getattr(response, "status_code", 200) == 404:
        raise Fault("missing")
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


def bulk(jira, inventory, *, by_key=False, recovering=False, unsupported=None, note=lambda message: None):
    """Reconcile by stable identity, irrespective of response order."""
    if not inventory:
        return []
    expected = {str(r["id"]): r["key"] for r in inventory if r.get("id")}
    if by_key:
        expected = {r["key"]: r["key"] for r in inventory}
    if len(expected) != len(inventory) or len(inventory) > BATCH:
        raise Fault("pagination", "Jira batch")
    unsupported = unsupported if unsupported is not None else set()
    response = _batch(jira, "issue", dict(issueIdsOrKeys=list(expected), fields=FIELDS + ["comment"],
                                         expand=["changelog"]), unsupported)
    if response is None:
        if recovering:
            # Search cannot independently corroborate a search inventory.
            raise Fault("record", "Individual Jira checks required")
        note("Bulk issue reads unavailable. Checking issues and children separately. This can take longer.")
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
            check(row, row["key"])
            rows.append((row, {}))
        if expected:
            raise Fault("missing")
        return rows
    payload = response.json()
    failures = payload.get("issueErrors") or []
    if payload.get("errors") or (failures and not by_key) or not isinstance(payload.get("issues"), list):
        raise Fault("record", "Jira batch errors")
    result = []
    pending = {}
    identities = set()
    for item in payload["issues"]:
        key = expected.pop(item["key"] if by_key else str(item["id"]), None)
        if not key:
            raise Fault("pagination", "Jira batch identity")
        check(item, key)
        if str(item["id"]) in identities:
            raise Fault("pagination", "Duplicate Jira issue identity")
        identities.add(str(item["id"]))
        fields = dict(item["fields"])
        comments = _expanded(fields.pop("comment", None), "comments")
        history = _expanded(item.get("changelog"), "histories")
        # Never embed private child data inside an issue revision.
        row = {k: item[k] for k in ("id", "key", "self") if k in item}
        row["fields"] = fields
        children = dict(comment=comments, event=history)
        result.append((row, children))
        page = item.get("changelog")
        total = page.get("total") if isinstance(page, dict) else None
        if history is None and type(total) is int and 0 < total <= 10000:
            pending[str(item["id"])] = (total, children)
    if failures:
        # Check identified successes independently. Omission alone never
        # establishes denial. Reject errors that might refer to a success.
        missing = {i for i, row in enumerate(inventory) if row["key"] in expected}
        if (not by_key or not isinstance(failures, list) or len(failures) > len(missing)
                or any(not isinstance(f, dict) for f in failures)):
            raise Fault("record", "Jira batch errors")
        ids = {f["id"] for f in failures if isinstance(f.get("id"), str) and f["id"].strip()}
        returned = {str(i[field]) for i, _ in result for field in ("id", "key")}
        identified = len(ids) == len(failures) and not ids.intersection(returned)
        positional = (all(type(f.get("failedElementNumber")) is int and f.get("status") in (403, 404)
                          and "id" not in f for f in failures)
                      and {f["failedElementNumber"] for f in failures} == missing)
        if not identified and not positional:
            raise Fault("record", "Jira batch errors")
    if expected and not by_key:
        raise Fault("missing", "Jira batch incomplete")
    if len(pending) > 1:
        _histories(jira, pending, unsupported, note)
    extra = sum(value is None for _, children in result for value in children.values())
    if extra:
        note(f"Checking {extra} incomplete comment or history collections separately. This can take longer.")
    return result


def _batch(jira, operation, body, unsupported):
    if operation in unsupported:
        return None
    response = sources.send("POST", sources._api(jira, operation + "/bulkfetch"), json=body,
                            auth=sources._auth(jira), headers={"Accept": "application/json"}, timeout=60)
    if getattr(response, "status_code", 200) in (404, 405, 501):
        unsupported.add(operation)
        return None
    response.raise_for_status()
    return response


def _histories(jira, pending, unsupported, note):
    """Use complete cross-issue history only with independent per-issue totals."""
    body = dict(issueIdsOrKeys=list(pending), maxResults=1000)
    tokens = set()
    histories = {uid: {} for uid in pending}
    # At most 100 pages per issue batch. On a smaller-than-expected
    # server window, discard partial results and use individual pagination.
    for page in range(100):
        note(f"Checking history for {len(pending)} issues together, page {page + 1}")
        response = _batch(jira, "changelog", body, unsupported)
        if response is None:
            return
        payload = response.json()
        groups = payload.get("issueChangeLogs")
        if not isinstance(groups, list) or payload.get("errors") or payload.get("issueErrors"):
            raise Fault("record", "Jira history")
        received = 0
        for group in groups:
            uid = str(group["issueId"])
            if uid not in pending or not isinstance(group.get("changeHistories"), list):
                raise Fault("scope", "Jira history")
            for event in group["changeHistories"]:
                key = str(event.get("id") or "")
                if not key or key in histories[uid] or len(histories[uid]) >= pending[uid][0]:
                    raise Fault("pagination", "Jira history")
                histories[uid][key] = event
                received += 1
        token = payload.get("nextPageToken")
        if token is None:
            for uid, (total, children) in pending.items():
                if len(histories[uid]) == total:
                    children["event"] = list(histories[uid].values())
                    children["history_route"] = "bulk"
            return
        if not isinstance(token, str) or not token.strip() or token in tokens or not received:
            raise Fault("pagination", "Jira history")
        tokens.add(token)
        body = dict(body, nextPageToken=token)
