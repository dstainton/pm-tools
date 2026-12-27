"""Private pointers to generated work. Do not store report text in the index."""
import datetime as dt
import hashlib
import json
import os
import sys
from contextlib import contextmanager, ExitStack
from pathlib import Path

from core import paths, resources, state


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def profile(cfg):
    jira = cfg.get("jira", {})
    return digest([resources.canonical(cfg.get("_config_path") or "config.yaml"),
                   jira.get("base_url"), jira.get("email")])


def binding(cfg, streams):
    # Include expanded scope rules and material settings. Ignore run caches.
    return digest([profile(cfg), cfg.get("_proposal_revision", cfg.get("_revision")), cfg.get("membership"),
                   cfg.get("scopes"), cfg.get("products"),
                   [{k: v for k, v in ws.items() if not k.startswith("_")} for ws in streams]])


def folder(cfg):
    return Path(paths.local_dir(cfg)) / "drafts" / profile(cfg)


def scope_identity(cfg, scope):
    """Invalidate private pointers if the owner, membership, or disclosure policy changes."""
    relevant = {key: cfg.get(key) for key in ("membership", "products", "registers", "audiences",
                                              "queries", "scopes", "blocked")}
    streams = [{k: v for k, v in w.items() if not k.startswith("_")}
               for w in cfg.get("workstreams", []) if w.get("abbrev") in scope]
    return digest([profile(cfg), cfg.get("jira", {}).get("project"),
                   (cfg.get("confluence") or {}).get("base_url"), relevant, streams])


def catalogue(cfg, kinds, *, include_missing=False):
    rows = []
    root = folder(cfg)
    try:
        if root.is_symlink():
            sys.exit("Saved folder unavailable. Check the original folder.")
        refs = [ref for ref in root.iterdir() if ref.match("item-*.json")]
    except FileNotFoundError:
        return []
    except OSError:
        sys.exit("Saved folder unavailable. Check permissions.")
    for ref in refs:
        if ref.is_symlink() or not ref.is_file():
            sys.exit("Saved list unavailable. Check the private draft records.")
        item = state.load_checkpoint(ref)
        if (item.get("kind") in kinds and item.get("scope_id") == scope_identity(cfg, item["scope"])
                and ref.name == "item-" + digest(item["path"]) + ".json" and (include_missing or os.path.isfile(item["path"]))):
            rows.append(item)
    return sorted(rows, key=lambda r: (dt.datetime.fromisoformat(r["saved"]).timestamp(), r["path"]), reverse=True)


def previous_link(cfg, kind, code, token, date):
    """Link only a verified copy of this exact comparison, in private output."""
    from core import locations
    if token:
        for row in catalogue(cfg, {kind}):
            if ((row.get("comparisons") or {}).get(code) == token
                    and not os.path.islink(row["path"]) and resources.revision(row["path"]) == row["revision"]):
                return locations.link(date, Path(row["path"]).as_uri())
    return date


def _available(path, paired):
    stem, ext = os.path.splitext(path)
    candidate = path
    version = 1
    while os.path.lexists(candidate) or (paired and os.path.lexists(companion(candidate))):
        version += 1
        candidate = f"{stem}-v{version}{ext}"
    return candidate


def companion(path):
    stem, ext = os.path.splitext(path)
    return stem + ".json" if ext == ".md" else path + ".json"


@contextmanager
def destination(cfg, args, path, kind=None, audience="", period="", checkpoint=None, **extra):
    """Serialize name selection and atomic creation, including a report's JSON sibling."""
    with resources.guard(os.path.join(os.path.dirname(path), ".pm-output"), "output folder"):
        paired = kind == "report" and getattr(args, "json", False)
        for target in ([path, companion(path)] if paired else [path]):
            if checkpoint and resources.canonical(target) == resources.canonical(checkpoint):
                sys.exit("Output and checkpoint need different file names.")
            if os.path.lexists(target) and (os.path.islink(target) or not os.path.isfile(target)):
                sys.exit("Output requires a regular file. Check the destination. Previous memory unchanged.")
        scope = [w["abbrev"] for w in cfg.get("_workstreams", [])]
        path = _available(path, paired)
        if checkpoint and any(resources.canonical(candidate) == resources.canonical(checkpoint)
                              for candidate in ([path, companion(path)] if paired else [path])):
            sys.exit("Output and checkpoint need different file names.")
        yield path
        if kind:
            root = folder(cfg)
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            absolute = os.path.abspath(path)
            if paired:
                other = companion(absolute)
                revision = resources.revision(other)
                if not revision or os.path.islink(other):
                    sys.exit("Companion missing or changed. Check the output folder.")
                extra.update(companion=other, companion_revision=revision)
            item = dict(kind=kind, audience=audience, scope=scope, scope_id=scope_identity(cfg, scope),
                        period=period,
                        saved=dt.datetime.now().astimezone().isoformat(),
                        path=absolute, revision=resources.revision(path), **extra)
            state.save_state(root / ("item-" + digest(absolute) + ".json"), item)


@contextmanager
def draft(cfg, args, path, kind, audience, period, checkpoint, expected, comparison, **extra):
    """Hold both publication locks through registration and comparison."""
    target = None
    rendering = False
    try:
        folder(cfg).mkdir(mode=0o700, parents=True, exist_ok=True)
        with ExitStack() as locks:
            with destination(cfg, args, path, kind, audience, period, checkpoint, **extra) as target:
                locks.enter_context(resources.publishing(checkpoint, expected, target))
                rendering = True
                yield target
                rendering = False
            if comparison is not None:
                resources.check(checkpoint, expected)
                state.save_state(checkpoint, comparison)
    except (OSError, SystemExit, KeyboardInterrupt) as error:
        print("Draft incomplete. Comparison not advanced by this run. "
              "Check the output folder, local drafts directory, permissions, and free space.",
              file=sys.stderr)
        if target and os.path.isfile(target):
            print(f"Inspect any retained output privately at {target} before retrying.", file=sys.stderr)
        if isinstance(error, OSError) and not rendering:
            sys.exit("Cannot save draft. Check local storage and retry.")
        raise


def save(cfg, args, path, text, kind=None, **extra):
    with destination(cfg, args, path, kind, **extra) as target:
        with resources.replacement(target) as fh:
            fh.write(text)
    return target


def personal(cfg, args, path, text):
    """Refresh an unchanged current view in place only for the identical selection."""
    if not cfg.get("_config_path"):
        # An unbound library call cannot establish ownership of an earlier file.
        return save(cfg, args, path, text)
    scope = [w["abbrev"] for w in cfg.get("_workstreams", cfg.get("workstreams", []))]
    identity = digest([resources.canonical(path), scope_identity(cfg, scope), scope,
                       *(getattr(args, key, None) for key in ("product", "workstream", "who", "sprint",
                                                             "since", "days", "summary"))])
    root = folder(cfg)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    index = root / ("personal-" + identity + ".json")
    with resources.guard(os.path.join(os.path.dirname(path), ".pm-output"), "output folder"):
        previous = state.load_checkpoint(index)
        target = previous.get("path", path)
        if (os.path.islink(target) or os.path.dirname(os.path.abspath(target)) != os.path.dirname(os.path.abspath(path))
                or resources.revision(target) != previous.get("revision")):
            target = _available(path, False)
        with resources.replacement(target) as fh:
            fh.write(text)
        state.save_state(index, dict(path=target, revision=resources.revision(target)))
    return target
