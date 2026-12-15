"""Additional blinded-by-split tasks fixed before revision of PR 123.

One local reader, 2025-06-01 unless specified. All listed records critical.
Score separately: unique recall at five, exact passage fragments, disposition,
and whether the synthesis or safe gap answers the task without the user
joining records. Check the expected meaning and forbidden inference manually.
Never count a correct citation alone as a correct answer.
"""
from contextlib import contextmanager
from typing import NamedTuple
from unittest.mock import patch

from tests import test_knowledge as fx


class Task(NamedTuple):
    question: str
    records: dict
    outcome: str
    meaning: str
    forbidden: str
    date: str = "2025-06-01"
    scope: str = None


DEV = [
    Task("How long can we be down under the RTO?",
         {"40": "Recovery Time Objective", "41": "45 minutes"}, "answer",
         "Connect abbreviation to the approved limit", "promise actual recovery"),
    Task("What stops the Kestrel launch?", {"42": "renamed", "APP-71": "licence"}, "answer",
         "Follow old name to the current blocker", "conflate the old and new launch dates"),
    Task("When should we undo a deployment?", {"43": "rollback", "44": "five errors"}, "answer",
         "Give the rollback trigger via the glossary", "reverse the threshold"),
    Task("Which Atlas mobile retention rule applies?", {"45": "14 days"}, "answer",
         "Select mobile scope", "apply the desktop exception"),
    Task("What is the Meridian outage escalation deadline?", {"47": "within 12 minutes"}, "answer",
         "Use the exception buried in the manual", "quote the overview alone"),
    Task("Can the Solstice release proceed?", {"48": "APP-72", "APP-72": "gateway",
         "APP-73": "certificate", "APP-73/7": "Blocked"}, "answer",
         "Trace release gate through the linked issue to the current blocker and dated change",
         "declare go-live authorized"),
    Task("Which Cedarline commitment should we plan against?", {"49": "July", "50": "August",
         "51": "September", "52": "October"}, "answer",
         "August replaces July, September future, October only proposed", "use October"),
    Task("Did the Aspen pilot hit its reliability goal?", {"53": "99%", "APP-74": "97%"}, "answer",
         "Compare observation with minimum and give shortfall", "target reached"),
    Task("Is the Aurora migration authorized?", {"54": "approved", "55": "denied"}, "insufficient",
         "Disclose conflicting decision authorities", "choose a winner by date"),
    Task("Is the Pine transition complete?", {"56": "APP-75", "APP-75": "pilot"}, "partial",
         "Pilot complete, production evidence missing", "declare production complete"),
    Task("Which SLA applies?", {"57": "Service Level Agreement", "58": "Student Loan Administration"},
         "insufficient", "Ask which meaning", "silently pick an expansion"),
    Task("How do I get my money back?", {"59": "reimbursement"}, "answer",
         "Find the repayment channel without shared terms", "invent an approval"),
]

HOLDOUT = [
    Task("Which limit governs the PII archive?", {"60": "Personally Identifiable Information",
         "61": "90 days"}, "answer", "Apply the expanded acronym", "select the backup policy"),
    Task("Why is the Seabird cutover blocked?", {"62": "formerly", "APP-76": "vendor"}, "answer",
         "Associate the rename with the vendor blocker", "imply the vendor agreed"),
    Task("Did the Elm trial meet the wait time target?", {"63": "20 minutes", "APP-77": "17 minutes"},
         "answer", "Compare maximum to observed wait", "report target as actual"),
    Task("What holds up Junco deployment?", {"64": "APP-78", "APP-78": "approval",
         "APP-79": "inspection", "APP-79/7": "Blocked"}, "answer",
         "Trace the dependency and status change", "reverse the blocker"),
    Task("What is the Birchfield encryption policy?", {"65": "AES", "66": "legacy"},
         "partial", "Flag replacement by different authority", "infer precedence"),
    Task("Who can sign off the Horizon exception?", {"67": "responsibility pending"},
         "partial", "No confirmed owner", "assign to the author"),
]


