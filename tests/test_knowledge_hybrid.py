"""Offline guardrails for transient hybrid retrieval and owner qualification."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests

from core import answers, knowledge, knowledge_vectors as vectors
from tests import knowledge_qualification as qualification
from tests.knowledge_challenges import challenges, DEV, HOLDOUT
from tests.knowledge_random import VARIED_PILOT, sample


class HybridTests(unittest.TestCase):
    def setUp(self):
        fixture = challenges()
        self.f = fixture.__enter__()
        self.addCleanup(fixture.__exit__, None, None, None)

    def ask(self, question, **scope):
        return answers.ask(self.f.db, self.f.cfg, question, retrieval="hybrid", **scope)

    def test_automatic_mode_requires_permission_even_with_classifier_defaults(self):
        from core.config import apply_defaults
        defaults = apply_defaults({})
        self.f.cfg["classification"] = defaults["classification"]
        with patch.object(vectors, "encode", side_effect=AssertionError):
            for block in ({}, defaults["knowledge"], {"allow_embeddings": "false"}):
                self.f.cfg["knowledge"] = block
                result = answers.ask(self.f.db, self.f.cfg, DEV[7].question)
                self.assertEqual(result["retrieval"], "lexical")
                self.assertFalse(result["fallback"])

    def test_cli_prefers_authorized_hybrid_and_preserves_offline_override(self):
        from commands import knowledge as cli
        from pm import build_parser
        parser = build_parser()
        q = DEV[-1].question

        def ask(*flags):
            args = parser.parse_args(["knowledge", "ask", q, *flags])
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                cli.run(self.f.cfg, args)
            return out.getvalue()

        def encode(cfg, batch):
            return [[1, 0] if text == q or "reimbursement" in text else [0, 1] for text in batch]

        with patch.object(vectors, "encode", new=encode):
            self.assertIn("Local AI helped search", ask("--hybrid"))
            self.f.cfg["knowledge"] = {"allow_embeddings": True}
            auto = json.loads(ask("--json"))
            self.assertEqual(auto["retrieval"], "hybrid")
            self.assertFalse(auto["fallback"])
            self.assertEqual(auto["outcome"], "insufficient")
            self.assertIn("reimbursement", auto["citations"][0]["quote"])
            self.assertFalse(auto["conclusions"])
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch.object(vectors, "encode", side_effect=AssertionError):
            self.assertIn("Searched locally", ask("--lexical"))
            self.assertFalse(json.loads(ask("--lexical-only", "--json"))["fallback"])
            with self.assertRaises(SystemExit):
                ask("--lexical", "--assist")
        with patch.object(vectors, "encode", side_effect=requests.Timeout):
            fallback = json.loads(ask("--json"))
            self.assertTrue(fallback["fallback"])
            self.assertEqual(fallback["retrieval"], "lexical")
            self.assertIn("used local search instead", ask())

    def test_pair_must_be_established_together(self):
        for name, expected in (("Osprey", "answer"), ("Seabird", "insufficient")):
            result = answers.ask(self.f.db, self.f.cfg, f"Are Kestrel and {name} the same thing?",
                                 retrieval="lexical")
            self.assertEqual(result["outcome"], expected)
            self.assertTrue(result["citations"])
            if expected == "answer":
                self.assertIn("connects Kestrel to Osprey", str(result["conclusions"]))
            else:
                self.assertFalse(result["conclusions"])
                self.assertIn("do not establish", str(result["gaps"]))

    def test_relationship_is_about_the_requested_pair(self):
        for question in ("Are Kestrel and Seabird the same product?",
                         "Is Kestrel the same as Seabird?",
                         "Is Seabird another name for Kestrel?",
                         "Do Kestrel and Seabird mean the same thing?",
                         "Are ‘Seabird’ & Kestrel synonyms?",
                         "Is Kestrel also known as Seabird?",
                         "Is RTO short for Seabird?",
                         "Are Kestrel, Osprey and Seabird equivalent?"):
            with self.subTest(question=question):
                result = answers.ask(self.f.db, self.f.cfg, question, retrieval="lexical")
                self.assertEqual(result["outcome"], "insufficient")
                self.assertFalse(result["conclusions"])
                self.assertTrue(result["citations"])
        for question in ("Was Kestrel renamed to Osprey?", "Is Osprey another name for Kestrel?",
                         "Are Seabird & Albatross equivalent?", "Does RTO stand for Recovery Time Objective?"):
            result = answers.ask(self.f.db, self.f.cfg, question, retrieval="lexical")
            self.assertIn("date and scope", str(result["conclusions"]), question)
            self.assertIn("connects", str(result["conclusions"]))
        limited = answers.ask(self.f.db, self.f.cfg, "Are Kestrel and Osprey equivalent?",
                              limit=1, retrieval="lexical")
        self.assertFalse(limited["conclusions"])

    def sync_pages(self):
        with patch("core.sources.list_confluence_inventory", return_value=(list(self.f.pages.values()), False)):
            self.assertEqual(self.f.sync("confluence")["status"], "complete")

    def test_direction_and_meaning_survive_incidental_mentions(self):
        from tests.test_knowledge import page
        self.f.pages["900"] = page("900", "<p>SDX was renamed to P2P.</p>")
        for extra in (False, True, False):
            if extra:
                self.f.pages["901"] = page("901", "<p>P2P launch preparations use an updated checklist.</p>")
            else:
                self.f.pages.pop("901", None)
            self.sync_pages()
            for question, supported in (
                    ("Are P2P and SDX the same thing?", True),
                    ("What was SDX renamed to?", True),
                    ("Was SDX renamed to P2P?", True),
                    ("Was P2P renamed to SDX?", False),
                    ("Is SDX an abbreviation for P2P?", False),
                    ("Can I use SDX and P2P interchangeably?", False),
                    ("Do SDX and P2P have the same scope?", False)):
                with self.subTest(extra=extra, question=question):
                    result = answers.ask(self.f.db, self.f.cfg, question, retrieval="lexical")
                    self.assertEqual(result["outcome"], "answer" if supported else "insufficient")
                    source, = [c for c in result["citations"] if c["source_key"] == "900"]
                    if supported:
                        self.assertFalse(result["gaps"])
                        self.assertIn("SDX was renamed to P2P.", result["conclusions"][0])
                        self.assertIn(f"[{source['number']}]", result["conclusions"][0])
                        self.assertIn("current", result["next_action"])
                    else:
                        self.assertFalse(result["conclusions"])
                        self.assertIn("do not establish", str(result["gaps"]))

    def test_name_roles_and_incomplete_or_replaced_records(self):
        from tests.test_knowledge import page
        for question, expected in (
                ("What was Kestrel renamed to?", "Kestrel was renamed to Osprey"),
                ("What is the new name for Kestrel?", "Kestrel was renamed to Osprey"),
                ("What was Osprey previously called?", "Kestrel was renamed to Osprey"),
                ("Was Albatross previously called Seabird?", "Albatross was formerly called Seabird"),
                ("What does RTO stand for?", "RTO stands for Recovery Time Objective"),
                ("What is the abbreviation for Recovery Time Objective?", "RTO stands for"),
                ("Is rollback another name for undo a deployment?", "also called rollback"),
                ("Is Recovery Time Objective abbreviated as RTO?", "RTO stands for"),
                ("Does Recovery Time Objective stand for RTO?", None),
                ("Does SLA stand for Service Level Agreement?", None),
                ("Was Seabird previously called Kestrel?", None),
                ("Did Kestrel become Seabird?", None),
                ("Can I use Kestrel and Seabird interchangeably?", None),
                ("Was Seabird previously called Albatross?", None),
                ("Was RTO renamed to Recovery Time Objective?", None)):
            with self.subTest(question=question):
                result = answers.ask(self.f.db, self.f.cfg, question, retrieval="lexical")
                self.assertEqual(result["outcome"], "answer" if expected else "insufficient")
                if expected:
                    self.assertIn(expected, result["conclusions"][0])
                else:
                    self.assertFalse(result["conclusions"])
                    self.assertTrue(result["gaps"])
        self.f.pages["900"] = page("900", "<p>Kestrel naming policy withdrawn.</p>"
                                  "<table><tr><th>Supersedes</th><td>42</td></tr></table>")
        self.sync_pages()
        result = answers.ask(self.f.db, self.f.cfg, "What was Kestrel renamed to?", retrieval="lexical")
        self.assertFalse(result["conclusions"])
        self.assertIn("replacement", str(result["gaps"]))
        knowledge.purge(self.f.db, ["jira"])
        result = answers.ask(self.f.db, self.f.cfg, "What does RTO stand for?", retrieval="lexical")
        self.assertFalse(result["conclusions"])
        self.assertNotEqual(result["outcome"], "answer")

    def test_subject_and_complement_survive_equivalent_wording(self):
        from tests.test_knowledge import page
        pairs = [("SDX", "P2P"), ("Copper Grove", "Blue Harbour"), ("Lynx", "Heron")]
        for n, (old, new) in enumerate(pairs, 900):
            self.f.pages[str(n)] = page(str(n), f"<p>{old} was renamed to {new}.</p>")
        self.sync_pages()
        for old, new in pairs:
            for a, b, supported in ((old, new, True), (new, old, False)):
                for q in (f"Was {b} previously known as {a}?",
                          f"Was {b} previously known by the name {a}?",
                          f"Was {b} formerly known under the name {a}?",
                          f"Has {a} been renamed to {b}?",
                          f"Is {b} what {a} became?",
                          f"Is {b} what {a} was renamed to?",
                          f"Is {a} the former name of {b}?",
                          f"Is {b} the new name for {a}?",
                          f"Did {a} become {b}?"):
                    with self.subTest(question=q):
                        result = answers.ask(self.f.db, self.f.cfg, q, retrieval="lexical")
                        self.assertEqual(result["outcome"], "answer" if supported else "insufficient")
                        if supported:
                            self.assertIn(f"{old} was renamed to {new}.", result["conclusions"][0])
                            self.assertFalse(result["gaps"])
                        else:
                            self.assertFalse(result["conclusions"])
                            self.assertTrue(result["gaps"])
        for q in ("Was P2P previously known by the name SDX or Lynx?",
                  "Is SDX what P2P became or vice versa?", "Was SDX previously known by P2P?",
                  "Was SDX renamed from P2P to SDX?", "Is Copper Grove what Heron became?"):
            result = answers.ask(self.f.db, self.f.cfg, q, retrieval="lexical")
            self.assertEqual(result["outcome"], "insufficient", q)
            self.assertFalse(result["conclusions"])

    def test_rejected_source_is_neither_a_rename_nor_its_reverse(self):
        from tests.test_knowledge import page
        for n, (body, cue) in enumerate((
                ("<p>Myth: SDX was renamed to P2P.</p>", "Myth"),
                ("<p>Incorrect: SDX was renamed to P2P.</p>", "Incorrect"),
                ("<p>SDX was renamed to P2P, but that claim is false.</p>", "false"),
                ("<p>SDX was renamed to P2P. This is incorrect.</p>", "incorrect"),
                ("<p>This assertion was rejected.</p><p>SDX was renamed to P2P.</p>", "rejected"),
                ("<p>SDX was renamed to P2P.</p><p>The team denies this claim.</p>", "denies"),
                ("<h2>Proposed names</h2><p>For discussion.</p><p>SDX was renamed to P2P.</p>", "Proposed"),
                ("<p>Hypothetical scenario. SDX was renamed to P2P.</p>", "Hypothetical"),
                ("<p>SDX was renamed to P2P.</p><p>Not true!</p>", "Not true"),
                ("<p>SDX was renamed to P2P.</p>", "Misconceptions")), 1):
            title = "Misconceptions" if cue == "Misconceptions" else "Guide"
            self.f.pages["900"] = page("900", body, title=title, version={"number": n})
            self.f.pages.pop("901", None)
            for extra in (False, True):
                if extra:
                    self.f.pages["901"] = page("901", "<p>P2P preparations use a checklist.</p>")
                self.sync_pages()
                for q in ("What was SDX renamed to?", "Was SDX renamed to P2P?",
                          "Was P2P renamed to SDX?", "Are P2P and SDX the same thing?"):
                    with self.subTest(body=body, extra=extra, question=q):
                        result = answers.ask(self.f.db, self.f.cfg, q, retrieval="lexical")
                        self.assertEqual(result["outcome"], "insufficient")
                        self.assertFalse(result["conclusions"])
                        self.assertTrue(result["gaps"])
                        source, = [c for c in result["citations"] if c["source_key"] == "900"]
                        self.assertIn(cue, source["quote"])
                        self.assertIn(cue, source["observation"])

    def test_context_also_qualifies_history_glossaries_and_aliases(self):
        from tests.test_knowledge import page
        claims = [("Brook (formerly River) handles billing.", "Was Brook formerly called River?"),
                  ("System Access Code (SAC)", "Does SAC stand for System Access Code?"),
                  ("Front Door is also called Gateway.", "Is Gateway another name for Front Door?")]
        for extra in ("", "<p>This is a proposal only.</p>"):
            for n, (claim, _) in enumerate(claims, 900):
                self.f.pages[str(n)] = page(str(n), f"<p>{claim}</p>" + extra,
                                            version={"number": 2 if extra else 1})
            self.sync_pages()
            for _, q in claims:
                result = answers.ask(self.f.db, self.f.cfg, q, retrieval="lexical")
                self.assertEqual(result["outcome"], "insufficient" if extra else "answer", q)
                self.assertEqual(bool(result["conclusions"]), not extra)
        self.f.pages["903"] = page("903", "<p>River has a launch date.</p>")
        self.sync_pages()
        related = answers.ask(self.f.db, self.f.cfg, "What does Brook handle?", retrieval="lexical")
        self.assertNotIn("connects", str(related["conclusions"]))

    def test_opposing_claims_require_review(self):
        from tests.test_knowledge import page
        self.f.pages["900"] = page("900", "<p>SDX was renamed to P2P.</p>")
        for i, other in enumerate(("P2P was renamed to SDX.", "Myth: SDX was renamed to P2P."), 1):
            self.f.pages["901"] = page("901", f"<p>{other}</p>", version={"number": i})
            self.sync_pages()
            result = answers.ask(self.f.db, self.f.cfg, "What was SDX renamed to?", retrieval="lexical")
            self.assertEqual(result["outcome"], "insufficient")
            self.assertFalse(result["conclusions"])

    def test_competing_rename_needs_clarification(self):
        from tests.test_knowledge import page
        self.f.pages["900"] = page("900", "<p>Kestrel was renamed to Petrel.</p>",
                                   title="Manual 900", ancestors=[{"id": "10"}])
        with patch("core.sources.list_confluence_inventory", return_value=(list(self.f.pages.values()), False)):
            self.assertEqual(self.f.sync("confluence")["status"], "complete")
        result = answers.ask(self.f.db, self.f.cfg, "Are Kestrel and Osprey equivalent?", retrieval="lexical")
        self.assertEqual(result["outcome"], "insufficient")
        self.assertFalse(result["conclusions"])
        self.assertIn("clarify", str(result["gaps"]))

    def knowledge_output(self, *words):
        import pm
        from commands import knowledge as cli
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            cli.run(self.f.cfg, pm.build_parser().parse_args(["knowledge", *words]))
        return output.getvalue()

    def test_saved_answer_rechecks_direction_and_new_disclaimer(self):
        from tests.test_knowledge import page
        run = self.knowledge_output
        self.f.cfg["knowledge"] = {"allow_embeddings": True}
        self.f.pages["900"] = page("900", "<p>SDX was renamed to P2P.</p>")
        self.sync_pages()
        for q, expected, label in (("Is P2P what SDX became?", "answer", "change"),
                                   ("Was SDX previously known by the name P2P?", "insufficient", "reverse")):
            with patch.object(vectors, "encode", side_effect=lambda cfg, batch: [[1, 0] for _ in batch]):
                result = json.loads(run("ask", q, "--hybrid", "--save", label, "--json"))
            self.assertEqual(result["retrieval"], "hybrid")
            self.assertEqual(result["outcome"], expected)
            shown = run("ask", q, "--lexical")
            self.assertEqual("connects SDX to P2P" in shown, expected == "answer")
            self.assertEqual("Insufficient evidence" in shown, expected == "insufficient")
            with patch.object(vectors, "encode", side_effect=requests.Timeout):
                replay = json.loads(run("resume", label, "--json"))
            self.assertTrue(replay["fallback"])
            self.assertEqual(replay["outcome"], expected)
        self.f.pages["900"] = page("900", "<p>SDX was renamed to P2P.</p><p>This claim is false.</p>",
                                   version={"number": 2})
        self.sync_pages()
        for encoding in (lambda cfg, batch: [[1, 0] for _ in batch], requests.Timeout):
            with patch.object(vectors, "encode", side_effect=encoding):
                replay = json.loads(run("resume", "change", "--json"))
            self.assertEqual(replay["fallback"], encoding is requests.Timeout)
            self.assertEqual(replay["outcome"], "insufficient")
            self.assertFalse(replay["conclusions"])
            self.assertIn("claim is false", replay["citations"][0]["quote"])
        shown = run("ask", "What was SDX renamed to?", "--lexical")
        self.assertIn("Insufficient evidence", shown)
        self.assertIn("claim is false", shown)
        self.assertNotIn("connects SDX", shown)

    def test_relationship_survives_hybrid_fallback_and_saved_replay(self):
        question = "Is Seabird another name for Kestrel?"
        run = self.knowledge_output
        self.f.cfg["knowledge"] = {"allow_embeddings": True}
        with patch.object(vectors, "encode", side_effect=lambda cfg, batch: [[1, 0] for _ in batch]):
            result = json.loads(run("ask", question, "--hybrid", "--save", "pair", "--json"))
            self.assertEqual(result["retrieval"], "hybrid")
            self.assertEqual(result["outcome"], "insufficient")
            self.assertFalse(result["conclusions"])
        with patch.object(vectors, "encode", side_effect=requests.Timeout):
            replay = json.loads(run("resume", "pair", "--json"))
            self.assertTrue(replay["fallback"])
            self.assertEqual(replay["outcome"], "insufficient")
            self.assertFalse(replay["conclusions"])
        for question, outcome in (("What was Kestrel renamed to?", "answer"),
                                  ("Was Osprey renamed to Kestrel?", "insufficient")):
            with patch.object(vectors, "encode", side_effect=lambda cfg, batch: [[1, 0] for _ in batch]):
                original = json.loads(run("ask", question, "--hybrid", "--save", outcome, "--json"))
                self.assertEqual(original["outcome"], outcome)
            with patch.object(vectors, "encode", side_effect=requests.Timeout):
                resumed = json.loads(run("resume", outcome, "--json"))
                self.assertTrue(resumed["fallback"])
                self.assertEqual(resumed["outcome"], outcome)
                self.assertEqual(resumed["conclusions"], original["conclusions"])
            screen = run("ask", question, "--lexical")
            self.assertIn("Kestrel was renamed to Osprey", screen)
            self.assertEqual("connects Kestrel" in screen, outcome == "answer")
        shown = run("ask", "Was Kestrel renamed to Osprey?", "--lexical")
        for phrase in ("connects", "renamed", "Reference [1]", "Revision", "https://", "JSON"):
            self.assertIn(phrase, shown)
        self.assertNotRegex(shown, r"[a-f0-9]{64}")
        self.assertRegex(replay["citations"][0]["reference"], r"^[a-f0-9]{64}$")

    def test_auto_fallback_preserves_calculations_and_withholds_unverified_sources(self):
        self.f.cfg["knowledge"] = {"allow_embeddings": True}
        self.f.cfg["classification"] = dict(endpoint="https://outside.example/v1/embeddings", model="test")
        with patch("requests.Session", side_effect=AssertionError):
            result = answers.ask(self.f.db, self.f.cfg, DEV[7].question)
            self.assertTrue(result["fallback"])
            self.assertIn("2 percentage points", str(result["conclusions"]))
        self.f.cfg["jira"]["email"] = "changed"
        with patch.object(vectors, "encode", side_effect=AssertionError):
            result = answers.ask(self.f.db, self.f.cfg, DEV[7].question)
            self.assertTrue(result["fallback"])
            self.assertIn("Coverage incomplete", str(result["gaps"]))
            self.assertFalse(result["conclusions"])
            self.assertNotIn("97%", str(result))

    def test_cross_authority_replacement_requires_confirmation(self):
        task = next(t for t in HOLDOUT if "Birchfield" in t.question)

        def encode(cfg, batch):
            return [[1, 0] if "encryption" in text else [0, 1] for text in batch]

        for mode in ("lexical", "hybrid"):
            with self.subTest(mode=mode), patch.object(vectors, "encode", new=encode):
                result = answers.ask(self.f.db, self.f.cfg, task.question,
                                     as_of=task.date, retrieval=mode)
                self.assertFalse(result.get("warnings"))
                self.assertEqual(result["outcome"], "partial")
                self.assertFalse(result["conclusions"])
                self.assertIn("authority", " ".join(result["gaps"]))
                packet = qualification.records(self.f, result)
                authorities = {r["source_key"]: r["properties"]["Authority"]
                               for r in packet.values()}
                self.assertEqual(authorities, {"65": "Board", "66": "Operations"})

    def test_lead_is_inspectable_without_claim(self):
        q = DEV[-1].question

        def encode(cfg, batch):
            return [[1, 0] if text == q or "reimbursement" in text else [0, 1] for text in batch]

        with patch.object(vectors, "encode", new=encode):
            result = self.ask(q)
            self.assertEqual(result["outcome"], "insufficient")
            self.assertFalse(result["conclusions"])
            lead, = result["citations"]
            self.assertEqual(lead["source_key"], "59")
            self.assertIn("reimbursement", self.f.hits(reference=lead["reference"])[0]["passage"])
            self.assertFalse(self.ask(q, project="OTHER")["citations"])

    def test_shared_expansion_and_filter_before_embedding(self):
        calls = []

        def encode(cfg, batch):
            calls.extend(batch)
            return [[1, 0] if "Solstice" in t and "sandbox" not in t else [0, 1] for t in batch]

        with patch.object(vectors, "encode", new=encode):
            for mode in ("lexical", "semantic", "hybrid"):
                a = answers.ask(self.f.db, self.f.cfg, DEV[5].question, retrieval=mode)
                self.assertEqual(set(DEV[5].records), {c["source_key"] for c in a["citations"]})
                self.assertIn("Blocked", str(a["conclusions"]))
            calls.clear()
            self.ask(DEV[5].question, source="confluence")
            self.assertNotIn("Signing certificate expired", str(calls))
            calls.clear()
            self.ask("Which terms?", project="OTHER")
            self.assertFalse(calls)
            self.f.cfg["jira"]["email"] = "changed"
            self.ask("Which terms?")
            self.assertFalse(calls)

    def test_qualification_packet_keeps_authority_scope_links_and_passages(self):
        gate = self.ask(DEV[5].question)
        packet = qualification.records(self.f, gate)
        by_key = {entry["source_key"]: entry for entry in packet.values()}
        self.assertEqual(by_key["48"]["properties"]["Authority"], "Board")
        self.assertEqual(by_key["APP-72"]["dependencies"], ["APP-73"])
        self.assertEqual(by_key["APP-73/7"]["event_at"], "2025-05-05")
        self.assertNotIn("raw", by_key["48"])
        scoped = self.ask(DEV[5].question, source="confluence")
        self.assertNotIn("APP-73", str(qualification.records(self.f, scoped)))
        deep = qualification.records(self.f, self.ask(DEV[4].question))
        self.assertIn("within 12 minutes", deep[1]["passage"])
        self.assertTrue(deep[1]["excerpted"])

    def test_purge_between_query_and_batch(self):
        def revoke(cfg, batch):
            knowledge.purge(self.f.db)
            return [[1, 0]]

        with patch.object(vectors, "encode", side_effect=revoke) as call:
            result = self.ask(DEV[5].question)
            self.assertEqual(call.call_count, 1)
            self.assertFalse(result["citations"])
            self.assertFalse(result["conclusions"])

    def test_embedding_failure_falls_back(self):
        with patch.object(vectors, "encode", side_effect=requests.Timeout):
            answer = self.ask(DEV[7].question)
            self.assertIn("lexical", str(answer["warnings"]))
            self.assertIn("2 percentage points", str(answer["conclusions"]))

    def test_loopback_only_and_response_validation(self):
        cfg = {"classification": {"model": "test", "endpoint": "http://127.0.0.1.example/v1/embeddings"}}
        with patch("requests.Session") as session:
            with self.assertRaises(ValueError):
                vectors.encode(cfg, ["test"])
            session.assert_not_called()
            cfg["classification"]["endpoint"] = "http://127.0.0.1:13305/v1/embeddings"
            client = session.return_value.__enter__.return_value
            reply = client.post.return_value.__enter__.return_value
            reply.status_code = 200
            reply.raw.read.return_value = b'{"data":[{"index":0,"embedding":[1,0]}]}'
            self.assertEqual(vectors.encode(cfg, ["test"]), [[1, 0]])
            self.assertFalse(client.trust_env)
            self.assertFalse(client.post.call_args.kwargs["allow_redirects"])
            with self.assertRaises(ValueError):
                vectors.encode(cfg, ["one", "two"])
            reply.status_code = 302
            with self.assertRaises(ValueError):
                vectors.encode(cfg, ["test"])

    def test_absent_facts_with_many_related_pages(self):
        with sample(*VARIED_PILOT, varied=True) as (f, tasks):
            for task in tasks[-3:]:
                result = answers.ask(f.db, f.cfg, task.question)
                self.assertGreater(len(result["citations"]), 1)
                self.assertEqual(result["outcome"], "insufficient")
                self.assertTrue(result["gaps"])
                self.assertFalse(result["conclusions"])


class QualificationTests(unittest.TestCase):
    def test_structural_checks_cannot_prove_entailment(self):
        claim = dict(text="Approved", kind="fact", support=[dict(id=1, quote="pilot")])
        reply = dict(intent="Find approval", outcome="answer", claims=[claim], gaps=[])
        self.assertFalse(qualification.check(reply, {2: "pilot"}))
        self.assertFalse(qualification.check(reply, {1: "Something else"}))
        self.assertFalse(qualification.check(dict(reply, outcome="insufficient"), {1: "pilot"}))
        abstain = dict(reply, outcome="insufficient", claims=[], gaps=["Approval missing"])
        self.assertTrue(qualification.check(abstain, {}))
        client = MagicMock()
        server = client.post.return_value.__enter__.return_value
        server.status_code = 200
        server.raw.read.return_value = json.dumps(dict(choices=[
            dict(finish_reason="stop", message=dict(content=json.dumps(reply)))])).encode()
        args = SimpleNamespace(port=8080, model="synthetic")
        baseline = dict(scope={}, citations=[dict(number=1, observation="pilot proposed")])
        result = qualification.trial(client, args, DEV[0], baseline)
        self.assertEqual(result["status"], "needs_review")
        self.assertNotIn(DEV[0].meaning, str(client.post.call_args))
        self.assertFalse(client.post.call_args.kwargs["allow_redirects"])
        client.post.side_effect = requests.Timeout()
        self.assertEqual(qualification.trial(client, args, DEV[0], baseline)["status"], "failed")
