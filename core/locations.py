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


def sprint(cfg, row, *, markdown=False):
    if not re.fullmatch("[1-9][0-9]*", str(row.get("id", ""))):
        return str(row.get("name") or "Sprint")
    base = ((cfg.get("jira") or {}).get("base_url") or "").rstrip("/")
    url = base + "/issues/?jql=sprint%3D" + str(int(row["id"])) if base else None
    label = row.get("name") or "Sprint"
    if markdown and url:
        return render.markdown_link(re.sub(r"[\x00-\x1f\[\]]", " ", label), url)
    return link(label, url, plain=True)


def file(path, plain=False):
    return link(path, Path(path).expanduser().absolute().as_uri(), plain)
