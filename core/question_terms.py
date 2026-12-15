"""Optional question-only local inference. Suggestions are never evidence."""
import re

PROMPT = ("Suggest four alternative search keywords for the user's question. "
          "Use synonyms or professional terminology. Output only four single "
          "English words separated by spaces, without explanation.")


def parse(text):
    if isinstance(text, str) and re.fullmatch(r"[a-zA-Z]{3,32}(?:[ ,\-]+[a-zA-Z]{2,32}){0,5}", text.strip()):
        return list(dict.fromkeys(re.findall(r"\b[a-z]{3,}\b", text.lower())))[:4]
    return []


def suggest(cfg, question):
    """One opt-in loopback request. No redirects, environment proxies or pm cache."""
    import json

    import requests
    from urllib3.exceptions import HTTPError
    from core import model

    settings = cfg.get("model") or {}
    try:
        url = settings["endpoint"]
        if not re.fullmatch(r"https?://(?:127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/v1/chat/completions", url):
            return []
        payload = model.build_payload(dict(settings, no_think_suffix=False, enable_thinking=False,
                                           presence_penalty=0, max_tokens=24), PROMPT, question, temperature=0)
        with requests.Session() as session:
            session.trust_env = False
            with session.post(url, json=payload, headers=model._auth_headers(settings),
                              allow_redirects=False, stream=True, timeout=(2, 30)) as response:
                if response.status_code != 200:
                    return []
                data = response.raw.read(8193)
                if len(data) <= 8192:
                    return parse(model.message_text(json.loads(data)))
    except (HTTPError, RecursionError, requests.RequestException, OSError, ValueError, KeyError, AttributeError, TypeError):
        pass
    return []
