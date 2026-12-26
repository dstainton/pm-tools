"""`pm note` / `pm inbox` — capture now, file later.

Capture is instant and offline. Filing happens from the inbox, with a
model suggestion you can edit, and a Jira create that is previewed first.
"""

import datetime as dt
import json
import os
import sys
import tempfile

from core import conventions, model, paths, products as product_core, prompts, resources, writes


def _invalid_number(value):
    raise ValueError


def _unique_fields(pairs):
    # json.load otherwise silently keeps only the last copy of a field.
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _date(value):
    day = dt.date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError
    return day


def _timing(note, args):
    follow = getattr(args, "follow_up", None)
    if follow is False and getattr(args, "action", None) == "edit":
        if getattr(args, "review", None) or getattr(args, "due", None):
            sys.exit("Choose dates or --clear-follow-up. Nothing changed.")
        note["follow_up"] = False
        for field in ("review", "due"):
            note.pop(field, None)
    elif follow:
        note["follow_up"] = True
    for field in ("review", "due"):
        value = getattr(args, field, None)
        if value is not None:
            try:
                _date(value)
            except (TypeError, ValueError):
                sys.exit(f"Use YYYY-MM-DD for --{field}. Nothing changed.")
            note[field] = value
            note["follow_up"] = True


def reminder(note, today):
    """Deferral cannot conceal a deadline due today or in the next three days."""
    due = _date(note["due"]) if note.get("due") else None
    review = _date(note["review"]) if note.get("review") else None
    days = (due - today).days if due else None
    if due and days <= 3:
        label = "Overdue" if days < 0 else "Due today" if not days else "Due soon"
        return (0 if days < 0 else 1 if not days else 2, due, f"{label} {due}")
    if review and review > today:
        return None
    if review:
        return (3, review, f"Review {review}" + (f" | due {due}" if due else ""))
    return (4, due, f"Due {due}") if due else (5, today, "")


def _validate(store):
    if not isinstance(store, dict) or not isinstance(store.get("notes"), list):
        raise ValueError
    following = store.get("next")
    if type(following) is not int or following < 1:
        raise ValueError
    seen = set()
    for note in store["notes"]:
        if not isinstance(note, dict) or not isinstance(note.get("text"), str):
            raise ValueError
        n = note.get("n")
        if type(n) is not int or not 0 < n < following or n in seen:
            raise ValueError
        seen.add(n)
        for field in ("review", "due"):
            if field in note:
                if not isinstance(note[field], str):
                    raise ValueError
                _date(note[field])
        if not isinstance(note.get("at", ""), str):
            raise ValueError
        if not isinstance(note.get("follow_up", False), bool):
            raise ValueError
        if not isinstance(note.get("dropped", False), bool):
            raise ValueError
        for field in ("title", "criteria", "product", "workstream", "created"):
            if note.get(field) is not None and not isinstance(note[field], str):
                raise ValueError


def _load(cfg, *, after_create=False):
    try:
        path = paths.inbox_path(cfg)
        try:
            fh = open(path, encoding="utf-8")
        except FileNotFoundError:
            # A dangling link or an existing entry is not a fresh inbox.
            try:
                os.lstat(path)
            except FileNotFoundError:
                return {"next": 1, "notes": []}
            raise
        with fh:
            store = json.load(fh, object_pairs_hook=_unique_fields, parse_constant=_invalid_number)
        _validate(store)
        return store
    except OSError:
        reason = "Cannot read inbox.json. Check the folder, permissions and sync status."
    except (ValueError, RecursionError):
        reason = "Invalid inbox.json. Keep a copy and restore a known good backup."
    if after_create:
        sys.exit(reason)
    sys.exit(f"{reason} No notes were changed or sent to Jira.")


def _save(cfg, store):
    temp = None
    try:
        path = os.path.realpath(paths.inbox_path(cfg))
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                         dir=os.path.dirname(path), prefix=".inbox-") as fh:
            temp = fh.name
            json.dump(store, fh, indent=2, allow_nan=False)
            fh.flush()
            os.fsync(fh.fileno())
        # Windows requires the temporary handle to be closed before replacement.
        resources.commit_temp(temp, path)
        temp = None
    except (OSError, TypeError, ValueError, RecursionError):
        sys.exit("Could not save inbox.json. The previous inbox is unchanged. "
                 "Check free space, folder permissions and file locks.")
    finally:
        if temp:
            _remove_file(temp)


