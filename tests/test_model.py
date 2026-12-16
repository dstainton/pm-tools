import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from core import model
from commands import doctor, review


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise model.requests.HTTPError("boom")

    def json(self):
        return self._payload


def cfg(**overrides):
    data = {
        "endpoint": "http://127.0.0.1:8080/v1/chat/completions",
        "name": "qwen-local",
        "temperature": 0.4,
        "json_temperature": 0.2,
        "top_p": 0.8,
        "top_k": 20,
        "presence_penalty": 1.5,
        "max_tokens": 2048,
        "timeout": 30,
        "enable_thinking": False,
    }
    data.update(overrides)
    return data


class ThinkingStripTests(unittest.TestCase):
    def test_think_block_is_removed(self):
        raw = "<think>I will list the tickets.</think>\n[{\"key\":\"APS-1\"}]"
        self.assertEqual(model.strip_thinking(raw), '[{"key":"APS-1"}]')

    def test_unclosed_tags_are_dropped(self):
        self.assertEqual(model.strip_thinking("<think>oops"), "oops")

    def test_message_text_prefers_content_over_reasoning(self):
        payload = {"choices": [{"message": {
            "content": "<think>plan</think>\n### What changed since last week\n- None.",
            "reasoning_content": "do not use this",
        }}]}
        self.assertTrue(model.message_text(payload).startswith("### What changed"))
        self.assertNotIn("plan", model.message_text(payload))

    def test_multipart_content_is_joined(self):
        payload = {"choices": [{"message": {
            "content": [{"type": "text", "text": "hello "},
                        {"type": "text", "text": "world"}],
        }}]}
        self.assertEqual(model.message_text(payload), "hello world")


class PayloadTests(unittest.TestCase):
    def test_thinking_is_off_and_no_think_is_prefixed(self):
        payload = model.build_payload(cfg(), "sys", "hello")
        self.assertEqual(payload["chat_template_kwargs"],
                         {"enable_thinking": False, "preserve_thinking": False})
        self.assertEqual(payload["messages"][1]["content"], "/no_think\nhello")
        self.assertEqual(payload["temperature"], 0.4)
        self.assertEqual(payload["top_p"], 0.8)
        self.assertEqual(payload["top_k"], 20)
        self.assertEqual(payload["presence_penalty"], 1.5)

    def test_thinking_can_be_turned_on(self):
        payload = model.build_payload(cfg(enable_thinking=True), "sys", "hello")
        self.assertTrue(payload["chat_template_kwargs"]["enable_thinking"])
        self.assertEqual(payload["messages"][1]["content"], "hello")

    def test_json_calls_use_the_cooler_temperature(self):
        reply = {"choices": [{"message": {"content": "[]"}}]}
        with patch("core.model.requests.Session.post",
                   return_value=FakeResponse(reply)) as post:
            model.call_model_json(cfg(), "sys", "[]")
        self.assertEqual(post.call_args.kwargs["json"]["temperature"], 0.2)

    def test_a_blank_api_key_sends_no_authorization_header(self):
        reply = {"choices": [{"message": {"content": "hello"}}]}
        with patch("core.model.requests.Session.post",
                   return_value=FakeResponse(reply)) as post:
            model.call_model(cfg(api_key=""), "sys", "user", use_cache=False)
        self.assertNotIn("Authorization", post.call_args.kwargs["headers"])

    def test_api_key_is_sent_as_a_bearer_token(self):
        reply = {"choices": [{"message": {"content": "hello"}}]}
        with patch("core.model.requests.Session.post",
                   return_value=FakeResponse(reply)) as post:
            model.call_model(cfg(api_key="secret"), "sys", "user", use_cache=False)
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"], "Bearer secret")


