import unittest

from commands import publish


class MarkdownTests(unittest.TestCase):
    def test_headings_lists_and_paragraphs(self):
        html = publish.markdown_to_storage(
            "# Title\n\n## Section\n\n- one\n- two\n\nA paragraph.\n")
        self.assertIn("<h1>Title</h1>", html)
        self.assertIn("<h2>Section</h2>", html)
        self.assertIn("<li>one</li>", html)
        self.assertIn("<p>A paragraph.</p>", html)

    def test_escapes_html(self):
        html = publish.markdown_to_storage("# <script>")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)


class DeliveryTests(unittest.TestCase):
    def test_timeout_keeps_reviewed_file_and_hides_the_webhook(self):
        from argparse import Namespace
        from contextlib import redirect_stdout
        import io
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import requests

        webhook = "https://example.invalid/private-url?sig=private-value"
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as out:
            cfg = dict(state=dict(local_path=folder), jira={},
                       publish=dict(teams=dict(enabled=True, webhook=webhook)))
            path = Path(folder) / "director update.md"
            text = "# Juniper\n\nRouting decision pending."
            path.write_text(text, encoding="utf-8")
            args = Namespace(file=str(path), yes=True)
            with patch("core.sources.send", side_effect=requests.Timeout(webhook)) as send:
                with self.assertRaisesRegex(SystemExit, "saved file remains available") as failure:
                    publish.publish_file(cfg, args, str(path), prepared=text)
                self.assertEqual(send.call_count, 1)
                self.assertEqual(send.call_args.args[:2], ("POST", webhook))
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            with patch("core.sources.send") as send:
                send.return_value.content = b""
                publish.run(cfg, args)
                self.assertEqual(send.call_count, 1)
                self.assertIn(text, send.call_args.kwargs["json"]["text"])
            audit = (Path(folder) / "write-log.jsonl").read_text(encoding="utf-8")
            self.assertEqual([json.loads(line)["ok"] for line in audit.splitlines()], [False, True])
            self.assertNotRegex(audit + out.getvalue() + str(failure.exception), "private-url|private-value")
