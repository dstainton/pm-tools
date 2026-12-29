"""Retain the two existing number spaces. Share choices, never write authority."""
import datetime as dt
from pathlib import Path
import sys

from core import artifacts, paths, resources, state


def identity(cfg, actor, row):
    return artifacts.digest([artifacts.profile(cfg), actor, cfg["jira"]["base_url"],
                             row["key"], row["kind"]])


FOLLOW_UPS = ("blocked", "untouched")


def account(value):
    """Match only opaque Jira account IDs in this profile's authenticated reads."""
    return artifacts.digest(value) if isinstance(value, str) and value.strip() else None


def source(issue, kind, *, triage_account=None, triage=False):
    """Preserve the original fingerprint for proposals unrelated to follow-ups."""
    evidence = dict(issue)
    evidence.pop("_actor", None)
    if kind not in FOLLOW_UPS:
        evidence.pop("_assignment", None)
    if triage:
        evidence.pop("_daily_fields", None)
        return artifacts.digest([evidence, triage_account])
    return artifacts.digest(evidence)


def follow_up(kind, issue):
    if kind not in FOLLOW_UPS:
        return None
    assigned = issue.get("_assignment")
    if assigned == "unassigned":
        return None
    if not assigned or not issue.get("_actor"):
        return "Check the assignment and review the blocker." if kind == "blocked" else (
            "Check the assignment and review progress.")
    if assigned == issue["_actor"]:
        return ("Review the blocker and the expected resolution date." if kind == "blocked"
                else "Review progress and decide what to do next.")
    return None


def check_request(expected, issue):
    advice = follow_up(expected["kind"], issue)
    if advice:
        sys.exit(advice + " No Jira change prepared.")


def condition(issue, kind):
    """The reason for the suggestion, independent of title, fetch scope and write revision."""
    facts = [issue.get("_record_id"), kind, issue.get("due_date")]
    if kind == "blocked":
        facts.extend([issue.get("status"), issue.get("flagged"),
                      sorted((link.get("key") or "", link.get("relation") or "", link.get("status_category") or "")
                             for link in issue.get("links") or [])])
    if kind == "mention":
        facts.append(issue.get("mention_comment"))
    if kind in FOLLOW_UPS:
        facts.append(issue.get("_assignment"))
    elif kind == "new-bug":
        facts.append(issue.get("assignee"))
    return artifacts.digest(facts)


def reconcile_assignments(issues):
    """Withhold requests when overlapping reads disagree about the assignee."""
    first = {}
    conflicts = set()
    for issue in issues:
        key, assigned = issue["key"], issue.get("_assignment")
        if first.setdefault(key, assigned) != assigned:
            conflicts.add(key)
    for issue in issues:
        if issue["key"] in conflicts:
            issue.update(_assignment=None, assignee="Assignment unknown", _daily_fields=False)
    return conflicts


def memberships(issues):
    result = {}
    for issue in issues:
        group = result.setdefault(issue["key"], [])
        if issue.get("workstream") not in group:
            group.append(issue.get("workstream"))
    return result


def streams(context, row):
    return (context.get("memberships") or {}).get(row["key"], [row.get("workstream")])


def compatible(cfg, saved, row):
    """Validate the original binding locally, then read only the chosen intersection."""
    from core import proposals
    original = saved.get("scope") or []
    available = {w["abbrev"]: w for w in cfg["workstreams"]}
    selected = {w["abbrev"] for w in cfg["_workstreams"]}
    if not original or not set(original) <= available.keys():
        sys.exit("Saved scope unavailable. Review the action again.")
    bound = dict(cfg, _workstreams=[available[code] for code in original])
    if proposals.identity(bound) != saved.get("binding"):
        sys.exit("Different profile or scope. Review the action again.")
    check = [w for w in bound["_workstreams"] if w["abbrev"] in selected]
    eligible = set(streams(saved, row)) & {w["abbrev"] for w in check}
    if not eligible:
        sys.exit("This action is outside the requested scope. Review the selected work.")
    return dict(cfg, _workstreams=check, _action_members=eligible, _original_stream=available[row["workstream"]])


