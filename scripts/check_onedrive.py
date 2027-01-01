"""Opt-in Windows provider trial. See docs/FILES.md before running with synthetic data."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import file_sources as files, onedrive, windows_files


def trial(folder):
    # Only target the prearranged names. Never sync an actual account's full tree.
    with TemporaryDirectory() as home, onedrive.validation(folder):
        root = dict(name="Trial", path=str(folder), formats=["txt"], exclude=[], max_files=2, max_mb=1)
        cfg = dict(state=dict(local_path=home), file_roots=[root])
        source = "files:Trial"
        files.validate(cfg, root)
        before = windows_files.entry(folder / onedrive.ONLINE)
        if not before[0] & onedrive.RECALL:
            raise PermissionError
        local = folder / onedrive.LOCAL
        onedrive.check(local, *windows_files.entry(local))
        try:
            files.Feed(cfg, source, print, None, only=onedrive.ONLINE)
        except PermissionError:
            pass
        else:
            raise PermissionError
        feed = files.Feed(cfg, source, print, None, only=onedrive.LOCAL)
        batch, _, skipped = feed.page(None)
        if (skipped or len(batch) != 1 or "Orchid" not in batch[0]["text"]
                or not files.verify(cfg, source, onedrive.LOCAL, batch[0]["metadata"])
                or before != windows_files.entry(folder / onedrive.ONLINE)):
            raise PermissionError


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-folder", type=Path, required=True)
    args = parser.parse_args()
    try:
        trial(args.synthetic_folder)
    except (OSError, ValueError):
        sys.exit("Validation incomplete. Stop and review provider activity. Routine access remains restricted.")
    print("Local control verified. Online control withheld. Check provider logs for downloads before recording results.")
