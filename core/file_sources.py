"""Explicitly authorized file roots, each with an independent verification boundary."""
from contextlib import closing, contextmanager
import fnmatch
import hashlib
import json
import os
import re
import stat
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from core import knowledge, onedrive, paths

FORMATS = ("docx", "pptx", "xlsx", "pdf", "md", "txt", "html", "htm", "csv")
MAX_FILES = 10000
MAX_MB = 32
MAX_ENTRIES = 50000
# Compressed or media-heavy documents can have a small searchable text layer.
# Larger inputs require an OS-enforced parser memory limit.
FORMAT_MB = {"pptx": 256, "pdf": 256, "docx": 128, "xlsx": 128}
MIB = 1024 ** 2
DEFAULT_EXCLUDES = [".*", "~$*", "*.tmp", "node_modules", "__pycache__"]


class FileProblem(ValueError):
    """The approved settings or a resource limit need attention."""


class StoragePressure(OSError):
    """The private index volume cannot safely accept another batch."""


def check_space(cfg, required=0):
    # Keep headroom for the SQLite journal and the rest of the user's profile.
    # This is a pause threshold. SQLite errors still roll the batch back.
    try:
        free = shutil.disk_usage(paths.local_dir(cfg)).free
    except OSError as exc:
        raise StoragePressure from exc
    if free < 256 * 1024 ** 2 + required:
        raise StoragePressure


class DocumentMissing(PermissionError):
    """No matching entry in a successfully enumerated parent."""


class Unavailable(PermissionError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__("Local availability unverified")


class InventoryChanged(FileProblem):
    """The observed bytes or inventory changed during this scan."""


def metadata_only(root):
    return "onedrive_root" in root or root.get("collection") == "onedrive-metadata"


def roots(cfg, *, metadata=False):
    """A saved metadata check is never an authorized evidence source."""
    return {"files:" + r["name"]: r for r in cfg.get("file_roots") or []
            if metadata_only(r) == metadata}


def validate_location(cfg, folder, *, review=False):
    if (not folder.is_absolute() or ".." in folder.parts or folder.parent == folder
            or folder == Path.home() or "${ENV:" in str(folder)):
        raise FileProblem("Choose a specific absolute folder below the drive or home folder.")
    protected = [paths.local_dir(cfg), paths.shared_dir(cfg), cfg.get("_config_path")]
    binding = None
    account = onedrive.registered(folder)
    if account and review:
        try:
            binding = onedrive.inspect_folder(folder, account)
        except PermissionError as error:
            if getattr(error, "winerror", None) == 5:
                raise
            raise Unavailable("OneDrive registration unverified") from error
    elif account and not onedrive.permitted(folder):
        raise Unavailable("OneDrive collection disabled")
    if os.name == "nt":
        # Compare long paths as well as lexical paths, after rejecting reparse ancestors.
        if not binding:
            _check(folder)
        expanded = Path(os.path.realpath(folder))
        if onedrive.registered(expanded) != account:
            raise PermissionError
        for path in filter(None, protected):
            target = Path(os.path.realpath(path))
            if expanded == target or expanded in target.parents or target in expanded.parents:
                raise FileProblem("Keep approved folders separate from private settings and state.")
    for path in filter(None, protected):
        target = Path(path).absolute()
        if folder == target or folder in target.parents or target in folder.parents:
            raise FileProblem("Keep approved folders separate from private settings and state.")
    return binding


def managed(root):
    return root.get("collection") == "managed"


def format_limit(fmt):
    value = FORMAT_MB.get(fmt, MAX_MB)
    return value if sys.platform.startswith("linux") or sys.platform == "win32" else min(value, MAX_MB)


def byte_limit(root, path):
    value = root["max_mb"]
    if not managed(root):
        return value * MIB
    fmt = path.suffix[1:].lower()
    if value == "auto":
        value = FORMAT_MB.get(fmt, 8)
    return min(value, format_limit(fmt)) * MIB


def _valid_limit(root, key, maximum):
    value = root.get(key)
    if managed(root) and value == "auto":
        return True
    return type(value) is int and value > 0 and (maximum is None or value <= maximum)


def validate(cfg, root):
    if metadata_only(root):
        raise FileProblem("OneDrive collection is disabled. Only a metadata check is available.")
    folder = Path(root["path"])
    if ("${ENV:" in json.dumps(root) or not re.fullmatch(r"[\w .-]{1,64}", root["name"])
            or not root["formats"] or not set(root["formats"]).issubset(FORMATS)
            or not _valid_limit(root, "max_files", None if managed(root) else MAX_FILES)
            or not _valid_limit(root, "max_mb", max(FORMAT_MB.values()) if managed(root) else MAX_MB)):
        raise FileProblem("Choose a specific absolute folder, supported formats and safe limits.")
    validate_location(cfg, folder)
    stream = root.get("workstream")
    product = root.get("product")
    if stream and not any(w["abbrev"] == stream and (not product or w.get("product") == product)
                          for w in cfg.get("workstreams", [])):
        raise FileProblem("Check the configured workstream and product.")
    if product and not any(p["abbrev"] == product for p in cfg.get("products", [])):
        raise FileProblem("Check the configured product.")
    return folder


# Win32 file attributes. Pinning describes intent and cannot override a
# recall flag or establish that a reparse point is safe to traverse.
_RECALL_ON_OPEN = 0x40000
_UNPINNED = 0x100000
_RECALL_ON_DATA_ACCESS = 0x400000
_WITHHOLD = (stat.FILE_ATTRIBUTE_OFFLINE | stat.FILE_ATTRIBUTE_REPARSE_POINT
             | _RECALL_ON_OPEN | _RECALL_ON_DATA_ACCESS | _UNPINNED)


def _unsafe(info):
    return bool(stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0)
                or getattr(info, "st_file_attributes", 0) & _WITHHOLD)


