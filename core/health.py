"""Bounded private operational summaries. Never used to grant evidence access."""
import json
import sqlite3
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core import knowledge, knowledge_sources, paths, resources, state
from core.diagnostics import InputError


def path(cfg):
    profile = resources.canonical(cfg.get("_config_path") or paths.config_file())
    return Path(paths.local_dir(cfg)) / ("maintenance-" + knowledge.digest(profile)[:20] + ".json")


def read(cfg):
    try:
        result = json.loads(path(cfg).read_text(encoding="utf-8"))
        if (isinstance(result, dict) and isinstance(result.get("reminders", {}), dict)
                and all(isinstance(v, str) and date.fromisoformat(v).isoformat() == v
                        for v in result.get("reminders", {}).values())):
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
        if fields.get("review") and not data.get("review"):
            fields["review_started"] = knowledge.now()
        data.update(fields)
        state.save_state(str(file), data)


def automation(cfg, now=None):
    item = _timer(cfg, now)
    return item.message if item else ""


def _timer(cfg, now=None):
    def alert(message, kind="schedule"):
        return Incident(kind, "", message, "timer", 1, str(read(cfg).get("timer", "")))

    now = now or datetime.now(timezone.utc)
    try:
        file = Path(paths.local_dir(cfg)) / "schedule.json"
        jobs = json.loads(file.read_text(encoding="utf-8"))["jobs"]
        job = next((j for j in jobs if j["name"] == "knowledge"), None)
        if not job:
            return ""
        args = job["args"]
        if resources.canonical(args[args.index("--config")+1]) != resources.canonical(cfg["_config_path"]):
            return alert("Refresh schedule points to a different settings file.")
        if job.get("registration") == "failed":
            return alert("Task registration failed. Check scheduling.")
        if "--scheduled" not in args:
            return alert("Legacy schedule. Starts unconfirmed until registration is renewed.", "unconfirmed")
        last = read(cfg).get("timer")
        if not last and not job.get("created"):
            return alert("Scheduled start unconfirmed.", "unconfirmed")
        start = datetime.fromisoformat(last or job["created"])
        if job.get("created") and start < datetime.fromisoformat(job["created"]):
            last = None
            start = datetime.fromisoformat(job["created"])
        if now - start > timedelta(hours=job.get("interval", 12) + 1):
            return alert("Expected refresh overdue. Scheduled start unconfirmed.", "unconfirmed")
        if not last and job.get("registration") != "registered":
            return alert("Crontab snippet saved. Installation unconfirmed.", "unconfirmed")
    except FileNotFoundError:
        return ""
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
        return alert("Schedule status unknown. Check scheduling.")
    return ""


def limitation(v):
    files = v.get("files") or {}
    return (v.get("status") != "complete" or v.get("decline") or v.get("held") or v.get("unindexed")
            or files.get("skipped_files") or files.get("skipped_directories")
            or ("files" in v and not v.get("indexed")))


def inspect(cfg):
    names = knowledge_sources.configured(cfg)
    if not (Path(paths.local_dir(cfg)) / "knowledge.sqlite").is_file():
        return {s: {"status": "not collected"} for s in names}
    try:
        with knowledge.connect(cfg) as db:
            return knowledge.status(db, cfg, names)
    except (sqlite3.Error, OSError, ValueError):
        return {s: {"status": "unavailable", "cause": "storage"} for s in names}


@dataclass(frozen=True)
class Incident:
    kind: str
    source: str
    message: str
    action: str
    priority: int
    episode: str = ""
    until: str = ""

    @property
    def next_step(self):
        return {"storage": "Check private storage", "wiki": "Repair Confluence binding",
                "review": "Resume settings review", "coverage": "Review coverage",
                "timer": "Check automation", "check": "Check live access",
                "settings": "Check active settings", "diagnose": "Explain skipped documents"}.get(
                    self.action, "Continue verification")

    @property
    def key(self):
        return knowledge.digest([self.kind, self.source, self.episode])


def _problem(name, scan):
    code = scan.get("cause")
    decision = knowledge.recovery(scan)
    status = scan["status"]
    if code == "storage":
        return "storage", "storage", 0
    if name == "confluence" and code in ("scope", "missing", "record"):
        return "binding", "wiki", 0
    if scan.get("inventory_changed") or scan.get("restarted") and scan.get("restart_required"):
        return "inventory", "sync " + name, 1 if decision == "restart" else 0
    if decision == "access" or code in ("login", "denied", "missing"):
        return "access", "diagnose" if name.startswith("files:") else "check", 0
    if code in ("scope", "pagination", "changed"):
        return "configuration", "settings", 0
    if status == "stale":
        return "expired", "sync " + name, 1
    if decision == "wait":
        return "delay", "sync " + name, 1
    if status in ("settings changed", "not collected", "interrupted", "partial", "unavailable"):
        return "verification", "sync " + name, int(decision != "intervene")
    return "unknown", "settings", 1