def choices(cfg):
    return Path(paths.local_dir(cfg)) / ("action-choices-" + artifacts.profile(cfg) + ".json")


def disposition(cfg, actor, row, signal=None):
    item = state.load_checkpoint(choices(cfg)).get(identity(cfg, actor, row), {})
    if (item["signal"] != signal if item.get("signal") else item.get("revision") != row.get("revision")):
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
        data[identity(cfg, actor, row)] = dict(status=status, until=until, revision=row["revision"],
                                             signal=row.get("signal"), decided=dt.datetime.now(dt.timezone.utc).isoformat())
        state.save_state(path, data)
    print("Personal choice saved. Jira and any underlying risk are unchanged.")


def generation(record):
    return artifacts.digest({k: v for k, v in record.items() if k != "generation"})


def entries(record):
    if record.get("generation") and record["generation"] != generation(record):
        sys.exit("Saved actions changed. Check the original profile and restore a verified copy.")
    # Reconciliation changes status on these entries. Preserve the comparison snapshot.
    result = {n: dict(item) for n, item in record.get("retained", {}).items()}
    context = {k: v for k, v in record.items() if k not in ("actions", "retained", "generation", "earlier")}
    for row in record.get("actions", []):
        key = str(row["n"])
        if key in result:
            sys.exit("Ambiguous saved action number. Check local history.")
        result[key] = dict(context=context, row=row, status="active")
        if key in record.get("earlier", {}):
            result[key]["earlier"] = record["earlier"][key]
    return result


def _carry(record, number, old, reviewed):
    """Keep one scoped proof per omitted member, never a union of write scopes."""
    row, context = old["row"], old["context"]
    known = dict(old.get("earlier", {}))
    if context.get("complete") and row.get("verified"):
        # Do not retain unrelated issues or nest previous lists in each proof.
        proof = {k: v for k, v in context.items() if k not in ("signals", "memberships", "cleared")}
        key = row["key"]
        proof["signals"] = {key: context.get("signals", {}).get(key)}
        for code in streams(context, row):
            known[code] = dict(context=dict(proof, memberships={key: [code]}), row=row)
    for code in reviewed:
        known.pop(code, None)
    if known:
        record.setdefault("earlier", {})[number] = known


def _scoped(item, selected):
    """Prefer the latest observation. Fall back only to a previously checked member."""
    if not selected or selected.intersection(streams(item["context"], item["row"])):
        return item
    for code, proof in item.get("earlier", {}).items():
        if code in selected:
            return proof
    return item


def _usable(item, proof):
    row = item["row"]
    return (item["status"] == "active" and item["context"].get("complete") and row.get("verified")
            and not row.get("attempted") and not proof["row"].get("attempted")
            and proof["row"].get("revision") == row.get("revision")
            and proof["context"]["date"] == item["context"]["date"] == str(dt.date.today()))


def select(record, number, selected=None):
    """Reconstruct only an original scoped review for independent live revalidation."""
    item = entries(record).get(str(number))
    if not item or item["status"] != "active":
        sys.exit("Unknown, replaced, closed or unverified action. Review the saved actions.")
    proof = _scoped(item, selected)
    if proof is not item:
        if not _usable(item, proof):
            sys.exit("Membership needs a fresh review. Refresh the selected work.")
    elif any(a["n"] == number for a in record.get("actions", [])):
        return record
    snapshot = dict(proof["context"], actions=[proof["row"]])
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
        if context.get("owner") != owner or (
                row["key"] not in observations and not scope.intersection(streams(context, row))
                and not scope.intersection(old.get("earlier", {}))):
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
                if key in context.get("signals", {}):
                    record.setdefault("signals", {})[key] = context["signals"][key]
                _carry(record, number, old, set())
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
        signal = context.get("signals", {}).get(key)
        if (row["kind"] == new["kind"] and new["n"] is None
                and ((signal and signal == record.get("signals", {}).get(key))
                     or (not signal and row.get("source") == new.get("source"))
                     or (not row.get("verified") and row.get("revision") == new.get("revision")))):
            new["n"] = row["n"]
            _carry(record, number, old, scope)
            del prior[number]
            changes[key] = "Rechecked"
        else:
            old["status"] = "replaced"
            changes[key] = f"Replaces #{number}. {row['kind']} → {new['description']} (issue facts changed)"
    allocate([row for row in current.values() if row["n"] is None])
    record["retained"] = prior
    record["generation"] = generation(record)
    return changes