def availability(info):
    """Describe exclusion evidence. Attributes cannot prove hydrated byte ranges."""
    flags = getattr(info, "st_file_attributes", 0)
    return _flags(flags, getattr(info, "st_reparse_tag", 0), stat.S_ISLNK(info.st_mode))


def _flags(flags, tag=0, link=False):
    if flags & (_RECALL_ON_DATA_ACCESS | _RECALL_ON_OPEN | stat.FILE_ATTRIBUTE_OFFLINE):
        return "recall or offline"
    if flags & _UNPINNED:
        return "unpinned"
    if tag and tag & 0xffff0fff == 0x9000001a:
        return "cloud placeholder, residency unverified"
    if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT or tag:
        return "pinned reparse unverified" if flags & 0x80000 else "unverified reparse"
    if link:
        return "link"
    return "ordinary metadata"


def _trial_local(path, info):
    if os.name != "nt" or stat.S_ISLNK(info.st_mode):
        return False
    if not onedrive.permitted(path):
        return False
    try:
        onedrive.check(path, getattr(info, "st_file_attributes", 0), getattr(info, "st_reparse_tag", 0))
        return True
    except OSError:
        return False


def _check(path):
    onedrive.check_boundary(path)
    for part in (*reversed(path.parents), path):
        if part == path:
            onedrive.check_control(path)
        if os.name == "nt" and part.name:
            from core.windows_files import attributes
            flags = attributes(part)
            if flags & _WITHHOLD:
                from core import windows_files
                current, tag = windows_files.entry(part)
                if current != flags or not onedrive.permitted(part):
                    raise Unavailable(_flags(flags, tag))
                onedrive.check(part, flags, tag)
        info = part.lstat()
        if _unsafe(info) and not _trial_local(part, info):
            raise Unavailable(availability(info))
    return info


