"""Opt-in ranking of authorized M3 passages with revision-bound SQLite vectors."""
import json
import math
import re
import sqlite3
import struct

import requests
from urllib3.exceptions import HTTPError

from core import knowledge
from core.discovery_embedding_classifier import _cosine


def encode(cfg, texts):
    """Use an explicitly authorized local batch endpoint without discovery stores."""
    settings = cfg.get("classification") or {}
    url = settings["endpoint"]
    if not isinstance(settings["model"], str) or not settings["model"].strip():
        raise ValueError("Missing local embedding model")
    if not re.fullmatch(r"https?://(?:127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/v1/embeddings", url):
        raise ValueError("Unsupported local endpoint")
    with requests.Session() as client:
        client.trust_env = False
        # FLM has historically timed out on lists, even for a one-item list.
        single = settings["model"].lower().endswith("-flm") or settings["model"] == "embed-gemma:300m"
        if single:
            return [_request(client, settings["model"], url, text, 1)[0] for text in texts]
        return _request(client, settings["model"], url, texts, len(texts))


def _request(client, name, url, texts, count):
    payload = dict(model=name, input=texts, encoding_format="float")
    with client.post(url, json=payload, allow_redirects=False, stream=True, timeout=(2, 15)) as reply:
        if reply.status_code != 200:
            raise ValueError("Embedding request failed")
        data = reply.raw.read(2097153)
        if len(data) > 2097152:
            raise ValueError("Embedding response too large")
        rows = sorted(json.loads(data)["data"], key=lambda r: r["index"])
        if any(type(r["index"]) is not int for r in rows) or [r["index"] for r in rows] != list(range(count)):
            raise ValueError("Incomplete embedding batch")
        vectors = [r["embedding"] for r in rows]
        if any(not isinstance(v, list) or not v or any(type(n) not in (int, float)
               or not math.isfinite(n) for n in v) for v in vectors):
            raise ValueError("Invalid embedding")
        return vectors


def _windows(rows):
    for row in rows:
        words = row["passage"].split()
        for start in range(0, max(1, len(words)), 96):
            yield row, start, row["title"] + " " + " ".join(words[start:start+128])


def _fill(db, cfg, scope, pending, query, fmt, best, coverage):
    # Never hold the SQLite writer lock over a model request.
    for ref in {row["reference"] for row, _, _, _ in pending}:
        if not knowledge.retrieve(db, cfg, reference=ref, **scope)["results"]:
            raise ValueError("Access changed")
    vectors = encode(cfg, [text for _, _, text, _ in pending])
    if len(vectors) != len(pending):
        raise ValueError("Incomplete embedding batch")
    entries = []
    for (row, start, text, fingerprint), vector in zip(pending, vectors):
        blob = fmt.pack(*vector)
        _rank(best, query, row, text, fmt.unpack(blob))
        entries.append((row["reference"], start, fingerprint, blob))
    with db:
        db.execute("BEGIN IMMEDIATE")
        for source in {row["source"] for row, _, _, _ in pending}:
            if knowledge.status(db, cfg, [source])[source] != coverage[source]:
                raise ValueError("Access changed")
        # The foreign key rejects a revision removed during the request.
        db.executemany("INSERT OR REPLACE INTO evidence_vectors VALUES(?,?,?,?)", entries)


def _rank(best, query, row, text, vector):
    score = _cosine(query, vector)
    ref = row["reference"]
    if ref not in best or score > best[ref][0]:
        best[ref] = (score, row, text)


def candidates(db, cfg, question, scope, note=lambda message: None):
    """Stream scoped inventory pages. Only publish a complete ranking."""
    settings = cfg.get("classification") or {}
    offset = 0
    query = None
    leaders = []
    try:
        while True:
            page = knowledge.retrieve(db, cfg, inventory=True, offset=offset, limit=50, **scope)
            rows = page["results"]
            if not rows:
                break
            if query is None:
                query, = encode(cfg, [question])
                fmt = struct.Struct(f"<{len(query)}f")
                encoder = (settings.get("endpoint"), settings.get("model"), len(query))
            best = {}
            pending = []
            for row, start, text in _windows(rows):
                fingerprint = knowledge.digest([encoder, text])
                cached = db.execute("""SELECT vector FROM evidence_vectors
                    WHERE reference=? AND word_start=? AND fingerprint=?""",
                                    (row["reference"], start, fingerprint)).fetchone()
                if cached:
                    _rank(best, query, row, text, fmt.unpack(cached[0]))
                else:
                    pending.append((row, start, text, fingerprint))
                    if len(pending) == 16:
                        _fill(db, cfg, scope, pending, query, fmt, best, page["coverage"])
                        pending.clear()
            if pending:
                _fill(db, cfg, scope, pending, query, fmt, best, page["coverage"])
            leaders = sorted(leaders + list(best.values()), key=lambda x: -x[0])[:12]
            offset += len(rows)
            note(f"Ranked {offset} scoped records using local embeddings")
            if not page["more"]:
                break
        return [(score, row, text) for score, row, text in leaders
                if score >= max(0.30, leaders[0][0] * 0.8)]
    except (requests.RequestException, HTTPError, OSError, ValueError, TypeError, KeyError,
            AttributeError, ArithmeticError, RecursionError, struct.error, sqlite3.Error):
        return None
