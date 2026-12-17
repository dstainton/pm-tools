"""Short local, per-user commit guards. Handles release on process exit."""
import contextlib
import functools
import hashlib
import os
import sys
import tempfile
import time


def canonical(path):
    return os.path.normcase(os.path.realpath(path))


@contextlib.contextmanager
def guard(path, label="settings"):
    root = os.path.expanduser("~/.pm-tools/locks")
    digest = hashlib.sha256(os.fsencode(canonical(path))).hexdigest()
    try:
        os.makedirs(root, mode=0o700, exist_ok=True)
        fd = os.open(os.path.join(root, digest), os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        sys.exit(f"Cannot secure {label}. Check your local folder permissions.")
    try:
        deadline = time.monotonic() + 3
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    sys.exit(f"Cannot lock {label}. Wait for the other operation, then retry.")
                time.sleep(.025)
        yield
    finally:
        os.close(fd)


def serialized(path_for, label):
    def wrap(fn):
        @functools.wraps(fn)
        def save(cfg, *args, **kwargs):
            with guard(path_for(cfg), label):
                return fn(cfg, *args, **kwargs)
        return save
    return wrap


def revision(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except FileNotFoundError:
        if not os.path.lexists(path):
            return None
        raise


def check(path, expected):
    if revision(path) != expected:
        sys.exit("File changed during this operation. Reopen it before trying again.")


@contextlib.contextmanager
def replacement(path):
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=os.path.dirname(
                os.path.abspath(path)), delete=False) as fh:
            temp = fh.name
            yield fh
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temp, path)
        temp = None
    finally:
        if temp:
            with contextlib.suppress(OSError):
                os.unlink(temp)
