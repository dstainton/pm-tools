"""Add a reviewed root without rewriting unrelated settings or resolving secrets."""
import os
from pathlib import Path

import yaml

from commands import guided, setup, knowledge
from core import config_edit, file_sources, knowledge_sources, progress


def configure(cfg, args):
    if not setup._tty() or args.json or args.yes:
        raise ValueError("Run pm knowledge add-folder in a private terminal for guided approval.")
    progress.finish()
    path = Path(cfg["_config_path"])
    original = path.read_bytes()
    text = original.decode("utf-8")
    folder = Path(os.path.expanduser(setup._ask("Absolute local or UNC folder: ").strip('"')))
    name = setup._ask("Source name: ")
    if "files:" + name in file_sources.roots(cfg):
        raise ValueError("Choose a distinct source name.")
    print("Leave scope fields blank only if authorized for the entire configured organization.")
    project = setup._ask("Jira project (optional): ").upper()
    if project and project not in knowledge_sources.projects(cfg):
        raise ValueError("Choose a configured project.")
    product = knowledge._scope(cfg.get("products"), setup._ask("Product (optional): ") or None)
    stream = knowledge._scope(cfg.get("workstreams"), setup._ask("Workstream (optional): ") or None)
    print("Available formats " + ", ".join(file_sources.FORMATS))
    formats = setup._ask("Formats separated by commas (Enter for all listed): ")
    excluded = setup._ask("Exclude names or patterns separated by commas, e.g. Drafts,*.tmp: ")
    root = dict(path=str(folder), name=name, product=product, workstream=stream, project=project,
                formats=[f.strip().lower().lstrip(".") for f in formats.split(",")] if formats else list(file_sources.FORMATS),
                exclude=[f.strip() for f in excluded.split(",") if f.strip()],
                max_files=int(setup._ask("Maximum files (default 1000, up to 10000): ") or 1000),
                max_mb=int(setup._ask("Maximum MiB per file (default 8, up to 32): ") or 8))
    file_sources.validate(cfg, root)
    file_sources._check(folder)
    if not folder.is_dir() or not os.access(folder, os.R_OK):
        raise ValueError("Check that the folder is available and readable.")
    entry = yaml.safe_dump([root], allow_unicode=True, sort_keys=False)
    updated = config_edit.append_mapping(text, "file_roots", ["  " + line for line in entry.splitlines()], create=True)
    expected = yaml.safe_load(text)
    expected.setdefault("file_roots", []).append(root)
    if yaml.safe_load(updated) != expected:
        raise ValueError("Cannot safely append this folder. Settings unchanged.")
    preview = [knowledge._safe(line) for line in entry.splitlines()] + [
        "Include subfolders. Skip links, placeholders and hidden dot names.",
        "Approve only authorized local processing, retention until refresh or purge,",
        "and any configured local embeddings. Scheduled refresh includes this root."]
    saved = guided._save(path, original, updated, args, preview)
    return {"configured": "Saved. Run pm knowledge sync --source files." if saved else "Nothing saved."}
