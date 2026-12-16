"""CLI journeys with isolated fake Jira, Confluence and drafting endpoint."""
from pathlib import Path

from tests.test_cli_end_to_end import CliTestCase


class Journeys(CliTestCase):
    def test_operate_without_model(self):
        start = len(self.jira.calls)
        self.run_pm("report", "--facts", "--audience", "leadership", "--json")
        self.run_pm("brief", "--facts", "--for", "Board")
        self.assertFalse([c for c in self.jira.calls[start:] if "chat/completions" in c[1]])
        for pattern in ("weekly_report.*md", "brief_.*md"):
            text = self.read_output(pattern)
            self.assertIn("Factual view", text)
            self.assertNotIn("Generated narrative for review", text)
        self.assertIn("Current delivery", self.read_output("weekly_report.*json"))

    def test_endpoint_unavailable(self):
        config = Path(self.dir, "config.yaml")
        config.write_text(config.read_text(encoding="utf8").replace("/v1/chat/completions", "/missing-model"),
                          encoding="utf8")
        start = len(self.jira.calls)
        self.run_pm("report", "--audience", "leadership")
        self.assertEqual(len([c for c in self.jira.calls[start:] if "missing-model" in c[1]]), 1)
        text = self.read_output("weekly_report.*md")
        self.assertIn("Factual fallback", text)
        self.assertIn("Current delivery", text)
        self.assertNotIn("missing-model", text)

    def test_reopen_private_meeting(self):
        self.run_pm("note", "Private supplier reminder", "--follow-up")
        self.run_pm("brief", "--for", "Board", "--facts", "--note", "1", "--save-private", "board")
        self.assertNotIn("Private supplier", self.read_output("brief_.*md"))
        path = Path(self.dir, "private", "saved-board.json")
        self.assertNotIn("supplier", path.read_text())
        original = Path(self.dir, "briefs", "board.json").read_bytes()
        text = self.run_pm("brief", "--reopen", "board")
        self.assertIn("Private supplier reminder", text)
        self.assertIn("Collected documents", text)
        self.assertEqual(Path(self.dir, "briefs", "board.json").read_bytes(), original)
        self.run_pm("knowledge", "forget", "board", "--yes")
        self.assertFalse(path.exists())

    def test_scope_histories_are_independent(self):
        self.run_pm("brief", "--for", "Planning", "--facts")
        folder = Path(self.dir, "briefs")
        primary = (folder / "planning.json").read_bytes()
        self.run_pm("brief", "--for", "Planning", "--facts", "-w", "SDX")
        alternate, = folder.glob("planning.json.*")
        self.assertEqual((folder / "planning.json").read_bytes(), primary)
        self.assertIn("SDX", alternate.read_text(encoding="utf8"))
        self.assertNotIn("ITK", alternate.read_text(encoding="utf8"))
        self.assertNotIn("First meeting", self.run_pm("brief", "--for", "Planning", "--facts", "-w", "SDX"))
