"""Per-source inventory, latest attempt and verified comparisons for local knowledge."""

_TYPES = {
    "jira": {"issue": "Issues", "comment": "Comments", "event": "History events"},
    "confluence": {"page": "Pages", "blogpost": "Blog posts", "comment": "Direct comments"},
}


def _summary(labels, values):
    return " | ".join(f"{label} {values.get(kind, 0):,}" for kind, label in labels.items())


def _table(labels, state, width):
    columns = ["Content", "Saved", "Indexed"]
    changes = state.get("changes")
    keys = []
    if changes is not None:
        keys = ["new", "updated", "unchanged"]
        columns.extend(["New", "Updated", "Unchanged"])
        if state.get("finished"):
            keys.append("no_longer_observed")
            columns.append("No longer seen")
    rows = []
    for kind, label in labels.items():
        values = [state[key].get(kind, 0) for key in ("by_type", "indexed_by_type")]
        values.extend(changes.get(kind, {}).get(key, 0) for key in keys)
        rows.append([label, *values])
    totals = [sum(row[i] for row in rows) for i in range(1, len(columns))]
    rows.append(["Total", *totals])
    formatted = [columns] + [[label, *(f"{n:,}" for n in values)] for label, *values in rows]
    lengths = [max(map(len, col)) for col in zip(*formatted)]
    if not width or sum(lengths) + 2 * len(lengths) <= width:
        for row in formatted:
            yield "  " + "  ".join(value.rjust(size) if i else value.ljust(size)
                                  for i, (value, size) in enumerate(zip(row, lengths)))
    else:
        for label, saved, indexed, *values in formatted[1:]:
            yield f"  {label} | {saved} saved, {indexed} indexed"
            if values:
                yield "    " + ", ".join(f"{n} {key.lower()}" for n, key in zip(values, columns[3:]))


def _attempt(labels, run, heading, details, duration, utc):
    elapsed = duration(run["duration_ms"] // 1000) if run["duration_ms"] >= 1000 else "under 1 s"
    saved = run["saved"]
    yield f"{heading} | {saved:,} saved in {elapsed}"
    if run["resumed"]:
        before = run["previously_saved"]
        yield f"  {before:,} previously saved + {saved:,} this run = {before + saved:,} in this scan"
    if saved and run["resumed"]:
        yield "  " + _summary(labels, run["by_type"])
    if details:
        yield "  Started | " + utc(run["started"])
        retries = "1 retry" if run["retries"] == 1 else f"{run['retries']:,} retries"
        yield f"  Batches saved {run['batches']:,} | HTTP attempts {run['requests']:,} (includes {retries})"


def inventory(source, state, width, details, duration, utc):
    labels = _TYPES[source]
    if state["status"] != "complete":
        yield "Search | Withheld until verification"
    else:
        yield f"Searchable records | {state['searchable']:,}"
    if phase := state.get("earlier_phase"):
        yield ""
        yield from _attempt(labels, phase["last_run"], "EARLIER INCREMENTAL CHECK", details, duration, utc)
        if "changes" in phase:
            yield from _table(labels, phase, width)
    if run := state.get("last_run"):
        heading = "THIS RUN" if state.get("activity") and state["activity"] != "skipped" else "LAST RUN"
        if state.get("earlier_phase"):
            heading = "FULL CHECK"
        yield ""
        yield from _attempt(labels, run, heading, details, duration, utc)
    yield ""
    empty_attempt = not state.get("finished") and not state["committed"]
    if empty_attempt:
        yield "SCAN SO FAR | No records saved or indexed"
    else:
        yield "SCAN TOTALS" if state.get("finished") else "SCAN SO FAR"
        yield from _table(labels, state, width)
    previous = state.get("previous_verified")
    if previous:
        if not empty_attempt:
            yield "  Compared with the check completed " + utc(previous["finished"]) + "."
        if not state.get("finished") or details:
            yield f"  Previously indexed | {previous['indexed']:,}"
            yield "    " + _summary(labels, previous["indexed_by_type"])
        if "changes" in state and not empty_attempt:
            yield "  New means newly observed. Updated means a different saved revision."
            if any(row.get("no_longer_observed") for row in state["changes"].values()):
                yield "  No longer seen can reflect access changes. Deletion is unconfirmed."
    elif state.get("finished"):
        yield "  This check sets the baseline for the next comparison."
    elif state.get("last_complete"):
        if state.get("last_counts"):
            yield f"  Previously indexed | {state['last_counts'][0]:,}"
        yield "  Earlier counts by type unavailable."
    else:
        yield "  No verified baseline yet."


def details(source, state):
    yield f"Inventory batches saved | {state['pages']:,}"
    yield (f"Observations | {state['scanned']:,} total, {state['duplicates']:,} duplicates, "
           f"{state['excluded']:,} excluded")
    yield (f"Index | {state['metadata_only']:,} metadata only, {state['unindexed']:,} unindexed, "
           f"{state['uncommitted']:,} unsaved")
    info = state.get("breakdown")
    if not info:
        yield "Group and activity counts require a verified source with no outstanding checks."
        return
    label = _TYPES[source][info["kind"]].lower()
    yield ""
    yield "INDEXED " + label.upper()
    for key, values in info["groups"].items():
        counts = ", ".join(f"{name} {n:,}" for name, n in values.items())
        yield f"  {key.capitalize()} | " + (counts or "None assigned")
    yield "  Memberships can overlap. Each item counts once per group."
    recent = info["recent"]
    yield (f"  Updated in the past 24 hours | {recent['day']:,}   "
           f"7 days | {recent['week']:,}   30 days | {recent['month']:,}")
    if recent["unknown"]:
        yield f"  Excluded from time windows | {recent['unknown']:,} without a reliable update time"
