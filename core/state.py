"""Week-to-week memory: what did we see last time, and what changed.

A tiny JSON file maps each workstream to a snapshot of the items we saw, keyed
by each item's STABLE uid (Jira key, Confluence page id, SharePoint file id) so
matching survives re-ordering between runs.
"""

import json
import os
import re
import sys
import tempfile
from contextlib import suppress

from core import resources

_KEY = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")


def load_state(path):
    """Read last week's snapshot, or return an empty one on the first run."""
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (ValueError, OSError):
            print(f"  (could not read state file {path}; treating as first run)")
    return {}


def load_checkpoint(path):
    """Never replace unreadable comparison memory with a first run."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    sys.exit(f"Cannot read checkpoint {path}. Check access or restore a valid copy.")


def save_state(path, state, *, default=None, before_commit=None):
    """Replace the previous snapshot only after closing the complete file."""
    if not path:
        return
    temp = None
    try:
        path = os.path.realpath(path)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                         dir=os.path.dirname(path), prefix=".state-") as fh:
            temp = fh.name
            json.dump(state, fh, indent=2, default=default)
            fh.flush()
            os.fsync(fh.fileno())
        if before_commit is not None:
            before_commit()
        resources.commit_temp(temp, path)
        temp = None
    except (OSError, TypeError, ValueError, RecursionError):
        sys.exit(f"Could not save checkpoint {path}. Previous memory unchanged. "
                 "Check free space and permissions before retrying.")
    finally:
        if temp:
            with suppress(OSError):
                os.unlink(temp)


def snapshot_items(items):
    """Reduce this week's items to the bare facts we compare next week."""
    return {it["uid"]: {"title": it["title"], "watch": it["watch"],
                        "ref": it.get("ref")}
            for it in items}


def compute_changes(prev_snapshot, items):
    """Compare last week's snapshot to this week's items.

    Returns three lists:
      new     - items whose uid was not present last week
      changed - items whose watched value (e.g. Jira status) moved
      dropped - uids present last week but absent this week (done / moved out)
    """
    previous = {}
    if isinstance(prev_snapshot, dict):
        previous = {uid: snap for uid, snap in prev_snapshot.items()
                    if isinstance(snap, dict) and not str(uid).startswith("_")}
    current = {it["uid"]: it for it in items}
    new, changed = [], []
    for uid, it in current.items():
        if uid not in previous:
            new.append(it)
        elif previous[uid].get("watch") != it["watch"]:
            changed.append((it, previous[uid].get("watch")))
    dropped = [(uid, snap) for uid, snap in previous.items()
               if uid not in current]
    return new, changed, dropped


def build_change_block(new, changed, dropped, first_run, *, meeting=False):
    """Turn the diff into a short, taggable block for the model to summarise."""
    if first_run:
        if meeting:
            return "First meeting. No previous comparison."
        return "(First run for this workstream — no previous week to compare.)"

    lines = []
    if new:
        lines.append("New since last meeting" if meeting else "New this week:")
        for it in new:
            lines.append(f"  - [{it['ref']}] {it['title']}")
    if changed:
        lines.append("Status changed since last meeting" if meeting else "Status changed this week:")
        for it, old in changed:
            lines.append(f"  - [{it['ref']}] {it['title']} "
                         f"(was: {old or 'n/a'}; now: {it['watch'] or 'n/a'})")
    if dropped:
        lines.append("Previously listed work absent from this view. Verify status in Jira."
                     if meeting else "Absent from this view. Status unknown. Check the source.")
        for uid, snap in dropped:
            tag = f"[{uid}] " if _KEY.match(str(uid)) else ""
            lines.append(f"  - {tag}{snap.get('title', '(unknown item)')}")

    if lines:
        return "\n".join(lines)
    return "No changes detected since last meeting." if meeting else "No changes detected since last week."
