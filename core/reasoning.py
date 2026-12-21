"""Interpret explicit relationships and comparable measurements in verified extracts."""
import re
from decimal import Decimal
from typing import NamedTuple

from core import discovery_term_relationships

_REQUIRE = re.compile(r"\b(?:requires|depends on|is blocked by) ([A-Z][A-Z0-9_]*-\d+)\b")
_ACRONYM = re.compile(r"\b((?:[A-Z][a-z]+ ){1,6}[A-Z][a-z]+) \(([A-Z][A-Z0-9]{1,12})\)")
_ALIAS = re.compile(r"^([\w -]{2,70}) is also called ([\w -]{2,70})[.]?$", re.I)


class NameLink(NamedTuple):
    kind: str
    first: str
    second: str


def name_links(text):
    """Keep the source direction. Normalize a former name to old -> new."""
    for line in text.splitlines():
        for match in _ACRONYM.finditer(line):
            yield NameLink("expansion", match[2], match[1])
        match = _ALIAS.fullmatch(line)
        if match:
            yield NameLink("alias", match[1], match[2])
        for kind, a, b in discovery_term_relationships._matches(line):
            if kind == "renamed_to":
                yield NameLink("rename", a, b)
            elif kind == "historical_name":
                yield NameLink("history", b, a)


def aliases(text, terms):
    """Search may follow either direction. Only name_links can establish a fact."""
    for _, first, second in name_links(text):
        for name, target in ((first, second), (second, first)):
            if (set(name.casefold().split()) - {"a", "an", "the"}).issubset(terms):
                yield name, target


# Interpret the predicate separately from the names. These are grammatical
# roles, not synonym rules for the entities found in the index.
_CHANGE = set("renamed rename became become becomes".split())
_PAST = set("old original previous previously former formerly earlier before prior".split())
_SHORT = set("abbreviation abbreviated acronym stands stand short shorthand".split())
_COMPARE = set("""same identical equivalent equivalents equivalence synonym synonyms
    interchangeable interchangeably alias aliases related different""".split())
_GRAMMAR = _CHANGE | _PAST | _SHORT | _COMPARE | set("""a an the as is are was were
    can could do does did has been and or of for to i we use used it thing things
    product products service project system team organization another other name names
    new now also called known by refer referring mean means meaning still these two
    one really just both what which whether from today currently""".split())


def name_terms(terms):
    """Retrieval uses content words. Qualification still checks the full question."""
    return [term for term in terms if term not in _GRAMMAR] or terms


def name_question(question):
    words = re.findall(r"\w+", question.casefold())
    keys = set(words)
    naming = keys & {"name", "names", "called", "known"}
    if keys & (_SHORT - {"short", "stand", "stands"}) or keys & _SHORT and "for" in keys:
        kind = "expansion"
    elif keys & _CHANGE:
        kind = "rename"
    elif "formerly" in keys or naming and keys & _PAST:
        kind = "history"
    elif naming and keys & {"now", "new"}:
        kind = "new"
    elif keys & {"interchangeable", "interchangeably", "identical"} or "scope" in keys and "same" in keys:
        kind = "usage"
    elif keys & _COMPARE or "=" in question or naming and keys & {"another", "other", "also", "as", "for"}:
        kind = "comparison"
    else:
        return None
    return kind, words


