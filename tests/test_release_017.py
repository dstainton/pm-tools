"""Exercise the 0.16 profile and scan boundary on every supported CI platform."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

import yaml

import pm
from commands import inbox, update
from core import config, knowledge
from tests.test_corrective import Case, test_file_sources


class ReleaseUpgrade(Case):
    @patch.dict(os.environ, {"SYNTHETIC_RELEASE_TOKEN": "test-credential"})
    def test_keep_choices_and_reverify_remote_sources(self):
        library = tempfile.TemporaryDirectory()
        self.addCleanup(library.cleanup)
        plans = Path(library.name, "OneDrive - Example", "Approved plans")
        plans.mkdir(parents=True)
        (plans / "Review.txt").write_text("Orchid plan", encoding="utf-8")
        path = self.f.path / "config.yaml"
        profile = dict(self.cfg, config_version=7, knowledge=dict(allow_embeddings=False),
                       model=dict(name="Qwen3.5-4B-FLM", temperature=0.37, enable_thinking=False,
                                  endpoint="http://127.0.0.1:13305/v1/chat/completions"),
                       file_roots=[test_file_sources.root(plans)])
        for key in ("jira", "confluence"):
            profile[key] = dict(profile[key], api_token="${ENV:SYNTHETIC_RELEASE_TOKEN}")
        path.write_text("# Keep this profile\n" + yaml.safe_dump(profile, sort_keys=False), encoding="utf-8")
        original = path.read_bytes()
        self.cfg = config.load_config(str(path))
        with redirect_stdout(StringIO()), patch("requests.Session.request", side_effect=AssertionError):
            for source in ("jira", "confluence", "files:Plans"):
                self.assertEqual(knowledge.sync(self.db, self.cfg, source)["status"], "complete")
            self.run_cli("ask", "Orchid", "--source", "jira", "--lexical", "--save", "planning")
            args = pm.build_parser().parse_args(["note", "--follow-up", "--review", "2030-03-01",
                                                 "--due", "2030-03-08", "Check the route"])
            inbox.run_note(self.cfg, args)
            private = [self.f.path / "inbox.json", self.f.path / "private" / "saved-planning.json"]
            saved = [item.read_bytes() for item in private]

            # Reproduce the previous remote fingerprint on the same account.
            with self.db:
                for source in ("jira", "confluence"):
                    keys = [source, "products", "workstreams", "membership", "queries", "_queries"]
                    if source == "confluence":
                        keys += ["registers", "jira"]
                    prior = knowledge.digest([2, {key: self.cfg.get(key) for key in keys}])
                    self.db.execute("UPDATE scans SET boundary=? WHERE source=?", (prior, source))
            update.upgrade_config(str(path), dry_run=True)
            self.assertEqual(path.read_bytes(), original)
            update.upgrade_config(str(path))
            text = path.read_text(encoding="utf-8")
            self.assertIn("# Keep this profile", text)
            self.assertNotIn("test-credential", text)
            updated = yaml.safe_load(text)
            for key, value in profile["model"].items():
                self.assertEqual(updated["model"][key], value)
            self.assertFalse(updated["model"]["server_sampling"])
            self.assertFalse(updated["knowledge"]["allow_embeddings"])
            self.cfg = config.load_config(str(path))
            for source in ("jira", "confluence"):
                result = knowledge.retrieve(self.db, self.cfg, "Orchid", source=source)
                self.assertEqual(result["coverage"][source]["status"], "settings changed")
                self.assertFalse(result["results"])
            self.assertFalse(self.run_cli("resume", "planning")["citations"])
            for source in ("jira", "confluence", "files:Plans"):
                self.assertEqual(knowledge.sync(self.db, self.cfg, source)["status"], "complete")
                self.assertTrue(knowledge.retrieve(self.db, self.cfg, "Orchid", source=source)["results"])
            self.assertTrue(self.run_cli("resume", "planning")["citations"])
            self.assertEqual([item.read_bytes() for item in private], saved)
            self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
