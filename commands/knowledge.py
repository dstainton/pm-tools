"""Local, source-cited evidence without semantic discovery or inference."""
import json
import sqlite3
import sys
import unicodedata
from contextlib import redirect_stdout

from core import answers, knowledge, knowledge_sources, progress


def _safe(value):
    return "".join(" " if unicodedata.category(c) in ("Cc", "Cf") else c for c in str(value))


def _scope(rows, value):
    if value is None:
        return None
    matches = [r["abbrev"] for r in rows or [] if value.casefold() in
               (r["abbrev"].casefold(), (r.get("name") or "").casefold())]
    if len(matches) != 1:
        raise ValueError("Choose one configured scope by name or abbreviation")
    return matches[0]


def _run(db, cfg, args):
    action = args.action
    if action == "add-folder":
        from commands.file_setup import configure
        return configure(cfg, args)
    configured = knowledge_sources.configured(cfg)
    all_sources = knowledge.available(db, cfg)
    selected = [args.source] if args.source else configured
    if args.source == "files":
        selected = [s for s in (all_sources if action in ("status", "purge") else configured)
                    if s.startswith("files:")]
    retrieval = getattr(args, "retrieval", "auto")
    if action != "ask" and retrieval != "auto":
        raise ValueError("Use --lexical and --hybrid only with ask.")
    if action != "ask" and getattr(args, "assist", False):
        raise ValueError("Use --assist only with ask.")
    if action != "ask" and (args.as_of is not None or args.context is not None):
        raise ValueError("Use --as-of and --context only with ask.")
    if action not in ("search", "show", "ask") and args.value is not None:
        raise ValueError("Unexpected argument. Use --source jira or --source confluence.")
    if action != "search" and args.offset:
        raise ValueError("Use --offset only for search.")
    if action in ("sync", "refresh", "purge", "status") and any(v is not None for v in (
            args.project, args.product, args.workstream)):
        raise ValueError("Use --source here. Project, product and workstream filters apply to ask, search and show.")
    if action == "purge":
        if not args.yes:
            raise ValueError("This deletes local knowledge and checkpoints. Add --yes to confirm.")
        return {"removed": knowledge.purge(db, selected if args.source else all_sources)}
    if action == "status":
        states = knowledge.status(db, cfg, selected if args.source else all_sources)
        result = {"coverage": {s: v for s, v in states.items()
                               if s in selected or v["status"] != "not collected"}}
        if knowledge.last_refresh(db):
            result["refresh"] = knowledge.last_refresh(db)
        return result
    if action in ("sync", "refresh"):
        if not selected or any(s not in configured for s in selected):
            raise ValueError("Configure a project or documentation source with pm setup --guided")
        progress.start("Refreshing authorized evidence")
        coverage = knowledge.refresh(db, cfg, selected, args.pages, args.restart,
                                     action == "refresh", progress.note, progress.start)
        return {"coverage": coverage}
    if not args.value:
        raise ValueError("Enter a question, search words or a reference from pm knowledge search")
    if args.project and args.project.upper() not in {p.upper() for p in knowledge_sources.projects(cfg)}:
        raise ValueError("Choose a configured Jira project")
    scope = dict(source=args.source, project=args.project, product=_scope(cfg.get("products"), args.product),
                 workstream=_scope(cfg.get("workstreams"), args.workstream))
    if action == "ask":
        return answers.ask(db, cfg, args.value, **scope, as_of=args.as_of, context=args.context,
                           assist=getattr(args, "assist", False),
                           retrieval=retrieval,
                           limit=args.limit, note=progress.note)
    lookup = action == "show"
    data = knowledge.retrieve(db, cfg, None if lookup else args.value,
                              reference=args.value if lookup else None, **scope,
                              limit=args.limit, offset=args.offset)
    data["coverage"] = {s: v for s, v in data["coverage"].items()
                        if s in selected or v["status"] != "not collected"}
    if not data["results"]:
        data["message"] = ("Revision unavailable, restricted or outside this scope." if lookup else
                           "No matching evidence in the available scope.")
    return data


