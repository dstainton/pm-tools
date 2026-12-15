"""Bounded evidence selection and attributed, extractive answers over M3."""
import re
from datetime import date

from core import knowledge, knowledge_sources


# These words describe the question. They remain available when assessing gaps.
_FILLER = set("""a an and are as at about applies approved be by can changed decided did do does for
from has have how in is it its latest of on or our should still that the this to was were what
when which who why will with would""".split())
_WORD = re.compile(r"[^\W_]+(?:-\d+)?", re.UNICODE)
_DECIDED = {"approved", "accepted"}


def _terms(text):
    return list(dict.fromkeys(w for w in _WORD.findall(text.casefold()) if w not in _FILLER))


def _props(row):
    return row["metadata"].get("properties", {})


def _select(db, cfg, terms, names, scope, limit):
    """Rank common matches, then follow one hop of explicit record relationships."""
    matches = {}
    capped = False
    for term in terms:
        result = knowledge.retrieve(db, cfg, term, limit=25, **scope)
        capped |= result["more"]
        if result["results"]:
            matches[term] = result["results"]
    if not matches:
        return [], capped

    # Keep documents sharing a specific subject. Generic words such as 'policy'
    # alone can otherwise bring unrelated decisions into the answer.
    keys = [t for t in terms if re.fullmatch(r"[a-z][a-z0-9]*-\d+", t)]
    if keys and not all(t in matches for t in keys):
        return [], capped
    if names and not all(t in matches for t in names):
        return [], capped
    anchors = keys or [t for t in names if t in matches] or [min(matches, key=lambda t: len(matches[t]))]
    rows = {r["reference"]: r for t in anchors for r in matches[t]}
    weight = {ref: 0 for ref in rows}
    for group in matches.values():
        for r in group:
            if r["reference"] in rows:
                weight[r["reference"]] += 1

    def rank(r):
        props = _props(r)
        return (bool(props.get("Supersedes") or props.get("Superseded by")),
                str(props.get("Status", "")).casefold() in _DECIDED,
                bool(props.get("Status")), weight.get(r["reference"], 0),
                r["kind"] == "event", r["kind"] == "issue")

    initial = sorted(rows.values(), key=rank, reverse=True)
    for row in initial[:5]:
        meta = row["metadata"]
        if row["kind"] == "issue":
            result = knowledge.retrieve(db, cfg, meta["issue_key"], limit=15, **scope)
            capped |= result["more"]
            for other in result["results"]:
                if other["metadata"].get("parent") == meta["issue_key"]:
                    rows[other["reference"]] = other
        if row["kind"] != "page":
            continue
        wiki = dict(scope, source="confluence")
        props = _props(row)
        for field in ("Supersedes", "Superseded by"):
            target = str(props.get(field, "")).strip()
            if target.isdigit():
                for other in knowledge.retrieve(db, cfg, page_id=target, **wiki)["results"]:
                    rows[other["reference"]] = other
        # Pages can link to an earlier decision without repeating its name.
        pid = row["source_key"]
        if pid.isdigit():
            result = knowledge.retrieve(db, cfg, pid, limit=25, **wiki)
            capped |= result["more"]
            for other in result["results"]:
                if _props(other).get("Supersedes") == pid:
                    rows[other["reference"]] = other

    ranked = sorted(rows.values(), key=rank, reverse=True)
    return ranked[:limit], capped or len(ranked) > limit or len(initial) > 5


def _citation(row, terms, number):
    meta = row["metadata"]
    props = _props(row)
    kind = row["kind"]
    location = "title or metadata"
    quote = row["title"] or ", ".join(meta.get("labels", []))
    if not meta["body_empty"]:
        if row["source"] == "confluence":
            blocks = [(i, block[1]) for i, block in enumerate(row["structure"], 1)
                      if block[0] not in ("td", "th")]
            if blocks:
                i, quote = max(blocks, key=lambda pair: sum(t in pair[1].casefold() for t in terms))
                location = f"block {i}"
                structure = row["structure"]
                if (structure[i-1][0].startswith("h") and i < len(structure)
                        and structure[i][0] in ("p", "li", "div")):
                    quote += " / " + structure[i][1]
                    location += f" and {i+1}"
            else:
                location, quote = "table", row["passage"]
        elif kind == "issue":
            location, quote = "summary", meta["summary"]
            description = row["passage"].partition("Description: ")[2].split("\nStatus:")[0]
            if description and any(t in description.casefold() for t in terms):
                location, quote = "summary and description", quote + " / " + description
        else:
            location, quote = kind, row["passage"]
    item = {k: row[k] for k in ("reference", "source", "source_key", "kind", "url", "retrieved", "title")}
    item.update(number=number, quote=quote[:360], truncated=len(quote) > 360, location=location,
                properties=props, status=props.get("Status") or meta.get("status"),
                **{k: meta.get(k) for k in ("revision", "created_at", "updated_at", "event_at",
                                            "body_empty", "reused_content")})
    status = item["status"]
    if item["body_empty"]:
        label = "Metadata only"
    elif item["event_at"]:
        label = "Historical change on " + item["event_at"]
    elif kind == "comment":
        label = "Comment"
    elif kind == "issue":
        label = meta["issue_key"] + " / " + (status or "status unknown")
    else:
        label = props.get("Status") or "Document"
    details = [f"{key} {value}" for key, value in props.items() if key != "Status"]
    if item["truncated"]:
        details.append("excerpt truncated")
    suffix = " (" + ", ".join(details) + ")" if details else ""
    item["observation"] = f'[{number}] {label}: “{item["quote"]}”{suffix}'
    return item


