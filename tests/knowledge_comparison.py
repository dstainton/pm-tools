"""Paired offline retrieval qualification. Use the isolated runtime from knowledge_trials.

python -m tests.knowledge_comparison MODEL TOKENIZER dev terms pilot
After freezing run original held reserve 0 1 2 low medium high.
Each cold arm starts with empty synthetic vector storage. Warm runs reuse SQLite.
"""
import argparse
import json
import time
from unittest.mock import patch

from core import answers
from tests import knowledge_random as stress
from tests.knowledge_trials import dataset, dense_encoder


def fixture(split):
    if split == "pilot":
        return stress.sample(*stress.VARIED_PILOT, varied=True)
    if split in ("low", "medium", "high"):
        index = ("low", "medium", "high").index(split)
        return stress.sample(*stress.VARIED_FINAL[index], varied=True)
    return dataset(split)


def run(f, tasks, mode):
    for i, task in enumerate(tasks):
        start = time.perf_counter()
        result = answers.ask(f.db, f.cfg, task.question, as_of=task.date, retrieval=mode,
                             project=getattr(task, "project", None), source=getattr(task, "source", None),
                             workstream=getattr(task, "scope", None))
        elapsed = time.perf_counter() - start
        required = task.facts if hasattr(task, "facts") else task.records
        keys = [c["source_key"] for c in result["citations"]]
        for c in result["citations"]:
            exact, = f.hits(reference=c["reference"], **result["scope"])
            assert c["source_key"] == exact["source_key"]
            assert all(piece in exact["passage"] + exact["title"] for piece in c["quote"].split(" / "))
        yield i, task, result, dict(index=i, mode=mode, seconds=elapsed, keys=keys,
                                    hits=len(set(keys[:5]) & required.keys()), total=len(required),
                                    outcome=result["outcome"], expected=task.outcome)


def main():
    import psutil
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("tokenizer")
    parser.add_argument("splits", nargs="+")
    args = parser.parse_args()
    encoder = dense_encoder(args.model, args.tokenizer)
    for split in args.splits:
        def encode(cfg, texts):
            return encoder(texts).tolist()

        with fixture(split) as (f, tasks), patch("core.knowledge_vectors.encode", new=encode):
            # Time one uncached request per arm. Then warm both arms equally.
            for mode in ("semantic", "hybrid"):
                with f.db:
                    f.db.execute("DELETE FROM evidence_vectors")
                record = next(run(f, tasks[:1], mode))[-1]
                print(json.dumps(dict(split=split, cold=mode, seconds=record["seconds"])), flush=True)
            for _ in run(f, tasks, "semantic"):
                pass
            for mode in ("lexical", "semantic", "hybrid"):
                for i, task, result, record in run(f, tasks, mode):
                    if split in ("low", "medium", "high", "pilot", "0", "1", "2"):
                        record.update(stress.grade(task, result))
                    record.update(split=split, rss=psutil.Process().memory_info().rss,
                                  gaps=result["gaps"], conclusions=result["conclusions"])
                    print(json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
