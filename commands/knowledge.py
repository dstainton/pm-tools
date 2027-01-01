"""Local, source-cited evidence without semantic discovery or inference."""
from core.diagnostics import Fault, InputError
import json
import sqlite3
import sys
from contextlib import redirect_stdout

from core import answers, knowledge, knowledge_sources, private_context, progress
from core.terminal import safe_text as _safe


def _scope(rows, value):
    if value is None:
        return None
    matches = [r["abbrev"] for r in rows or [] if value.casefold() in
               (r["abbrev"].casefold(), (r.get("name") or "").casefold())]
    if len(matches) != 1:
        raise InputError("Choose one configured scope by name or abbreviation")
    return matches[0]


def _targets(args):
    names = ["issue", "epic", "url", "page", "tree", "register", "document"]
    if args.action == "sync":
        names.extend(["product", "workstream"])
    return [(key, getattr(args, key)) for key in names if getattr(args, key, None) is not None]


def services(args):
    """Use the same target selection as the read. Live links still require site verification."""
    from core import config
    from urllib.parse import urlsplit
    required = ("jira", "model") if args.assist else ("jira",)
    targets = _targets(args)
    if targets:
        kind, value = targets[0]
        if kind == "url":
            try:
                kind = "issue" if urlsplit(value).path.startswith("/browse/") else "page"
            except ValueError:
                kind = "page"
        return required + (("confluence",) if kind in ("page", "tree", "register") else ())
    if args.source == "confluence":
        return required + ("confluence",)
    if args.source or args.folder or args.action in ("forget", "purge", "add-folder"):
        return required
    # Saved questions carry their own scope. Check it after opening the selection.
    return config.SignIns(required, ("confluence",))


def _mode(args):
    if getattr(args, "continue_only", False):
        return "continue"
    if getattr(args, "full", False) or args.restart:
        return "full"
    if getattr(args, "incremental", False):
        return "incremental"
    return "auto" if args.action == "sync" or getattr(args, "adaptive", False) else "full"


def _report(db, states, details):
    result = {"coverage": states}
    if details and any(source in knowledge.SOURCES for source in states):
        result["database_bytes"] = (db.execute("PRAGMA page_count").fetchone()[0] *
                                    db.execute("PRAGMA page_size").fetchone()[0])
    return result


