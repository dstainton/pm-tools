"""Review a folder without exposing secrets or rewriting unrelated settings."""
import hashlib
import os
from pathlib import Path
import re
import stat
import sys

import yaml

from commands import guided, knowledge, setup
from core import config_patch, file_sources, progress, resources
from core.diagnostics import InputError


def _check_path(cfg, folder):
    """Check metadata only. Never enumerate or open documents during approval."""
    progress.start("Checking the folder path and its parents")
    try:
        file_sources.validate_location(cfg, folder)
        info = file_sources._check(folder)
        if not stat.S_ISDIR(info.st_mode):
            return "Choose a folder instead of an individual file."
        if not os.access(folder, os.R_OK):
            return "This account cannot read the folder. Check access in your file manager."
    except file_sources.Unavailable as error:
        if error.reason in ("recall or offline", "unpinned"):
            return "Windows reports that the folder or a parent may need to download content."
        if error.reason.startswith("cloud placeholder"):
            return ("Windows identifies a cloud location. pm-tools cannot verify that all required data is "
                    "on this device. No download was requested. Choose an approved ordinary local copy.")
        return ("This folder or a parent is a link or special location. "
                "pm-tools cannot verify that it is safe to read locally, even if it opens in File Explorer.")
    except file_sources.FileProblem as error:
        return str(error)
    except (FileNotFoundError, NotADirectoryError):
        return "Folder not found. Check the path and whether the drive is connected."
    except PermissionError:
        return "Access to the folder or a parent was denied. Check access with the folder owner."
    except (OSError, ValueError):
        return "The folder path could not be checked. Check the drive and the full path."
    finally:
        progress.finish()


def _ask(args, label, default=""):
    from commands import maintenance
    answer = setup._ask(label + (f" [{knowledge._safe(default)}]" if default else "") + " ")
    if answer.casefold() == "q":
        if getattr(args, "from_menu", False):
            raise maintenance.Back
        sys.exit("Cancelled. Nothing saved.")
    return answer or str(default)


def _location(cfg, args, default=""):
    from commands import maintenance
    while True:
        location = _ask(args, "Full folder path", default).strip('"')
        if not location or location.casefold() == "b":
            if getattr(args, "from_menu", False):
                raise maintenance.Back("back")
            sys.exit("Cancelled. Nothing saved.")
        if location.lower().startswith(("https://", "http://")):
            problem = "A browser link cannot be used here. Copy the full path from File Explorer or Finder."
        else:
            folder = Path(os.path.expanduser(location))
            problem = _check_path(cfg, folder)
            if not problem:
                return folder
        setup._explain("This folder cannot be added.", problem,
                       "Nothing saved for this folder. No scan started. Earlier settings are safe.",
                       "Try another approved local folder. [Enter] returns without saving.")
        default = ""


def _name(cfg, args, default):
    while True:
        if re.fullmatch(r"[\w .-]{1,64}", default) and "files:" + default not in file_sources.roots(cfg):
            return default
        default = _ask(args, "Choose a unique name for search results. Use up to 64 letters, numbers, spaces, dots or hyphens.")


def _limit(args, label, current, maximum=None):
    hint = f"1 to {maximum}" if maximum else "a positive whole number"
    while True:
        value = _ask(args, f"{label} (auto or {hint})", current)
        if value.casefold() == "auto":
            return "auto"
        if value.isdecimal() and len(value) <= 18 and 0 < int(value) <= (maximum or 10**18):
            return int(value)
        setup._explain(f"Choose auto or {hint}. [Q] cancels. Nothing saved.")


def _limits(root):
    count, size = root["max_files"], root["max_mb"]
    if not file_sources.managed(root):
        return [f"Skip files over {size} MiB. Stop if more than {count:,} files qualify.",
                f"Stop above {file_sources.MAX_ENTRIES:,} entries, including skipped names.",
                "To switch to automatic batches, choose Change, then File count and size limits."]
    lines = ["Check all eligible files in batches." if count == "auto"
             else f"Stop if more than {count:,} files qualify."]
    if size != "auto":
        lines.append(f"Skip files over {size} MiB. Smaller file type limits still apply.")
    by_limit = {}
    for fmt in root["formats"]:
        value = file_sources.format_limit(fmt)
        if size == "auto":
            value = min(value, file_sources.FORMAT_MB.get(fmt, 8))
        elif size <= value:
            continue
        by_limit.setdefault(value, []).append(fmt.upper())
    if by_limit:
        lines.append("Skip larger files and report them. Maximum per file")
        lines.extend(f"  {n} MiB for {', '.join(types)}" for n, types in by_limit.items())
    return lines