def _stamp(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def _matches(fd, path, stamp):
    # Windows handle and directory queries can report different change times.
    # Check identity on the open handle and compare the full path stamp as well.
    handle = os.fstat(fd)
    current = _check(path)
    if os.name == "nt":
        import msvcrt
        from core.windows_files import check_handle
        check_handle(msvcrt.get_osfhandle(fd), path, _WITHHOLD, stamp[2])
    return ((not _unsafe(handle) or _trial_local(path, current)) and handle.st_ino
            and os.path.samestat(handle, current) and stat.S_ISREG(handle.st_mode)
            and handle.st_size == stamp[2] and handle.st_nlink <= 1
            and _stamp(current) == stamp)


@contextmanager
def _opened(path, stamp, limit):
    info = _check(path)
    if not stat.S_ISREG(info.st_mode) or _stamp(info) != stamp or info.st_size > limit:
        raise InventoryChanged("File changed. Run pm knowledge sync --source files --restart.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if os.open in os.supports_dir_fd:
        # Pin each parent instead of resolving a checked path again on open.
        directory = os.open(path.anchor, flags | os.O_DIRECTORY)
        try:
            for part in path.parts[1:-1]:
                child = os.open(part, flags | os.O_DIRECTORY, dir_fd=directory)
                os.close(directory)
                directory = child
            fd = os.open(path.name, flags | os.O_NONBLOCK, dir_fd=directory)
        finally:
            os.close(directory)
    elif os.name == "nt":
        from core.windows_files import open_local
        fd = open_local(path, _WITHHOLD, stamp[2])
    else:
        fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as handle:
        if not _matches(fd, path, stamp):
            raise InventoryChanged("File changed during read. Restart this scan.")
        yield handle
        if not _matches(fd, path, stamp):
            raise InventoryChanged("File changed during read. Restart this scan.")


def _read(path, stamp, limit):
    with _opened(path, stamp, limit) as handle:
        data = handle.read(limit + 1)
        if len(data) != stamp[2]:
            raise InventoryChanged("File changed during read. Restart this scan.")
        return data


def _hash(handle, size):
    handle.seek(0)
    digest = hashlib.sha256()
    while size:
        block = handle.read(min(MIB, size))
        if not block:
            raise InventoryChanged
        digest.update(block)
        size -= len(block)
    if handle.read(1):
        raise InventoryChanged
    handle.seek(0)
    return digest.hexdigest()


@contextmanager
def _payload(root, path, stamp):
    limit = byte_limit(root, path)
    if managed(root) and stamp[2] > 8 * MIB:
        with _opened(path, stamp, limit) as handle:
            digest = _hash(handle, stamp[2])
            yield digest, {"stdin": handle}
    else:
        data = _read(path, stamp, limit)
        yield hashlib.sha256(data).hexdigest(), {"input": data}


def verify(cfg, source, key, metadata):
    if source in roots(cfg, metadata=True):
        return False
    folder = validate(cfg, roots(cfg)[source])
    path = folder / key
    if folder not in path.parents or ".." in path.parts:
        return False
    with _payload(roots(cfg)[source], path, metadata["stamp"]) as (digest, _):
        return digest == metadata["sha256"]


def _metadata_counts(cfg, root, note):
    """Explicit folder diagnosis only. Never construct a content feed or open a file."""
    from core import windows_files
    base = Path(root["path"])
    binding = root.get("onedrive_root")
    if not binding or validate_location(cfg, base, review=True) != binding:
        raise PermissionError
    account = onedrive.registered(base)
    counts = dict(directories_checked=0, online_only=0, pinned=0, uncertain=0,
                  skipped_directories=0, intentional=0, descendants_unknown=False)
    stack = [base]
    inspected = 0
    while stack:
        folder = stack.pop()
        if onedrive.inspect_folder(base, account) != binding:
            raise PermissionError
        if folder != base:
            try:
                onedrive.inspect_folder(folder, account)
            except OSError:
                counts["skipped_directories"] += 1
                continue
        with closing(windows_files.entries(folder)) as entries:
            counts["directories_checked"] += 1
            for name, flags, tag in entries:
                inspected += 1
                if inspected % 1000 == 0:
                    note(f"{inspected:,} entries checked")
                path = folder / name
                key = path.relative_to(base).as_posix()
                if _excluded(root, key, path.name):
                    counts["intentional"] += 1
                    if flags & stat.FILE_ATTRIBUTE_DIRECTORY:
                        counts["skipped_directories"] += 1
                    continue
                if flags & stat.FILE_ATTRIBUTE_DIRECTORY:
                    if flags & onedrive.RECALL or not onedrive.valid_tag(flags, tag):
                        counts["skipped_directories"] += 1
                    else:
                        stack.append(path)
                elif onedrive.online_only(flags, tag):
                    counts["online_only"] += 1
                elif onedrive.pinned_candidate(flags, tag):
                    counts["pinned"] += 1
                else:
                    counts["uncertain"] += 1
    if validate_location(cfg, base, review=True) != binding:
        raise PermissionError
    counts["descendants_unknown"] = bool(counts["skipped_directories"])
    return dict(status="checked", metadata_only=True, counts=counts,
                guidance="OneDrive metadata only. No documents opened or indexed. Collection is disabled.")


def _excluded(root, key, name):
    return any(fnmatch.fnmatchcase(s.casefold(), rule.casefold())
               for s in (key, name) for rule in DEFAULT_EXCLUDES + root["exclude"])


def diagnose(cfg, source, note=lambda message: None):
    """Run the collector's admission checks without opening a document."""
    preview = roots(cfg, metadata=True).get(source)
    if preview:
        try:
            return _metadata_counts(cfg, preview, note)
        except (OSError, ValueError, KeyError, TypeError):
            return dict(status="unavailable", metadata_only=True,
                        guidance="Cannot verify this OneDrive folder. Check access and review the saved path "
                                 "in setup. Collection remains disabled.")
    if source not in roots(cfg):
        raise FileProblem("Choose an approved folder.")
    try:
        feed = Feed(cfg, source, lambda message: None, None, defer=True)
        count = sum(1 for _ in feed.walk())
        if feed.coverage["intentional"]:
            feed.notes["intentional exclusions (including format choices)"] = feed.coverage["intentional"]
        return dict(status="checked", eligible=count, counts=feed.coverage, exclusions=feed.notes,
                    guidance="Metadata only. Eligible files still require safe local reads. No content opened. "
                             "Skipped folders have unknown contents. For uncertain files, ask for an approved "
                             "ordinary local copy and check again.")
    except Unavailable as error:
        reason = error.reason
    except FileProblem as error:
        reason = str(error)
    except OSError:
        reason = "Location, network, permissions or subfolder unavailable"
    return dict(status="unavailable", guidance=reason + ". Cannot establish coverage. "
                "Check the approved location or ask for an ordinary local copy. No content opened.")


class Feed:
    def __init__(self, cfg, source, note, previous, only=None, *, defer=False):
        self.only = only
        self.source = source
        self.root = roots(cfg)[source]
        self.folder = validate(cfg, self.root)
        self.plan = [self.root]
        self.note = note
        self.previous = previous
        self.limitations = []
        self.notes = {}
        self.note("Checking authorized folder and file boundaries")
        if defer:
            self.reset_counts()
            return
        self.files = self.inventory()
        self.signature = knowledge.digest(self.files)
        self.note(f"{len(self.files)} eligible files")

    def reset_counts(self):
        self.visited = 0
        self.coverage = dict(directories_checked=0, unsupported=0, intentional=0, size=0, uncertain=0,
                             skipped_files=0, skipped_directories=0, descendants_unknown=False)
        self.notes = {k: v for k, v in self.notes.items() if k.startswith("unreadable")}

    def inventory(self):
        self.reset_counts()
        if self.only is not None:
            return self._single()
        return sorted(self.walk())

    def walk(self):
        count = 0
        stack = [self.folder]
        device = _check(self.folder).st_dev
        while stack:
            folder = stack.pop()
            for key, stamp in self.directory(folder, device):
                if stamp is None:
                    stack.append(self.folder / key)
                else:
                    count += 1
                    self.check_count(count)
                    yield key, stamp

    def check_count(self, count):
        limit = self.root["max_files"]
        if limit != "auto" and count > limit:
            raise FileProblem("File limit reached. Narrow the folder or increase the approved limit.")

    def directory(self, folder, device):
        if _check(folder).st_dev != device:
            raise PermissionError
        self.coverage["directories_checked"] += 1
        with os.scandir(folder) as entries:
            for entry in entries:
                self.visited += 1
                if not managed(self.root) and self.visited > MAX_ENTRIES:
                    raise FileProblem("Directory limit reached. Choose a narrower folder or exclude subfolders.")
                path = Path(entry.path)
                key = path.relative_to(self.folder).as_posix()
                if _excluded(self.root, key, path.name):
                    self.coverage["intentional"] += 1

                    self.omitted(entry.is_dir(follow_symlinks=False))
                    continue
                # RECALL_ON_OPEN can be reported only during enumeration.
                # Check that metadata before a separate path lookup.
                first = entry.stat(follow_symlinks=False)
                if _unsafe(first) and not _trial_local(path, first):
                    if onedrive.online_only(getattr(first, "st_file_attributes", 0),
                                            getattr(first, "st_reparse_tag", 0)):
                        self.coverage["online_only"] = self.coverage.get("online_only", 0) + 1
                        self.omitted(False)
                        self.skip("online-only file")
                        continue
                    self.omitted(stat.S_ISDIR(first.st_mode), uncertain=True)
                    self.skip(availability(first) + ", uncertain local availability")
                    continue
                info = _check(path) if os.name == "nt" else path.lstat()
                if ((_unsafe(info) and not _trial_local(path, info)) or info.st_dev != device
                        or (stat.S_ISDIR(info.st_mode) and os.path.ismount(path))):
                    self.omitted(stat.S_ISDIR(info.st_mode), uncertain=True)
                    self.skip("link, mount, reparse point or uncertain local availability")
                elif stat.S_ISDIR(info.st_mode):
                    yield key, None
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                    self.omitted(False)
                    self.skip("special or linked file")
                elif path.suffix.lower()[1:] not in self.root["formats"]:
                    self.omitted(False)
                    self.coverage["intentional" if path.suffix.lower()[1:] in FORMATS else "unsupported"] += 1
                    self.skip("format outside selection")
                elif info.st_size > byte_limit(self.root, path):
                    self.omitted(False)
                    self.coverage["size"] += 1
                    self.skip("size limit")
                else:
                    yield key, _stamp(info)

    def _single(self):
        parts = self.only.replace(chr(92), "/").split("/")
        parent = self.folder
        device = _check(parent).st_dev
        for part in parts:
            if not part or part in (".", "..") or ":" in part or part.endswith((".", " ")):
                raise PermissionError
            path = parent / part
            if _excluded(self.root, path.relative_to(self.folder).as_posix(), part):
                raise PermissionError
            with os.scandir(parent) as entries:
                entry = next((e for e in entries if e.name == part), None)
                if entry is None:
                    raise DocumentMissing
                first = entry.stat(follow_symlinks=False)
                if _unsafe(first) and not _trial_local(path, first):
                    raise PermissionError
            info = _check(path)
            if info.st_dev != device or os.path.ismount(path):
                raise PermissionError
            parent = path
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink > 1
                or path.suffix.lower()[1:] not in self.root["formats"]
                or info.st_size > byte_limit(self.root, path)):
            raise PermissionError
        return [(path.relative_to(self.folder).as_posix(), _stamp(info))]

    def omitted(self, directory, uncertain=False):
        self.coverage["skipped_directories" if directory else "skipped_files"] += 1
        self.coverage["descendants_unknown"] |= directory
        self.coverage["uncertain"] += int(uncertain)

    def skip(self, reason):
        self.notes[reason] = self.notes.get(reason, 0) + 1

    def record(self, key, stamp):
        path = self.folder / key
        if self.folder not in path.parents or ".." in path.parts:
            raise PermissionError
        with _payload(self.root, path, stamp) as (digest, stream):
            raw = self.previous("file", key) if self.previous else None
            reused = bool(raw and raw["sha256"] == digest)
            if not reused:
                command = [sys.executable, "-I", str(Path(__file__).with_name("file_extract.py")),
                           path.suffix.lower()[1:]]
                if managed(self.root):
                    command.append("--managed")
                if "stdin" in stream:
                    command.append("--seekable")
                try:
                    child = subprocess.run(command, **stream, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, timeout=15, check=True)
                    raw = dict(json.loads(child.stdout), sha256=digest)
                except (subprocess.SubprocessError, ValueError):
                    self.skip("unreadable, encrypted or parser limit")
                    return None
                if "stdin" in stream and _hash(stream["stdin"], stamp[2]) != digest:
                    raise InventoryChanged
        text = "\n".join(f"{where} | {value}" for where, value in raw["blocks"])
        modified = datetime.fromtimestamp(stamp[3] / 1e9, timezone.utc).isoformat()
        meta = dict(body_empty=False, sha256=digest, stamp=stamp, updated_at=modified,
                    document=raw["document"], revision=raw["document"].get("revision") or digest)
        scope = tuple(self.root.get(k) or "" for k in ("project", "product", "workstream"))
        return dict(source=self.source, instance=str(self.folder), key=key, kind="file",
                          url=path.as_uri(), title=path.name, raw=raw, text=text, structure=raw["blocks"],
                          retrieved=knowledge.now(), metadata=meta, scopes=[scope],
                          reused="unchanged bytes" if reused else "")

    def page(self, cursor):
        offset = cursor or 0
        batch = []
        portion = self.files[offset:offset+10]
        for key, stamp in portion:
            item = self.record(key, stamp)
            if item:
                batch.append(item)
        end = offset + len(portion)
        if end >= len(self.files):
            self.notes = {k: v for k, v in self.notes.items() if k.startswith("unreadable")}
            if knowledge.digest(self.inventory()) != self.signature:
                raise InventoryChanged("Folder changed. Restart with pm knowledge sync --source files --restart.")
        self.limitations[:] = [f"{n} skipped ({reason}). Check originals." for reason, n in self.notes.items()]
        return batch, end if end < len(self.files) else None, len(portion)-len(batch)
