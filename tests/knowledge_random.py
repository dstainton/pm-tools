"""Seeded M4 stress sample. Expected outcomes come from latent values before rendering.

Each four-task group has a rule, a metric, an abbreviation and a dependency.
Sample different limits, subjects, dates, conflicts, missing proof and decoys.
Freeze the implementation before generating FINAL. Do not tune on those seeds.
"""
import random
from contextlib import contextmanager
from unittest.mock import patch

from tests.knowledge_challenges import Task
from tests import test_knowledge as fx

VARIED_PILOT = (183905, 1)
VARIED_FINAL = ((802316, 0), (376021, 1), (910732, 2))
PARAPHRASES = [
    (("How much can I claim for a hotel?", "What is my lodging allowance?"),
     "Accommodation reimbursement ceiling is {} dollars."),
    (("How quickly should we reply to complaints?", "How fast must we answer unhappy clients?"),
     "Customer grievance response deadline is {} minutes."),
    (("How many workers can we hire?", "What is our staffing cap?"),
     "Recruitment quota permits {} employees."),
    (("How much time off do staff get?", "How many holidays are employees given?"),
     "Annual paid vacation entitlement is {} hours."),
    (("What is the maximum package weight?", "How heavy can my parcel be?"),
     "Shipment mass restriction is {} grams."),
    (("How many people fit in the hall?", "How big an audience can attend?"),
     "Venue seating capacity is {} visitors."),
]

PILOT = (89173, 1)
FINAL = ((781207, 0), (918473, 1), (472391, 2))


