"""Terminal destinations. Never include a local path in a recipient draft."""
from pathlib import Path
import re

from core import render, terminal


def link(label, url, plain=False):
    label = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(label))
    if not url or not re.fullmatch(r"(?:https?://|file:)[^\s\x00-\x1f\x7f-\x9f]+", str(url)):
        return label
    if not plain and terminal.capabilities().links:
        return render.hyperlink(label, url)
    return f"{label} <{url}>"


def safe_line(line):
    """Sanitize menu text while preserving validated, labelled links."""
    from core.terminal import safe_text as _safe
    parts = re.split(r"\x1b\]8;;((?:https?://|file:)[^\s\x00-\x1f\x7f-\x9f]+)\x1b\\"
                     r"([^\x1b]+)\x1b\]8;;\x1b\\", line)
    return _safe(parts[0]) + "".join(link(_safe(parts[i+1]), parts[i]) + _safe(parts[i+2])
                                    for i in range(1, len(parts), 3))


def issue_references(cfg, issues):
    """Resolve repeated plain references only against this read's issues and linked endpoints."""
    from core import citations
    targets = {}
    for issue in issues:
        for item in [issue, *(issue.get("links") or [])]:
            key = item.get("key")
            if key and citations.is_issue_key(key):
                targets[key] = item.get("url") or render.browse_url(cfg, key)

    def linked(line):
        return citations._BARE_KEY.sub(lambda m: link(m[1], targets.get(m[1]), plain=False), line)

    return linked


def sprint(cfg, row, *, markdown=False):
    if not re.fullmatch("[1-9][0-9]*", str(row.get("id", ""))):
        return str(row.get("name") or "Sprint")
    base = ((cfg.get("jira") or {}).get("base_url") or "").rstrip("/")
    url = base + "/issues/?jql=sprint%3D" + str(int(row["id"])) if base else None
    label = row.get("name") or "Sprint"
    if markdown and url:
        return render.markdown_link(re.sub(r"[\x00-\x1f\[\]]", " ", label), url)
    return link(label, url, plain=False)


def file(path, plain=False):
    target = Path(path).expanduser().absolute()
    return link(target.name or str(target), target.as_uri(), plain)