def _run(db, cfg, args):
    from core import file_sources
    action = args.action
    previews = file_sources.roots(cfg, metadata=True)
    if (action in ("sync", "recover", "refresh") and args.folder
            and "files:" + args.folder in previews):
        raise InputError("OneDrive collection is disabled. Use pm knowledge diagnose --folder NAME "
                         "with the saved folder name to check availability.")
    pages = 20 if getattr(args, "pages", None) is None else args.pages
    saved = None
    targets = _targets(args)
    if getattr(args, "continue_only", False) and (
            action != "sync" or targets or args.restart or args.scheduled):
        raise InputError("Use --continue with sync alone or select a source or folder.")
    if action == "recover":
        from core import live_recovery
        if (bool(args.folder) == bool(args.source) or args.source == "files" or
                any((targets, args.project, args.product, args.workstream, args.value, args.question,
                     args.full, args.incremental, args.scheduled, args.restart, args.save, args.inspect,
                     args.context, args.as_of, args.assist, args.offset, args.retrieval != "auto", args.adaptive))):
            raise InputError("Use knowledge recover with --source jira, --source confluence or --folder NAME.")
        source = "files:" + args.folder if args.folder else args.source
        result = live_recovery.run(db, cfg, source, progress.note, pages)
        checks = getattr(args, "selection", None)
        if checks:
            for row in checks:
                current = db.execute("""SELECT target FROM live_checks WHERE unit=? AND source=? AND boundary=?
                                      AND condition='matching' AND seq>?""",
                                     (row["unit"], source, knowledge.boundary(cfg, source), row["seq"])).fetchone()
                if current and current["target"] and knowledge._scan(db, cfg, source)["status"] == "complete":
                    print(_safe("Confirmed " + row["unit"][:10] + " | " + current["target"]))
        return result
    if action == "diagnose":
        if not args.folder or any((targets, args.source, args.full, args.incremental, args.restart,
                                   args.question, args.value, args.product, args.workstream, args.project)):
            raise InputError("Use knowledge diagnose --folder NAME for a metadata-only check.")
        progress.start("Checking folder availability without opening documents")
        return {"diagnostic": file_sources.diagnose(cfg, "files:" + args.folder, progress.note)}
    if getattr(args, "adaptive", False) and not (action == "refresh" and args.scheduled):
        raise InputError("Adaptive mode is reserved for approved scheduled refreshes.")
    folder = getattr(args, "folder", None)
    question = getattr(args, "question", None)
    if action not in ("sync", "refresh") and (targets or folder or question or
            getattr(args, "incremental", False) or getattr(args, "full", False)):
        raise InputError("Use refresh options with knowledge sync.")
    if args.restart and getattr(args, "incremental", False):
        raise InputError("Restart uses a fresh full scan. Omit --incremental.")
    if targets or question is not None:
        if (action != "sync" or len(targets) != 1 or args.source or args.project or args.value or
                args.restart or args.full or args.incremental or args.scheduled or args.save or args.inspect or
                args.context or args.as_of or args.assist or args.offset or args.retrieval != "auto" or
                bool(folder) != (targets[0][0] == "document")):
            raise InputError("Choose one live target with sync. Use --folder with --document.")
        from core import live
        kind, value = targets[0]
        if kind in ("product", "workstream"):
            value = _scope(cfg.get(kind + "s"), value)
        return live.read(db, cfg, kind, value, root="files:" + folder if folder else None,
                         question=question, note=progress.note, pages=pages)
    if action == "forget":
        if not args.yes:
            raise InputError("Use pm knowledge forget NAME --yes to remove a saved private selection.")
        private_context.forget(cfg, args.value)
        return {"configured": "Removed private selection. Sources and notes unchanged."}
    if getattr(args, "inspect", None) is not None and action != "resume":
        raise InputError("Use --inspect N with resume NAME.")
    if getattr(args, "save", None) and action not in ("ask", "resume"):
        raise InputError("Use --save NAME with ask or resume.")
    if action == "resume":
        if any((args.product, args.workstream, args.project, args.source, args.as_of)):
            raise InputError("Resume uses the saved scope and date. Use ask to change them.")
        saved = private_context.load(cfg, args.value, "question")
        for key in ("product", "workstream", "project", "source"):
            setattr(args, key, saved["scope"].get(key))
        if args.inspect is not None:
            if args.save:
                raise InputError("Use --save with a question, without --inspect.")
            args.value, = private_context.references(cfg, args.value, [args.inspect])
            action = "show"
        else:
            action = "ask"
            args.value = saved["question"]
            args.context = args.context or saved.get("context")
            args.as_of = saved.get("as_of")
            if args.retrieval == "auto" and saved.get("retrieval") != "hybrid":
                args.retrieval = "lexical"
    if action == "add-folder":
        from commands import maintenance
        from commands.file_setup import configure
        try:
            return configure(cfg, args)
        except maintenance.Back:
            sys.exit("Cancelled. Nothing saved.")
    configured = knowledge_sources.configured(cfg)
    all_sources = knowledge.available(db, cfg)
    selected = [args.source] if args.source else configured
    if "confluence" in selected and action not in ("status", "purge") and not args.folder:
        from core import config
        config.require(cfg, "confluence")
    if args.source == "files":
        selected = [s for s in (all_sources if action in ("status", "purge") else configured)
                    if s.startswith("files:")]
    if folder is not None:
        if action != "sync" or args.source or "files:" + folder not in configured:
            raise InputError("Use sync --folder with one approved folder name.")
        selected = ["files:" + folder]
    retrieval = getattr(args, "retrieval", "auto")
    if action != "ask" and retrieval != "auto":
        raise InputError("Use --lexical and --hybrid only with ask.")
    if action != "ask" and getattr(args, "assist", False):
        raise InputError("Use --assist only with ask.")
    if action != "ask" and (args.as_of is not None or args.context is not None):
        raise InputError("Use --as-of and --context only with ask.")
    if action not in ("search", "show", "ask") and args.value is not None:
        raise InputError("Unexpected argument. Use --source jira or --source confluence.")
    if action != "search" and args.offset:
        raise InputError("Use --offset only for search.")
    if action in ("sync", "refresh", "purge", "status") and any(v is not None for v in (
            args.project, args.product, args.workstream)):
        raise InputError("Use --source here. Project, product and workstream filters apply to ask, search and show.")
    if action == "purge":
        if not args.yes:
            raise InputError("This deletes local knowledge and checkpoints. Add --yes to confirm.")
        return {"removed": knowledge.purge(db, selected if args.source else all_sources)}
    details = getattr(args, "details", False)
    if action == "status":
        states = knowledge.inventory(db, cfg, selected if args.source else all_sources,
                                     details=details, live_summary=getattr(args, "json", False))
        result = _report(db, {s: v for s, v in states.items()
                              if s not in previews and (s in selected or v["status"] != "not collected")}, details)
        if previews and args.source in (None, "files"):
            result["metadata_only_folders"] = [r["name"] for r in previews.values()]
        job = knowledge.last_refresh(db)
        if job:
            result["refresh"] = job
        return result
    if action in ("sync", "refresh"):
        if not selected and previews and args.source in (None, "files"):
            raise InputError("OneDrive locations support manual availability checks only. Collection is disabled.")
        if not selected or any(s not in configured for s in selected):
            raise InputError("Configure a project or documentation source with pm setup --guided")
        warning = None
        if action == "refresh" and getattr(args, "scheduled", False):
            from core import health
            try:
                health.remember(cfg, timer=knowledge.now())
            except (OSError, ValueError, SystemExit):
                warning = "Scheduled start unconfirmed. Check private storage in guided Doctor."
        progress.start("Refreshing authorized evidence")
        coverage = knowledge.refresh(db, cfg, selected, pages, args.restart,
                                     action == "refresh", progress.note, progress.start, mode=_mode(args),
                                     follow_files=action == "sync" and args.pages is None,
                                     details=details, live_summary=getattr(args, "json", False))
        result = _report(db, coverage, details)
        result["mode"] = _mode(args)
        if warning:
            result["message"] = warning
        return result
    if not args.value:
        raise InputError("Enter a question, search words or a reference from pm knowledge search")
    if args.project and args.project.upper() not in {p.upper() for p in knowledge_sources.projects(cfg)}:
        raise InputError("Choose a configured Jira project")
    scope = dict(source=args.source, project=args.project, product=_scope(cfg.get("products"), args.product),
                 workstream=_scope(cfg.get("workstreams"), args.workstream))
    if action == "ask":
        result = answers.ask(db, cfg, args.value, **scope, as_of=args.as_of, context=args.context,
                             assist=getattr(args, "assist", False), retrieval=retrieval,
                             limit=args.limit, note=progress.note)
        if args.source and not args.json and not any(s in configured for s in selected):
            result["coverage"] = {}
        if saved:
            result["resumed"] = dict(saved=saved["saved"], question=args.value, context=args.context)
        if getattr(args, "save", None):
            private_context.save(cfg, args.save, "question", question=args.value, context=args.context,
                                 scope=scope, as_of=args.as_of, retrieval=result["retrieval"],
                                 references=[c["reference"] for c in result["citations"]])
            result["saved"] = args.save
        return result
    lookup = action == "show"
    data = knowledge.retrieve(db, cfg, None if lookup else args.value,
                              reference=args.value if lookup else None, **scope,
                              limit=args.limit, offset=args.offset)
    data["coverage"] = {s: v for s, v in data["coverage"].items()
                        if s in selected or v["status"] != "not collected"}
    if lookup and data["results"]:
        name = data["results"][0]["source"]
        data["coverage"] = {name: data["coverage"][name]}
    if not data["results"]:
        data["message"] = ("Revision unavailable, restricted or outside this scope." if lookup else
                           "No matching evidence in the available scope.")
    return data


