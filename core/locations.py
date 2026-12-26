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


def file(path, plain=False):
    return link(path, Path(path).expanduser().absolute().as_uri(), plain)
