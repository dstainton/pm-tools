"""Review failed readiness criteria and approve explicit changes from a bound worksheet."""

import datetime as dt
import re
import statistics
import sys
import uuid
from pathlib import Path

from commands import lint, ready, review
from core import (artifacts, blocked, citations, decisions, model, progress, prompts,
                  proposals, resources, sources, state, workstreams, writes)
from core.diagnostics import explain


def _median_estimate(closed_points):
    values = [p for p in closed_points if isinstance(p, (int, float)) and p > 0]
    if not values:
        return None
    return int(round(statistics.median(values)))


def _closed_points(cfg, ws):
    """Story-point estimates on closed work in this workstream."""
    jql = workstreams.scope_jql(cfg, ws, "refine_history")
    if not jql:
        return []
    issues = sources.fetch_jira_detailed(cfg["jira"], jql)
    return [i.get("story_points") for i in issues]


def _gaps(cfg, ws, store, show_all=False):
    jql = workstreams.scope_jql(cfg, ws, "ready")
    if not jql:
        cfg["jira"].get("_report_limits", set()).add(ws["abbrev"] + " scope")
        return [], []
    issues = sources.fetch_jira_detailed(cfg["jira"], jql, include_links=True)
    inherited = workstreams.uses_component_scope(cfg, ws)
    lint_cfg = cfg.get("lint", {})
    out, hidden = [], []
    for issue in issues:
        verdict = ready.agreement(cfg, issue, inherited)
        if verdict["ready"]:
            continue
        findings = lint.check_issue(issue, lint_cfg, inherited)
        if not show_all:
            visible = [f for f in findings if not decisions.is_hidden(store, f)]
            hidden.extend(f for f in findings if decisions.is_hidden(store, f))
            findings = visible
        out.append((issue, findings, verdict))
    return out, hidden


def _chunks(items, size):
    size = max(1, int(size or 8))
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _drafts(cfg, issues):
    batch = cfg.get("review", {}).get("batch_size", 8)
    titles, criteria = {}, {}
    need_titles = [i for i in issues
                   if any(f.get("rule") == "vague-title"
                          for f in i.get("_findings") or [])]
    need_ac = [i for i in issues
               if any(f.get("rule") == "missing-acceptance-criteria"
                      for f in i.get("_findings") or [])]
    title_groups = list(_chunks(need_titles, batch))
    ac_groups = list(_chunks(need_ac, batch))
    model.announce(cfg["model"], len(title_groups) + len(ac_groups), "Preparing refinement suggestions")
    for group in title_groups:
        model.tick(cfg["model"], "titles")
        data, _err = model.call_model_json(
            cfg["model"], prompts.get(cfg, "refine.titles"),
            "\n".join(f"{i['key']}: {i['summary']}" for i in group)
            + "\n\n" + prompts.get(cfg, "refine.tail"))
        for obj in data if isinstance(data, list) else []:
            if (isinstance(obj, dict) and obj.get("key") in [row["key"] for row in group]
                    and isinstance(obj.get("title"), str)):
                titles[obj["key"]] = obj["title"].strip()
    for group in ac_groups:
        model.tick(cfg["model"], "criteria")
        data, _err = model.call_model_json(
            cfg["model"], prompts.get(cfg, "refine.criteria"),
            "\n".join(f"{i['key']}: {i['summary']}" for i in group)
            + "\n\n" + prompts.get(cfg, "refine.tail"))
        for obj in data if isinstance(data, list) else []:
            if (isinstance(obj, dict) and obj.get("key") in [row["key"] for row in group]
                    and isinstance(obj.get("criteria"), str)):
                criteria[obj["key"]] = obj["criteria"].strip()
    return titles, criteria


def _worksheet_path(cfg, ws, args):
    from core import output
    return output.place(
        cfg, f"refine_{ws['abbrev']}_{dt.date.today().isoformat()}.md",
        getattr(args, "out", None))


def _latest_worksheet(cfg, ws, args):
    if getattr(args, "worksheet", None):
        return args.worksheet
    folder = Path(_worksheet_path(cfg, ws, args)).parent
    pattern = re.compile(r"refine_" + re.escape(ws["abbrev"]) + r"_\d{4}-\d{2}-\d{2}(?:-v\d+)?\.md$")
    found = [p for p in folder.iterdir() if pattern.fullmatch(p.name)]
    if len(found) > 1:
        sys.exit("Several worksheets found. Select the intended revision in Saved work or use --worksheet.")
    return str(found[0]) if found else None


