"""Registered Windows OneDrive folders. Only the synthetic trial may read text.

Routine scans do not opt in. No provider calls to pin, hydrate or fetch content.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
from pathlib import Path
import stat

_trial = ContextVar("onedrive_trial", default=None)
RECALL = 0x40000 | 0x400000 | stat.FILE_ATTRIBUTE_OFFLINE | 0x100000
PINNED = 0x80000
LOCAL = "pm-local.txt"
ONLINE = "pm-online.txt"


def _accounts():
    if os.name != "nt":
        return []
    import winreg
    key = r"Software\Microsoft\OneDrive\Accounts"
    matches = []
    try:
        accounts = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)
    except FileNotFoundError:
        return []
    with accounts:
        for index in range(winreg.QueryInfoKey(accounts)[0]):
            with winreg.OpenKey(accounts, winreg.EnumKey(accounts, index)) as entry:
                try:
                    location, kind = winreg.QueryValueEx(entry, "UserFolder")
                except FileNotFoundError:
                    continue
                if kind != winreg.REG_SZ:
                    continue
                root = Path(location)
                if root.is_absolute() and root.name:
                    matches.append(root)
    return matches


def registered(folder):
    matches = [root for root in _accounts() if root == folder or root in folder.parents]
    if len(matches) > 1:
        raise PermissionError
    return matches[0] if matches else None


def _account(folder):
    root = registered(folder)
    if not root:
        raise PermissionError
    return root


@contextmanager
def validation(folder):
    """Limit the trial to one dedicated folder. Never persist a provider exception."""
    if (os.name != "nt" or not folder.is_absolute() or ".." in folder.parts
            or folder.name != "pm-residency-test" or folder.drive.startswith("\\\\")):
        raise PermissionError
    root = _account(folder)
    if root != folder.parent:
        raise PermissionError
    inspect_folder(folder.parent, root)
    token = _trial.set((root, folder, _root_id(root)))
    try:
        yield
    finally:
        _trial.reset(token)


def permitted(path):
    trial = _trial.get()
    if not trial:
        return False
    root, folder = trial[:2]
    return (path == folder / LOCAL or path == folder or
            path in folder.parents and (path == root or root in path.parents))


def check_boundary(path):
    """Apply to reads and rechecks even when the filesystem hides all cloud tags."""
    trial = _trial.get()
    if trial and (path == trial[0] or trial[0] in path.parents):
        if not permitted(path) or registered(path) != trial[0]:
            raise PermissionError
    elif registered(path):
        raise PermissionError


def check_control(path):
    """Check the exact file only after the collector has verified its parents."""
    trial = _trial.get()
    if trial and path == trial[1] / LOCAL:
        from core import windows_files
        if not pinned_candidate(*windows_files.entry(path)):
            raise PermissionError


def _cloud(name, *types):
    try:
        function = getattr(c.WinDLL("cldapi.dll"), name)
    except AttributeError as exc:
        raise PermissionError from exc
    function.argtypes = types
    function.restype = w.DWORD
    return function


def _eligible(flags, tag, state):
    if (flags & RECALL or not flags & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or tag & 0xffff0fff != 0x9000001a or not state & 3
            or state & ~0xf or not (state & 8 or state & 2)):
        raise PermissionError


def cloud_tag(tag):
    return tag & 0xffff0fff == 0x9000001a


def valid_tag(flags, tag):
    return cloud_tag(tag) if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT else not tag


def pinned_candidate(flags, tag):
    return bool(valid_tag(flags, tag) and flags & PINNED and not flags & (RECALL | stat.FILE_ATTRIBUTE_DIRECTORY))


def online_only(flags, tag):
    """Count strong exclusion evidence only. Unpinned alone is ambiguous."""
    return bool(not flags & (PINNED | stat.FILE_ATTRIBUTE_DIRECTORY)
                and flags & (RECALL & ~0x100000)
                and valid_tag(flags, tag) and (tag or flags & 0x100000))


def _directory(path, root):
    from core import windows_files
    flags, tag = windows_files.entry(path)
    if not flags & stat.FILE_ATTRIBUTE_DIRECTORY or flags & RECALL:
        raise PermissionError
    if path == root or tag or flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        if not cloud_tag(tag):
            raise PermissionError
        state = _cloud("CfGetPlaceholderStateFromAttributeTag", w.DWORD, w.DWORD)(flags, tag)
        _eligible(flags, tag, state)
        if bool(state & 2) != (path == root):
            raise PermissionError


def inspect_folder(folder, root):
    """Bind a metadata review to one registered account and directory, without listing it."""
    from core import file_sources, windows_files
    if (not root or not folder.is_absolute() or root.drive.startswith("\\\\") or ".." in folder.parts
            or root != _account(folder) or not root.name
            or windows_files._function("GetDriveTypeW", w.UINT, w.LPCWSTR)(root.anchor) != 3):
        raise PermissionError
    file_sources._check(root.parent)
    _directory(root, root)
    identity = _root_id(root)
    current = root
    for part in folder.relative_to(root).parts:
        current = current / part
        _directory(current, root)
        if _root_id(current) != identity:
            raise PermissionError
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or not info.st_ino:
        raise PermissionError
    # No provider identifiers in configuration, output or logs.
    return hashlib.sha256(repr((str(root), identity, str(folder), info.st_dev, info.st_ino)).encode()).hexdigest()


def check(path, flags, tag):
    if not permitted(path) or flags & RECALL or tag & 0xffff0fff != 0x9000001a:
        raise PermissionError
    state = _cloud("CfGetPlaceholderStateFromAttributeTag", w.DWORD, w.DWORD)(flags, tag)
    _eligible(flags, tag, state)
    if bool(flags & stat.FILE_ATTRIBUTE_DIRECTORY) != (path != _trial.get()[1] / LOCAL):
        raise PermissionError
    # Match the registered sync root and reject nested sync providers.
    root = _trial.get()[0]
    if bool(state & 2) != (path == root):
        raise PermissionError
    if _root_id(root) != _root_id(path):
        raise PermissionError


def _root_id(path):
    value = c.c_int64()
    size = w.DWORD()
    query = _cloud("CfGetSyncRootInfoByPath", w.LPCWSTR, c.c_int, w.LPVOID, w.DWORD, w.LPDWORD)
    if (query(str(path), 0, c.byref(value), c.sizeof(value), c.byref(size))
            or size.value != c.sizeof(value) or not value.value):
        raise PermissionError
    return value.value


def resident(handle, path, flags, tag, length):
    """The actual non-recalling handle must cover every requested byte."""
    if tag or flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        check(path, flags, tag)
    if length <= 0 or flags & (stat.FILE_ATTRIBUTE_DIRECTORY | RECALL):
        raise PermissionError
    _confirmed(handle, path)
    span = (c.c_int64 * 2)()
    size = w.DWORD()
    query = _cloud("CfGetPlaceholderRangeInfo", w.HANDLE, c.c_int, c.c_int64, c.c_int64,
                   w.LPVOID, w.DWORD, w.LPDWORD)
    # CF_PLACEHOLDER_RANGE_INFO_ONDISK. More than one range or any gap fails closed.
    if (query(handle, 1, 0, length, span, c.sizeof(span), c.byref(size))
            or size.value != c.sizeof(span) or span[0] or span[1] < length):
        raise PermissionError


class _Basic(c.Structure):
    # CF_PLACEHOLDER_BASIC_INFO and the maximum variable-length identity.
    _fields_ = [("pin", c.c_uint32), ("synced", c.c_uint32), ("file_id", c.c_int64),
                ("root_id", c.c_int64), ("identity_size", c.c_uint32), ("identity", c.c_ubyte * 4096)]


def _confirmed(handle, path):
    trial = _trial.get()
    if not trial or path != trial[1] / LOCAL or _account(path) != trial[0]:
        raise PermissionError
    info = _Basic()
    size = w.DWORD()
    query = _cloud("CfGetPlaceholderInfo", w.HANDLE, c.c_int, w.LPVOID, w.DWORD, w.LPDWORD)
    if (query(handle, 0, c.byref(info), c.sizeof(info), c.byref(size))
            or not _Basic.identity.offset + info.identity_size <= size.value <= c.sizeof(info)
            or info.pin != 1 or info.synced != 1
            or info.root_id != trial[2] or info.root_id != _root_id(trial[0])):
        raise PermissionError
