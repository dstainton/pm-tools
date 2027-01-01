"""Opt-in Windows provider trial. See docs/FILES.md before running with synthetic data."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import file_sources as files, onedrive, windows_files


def _refused(cfg, name):
    try:
        files.Feed(cfg, "files:Trial", print, None, only=name)
    except files.DocumentMissing:
        raise
    except PermissionError as exc:
        if exc.errno is not None or getattr(exc, "winerror", None) is not None:
            raise
        return
    raise PermissionError


def _withdrawal(cfg, folder, metadata):
    """Require an actual Windows denial on the previously verified synthetic file."""
    print("The local control was verified. This script cannot change permissions.")
    print("Continue only after authorized withdrawal of access to pm-local.txt in the test account.")
    if input("Type CHECK to test access without reading text, or press Enter to stop. ").strip() != "CHECK":
        raise PermissionError
    files.validate(cfg, cfg["file_roots"][0])
    try:
        with files._opened(folder / onedrive.LOCAL, metadata["stamp"], files.MIB):
            pass  # No read, even if the account still has permission.
    except PermissionError as exc:
        if getattr(exc, "winerror", None) == 5:
            return "Windows denied access to the previously verified control. No text requested."
        raise
    raise PermissionError


def trial(folder, *, check_withdrawal=False):
    # Only target the prearranged names. Never sync an actual account's full tree.
    with TemporaryDirectory() as home, onedrive.validation(folder):
        root = dict(name="Trial", path=str(folder), formats=["txt"], exclude=[], max_files=2, max_mb=1)
        cfg = dict(state=dict(local_path=home), file_roots=[root])
        source = "files:Trial"
        files.validate(cfg, root)
        if {p.name for p in folder.iterdir()} != {onedrive.LOCAL, onedrive.ONLINE}:
            raise PermissionError

        def snapshot():
            return tuple(windows_files.entry(folder / name) for name in (onedrive.LOCAL, onedrive.ONLINE))

        local, online = snapshot()
        if not onedrive.online_only(*online):
            raise PermissionError
        _refused(cfg, onedrive.ONLINE)
        if onedrive.online_only(*local):
            if check_withdrawal:
                raise PermissionError
            _refused(cfg, onedrive.LOCAL)
            result = "Both online-only controls withheld."
        else:
            if not onedrive.pinned_candidate(*local):
                raise PermissionError
            feed = files.Feed(cfg, source, print, None, only=onedrive.LOCAL)
            batch, _, skipped = feed.page(None)
            if (skipped or len(batch) != 1 or "Orchid" not in batch[0]["text"]
                    or not files.verify(cfg, source, onedrive.LOCAL, batch[0]["metadata"])):
                raise PermissionError
            result = "Local control verified. Online control withheld."
        if (local, online) != snapshot():
            raise PermissionError
        if check_withdrawal:
            return _withdrawal(cfg, folder, batch[0]["metadata"])
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-folder", type=Path, required=True)
    parser.add_argument("--check-withdrawal", action="store_true",
                        help="Pause after verification so an authorized operator can withdraw test access.")
    args = parser.parse_args()
    try:
        result = trial(args.synthetic_folder, check_withdrawal=args.check_withdrawal)
    except (OSError, ValueError, EOFError, KeyboardInterrupt):
        sys.exit("Validation incomplete. Stop and review provider activity. Routine access remains restricted.")
    print(result, "Check provider logs for downloads before recording results. Routine collection stays disabled.")
