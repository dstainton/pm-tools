"""Local, source-cited evidence without semantic discovery or inference."""
import json
import sqlite3
import sys
import unicodedata
from contextlib import redirect_stdout

from core import answers, knowledge, knowledge_sources, private_context, progress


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
    saved = None
    if action == "forget":
        if not args.yes:
            raise ValueError("Use pm knowledge forget NAME --yes to remove a saved private selection.")
        private_context.forget(cfg, args.value)
        return {"configured": "Removed private selection. Sources and notes unchanged."}
    if getattr(args, "inspect", None) is not None and action != "resume":
        raise ValueError("Use --inspect N with resume NAME.")
    if getattr(args, "save", None) and action not in ("ask", "resume"):
        raise ValueError("Use --save NAME with ask or resume.")
    if action == "resume":
        if any((args.product, args.workstream, args.project, args.source, args.as_of)):
            raise ValueError("Resume uses the saved scope and date. Use ask to change them.")
        saved = private_context.load(cfg, args.value, "question")
        for key in ("product", "workstream", "project", "source"):
            setattr(args, key, saved["scope"].get(key))
        if args.inspect is not None:
            if args.save:
                raise ValueError("Use --save with a question, without --inspect.")
            args.value, = private_context.references(cfg, args.value, [args.inspect])
            action = "show"
        else:
            action = "ask"
            args.value = saved["question"]
            args.context = args.context or saved.get("context")
            args.as_of = saved.get("as_of")
            if args.retrieval == "auto":
                args.retrieval = "lexical"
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
        if action == "refresh" and getattr(args, "scheduled", False):
            from core import health
            health.remember(cfg, timer=knowledge.now())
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
        result = answers.ask(db, cfg, args.value, **scope, as_of=args.as_of, context=args.context,
                             assist=getattr(args, "assist", False), retrieval=retrieval,
                             limit=args.limit, note=progress.note)
        if saved:
            result["resumed"] = dict(saved=saved["saved"], question=args.value, context=args.context)
        if getattr(args, "save", None):
            private_context.save(cfg, args.save, "question", question=args.value, context=args.context,
                                 scope=scope, as_of=args.as_of,
                                 references=[c["reference"] for c in result["citations"]])
            result["saved"] = args.save
        return result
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
    if data.get("resumed"):
        saved = data["resumed"]
        print(_safe(f"Private question from {saved['saved']} | {saved['question']}"))
        if saved["context"]:
            print("Unverified personal context | " + _safe(saved["context"]))
        print("New search. Citation numbers may differ from the saved selection.")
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
    print(_safe(data["next_action"]))
    if data.get("saved"):
        print(f"Saved privately. Use pm knowledge resume {data['saved']} or add --inspect N for an original citation.")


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
        if state.get("started"):
            kept = state.get("committed", 0)
            usable = state["status"] == "complete"
            print(f"  {kept} saved, {state['indexed']} indexed, {state['unchanged']} unchanged. "
                  f"{state.get('duration_seconds', 0)}s from scan start. "
                  f"Verification deadline {state.get('expires', 'unknown')}.")
            if not usable:
                print(_safe(f"  Withheld. Stage {state.get('stage', 'collection')}. "
                            f"Cause {state.get('cause') or state['status']}."))
        if state.get("files"):
            details = state["files"]
            print("  Folder coverage. " + ", ".join(
                f"{v} {k.replace('_', ' ')}" for k, v in details.items() if type(v) is int))
            if details["descendants_unknown"]:
                print("  Contents of skipped folders unknown.")
            if details["skipped_files"] or details["skipped_directories"] or not state["indexed"]:
                print("  Limited coverage. Check originals before drawing conclusions.")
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
    print(_safe(data["next_action"]))
    if data.get("saved"):
        print(f"Saved privately. Use pm knowledge resume {data['saved']} or add --inspect N for an original citation.")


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
        if state.get("started"):
            kept = state.get("committed", 0)
            usable = state["status"] == "complete"
            print(f"  {kept} saved, {state['indexed']} indexed, {state['unchanged']} unchanged. "
                  f"{state.get('duration_seconds', 0)}s from scan start. "
                  f"Verification deadline {state.get('expires', 'unknown')}.")
            if not usable:
                print(_safe(f"  Withheld. Stage {state.get('stage', 'collection')}. "
                            f"Cause {state.get('cause') or state['status']}."))
        if state.get("files"):
            details = state["files"]
            print("  Folder coverage. " + ", ".join(
                f"{v} {k.replace('_', ' ')}" for k, v in details.items() if type(v) is int))
            if details["descendants_unknown"]:
                print("  Contents of skipped folders unknown.")
            if details["skipped_files"] or details["skipped_directories"] or not state["indexed"]:
                print("  Limited coverage. Check originals before drawing conclusions.")
        if False:
            print("  " + ", ".join(f"{state[k]} {k}" for k in (
                "scanned", "retrieved", "committed", "indexed", "unchanged", "empty", "metadata_only", "unindexed",
                "duplicates", "excluded", "removed", "uncommitted", "failed")))
        for limitation in state.get("limitations", []):
            print("  " + limitation)
        if state.get("restarted"):
            print("  Inventory changed. Restarted once with a fresh scan.")
        if state.get("decline"):
            print("  " + state["decline"])
        if state.get("recovered"):
            print("  Collection verified again.")
        if state.get("retry_at"):
            print("  Earliest retry " + state["retry_at"])
        if state.get("automatic"):
            print("  " + state["automatic"])
        if state.get("reason"):
            print("  " + state["reason"])
    if not coverage or any(s["status"] != "complete" for s in coverage.values()):
        if any(s.get("restart_required") for s in coverage.values()):
            print("Coverage incomplete. Unverified sources withheld. Follow the restart instructions above.")
        else:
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
            print(_safe(f"Collected {row['retrieved']}"))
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
