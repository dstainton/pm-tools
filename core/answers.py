"""Bounded evidence selection and attributed, extractive answers over M3."""
from core.diagnostics import InputError
import re
from datetime import date

from core import jira_time, knowledge, knowledge_sources, reasoning


# These words describe the question. They remain available when assessing gaps.
_FILLER = set("""a an and are as at about applies approved be by can changed decided did do does for
from has have how i in is it must its latest of on or our should still that the this to was were what
when which who why will with would""".split())
_WORD = re.compile(r"[^\W_]+(?:-\d+)?", re.UNICODE)
_DECIDED = {"approved", "accepted"}


def _terms(text):
    return list(dict.fromkeys(w for w in _WORD.findall(text.casefold()) if w not in _FILLER))


def _props(row):
    return row["metadata"].get("properties", {})


def _lexical(db, cfg, terms, names, scope, alternatives):
    """Score literal candidates before common relationship expansion."""
    matches = {}
    for term in terms:
        result = knowledge.retrieve(db, cfg, term, limit=25, **scope)
        if result["results"]:
            matches[term] = result
    if not matches:
        return [], False
    keys = [t for t in terms if re.fullmatch(r"[a-z][a-z0-9]*-\d+", t)]
    if any(t not in matches for t in keys + names):
        return [], False
    if not (keys or names or alternatives) and len(terms) >= 3 and len(matches) == 1:
        # A single generic word cannot establish a multi-term subject.
        return [], False
    anchors = keys or names or [min(matches, key=lambda t: len(matches[t]["results"]))]
    if alternatives:
        anchors = list(matches)
    rows = {r["reference"]: r for t in anchors for r in matches[t]["results"]}
    capped = any(matches[t]["more"] for t in anchors)
    weight = dict.fromkeys(rows, 0)
    for result in matches.values():
        for r in result["results"]:
            if r["reference"] in rows:
                weight[r["reference"]] += 1 / len(result["results"])
    # Common names attract unrelated subjects. Prefer records matching a rarer
    # qualifier, then follow their relationships even without lexical overlap.
    if len(rows) > 5 and len(matches) > 1:
        best = max(weight.values())
        rows = {k: v for k, v in rows.items() if weight[k] >= best / 2}

    if len(rows) > 5:
        formal = {k: v for k, v in rows.items() if _props(v).get("Status")}
        if formal:
            rows = {k: v for k, v in rows.items() if k in formal or v["kind"] != "page"}
    return [(weight[k], row) for k, row in rows.items()], capped