def _edit(cfg, args, root, existing):
    from commands import maintenance
    from core.knowledge_sources import projects
    choices = [("Folder path", "path"), ("Search name and description" if not existing else "Description", "name"),
               ("Group and Jira projects", "scope"), ("File types and names to skip", "types"),
               ("File count and size limits", "limits")]
    change = maintenance.choose("What would you like to change?", choices)
    if change == "path":
        root["path"] = str(_location(cfg, args, root["path"]))
    elif change == "name":
        if not existing:
            root["name"] = _name(cfg, args, _ask(args, "Name for search results", root["name"]))
        purpose = _ask(args, "Optional description, for example Approved project plans", root.get("purpose", ""))
        if purpose:
            root["purpose"] = purpose
    elif change == "scope":
        kind, code = guided._scope(cfg)
        project = guided._choose("Which Jira projects should use these documents?",
                                 [("All authorized projects", "")] + [(p, p) for p in projects(cfg)])
        root.update(product=code if kind == "product" else None,
                    workstream=code if kind == "workstream" else None, project=project)
    elif change == "types":
        while True:
            formats = _ask(args, "File types separated by commas (example pdf,docx)", ",".join(root["formats"]))
            values = [f.strip().lower().lstrip(".") for f in formats.split(",")]
            if values and set(values).issubset(file_sources.FORMATS):
                root["formats"] = values
                break
            setup._explain("Supported types  " + ", ".join(file_sources.FORMATS))
        excluded = _ask(args, "Names to skip, separated by commas (example draft*). Type - to clear your list",
                        ",".join(root["exclude"]))
        root["exclude"] = [f.strip() for f in excluded.split(",") if f.strip() not in ("", "-")]
    else:
        setup._explain("Use auto to check every eligible file in batches with size limits by file type.",
                       "A file count stops the scan if more files qualify. A size limit skips larger files.")
        count = _limit(args, "Maximum files", root["max_files"])
        size = _limit(args, "Maximum MiB per file", root["max_mb"],
                      max(map(file_sources.format_limit, root["formats"])))
        if (file_sources.managed(root) or count == "auto" or size == "auto"
                or count > file_sources.MAX_FILES or size > file_sources.MAX_MB):
            root.update(collection="managed")
        root.update(max_files=count, max_mb=size)


def _preview(root):
    lines = [f"Folder  {root['name']}  {root['path']}",
             "Include subfolders. Skip links and files with uncertain availability.",
             f"Jira project  {root.get('project') or 'All authorized projects'}",
             f"Product  {root.get('product') or 'No restriction'}",
             f"Workstream  {root.get('workstream') or 'No restriction'}",
             "File types  " + ", ".join(root["formats"]),
             "Additional names to skip  " + (", ".join(root["exclude"]) or "None"),
             *_limits(root),
             "A scan stores local copies for search. Original documents stay unchanged.",
             "Scheduled checks and approved local AI search may include these files."]
    if root.get("purpose"):
        lines.insert(1, "Purpose  " + root["purpose"])
    return lines


def configure(cfg, args, index=None, remove=False):
    from commands import maintenance
    if not setup._tty() or args.json or args.yes:
        raise InputError("Run pm knowledge add-folder in a private terminal for guided approval.")
    progress.finish()
    path = Path(cfg["_config_path"])
    original = path.read_bytes()
    resources.check(path, cfg.get("_revision") or resources.revision(path))
    text = original.decode("utf-8")
    entries = yaml.safe_load(text).get("file_roots") or []
    old = entries[index] if index is not None else {}
    if remove:
        name = old["name"]
        entries.pop(index)
        print("Other approved folders can still supply overlapping files. Originals stay in place.")
        preview = [f"Stop collecting {name}. Existing copies stay on disk but disappear from this folder's search results.",
                   "Saved questions stay private. Deleting either requires a separate choice."]
        updated = config_patch.change(text, ["file_roots"], entries)
        saved = guided._save(path, original, updated, args, preview, decision="Stop collecting this folder?")
    else:
        setup._explain("Choose a folder you may copy for private search, including its subfolders.",
                       r"Copy the full path from File Explorer or Finder. Example  C:\Work\Billing",
                       "For SharePoint or OneDrive, only verified local folders can be used.",
                       "First we check the path without opening any files.",
                       "Review the suggested settings. You can save now and decide when to scan next.",
                       "[Enter] keeps a value in brackets or leaves an empty path. [B] goes back. [Q] cancels.")
        folder = _location(cfg, args, old.get("path", ""))
        root = dict(old or dict(name=_name(cfg, args, folder.name), product=None, workstream=None,
                                project="", formats=list(file_sources.FORMATS), exclude=[], collection="managed",
                                max_files="auto", max_mb="auto"),
                    path=str(folder))
        if index is None:
            entries.append(root)
        else:
            entries[index] = root

        def recheck():
            problem = _check_path(cfg, Path(root["path"]))
            if problem:
                raise InputError(problem + " Folder not saved. No scan started.")

        while True:
            folder = Path(root["path"])
            for other in entries:
                if other is not root:
                    target = Path(other["path"])
                    if folder == target or target in folder.parents or folder in target.parents:
                        setup._explain("Overlaps " + knowledge._safe(other["name"]) +
                                       " which can independently collect these files.")
            file_sources.validate(cfg, root)
            updated = config_patch.change(text, ["file_roots"], entries)
            try:
                saved = guided._save(path, original, updated, args, _preview(root), edit="Change",
                                     decision="Allow local search to include this folder and its subfolders?",
                                     recheck=recheck)
                break
            except setup.ChangeReview:
                try:
                    _edit(cfg, args, root, bool(old))
                except maintenance.Back as stop:
                    if stop.args != ("back",):
                        raise
        name = root["name"]
    if not saved and getattr(args, "from_menu", False):
        raise maintenance.Back("declined")
    return {"revision": hashlib.sha256(updated.encode()).hexdigest(),
            "configured": ("Collection stopped." if remove else "Folder saved. No scan started.")
            if saved else "Nothing saved.", "verify": "files:" + name if saved and not remove else None}
