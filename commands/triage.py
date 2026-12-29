"""`pm triage` — the queue of things waiting on a decision from you.

Deterministic. No model. Grouped by product, each line with the action
that clears it. `--apply N` uses the same write path as `pm do`.
"""

import datetime as dt
import os
import re
import sys

from commands import today as today_cmd
from core import (
    comments as comment_core, conventions, paths, products as product_core, render as render_core,
    artifacts, citations, next_steps, proposals, resources, sources, state, workstreams, writes,
)


def settings(cfg):
    block = cfg.get("triage") if isinstance(cfg.get("triage"), dict) else {}
    return {
        "unassigned_in_sprint": block.get("unassigned_in_sprint", True),
        "blocked": block.get("blocked", True),
        "mentions_me_within_days": int(block.get("mentions_me_within_days", 3)
                                       or 0),
        "new_bugs_within_days": int(block.get("new_bugs_within_days", 1) or 0),
        "in_sprint_untouched_days": int(block.get("in_sprint_untouched_days", 3)
                                        or 0),
        "overdue": block.get("overdue", True),
        "state_file": os.path.expanduser(
            block.get("state_file") or
            os.path.join(paths.local_dir(cfg), "triage.json")),
    }


def _comment_text(comment):
    return comment_core.comment_text(comment)


def _mention_ids(comment):
    """accountIds on ADF mention nodes. Plain text has none."""
    return comment_core.mention_ids(comment)


def _name_mentioned(text, name):
    """Whole-word match, so Sam does not match sample."""
    if not name:
        return False
    return re.search(r"\b" + re.escape(name) + r"\b", text, re.IGNORECASE) is not None


def _mentioned(issue, me, within_days, jira_cfg, cfg=None):
    if not within_days or not me:
        return False
    updated = today_cmd._parse_datetime(issue.get("updated"))
    if updated:
        age = (dt.datetime.now(dt.timezone.utc) - updated).days
        if age > within_days:
            return False
    account = str(me.get("accountId") or "")
    names = [n for n in (me.get("displayName"), me.get("emailAddress")) if n]
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=within_days)
    try:
        thread = sources.fetch_comments(jira_cfg, issue["key"], cutoff=cutoff)
    except Exception:                              # noqa: BLE001
        if jira_cfg.get("_require_complete_keys"):
            sys.exit("Cannot verify the current discussion. Check Jira before acting.")
        if "_report_limits" in jira_cfg:
            jira_cfg["_report_limits"].add("discussion")
        return False
    matched = None
    for comment in thread:
        created = today_cmd._parse_datetime(comment.get("created"))
        if created and created < cutoff:
            continue
        named = account and account in _mention_ids(comment)
        text = _comment_text(comment)
        if named or any(_name_mentioned(text, name) for name in names):
            matched = comment
    if matched is None:
        return False
    excerpt = comment_core.settings(cfg or {})["excerpt_chars"]
    issue["mention_comment"] = comment_core.format_line(matched, excerpt)
    return True


def _is_blocked_by(link, cfg=None):
    """This issue is blocked by the other one.

    Jira's Blocks link says `blocks` outward and `is blocked by` inward.
    Matching the substring `block` treated both directions as the same problem.
    """
    relation = (link.get("relation") or "").strip().lower()
    if relation in conventions.names(cfg, "blocked_by_links"):
        return True
    return (link.get("direction") == "inward"
            and relation in conventions.names(cfg, "blocks_links"))


def _blocked_by_link(issue, jira_cfg, cfg=None):
    try:
        links = sources.fetch_issue_links(jira_cfg, issue["key"])
    except Exception:                              # noqa: BLE001
        if jira_cfg.get("_require_complete_keys"):
            sys.exit("Cannot verify current dependencies. Check Jira before acting.")
        if "_report_limits" in jira_cfg:
            jira_cfg["_report_limits"].add("dependencies")
        return None
    for link in links:
        if _is_blocked_by(link, cfg):
            return link
    return None


def _is_new_bug(issue, within_days, cfg=None):
    if not within_days:
        return False
    if (issue.get("issuetype") or "").lower() not in conventions.names(cfg, "bug_types"):
        return False
    created = today_cmd._parse_datetime(issue.get("created") or issue.get("updated"))
    if not created:
        return False
    return (dt.datetime.now(dt.timezone.utc) - created).days <= within_days


