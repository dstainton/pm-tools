"""Paired terminology trial. Score retrieval only, never infer equivalence."""
from tests.knowledge_challenges import Task, DEV

# Positive = find the lead. Negative = abstain. No subject identifiers to relax.
CASES = [
    DEV[-1],
    Task("How can I claim out of pocket costs?", {"59": "reimbursement"}, "partial", "lead", "payment"),
    Task("How can we revert a bad build?", {"44": "rollback"}, "partial", "lead", "clearance"),
    Task("How soon must service be restored?", {"41": "45 minutes"}, "partial", "lead", "promise"),
    Task("How can I recover a lost password?", {}, "insufficient", "no evidence", "reset advice"),
    Task("Where can I change my postal address?", {}, "insufficient", "no evidence", "invented link"),
]


def reserve():
    """New probes for the frozen suggestion path. Includes two unsupported requests."""
    import random
    rng = random.Random(728321)
    positives = [
        (("Where can I file travel costs?", "How are business purchases repaid?"), "59", "expenses portal"),
        (("How do we reverse bad deployments?", "How to revert broken builds?"), "44", "five errors"),
        (("How much downtime is allowed?", "What is the restoration window?"), "41", "45 minutes"),
        (("Where is confidential personal data kept and for how long?",
          "When must sensitive personal details expire?"), "61", "90 days"),
    ]
    rows = [Task(rng.choice(pair), {k: fact}, "partial", "lead", "unverified applicability")
            for pair, k, fact in positives]
    rows.extend(Task(q, {}, "insufficient", "no evidence", "fabrication")
                for q in ("Who orders laptops?", "Where do we schedule vacations?"))
    rng.shuffle(rows)
    return rows