def _local_time(value):
    from datetime import datetime
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if when.tzinfo:
            return when.astimezone().strftime("%Y-%m-%d at %H:%M %Z")
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        pass
    return "unknown"


def freshness(source, state):
    name = {"jira": "Jira", "confluence": "Confluence"}.get(source, source)
    status = state["status"]
    if status == "not collected":
        return f"{name} is connected, but no local copy has been verified."
    reasons = {"stale": "The local copy is out of date.",
               "settings changed": "The connection or scope changed. Verify access again.",
               "restricted": "Access could not be verified. Check your permissions.",
               "interrupted": "The last update stopped early.",
               "partial": "Some information still needs to be checked.",
               "unavailable": "The last check failed. Check your connection and sign-in."}
    reason = reasons.get(status, "Some information could not be verified.")
    if status == "unavailable" and source in knowledge.SOURCES and (
            state.get("cause") == "unknown" or state.get("http_status")):
        reason = "The last check failed."
    if state.get("cause") == "storage":
        reason = "The saved copy could not be read. Check local storage."
    if state.get("cause") in ("network", "timeout", "temporary", "service"):
        reason = "A temporary connection problem interrupted the check."
    if status == "complete":
        reason = "The last check finished."
    if state.get("held") or state.get("unindexed") or state.get("decline"):
        reason += " Some records may be missing."
    when = _local_time(state.get("finished") or state.get("last_complete"))
    return f"{name}. {reason} Last successful check: {when}."