def classify(issue, opts, me, jira_cfg, cfg=None):
    """Highest-priority triage kind, or None."""
    if today_cmd._is_done(issue):
        return None
    if workstreams.is_epic(cfg, issue):
        return None
    if opts["overdue"] and today_cmd._is_overdue(issue):
        return "overdue"
    if opts["blocked"] and (today_cmd._is_blocked(issue, cfg)
                            or _blocked_by_link(issue, jira_cfg, cfg)):
        return "blocked"
    if opts["unassigned_in_sprint"] and today_cmd._is_unassigned(issue):
        return "unassigned"
    if _mentioned(issue, me, opts["mentions_me_within_days"], jira_cfg, cfg):
        return "mention"
    if _is_new_bug(issue, opts["new_bugs_within_days"], cfg):
        return "new-bug"
    if opts["in_sprint_untouched_days"] and today_cmd.classify_need(
            issue, opts["in_sprint_untouched_days"], cfg=cfg) == "untouched":
        return "untouched"
    return None


KIND_RANK = {"overdue": 0, "blocked": 1, "mention": 2, "unassigned": 3,
             "new-bug": 4, "untouched": 5}


def describe(kind, issue):
    if kind == "mention":
        quoted = issue.get("mention_comment")
        if quoted:
            return f"reply to the comment that named you — {quoted}"
        return "reply to the comment that named you"
    if kind == "new-bug":
        return "triage this bug (assign it or set a due date)"
    return today_cmd.describe_action(kind, issue)


def preview_for(kind, issue):
    if kind == "mention":
        return writes.action_comment(
            issue["key"], "Thanks — I'll take a look.",
            kind="mention-reply", summary=issue.get("summary"))
    if kind == "new-bug":
        return today_cmd.preview_payload("unassigned", issue)
    return today_cmd.preview_payload(kind, issue)


def gather(cfg):
    from core import progress
    opts = settings(cfg)
    progress.start("Checking Jira identity for triage")
    try:
        me = sources.fetch_myself(cfg["jira"])
    except Exception:                              # noqa: BLE001
        me = {}
    finally:
        progress.finish()
    from core import actions as history
    if not isinstance(me, dict):
        me = {}
    cfg["_actor"] = history.account(me.get("accountId"))
    if cfg["jira"].get("_require_complete_keys") and not cfg["_actor"]:
        sys.exit("Current Jira identity unavailable. Verify sign-in and list triage again.")
    cfg["_seen"] = {}
    cfg["_cleared"] = {}
    cfg["_signals"] = {}
    cfg["_memberships"] = {}
    streams = cfg.get("_workstreams") or []
    observations = []
    items = []
    seen = 0
    for product, group in product_core.group_workstreams(cfg, streams):
        for ws in group:
            seen += 1
            progress.start(progress.numbered(
                seen, len(streams),
                f"{ws.get('name')} ({ws.get('abbrev')})"))
            jql = workstreams.scope_jql(cfg, ws, "lint")
            if not jql and "_report_limits" in cfg["jira"]:
                cfg["jira"]["_report_limits"].add("scope")
            issues = (sources.fetch_jira_detailed(cfg["jira"], jql)
                      if jql else [])
            for issue in issues:
                tagged = today_cmd._tag_issue(issue, ws, product)
                cfg["_memberships"].setdefault(issue["key"], []).append(ws["abbrev"])
                if issue["key"] == cfg.get("_verify_key"):
                    original = cfg["_original_stream"]
                    tagged = today_cmd._tag_issue(issue, original, product_core.resolve_product(cfg, original.get("product")))
                tagged["_actor"] = cfg["_actor"]
                observations.append(tagged)
                if issue["key"] == cfg.get("_request_key"):
                    history.check_request(cfg["_request"], tagged)
                kind = classify(tagged, opts, me, cfg["jira"], cfg=cfg)
                if (tagged.get("_daily_fields") and tagged.get("updated") and tagged.get("_record_id")
                        and not tagged.get("restricted")):
                    cfg["_seen"][tagged["key"]] = kind or "clear"
                    cfg["_cleared"][tagged["key"]] = today_cmd.cleared_conditions(tagged, cfg)
                if not kind:
                    continue
                cfg["_signals"][issue["key"]] = history.condition(tagged, kind)
                items.append((KIND_RANK[kind], tagged, kind))
    progress.finish()
    for key in history.reconcile_assignments(observations):
        for field in ("_seen", "_signals", "_cleared"):
            cfg[field].pop(key, None)
    items.sort(key=lambda row: (row[0], row[1].get("key") or ""))
    actions = []
    seen = set()
    for _, issue, kind in items:
        if issue["key"] in seen:
            continue
        seen.add(issue["key"])
        n = len(actions) + 1
        actions.append({
            "n": n,
            "key": issue["key"],
            "source": history.source(issue, kind, triage=True, triage_account=me.get("accountId")),
            "revision": artifacts.digest([issue.get("_record_id"), issue.get("updated")]),
            "verified": bool(issue.get("_record_id") and issue.get("updated") and me.get("accountId")
                             and (kind not in history.FOLLOW_UPS or issue.get("_assignment"))
                             and issue.get("_daily_fields") and not issue.get("restricted")),
            "summary": issue.get("summary") or "",
            "kind": kind,
            "product": issue.get("product"),
            "workstream": issue.get("workstream"),
            "url": issue.get("url"),
            "tags": today_cmd.need_tags(
                issue, kind,
                cfg=cfg),
            "description": describe(kind, issue),
            "preview": preview_for(kind, issue),
        })
    return actions, opts


