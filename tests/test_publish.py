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
                send.return_value = reply("1")
                publish.run(cfg, args)
                self.assertEqual(send.call_count, 1)
                self.assertIn(text, send.call_args.kwargs["json"]["text"])
            audit = (Path(folder) / "write-log.jsonl").read_text(encoding="utf-8")
            self.assertEqual([json.loads(line)["ok"] for line in audit.splitlines()], [False, True])
            self.assertNotRegex(audit + out.getvalue() + str(failure.exception), "private-url|private-value")


class ReviewedDelivery(unittest.TestCase):
    def setUp(self):
        from argparse import Namespace
        import io
        from contextlib import redirect_stdout
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name, "review.md")
        self.path.write_text("# Weekly")
        self.cfg = dict(state=dict(local_path=tmp.name), jira=dict(email="jira", api_token="jira-secret"),
                        confluence=dict(base_url="https://wiki.invalid/wiki", email="wiki", api_token="wiki-secret"),
                        publish=dict(confluence=dict(space="APP", parent_page="Parent"),
                                     teams=dict(webhook="https://example.invalid/hook-secret")))
        self.args = Namespace(file=self.path, yes=True)
        self.page = dict(id="18", version=dict(number=4), title="Weekly", space=dict(key="APP"))
        self.out = io.StringIO()
        def start(ctx):
            self.addCleanup(ctx.__exit__, None, None, None)
            return ctx.__enter__()
        start(redirect_stdout(self.out))
        self.get = start(patch("commands.publish.requests.get"))
        self.send = start(patch("core.sources.send"))
        self.get.return_value.status_code = 200
        self.get.return_value.json.return_value = dict(results=[self.page])
        self.send.return_value = self.responses()[0]

    def deliver(self):
        publish.publish_file(self.cfg, self.args, self.path, labels=["weekly"])

    def test_distinct_identity_label_and_partial_audit(self):
        import json
        import requests
        from unittest.mock import Mock
        self.send.side_effect = [self.send.return_value, requests.HTTPError("wiki-secret", response=Mock(status_code=403))]
        with self.assertRaises(SystemExit) as error:
            self.deliver()
        for call in [self.get.call_args, *self.send.call_args_list]:
            self.assertEqual(call.kwargs["auth"], ("wiki", "wiki-secret"))
        self.assertEqual(self.send.call_count, 2)
        audit = self.path.with_name("write-log.jsonl").read_text()
        rows = list(map(json.loads, audit.splitlines()))
        self.assertEqual([(r["kind"], r["outcome"]) for r in rows],
                         [("publish-confluence", "success"), ("publish-confluence-label", "failure")])
        self.assertIn("Would POST /wiki/rest/api/content/18/label", self.out.getvalue())
        self.assertNotIn("-secret", audit + str(error.exception) + self.out.getvalue())
        self.assertEqual(self.path.read_text(), "# Weekly")

    def test_unresolved_page_or_parent_stops_all_writes(self):
        import requests
        for response in ({}, {"results": None}, {"results": [], "_links": {"next": "more"}},
                         {"results": [self.page]*2}, {"results": [{}]}, {"results": [], "size": 1},
                         {"results": [dict(self.page, title="Other")]}, {"results": []},
                         requests.Timeout(), requests.HTTPError()):
            self.get.return_value.json.side_effect = [response, response]
            with self.subTest(response=response), self.assertRaises(SystemExit):
                self.deliver()
            self.send.assert_not_called()

    def test_parent_binding_and_cancel(self):
        from unittest.mock import patch
        self.get.return_value.json.side_effect = [{"results": []}, {"results": [dict(self.page, title="Parent")]}]
        self.send.side_effect = [reply(dict(self.page, id="20", type="page", version={"number": 1},
                                            metadata={"labels": self.responses()[1].json()})), reply("1")]
        self.deliver()
        self.assertEqual(self.send.call_args_list[0].kwargs["json"]["ancestors"], [{"id": "18"}])
        self.assertIsNone(self.send.call_args.kwargs["auth"])
        self.args.yes = False
        self.cfg["publish"].pop("confluence")
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value="n") as prompt:
            publish.run(self.cfg, self.args)
        self.assertIn("Teams", prompt.call_args.args[0])
        self.assertNotIn("Jira", prompt.call_args.args[0])
        self.assertEqual(self.send.call_count, 2)

    def test_uncertain_identity_and_changed_review(self):
        from unittest.mock import patch
        self.send.return_value = reply({"id": "19"})
        with self.assertRaisesRegex(SystemExit, "uncertain"):
            self.deliver()
        self.assertEqual(self.send.call_count, 1)
        self.send.reset_mock()
        with patch("core.writes.should_write", side_effect=lambda *a, **k: self.path.write_text("changed")):
            with self.assertRaisesRegex(SystemExit, "changed"):
                self.deliver()
        self.send.assert_not_called()

    def test_no_parent_fallback_or_follow_after_denial(self):
        import requests
        from unittest.mock import Mock
        denied = requests.HTTPError("wiki-secret", response=Mock(status_code=403))
        for failure in (denied, requests.Timeout(), {"results": [self.page, self.page]}):
            self.get.return_value.json.side_effect = [{"results": []}, failure]
            with self.assertRaisesRegex(SystemExit, "Nothing sent"):
                self.deliver()
            self.send.assert_not_called()
        self.get.return_value.json.side_effect = None
        self.send.side_effect = denied
        with self.assertRaisesRegex(SystemExit, "failure"):
            self.deliver()
        self.assertEqual(self.send.call_count, 1)

    def test_successful_page_labels_and_webhook(self):
        import json
        self.send.side_effect = self.responses()
        self.deliver()
        self.assertEqual([c.args[0] for c in self.send.call_args_list], ["PUT", "POST", "POST"])
        self.assertEqual(self.send.call_args_list[0].kwargs["json"]["version"], {"number": 5})
        self.assertIsNone(self.send.call_args.kwargs["auth"])
        audit = self.path.with_name("write-log.jsonl").read_text()
        self.assertEqual([json.loads(row)["outcome"] for row in audit.splitlines()], ["success"]*3)
        self.assertNotIn("-secret", self.out.getvalue() + audit)

    def test_response_contracts(self):
        import json
        for index, response, outcome in [
                (1, reply("<html>sign-in private</html>", mime="text/html"), "uncertain"),
                (1, reply({}), "uncertain"),
                (1, reply({"results": [{"prefix": "my", "name": "weekly"}]}), "uncertain"),
                (1, reply({"results": [], "size": 0}), "uncertain"),
                (1, reply({"errors": ["private"]}), "failure"),
                (2, reply("Microsoft Teams endpoint returned HTTP error 429 private"), "failure"),
                (2, reply({"error": {"message": "private"}}), "failure"),
                (2, reply("", 202), "accepted"),
                (2, reply(""), "uncertain"),
                (2, reply({"ok": True}), "uncertain"),
                (0, reply(dict(self.page, type="page")), "uncertain"),
                (0, reply({"id": "18"}), "uncertain")]:
            with self.subTest(index=index, status=response.status_code, body=response.content):
                self.send.reset_mock()
                responses = self.responses()
                responses[index] = response
                self.send.side_effect = responses
                with self.assertRaisesRegex(SystemExit, outcome) as error:
                    self.deliver()
                self.assertEqual(self.send.call_count, index + 1)
                audit = self.path.with_name("write-log.jsonl").read_text()
                rows = [json.loads(line) for line in audit.splitlines()][-index-1:]
                self.assertEqual([r["outcome"] for r in rows], ["success"] * index + [outcome])
                self.assertFalse(rows[-1]["ok"])
                self.assertNotRegex(self.out.getvalue() + audit + str(error.exception), "private|-secret")
                self.assertEqual(self.path.read_text(), "# Weekly")

    def responses(self):
        return [reply(dict(self.page, type="page", status="current", version={"number": 5})),
                reply(dict(results=[dict(prefix="global", name="weekly", id="12")], size=1)),
                reply("1")]

    def test_local_validation(self):
        from unittest.mock import patch
        for url in ("pending-configuration", "http://example.invalid/hook", "https://bad:99999/x",
                    "https://host.invalid/pending-configuration", "https://name:secret@host.invalid/key",
                    "https://host.invalid/", "https://host.invalid/one two", "https://host.invalid/x#token"):
            self.cfg["publish"]["teams"]["webhook"] = url
            with self.subTest(url=url), patch("core.writes.should_write", return_value=False) as approve:
                with self.assertRaises(SystemExit) as error:
                    self.deliver()
                self.assertNotIn(url, str(error.exception))
                self.get.assert_not_called()
                approve.assert_not_called()
                self.send.assert_not_called()


def reply(body, status=200, mime=None):
    import json
    import requests
    response = requests.Response()
    response.status_code = status
    plain = isinstance(body, str)
    response.headers["Content-Type"] = mime or ("text/plain" if plain else "application/json")
    response._content = (body if plain else json.dumps(body)).encode()
    return response


class ReplayTests(unittest.TestCase):
    def test_webhook_with_read_like_path_must_never_retry(self):
        import requests
        from unittest.mock import patch
        from core import writes
        action = publish.teams_action({"webhook": "https://example.invalid/rest/api/3/search/jql"},
                                      "Heading", "Body")
        with patch("core.sources.requests.post", return_value=reply("busy", 429)) as post, \
                patch("core.http.time.sleep") as wait, self.assertRaises(requests.HTTPError):
            try:
                writes.send_action({}, action)
            finally:
                self.assertEqual(post.call_count, 1)
                wait.assert_not_called()
