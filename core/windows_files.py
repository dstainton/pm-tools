"""Windows negative checks. These flags never opt a placeholder into collection."""
import ctypes
from ctypes import wintypes as w
import os
import stat


def _function(name, result, *args):
    fn = getattr(ctypes.WinDLL("kernel32", use_last_error=True), name)
    fn.restype = result
    fn.argtypes = args
    return fn


def _handle(handle):
    if handle is None or handle == w.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def entry(path):
    """Inspect an exact directory entry before any separate content open."""
    if any(c in path.name for c in "*?:") or path.name.endswith((" ", ".")):
        raise PermissionError
    info = w.WIN32_FIND_DATAW()
    find = _function("FindFirstFileW", w.HANDLE, w.LPCWSTR, ctypes.POINTER(type(info)))
    close = _function("FindClose", w.BOOL, w.HANDLE)
    handle = _handle(find(str(path), ctypes.byref(info)))
    try:
        if path.name.casefold() not in {info.cFileName.casefold(), info.cAlternateFileName.casefold()}:
            raise PermissionError
        return info.dwFileAttributes, info.dwReserved0
    finally:
        close(handle)


def attributes(path):
    return entry(path)[0]


def entries(folder):
    """Capture recall flags from enumeration without a separate lookup for every file."""
    info = w.WIN32_FIND_DATAW()
    data = ctypes.POINTER(type(info))
    first = _function("FindFirstFileW", w.HANDLE, w.LPCWSTR, data)
    advance = _function("FindNextFileW", w.BOOL, w.HANDLE, data)
    close = _function("FindClose", w.BOOL, w.HANDLE)
    handle = _handle(first(str(folder / "*"), ctypes.byref(info)))
    try:
        while True:
            if info.cFileName not in (".", ".."):
                yield info.cFileName, info.dwFileAttributes, info.dwReserved0
            info.dwReserved0 = 0
            if not advance(handle, ctypes.byref(info)):
                error = ctypes.get_last_error()
                if error != 18:  # ERROR_NO_MORE_FILES
                    raise ctypes.WinError(error)
                break
    finally:
        close(handle)


def check_handle(handle, path, withheld, length):
    info = (w.DWORD * 2)()
    get = _function("GetFileInformationByHandleEx", w.BOOL, w.HANDLE, ctypes.c_int,
                    w.LPVOID, w.DWORD)
    if not get(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
        raise PermissionError
    from core.onedrive import permitted, resident
    # Cloud filters can hide reparse tags from both directory and handle queries.
    if permitted(path) or info[1] or info[0] & (withheld | stat.FILE_ATTRIBUTE_DIRECTORY):
        resident(handle, path, info[0], info[1], length)


def open_local(path, withheld, length=0):
    """Deny delete/write sharing while validating and reading a regular file."""
    import msvcrt
    create = _function("CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                       w.DWORD, w.DWORD, w.HANDLE)
    close = _function("CloseHandle", w.BOOL, w.HANDLE)
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, OPEN_REPARSE_POINT | OPEN_NO_RECALL
    handle = _handle(create(str(path), 0x80000000, 1, None, 3, 0x00200000 | 0x00100000, None))
    try:
        check_handle(handle, path, withheld, length)
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close(handle)
        raise