def _line(text):
    return " ".join(str(text).splitlines())


def build_worksheet(cfg, ws, rows, titles, criteria, estimate):
    lines = [f"# Refine {ws['abbrev']} {dt.date.today().isoformat()}",
             "Review proposed values. Edit or delete a field before approval.",
             "Blank fields and comments are never sent. Keep the draft reference and issue headings.",
             "Return through Saved work in this profile to preview changes.", ""]
    for issue, findings, verdict in rows:
        rules = {f["rule"] for f in findings}
        key = issue["key"]
        lines.extend([f"## {key}", f"# was: {_line(issue['summary'])}"])
        if issue.get("url"):
            lines.append("# Jira: " + _line(issue["url"]))
        for reason in verdict["failed"] + verdict["advisory"]:
            lines.append(f"# {reason['criterion']}: {_line(reason['reason'])}")
        for hint in ready.context(issue, cfg):
            lines.append("# " + _line(hint))
        if blocked.is_blocked(issue, cfg):
            lines.append("# Confirmed blocker marker")
        if "vague-title" in rules:
            lines.append("# Suggested title" if titles.get(key) else "# Enter an improved title")
            lines.append("title: " + _line(titles.get(key, "")))
        if "missing-acceptance-criteria" in rules:
            lines.append("# Proposed criteria" if criteria.get(key) else "# Add observable acceptance criteria")
            lines.append("criteria: |")
            lines.extend("  " + line for line in criteria.get(key, "").splitlines())
        if "no-estimate" in rules:
            if estimate is not None:
                lines.append(f"# Past median {estimate} points. Confirm the team's own estimate.")
            lines.append("estimate:")
        lines.append("")
    return "\n".join(lines)


SECTION_RE = re.compile(r"^##\s+(\S+)\s*$")
FIELD_RE = re.compile(r"^(title|criteria|estimate):\s*(.*)$")


def parse_worksheet(text):
    """Return {key: {title, criteria, estimate}} from an edited worksheet."""
    current = None
    fields = {}
    in_criteria = False
    criteria_lines = []
    for raw in text.splitlines():
        match = SECTION_RE.match(raw)
        if match:
            if current and in_criteria:
                fields[current]["criteria"] = "\n".join(criteria_lines).strip()
            current = match.group(1)
            if current in fields:
                sys.exit("Duplicate issue heading. Check the worksheet.")
            fields[current] = {}
            seen = set()
            in_criteria = False
            criteria_lines = []
            continue
        if current is None or raw.startswith("#"):
            continue
        if in_criteria:
            if raw.startswith("  "):
                criteria_lines.append(raw[2:])
                continue
            fields[current]["criteria"] = "\n".join(criteria_lines).strip()
            in_criteria = False
        field = FIELD_RE.match(raw)
        if not field:
            continue
        name, value = field.group(1), field.group(2)
        if name in seen:
            sys.exit("Repeated field. Keep one proposal per field.")
        seen.add(name)
        if name == "criteria":
            in_criteria = True
            criteria_lines = [value.lstrip("| ").rstrip()] if value.strip() \
                and value.strip() != "|" else []
        elif name == "estimate":
            value = value.strip()
            if value:
                try:
                    fields[current]["estimate"] = float(value) if "." in value \
                        else int(value)
                except ValueError:
                    sys.exit("Invalid estimate. Use a number or leave it blank.")
        else:
            if value.strip():
                fields[current]["title"] = value.strip()
    if current and in_criteria:
        fields[current]["criteria"] = "\n".join(criteria_lines).strip()
    return {k: v for k, v in fields.items() if v}


