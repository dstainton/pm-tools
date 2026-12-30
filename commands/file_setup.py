"""Review a folder without exposing secrets or rewriting unrelated settings."""
from core.diagnostics import InputError
import os
import sys
from pathlib import Path

import yaml

from commands import guided, setup, knowledge
from core import config_patch, file_sources, resources


def configure(cfg, args, index=None, remove=False):
    if not setup._tty() or args.json or args.yes:
        raise InputError("Run pm knowledge add-folder in a private terminal for guided approval.")
    from core import progress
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
    else:
        def ask(question, default=""):
            answer = setup._ask(question + (f" [{default}]" if default else "") + " ")
            if answer.casefold() == "q":
                if getattr(args, "from_menu", False):
                    from commands import maintenance
                    raise maintenance.Back
                sys.exit("Cancelled. Nothing saved.")
            return answer or str(default)

        setup._explain("Choose a folder you may copy to this computer for private search.",
                       "Open it in File Explorer or Finder and copy its full path. Include only approved subfolders.",
                       r"Example on Windows  C:\Work\Billing",
                       "For SharePoint or OneDrive, choose a synced folder available on this device.",
                       "Leave this step if you have only a web link or the drive is disconnected.",
                       "Press [Enter] to keep a value in brackets. Type Q to cancel.")
        location = ask("Full folder path", old.get("path", "")).strip('"')
        if not location or location.lower().startswith(("https://", "http://")):
            raise InputError("Use the path of a folder you can open on this device. A browser link cannot be used here. Nothing saved.")
        folder = Path(os.path.expanduser(location))
        name = old.get("name") or ask("Name for search results, for example Billing plans", folder.name)
        if not old and "files:" + name in file_sources.roots(cfg):
            raise InputError("Choose a distinct source name.")
        root = dict(old or dict(product=None, workstream=None, project="", formats=list(file_sources.FORMATS),
                                exclude=[], max_files=1000, max_mb=8), path=str(folder), name=name)
        setup._explain("You can limit the search to a project or group and choose file types and size limits.",
                       "Press [Enter] to review the current choices before saving.")
        if ask("Change these choices first? [Y] Change  [Enter] Review").lower() in ("y", "yes"):
            purpose = ask("Optional description, for example Approved project plans", old.get("purpose") or "")
            if purpose:
                root["purpose"] = purpose
            kind, code = guided._scope(cfg)
            root.update(product=code if kind == "product" else None,
                        workstream=code if kind == "workstream" else None)
            from core.knowledge_sources import projects
            root["project"] = guided._choose("Which Jira projects should use these documents?", [("All authorized projects", "")] +
                                              [(p, p) for p in projects(cfg)])
            formats = ask("File types to read, separated by commas (example pdf,docx)", ",".join(root["formats"]))
            root["formats"] = [f.strip().lower().lstrip(".") for f in formats.split(",")]
            excluded = ask("Names to skip, separated by commas (example draft*). Type - to clear your list",
                           ",".join(root["exclude"]))
            root["exclude"] = [f.strip() for f in excluded.split(",") if f.strip() not in ("", "-")]

            def limit(prompt, key, maximum):
                while True:
                    value = ask(prompt, root[key])
                    if value.isdecimal() and len(value) <= 5 and 1 <= int(value) <= maximum:
                        return int(value)
                    print(f"Choose a number from 1 to {maximum} or [Q] to cancel. Nothing saved.")

            root["max_files"] = limit("Maximum files", "max_files", 10000)
            root["max_mb"] = limit("Maximum MiB per file", "max_mb", 32)
        for other in entries:
            if other is old:
                continue
            target = Path(other["path"])
            if folder == target or target in folder.parents or folder in target.parents:
                print("Overlaps", knowledge._safe(other["name"]), "which can independently collect these files.")
        file_sources.validate(cfg, root)
        file_sources._check(folder)
        if not folder.is_dir() or not os.access(folder, os.R_OK):
            raise InputError("Check that the folder is available and readable.")
        if old:
            entries[index] = root
        else:
            entries.append(root)
        preview = [f"Folder  {name}  {folder}", "Include subfolders. Skip links and files with uncertain availability.",
                   f"Jira project  {root.get('project') or 'All authorized projects'}",
                   f"Product  {root.get('product') or 'No restriction'}",
                   f"Workstream  {root.get('workstream') or 'No restriction'}",
                   "File types  " + ", ".join(root["formats"]),
                   "Additional names to skip  " + (", ".join(root["exclude"]) or "None"),
                   f"Limits  {root['max_files']} files, up to {root['max_mb']} MiB each.",
                   "A scan stores local copies for search. Original documents stay unchanged.",
                   "Scheduled checks and approved local AI search may include these files."]
        if root.get("purpose"):
            preview.insert(1, "Purpose  " + root["purpose"])
    updated = config_patch.change(text, ["file_roots"], entries)
    decision = "Stop collecting this folder?" if remove else "Allow local search to include this folder and its subfolders?"
    saved = guided._save(path, original, updated, args, preview, decision=decision)
    if not saved and getattr(args, "from_menu", False):
        from commands import maintenance
        # The save prompt has already confirmed that nothing was written.
        raise maintenance.Back("declined")
    import hashlib
    return {"revision": hashlib.sha256(updated.encode()).hexdigest(),
            "configured": ("Collection stopped." if remove else "Folder saved.")
            if saved else "Nothing saved.", "verify": "files:" + name if saved and not remove else None}
