"""Opt-in, transient ranking over bounded, authorized M3 passages."""
import json
import re
import time

import requests
from urllib3.exceptions import HTTPError

from core import knowledge
from core.discovery_embedding_classifier import _cosine


def encode(cfg, texts):
    """Use an explicitly authorized local batch endpoint without discovery stores."""
    settings = cfg.get("classification") or {}
    url = settings["endpoint"]
    if not re.fullmatch(r"https?://(?:127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/v1/embeddings", url):
        raise ValueError("Unsupported local endpoint")
    with requests.Session() as client:
        client.trust_env = False
        payload = dict(model=settings["model"], input=texts, encoding_format="float")
        with client.post(url, json=payload, allow_redirects=False, stream=True, timeout=(2, 15)) as reply:
            if reply.status_code != 200:
                raise ValueError("Embedding request failed")
            data = reply.raw.read(2097153)
            if len(data) > 2097152:
                raise ValueError("Embedding response too large")
            rows = sorted(json.loads(data)["data"], key=lambda r: r["index"])
            if [r["index"] for r in rows] != list(range(len(texts))):
                raise ValueError("Incomplete embedding batch")
            return [r["embedding"] for r in rows]


def candidates(db, cfg, question, scope):
    """Use one query and at most 512 windows. Discard incomplete rankings."""
    try:
        deadline = time.monotonic() + 60
        chunks = []
        for offset in range(0, 400, 50):
            page = knowledge.retrieve(db, cfg, inventory=True, offset=offset, limit=50, **scope)
            for row in page["results"]:
                if len(row["passage"]) > 32000:
                    return None
                words = row["passage"].split()
                for start in range(0, max(1, len(words)), 96):
                    text = row["title"] + " " + " ".join(words[start:start+128])
                    chunks.append((row, text))
                    if len(chunks) > 512:
                        return None
            if not page["more"]:
                break
        else:
            return None
        if not chunks:
            return []
        query, = encode(cfg, [question])
        best = {}
        for start in range(0, len(chunks), 16):
            batch = chunks[start:start+16]
            for row, _ in batch:
                # Recheck before disclosure, including refresh or purge during encoding.
                if not knowledge.retrieve(db, cfg, reference=row["reference"], **scope)["results"]:
                    return None
            if time.monotonic() > deadline:
                return None
            vectors = encode(cfg, [text for _, text in batch])
            for (row, text), vector in zip(batch, vectors):
                score = _cosine(query, vector)
                ref = row["reference"]
                if ref not in best or score > best[ref][0]:
                    best[ref] = (score, row, text)
        ordered = sorted(best.values(), key=lambda x: -x[0])
        return [(score, row, text) for score, row, text in ordered[:12]
                if score >= max(0.30, ordered[0][0] * 0.8)]
    except (requests.RequestException, HTTPError, OSError, ValueError, TypeError, KeyError,
            AttributeError, ArithmeticError, RecursionError):
        return None