def render(actions, links=False, cfg=None, args=None):
    lines = [
        "Review before sending. Saved numbers identify actions across reviews.",
        f"TRIAGE ({len(actions)})",
        "",
    ]
    if not actions:
        lines.append("No actions found in the retrieved records.")
        return "\n".join(lines)
    current = None
    for action in actions:
        loc = f"{action.get('product') or '-'}/{action.get('workstream') or '-'}"
        if loc != current:
            current = loc
            lines.append(loc)
        lines.append(
            f"  {action['n']:<2} "
            f"{render_core.issue_cell(action['key'], action.get('url'), 8, links)} "
            f"{action['summary']}")
        if action.get("url") and not links:
            lines.append("     " + action["url"])
        lines.append(f"     {action['tags']}")
        lines.append(f"     {action['description']}")
        op = next_steps.scoped(args, f"triage --apply {action['n']}")
        command = next_steps.command(cfg or {}, op)
        if not action.get("preview"):
            lines.append("     Review only. No Jira change.")
        elif not action.get("verified", True) or (cfg or {}).get("_review_only"):
            lines.append("     Unverified target. Check access before acting.")
        elif (not (cfg or {}).get("_journey") and (cfg or {}).get("learn_commands", True)
              and command and os.path.isabs(settings(cfg or {})["state_file"])):
            from core import terminal
            lines.extend(["     Review this change before sending", "       " +
                          terminal.emphasis(command, terminal.capabilities(args), command=True)])
    if (cfg and not cfg.get("_journey") and not cfg.get("_review_only") and cfg.get("learn_commands", True)
            and any(a.get("verified") and a.get("preview") for a in actions)
            and (not os.path.isabs(settings(cfg)["state_file"]) or not next_steps.command(cfg, "triage"))):
        lines.append("Return to this folder, profile, and scope. Help with triage changes\n  pm help triage")
    from core import terminal
    return "\n".join(terminal.display(line, render_core.terminal_width()) for line in lines)


def _verified(cfg, saved, n):
    if (not saved.get("complete", True) or saved.get("date") != dt.date.today().isoformat()
            or (not cfg.get("_verify_key") and saved.get("binding") != proposals.identity(cfg))):
        sys.exit("Stale triage list or different profile or scope. Review triage again.")
    matches = [row for row in saved["actions"] if row["n"] == n]
    if len(matches) != 1 or matches[0].get("attempted"):
        sys.exit("Unknown, replaced, or already attempted action. Review triage and the audit log.")
    expected = matches[0]
    if not expected.get("verified"):
        sys.exit("Triage identity or revision unavailable. Verify Jira access before acting.")
    if not citations.is_issue_key(expected["key"]):
        sys.exit("Cannot verify this Jira key.")
    live = proposals.fresh(cfg)
    live.update(_request_key=expected["key"], _request=expected)
    actions, _ = gather(live)
    proposals.check(live)
    if live.get("_verify_key") and set(live["_memberships"].get(expected["key"], [])) != live["_action_members"]:
        sys.exit("Issue missing or membership changed. Review the selected scope again.")
    if saved.get("actor") and live.get("_actor") != saved["actor"]:
        sys.exit("Jira account changed. Review triage again.")
    rows = [row for row in actions if row["key"] == expected["key"]]
    if not expected.get("preview"):
        sys.exit("Review only. No Jira change prepared.")
    if "owner" not in saved and len(rows) == 1:
        # A pre-continuity proposal had no separate revision or field marker.
        legacy = dict(rows[0], n=n)
        legacy.pop("revision", None)
        if legacy == expected:
            return dict(rows[0], n=n)
    if len(rows) != 1 or dict(rows[0], n=n) != expected:
        sys.exit("This item changed, was replaced, is missing, or has ambiguous membership. Review triage again.")
    return expected