def _print_answer(data):
    heading = "Selected source extracts" if data.get("basis") == "extracts" else "Answer from the selected records"
    print({"answer": heading, "partial": "Partial answer",
           "insufficient": "Insufficient evidence for a conclusion"}[data["outcome"]])
    print("Retrieval: " + data["retrieval"])
    for line in data.get("warnings", []) + data["conclusions"] + data["gaps"]:
        print(_safe(line))
    for item in data["citations"]:
        print(_safe(item["observation"]))
    scope = ", ".join(f"{k}={v}" for k, v in data["scope"].items() if v)
    print(_safe(f"Scope: {scope or 'configured sources'}. Decision date: {data['as_of']}"))
    for source, state in data["coverage"].items():
        print(_safe(f"{source}: {state['status']} | scan began {state.get('started', 'unknown')}"))
        for limitation in state.get("limitations", []):
            print(_safe(limitation))
    for item in data["citations"]:
        print(_safe(f"[{item['number']}] {item['source']} {item['kind']} {item['source_key']} | "
                    f"{item['location']} | revision {item['revision'] or 'unknown'}"))
        if item["updated_at"]:
            print(_safe("Modified " + item["updated_at"]))
        if item["reused_content"]:
            print(_safe("Reused " + item["reused_content"]))
        print(_safe(item["url"]))
        print("Reference " + item["reference"])
    print(data["next_action"])


def _print(data):
    if "configured" in data:
        print(data["configured"])
        return
    if "outcome" in data:
        return _print_answer(data)
    if "removed" in data:
        print(f"Removed {data['removed']} local records. Source systems unchanged.")
        return
    if data.get("refresh"):
        job = data["refresh"]
        print(f"Last refresh {job['result']} | {job['finished'] or job['started']}")
    coverage = data["coverage"]
    for source, state in coverage.items():
        print(f"{_safe(source)}: {state['status']}  {state.get('finished') or state.get('started') or ''}")
        if "scanned" in state:
            print("  " + ", ".join(f"{state[k]} {k}" for k in (
                "scanned", "retrieved", "committed", "indexed", "unchanged", "empty", "metadata_only", "unindexed",
                "duplicates", "excluded", "removed", "uncommitted", "failed")))
        for limitation in state.get("limitations", []):
            print("  " + limitation)
        if state.get("reason"):
            print("  " + state["reason"])
    if not coverage or any(s["status"] != "complete" for s in coverage.values()):
        print("Coverage incomplete. Unverified sources withheld. Check settings and run pm knowledge sync.")
    for row in data.get("results", []):
        meta = row["metadata"]
        when = meta.get("event_at") or meta.get("updated_at") or meta.get("created_at") or "date unknown"
        print(_safe(f"\n{row['source']} {row['kind']} | {when} | {row['title']}").strip())
        if meta.get("body_empty"):
            print("No extractable body. Only title or metadata available.")
            if row.get("metadata_match"):
                print("Match: " + _safe(row["metadata_match"]))
            if meta.get("labels"):
                print("Labels: " + _safe(", ".join(meta["labels"])))
        if meta.get("reused_content"):
            print("Reused " + meta["reused_content"] + ". Visibility rechecked.")
        if meta.get("historical"):
            print("Historical event")
        if row["kind"] == "file":
            print(_safe(f"File modified {when} | SHA-256 {meta['sha256']}"))
            print(_safe(f"Document metadata {meta['document']} | scope {row['scopes']}"))
            print("Confirm authority and effective date independently.")
        if "structure" in row:
            for field, value in meta.get("properties", {}).items():
                print(_safe(f"{field}: {value}"))
        for line in row["passage"].splitlines():
            print(_safe(line))
        print(_safe(row["url"]))
        print("Reference " + row["reference"])
    if data.get("message"):
        print(data["message"])
    if data.get("more"):
        print("More matches available. Increase --offset by the number shown.")
    if data.get("results"):
        print("Inspect a revision with pm knowledge show REFERENCE.")


def run(cfg, args):
    code = 0
    with redirect_stdout(sys.stderr):
        try:
            progress.start("Checking local knowledge and source scope")
            with knowledge.connect(cfg) as db:
                if args.action in ("sync", "refresh", "purge"):
                    with knowledge.writer(cfg):
                        data = _run(db, cfg, args)
                else:
                    data = _run(db, cfg, args)
            if args.action in ("sync", "refresh") and any(s["status"] != "complete" for s in data["coverage"].values()):
                code = 1
        except (KeyboardInterrupt, EOFError):
            message = "Cancelled. Run pm knowledge sync to resume." if args.action in ("sync", "refresh") else "Cancelled."
            data, code = {"error": message}, 130
        except ValueError as exc:
            data, code = {"error": _safe(exc)}, 2
        except (sqlite3.Error, OSError, KeyError, TypeError):
            data, code = {"error": "Cannot read or update knowledge. Check settings and local storage."}, 1
        finally:
            progress.finish()
    if args.json:
        print(json.dumps(data, ensure_ascii=True))
    elif "error" in data:
        print(data["error"], file=sys.stderr)
    else:
        _print(data)
    if code:
        sys.exit(code)
