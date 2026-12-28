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
        preview = [f"Stop collecting {name}. Existing evidence stays on disk, withheld.",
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

        print("[Enter] keeps the suggested value. Type [Q] to cancel.")
        folder = Path(os.path.expanduser(ask("Local or UNC folder", old.get("path", "")).strip('"')))
        name = old.get("name") or ask("Recognizable name", folder.name)
        if not old and "files:" + name in file_sources.roots(cfg):
            raise InputError("Choose a distinct source name.")
        root = dict(old or dict(product=None, workstream=None, project="", formats=list(file_sources.FORMATS),
                                exclude=[], max_files=1000, max_mb=8), path=str(folder), name=name)
        if ask("Change organizational scope or advanced limits? Press [Y] for yes or [Enter] for no.").lower() in ("y", "yes"):
            purpose = ask("Purpose of this folder", old.get("purpose") or "")
            if purpose:
                root["purpose"] = purpose
            kind, code = guided._scope(cfg)
            root.update(product=code if kind == "product" else None,
                        workstream=code if kind == "workstream" else None)
            from core.knowledge_sources import projects
            root["project"] = guided._choose("Project", [("All authorized projects", "")] +
                                              [(p, p) for p in projects(cfg)])
            formats = ask("Formats", ",".join(root["formats"]))
            root["formats"] = [f.strip().lower().lstrip(".") for f in formats.split(",")]
            excluded = ask("Excluded patterns separated by commas, - clears", ",".join(root["exclude"]))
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
        preview = [knowledge._safe(line) for line in yaml.safe_dump(root, sort_keys=False).splitlines()] + [
            "Include subfolders. Empty scope means the entire configured organization.",
            "Skip links and uncertain availability. Retain locally until refresh or purge.",
            "Configured embeddings and scheduled refresh may include this folder. Verify before use."]
    updated = config_patch.change(text, ["file_roots"], entries)
    saved = guided._save(path, original, updated, args, preview)
    if not saved and getattr(args, "from_menu", False):
        from commands import maintenance
        raise maintenance.Back
    import hashlib
    return {"revision": hashlib.sha256(updated.encode()).hexdigest(),
            "configured": ("Collection stopped." if remove else "Folder saved.")
            if saved else "Nothing saved.", "verify": "files:" + name if saved and not remove else None}