def _print_answer(data):
    from core import health
    if data.get("resumed"):
        saved = data["resumed"]
        print(_safe(f"Private question from {_local_time(saved['saved'])}. {saved['question']}"))
        if saved["context"]:
            print("Unverified personal context. " + _safe(saved["context"]))
        print("New search. Citation numbers may differ from the saved selection.")
    heading = "Selected source extracts" if data.get("basis") == "extracts" else "Answer from the selected records"
    print({"answer": heading, "partial": "Partial answer",
           "insufficient": "Insufficient evidence for a conclusion"}[data["outcome"]])
    for line in data["conclusions"]:
        print(_safe(line))
    coverage = data["coverage"]
    limited = not coverage or any(health.limitation(state) for state in coverage.values())
    no_copy = coverage and all(state["status"] == "not collected" for state in coverage.values())
    if limited and data["citations"]:
        print("Some sources could not be fully checked. Missing results may still exist.")
    if not coverage:
        print("No source is connected for this selection.")
    for item in data["citations"]:
        print(_safe(item["observation"]))
    for line in dict.fromkeys(data["gaps"] + data.get("warnings", [])):
        if no_copy and line.startswith("Insufficient matching evidence"):
            continue
        if line.startswith(("Coverage incomplete. Unverified", "Semantic ranking unavailable")):
            continue
        print(_safe(line))
    for source, state in coverage.items():
        print(_safe(freshness(source, state)))
        for limitation in state.get("limitations", []):
            print(_safe(limitation))
    scope = ", ".join(f"{k} {v}" for k, v in data["scope"].items() if v)
    if scope or data["citations"]:
        print(_safe(f"Scope: {scope or 'configured sources'}. Decision date: {data['as_of']}"))
    for item in data["citations"]:
        print(_safe(f"Reference [{item['number']}] {item['source']} {item['kind']} {item['source_key']} "
                    f"at {item['location']}. Revision {item['revision'] or 'unknown'}"))
        if item["updated_at"]:
            print(_safe(f"Modified {_local_time(item['updated_at'])}"))
        if item["reused_content"]:
            print(_safe("Reused " + item["reused_content"]))
        print(_safe(item["url"]))
    if data["citations"]:
        print("For full records and technical references, use the JSON output for this question.")
    if any("alternate terms" in line for line in data["gaps"]):
        print("Local AI suggested related words. Confirm that they match your question.")
    if data.get("fallback"):
        print("AI search could not finish. I used local search instead.")
    elif data["retrieval"] == "hybrid":
        print("Local AI helped search for related information. Fixed rules checked the evidence.")
    elif data["retrieval"] == "lexical" and not no_copy:
        if coverage and any(s["status"] == "complete" for s in coverage.values()):
            print("Searched locally for matching words and links.")
        else:
            print("Local search found no verified source to check.")
    if limited:
        print("Open Manage settings and connections to connect a source." if not coverage else
              "Choose Refresh sources to check approved information, or Repair access for help.")
    elif "REFERENCE" in data["next_action"] or "--limit" in data["next_action"]:
        print("Open the cited original and check its wording and date before relying on it.")
    else:
        print(_safe(data["next_action"]))
    if data.get("saved"):
        print("Saved privately. Choose Return to saved work to reopen your question.")


