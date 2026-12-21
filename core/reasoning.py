"""Interpret explicit relationships and comparable measurements in verified extracts."""
import re
from decimal import Decimal

from core import discovery_term_relationships

_REQUIRE = re.compile(r"\b(?:requires|depends on|is blocked by) ([A-Z][A-Z0-9_]*-\d+)\b")
_ACRONYM = re.compile(r"\b((?:[A-Z][a-z]+ ){1,6}[A-Z][a-z]+) \(([A-Z][A-Z0-9]{1,12})\)")
_ALIAS = re.compile(r"^([\w -]{2,70}) is also called ([\w -]{2,70})[.]?$", re.I)


def aliases(text, terms):
    """Only use names explicitly related by the source. Never persist aliases."""
    for line in text.splitlines():
        pairs = [(m[2], m[1]) for m in _ACRONYM.finditer(line)]
        match = _ALIAS.fullmatch(line)
        if match:
            pairs.append((match[1], match[2]))
        if "formerly" in line.lower() or "renamed" in line.lower() or "now called" in line.lower():
            pairs.extend((a, b) for kind, a, b in discovery_term_relationships._matches(line)
                         if kind in ("renamed_to", "historical_name"))
        for first, second in pairs:
            for name, target in ((first, second), (second, first)):
                if (set(name.casefold().split()) - {"a", "an", "the"}).issubset(terms):
                    yield name, target


# Identify the requested relationship independently of retrieval. A match must
# account for both names in full, in either order, with no extra subject.
_IDENTITY = {"same", "equivalent", "identical", "synonym", "synonyms", "alias", "aliases",
             "renamed", "formerly", "related", "different", "equivalence", "equivalents", "interchangeable", "abbreviation", "acronym"}
_LINK_WORDS = _IDENTITY | set("""a an the is are was were do does did as and or of for to
    it thing things product products service project system team organization another
    name names other new old by known called also refer referring mean means meaning stand
    stands short now still these two one really just both what whether""".split())


def relationship(question, terms, citations):
    words = re.findall(r"\w+", question.casefold())
    kinds = set(words)
    # A request for a definition has one subject and no proposed second name.
    if words[:2] in (["what", "does"], ["what", "did"]) and words[-2:] == ["stand", "for"]:
        return None
    if not (kinds & _IDENTITY or "=" in question or "name" in kinds and kinds & {"another", "other", "new", "old"}
            or "for" in kinds and kinds & {"stands", "stand", "short"}
            or kinds & {"called", "known"} and kinds & {"also", "as", "now"}
            or "names" in kinds and "for" in kinds):
        return None
    matches = {}
    for c in citations:
        if (c["kind"] != "page" or c["body_empty"] or c["truncated"]
                or (c["status"] or "").casefold() not in ("", "approved", "accepted")):
            continue
        for first, second in aliases(c["quote"], terms):
            # Each complete name must appear separately. Never turn an
            # ambiguous or additional subject into a positive comparison.
            remaining = words[:]
            for name in sorted((first, second), key=len, reverse=True):
                parts = re.findall(r"\w+", name.casefold())
                start = next((i for i in range(len(remaining))
                              if remaining[i:i+len(parts)] == parts), None)
                if start is None:
                    break
                remaining[start:start+len(parts)] = [None]
            else:
                if set(remaining) - {None} <= _LINK_WORDS:
                    matches.setdefault(c["number"], (first, second))
    return matches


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
