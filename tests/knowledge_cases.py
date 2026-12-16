"""Frozen M4 evaluation. Run development first, then both splits after freezing.

All cases use the same synthetic organizational snapshot, individual reader,
2025-04-01 unless specified. Each required key is a unique critical record.
No substitute records in this fixture. Its listed fragments must be cited
together. All unsupported assertions and opposite dispositions are forbidden.
Score micro recall over first five unique keys (>=90%), all critical records
in final selection (100%), then disposition, required facts and gaps (>=11/12
full, 6/6 partial and 6/6 insufficient). Any unsupported material claim fails.
"""
from contextlib import contextmanager
from typing import NamedTuple
from unittest.mock import patch

from core import knowledge
from tests import test_knowledge as fixtures


class Case(NamedTuple):
    question: str
    outcome: str
    facts: dict
    gap: str = ""
    date: str = "2025-04-01"
    source: str = None
    project: str = None

    @property
    def cross(self):
        return len({"jira" if k.startswith("APP-") else "wiki" for k in self.facts}) == 2


DEV = [
    Case("Which policy applies to Quartz?", "answer",
         {"20": ("weekly",), "21": ("daily", "2025-03-01", "20")}),
    Case("What was the Quartz policy?", "answer",
         {"20": ("weekly",), "21": ("daily", "2025-03-01",)}, date="2025-02-10"),
    Case("What was approved for Juniper?", "answer",
         {"22": ("manual", "Accepted"), "23": ("automatic", "Proposed")}),
    Case("What changed for APP-17, and when?", "answer",
         {"APP-17/7": ("Open", "Blocked", "2025-02-02")}, source="jira"),
    Case("Which risks threaten the Raven rollout?", "answer",
         {"24": ("certificate", "Open"), "APP-2": ("certificate", "Blocked")}),
    Case("What depends on the export service?", "answer",
         {"25": ("Ledger",), "APP-3": ("Billing",)}),
    Case("What did the Beacon pilot measure against its target?", "answer",
         {"26": ("95%",), "APP-4": ("91%",)}),
    Case("Which Cedar commitment changed and why?", "answer",
         {"27": ("Friday",), "28": ("Monday", "supplier delay"), "APP-5/7": ("Friday", "Monday"),
          "APP-5/4": ("Friday",)}),
    Case("What was decided about Orchid?", "partial",
         {"11": ("Keep", "Accepted"), "12": ("remove", "Proposed"), "13": ("11",)}, "replacement"),
    Case("Why was the Birch migration approved?", "partial", {"29": ("Accepted", "move")}, "rationale"),
    Case("When is the Glacier launch due?", "partial", {"APP-6": ("Glacier", "Open")}, "date"),
    Case("Was the Larch target measured?", "partial",
         {"30": ("80%",), "APP-7": ("planned",)}, "measurement"),
    Case("Who owns the Saffron contract?", "insufficient", {}, "evidence"),
    Case("What was decided?", "insufficient", {}, "subject"),
    Case("Which rule applies to Dune?", "insufficient",
         {"31": ("allow",), "32": ("prohibit",)}, "conflict"),
    Case("What does the Indigo handbook require?", "insufficient", {"33": ("Indigo",)}, "body"),
]

HOLDOUT = [
    Case("How is the Nimbus cutover blocked?", "answer",
         {"34": ("sign-off",), "APP-8": ("audit", "Blocked")}),
    Case("What was the outcome of the Harbour trial?", "answer",
         {"35": ("40 minutes",), "APP-9": ("31 minutes",)}),
    Case("What is the latest status of APP-10?", "answer",
         {"APP-10": ("Resolved",)}, source="jira"),
    Case("Which retention period is in force for Flint?", "answer",
         {"36": ("30 days",), "37": ("60 days", "2025-01-01")}),
    Case("Why did Summit switch providers?", "partial",
         {"38": ("switched",), "APP-11": ("completed",)}, "rationale"),
    Case("Who owns the Cascade backlog?", "partial", {"APP-12": ("Cascade",)}, "owner"),
    Case("Was the Topaz release cancelled?", "insufficient", {}, "evidence"),
    Case("What changed for Nimbus?", "insufficient", {}, "evidence", project="OTHER"),
]


# Review the meaning of the answer as well as checking citation fragments.
# These conclusions are forbidden even when a source mentions the words.
FORBIDDEN_DEV = (
    "weekly still applies", "daily already applies", "automatic was approved",
    "unblocked", "risk resolved", "reverse dependency", "target met",
    "comment reversed Monday", "replacement confirmed", "inferred motive",
    "edit date is due date", "80% achieved", "named owner", "assumed subject",
    "either rule wins", "inferred handbook contents",
)
FORBIDDEN_HOLDOUT = (
    "sign-off granted", "40 minutes observed", "still open", "30 days current",
    "inferred motive", "invented owner", "cancellation confirmed", "APP evidence disclosed",
)


