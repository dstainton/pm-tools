"""Where command output files are written.

Relative report, lint, ready, daily, changes, refine, metrics and brief files land
in `output.directory` (default `~/.pm-tools/out`). An absolute path is used as
given. `--out DIR` overrides the directory for one run.
"""

from core import resources
import os
import sys
from contextlib import contextmanager

from core.paths import HOME


DEFAULT_DIRECTORY = HOME + "/out"


def directory(cfg, override=None):
    """The folder for this run, created if it does not exist."""
    if override:
        path = os.path.expanduser(override)
    else:
        block = cfg.get("output") if isinstance(cfg.get("output"), dict) else {}
        path = os.path.expanduser((block or {}).get("directory") or DEFAULT_DIRECTORY)
    os.makedirs(path, exist_ok=True)
    return path


def place(cfg, name, override=None):
    """Resolve one output file name against the output directory."""
    name = os.path.expanduser(name)
    if os.path.isabs(name):
        folder = os.path.dirname(name)
        if folder:
            os.makedirs(folder, exist_ok=True)
        return name
    folder = directory(cfg, override)
    if os.path.normpath(folder) == ".":
        return name
    return os.path.join(folder, name)

@contextmanager
def required_file(path, checkpoint):
    """Keep report output separate from comparison memory."""
    try:
        if (os.path.exists(path) and os.path.exists(checkpoint)
                and os.path.samefile(path, checkpoint)):
            sys.exit("Output would overwrite the checkpoint. Choose another output file.")
        if os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(checkpoint)):
            sys.exit("Output and checkpoint need different file names.")
        with resources.replacement(path) as fh:
            yield fh
    except (OSError, ValueError, TypeError):
        sys.exit(f"Could not write {path}. Check the output folder and available space. "
                 "Previous memory unchanged.")