def _print(data):
    if "diagnostic" in data:
        report = data["diagnostic"]
        print(_safe(report["guidance"]))
        if report.get("metadata_only") and "counts" in report:
            counts = report["counts"]
            for label, key in (("Folders checked", "directories_checked"), ("Online-only files skipped", "online_only"),
                               ("Pinned files, contents unverified", "pinned"), ("Other files", "uncertain"),
                               ("Excluded by name", "intentional"), ("Folders skipped", "skipped_directories")):
                print(f"  {label} | {counts[key]:,}")
            if counts["descendants_unknown"]:
                print("  Files inside skipped folders are unknown.")
        if "eligible" in report:
            print(f"{report['eligible']} eligible. " + ", ".join(
                f"{count} {key.replace('_', ' ')}" for key, count in report["counts"].items()
                if type(count) is int and count))
            for reason, count in report["exclusions"].items():
                print(f"{count} skipped • {_safe(reason)}")
        return
    if data.get("mode") == "targeted":
        print(_safe(data["message"]))
        print(f"Checked {data['checked']} resources. Read {data['records']} records.")
        if not data["results"]:
            print("No matching live extracts in this selection.")
        for row in data["results"][:12]:
            print(_safe(row["title"]) + " | " + _safe(row["retrieved"]))
            print(_safe(row["text"][:1500]) + (" (excerpt)" if len(row["text"]) > 1500 else ""))
            print(_safe(row["url"]))
        if len(data["results"]) > 12:
            print("Showing the first 12. Narrow the question or use --json for all selected extracts.")
        return
    if "configured" in data:
        print(data["configured"])
        return
    if "outcome" in data:
        return _print_answer(data)
    if "removed" in data:
        print(f"Removed {data['removed']} local records. Source systems unchanged.")
        return
    coverage = data["coverage"]
    for source, state in coverage.items():
        print(f"{_safe(source)}: {state['status']}")
        print("  " + _safe(freshness(source, state)))
        if state.get("activity"):
            print(("  " + state["activity"].capitalize() + ". " + _safe(state.get("detail", ""))).rstrip())
        if state.get("mode"):
            print("  " + state["mode"].capitalize() + " collection. Last full scan began " +
                  (state.get("last_full") or "not yet verified"))
        if state.get("recovery") and state["status"] != "complete":
            print("  Recovery " + state["recovery"] + ". Open guided Doctor for help.")
        if state.get("started"):
            kept = state.get("committed", 0)
            usable = state["status"] == "complete"
            print(f"  {kept} saved, {state['indexed']} indexed, {state['unchanged']} unchanged. "
                  f"{state.get('duration_seconds', 0)}s from scan start. "
                  f"Verification deadline {state.get('expires', 'unknown')}.")
            if not usable:
                from commands import knowledge_status
                from core import terminal
                cause = state.get("cause") or state["status"]
                detail = "" if cause == "unknown" and state.get("http_status") else f" Cause {cause}."
                if state.get("prior_available"):
                    print("  Showing rechecked matches from the last verified folder index.")
                else:
                    print(_safe(f"  Withheld. Stage {state.get('stage', 'collection')}.{detail}"))
                for line in knowledge_status.failed_read(state):
                    print(terminal.display("  " + line, terminal.capabilities().width))
        if state.get("files"):
            details = state["files"]
            print("  Folder coverage. " + ", ".join(
                f"{v} {k.replace('_', ' ')}" for k, v in details.items() if type(v) is int))
            if details["descendants_unknown"]:
                print("  Contents of skipped folders unknown.")
            if details["skipped_files"] or details["skipped_directories"] or not state["indexed"]:
                print("  Limited coverage. Check originals before drawing conclusions.")
        for limitation in state.get("limitations", []):
            print("  " + _safe(limitation))
        if state.get("restarted"):
            print("  Inventory changed. Restarted once with a fresh scan.")
        if state.get("decline"):
            print("  " + state["decline"])
        if state.get("confirmed_missing"):
            print("  Missing items also absent from full verification. Copies remain unavailable.")
        if state.get("resolved_live"):
            print(f"  Reconciled {state['resolved_live']} live checks in this scan.")
        if state.get("recovered") and not state.get("held"):
            print("  Collection verified again.")
        if state.get("retry_at") or state.get("live_wait"):
            print("  Earliest retry " + max(state.get("retry_at") or "", state.get("live_wait") or ""))
        if state.get("automatic"):
            print("  " + state["automatic"])
        if state.get("reason"):
            print("  " + state["reason"])
    if not coverage or any(s["status"] != "complete" for s in coverage.values()):
        if any(s.get("prior_available") for s in coverage.values()):
            print("Coverage incomplete. During a folder scan, only rechecked matches from its last verified index can appear.")
        elif any(s.get("restart_required") for s in coverage.values()):
            print("Coverage incomplete. Unverified sources withheld. Follow the restart instructions above.")
        else:
            print("Coverage incomplete. Unverified sources withheld. Check settings before verifying this scope.")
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
        print(_safe(data["message"]))
    if data.get("more"):
        print("More matches available. Increase --offset by the number shown.")
    if data.get("results"):
        print("Use the reference to inspect the original revision.")


