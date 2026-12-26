"""Retain the two existing number spaces. Share choices, never write authority."""
import datetime as dt
from pathlib import Path
import sys

from core import artifacts, paths, resources, state


def identity(cfg, actor, row):
    return artifacts.digest([artifacts.profile(cfg), actor, cfg["jira"]["base_url"],
                             row["key"], row["kind"]])


def choices(cfg):
    return Path(paths.local_dir(cfg)) / ("action-choices-" + artifacts.profile(cfg) + ".json")


def disposition(cfg, actor, row):
    item = state.load_checkpoint(choices(cfg)).get(identity(cfg, actor, row), {})
    if item.get("revision") != row.get("revision"):
        return "outstanding"
    if item.get("until") and item["until"] <= str(dt.date.today()):
        return "outstanding"
    return item.get("status", "outstanding") + (" until " + item["until"] if item.get("until") else "")


def decide(cfg, actor, row, status, until=None):
    from core import working
    if not actor or not row.get("revision"):
        sys.exit("Verify the account and issue revision first.")
    if status == "later":
        try:
            if working.date(until or "") <= dt.date.today():
                raise ValueError
        except ValueError:
            sys.exit("Choose a future reminder date in YYYY-MM-DD form.")
    elif until:
        sys.exit("Only a reminder needs a date.")
    path = choices(cfg)
    with resources.guard(path, "action choices"):
        data = state.load_checkpoint(path)
        data[identity(cfg, actor, row)] = dict(status=status, until=until, revision=row["revision"])
        state.save_state(path, data)
    print("Personal choice saved. Jira and any underlying risk are unchanged.")


def generation(record):
    return artifacts.digest({k: v for k, v in record.items() if k != "generation"})


def entries(record):
    if record.get("generation") and record["generation"] != generation(record):
        sys.exit("Saved actions changed. Check the original profile and restore a verified copy.")
    result = dict(record.get("retained", {}))
    context = {k: v for k, v in record.items() if k not in ("actions", "retained", "generation")}
    for row in record.get("actions", []):
        key = str(row["n"])
        if key in result:
            sys.exit("Ambiguous saved action number. Check local history.")
        result[key] = dict(context=context, row=row, status="active")
    return result


def select(record, number):
    """Reconstruct only an original scoped review for independent live revalidation."""
    entries(record)
    if any(a["n"] == number for a in record.get("actions", [])):
        return record
    item = entries(record).get(str(number))
    if not item or item["status"] != "active":
        sys.exit("Unknown, replaced, closed or unverified action. Review the saved actions.")
    snapshot = dict(item["context"], actions=[item["row"]])
    snapshot["generation"] = generation(snapshot)
    return snapshot


def reconcile(previous, record, observations, allocate):
    """Only a complete, positive observation can retire an outstanding condition."""
    prior = entries(previous)
    owner, actor = record["owner"], record["actor"]
    scope = set(record["scope"])
    complete = record["complete"] and actor
    current = {a["key"]: a for a in record["actions"]}
    changes = {}
    for row in current.values():
        row["n"] = None
    for number, old in sorted(list(prior.items()), key=lambda pair: int(pair[0])):
        context, row = old["context"], old["row"]
        if context.get("owner") != owner or row.get("workstream") not in scope:
            continue
        if not actor and old["status"] == "active":
            old["status"] = "unverified"
        if context.get("actor") != actor:
            continue
        key = row["key"]
        new = current.get(key)
        if old["status"] in ("closed", "replaced"):
            if new:
                changes[key] = f"Recurrence after #{number}"
            continue
        if not complete or key not in observations or (new and not new.get("verified")):
            old["status"] = "unverified"
            if new and new["n"] is None and row["kind"] == new["kind"]:
                new["n"] = row["n"]
                new["verified"] = False
                new["last_verified"] = row.get("last_verified", context.get("date"))
                del prior[number]
            continue
        if new is None:
            complete_check = row["kind"] not in ("mention", "new-bug") or record.get("expanded", True)
            if observations[key] == "clear" and complete_check:
                old.update(status="closed", checked=record["date"])
                changes[key] = f"Closed #{number}. The checked condition cleared."
            else:
                old["status"] = "unverified"
            continue
        if (row["kind"] == new["kind"] and new["n"] is None
                and (row.get("source") == new.get("source")
                     or (not row.get("verified") and row.get("revision") == new.get("revision")))):
            new["n"] = row["n"]
            del prior[number]
            changes[key] = "Rechecked"
        else:
            old["status"] = "replaced"
            changes[key] = f"Replaces #{number}. {row['description']} → {new['description']} (issue facts changed)"
    allocate([row for row in current.values() if row["n"] is None])
    record["retained"] = prior
    record["generation"] = generation(record)
    return changes


def visible(cfg, record, actor):
    selected = {w["abbrev"] for w in cfg.get("_workstreams", cfg.get("workstreams", []))}
    for item in entries(record).values():
        row, context = item["row"], item["context"]
        if (context.get("owner") != artifacts.profile(cfg) or context.get("actor") != actor
                or row.get("workstream") not in selected or item["status"] in ("closed", "replaced")):
            continue
        verified = item["status"] == "active" and context.get("complete") and row.get("verified")
        verified = verified and not row.get("attempted") and context["date"] == str(dt.date.today())
        yield dict(row, checked=row.get("last_verified") or context["date"], available=bool(verified),
                   review_scope=context["scope"],
                   choice=disposition(cfg, actor, row))


def reserve(cfg, actor, row, *, commit=False, confirmed=False):
    """One reservation per issue revision and operation across both review paths."""
    path = choices(cfg).with_suffix(".attempts")
    token = artifacts.digest([actor, row["key"], row.get("revision"), row["preview"]])
    pending = "pending-" + identity(cfg, actor, row)
    with resources.guard(path, "attempts"):
        attempts = state.load_checkpoint(path)
        if confirmed:
            if attempts.get(pending) == token:
                del attempts[pending]
                state.save_state(path, attempts)
            return
        if token in attempts or pending in attempts:
            sys.exit("Already attempted. Reconcile the result in Jira and the write log before another change.")
        if commit:
            attempts[token] = str(dt.date.today())
            attempts[pending] = token
            state.save_state(path, attempts)