def _select(db, cfg, terms, names, scope, limit, *, alternatives=False, dense=(), semantic=False, through=None, gaps=None):
    """Share seed, metadata, traversal and final selection budgets across rankers."""
    literal, capped = _lexical(db, cfg, terms, names, scope, alternatives)
    # Literal verification applies to all modes. Only semantic candidates seed
    # the semantic arm. Hybrid uses overlap to rerank, then backs off on misses.
    supported = {r["reference"] for _, r in literal}
    seeds = [] if semantic else literal
    if semantic:
        capped = False
    rows = {r["reference"]: r for _, r in seeds}
    weight = {r["reference"]: w for w, r in seeds}
    identifiers = [t for t in terms if re.fullmatch(r"[a-z][a-z0-9]*-\d+", t)]
    hints = {}
    for score, row, window in dense:
        ref = row["reference"]
        if ref in rows:
            weight[ref] += score
            continue
        # Semantic suggestions cannot relax a supplied identifier or named anchor.
        if any(t not in _WORD.findall(row["passage"].casefold() + " " + row["title"].casefold())
               for t in identifiers + names):
            continue
        if seeds:
            continue
        rows[ref] = row
        weight[ref] = score
        if ref not in supported:
            hints[ref] = window

    def rank(r):
        props = _props(r)
        return (bool(props.get("Supersedes") or props.get("Superseded by")),
                str(props.get("Status", "")).casefold() in _DECIDED,
                bool(props.get("Status")), weight.get(r["reference"], 0),
                r["kind"] == "event", r["kind"] == "issue")

    queue = sorted(rows.values(), key=rank, reverse=True)
    # Bound relationship traversal independently from the requested view.
    # Keep direct hits available for exact verification even beyond that budget.
    capped |= len(queue) > 12
    visited = set()
    budget = 24

    def read(query=None, **options):
        nonlocal budget, capped
        if query is not None and not 1 <= len(re.findall(r"[^\W_]+", query)) <= 24:
            capped = True
            return []
        if budget <= 0:
            capped = True
            return []
        budget -= 1
        found = knowledge.retrieve(db, cfg, query, limit=25, **dict(scope, **options))
        capped |= found["more"]
        return found["results"]

    def include(row):
        ref = row["reference"]
        if ref not in rows:
            rows[ref] = row
            queue.append(row)

    while queue and len(visited) < 12:
        row = queue.pop(0)
        visited.add(row["reference"])
        meta = row["metadata"]
        if row["kind"] == "issue":
            for other in read(meta["issue_key"]):
                if other["metadata"].get("parent") == meta["issue_key"]:
                    include(other)
        if row["kind"] not in ("page", "issue", "blogpost", "file"):
            continue
        detail = read(reference=row["reference"])
        if not detail:
            return [], True, {}
        text = detail[0]["passage"][:32000]
        capped |= len(detail[0]["passage"]) > len(text)
        if scope.get("source") in (None, "jira"):
            for key in reasoning.dependencies(row, text):
                for other in read(key, source="jira"):
                    if other["metadata"].get("issue_key") == key:
                        include(other)
        if row["kind"] != "page":
            continue
        for _, target in reasoning.aliases(text, terms, search=True):
            for other in read(target):
                include(other)
        for field in ("Supersedes", "Superseded by"):
            target = str(_props(row).get(field, "")).strip()
            if target.isdigit():
                for other in read(source="confluence", page_id=target):
                    include(other)
        pid = row["source_key"]
        if pid.isdigit():
            for other in read(pid, source="confluence"):
                if _props(other).get("Supersedes") == pid:
                    include(other)
    if through:
        for ref, row in list(rows.items()):
            if row["kind"] == "event":
                stamp = row["metadata"].get("event_at")
                if not stamp or stamp[:10] > through:
                    del rows[ref]
                    hints.pop(ref, None)
                if not stamp and gaps is not None:
                    warning = "Some Jira changes have unverified dates. They cannot establish timing."
                    if warning not in gaps:
                        gaps.append(warning)
    selected = sorted(rows.values(), key=rank, reverse=True)[:limit]
    return selected, capped or bool(queue) or len(rows) > limit, hints


def _citations(rows, terms, hints):
    cites = [_citation(row, terms, i, hints.get(row["reference"])) for i, row in enumerate(rows, 1)]
    if hints:
        return cites
    # Use explicit expansions in verified, displayed passages. Never expand
    # retrieval scope or turn a private clarification into a source alias.
    definitions = {c["number"]: [target.casefold() for name, target in reasoning.aliases(c["quote"], terms)
                                 if name.isupper()]
                   for c in cites if c["kind"] == "page" and not c["truncated"]}
    expansions = {phrase for phrases in definitions.values() for phrase in phrases}
    if expansions:
        for i, (row, cite) in enumerate(zip(rows, cites)):
            if row["kind"] == "page" and not definitions.get(cite["number"]):
                cites[i] = _citation(row, terms, cite["number"], expansions=expansions)
    return cites


def _name_context(blocks, first, last, quote, location):
    """Retain nearby cautions before clipping. Citation block numbers start at one."""
    heading = next((n for n in range(first - 1, 0, -1)
                    if blocks[n-1][0].startswith("h")), None)
    for n in dict.fromkeys((first - 1, heading)):
        if n and reasoning.cautions(blocks[n-1][1]):
            quote = blocks[n-1][1] + " / " + quote
            location = f"block {n} and " + location
    if last < len(blocks) and reasoning.cautions(blocks[last][1]):
        quote += " / " + blocks[last][1]
        location += f" and {last+1}"
    return quote, location