def _apply_one(cfg, key, changes, issue):
    fields = {}
    jira = cfg["jira"]
    if changes.get("title") and changes["title"] != issue.get("summary"):
        fields["summary"] = changes["title"]
    if changes.get("criteria"):
        ac_field = jira.get("acceptance_criteria_field") or ""
        body = writes.adf_doc(changes["criteria"])
        if ac_field:
            if issue.get("acceptance_criteria") or issue.get("_original_criteria"):
                sys.exit(f"{key} already has criteria. Reconcile them directly in Jira.")
            fields[ac_field] = body
        else:
            original = issue.get("_original_description")
            if original and isinstance(original, dict):
                if original.get("type") != "doc" or not isinstance(original.get("content"), list):
                    sys.exit("Cannot preserve the existing description. Edit it in Jira.")
                fields["description"] = dict(original, content=original["content"] +
                                             writes.adf_doc("Acceptance criteria:\n" + changes["criteria"])["content"])
            elif original is None or isinstance(original, str):
                fields["description"] = writes.adf_doc(((original or "") + "\n\nAcceptance criteria:\n"
                                                         + changes["criteria"]).strip())
            else:
                sys.exit("Cannot verify the existing description.")
    if changes.get("estimate") is not None:
        sp = jira.get("story_points_field")
        if not sp or not 0 < changes["estimate"] < float("inf"):
            sys.exit("Check the estimate and configured Jira field.")
        if changes["estimate"] != issue["story_points"]:
            fields[sp] = changes["estimate"]
    if not fields:
        return None
    return writes.action_update_issue(
        key, fields, kind="refine", summary=issue.get("summary") or key,
        description="write the kept drafts")


def _fields(issue, findings):
    rules = {f["rule"] for f in findings}
    return [field for rule, field in (("vague-title", "title"), ("no-estimate", "estimate"),
                                      ("missing-acceptance-criteria", "criteria")) if rule in rules]


def _read(cfg, ws, path):
    raw = Path(path).read_text(encoding="utf-8")
    ids = re.findall(r"^# Draft ([a-f0-9]{32})$", raw, re.M)
    if len(ids) != 1:
        sys.exit("Missing or ambiguous draft reference. Prepare a fresh worksheet and compare your edits.")
    ledger = artifacts.folder(cfg) / ("proposal-" + ids[0] + ".json")
    record = state.load_checkpoint(ledger)
    if record.get("binding") != proposals.identity(dict(cfg, _workstreams=[ws])):
        sys.exit("Draft profile, scope, or configuration changed. Prepare a new draft and reconcile edits.")
    keys = [k[3:].strip() for k in raw.splitlines() if k.startswith("## ")]
    if (any(line.startswith("##") and not SECTION_RE.fullmatch(line) for line in raw.splitlines())
            or any(key not in record["rows"] for key in keys)):
        sys.exit("Unknown worksheet target. Verify the issue and restore its heading.")
    return ledger, record, parse_worksheet(raw)


def _actions(cfg, ws, record, planned):
    live = proposals.fresh(dict(cfg, _workstreams=[ws]))
    jql = workstreams.scope_jql(live, live["_workstreams"][0], "ready")
    if not jql:
        sys.exit("No verified workstream membership. Nothing sent.")
    current = {i["key"]: i for i in sources.fetch_jira_detailed(live["jira"], jql, include_links=True)}
    proposals.check(live)
    actions = []
    for key, changes in planned.items():
        original = record["rows"].get(key)
        issue = current.get(key)
        if not original or not issue or not citations.is_issue_key(key):
            sys.exit("Invalid target or missing scope membership. Check access and refresh the worksheet.")
        if key in record["attempted"]:
            sys.exit(f"{key} already attempted. Check Jira and the audit before preparing another draft.")
        if (artifacts.digest(issue) != original["source"] or not issue.get("updated") or not issue.get("_record_id")
                or issue.get("_missing")):
            sys.exit(f"{key} changed or fields unavailable. Keep your file and compare a fresh draft.")
        if set(changes) - set(original["fields"]):
            sys.exit(f"{key} contains fields outside the proposal. Review the original gaps.")
        if any(re.search(r"(?im)^\s*(?:(?:given|when|then)\s*[: ]?\s*)?(?:\.{3}|…)(?:\s|$)", str(v))
               for v in changes.values()):
            sys.exit("Replace instructional placeholders with real content or delete the field.")
        action = _apply_one(cfg, key, changes, issue)
        if action:
            actions.append(action)
    return actions


def apply_sheet(cfg, args, ws, path):
    revision = resources.revision(path)
    if getattr(args, "selection", None) and args.selection != revision:
        sys.exit("The worksheet changed. Reopen it and review this revision.")
    ledger, record, planned = _read(cfg, ws, path)
    if not planned:
        print("No proposed values. Nothing sent.")
        return
    actions = _actions(cfg, ws, record, planned)
    if not actions:
        print("No material changes. Nothing sent.")
        return
    for action in actions:
        writes.preview(action)
    if not writes.should_write(args):
        return
    with resources.guard(ledger, "worksheet"):
        if state.load_checkpoint(ledger) != record:
            sys.exit("Another session used this worksheet. Check the audit.")
        for action in actions:
            key = action["key"]
            if _actions(cfg, ws, record, {key: planned[key]}) != [action]:
                sys.exit("Proposal changed. Review again.")
            resources.check(path, revision)
            record["attempted"].append(key)
            state.save_state(ledger, record)
            try:
                result = writes.execute(cfg, action)
            except Exception as err:
                writes.log_write(cfg, action, error=err)
                sys.exit(f"{key} unconfirmed. {explain(err)} Check Jira before retrying. Earlier sends retained.")
            writes.log_write(cfg, action, result=result)
            print(f"{key} Sent.")