def settle(cfg, record, observations, peer_path):
    """Retire corresponding references only after publishing complete positive evidence."""
    if not record["complete"] or not record.get("actor"):
        return
    current = {r["key"]: r for r in record["actions"] if r.get("verified")}

    def resolution(item):
        row, context = item["row"], item["context"]
        key = row["key"]
        if (key not in observations or context.get("owner") != record["owner"]
                or context.get("actor") != record["actor"]
                or context.get("generated_at", "") > record["generated_at"]):
            return
        signal = context.get("signals", {}).get(key)
        if key in current and current[key]["kind"] == row["kind"]:
            if signal and signal != record["signals"].get(key):
                return "replaced"
        elif row["kind"] in record.get("cleared", {}).get(key, []):
            return "closed"

    closed = [item for item in entries(record).values()
              if item["status"] in ("closed", "replaced") and resolution(item)]
    if Path(peer_path).is_file():
        with resources.guard(peer_path, "actions"):
            peer = state.load_checkpoint(peer_path)
            retired = {}
            changed = False
            for number, item in entries(peer).items():
                reason = resolution(item)
                if reason and item["status"] in ("active", "unverified"):
                    retired[number] = dict(item, status=reason, checked=record["date"])
                    closed.append(item)
                elif item["status"] in ("active", "unverified"):
                    key = item["row"]["key"]
                    context = item["context"]
                    if (key not in current or key not in observations or context.get("actor") != record["actor"]
                            or context.get("owner") != record["owner"]
                            or context.get("generated_at", "") > record["generated_at"]):
                        continue
                    removed = set(record["scope"]).difference(streams(record, current[key]))
                    known = streams(context, item["row"])
                    if removed.intersection(known):
                        target = context if number in peer.get("retained", {}) else peer
                        target.setdefault("memberships", {})[key] = [code for code in known if code not in removed]
                        changed = True
                    for code in removed.intersection(item.get("earlier", {})):
                        del item["earlier"][code]
                        changed = True
            if retired or changed:
                peer["actions"] = [r for r in peer["actions"] if str(r["n"]) not in retired]
                peer.setdefault("retained", {}).update(retired)
                peer["generation"] = generation(peer)
                state.save_state(peer_path, peer)
    path = choices(cfg)
    if closed and path.exists():
        with resources.guard(path, "action choices"):
            data = state.load_checkpoint(path)
            for item in closed:
                row = item["row"]
                key = identity(cfg, record["actor"], row)
                choice = data.get(key, {})
                signal = item["context"].get("signals", {}).get(row["key"])
                if (choice.get("decided", "") <= record["generated_at"]
                        and (not choice.get("signal") or choice["signal"] == signal)):
                    data.pop(key, None)
            state.save_state(path, data)


def visible(cfg, record, actor):
    selected = {w["abbrev"] for w in cfg.get("_workstreams", cfg.get("workstreams", []))}
    for item in entries(record).values():
        proof = _scoped(item, selected)
        row, context = proof["row"], proof["context"]
        if (context.get("owner") != artifacts.profile(cfg) or context.get("actor") != actor
                or not selected.intersection(streams(context, row)) or item["status"] in ("closed", "replaced")):
            continue
        if row["kind"] in FOLLOW_UPS and row.get("preview"):
            # A saved request is historical. Do not repeat its target before live verification.
            row = dict(row, description="Check the current assignment before requesting an update.")
        yield dict(row, checked=row.get("last_verified") or context["date"], available=bool(row.get("preview") and _usable(item, proof)),
                   earlier=proof is not item,
                   review_scope=context["scope"], members=[w for w in streams(context, row) if w in selected],
                   observed=context.get("generated_at", ""), signal=context.get("signals", {}).get(row["key"]),
                   choice=disposition(cfg, actor, row, context.get("signals", {}).get(row["key"])))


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