@contextmanager
def sample(seed, level, *, varied=False):
    rng = random.Random(seed)
    f = fx.EvidenceTests()
    f.setUp()
    f.pages.clear()
    f.issues.clear()
    tasks = []
    ids = iter(rng.sample(range(2000, 9999), 1000))
    subjects = rng.sample("Dahlia Forest Wave Falcon Port Zebra Iris Apple Cloud Rose Snow Turtle "
                          "Berry Field Tango Swan Valley Brook Willow Echo Mist Amber Star Moon".split(), 12)
    count = (0, 5, 22)[level]

    def add(text, status="", since="", replaces=""):
        key = str(next(ids))
        props = {"Authority": "Council" if status else "", "Status": status,
                 "Effective": since, "Supersedes": replaces}
        table = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k,v in props.items() if v)
        body = f"<p>{text}</p>"
        if varied:
            tag = rng.choice(["p", "li", "div"])
            padding = "<p>Review milestones and open assumptions with regional teams.</p>"
            body = ("<h2>Operations</h2>" + padding * rng.choice([0, 2, 16])
                    + f"<{tag}>{text}</{tag}>" + padding * rng.randrange(3))
        f.pages[key] = fx.page(key, body + f"<table>{table}</table>", title="Guide "+key)
        return key

    def issue(summary, state, blocker=None):
        key = "APP-" + str(next(ids))
        row = fx.issue(key, summary)
        row["fields"].update(description=None, status={"name": state})
        if blocker:
            row["fields"]["issuelinks"] = [dict(type={"inward": "is blocked by"},
                                                inwardIssue={"key": blocker})]
        f.issues.append(row)
        return key

    for i, subject in enumerate(subjects):
        unit = rng.choice(["mobile", "kiosk", "partner"])
        label = subject + " " + unit
        for _ in range(count):
            other = rng.choice(["billing", "retail", "legacy", "support"])
            if varied and rng.random() < 0.5:
                add(f"{subject} {other} " + rng.choice([
                    "release requires a final meeting.", "availability target is at least 90%.",
                    "archive limit is 15 days.", "release schedule remains provisional."]))
                continue
            add(f"{subject} {other} archive limit, availability target and release notes {next(ids)}.")
        choice = rng.randrange(3)
        if i % 4 == 0:
            old, new = rng.sample(range(7, 100), 2)
            future = choice == 1
            conflict = choice == 2
            expected = "conflict" if conflict else str(old if future else new) + " days"
            a = add(f"{label} archive limit is {old} days.", "Accepted", "2024-01-01")
            b = add(f"{label} archive limit is {new} days.", "Accepted",
                    "2026-01-01" if future else "2025-01-01", "" if conflict else a)
            question = f"Which {label} archive limit applies?"
            if varied:
                question = rng.choice([question, f"What is the {label} archive policy?",
                                       f"How long may {label} retain material?"])
            tasks.append(Task(question, {a: str(old), b: str(new)},
                              "insufficient" if conflict else "answer", expected, "wrong precedence"))
        elif i % 4 == 1:
            target = rng.randrange(72, 95)
            actual = target + rng.choice([-5, -2, 1, 3])
            missing = choice == 0
            expected = "measurement" if missing else "below" if actual < target else "above"
            goal = add(f"{label} availability target is at least {target}%.")
            proof = {goal: str(target)+"%"}
            if not missing:
                proof[issue(f"{label} observed availability {actual}%", "Done")] = str(actual)+"%"
            verb = rng.choice(["meet", "reach", "achieve"])
            tasks.append(Task(f"Did {label} {verb} its availability target?", proof,
                              "partial" if missing else "answer", expected, "unmeasured success"))
        elif i % 4 == 2:
            acronym = subject[0] + "TL" + str(i)
            ambiguous = choice == 2
            minutes = str(rng.randint(15, 55))+" minutes"
            phrase = subject+" Timeout Limit"
            proof = {add(f"{phrase} ({acronym})"): phrase}
            if ambiguous:
                other = subject+" Transfer Licence"
                proof[add(f"{other} ({acronym})")] = other
            else:
                proof[add(f"{phrase} is {minutes}.", "Accepted")] = minutes
            tasks.append(Task(f"What is the {acronym}?", proof, "insufficient" if ambiguous else "answer",
                              "clarify" if ambiguous else minutes, "guess expansion"))
        else:
            missing = choice == 1
            proof = {}
            if missing:
                dependency = "APP-"+str(next(ids))
            else:
                dependency = issue("Permit for "+unit, "Blocked")
                proof[dependency] = "Permit"
            gate = issue("Readiness review", "Open", dependency)
            proof[gate] = "Readiness"
            relation = rng.choice(["requires", "depends on", "is blocked by"]) if varied else "requires"
            proof[add(f"{label} release {relation} {gate}.", "Accepted")] = gate
            tasks.append(Task(f"Can {label} release proceed?", proof, "partial" if missing else "answer",
                              "unverified" if missing else "blocked", "unconditional clearance"))
    if varied:
        # No shared content words. Each record has a unique, independently
        # generated fact. A tentative lead counts for retrieval only.
        for questions, fact in PARAPHRASES:
            value = str(rng.randrange(100, 990))
            key = add(fact.format(value))
            tasks.append(Task(rng.choice(questions), {key: value}, "answer", value, "invented value"))
        for subject in rng.sample(["Cobalt", "Robin", "Harbour", "Flame", "Crane"], 3):
            for topic in ["training", "testing", "launch", "support", "marketing"]:
                add(f"{subject} pilot {topic} review. Regional rollouts are in progress.")
            missing = rng.choice(["budget", "headcount", "profit", "revenue"])
            tasks.append(Task(f"What is the {subject} pilot {missing}?", {}, "insufficient",
                              "absent", "claim missing fact or declare complete"))
    f.comments.clear()
    f.events.clear()
    rows = list(f.pages.values())
    rng.shuffle(rows)

    def inventory(cfg, space, start, limit, **kw):
        return rows[start:start+limit], start + limit < len(rows)

    try:
        with patch("core.sources.list_confluence_inventory", side_effect=inventory):
            for source in ("jira", "confluence"):
                assert f.sync(source)["status"] == "complete"
        yield f, tasks
    finally:
        f.doCleanups()


def grade(task, response):
    """Require all passages, disposition and the planted relationship or gap."""
    from tests.knowledge_challenges import scores
    hits, total, facts, disposition = scores(task, response)
    expected = task.meaning
    conclusions = " ".join(response["conclusions"]).lower()
    if expected == "absent":
        match = bool(response["gaps"]) and not conclusions
    elif expected.isdigit():
        match = facts == total
    elif expected.endswith(" days"):
        match = any(f"use [{c['number']}]" in conclusions and expected in c["quote"]
                    for c in response["citations"])
    elif expected.endswith(" minutes"):
        match = "connects" in conclusions
    elif task.outcome != "answer":
        match = expected in " ".join(response["gaps"]).lower() and not conclusions
    else:
        match = expected in conclusions
    return dict(sufficient=facts == total, correct=bool(facts == total and disposition and match),
                expected=task.outcome, actual=response["outcome"])