def _citation(row, terms, number, window=None, expansions=()):
    meta = row["metadata"]
    props = _props(row)
    kind = row["kind"]
    location = "title or metadata"
    quote = row["title"] or ", ".join(meta.get("labels", []))
    if not meta["body_empty"]:
        if kind == "file":
            def score(block):
                text = " ".join(block).casefold()
                return (sum(term in text for term in terms), bool(window and block[1] in window),
                        min(360, len(block[1])))
            location, quote = max(row["structure"], key=score)
        elif row["source"] == "confluence":
            blocks = [(i, block[1]) for i, block in enumerate(row["structure"], 1)
                      if block[0] not in ("td", "th")]
            if blocks:
                def relevance(pair):
                    text = pair[1].casefold()
                    return (bool(window and text in window.casefold()),
                            any(phrase in text for phrase in expansions),
                            sum(t in text for t in terms), len(text) if window else 0)
                i, quote = max(blocks, key=relevance)
                first = i
                location = f"block {i}"
                structure = row["structure"]
                if (structure[i-1][0].startswith("h") and i < len(structure)
                        and structure[i][0] in ("p", "li", "div")):
                    quote += " / " + structure[i][1]
                    location += f" and {i+1}"
                    i += 1
                if expansions and any(phrase in quote.casefold() for phrase in expansions):
                    # Keep an adjacent exception with the rule it qualifies.
                    while i < len(structure) and structure[i][0] in ("p", "li", "div") and re.match(
                            r"\s*(?:except|unless|however|only|excluding|subject to|but|does not)\b",
                            structure[i][1], re.I):
                        quote += " / " + structure[i][1]
                        i += 1
                        location += f" and {i}"
                        if len(quote) > 360:
                            break
            else:
                location, quote = "table", row["passage"]
            if kind == "page" and len(quote) <= 360 and any(reasoning.name_links(quote)):
                if blocks:
                    quote, location = _name_context(structure, first, i, quote, location)
                if reasoning.cautions(row["title"]):
                    quote = row["title"] + " / " + quote
                    location = "title and " + location
        elif kind == "issue":
            location, quote = "summary", meta["summary"]
            description = row["passage"].partition("Description: ")[2].split("\nStatus:")[0]
            if description and any(t in description.casefold() for t in terms):
                location, quote = "summary and description", quote + " / " + description
        else:
            location, quote = kind, row["passage"]
    truncated = len(quote) > 360
    if truncated and terms and kind in ("file", "page", "issue"):
        # Keep a buried match in view without changing the source locator.
        # Prefer the densest matching window. Preserve truncation and avoid
        # inferring a decision or measurement from a clipped qualification.
        offsets = [max(0, m.start()-100) for m in _WORD.finditer(quote)
                   if m[0].casefold() in terms][:200]
        pos = max([0] + offsets, key=lambda i: sum(t in quote[i:i+350].casefold() for t in terms))
        if pos:
            quote = "..." + quote[pos:]
            location += " (excerpt)"
    item = {k: row[k] for k in ("reference", "source", "source_key", "kind", "url", "retrieved", "title")}
    item.update(number=number, quote=quote[:360], truncated=truncated, location=location,
                properties=props, status=props.get("Status") or meta.get("status"),
                **{k: meta.get(k) for k in ("revision", "created_at", "updated_at", "event_at",
                                            "body_empty", "reused_content")})
    if kind == "event":
        item["created_at"] = item["event_at"] = jira_time.normalized(item["event_at"])
        item["updated_at"] = jira_time.normalized(item["updated_at"])
    status = item["status"]
    if item["body_empty"]:
        label = "Metadata only"
    elif item["event_at"]:
        label = "Historical change on " + item["event_at"]
    elif kind == "event":
        label = "Historical change (date unverified)"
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
    edges = set()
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
        edges.add((old, new, effective))
    if edges and not gaps:
        starts = approved - {new for old, new, when in edges}
        path = []
        current = next(iter(starts)) if len(starts) == 1 else None
        while current and current not in path:
            path.append(current)
            successors = [new for old, new, when in edges if old == current]
            current = successors[0] if len(successors) == 1 else None
        dates = [_day(pages[key][1]["properties"].get("Effective date")
                      or pages[key][1]["properties"].get("Effective")) for key in path]
        if (set(path) != approved or len(edges) != len(path)-1 or
                any(a and a >= b for a, b in zip(dates, dates[1:]))):
            gaps.append("Unresolved conflict in decision history. Confirm precedence.")
        elif dates[0] and day < dates[0]:
            gaps.append("No decision in this chain had taken effect on the requested date.")
        else:
            active = path[0]
            for old, new, when in sorted(edges, key=lambda edge: edge[2]):
                if when <= day:
                    active = new
                label = "takes effect" if when > day else "took effect"
                conclusions.append(f"Replacement [{pages[new][1]['number']}] for "
                                   f"[{pages[old][1]['number']}] {label} on {when}.")
            chosen = pages[active][1]
            if dates[0] or active != path[0]:
                conclusions.append(f"Use [{chosen['number']}] for {day} within this decision chain.")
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
    if "when" in q and "due" not in q and "should" not in q and not any(c["event_at"] or c["properties"].get("Effective")
                                                     for c in citations):
        yield "The relevant date is unclear."


