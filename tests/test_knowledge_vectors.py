"""Focused regression for inventories beyond the old hybrid ranking limits."""
import unittest
from unittest.mock import patch

from core import answers, knowledge, knowledge_vectors
from tests import test_knowledge as fx
from tests.knowledge_challenges import DEV


def populate(f):
    # Place the existing reimbursement example after both old cutoffs in
    # M3 identity order, independently of traversal or similarity scores.
    def identity(key):
        return knowledge.digest(["confluence", f.cfg["confluence"]["base_url"], "page", key])

    keys = sorted(map(str, range(2000, 2540)), key=identity)
    f.pages.clear()
    for key in keys:
        f.pages[key] = fx.page(key, f"<p>Operations handbook section {key} covers outage drills.</p>")
    f.pages[keys[-1]] = fx.page(keys[-1], "<p>Submit a reimbursement request through the expenses portal.</p>")
    return keys[-1]


def refresh(f):
    def inventory(cfg, space, start, limit, **kwargs):
        rows = list(f.pages.values())
        return rows[start:start+limit], start + limit < len(rows)

    with patch("core.sources.list_confluence_inventory", side_effect=inventory):
        state = f.sync("confluence", pages=50)
        assert state["status"] == "complete", state


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.f = fx.EvidenceTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.question = DEV[-1].question
        self.sent = []

    def encode(self, cfg, texts):
        self.sent.extend(texts)
        return [[1, 0] if t == self.question or "reimbursement" in t else [0, 1] for t in texts]

    def ask(self, db, **scope):
        with patch.object(knowledge_vectors, "encode", new=self.encode):
            return answers.ask(db, self.f.cfg, self.question, retrieval="hybrid", **scope)

    def test_large_scan_reopen_refresh_replace_and_purge(self):
        f = self.f
        key = populate(f)
        refresh(f)
        first = self.ask(f.db, source="confluence")
        self.assertEqual(first["citations"][0]["source_key"], key)
        self.assertEqual(len(self.sent), 541)
        self.sent.clear()
        refresh(f)
        with knowledge.connect(f.cfg) as db:
            self.assertEqual(self.ask(db, source="confluence")["citations"][0]["source_key"], key)
        self.assertEqual(self.sent, [self.question])
        old = first["citations"][0]["reference"]
        f.pages[key] = fx.page(key, "<p>Updated reimbursement procedure</p>", version={"number": 2})
        refresh(f)
        self.assertFalse(f.db.execute("SELECT 1 FROM evidence_vectors WHERE reference=?", (old,)).fetchone())
        self.sent.clear()
        self.ask(f.db, source="confluence")
        self.assertEqual(len(self.sent), 2)
        self.assertIn("Updated", self.sent[-1])
        f.sync()
        self.ask(f.db, source="jira")
        knowledge.purge(f.db, ["confluence"])
        self.assertEqual(f.db.execute("SELECT count(*) FROM evidence_vectors").fetchone()[0], 3)
        knowledge.purge(f.db)
        self.assertFalse(f.db.execute("SELECT 1 FROM evidence_vectors").fetchone())

    def test_model_change_and_scope_withholding(self):
        f = self.f
        f.sync()
        self.ask(f.db, source="jira")
        f.cfg["classification"] = dict(model="different")
        self.sent.clear()
        self.ask(f.db, source="jira")
        self.assertEqual(len(self.sent), 4)
        self.sent.clear()
        self.assertFalse(self.ask(f.db, source="jira", project="OTHER")["citations"])
        f.cfg["jira"]["email"] = "other"
        self.assertFalse(self.ask(f.db, source="jira")["citations"])
        self.assertFalse(self.sent)

    def test_purge_while_embedding_cannot_restore_derivatives(self):
        f = self.f
        f.sync()

        def revoke(cfg, batch):
            if batch != [self.question]:
                knowledge.purge(f.db)
            return self.encode(cfg, batch)

        with patch.object(knowledge_vectors, "encode", new=revoke):
            result = answers.ask(f.db, f.cfg, self.question, source="jira", retrieval="hybrid")
        self.assertFalse(result["citations"])
        self.assertFalse(f.db.execute("SELECT 1 FROM evidence_vectors").fetchone())
