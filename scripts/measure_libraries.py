"""Measure synthetic local folder scans. Run from the checkout, never against a profile."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import file_sources, knowledge


def measure(count, pages, managed, simulate):
    with TemporaryDirectory() as home:
        folder = Path(home, "sample")
        folder.mkdir()
        for i in range(count):
            directory = folder / str(i // 500)
            if not i % 500:
                directory.mkdir()
            (directory / f"{i}.txt").write_bytes(b"Orchid")
        root = dict(name="Demo", path=str(folder), formats=["txt"], exclude=[],
                    max_files=10000, max_mb=8)
        if managed:
            root.update(collection="managed", max_files="auto", max_mb="auto")
        cfg = dict(state=dict(local_path=str(Path(home, "private"))), file_roots=[root])
        scan, run = os.scandir, file_sources.subprocess.run
        stats = {}

        def listing(path):
            stats["directory_lists"] += 1
            return scan(path)

        def parser(*args, **kwargs):
            stats["extractions"] += 1
            if simulate:
                return SimpleNamespace(stdout=b'{"document":{},"blocks":[["line 1","Orchid"]]}')
            return run(*args, **kwargs)

        with knowledge.connect(cfg) as db, knowledge.writer(cfg), \
                patch.object(os, "scandir", listing), patch.object(file_sources.subprocess, "run", parser):
            references = None
            for label in ("initial", "unchanged", "one edit"):
                if label == "one edit":
                    (folder / "0/0.txt").write_bytes(b"Orchid revised")
                stats = dict(directory_lists=0, extractions=0, calls=0)
                start = perf_counter()
                while True:
                    result = knowledge.sync(db, cfg, "files:Demo", pages=pages)
                    stats["calls"] += 1
                    if result["status"] != "partial":
                        break
                    if stats["calls"] > count + 10:
                        raise RuntimeError("No completion")
                seconds = perf_counter() - start
                if result["status"] != "complete" or result["indexed"] != count:
                    raise RuntimeError(result.get("reason") or "Wrong count")
                current = knowledge.digest([r[0] for r in db.execute("SELECT reference FROM evidence ORDER BY doc_id")])
                if references and (references == current) != (label == "unchanged"):
                    raise RuntimeError("Unexpected reference changes")
                references = current
                if not knowledge.retrieve(db, cfg, "Orchid", source="files")["results"]:
                    raise RuntimeError("No verified result")
                print(json.dumps(dict(phase=label, files=count, pages=pages, managed=managed,
                                      simulated_parser=simulate, seconds=round(seconds, 3),
                                      database_bytes=Path(home, "private", "knowledge.sqlite").stat().st_size,
                                      **stats)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=100)
    parser.add_argument("--pages", type=int, default=20)
    parser.add_argument("--managed", action="store_true")
    parser.add_argument("--simulate-parser", action="store_true",
                        help="Measure inventory and SQLite separately from parser startup.")
    args = parser.parse_args()
    if args.files < 1 or args.pages < 1:
        parser.error("Choose positive counts")
    measure(args.files, args.pages, args.managed, args.simulate_parser)
