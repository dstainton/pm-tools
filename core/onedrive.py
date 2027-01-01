"""Windows Cloud Files checks for an isolated, synthetic OneDrive validation run.

Routine scans do not opt in. No provider calls to pin, hydrate or fetch content.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import stat

_trial = ContextVar("onedrive_trial", default=None)
RECALL = 0x40000 | 0x400000 | stat.FILE_ATTRIBUTE_OFFLINE | 0x100000
LOCAL = "pm-local.txt"
ONLINE = "pm-online.txt"


def _account(folder):
    import winreg
    key = r"Software\Microsoft\OneDrive\Accounts"
    matches = []
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as accounts:
        for index in range(winreg.QueryInfoKey(accounts)[0]):
            with winreg.OpenKey(accounts, winreg.EnumKey(accounts, index)) as entry:
                try:
                    location, kind = winreg.QueryValueEx(entry, "UserFolder")
                except FileNotFoundError:
                    continue
                root = Path(location)
                if kind == winreg.REG_SZ and root.is_absolute() and root in folder.parents:
                    matches.append(root)
    if len(matches) != 1:
        raise PermissionError
    return matches[0]


@contextmanager
def validation(folder):
    """Limit the trial to one dedicated folder. Never persist a provider exception."""
    if (os.name != "nt" or not folder.is_absolute() or ".." in folder.parts
            or folder.name != "pm-residency-test" or folder.drive.startswith("\\\\")):
        raise PermissionError
    root = _account(folder)
    token = _trial.set((root, folder))
    try:
        yield
    finally:
        _trial.reset(token)


def permitted(path):
    trial = _trial.get()
    if not trial:
        return False
    root, folder = trial
    return (path == folder / LOCAL or path == folder or
            path in folder.parents and (path == root or root in path.parents))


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
    check(path, flags, tag)
    if length <= 0 or flags & stat.FILE_ATTRIBUTE_DIRECTORY:
        raise PermissionError
    span = (c.c_int64 * 2)()
    size = w.DWORD()
    query = _cloud("CfGetPlaceholderRangeInfo", w.HANDLE, c.c_int, c.c_int64, c.c_int64,
                   w.LPVOID, w.DWORD, w.LPDWORD)
    # CF_PLACEHOLDER_RANGE_INFO_ONDISK. More than one range or any gap fails closed.
    if (query(handle, 1, 0, length, span, c.sizeof(span), c.byref(size))
            or size.value != c.sizeof(span) or span[0] or span[1] < length):
        raise PermissionError
