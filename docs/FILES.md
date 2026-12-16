# Search approved folders

Check permission for **local copying, retention, indexing and any local embeddings** first. Access in Explorer alone is insufficient. Keep your private settings, inbox, state, exports and backups outside approved roots. Use a protected, encrypted device.

1. Run `pm knowledge add-folder` in a private terminal. Give a specific absolute path such as `D:\Plans\Pilot` or `\\team\plans\Pilot`. For a synchronized library, use a folder already available offline. Choose a short, unique name.
2. Choose the applicable project, product and workstream. A blank field supplies no membership for that filter. Choose formats and exclude private areas by name or pattern, for example `Drafts,*.old.txt`. Review subfolders and limits before saving. Cancel at confirmation to leave settings unchanged.
3. Run `pm knowledge sync` and read `pm knowledge status`. An existing [refresh schedule](AUTOMATION.md#knowledge-refresh) includes approved additions. Ask `pm knowledge ask "Orchid" --lexical --limit 15` across sources. Use `--source files` for folders alone.
4. Inspect `pm knowledge show REFERENCE` and compare the cited text with the original. Verify the approving body, effective date and any replacement. Modified time, a file copy and a matching name cannot settle these questions.

| Format | What to check |
|---|---|
| DOCX | Main paragraphs, heading styles, table rows and available core properties. Layout, tracked edits and embedded objects can lose context. |
| PDF | Extractable text by page. Reading order can differ. No OCR or encrypted files. |
| PPTX | Slide order, text and available notes. Check hidden slides, diagrams and intent yourself. |
| XLSX | Sheet, cells, stored strings and numbers, named table ranges and formula text. Cached results are unverified. Formatting such as date displays and padded numeric identifiers may differ. |
| Markdown and text | UTF-8 lines including literal Markdown headings and links. |
| CSV | UTF-8 comma-separated records labelled by the first row. Text including leading zeros is retained. |
| HTML | UTF-8 text, heading levels, lines and link targets. No browser rendering or external fetch. |

Legacy Office, images, plugins and macros are outside extraction. A completed scan can include skips. Check unreadable documents, unsupported formats and size limits directly. Windows reparse points, including some locally available synchronized items, may be skipped. Never disable access controls to make a file searchable.

If disconnected, restore the approved connection or account and sync again. If the inventory changed during continuation, use `pm knowledge sync --source files --restart`. A renamed file gets a distinct reference. A missing file says nothing about why it disappeared.

**Stop collection** by removing the relevant entry under `file_roots` in your private config before the next refresh. Pause scheduling while changing access. Use `pm knowledge purge --source files --yes` to clear **all** retained file evidence and its indexes. Sync again for remaining approved folders. Remove private selections separately. Review copies in logs and backups under local policy. No file evidence is eligible for a shared report.