def _matches_question(request, link):
    kind, words = request
    if kind == "usage":
        # A name link alone cannot establish identical scope or current usage.
        return False
    if kind == "expansion" and link.kind != "expansion":
        return False
    if kind in ("rename", "history", "new") and link.kind not in ("rename", "history"):
        return False

    # Match whole names, including multi-word expansions. Any extra subject,
    # negation or qualification outside this grammar requires clarification.
    remaining = words[:]
    for name, slot in sorted(((link.first, 1), (link.second, 2)), key=lambda pair: -len(pair[0])):
        parts = re.findall(r"\w+", name.casefold())
        for i in range(len(remaining)):
            if remaining[i:i+len(parts)] == parts:
                remaining[i:i+len(parts)] = [slot]
                break
    if any(isinstance(w, str) and w not in _GRAMMAR for w in remaining):
        return False
    slots = [w for w in remaining if isinstance(w, int)]
    if len(slots) == 1 and set(words) & {"what", "which"}:
        # A question asks for the missing endpoint. A proposed pair instead
        # has to match both endpoints in the requested order.
        if kind == "expansion":
            return slots == ([1] if set(words) & {"stand", "stands", "short"} else [2])
        if kind == "history":
            return slots == [2]
        if kind in ("rename", "new"):
            change = next((i for i, w in enumerate(remaining) if w in _CHANGE), None)
            missing_subject = change is not None and change < remaining.index(slots[0])
            return slots == ([2] if missing_subject or "from" in words else [1])
        return link.kind == "alias"
    if len(slots) != 2:
        return False
    if kind == "comparison":
        return True
    # "A was previously called B" and "A is the new name for B" put the
    # newer name first. An expansion always starts with the short form.
    noun = bool(set(words) & {"name", "names"})
    reverse = ((kind == "history" and not noun) or (kind == "new" and noun)
               or (kind == "expansion" and "abbreviated" in words and "as" in words)
               or (kind == "rename" and "from" in words and "to" not in words))
    return slots == ([2, 1] if reverse else [1, 2])


def relationship(request, citations):
    """Return only an unambiguous, directly attested relationship."""
    matches = {}
    for c in citations:
        if (c["kind"] != "page" or c["body_empty"] or c["truncated"]
                or (c["status"] or "").casefold() not in ("", "approved", "accepted")):
            continue
        for link in name_links(c["quote"]):
            if _matches_question(request, link):
                matches.setdefault(link, c["number"])
    if len(matches) != 1:
        return []
    link, number = next(iter(matches.items()))
    a, b = link.first, link.second
    fact = {"rename": f"{a} was renamed to {b}.",
            "history": f"{b} was formerly called {a}.",
            "alias": f"{a} is also called {b}.",
            "expansion": f"{a} stands for {b}."}[link.kind]
    return [f"{fact} Record [{number}] connects {a} to {b}.",
            "Check the date and scope in current documentation before using these names interchangeably."]


def dependencies(row, text):
    keys = [match[1] for match in _REQUIRE.finditer(text)
            if not re.search(r"\b(no|not|never|formerly|previously|if|unless)\b",
                             text[:match.start()].split(".")[-1], re.I)]
    for link in row["metadata"].get("links") or []:
        for direction in ("inward", "outward"):
            if (link.get("type") or {}).get(direction) in ("is blocked by", "depends on"):
                key = (link.get(direction + "Issue") or {}).get("key", "")
                if re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", key):
                    keys.append(key)
    return list(dict.fromkeys(keys))


def _measurements(citations):
    """Only compare explicit bounds and observations in the same units."""
    pattern = r"\b(at least|at most|measured|observed|achieved)\b[^\d.\n]{0,45}(\d+(?:\.\d+)?)\s*(%|minutes?\b)"
    for c in citations:
        if (c["body_empty"] or c["kind"] in ("comment", "event", "file")
                or c["properties"].get("Status", "").casefold() not in ("", "approved", "accepted")):
            continue
        if re.search(r"\b(not|never|no|estimated|forecast|if|expected)\b", c["quote"], re.I):
            continue
        for how, value, unit in re.findall(pattern, c["quote"].lower()):
            yield c, how, Decimal(value), unit