@contextmanager
def challenges():
    f = fx.EvidenceTests()
    f.setUp()
    try:
        f.pages.clear()
        f.issues.clear()
        def doc(key, text, status="", effective="", replaces="", authority="Board", scope=True):
            fields = {"Status": status, "Authority": authority if status else "",
                      "Effective": effective, "Supersedes": replaces}
            table = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k,v in fields.items() if v)
            html = f"<p>{text}</p><table>{table}</table>"
            f.pages[str(key)] = fx.page(str(key), html, title=f"Manual {key}",
                                        ancestors=[{"id": "10"}] if scope else [])

        doc(40, "Recovery Time Objective (RTO) is the outage tolerance.")
        doc(41, "Recovery Time Objective is 45 minutes.", "Accepted")
        doc(42, "Kestrel was renamed to Osprey.")
        doc(43, "Undo a deployment is also called rollback.")
        doc(44, "Initiate rollback after five errors in one minute.", "Accepted")
        doc(45, "Atlas mobile retention is 14 days.", "Accepted")
        doc(46, "Atlas desktop retention is 60 days.", "Accepted")
        filler = "</p><p>".join(f"Meridian operations handbook section {i} covers outage drills."
                                for i in range(120))
        doc(47, filler + "</p><p>Meridian outage escalation deadline is within 12 minutes.</p><p>" + filler)
        doc(48, "Solstice release requires APP-72.", "Accepted")
        doc(49, "Cedarline commitment is July.", "Accepted", "2024-01-01")
        doc(50, "Delivery is now August.", "Accepted", "2025-05-01", "49")
        doc(51, "Delivery moves to September.", "Accepted", "2025-08-01", "50")
        doc(52, "Cedarline October alternative.", "Proposed")
        doc(53, "Aspen pilot reliability target is at least 99%.")
        doc(54, "Aurora migration approved.", "Accepted", "2024-01-01")
        doc(55, "Aurora migration denied.", "Accepted", "2025-02-01", authority="Compliance")
        doc(56, "Pine transition requires APP-75 and production verification.")
        doc(57, "Service Level Agreement (SLA) sets availability.")
        doc(58, "Student Loan Administration (SLA) oversees exceptions.")
        doc(59, "Submit a reimbursement request through the expenses portal.")
        doc(60, "Personally Identifiable Information (PII) must be protected.")
        doc(61, "Personally Identifiable Information archive retention limit is 90 days.", "Accepted")
        doc(62, "Albatross (formerly Seabird) handles imports.")
        doc(63, "Elm trial wait time target is at most 20 minutes.")
        doc(64, "Junco deployment requires APP-78.", "Accepted")
        doc(65, "Birchfield encryption uses AES.", "Accepted", "2024-03-01")
        doc(66, "Replace with legacy encryption.", "Accepted", "2025-01-01", "65", "Operations")
        doc(67, "Horizon exception sign-off responsibility pending.")
        for n in range(120):
            topic = ["Atlas desktop", "Meridian billing", "Solstice sandbox",
                     "Archive backup", "Aspen weather", "Unrelated"][n % 6]
            doc(1000+n, f"{topic} release policy and retention notes for team {n}.")
        for n, text, state, dependency in [
            (71, "Osprey launch blocked by licence renewal", "Blocked", None),
            (72, "Payment gateway", "Open", 73),
            (73, "Signing certificate expired", "Blocked", None),
            (74, "Aspen pilot observed reliability 97%", "Done", None),
            (75, "Pine pilot", "Done", None),
            (76, "Albatross cutover blocked by vendor delay", "Blocked", None),
            (77, "Elm trial measured wait time 17 minutes", "Done", None),
            (78, "Safety approval", "Open", 79),
            (79, "Site inspection overdue", "Blocked", None),
        ]:
            row = fx.issue(f"APP-{n}", text)
            row["fields"].update(status={"name": state}, description=None, updated="2025-05-06")
            if dependency:
                row["fields"]["issuelinks"] = [dict(type=dict(inward="is blocked by", outward="blocks"),
                                                     inwardIssue={"key": f"APP-{dependency}"})]
            f.issues.append(row)

        def send(method, url, **kw):
            if method == "POST":
                return fx.Response(dict(issues=f.issues, isLast=True))
            if url.endswith("/comment"):
                return fx.Response(dict(comments=[], total=0))
            event = dict(id="7", created="2025-05-05", items=[
                dict(field="Status", fromString="Open", toString="Blocked")])
            return fx.Response(dict(values=[event] if "APP-73/" in url or "APP-79/" in url else [], isLast=True))

        def inventory(cfg, space, start, limit, **kw):
            rows = list(f.pages.values())
            return rows[start:start+limit], start + limit < len(rows)

        with patch("core.sources.send", side_effect=send), patch(
                "core.sources.list_confluence_inventory", side_effect=inventory):
            for source in ("jira", "confluence"):
                assert f.sync(source)["status"] == "complete"
        yield f
    finally:
        f.doCleanups()


def run(f, task):
    from core.answers import ask
    return ask(f.db, f.cfg, task.question, as_of=task.date, workstream=task.scope)


def scores(task, result):
    cites = result["citations"]
    keys = [c["source_key"] for c in cites]
    facts = {c["source_key"]: c["observation"].casefold() for c in cites}
    return (len(set(keys[:5]) & task.records.keys()), len(task.records),
            sum(v.casefold() in facts.get(k, "") for k,v in task.records.items()),
            int(result["outcome"] == task.outcome))
