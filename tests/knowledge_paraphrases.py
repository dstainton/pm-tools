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