class JsonParseTests(unittest.TestCase):
    def _parse(self, content):
        reply = {"choices": [{"message": {"content": content}}]}
        with patch("core.model.requests.Session.post", return_value=FakeResponse(reply)):
            return model.call_model_json(cfg(), "sys", "body")

    def test_plain_array(self):
        data, err = self._parse('[{"key":"APS-1"}]')
        self.assertIsNone(err)
        self.assertEqual(data[0]["key"], "APS-1")

    def test_array_hidden_in_a_think_block_and_prose(self):
        data, err = self._parse(
            "<think>flag the vague one</think>\n"
            "Here you go:\n"
            '```json\n[{"key":"APS-11","problem":"vague"}]\n```\n')
        self.assertIsNone(err)
        self.assertEqual(data[0]["key"], "APS-11")

    def test_a_single_object_is_wrapped(self):
        data, err = self._parse('{"key":"APS-11","problem":"vague"}')
        self.assertIsNone(err)
        self.assertEqual(data[0]["key"], "APS-11")

    def test_brackets_inside_a_string_do_not_cut_the_array(self):
        data, err = self._parse(
            '[{"key":"APS-1","problem":"title is [WIP] still"}]')
        self.assertIsNone(err)
        self.assertEqual(data[0]["problem"], "title is [WIP] still")

    def test_empty_reply_is_an_error(self):
        data, err = self._parse("<think>still thinking</think>")
        self.assertIsNone(data)
        self.assertIn("empty", err.lower())


class ReportPromptTests(unittest.TestCase):
    def test_all_seven_headings_are_in_the_system_prompt(self):
        text = model.REPORT_SYSTEM_PROMPT.format(audience="directors")
        for heading in model.REPORT_HEADINGS:
            self.assertIn(f"### {heading}", text)

    def test_material_is_capped_so_the_prompt_stays_short(self):
        items = [{"ref": f"SDX-J{i}", "source": "Jira",
                  "title": f"Item {i}", "detail": "x" * 400}
                 for i in range(50)]
        block = model.build_material(items, max_items=40, detail_limit=180)
        self.assertIn("+10 more items omitted", block)
        self.assertLess(len(block), 40 * 250)

    def test_report_user_message_ends_with_the_write_now_line(self):
        with patch("core.model.call_model", return_value="ok") as call:
            model.infer_report_section(
                cfg(), "directors",
                {"name": "Secure Data Exchange", "abbrev": "SDX"},
                [{"ref": "SDX-J1", "source": "Jira",
                  "title": "APS-10: Publish", "detail": "In Review"}],
                "(First run for this workstream — no previous week to compare.)")
        user = call.call_args.args[2]
        self.assertTrue(user.endswith(model.REPORT_USER_TAIL))
        self.assertIn("CHANGE SUMMARY:", user)
        system = call.call_args.args[1]
        self.assertIn("directors", system)
        self.assertIn("/no_think", model._with_no_think(cfg(), user))


class ReviewPromptTests(unittest.TestCase):
    def test_titles_prompt_has_a_worked_example_and_the_schema(self):
        self.assertIn("JSON array", review.TITLES_PROMPT)
        self.assertIn('"key"', review.TITLES_PROMPT)
        self.assertIn("APS-11", review.TITLES_PROMPT)
        self.assertIn("[]", review.TITLES_PROMPT)

    def test_criteria_prompt_has_a_worked_example_and_the_schema(self):
        self.assertIn("JSON array", review.CRITERIA_PROMPT)
        self.assertIn('"missing"', review.CRITERIA_PROMPT)
        self.assertIn("APS-20", review.CRITERIA_PROMPT)

    def test_user_input_puts_the_output_cue_last(self):
        issues = [{"key": "APS-1", "summary": "Do the thing",
                   "acceptance_criteria": "", "description": "n/a"}]
        titles = review.build_titles_input(issues)
        self.assertTrue(titles.endswith(review.TITLES_USER_TAIL))
        self.assertLess(titles.find("APS-1"), titles.find(review.TITLES_USER_TAIL))

        criteria = review.build_criteria_input(issues)
        self.assertTrue(criteria.endswith(review.CRITERIA_USER_TAIL))
        # Long descriptions are trimmed so the instruction is not buried.
        long = [{"key": "APS-2", "summary": "Story",
                 "acceptance_criteria": "", "description": "word " * 200}]
        trimmed = review.build_criteria_input(long)
        self.assertLess(len(trimmed), 800)


