"""Jira history dates. Never infer an epoch unit from the size of a number."""
from datetime import date, datetime, timezone
import re


_INSTANT = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
                      r"(?:\.([0-9]{1,6}))?(Z|[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])")


def normalized(value):
    if not isinstance(value, str):
        return None
    try:
        if re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value).isoformat()
        match = _INSTANT.fullmatch(value)
        if match:
            base, digits, zone = match.groups()
            offset = "+0000" if zone == "Z" else zone.replace(":", "")
            stamp = base + "." + (digits or "").ljust(6, "0") + offset[:3] + ":" + offset[3:]
            return datetime.fromisoformat(stamp).astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        pass
    return None


def semantic(raw):
    # Unsupported originals stay distinct. The index keeps the raw observation.
    timestamp = normalized(raw.get("created"))
    return dict(raw, created=timestamp) if timestamp else raw