def _day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def _decisions(rows, citations, day):
    """Compare explicit decision properties. Never infer precedence from rank."""
    pages = {row["source_key"]: (row, c) for row, c in zip(rows, citations) if row["kind"] == "page"}
    approved = {key for key, (_, c) in pages.items() if (c["status"] or "").casefold() in _DECIDED}
    gaps = []
    conclusions = []
    for key, (row, c) in pages.items():
        props = c["properties"]
        target = props.get("Supersedes")
        if not target and not props.get("Superseded by"):
            continue
        old, new = (target, key) if target else (key, props["Superseded by"])
        if old not in approved or new not in approved or old == new:
            gaps.append("Replacement authority or effective date is unconfirmed.")
            continue
        previous, before = pages[old]
        current, after = pages[new]
        old_props, new_props = before["properties"], after["properties"]
        effective = _day(new_props.get("Effective date") or new_props.get("Effective"))
        if (not effective or not old_props.get("Authority")
                or old_props.get("Authority") != new_props.get("Authority")
                or previous["scopes"] != current["scopes"] or not any(any(s) for s in current["scopes"])
                or previous["metadata"]["space"] != current["metadata"]["space"]):
            gaps.append("Confirm the replacement scope, authority and effective date.")
            continue
        previous_day = _day(old_props.get("Effective date") or old_props.get("Effective"))
        if (approved != {old, new} or (previous_day and previous_day >= effective)
                or new_props.get("Supersedes", old) != old or old_props.get("Superseded by", new) != new
                or old_props.get("Supersedes") == new):
            gaps.append("Unresolved conflict in decision history. Confirm precedence.")
            continue
        if previous_day and day < previous_day:
            gaps.append("Neither decision had taken effect on the requested date.")
            continue
        label = "takes effect" if effective > day else "took effect"
        conclusions.append(f"Replacement [{after['number']}] for [{before['number']}] {label} on {effective}.")
    if len(approved) == 1 and not gaps:
        decided = pages[next(iter(approved))][1]
        proposed = [c for _, c in pages.values() if (c["status"] or "").casefold() == "proposed"]
        for proposal in proposed:
            conclusions.append(f"Proposal [{proposal['number']}] alone cannot replace "
                               f"the recorded decision [{decided['number']}].")
    if len(approved) > 1 and not conclusions and not gaps:
        gaps.append("Possible conflict between approved records. Confirm which applies.")
    return list(dict.fromkeys(conclusions)), list(dict.fromkeys(gaps))


def _gaps(question, citations):
    text = " ".join(c["quote"] for c in citations if not c["body_empty"]).casefold()
    q = set(_WORD.findall(question.casefold()))
    for words, support, missing in (
        ({"why", "rationale"}, r"\b(because|reason|rationale|due to)\b", "rationale"),
        ({"who", "owner"}, r"\b(owned by|owner|assigned to)\b", "owner"),
        ({"due", "deadline"}, r"\b(due|deadline)\b.{0,20}\d", "due date"),
        ({"measured", "measure"}, r"\b(measured|observed|achieved)\b.{0,30}\d", "measurement"),
    ):
        if q & words and not re.search(support, text):
            yield f"The selected passages do not establish the {missing}."
    if "when" in q and "due" not in q and not any(c["event_at"] or c["properties"].get("Effective")
                                                     for c in citations):
        yield "The relevant date is unclear."