def _remove_file(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError:
        print(f"Could not remove {os.path.basename(path)}. Check folder permissions.",
              file=sys.stderr)


def _note(cfg, args):
    text = " ".join(getattr(args, "text", None) or [])
    if not text:
        from commands import credentials, setup
        if credentials.private():
            shared = bool((cfg.get("state") or {}).get("shared_path"))
            print("This inbox uses shared storage." if shared else "This note stays in your local inbox.")
            try:
                text = setup._ask("Note text ([Enter] or [Q] cancels): ")
            except (KeyboardInterrupt, EOFError):
                text = ""
            if not text or text.casefold() == "q":
                print("Cancelled. Nothing saved.")
                return
    if not text:
        sys.exit("What should I capture? e.g.  pm note \"customer wants SSO export\"")
    if getattr(args, "linked_issue", None):
        from core import citations, render
        key = args.linked_issue.upper()
        if not citations.is_issue_key(key) or not cfg.get("jira", {}).get("base_url"):
            sys.exit("Choose a valid Jira key and connected profile.")
        text += " | " + render.markdown_link(key, render.browse_url(cfg, key))
    return _capture(cfg, args, text)


@resources.serialized(paths.inbox_path, "inbox")
def _capture(cfg, args, text):
    store = _load(cfg)
    n = store.get("next", 1)
    store["next"] = n + 1
    store.setdefault("notes", []).append({
        "n": n,
        "text": text,
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "workstream": getattr(args, "workstream", None),
        "product": getattr(args, "product", None),
    })
    _timing(store["notes"][-1], args)
    _save(cfg, store)
    print(f"Captured #{n}. Nothing sent to Jira.")
    from core.next_steps import suggest
    if not store["notes"][-1].get("follow_up"):
        suggest(cfg, "Mark this note for follow-up", f"inbox edit {n} --follow-up")
    suggest(cfg, "Read it again", f"inbox list {n}")


def _catalogue(cfg):
    products = product_core.listed_products(cfg)
    streams = cfg.get("workstreams") or []
    lines = ["Products: " + ", ".join(p["abbrev"] for p in products)]
    lines.append("Workstreams: " + ", ".join(
        f"{w['abbrev']} ({w.get('product') or 'UNASSIGNED'})" for w in streams))
    return "\n".join(lines)


def _suggest(cfg, note):
    user = (
        f"{_catalogue(cfg)}\n\n"
        f"Note: {note['text']}\n"
        f"Tagged workstream: {note.get('workstream') or '(none)'}\n"
        f"Tagged product: {note.get('product') or '(none)'}\n\n"
        f"Return the JSON object now."
    )
    raw = model.call_model(cfg["model"], prompts.get(cfg, "inbox.file_note"), user)
    try:
        # Prefer a JSON object even if the model wrapped it.
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end == -1:
            return {}
        data = json.loads(raw[start:end + 1])
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def _list(cfg, args):
    store = _load(cfg)
    notes = [n for n in store.get("notes") or [] if not n.get("dropped")]
    words = (getattr(args, "find", None) or "").casefold().split()
    target = getattr(args, "target", None)
    if words or target is not None:
        notes = [n for n in notes if (target is None or n["n"] == target)
                 and all(word in " ".join(n.get(f) or "" for f in
                         ("title", "criteria", "text", "workstream", "product")).casefold() for word in words)]
        if not notes:
            print("No matching active notes. Try pm inbox.")
            return
    if not notes:
        print("Inbox is empty. Capture with:  pm note \"...\"")
        return
    suggest = getattr(args, "suggest", False)
    if suggest:
        model.announce(cfg["model"], len(notes), "Reviewing notes")
    for note in notes:
        if suggest:
            model.tick(cfg["model"], f"note {note['n']}")
        if note.get("follow_up"):
            print("Private follow-up", *(f"{field} {note[field]}" for field in ("review", "due") if field in note))
        if os.path.exists(_marker(cfg, note["n"])):
            print("Filing pending. Check Jira before retrying. Keep the marker if unsure.")
        from commands.knowledge import _safe
        print(f"#{note['n']}  {_safe(note['text'])}")
        print(f"    {note.get('at', '')[:16].replace('T', ' ')}")
        suggestion = _suggest(cfg, note) if suggest else {}
        title = note.get("title") or suggestion.get("title")
        criteria = note.get("criteria") or suggestion.get("criteria")
        stream = note.get("workstream") or suggestion.get("workstream")
        if note.get("product") or note.get("workstream"):
            print(f"    saved product: {note.get('product') or '—'} · "
                  f"workstream: {note.get('workstream') or '—'}")
        if suggestion:
            print(f"    suggests   {note.get('product') or suggestion.get('product') or '—'} · "
                  f"{stream or '—'} · "
                  f"{suggestion.get('issuetype') or 'Story'}")
        if title:
            print(f"    title      {title}")
        if criteria:
            print(f"    criteria   {criteria}")
        print("")


@resources.serialized(paths.inbox_path, "inbox")
def _drop(cfg, args):
    n = getattr(args, "target", None)
    if n is None:
        sys.exit("Which note? e.g.  pm inbox drop 7")
    store = _load(cfg)
    for note in store.get("notes") or []:
        if note.get("n") == n:
            note["dropped"] = True
            _save(cfg, store)
            _remove_file(_marker(cfg, n))
            print(f"Dropped #{n}.")
            return
    sys.exit(f"No inbox note #{n}.")


def _create(cfg, args):
    n = getattr(args, "target", None)
    if n is None:
        sys.exit("Which note? e.g.  pm inbox create 7")
    store = _load(cfg)
    note = next((x for x in store.get("notes") or [] if x.get("n") == n
                 and not x.get("dropped")), None)
    if note is None:
        sys.exit(f"No inbox note #{n}.")
    if os.path.exists(_marker(cfg, n)) and not getattr(args, "dry_run", False):
        sys.exit(f"An earlier filing is pending. Nothing sent this time. Check Jira and the write log. "
                 f"If the issue exists, run pm inbox drop {n} to retire the note.")
    suggestion = _suggest(cfg, note)
    # Stored edits win over the model, so a correction made before create
    # is the one that gets filed. The model does not overwrite them.
    title = (getattr(args, "title", None) or note.get("title")
             or suggestion.get("title") or note["text"])
    itype = (getattr(args, "issuetype", None) or suggestion.get("issuetype")
             or conventions.get(cfg, "note_issuetype"))
    product = note.get("product") or suggestion.get("product")
    stream_ab = (getattr(args, "workstream", None) or note.get("workstream")
                 or suggestion.get("workstream"))
    ws = None
    if stream_ab:
        ws = next((w for w in (cfg.get("workstreams") or [])
                   if w["abbrev"].lower() == str(stream_ab).lower()), None)
    from core import workstreams as ws_core
    project = (ws_core.project_of(cfg, ws) if ws
               else (cfg.get("jira") or {}).get("project"))
    components = ws_core.components_of(ws) if ws else []
    criteria = (getattr(args, "criteria", None) or note.get("criteria")
                or suggestion.get("criteria") or "")
    fields = {
        "project": {"key": project},
        "summary": title,
        "issuetype": {"name": itype},
    }
    if components:
        fields["components"] = [{"name": c} for c in components]
    if criteria:
        fields["description"] = writes.adf_doc(
            f"Captured from inbox #{n}.\n\nAcceptance criteria:\n{criteria}")
    else:
        fields["description"] = writes.adf_doc(f"Captured from inbox #{n}: {note['text']}")
    action = writes.action_create_issue(fields, kind="inbox-create", summary=title)
    _file_note(cfg, args, action, store, note)


def _marker(cfg, n):
    return os.path.join(paths.shared_dir(cfg), f"inbox-{n}.pending")


def _file_note(cfg, args, action, store, note):
    n = note["n"]
    recovery = (f"This filing did not update note #{n}. Do not create it again. Check Jira and "
                f"the write log. If the issue exists, run pm inbox drop {n} to retire the note.")
    if note.get("created"):
        sys.exit(f"Already filed as {note['created']}. {recovery}")
    if getattr(args, "dry_run", False):
        writes.apply_action(cfg, args, action)
        return

    # Reserve this number before sending. No private content goes into the
    # marker. Keep it on uncertain outcomes, even if the audit disk is full.
    marker = _marker(cfg, n)
    try:
        with resources.guard(paths.inbox_path(cfg), "inbox"):
            if _load(cfg) != store:
                sys.exit("Inbox changed. Review the note again before filing.")
            with open(marker, "x"):
                pass
    except FileExistsError:
        sys.exit(f"An earlier filing is pending. Nothing sent this time. {recovery}")
    except OSError:
        sys.exit("Cannot reserve the note for filing. Nothing changed or sent. "
                 "Check inbox folder permissions and free space.")

    try:
        result = writes.apply_action(cfg, args, action)
    except writes.InboxWriteError as err:
        sys.exit(f"{err} {recovery}")
    except SystemExit:
        # Refused before sending (for example, no interactive terminal).
        _remove_file(marker)
        raise
    if result is None:
        _remove_file(marker)
        return
    if not isinstance(result, dict) or not isinstance(result.get("key"), str) or not result["key"].strip():
        sys.exit(f"Jira returned no issue key. Creation is uncertain. {recovery}")
    try:
        with resources.guard(paths.inbox_path(cfg), "inbox"):
            # Never overwrite a new capture or edit made while Jira was responding.
            if _load(cfg, after_create=True) != store:
                sys.exit("The inbox changed during filing. No local update was applied.")
            note["dropped"] = True
            note["created"] = result["key"]
            _save(cfg, store)
    except SystemExit as err:
        sys.exit(f"Jira created {result['key']}. {err} {recovery}")
    _remove_file(marker)
    print(f"Created {result['key']}.")


def run_note(cfg, args):
    _note(cfg, args)


@resources.serialized(paths.inbox_path, "inbox")
def _edit(cfg, args):
    """Correct a note before create. Writes inbox.json only."""
    n = getattr(args, "target", None)
    if n is None:
        sys.exit("Which note? e.g.  pm inbox edit 7 --title \"Clearer title\"")
    title = getattr(args, "title", None)
    stream = getattr(args, "workstream", None)
    criteria = getattr(args, "criteria", None)
    follow = getattr(args, "follow_up", None)
    if (title is None and stream is None and criteria is None and follow is None
            and getattr(args, "due", None) is None and getattr(args, "review", None) is None):
        sys.exit("What should change? Pass --title, --workstream, or --criteria.")
    store = _load(cfg)
    note = next((x for x in store.get("notes") or [] if x.get("n") == n
                 and not x.get("dropped")), None)
    if note is None:
        sys.exit(f"No inbox note #{n}.")
    if note != getattr(args, "expected_note", note):
        sys.exit("The note changed. Reopen it before changing the reminder.")
    _timing(note, args)
    if title is not None:
        note["title"] = title
    if stream is not None:
        note["workstream"] = stream
    if criteria is not None:
        note["criteria"] = criteria
    _save(cfg, store)
    print(f"Updated #{n}. Nothing was sent to Jira.")


def run_inbox(cfg, args):
    if getattr(args, "find", None) and args.action != "list":
        sys.exit("Use --find only when listing notes.")
    if any(getattr(args, k, None) is not None for k in ("follow_up", "review", "due")) and args.action != "edit":
        sys.exit("Use pm inbox edit N to change a follow-up.")
    action = getattr(args, "action", "list") or "list"
    if action == "list":
        _list(cfg, args)
    elif action == "create":
        _create(cfg, args)
    elif action == "drop":
        _drop(cfg, args)
    elif action == "edit":
        _edit(cfg, args)
    else:
        sys.exit(f"Unknown inbox action {action}. Try: list, edit, create, drop.")