def run(cfg, args):
    from core import locations
    plain = getattr(args, "plain", False)
    if getattr(args, "command", "") == "review":
        print("Note: `pm review` is a deprecated alias of `pm refine`.")
        if not getattr(args, "apply", False):
            return review.run(cfg, args)
    selected = cfg["_workstreams"]
    if getattr(args, "worksheet", None) and (not args.apply or len(selected) != 1):
        sys.exit("Choose one workstream and --apply with --worksheet.")
    cfg = dict(cfg, jira=dict(cfg["jira"], _proposal_fields=True))
    if args.apply:
        found = [(ws, _latest_worksheet(cfg, ws, args)) for ws in selected]
        if not any(path for _, path in found):
            sys.exit("No refine worksheet for " + ", ".join(w["abbrev"] for w in selected) + ". Prepare one first.")
        for ws, path in found:
            if not path:
                print(f"{ws['abbrev']}: no worksheet; skipped.")
                continue
            print(f"{ws['abbrev']}: reviewing " + locations.file(path, plain))
            apply_sheet(cfg, args, ws, path)
        return

    cfg = model.optional_drafting(cfg, args)
    store = decisions.load(cfg)
    for ws in selected:
        progress.start("Checking readiness and dependencies for " + ws["abbrev"])
        limits = set()
        jira = dict(cfg["jira"], _report_limits=limits)
        jira.pop("_fetch_cache", None)
        local = dict(cfg, jira=jira)
        rows, hidden = _gaps(local, ws, store)
        if any(not citations.is_issue_key(issue.get("key") or "") for issue, _, _ in rows):
            sys.exit("Invalid Jira key in the response. Check the source before drafting.")
        if hidden:
            print(f"{len(hidden)} hidden lint findings. Blocking criteria still apply.")
        if not rows:
            print(ready.coverage(limits) or f"{ws['abbrev']}: nothing failing the ready agreement.")
            continue
        issues = [dict(issue, _findings=findings) for issue, findings, _ in rows]
        titles, criteria = {}, {}
        if not model.facts_only(cfg):
            titles, criteria = _drafts(cfg, issues)
        estimate = _median_estimate(_closed_points(local, ws))
        if limits:
            estimate = None
        token = uuid.uuid4().hex
        root = artifacts.folder(cfg)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        originals = {issue["key"]: dict(source=artifacts.digest(issue), fields=_fields(issue, findings))
                     for issue, findings, _ in rows}
        state.save_state(root / ("proposal-" + token + ".json"),
                         dict(binding=proposals.identity(dict(cfg, _workstreams=[ws])), rows=originals, attempted=[]))
        notice = ready.coverage(limits) + model.drafting_notice(cfg)
        text = f"# Draft {token}\n{notice}\n" + build_worksheet(cfg, ws, rows, titles, criteria, estimate)
        path = artifacts.save(dict(cfg, _workstreams=[ws]), args, _worksheet_path(cfg, ws, args),
                              text, "worksheet")
        print(f"{len(rows)} ticket(s) fail the ready agreement in {ws['abbrev']}.")
        if notice:
            print(notice)
        for issue, findings, verdict in rows:
            reasons = ", ".join(f["criterion"] + " (" + f["reason"] + ")" for f in verdict["failed"])
            key = locations.link(issue["key"], issue.get("url"), plain)
            print(f"  {key} {_line(issue['summary'])}: {reasons}")
            for line in ready.context(issue, cfg):
                print(line)
            if blocked.is_blocked(issue, cfg):
                print("Confirmed blocker marker.")
            if issue["key"] in titles or issue["key"] in criteria:
                print("Optional suggestion in the worksheet.")
        print("Drafts in " + locations.file(path, plain))
        print("Edit the worksheet. Choose Saved work in this profile to review it before sending.")
