"""Offline synthetic comparison only. Optional runtimes stay outside pm-tools.

Run from the repository with an isolated evaluation Python. Set
OPENBLAS_NUM_THREADS=1 and TOKENIZERS_PARALLELISM=false. See --help.
No organizational paths, configured endpoints, caches or network calls.

Use Python 3.13 with the application requirements and psutil 7.2.2 in a
temporary environment. Run python -m tests.knowledge_trials with these args:
  original dev held pilot 0 1 2 terms reserve
  --encoder MODEL --tokenizer JSON dev pilot original held 0 1 2 terms reserve
  --gguf FILE original
  --gguf FILE dev
  --gguf FILE --sample reserve held 0 1 2 terms

MiniLM requires numpy 2.5.5, onnxruntime 1.32.0 and tokenizers 0.23.3.
GGUF uses llama-cpp-python 0.3.16. See PR 123 for asset digests.
Sum hits/total per split for recall. Grade generated candidates separately
against required facts, all citations and forbidden claims. The random
auto-grader covers deterministic output only. No score for a bare citation.
"""
import argparse
import json
import time
from contextlib import contextmanager
from pathlib import Path

from tests.knowledge_cases import DEV, HOLDOUT, corpus
from tests import knowledge_challenges as stress
from tests.knowledge_random import sample, PILOT, FINAL


@contextmanager
def dataset(split):
    if split == "original":
        with corpus() as f:
            yield f, DEV + HOLDOUT
    elif split in ("terms", "reserve"):
        from tests.knowledge_paraphrases import CASES, reserve
        with stress.challenges() as f:
            yield f, CASES if split == "terms" else reserve()
    elif split in ("dev", "held"):
        with stress.challenges() as f:
            yield f, stress.DEV if split == "dev" else stress.HOLDOUT
    else:
        with sample(*(PILOT if split == "pilot" else FINAL[int(split)])) as pair:
            yield pair


def dense_encoder(model, tokenizer):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(tokenizer)
    tok.enable_padding()
    tok.enable_truncation(max_length=256)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(model, sess_options=opts, providers=["CPUExecutionProvider"])

    def encode(texts):
        features = []
        for i in range(0, len(texts), 16):
            tokens = tok.encode_batch(texts[i:i+16])
            mask = np.array([v.attention_mask for v in tokens], dtype=np.int64)
            data = dict(input_ids=np.array([v.ids for v in tokens], dtype=np.int64),
                        attention_mask=mask, token_type_ids=np.zeros_like(mask))
            hidden = session.run(None, data)[0]
            features.extend((hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None])
        matrix = np.array(features)
        return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
    return encode


def dense_search(encode, fixture):
    # Fixtures contain only synthetic accessible records. The public ask path
    # must always enforce the M3 source checks and memberships.
    docs = fixture.db.execute("SELECT * FROM discovery_fts_documents ORDER BY source_key")
    chunks = []
    for row in docs:
        words = row["body"].split()
        for start in range(0, max(1, len(words)), 96):
            text = row["title"] + " " + " ".join(words[start:start+128])
            chunks.append((row["source_key"], row["source"], text))
    vectors = encode([chunk[2] for chunk in chunks])

    def search(task):
        scores = vectors @ encode([task.question])[0]
        keys = []
        for idx in (-scores).argsort(kind="stable"):
            key, source, _ = chunks[idx]
            if getattr(task, "source", None) not in (None, source):
                continue
            if getattr(task, "project", None) == "OTHER":
                continue
            if key not in keys:
                keys.append(key)
            if len(keys) == 5:
                break
        return keys
    return search


def compare(llm, task, result):
    # Evaluate free synthesis only inside the isolated trial. Never render a
    # generated answer as a verified claim in the application.
    evidence = "\n".join(c["observation"] for c in result["citations"])
    prompt = ("Answer the question from numbered evidence only. Cite [numbers]. "
              "Distinguish proposed from accepted, check dates and missing proof. "
              "If ambiguous or unsupported, say what is missing. One short sentence.\n"
              f"Date {task.date}. Question: {task.question}\n{evidence}\nAnswer:")
    response = llm.create_chat_completion(messages=[dict(role="user", content=prompt)],
                                          temperature=0, max_tokens=64)
    return response["choices"][0]["message"]["content"]


def main():
    import psutil
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encoder", help="Path to MiniLM int8 model.onnx")
    parser.add_argument("--tokenizer", help="Path to tokenizer.json")
    parser.add_argument("--gguf", help="Path to instruction model GGUF")
    parser.add_argument("--sample", action="store_true", help="First group per random volume")
    parser.add_argument("splits", nargs="+", choices=["terms", "reserve", "original", "dev", "held", "pilot", "0", "1", "2"])
    args = parser.parse_args()
    encode = dense_encoder(args.encoder, args.tokenizer) if args.encoder else None
    llm = None
    if args.gguf:
        from llama_cpp import Llama
        llm = Llama(model_path=str(Path(args.gguf)), n_threads=2, n_threads_batch=2,
                    n_ctx=2048, n_gpu_layers=0, seed=42, verbose=False, chat_format="chatml")
    for split in args.splits:
        with dataset(split) as (f, tasks):
            start = time.perf_counter()
            search = dense_search(encode, f) if encode else None
            index_time = time.perf_counter() - start
            if args.sample and split.isdigit():
                tasks = tasks[:4]
            for i, t in enumerate(tasks):
                required = getattr(t, "facts", None) if split == "original" else t.records
                start = time.perf_counter()
                details = {}
                if search:
                    keys = search(t)
                    answer = None
                    inference = 0
                else:
                    from core.answers import ask
                    response = ask(f.db, f.cfg, t.question, as_of=t.date,
                                   project=getattr(t, "project", None), source=getattr(t, "source", None))
                    keys = [c["source_key"] for c in response["citations"]]
                    before = time.perf_counter()
                    if split in ("terms", "reserve") and llm:
                        from unittest.mock import patch
                        from core.question_terms import PROMPT, parse
                        def suggestions(cfg, question):
                            nonlocal answer, inference
                            started = time.perf_counter()
                            reply = llm.create_chat_completion(messages=[
                                dict(role="system", content=PROMPT), dict(role="user", content=question)],
                                temperature=0, max_tokens=24)
                            inference = time.perf_counter() - started
                            answer = reply["choices"][0]["message"]["content"]
                            return parse(answer)
                        answer, inference = None, 0
                        start = time.perf_counter()
                        with patch("core.question_terms.suggest", side_effect=suggestions):
                            response = ask(f.db, f.cfg, t.question, as_of=t.date, assist=True)
                        keys = [c["source_key"] for c in response["citations"]]
                    else:
                        answer = compare(llm, t, response) if llm else None
                        inference = time.perf_counter() - before if llm else 0
                    if split.isdigit() or split == "pilot":
                        from tests.knowledge_random import grade
                        details = {"deterministic": grade(t, response)}
                    details["application_outcome"] = response["outcome"]
                print(json.dumps(dict(split=split, index=i, hits=len(set(keys[:5]) & required.keys()),
                                      total=len(required), keys=keys, seconds=time.perf_counter()-start,
                                      inference=inference, build=index_time, rss=psutil.Process().memory_info().rss,
                                      candidate=answer, **details)), flush=True)


if __name__ == "__main__":
    main()