def assess(question, terms, rows, cites):
    """Combine only facts visible in the final, access-checked selection."""
    conclusions, gaps = [], []
    meanings = {}
    issues = {row["metadata"]["issue_key"]: (row, c) for row, c in zip(rows, cites)
              if row["kind"] == "issue"}
    for c in cites:
        if c["body_empty"] or c["kind"] != "page":
            continue
        for name, target in aliases(c["quote"], terms):
            meanings.setdefault(name, set()).add(target)
            related = [other for other in cites if other is not c and other["kind"] != "file"
                       and target.casefold() in other["quote"].casefold()]
            if related:
                conclusions.append(f"[{c['number']}] connects {name} to {target}. "
                                   f"See [{related[0]['number']}] under that name.")
            if name.isupper():
                # A glossary match alone cannot establish an applicable value.
                passages = " ".join(item["quote"] for item in [c, *related])
                value_needed = re.search(r"\b(limit|threshold|duration|deadline)\b", target, re.I)
                if ((not related and c["quote"].strip(" .") == f"{target} ({name})")
                        or (value_needed and not re.search(r"\d", passages.replace(name, "")))
                        or re.search(r"\b(unknown|pending|tbd|undetermined|not yet set)\b", passages, re.I)):
                    gaps.append(f"The expansion of {name} alone cannot confirm the applicable rule or value.")
    if any(len(options) > 1 for options in meanings.values()):
        return [], ["Please clarify which of the cited meanings you intend."], True

    for row, c in zip(rows, cites):
        if row["kind"] != "page" or c["body_empty"]:
            continue
        if c["status"] and c["status"].casefold() not in ("accepted", "approved"):
            continue
        for key in dependencies(row, c["quote"]):
            if key not in issues:
                gaps.append("A required issue is unverified in this scope.")
                continue
            parent, gate = issues[key]
            chain = f"[{c['number']}] requires {key} [{gate['number']}]"
            for dep in dependencies(parent, ""):
                if dep not in issues:
                    gaps.append("A linked dependency is unverified in this scope.")
                    continue
                _, blocker = issues[dep]
                gate["observation"] += f" (dependency field: {dep})"
                if (blocker["status"] or "").lower() == "blocked":
                    events = [x for x in cites if x["kind"] == "event"
                              and x["source_key"].split("/")[0] == blocker["source_key"]]
                    history = f" Change recorded {events[0]['event_at']} [{events[0]['number']}]." if len(events) == 1 and events[0]["event_at"] else ""
                    conclusions.append(f"Clearance is unconfirmed. {chain}, which depends on "
                                       f"{dep} [{blocker['number']}] with status Blocked.{history}")
            if re.search(r"\brequires\b.+\band\b", c["quote"], re.I):
                gaps.append(f"The issue [{gate['number']}] alone cannot verify all conditions in [{c['number']}].")

    metrics = list(_measurements(cites))
    goals = [m for m in metrics if m[1].startswith("at ")]
    actuals = [m for m in metrics if not m[1].startswith("at ")]
    if len(goals) == 1 and len(actuals) == 1:
        goal, bound, target, unit = goals[0]
        observed, _, value, observed_unit = actuals[0]
        def label(c):
            prefix = re.split(r"\d+(?:\.\d+)?\s*(?:%|minutes?)", c["quote"].lower())[0]
            return [w for w in prefix.split() if w not in
                    ("at", "least", "most", "target", "measured", "observed", "achieved", "is")]
        common = label(goal)
        def projects(c):
            return {s[0] for s in rows[c["number"] - 1]["scopes"] if s[0]}
        if (unit == observed_unit and common == label(observed) and len(common) >= 2
                and set(common).issubset(terms) and projects(goal) & projects(observed)):
            diff = value - target
            comparison = "above" if diff > 0 else "below" if diff < 0 else "equal to"
            units = "percentage points" if unit == "%" else unit
            meets = diff >= 0 if bound == "at least" else diff <= 0
            verdict = "meets" if meets else "misses"
            conclusions.append(f"Calculated from [{observed['number']}] and [{goal['number']}], "
                               f"the observation {verdict} the stated target "
                               f"({abs(diff)} {units} {comparison} the bound).")
        else:
            gaps.append("Confirm that the measurement and target refer to the same metric and scope.")
    elif goals and re.search(r"\b(meet|hit|reach|achieve)\b", question, re.I):
        gaps.append("No unambiguous measurement against this target was found.")
    return list(dict.fromkeys(conclusions)), list(dict.fromkeys(gaps)), False
