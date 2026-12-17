"""Bounded private operational summaries. Never used to grant evidence access."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import knowledge, knowledge_sources, paths, resources, state


def path(cfg):
    profile = resources.canonical(cfg.get("_config_path") or paths.config_file())
    return Path(paths.local_dir(cfg)) / ("maintenance-" + knowledge.digest(profile)[:20] + ".json")


def read(cfg):
    try:
        result = json.loads(path(cfg).read_text(encoding="utf-8"))
        if isinstance(result, dict):
            return result
    except FileNotFoundError:
        return {}
    except (ValueError, OSError):
        pass
    return {"unknown": True}


def remember(cfg, **fields):
    file = path(cfg)
    file.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    with resources.guard(file, "maintenance"):
        data = read(cfg)
        if data.get("unknown"):
            raise ValueError("Cannot safely update maintenance memory. Check private storage.")
        data.update(fields)
        state.save_state(str(file), data)


def automation(cfg, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        file = Path(paths.local_dir(cfg)) / "schedule.json"
        jobs = json.loads(file.read_text(encoding="utf-8"))["jobs"]
        job = next((j for j in jobs if j["name"] == "knowledge"), None)
        if not job:
            return ""
        args = job["args"]
        if resources.canonical(args[args.index("--config")+1]) != resources.canonical(cfg["_config_path"]):
            return "Refresh schedule points to a different settings file."
        if job.get("registration") == "failed":
            return "Task registration failed. Check scheduling."
        if "--scheduled" not in args:
            return "Legacy schedule. Starts unconfirmed until registration is renewed."
        last = read(cfg).get("timer")
        if not last and not job.get("created"):
            return "Scheduled start unconfirmed."
        start = datetime.fromisoformat(last or job["created"])
        if job.get("created") and start < datetime.fromisoformat(job["created"]):
            last = None
            start = datetime.fromisoformat(job["created"])
        if now - start > timedelta(hours=13):
            return "Expected refresh overdue. Scheduled start unconfirmed."
        if not last and job.get("registration") != "registered":
            return "Crontab snippet saved. Installation unconfirmed."
    except FileNotFoundError:
        return ""
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
        return "Schedule status unknown. Check scheduling."
    return ""


def limitation(v):
    files = v.get("files") or {}
    return (v.get("status") != "complete" or v.get("decline") or v.get("unindexed")
            or files.get("skipped_files") or files.get("skipped_directories")
            or ("files" in v and not v.get("indexed")))


def inspect(cfg):
    names = knowledge_sources.configured(cfg)
    if not (Path(paths.local_dir(cfg)) / "knowledge.sqlite").is_file():
        return {s: {"status": "not collected"} for s in names}
    with knowledge.connect(cfg) as db:
        return knowledge.status(db, cfg, names)


def concerns(cfg, coverage):
    """Rank consequences. A deferred nudge never hides withheld or missing evidence."""
    items = []
    for source, v in coverage.items():
        status = v["status"]
        cause = v.get("cause") or ""
        detail = " ".join(filter(None, [status, cause, v.get("stage") if cause else ""]))
        if status != "complete":
            critical = status == "restricted" or cause in ("scope", "pagination", "denied", "login")
            repeat = f" ({v['stalls']} attempts without progress)" if v.get("stalls", 0) > 1 else ""
            items.append((0 if critical else 1, source, f"{source} {detail}{repeat}. Evidence withheld."))
        elif limitation(v):
            items.append((2, source, f"{source} limited. " + (v.get("decline") or "Check skipped content.")))
        elif v.get("recovered"):
            items.append((3, source, f"{source} verified again after interruption."))
    timer = automation(cfg)
    if timer:
        items.append((1, "", timer))
    memory = read(cfg)
    if memory.get("unknown"):
        items.append((1, "", "Maintenance memory unavailable."))
    if memory.get("review"):
        items.append((2, "", "Settings review paused."))
    return sorted(items)


def fingerprint(items):
    return knowledge.digest([row for row in items if row[0] < 3])


def summary(cfg, coverage=None):
    try:
        items = concerns(cfg, inspect(cfg) if coverage is None else coverage)
        if not items:
            return ""
        memory = read(cfg)
        deferred = (memory.get("deferred") == fingerprint(items)
                    and knowledge.now() < memory.get("until", "") and items[0][0] > 0)
        tail = "" if deferred or items[0][0] == 3 else " Open pm doctor --guided."
        return " ".join(i[2] for i in items[:2]) + (f" Plus {len(items)-2} more." if len(items)>2 else "") + tail
    except Exception:
        return "Knowledge health unknown. Check pm doctor --guided."


def defer(cfg, items):
    until = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    remember(cfg, deferred=fingerprint(items), until=until)


def same_binding(cfg, key, pid):
    """A previously observed legacy title cannot silently switch identity."""
    if not cfg.get("_config_path"):
        return True
    token = knowledge.digest([(cfg.get("confluence") or {}).get("base_url"), key])
    identity = knowledge.digest(str(pid))
    file = path(cfg)
    try:
        file.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        with resources.guard(file, "legacy identity"):
            data = read(cfg)
            pins = data.setdefault("bindings", {})
            if data.get("unknown") or not isinstance(pins, dict):
                return False
            if token in pins:
                return pins[token] == identity
            if len(pins) >= 512:
                return False
            pins[token] = identity
            state.save_state(str(file), data)
            return True
    except (OSError, SystemExit):
        return False