def ask(db, cfg, question, *, as_of=None, context=None, limit=5, note=lambda message: None, **scope):
    """No implicit sync, inference, cache or saved conversation."""
    if not question.strip() or len(question) > 512 or len(context or "") > 512 or not 1 <= limit <= 50:
        raise ValueError("Use a question and optional context of up to 512 characters each and a limit of 1 to 50.")
    dates = set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question))
    if as_of:
        dates.add(as_of)
    if len(dates) > 1:
        raise ValueError("Choose one decision date with --as-of YYYY-MM-DD.")
    day = _day(next(iter(dates))) if dates else date.today()
    if not day:
        raise ValueError("Use an effective date such as 2025-04-01.")
    sources = [scope["source"]] if scope.get("source") else knowledge_sources.configured(cfg)

    def coverage_state():
        return {source: {key: value for key, value in state.items()
                         if key in ("status", "started", "finished", "limitations", "reason")}
                for source, state in knowledge.status(db, cfg, sources).items()}

    coverage = coverage_state()
    result = dict(as_of=str(day), scope={k: v for k, v in scope.items() if v},
                  outcome="insufficient", coverage=coverage, citations=[], conclusions=[], gaps=[],
                  next_action="Give a specific subject or issue key, or narrow the scope.")
    subject = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", question)
    if not _terms(subject):
        subject = context or ""
    terms = _terms(subject)
    if not terms:
        result["gaps"] = ["Which subject or issue do you mean?"]
        return result
    if len(terms) > 12:
        raise ValueError("Narrow the question to at most 12 search terms.")
    note("Selecting scoped evidence and checking related records")
    names = [w.casefold() for w in _WORD.findall(subject) if w[0].isupper() and w.casefold() in terms]
    selected, capped = _select(db, cfg, terms, names, scope, limit)
    note(f"Checking {len(selected)} exact references")
    rows = []
    for row in selected:
        checked = knowledge.retrieve(db, cfg, reference=row["reference"], **scope)["results"]
        if not checked:
            break
        rows.append(checked[0])
    latest = coverage_state()
    if latest != coverage or len(rows) != len(selected):
        result.update(coverage=latest, gaps=["Evidence or access changed. Run the question again."])
        return result
    gaps = result["gaps"]
    if not coverage or any(state["status"] != "complete" for state in coverage.values()):
        gaps.append("Coverage incomplete. Unverified sources withheld.")
        result["next_action"] = "Check pm knowledge status and run pm knowledge sync."
    if not rows:
        gaps.append("Insufficient matching evidence in the available scope.")
        return result
    cites = [_citation(row, terms, i) for i, row in enumerate(rows, 1)]
    result["citations"] = cites
    if not any(any(term in (c["quote"] + " " + c["title"]).casefold() for term in terms)
               for c in cites):
        gaps.append("Only indirect matches. A label or related record cannot establish identity.")
        return result
    if all(c["body_empty"] for c in cites):
        gaps.append("No extractable body. Check the original document.")
        return result
    if capped or any(c["truncated"] for c in cites):
        gaps.append("Selection or passage limit reached. Narrow the subject or inspect more evidence.")
    conclusions, issues = _decisions(rows, cites, day)
    if not gaps and not issues:
        result["conclusions"] = conclusions
    gaps.extend(issues)
    if any(c["kind"] == "comment" for c in cites) and result["conclusions"]:
        result["conclusions"].append("Comments are context. Confirm any disagreement with the decision owner.")
    gaps.extend(_gaps(question, cites))
    if context:
        decisions = [c for c in cites if (c["properties"].get("Status") or "").casefold() in _DECIDED]
        if decisions:
            gaps.append("Check your correction against " + ", ".join(
                f"[{c['number']}] ({c['status']})" for c in decisions) + ". It cannot override these decisions.")
        else:
            gaps.append("User context is unverified. Check it against the cited records.")
    if re.search(r"\b(not|never|except|without)\b", question, re.I):
        gaps.append("Check the stated exception or negation against the quoted wording.")
    if ("decided" in question.casefold() or "approved" in question.casefold()) and not any(
            c["properties"].get("Status") for c in cites):
        gaps.append("Decision status is unknown. Confirm with the decision owner.")
    if not any("conflict" in g for g in issues):
        result["outcome"] = "partial" if gaps else "answer"
    if "changed" in question.casefold() and not any(
            c["event_at"] or c["properties"].get("Supersedes") for c in cites):
        gaps.append("The selected records do not establish a change history.")
        result["outcome"] = "partial"
    if result["outcome"] == "answer":
        result["next_action"] = "Verify the cited record with pm knowledge show REFERENCE."
    return result