def run(cfg, args):
    from core import actions as history
    cfg = dict(cfg, jira=dict(cfg["jira"], _report_limits=set(), _proposal_fields=True, _readiness=True))
    if not getattr(args, "cached", False):
        cfg["jira"].pop("_fetch_cache", None)
    path = settings(cfg)["state_file"]
    n = getattr(args, "apply", None)
    if n is None:
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        actions, _ = gather(cfg)
        if cfg["jira"]["_report_limits"]:
            print("Incomplete triage. Verify access and limits before acting.")
        previous = state.load_checkpoint(path)
        record = dict(date=dt.date.today().isoformat(), generated_at=started,
                      owner=artifacts.profile(cfg), actor=cfg.get("_actor"),
                      scope=[w["abbrev"] for w in cfg["_workstreams"]],
                      complete=bool(not getattr(args, "cached", False) and cfg.get("_actor") and not cfg["jira"]["_report_limits"]),
                      memberships=cfg["_memberships"], signals=cfg["_signals"], cleared=cfg["_cleared"],
                      binding=proposals.identity(cfg), actions=actions)
        if ("owner" not in previous and previous.get("binding") == record["binding"]
                and record["actor"] and record["complete"]):
            # Only attach legacy proposals that match this account, scope and
            # original evidence exactly. Keep all other numbers unavailable.
            live = {a["key"]: a for a in actions if a["verified"]}
            matched, other = [], {}
            for old in previous.get("actions", []):
                now = live.get(old["key"])
                if now and not old.get("attempted") and now["source"] == old["source"] and now["kind"] == old["kind"]:
                    matched.append(old)
                else:
                    other[str(old["n"])] = dict(row=old, status="unverified", context={})
            previous_for_match = dict(previous, actions=matched, retained=other, owner=record["owner"],
                                      actor=record["actor"])
        else:
            previous_for_match = previous
        changes = history.reconcile(previous_for_match, record, cfg.get("_seen", {}),
                                    lambda rows: today_cmd._reserve_numbers(path, rows))
        for key, change in changes.items():
            if change != "Rechecked":
                from core import locations
                print(locations.link(key, render_core.browse_url(cfg, key), getattr(args, 'plain', False)), change)
        actions = [a for a in actions if history.disposition(cfg, record["actor"], a, record["signals"].get(a["key"])) == "outstanding"]
        cfg["_review_only"] = not record["complete"]
        if not getattr(args, "journey", False) or not actions or not cfg["_actor"]:
            print(render(actions, links=render_core.terminal_links()
                         and not render_core.plain_requested(args), cfg=cfg, args=args), flush=True)
        today_cmd.save_actions(path, record, expected=previous)
        history.settle(cfg, record, cfg["_seen"], today_cmd.settings(cfg)["state_file"])
        from core import locations
        print("\nActions saved to " + locations.file(path, getattr(args, "plain", False)))
        return [dict(a, route="triage", choice="outstanding") for a in actions] if cfg["_actor"] else []
    revision = resources.revision(path)
    if getattr(args, "selection", None):
        resources.check(path, args.selection)
    explicit = getattr(args, "workstream", None) or getattr(args, "product", None)
    selected = {w["abbrev"] for w in cfg["_workstreams"]} if explicit else None
    saved = history.select(state.load_checkpoint(path), n, selected)
    original = next((row for row in saved["actions"] if row["n"] == n), None)
    if original and saved.get("owner") and (getattr(args, "product", None) or getattr(args, "workstream", None)):
        cfg = history.compatible(cfg, saved, original)
        cfg["_verify_key"] = original["key"]
    item = _verified(cfg, saved, n)
    actor = saved.get("actor") or today_cmd.daily_actor(cfg)
    history.reserve(cfg, actor, item)
    from core import locations
    print("Jira account", cfg["jira"].get("email"), "|", locations.link(item["key"], item.get("url")))
    if item["kind"] in ("unassigned", "new-bug", "overdue"):
        print("Current values | " + item["tags"])
    preview = dict(item["preview"])
    for field in ("key", "summary", "kind"):
        preview.setdefault(field, item[field])

    def reserve(approved):
        with resources.guard(path, "triage actions"):
            resources.check(path, revision)
            _verified(cfg, saved, n)
            if writes._fill_current_user(cfg, preview) != approved:
                sys.exit("Jira identity changed. Review triage again.")
            history.reserve(cfg, actor, item, commit=True)
            # Keep older readers aware of an attempt, even after a rollback.
            current = state.load_checkpoint(path)
            for action in current["actions"]:
                if action["n"] == n:
                    action["attempted"] = True
            if "generation" in current:
                current["generation"] = history.generation(current)
            state.save_state(path, current)

    return writes.apply_action(cfg, args, preview, before_send=reserve,
                               confirmed=lambda: history.reserve(cfg, actor, item, confirmed=True))