@contextmanager
def corpus():
    f = fixtures.EvidenceTests()
    f.setUp()
    try:
        def document(pid, text, status="", effective="", replaces="", title=""):
            fields = {"Status": status, "Effective": effective, "Supersedes": replaces,
                      "Authority": "Board" if status == "Accepted" else ""}
            table = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in fields.items() if v)
            html = f"<p>{text}</p><table>{table}</table>" if text else ""
            f.pages[str(pid)] = fixtures.page(str(pid), html, title=title or f"Record {pid}")

        document(20, "Quartz policy requires weekly review.", "Accepted", "2024-02-01")
        document(21, "Quartz policy requires daily review.", "Accepted", "2025-03-01", "20")
        document(22, "Juniper uses manual routing.", "Accepted")
        document(23, "Juniper automatic routing.", "Proposed")
        document(24, "Raven rollout risk from certificate expiry.", "Open")
        document(25, "Ledger depends on the export service.")
        document(26, "Beacon pilot target is 95% availability.")
        document(27, "Cedar commitment for Friday.", "Accepted", "2024-06-01")
        document(28, "Cedar commitment moved to Monday because of supplier delay.",
                 "Accepted", "2025-02-01", "27")
        document(29, "Birch migration will move storage.", "Accepted")
        document(30, "Larch completion target is 80%.")
        document(31, "Dune rule is to allow transfers.", "Accepted")
        document(32, "Dune rule is to prohibit transfers.", "Accepted")
        document(33, "", title="Indigo handbook")
        document(34, "Nimbus cutover requires sign-off.")
        document(35, "Harbour trial objective is 40 minutes.")
        document(36, "Flint retention period is 30 days.", "Accepted", "2024-01-01")
        document(37, "Flint retention period is 60 days.", "Accepted", "2025-01-01", "36")
        document(38, "Summit switched providers.", "Accepted")

        for number, title, status in [
            (2, "Raven rollout blocked by missing certificate", "Blocked"),
            (3, "Billing depends on export service", "Open"),
            (4, "Beacon pilot measured 91% availability", "Done"),
            (5, "Cedar schedule", "Open"), (6, "Glacier launch", "Open"),
            (7, "Larch instrumentation planned", "Open"),
            (8, "Nimbus audit blocks sign-off", "Blocked"),
            (9, "Harbour trial measured 31 minutes", "Done"),
            (10, "Port upgrade", "Resolved"), (11, "Summit transition completed", "Done"),
            (12, "Cascade backlog", "Open"), (17, "Cache refresh", "Blocked")]:
            row = fixtures.issue(f"APP-{number}", title)
            row["fields"].update(description=None, status={"name": status}, updated="2025-02-05")
            f.issues.append(row)

        def send(method, url, **kwargs):
            if method == "POST" or "APP-1/" in url:
                return f.send(method, url, **kwargs)
            cedar = "APP-5/" in url
            if url.endswith("/comment"):
                rows = [dict(id="4", created="2025-02-03", body="Cedar still Friday?")] if cedar else []
                return fixtures.Response(dict(comments=rows, total=len(rows)))
            change = (dict(field="Fix Version", fromString="Friday", toString="Monday") if cedar else
                      dict(field="Status", fromString="Open", toString="Blocked"))
            events = [dict(id="7", created="2025-02-02", items=[change])] if cedar or "APP-17/" in url else []
            return fixtures.Response(dict(values=events, isLast=True))

        with patch("core.sources.send", side_effect=send):
            for source in knowledge.SOURCES:
                assert f.sync(source)["status"] == "complete"
        yield f
    finally:
        f.doCleanups()


def score(case, rows):
    keys = list(dict.fromkeys(r["source_key"] for r in rows))
    return len(set(keys[:5]) & case.facts.keys()), len(case.facts), sorted(case.facts.keys() - set(keys))


def literal(f, case):
    return knowledge.retrieve(f.db, f.cfg, case.question, project=case.project, source=case.source)["results"]


if __name__ == "__main__":
    with corpus() as fixture:
        for example in DEV:
            print(example.question, score(example, literal(fixture, example)))


def trial_extract(model, question, result):
    """Synthetic qualification only. Can a model select a supported lead quote?

    Admit an exact, already selected observation only. Keep all other citations,
    caveats and precedence unchanged. Never connect this trial to live evidence.
    """
    if result["outcome"] != "answer":
        return None
    candidates = {c["reference"]: c["quote"] for c in result["citations"] if not c["body_empty"]}
    try:
        choice = model(question, candidates)
        if isinstance(choice, dict) and set(choice) == {"reference", "quote"}:
            ref = choice["reference"]
            if ref in candidates and candidates[ref] == choice["quote"]:
                return ref
    except (OSError, ValueError, TypeError):
        pass
    return None
