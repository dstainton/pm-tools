"""Private pointers to generated work. Do not store report text in the index."""
import datetime as dt
import hashlib
import json
import os
import sys
import uuid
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


def _committed(item):
    """Only the atomic comparison replacement can commit an advancing report."""
    if item.get("complete"):
        return True
    if not item.get("receipt"):
        return False
    try:
        return state.load_checkpoint(item["checkpoint"]).get("_draft_receipt") == item["receipt"]
    except SystemExit:
        return False


def _seal_previous(root, checkpoint):
    """Preserve the last committed copy before replacing its single receipt."""
    receipt = state.load_checkpoint(checkpoint).get("_draft_receipt")
    if not isinstance(receipt, dict):
        return
    key = receipt.get("item")
    if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        return
    pointer = root / ("item-" + key + ".json")
    if pointer.is_symlink():
        sys.exit("Check the private draft records before replacing the comparison.")
    # The receipt identifies a copy by its original path, even after a retry.
    item = state.load_checkpoint(pointer)
    if item.get("receipt") == receipt:
        item.pop("receipt")
        item.pop("checkpoint")
        state.save_state(pointer, dict(item, complete=True))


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
            if item["kind"] == "report":
                if _committed(item):
                    item["complete"] = True
                else:
                    if not include_missing or not os.path.isfile(item["path"]):
                        continue
                    item["private"] = ("Incomplete save" if "complete" in item else "Save not verified") + ". Private only."
                    if "revision" not in item:
                        # Interrupted before registration. Pin the surviving bytes for private inspection only.
                        item["revision"] = resources.revision(item["path"])
                        if item.get("companion") and os.path.isfile(item["companion"]):
                            item["companion_revision"] = resources.revision(item["companion"])
                        else:
                            item.pop("companion", None)
                item.pop("receipt", None)
                item.pop("checkpoint", None)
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


def report_revisions(markdown, companion_text):
    """Pin the UTF-8 bytes the text writer will produce, including native newlines."""
    def revision(text):
        return hashlib.sha256(text.replace("\n", os.linesep).encode("utf8")).hexdigest()

    expected = {"revision": revision(markdown)}
    if companion_text is not None:
        expected["companion_revision"] = revision(companion_text)
    return expected


def _verify_report(item):
    for field, pin, label in (("path", "revision", "Report"), ("companion", "companion_revision", "Companion JSON")):
        if field in item:
            path = item[field]
            if (not item.get(pin) or os.path.islink(path) or not os.path.isfile(path)
                    or resources.revision(path) != item[pin]):
                sys.exit(f"{label} changed or missing. Inspect the retained files privately and prepare a fresh copy.")


def _commit_report(path, data, item, verify):
    """Check both sides of the final rename while holding the publication locks."""
    target = Path(path)
    original = target.read_bytes() if target.exists() else None
    try:
        state.save_state(path, data, before_commit=verify)
    finally:
        try:
            _verify_report(item)
        except (SystemExit, OSError):
            # A non-cooperating writer can race the rename itself. Undo only
            # our own replacement, never a different writer's checkpoint.
            if not target.is_symlink() and state.load_checkpoint(target) == data:
                if original is None:
                    target.unlink()
                else:
                    with resources.replacement(target, newline="") as out:
                        out.write(original.decode("utf8"))
            raise


@contextmanager
def destination(cfg, args, path, kind=None, audience="", period="", checkpoint=None,
                comparison=None, expected=None, expected_files=None, **extra):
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
        if not kind:
            yield path
            return
        root = folder(cfg)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        absolute = os.path.abspath(path)
        pointer = root / ("item-" + digest(absolute) + ".json")
        item = dict(kind=kind, audience=audience, scope=scope, scope_id=scope_identity(cfg, scope),
                    period=period, saved=dt.datetime.now().astimezone().isoformat(), path=absolute, **extra)
        if kind in ("brief", "report"):
            # A product and a workstream can have the very same member list.
            item["workstream_only"] = bool(getattr(args, "workstream", None))
        if paired:
            item["companion"] = companion(absolute)
        if kind == "report":
            # Reserve the path before exposing either file, including to standalone publish.
            item["complete"] = False
            with resources.replacement(pointer) as out:
                json.dump(item, out)
        yield path
        if kind != "report":
            item["revision"] = resources.revision(path)
            if not item["revision"] or os.path.islink(path):
                sys.exit("Draft missing or changed. Check the output folder.")
            state.save_state(pointer, item)
            return

        # Never adopt the revision of a file observed after preview.
        item.update(expected_files or {})
        _verify_report(item)
        if comparison is None:
            item["complete"] = True
        else:
            resources.check(checkpoint, expected)
            _seal_previous(root, checkpoint)
            receipt = dict(item=digest(absolute), token=uuid.uuid4().hex)
            item.update(receipt=receipt, checkpoint=os.path.abspath(checkpoint))
            comparison = dict(comparison, _draft_receipt=receipt)

        def verify():
            resources.check(checkpoint, expected)
            _verify_report(item)

        if comparison is None:
            _commit_report(pointer, item, item, verify)
        else:
            state.save_state(pointer, item, before_commit=verify)

            def verify_registered():
                verify()
                if pointer.is_symlink() or state.load_checkpoint(pointer) != item:
                    sys.exit("Draft registration changed. Review the saved files privately.")

            _commit_report(checkpoint, comparison, item, verify_registered)


@contextmanager
def draft(cfg, args, path, kind, audience, period, checkpoint, expected, comparison, **extra):
    """Hold both publication locks through registration and comparison."""
    target = None
    rendering = False
    try:
        folder(cfg).mkdir(mode=0o700, parents=True, exist_ok=True)
        with ExitStack() as locks:
            with destination(cfg, args, path, kind, audience, period, checkpoint,
                             comparison=comparison, expected=expected, **extra) as target:
                locks.enter_context(resources.publishing(checkpoint, expected, target))
                rendering = True
                yield target
                rendering = False
            if kind != "report" and comparison is not None:
                resources.check(checkpoint, expected)
                state.save_state(checkpoint, comparison)
    except (OSError, SystemExit, KeyboardInterrupt) as error:
        # An interrupt after the atomic rename must not advise a second save.
        if kind == "changes" and target and not rendering:
            try:
                committed = state.load_checkpoint(checkpoint).get("_comparison_id") == comparison["_comparison_id"]
            except (SystemExit, OSError, AttributeError):
                committed = None
            if committed is not False:
                print("Comparison saved before interruption." if committed else "Comparison could not be verified.",
                      "Check the report and comparison date before retrying.", file=sys.stderr)
                raise
        if kind == "report" and target and not rendering:
            pointer = folder(cfg) / ("item-" + digest(os.path.abspath(target)) + ".json")
            try:
                committed = _committed(state.load_checkpoint(pointer))
            except SystemExit:
                committed = False
            if committed:
                print("Report saved before interruption. Check Saved work before continuing.", file=sys.stderr)
                raise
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
