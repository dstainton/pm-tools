"""Local, private questions and selections. Never store retrieved passages."""
from core.diagnostics import InputError
from core import artifacts, resources
import json
import re
from pathlib import Path

from core import knowledge, paths, state


def _path(cfg, name):
    if not name or not re.fullmatch(r"[\w-]{1,48}", name):
        raise InputError("Choose a private name of 1 to 48 letters, digits, underscores or hyphens.")
    folder = Path(paths.local_dir(cfg)) / "private"
    path = folder / ("saved-" + name + ".json")
    if folder.is_symlink() or path.is_symlink():
        raise InputError("Use a private local folder without links.")
    return path


def save(cfg, name, kind, **data):
    path = _path(cfg, name)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with resources.guard(path, "private selection"):
        if path.exists():
            raise InputError("Name already saved. Choose a different name or use pm knowledge forget NAME --yes.")
        if cfg.get("_config_path"):
            data["_owner"] = artifacts.profile(cfg)
        state.save_state(str(path), dict(kind=kind, saved=knowledge.now(), **data))


def load(cfg, name, kind):
    path = _path(cfg, name)
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        if (isinstance(data, dict) and data.get("kind") == kind
                and ("_owner" not in data or data["_owner"] == artifacts.profile(cfg))):
            return data
    except (ValueError, OSError):
        pass
    raise InputError("Private selection unavailable. Check its name and local storage.")


def forget(cfg, name):
    path = _path(cfg, name)
    with resources.guard(path, "private selection"):
        record = state.load_checkpoint(path)
        if "_owner" in record and record["_owner"] != artifacts.profile(cfg):
            raise InputError("Selection unavailable in this profile.")
        path.unlink()


def references(cfg, name, numbers):
    saved = load(cfg, name, "question")
    if not numbers or any(n < 1 or n > len(saved["references"]) for n in numbers):
        raise InputError("Use citation numbers from the original saved question.")
    return [saved["references"][n-1] for n in numbers]


def _label(item, key):
    saved = item["saved"][:19].replace("T", " ")
    scope = item.get("scope") or item
    details = [f"{field} {scope[field]}" for field in ("workstream", "product", "project", "source")
               if scope.get(field)]
    if item["kind"] == "meeting":
        if item.get("streams") and not scope.get("workstream"):
            details.append("streams " + ", ".join(item["streams"]))
        if item.get("profile"):
            details.append("audience " + item["profile"])
        period = item.get("period") or {}
        if period.get("sprint_id"):
            details.append("Sprint " + str(period["sprint_id"]))
        elif item.get("since"):
            details.append("since " + item["since"])
    elif item.get("as_of"):
        details.append("as of " + item["as_of"])
    scope_text = ", ".join(details) or "No scope filter"
    return f"{item['kind']} | {scope_text} | {str(item[key])[:80]} | {saved} UTC"


def catalogue(cfg):
    """Recognizable choices in the private terminal only. No passages or history."""
    folder = Path(paths.local_dir(cfg)) / "private"
    if folder.is_symlink():
        raise InputError("Check private storage.")
    choices = []
    for path in folder.glob("saved-*.json"):
        name = path.stem[len("saved-"):]
        for kind, key in (("question", "question"), ("meeting", "audience")):
            try:
                item = load(cfg, name, kind)
                label = _label(item, key)
                choices.append((item["saved"], (label, name, kind)))
                break
            except (KeyError, TypeError, ValueError):
                continue
    # Several bookmarks can share a second, even in the same scope.
    from collections import Counter
    counts = Counter(row[0] for _, row in choices)
    seen = Counter()
    result = []
    for _, (label, name, kind) in sorted(choices, reverse=True):
        seen[label] += 1
        if counts[label] > 1:
            label += f" | save {seen[label]} of {counts[label]} (newest first)"
        result.append((label, name, kind))
    return result
