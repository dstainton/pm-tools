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