def concerns(cfg, coverage):
    items = []
    for source, v in coverage.items():
        status = v["status"]
        if status != "complete":
            kind, action, priority = _problem(source, v)
            detail = " ".join(filter(None, [status, v.get("cause"), v.get("stage")]))
            stalls = v.get("stalls", 0)
            repeat = f" ({stalls} attempts without progress)" if stalls > 1 else ""
            episode = knowledge.digest([v.get("last_complete"), v.get("cause"), min(stalls, 3),
                                        knowledge.boundary(cfg, source)])
            items.append(Incident(kind, source, f"{source} {detail}{repeat}. Evidence withheld.",
                                  action, priority, episode))
        if v.get("decline") or status == "complete" and limitation(v):
            counts = v.get("last_counts") or [v.get("indexed")]
            files = v.get("files", {})
            episode = knowledge.digest([knowledge.boundary(cfg, source), v.get("incident"), counts,
                                        files.get("skipped_files"), files.get("skipped_directories")])
            message = v.get("decline") or ("Newer live information. Verify again."
                                            if v.get("held") else "Check skipped content.")
            items.append(Incident("coverage", source, f"{source} limited. " + message,
                                  "coverage", 2, episode))
    timer = _timer(cfg)
    if timer:
        items.append(timer)
    memory = read(cfg)
    if memory.get("unknown"):
        items.append(Incident("memory", "", "Maintenance memory unavailable.", "storage", 0))
    if memory.get("review"):
        items.append(Incident("review", "", "Settings review paused.", "review", 2,
                              str(memory.get("review_started", ""))))
    dates = memory.get("reminders", {})
    today = date.today().isoformat()
    items = [replace(i, until=dates[i.key]) if i.priority and dates.get(i.key, "") > today else i
             for i in items]
    return sorted(items, key=lambda i: (bool(i.until), i.priority, i.source))


def limited(cfg, args):
    """Boolean only. Never put private incident details into audience material."""
    try:
        coverage = inspect(cfg)
        scope = {k: getattr(args, k, None) for k in ("project", "workstream", "product")}
        for key in ("product", "workstream"):
            if scope[key]:
                values = [r["abbrev"] for r in cfg.get(key+"s", [])
                          if scope[key].casefold() in (r["abbrev"].casefold(), (r.get("name") or "").casefold())]
                scope[key] = values[0] if len(values) == 1 else None
        return any(limitation(coverage[s]) for s in knowledge_sources.relevant(cfg, coverage, scope))
    except Exception:
        return True


def summary(cfg, coverage=None):
    try:
        items = concerns(cfg, inspect(cfg) if coverage is None else coverage)
        if not items:
            return ""
        tail = "" if items[0].until else " Open pm doctor --guided."
        return " ".join(i.message + (f" Reminder deferred to {i.until}." if i.until else "")
                        for i in items[:2]) + (f" Plus {len(items)-2} more." if len(items)>2 else "") + tail
    except Exception:
        return "Knowledge health unknown. Check pm doctor --guided."


def due(choice, value=None, today=None):
    today = today or date.today()
    day = today + timedelta(days=1)
    if choice == "working":
        while day.weekday() > 4:
            day += timedelta(days=1)
    if choice == "date":
        try:
            day = date.fromisoformat(value)
            if day <= today:
                raise ValueError
        except (ValueError, TypeError):
            raise InputError("Choose a future local date in YYYY-MM-DD form.")
    return day.isoformat()


def defer(cfg, items, until=None):
    item = items[0]
    if not item.priority:
        raise InputError("Critical checks remain active.")
    file = path(cfg)
    file.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    with resources.guard(file, "maintenance"):
        data = read(cfg)
        if data.get("unknown"):
            raise InputError("Cannot update reminders. Check private storage.")
        reminders = {k: v for k, v in data.get("reminders", {}).items() if v > date.today().isoformat()}
        reminders.pop(item.key, None)
        if until != "":
            reminders[item.key] = until or due("tomorrow")
        data["reminders"] = dict(list(reminders.items())[-128:])
        data.pop("deferred", None)
        data.pop("until", None)
        state.save_state(str(file), data)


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