def ask(db, cfg, question, *, as_of=None, context=None, assist=False, retrieval="auto",
        limit=5, note=lambda message: None, activity_window=None, **scope):
    """Select an authorized retrieval path without refreshing the snapshot."""
    if retrieval == "lexical" and assist:
        raise InputError("Use --lexical without --assist to keep model requests off.")
    if retrieval not in ("auto", "lexical", "hybrid", "semantic"):
        raise InputError("Unknown retrieval mode.")
    if retrieval == "auto":
        # The classifier defaults exist even on installations without a model.
        authorized = (cfg.get("knowledge") or {}).get("allow_embeddings") is True
        retrieval = "hybrid" if authorized else "lexical"
    if not question.strip() or len(question) > 512 or len(context or "") > 512 or not 1 <= limit <= 50:
        raise InputError("Use a question and optional context of up to 512 characters each and a limit of 1 to 50.")
    dates = set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", question))
    if as_of:
        dates.add(as_of)
    if len(dates) > 1:
        raise InputError("Choose one decision date with --as-of YYYY-MM-DD.")
    day = _day(next(iter(dates))) if dates else date.today()
    if not day:
        raise InputError("Use an effective date such as 2025-04-01.")
    sources = [scope["source"]] if scope.get("source") else knowledge_sources.configured(cfg)

    if scope.get("source") == "files":
        sources = [s for s in knowledge_sources.configured(cfg) if s.startswith("files:")]

    sources = knowledge_sources.relevant(cfg, sources, scope)

    def coverage_state():
        return {source: {key: value for key, value in state.items()
                         if key in ("status", "started", "finished", "last_complete", "cause", "limitations", "reason", "decline", "held", "files", "unindexed", "indexed")}
                for source, state in knowledge.status(db, cfg, sources).items()}

    coverage = coverage_state()
    result = dict(as_of=str(day), scope={k: v for k, v in scope.items() if v},
                  outcome="insufficient", retrieval="none", fallback=False,
                  coverage=coverage, citations=[], conclusions=[], gaps=[],
                  next_action="Give a specific subject or issue key, or narrow the scope.")
    if any(v.get("decline") for v in coverage.values()):
        result["warnings"] = ["Coverage fell. Check removals and access before relying on absence."]
    if any(v.get("held") for v in coverage.values()):
        result.setdefault("warnings", []).append(
            "Live checks unresolved. Open guided Doctor for collective recovery.")
    subject = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", question)
    if not _terms(subject):
        subject = context or ""
    request = reasoning.name_question(subject)
    terms = _terms(subject)
    if request:
        terms = reasoning.name_terms(terms)
    if not terms:
        result["gaps"] = ["Which subject or issue do you mean?"]
        return result
    if len(terms) > 12:
        raise InputError("Narrow the question to at most 12 search terms.")
    note("Selecting scoped evidence and checking related records")
    names = [w.casefold() for w in _WORD.findall(subject) if w[0].isupper() and w.casefold() in terms]
    result["retrieval"] = retrieval
    dense = []
    if retrieval in ("hybrid", "semantic"):
        from core import knowledge_vectors
        note("Checking whether local AI can help find matches")
        if coverage and all(state["status"] == "complete" for state in coverage.values()):
            dense = knowledge_vectors.candidates(db, cfg, question, scope, note)
        else:
            dense = None
        if dense is None:
            warning = "Semantic ranking unavailable or incomplete. Check scope and local embeddings."
            if retrieval == "semantic":
                result["gaps"].append(warning)
                return result
            result.update(retrieval="lexical", fallback=True,
                          warnings=result.get("warnings", []) + [warning + " Using lexical retrieval."])
    selected, capped, hints = _select(db, cfg, terms, names, scope, limit, dense=dense or (),
                                      semantic=retrieval == "semantic", through=str(day) if dates else None,
                                      gaps=result["gaps"])
    suggested = False
    if (assist and not selected and not capped and not names and not context
            and not any(re.search(r"\d", term) for term in terms)
            and coverage and all(state["status"] == "complete" for state in coverage.values())):
        from core.question_terms import suggest
        note("Trying alternate terms with the configured local model")
        alternatives = suggest(cfg, question)
        if alternatives:
            terms = alternatives
            selected, capped, hints = _select(db, cfg, terms, [], scope, limit, alternatives=True,
                                               through=str(day) if dates else None, gaps=result["gaps"])
            suggested = bool(selected)
        if not suggested:
            result["gaps"].append("Local assistance unavailable or no usable alternative matches.")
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
    from core import health
    if any(s.startswith("files:") and (v.get("limitations") or health.limitation(v))
           for s, v in coverage.items()):
        gaps.append("Some files were skipped or unavailable. Check pm knowledge status.")
    if any(v.get("decline") for v in coverage.values()):
        gaps.append("Fewer records are available than expected.")
    if any(v.get("held") for v in coverage.values()):
        gaps.append("Older indexed records withheld after live checks. Open guided Doctor.")
    if not coverage or any(state["status"] != "complete" for state in coverage.values()):
        gaps.append("Coverage incomplete. Unverified sources withheld.")
        result["next_action"] = "Check pm knowledge status and run pm knowledge sync."
    if activity_window:
        from core.window import contains

        def matches_period(row):
            meta = row["metadata"]
            fields = ("event_at",) if row["kind"] == "event" else ("updated_at", "created_at")
            return any(contains(activity_window, meta.get(field)) for field in fields)

        eligible = [row for row in rows if matches_period(row)]
        if len(eligible) != len(rows):
            gaps.append("Only matches with verified activity in this period are shown.")
        rows = eligible
    events = [r for r in rows if r["kind"] == "event"]
    if events:
        if any(not r["metadata"].get("event_at") for r in events):
            gaps.append("Some Jira changes have unverified dates. They cannot establish timing.")
        ordered = iter(sorted((r for r in rows if r["kind"] == "event"),
                              key=lambda r: (r["metadata"].get("event_at") or "~", r["reference"])))
        rows = [next(ordered) if r["kind"] == "event" else r for r in rows]
    if not rows:
        gaps.append("Insufficient matching evidence in the available scope.")
        return result
    cites = _citations(rows, terms, hints)
    result["citations"] = cites
    # Folder cautions affect overall completeness, independently of facts
    # supported solely by verified Jira and Confluence records.
    verified = bool(coverage) and all(v["status"] == "complete" and not v.get("held")
                                      for s, v in coverage.items()
                                      if not s.startswith("files:"))
    file_warning = any(s.startswith("files:") and (v.get("limitations") or v["status"] != "complete")
                       for s, v in coverage.items())
    if any(c["kind"] == "file" for c in cites):
        file_warning = True
        gaps.append("File extracts are leads. Confirm authority, effective dates and competing copies at source.")
        result["next_action"] = "Inspect the location with pm knowledge show REFERENCE. Check the original."
    if hints:
        gaps.append("Semantic leads only. Verify relevance against the cited passages.")
        if capped:
            gaps.append("Selection limit reached.")
        result["next_action"] = "Confirm the intended subject or ask with a term from the source."
        return result
    if suggested:
        gaps.append("Possible leads from alternate terms. Their relevance is unconfirmed.")
        result["next_action"] = "Check the cited wording and ask again with a confirmed term."
        if capped:
            gaps.append("Selection limit reached.")
        return result
    if not any(any(term in (c["quote"] + " " + c["title"]).casefold() for term in terms)
               for c in cites):
        gaps.append("Only indirect matches. A label or related record cannot establish identity.")
        return result
    if all(c["body_empty"] for c in cites):
        gaps.append("No extractable body. Check the original document.")
        return result
    clipped = capped or any(c["truncated"] for c in cites)
    if clipped:
        gaps.append("Selection or passage limit reached. Narrow the subject or inspect more evidence.")
    conclusions, issues = _decisions(rows, cites, day)
    findings, limits, clarify = reasoning.assess(question, terms, rows, cites)
    history = any(c["properties"].get("Supersedes") or c["properties"].get("Superseded by")
                  for c in cites)
    if history:
        # Do not combine measures or infer gates across historical policies.
        findings = []
    if any((_day(c["properties"].get("Effective") or c["properties"].get("Effective date"))
            or day) > day for c in cites) and (request or not conclusions):
        issues.append("A future effective date cannot establish current applicability.")
    if request:
        # Qualify the actual predicate before the generic topical gap check.
        # A second mention can never turn a search hit into a relationship.
        gaps.extend(issues)
        if clarify:
            gaps.extend(limits)
        if history:
            gaps.append("Check which names applied on the requested date. The records show a replacement.")
        if verified and not (clipped or history or issues or clarify):
            result["conclusions"] = reasoning.relationship(request, cites)
        if result["conclusions"]:
            result.update(outcome="partial" if gaps else "answer", basis="comparison",
                          next_action="Check the cited original for the current name and scope.")
        else:
            detail = {"expansion": "that abbreviation and its meaning",
                      "usage": "identical scope or interchangeable use today",
                      "comparison": "that these names refer to the same thing"}.get(
                          request[0], "that name change in the requested direction")
            gaps.append(f"The reviewed records do not establish {detail}.")
            result["next_action"] = "Check an approved glossary or confirm the names with the owner."
        return result
    if verified and not clipped and not issues and not clarify:
        result["conclusions"] = conclusions + findings
        if file_warning and result["conclusions"]:
            result.setdefault("warnings", []).append(
                "Comparisons cover the cited Jira and Confluence records only. Check competing files separately.")
    gaps.extend(limits)
    gaps.extend(issues)
    if any(c["kind"] == "comment" for c in cites) and result["conclusions"]:
        result["conclusions"].append("Comments are context. Confirm any disagreement with the decision owner.")
    gaps.extend(_gaps(question, [c for c in cites if c["kind"] != "file"]))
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
    if not clarify and not any("conflict" in g for g in issues):
        result["outcome"] = "partial" if gaps else "answer"
    if "changed" in question.casefold() and not any(
            c["event_at"] or c["properties"].get("Supersedes") for c in cites):
        gaps.append("The selected records do not establish a change history.")
        result["outcome"] = "partial"
    if result["outcome"] == "answer" and not result["conclusions"]:
        # Topic overlap is not proof of an arbitrary requested attribute.
        # Withhold completeness on missing terms. Keep the extracts inspectable.
        words = set(_WORD.findall(" ".join(c["quote"] for c in cites if not c["body_empty"]).casefold()))
        for c in cites:
            if c["status"]:
                words.add("status")
                words.update(_WORD.findall(c["status"].casefold()))
        missing = [t for t in terms if t not in words and t.rstrip("s") not in words and t + "d" not in words
                   and t not in ("against", "outcome", "threaten", "rule")
                   and not any(t == c["source_key"].casefold().split("/")[0] for c in cites)]
        uncertain = re.search(r"\b(unknown|undetermined|pending|tbd|not (?:yet )?(?:specified|available|set))\b",
                              " ".join(c["quote"] for c in cites), re.I)
        if missing or uncertain:
            result["outcome"] = "insufficient"
            gaps.append("Related evidence only. The passages do not verify all requested details.")
            if missing:
                gaps.append("Details to verify or clarify | " + ", ".join(missing))
            result["next_action"] = "Inspect pm knowledge show REFERENCE or ask with a more specific term."
    if capped and len(cites) < limit:
        gaps.append("Search or relationship checks were bounded. Inspect direct matches and linked records.")
    if capped and len(cites) == limit and limit < 50:
        result["next_action"] = f"Inspect more with --limit {min(50, limit+5)} or use pm knowledge show REFERENCE."
    if result["outcome"] == "answer":
        result["basis"] = "comparison" if result["conclusions"] else "extracts"
        result["next_action"] = "Verify the cited record with pm knowledge show REFERENCE."
    return result