def run(cfg, args):
    if getattr(args, "details", False) and (args.action not in ("status", "sync", "refresh") or _targets(args)):
        sys.exit("Use --details with knowledge status, sync or refresh without a live target.")
    if args.action == "resume" and not args.value and not args.json:
        from commands import credentials, intentions, maintenance
        if not credentials.private() or any((args.folder, args.question, args.inspect, args.product, args.project, args.workstream,
                                             args.source, args.save, args.context, args.as_of, args.assist,
                                             args.retrieval != "auto", _targets(args))):
            sys.exit("Use pm knowledge resume alone in a private terminal, or give a saved name.")
        try:
            return intentions.resume(cfg)
        except (maintenance.Back, EOFError, KeyboardInterrupt):
            print("Stopped. Saved selections retained.")
            return
    code = 0
    with redirect_stdout(sys.stderr):
        try:
            progress.start("Checking local knowledge and source scope")
            with knowledge.connect(cfg) as db:
                if args.action in ("sync", "refresh", "recover", "purge") and not _targets(args):
                    with knowledge.writer(cfg):
                        data = _run(db, cfg, args)
                else:
                    data = _run(db, cfg, args)
            if data.get("diagnostic", {}).get("status") == "unavailable":
                code = 1
            if args.action in ("sync", "refresh", "recover") and "coverage" in data and any(
                    s["status"] != "complete" or s.get("full_due") or s.get("held") for s in data["coverage"].values()):
                code = 1
        except (KeyboardInterrupt, EOFError):
            message = "Live read cancelled. No extracts saved." if _targets(args) else "Cancelled. Repeat the same scoped sync to resume." if args.action in ("sync", "refresh") else "Cancelled."
            if args.action == "recover":
                message = "Recovery stopped. Completed groups saved. Return to guided Doctor."
            data, code = {"error": message}, 130
        except PermissionError:
            data, code = {"error": "Access unavailable. Check the approved location and permissions."}, 1
        except InputError as exc:
            data, code = {"error": _safe(exc)}, 2
        except Fault as exc:
            from core.diagnostics import explain
            data, code = {"error": explain(exc) + " Check the original and use guided Doctor to verify."}, 1
        except ValueError:
            data, code = {"error": "Invalid input or source record. Check settings and retry."}, 2
        except (sqlite3.Error, OSError, KeyError, TypeError):
            data, code = {"error": "Cannot read or update knowledge. Check settings and local storage."}, 1
        except Exception as exc:
            from core.diagnostics import explain
            data, code = {"error": explain(exc)}, 1
        finally:
            progress.finish()
    if args.json:
        print(json.dumps(data, ensure_ascii=True))
    elif "error" in data:
        print(data["error"], file=sys.stderr)
    elif args.action == "status" or (args.action in ("sync", "refresh") and not _targets(args)
                                    and data.get("coverage")):
        from commands import knowledge_status
        knowledge_status.show(cfg, args, data)
    else:
        _print(data)
        if data.get("outcome") and args.action in ("ask", "resume"):
            from commands import credentials, maintenance
            stale = [name for name, state in data["coverage"].items() if state["status"] == "stale"]
            if stale and credentials.private():
                try:
                    source = maintenance.choose("Which outdated copy would you like to check?",
                                                [(name, name) for name in stale])
                    if maintenance.finish_check(maintenance.verify(cfg, source)):
                        print("Ask the question again to check the new evidence.")
                except (maintenance.Back, EOFError, KeyboardInterrupt):
                    print("Checks stopped. The answer above used the earlier information.")
        if data.get("verify"):
            from commands import maintenance
            maintenance.after_save(cfg, data["revision"], data["verify"])
        if data.get("saved"):
            from core.next_steps import suggest
            suggest(cfg, "Select saved work privately", "knowledge resume")
        if args.action == "sync" and not code and not _targets(args) and not args.folder:
            from core.next_steps import suggest
            if args.source:
                suggest(cfg, "Review verification", "knowledge status --source " + args.source)
            else:
                suggest(cfg, "Review verification", "knowledge status")
    if code:
        sys.exit(code)
    return data
