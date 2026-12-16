"""Deterministic guarantees. Fresh random samples are scored separately."""
import json
import unittest
from unittest.mock import patch

import requests

from core import answers, question_terms, reasoning
from tests import knowledge_challenges as cases
from tests import knowledge_random as stress


class IntelligenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = cases.challenges()
        cls.f = fixture.__enter__()
        cls.addClassCleanup(fixture.__exit__, None, None, None)

    def ask(self, question, **kwargs):
        return answers.ask(self.f.db, self.f.cfg, question, as_of="2025-06-01", **kwargs)

    def test_development_passages_and_dispositions(self):
        for task in cases.DEV[:-1]:
            with self.subTest(task=task.question):
                count = len(task.records)
                self.assertEqual(cases.scores(task, cases.run(self.f, task)), (count, count, count, 1))

    def test_synthesis(self):
        def conclusion(i):
            return " ".join(cases.run(self.f, cases.DEV[i])["conclusions"])
        self.assertIn("connects Kestrel to Osprey", conclusion(1))
        self.assertIn("APP-73", conclusion(5))
        self.assertIn("2025-05-05", conclusion(5))
        chain = cases.run(self.f, cases.DEV[6])
        current = next(c for c in chain["citations"] if "August" in c["quote"])
        self.assertIn(f"Use [{current['number']}]", conclusion(6))
        self.assertIn("2 percentage points below", conclusion(7))
        self.assertFalse(conclusion(8))
        self.assertFalse(conclusion(10))

    def test_scoped_edges_and_negation(self):
        restricted = self.ask(cases.DEV[5].question, source="confluence")
        self.assertEqual(restricted["outcome"], "partial")
        self.assertNotIn("APP-73", str(restricted))
        self.assertNotIn("gateway", str(restricted))
        self.assertFalse(reasoning.dependencies({"metadata": {}}, "Release no longer requires OPS-1."))

    def test_linked_acronym_passage_and_unverified_value(self):
        from tests.test_knowledge import EvidenceTests, page
        fixture = EvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.pages["70"] = page("70", "<p>River Response Limit (RRL)</p>")
        def check(body):
            fixture.pages["71"] = page("71", "<h2>Service</h2><p>General overview</p>" + body)
            self.assertEqual(fixture.sync("confluence", restart=True)["status"], "complete")
            return answers.ask(fixture.db, fixture.cfg, "What is RRL?", source="confluence")

        result = check("<li>River Response Limit is 12 minutes.</li><p>Except on holidays.</p>")
        value = next(c for c in result["citations"] if c["source_key"] == "71")
        self.assertIn("12 minutes", value["quote"])
        self.assertIn("Except on holidays", value["quote"])
        self.assertEqual(value["location"], "block 3 and 4")
        for text in ("<p>Unknown.</p>", "<p>River Response Limit pending.</p>",
                     "<p>River Response Limit is 12 minutes.</p><p>Except " + "holidays " * 80 + "</p>"):
            incomplete = check(text)
            self.assertNotEqual(incomplete["outcome"], "answer")
            self.assertTrue(incomplete["gaps"])

    def test_metric_collision(self):
        result = cases.run(self.f, cases.DEV[7])
        cites = result["citations"]
        rows = [self.f.hits(reference=c["reference"])[0] for c in cites]
        for c in cites:
            if c["kind"] == "issue":
                c["quote"] = c["quote"].replace("reliability", "adoption")
        conclusions, gaps, _ = reasoning.assess(cases.DEV[7].question,
                                                ["aspen", "pilot", "reliability"], rows, cites)
        self.assertFalse(conclusions)
        self.assertTrue(gaps)

    def test_model_leads_are_scoped_and_unverified(self):
        q = cases.DEV[-1].question
        with patch.object(question_terms, "suggest", return_value=["reimbursement"]) as suggest:
            self.assertFalse(self.ask(q)["citations"])
            self.ask("Which APP-99999?", assist=True)
            self.ask("What happened to Vesper?", assist=True)
            self.ask("Can Solstice proceed?", assist=True)
            suggest.assert_not_called()
            response = self.ask(q, assist=True)
            self.assertEqual(response["outcome"], "insufficient")
            self.assertFalse(response["conclusions"])
            self.assertIn("unconfirmed", str(response["gaps"]))
            self.assertEqual([c["source_key"] for c in response["citations"]], ["59"])
            self.assertFalse(self.ask(q, assist=True, project="OTHER")["citations"])
            self.assertFalse(self.ask(q)["citations"])

    def test_request_bounds_and_no_external_traffic(self):
        local = "http://127.0.0.1:11434/v1/chat/completions"
        cfg = {"model": {"name": "trial", "endpoint": local}}
        with patch("requests.Session") as session:
            for host in ("external.example", "127.0.0.1@example.org", "127.0.0.1.example.org"):
                cfg["model"]["endpoint"] = local.replace("127.0.0.1", host)
                self.assertEqual(question_terms.suggest(cfg, "test"), [])
            session.assert_not_called()
            cfg["model"]["endpoint"] = local
            client = session.return_value.__enter__.return_value
            response = client.post.return_value.__enter__.return_value
            response.status_code = 200
            response.raw.read.return_value = json.dumps(
                {"choices": [{"message": {"content": "refund reimbursement"}}]}).encode()
            self.assertEqual(question_terms.suggest(cfg, "test"), ["refund", "reimbursement"])
            self.assertFalse(client.trust_env)
            options = client.post.call_args.kwargs
            self.assertFalse(options["allow_redirects"])
            self.assertEqual(options["json"]["messages"][-1]["content"], "test")
            response.status_code = 307
            self.assertFalse(question_terms.suggest(cfg, "test"))
            response.status_code = 200
            for value in (b"{}", b"broken", b"x"*8193, b'{"choices":[{"message":null}]}'):
                response.raw.read.return_value = value
                self.assertFalse(question_terms.suggest(cfg, "test"))
            client.post.side_effect = requests.Timeout()
            self.assertFalse(question_terms.suggest(cfg, "test"))

    def test_seeded_pilot_integrity(self):
        with stress.sample(*stress.PILOT) as (f, tasks):
            for task in tasks:
                response = cases.run(f, task)
                for c in response["citations"]:
                    exact, = f.hits(reference=c["reference"])
                    self.assertEqual(c["source_key"], exact["source_key"])
                if task.outcome != "answer":
                    self.assertFalse(response["conclusions"])