class LocalCompatibilityTests(unittest.TestCase):
    def test_qwen4_chat_and_structured_pm_tasks(self):
        for port, option, value in [(13305, "enable_thinking", False), (11434, "reasoning_effort", "off"),
                                    (8080, "chat_template_kwargs", {"enable_thinking": False})]:
            settings = cfg(name="Qwen4-35B-A3B-GGUF", server_sampling=True,
                           endpoint=f"http://127.0.0.1:{port}/v1/chat/completions")
            response = FakeResponse({"choices": [{"message": {
                "reasoning_content": "private", "content": '[{"summary":"Pilot approved"}]'}}]})
            with patch("core.model.requests.Session.post", return_value=response) as post:
                data, error = model.call_model_json(settings, "Summarize this decision", "Pilot approved")
                self.assertIsNone(error)
                self.assertEqual(data[0]["summary"], "Pilot approved")
                body = post.call_args.kwargs["json"]
                self.assertEqual(body[option], value)
                self.assertEqual(body["messages"][1]["content"], "Pilot approved")
                for field in ("temperature", "top_k", "top_p", "presence_penalty"):
                    self.assertNotIn(field, body)
                self.assertEqual(body["max_tokens"], 2048)

    def test_thinking_requests_by_provider_and_family(self):
        for port, name, field, off, on in (
                (11434, "qwen4:35b-a3b", "reasoning_effort", "off", "high"),
                (11434, "qwen3.5:2b", "reasoning_effort", "none", "high"),
                (13305, "Qwen4-35B-A3B-GGUF", "enable_thinking", False, True),
                (13305, "Qwen3.5-4B-FLM", "enable_thinking", False, True),
                (52625, "qwen4-lowmem:35b-a3b", "reasoning_effort", "none", "high"),
                (8080, "Qwen4-35B-A3B-GGUF", "chat_template_kwargs",
                 {"enable_thinking": False}, {"enable_thinking": True})):
            for enabled, value in [(True, on), (False, off)]:
                with self.subTest(port=port, name=name, enabled=enabled):
                    settings = cfg(endpoint=f"http://127.0.0.1:{port}/v1/chat/completions",
                                   name=name, enable_thinking=enabled)
                    body = model.build_payload(settings, "system", "Pilot approved")
                    controls = {"enable_thinking", "reasoning_effort", "chat_template_kwargs"}
                    self.assertEqual(controls.intersection(body), {field})
                    self.assertEqual(body[field], value)
                    self.assertEqual(body["messages"][1]["content"], "Pilot approved")
                    self.assertEqual(body["temperature"], settings["temperature"])

    def test_loopback_chat_and_doctor_ignore_proxies_and_netrc(self):
        proxy = "http://proxy.invalid:8181"
        env = dict(http_proxy=proxy, HTTP_PROXY=proxy, https_proxy=proxy, HTTPS_PROXY=proxy,
                   ALL_PROXY=proxy, no_proxy="", NO_PROXY="")
        reply = model.requests.Response()
        reply.status_code = 200
        reply._content = b'{"choices":[{"message":{"content":"pong","reasoning_content":"hidden"}}]}'
        with patch.dict(os.environ, env), patch("requests.sessions.get_netrc_auth",
                                                return_value=("unrelated", "password")) as netrc, \
                patch("requests.adapters.HTTPAdapter.send", return_value=reply) as send:
            for host in ("127.0.0.1", "localhost", "[::1]", "127.0.0.2", "[::ffff:127.0.0.1]"):
                endpoint = f"http://{host}:11434/v1/chat/completions"
                settings = cfg(name="qwen4:35b-a3b", endpoint=endpoint, timeout=60)
                with redirect_stdout(io.StringIO()) as output:
                    doctor._check_model(dict(model=settings))
                self.assertIn("thinking requested off (unverified)", output.getvalue())
                self.assertFalse(send.call_args.kwargs["proxies"])
                self.assertEqual(send.call_args.kwargs["timeout"], 30)
                request = send.call_args.args[0]
                self.assertEqual(request.url, endpoint)
                self.assertNotIn("Authorization", request.headers)
                self.assertIn(b'"off"', request.body)
                settings["api_key"] = "approved-key"
                self.assertEqual(model.call_model(settings, "system", "user"), "pong")
                self.assertEqual(send.call_args.args[0].headers["Authorization"], "Bearer approved-key")
                self.assertFalse(send.call_args.kwargs["proxies"])
                self.assertEqual(send.call_args.kwargs["timeout"], 60)
            netrc.assert_not_called()
            self.assertFalse(model._loopback("https://127.0.0.1.example/v1/chat/completions"))

    def test_loopback_redirect_and_timeout_leave_drafting_factual(self):
        for response in (model.requests.Timeout(), model.requests.Response()):
            if isinstance(response, model.requests.Response):
                response.status_code = 307
                response.headers["Location"] = "https://other.invalid/chat"
                response._content = b""
            settings = cfg(_optional=True)
            with patch("requests.adapters.HTTPAdapter.send", side_effect=[response]) as send:
                self.assertEqual(model.call_model(settings, "system", "user"), "")
                self.assertTrue(settings["_unavailable"])
                self.assertEqual(send.call_count, 1)

    def test_disabled_chat_and_incomplete_replies(self):
        settings = cfg(endpoint="", name="")
        with patch("core.model.requests.Session.post") as post:
            self.assertTrue(model.facts_only(model.optional_drafting(dict(model=settings), None)))
            self.assertIn("model is off", model.call_model(settings, "Summary", "Pilot"))
            post.assert_not_called()
        for reason, text in [("length", "partial"), ("stop", "<think>unfinished")]:
            self.assertFalse(model.message_text(dict(choices=[dict(finish_reason=reason, message=dict(content=text))])))

    def test_cache_separates_server_and_request_controls(self):
        from core import model_cache
        def key(**kwargs):
            return model_cache.make_key(cfg(**kwargs), "system", "body", 0.4)
        self.assertEqual(len({key(), key(endpoint="other"), key(api_key="a"),
                              key(server_sampling=True), key(no_think_suffix=False)}), 5)

    def test_qwen4_does_not_reuse_replies_from_older_thinking_controls(self):
        from core import model_cache
        with patch.object(model_cache, "cache_key") as key:
            for name, version in [("qwen4:35b-a3b", "model-v3"), ("Qwen3.5-4B-FLM", "model-v2")]:
                model_cache.make_key(cfg(name=name), "system", "body", 0.4)
                self.assertEqual(key.call_args.args[0], version)

    def test_flm_single_input_and_batch_contract(self):
        from core import knowledge_vectors
        settings = dict(model="embed-gemma-300m-FLM", endpoint="http://127.0.0.1:13305/v1/embeddings")
        with patch("requests.Session") as session:
            client = session.return_value.__enter__.return_value
            reply = client.post.return_value.__enter__.return_value
            reply.status_code = 200
            reply.raw.read.return_value = b'{"data":[{"index":0,"embedding":[0.1,0.2]}]}'
            self.assertEqual(knowledge_vectors.encode(dict(classification=settings), ["a", "b"]), [[0.1, 0.2]] * 2)
            self.assertEqual([c.kwargs["json"]["input"] for c in client.post.call_args_list], ["a", "b"])
            reply.raw.read.return_value = b'{"data":[{"index":0,"embedding":[NaN]}]}'
            with self.assertRaises(ValueError):
                knowledge_vectors.encode(dict(classification=settings), ["a"])


if __name__ == "__main__":
    unittest.main()
