# Search approved folders

Direct SharePoint integration reads operational material through Microsoft Graph. This guide covers documents presented by the file system, including authorized local copies of synchronized libraries. Validate the provider before routine use.

Check permission for **local copying, retention, indexing and any local embeddings** first. Access in Explorer alone is insufficient. Keep your private settings, inbox, state, exports and backups outside approved roots. Use a protected, encrypted device.

1. In a private terminal, type `pm` and choose **Manage settings and connections**, then **Manage folders pm-tools can search**. You can also use `pm knowledge add-folder` to add one. Give a specific absolute path such as `D:\Plans\Pilot` or `\\team\plans\Pilot`. The first check inspects the path and its parents without opening documents. If a synced folder cannot be verified as local, choose a different approved location. Pinning files cannot establish that a link or special Windows location is safe to follow.
2. Review the suggested name, all included subfolders, project scope, file types, exclusions and limits. Defaults include all authorised projects and supported types. Choose [C] to change just what you need. For example, restrict scope to Billing, select `pdf,docx` or exclude `Drafts`. A blank scope leaves that filter unrestricted. [Enter] at approval discards this change.
3. Accept verification after saving if local copies and indexing are approved, or defer to guided Doctor. Read `pm knowledge status`. An existing [refresh schedule](AUTOMATION.md#knowledge-refresh) includes approved additions. Ask `pm knowledge ask "Juniper" --lexical --limit 15` across sources. Use `--source files` for folders alone.
4. Inspect `pm knowledge show REFERENCE` and compare the cited text with the original. Verify the approving body, effective date and any replacement. Modified time, a file copy and a matching name cannot settle these questions.

## File count and size

**Recommended for a new folder**  Keep the suggested settings. Save the folder only if you may copy the selected documents. A separate question lets you start a scan now. Saving also puts the folder in scope for future approved automatic checks. You do not need a file count or size estimate.

New folders check all eligible files in batches. A large folder can take hours. The scanner skips files over the following limits and reports them. One MiB is about one million bytes.

| File type | Suggested maximum per file on Windows and Linux |
|---|---:|
| PowerPoint and PDF | 256 MiB |
| Word and Excel | 128 MiB |
| Text, Markdown, CSV and HTML | 8 MiB |

The larger limits allow documents containing pictures with a smaller text layer. Pictures are not indexed. A document can also exceed the limits on processing time, memory, text, pages or expanded Office data. In that case its text stays out of search. For a large table, use an approved smaller export. On systems without the supported process memory controls, the maximum input stays at 32 MiB.

**Existing folders** keep the file count, size and 50,000-entry traversal limit you approved. To switch, manage that folder, choose **Change location or settings**, keep the path, choose **Change** and then **File count and size limits**. Enter `auto` for both values. Review the new scope and limits before saving. A change to the approved settings requires verification again.

**Optional limits**  Enter a positive file count to stop the entire scan when more files qualify. A numeric size in MiB skips individual larger files. Each type still has a maximum. Text formats allow up to 32 MiB with a custom limit. No setting removes the parser safeguards.

### Check progress or continue

For a folder named Plans, run `pm knowledge status --source files`. **Eligible** counts files that passed the initial checks. **Checked** includes attempts that could not extract text. **New**, **updated** and **unchanged** describe files relative to the previous index for this approval. A changed file timestamp can update a reference even when the text is reused. A rename creates a new reference. Removed means absent from this index. It does not establish deletion from the source.

- `pm knowledge sync --folder Plans` continues through batches by default. Press Ctrl+C to stop. Use `pm knowledge sync --folder Plans --continue` to resume saved progress before the verification deadline. Add `--pages 1` for a single batch. A batch may only list folders.
- While scanning, new text stays hidden. If an earlier verified index is still current, search can return individual matches after checking access and file contents again. The original 24-hour deadline still applies. A failed access check, changed approval or expiry can make results unavailable. A partial check cannot establish that something is missing.
- Check **Skipped** and the reasons below it. A skipped subfolder can contain an unknown number of documents. Use `pm knowledge diagnose --folder Plans` to check folder metadata alone. If a drive is disconnected, restore access before continuing.
- If storage runs low, free space on the drive holding the private index. Then continue. Do not delete the database to recover space unless you intend to discard its contents. For an expired scan, open `pm doctor --guided` and choose **Verify a source**.

See [measurements and safety checks](LARGE-LIBRARIES.md) for tested workloads and limitations.

## Document formats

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

If disconnected or denied access, check the approved location, offline availability, and permissions. Use `pm knowledge diagnose --folder Plans` for a metadata check, substituting the configured folder name. [Scheduled refresh](AUTOMATION.md#knowledge-refresh) can start over once if files change during an unfinished scan. For repeated changes, wait for a stable folder. For a file count limit, review the approved count or narrow the folder. Then use **Verify a source** in `pm doctor --guided` to review just the affected folder. Unverified scans remain withheld. A renamed file gets a distinct reference. A missing file says nothing about why it disappeared.

**Stop collection** in [guided Doctor](MAINTENANCE.md) by choosing **Add or change a folder**, its name and **Stop collecting**. Confirm the preview. Doctor can separately remove the local evidence for that one source. Pause scheduling while changing access. Use `pm knowledge purge --source files --yes` to clear **all** retained file evidence and its indexes. Sync again for remaining approved folders. Remove private selections separately. Review copies in logs and backups under local policy. No file evidence is eligible for a shared report. For [saved investigations](EVERYDAY.md#return-to-an-investigation), keep questions, inspection results, and private meeting output separate from distribution.

## Windows folder validation

1. In guided Doctor choose **Explain skipped documents**. Select a small approved root. This checks directory metadata only. Record eligible files, directories checked, skips and unknown descendants. No need to inspect attributes in PowerShell.
2. Repeat separately for ordinary NTFS, LAN, OneDrive and synchronized SharePoint with approved test files and a known online-only control. Check provider activity. Stop if a placeholder downloads, a link is followed or evidence crosses its root. A pinned reparse point alone cannot prove residency.
3. Verify an ordinary local copy with `pm doctor --guided`. Search for a known phrase and check the original. Remove access to the test copy and confirm it is withheld. Record results by provider without sharing file names or content. Use an approved ordinary local copy when residency remains uncertain.

Microsoft describes [file attributes](https://learn.microsoft.com/en-us/windows/win32/fileio/file-attribute-constants), [reparse tags](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-point-tags) and [placeholder states](https://learn.microsoft.com/en-us/windows/win32/api/cfapi/nf-cfapi-cfgetplaceholderstatefromattributetag). Pinning expresses intent. Data can still be incomplete or unverified. Recall on open may appear only during directory enumeration.

The scanner checks enumeration and path metadata. Ordinary readable local files and synchronized files presented as ordinary files are eligible, including pinned ones. Offline, recall and explicit unpinned flags disqualify an item. So do symbolic links, junctions and **all** other reparse points, including cloud items that appear locally available. An unsafe ancestor can block the whole root. Leave these safeguards in place.

Use a separately authorized test account and isolated settings with synthetic documents. Hosted Windows tests do not establish provider compatibility. Repeat for each intended provider and record the Windows and client versions, flags, skips and results.

1. Prepare distinct known words in a local control, an already-local synchronized file, a pinned file and an online-only file. Disable previews and avoid opening the placeholder. Record attributes, availability and provider transfer counters. Start monitoring downloads before scanning.
2. Run `pm knowledge sync --source files` and `pm knowledge status`. Use `pm knowledge search WORD --source files` and `pm knowledge show REFERENCE` to verify eligible text and revisions. Record a skipped local reparse item as unsupported.
3. Search for the online-only word. Require no returned content, no local availability change and no content transfer through sync or lookup. Check provider logs as well as attributes. Stop if a file downloads. An empty search alone cannot establish this.
4. Withdraw test access to a previously verified file. Check that its old reference yields no text. Sync and check the denial or skip. Restore authorized access and verify again.
5. Disconnect the test UNC share during collection. Check that the affected source is withheld and the connection failure visible. Reconnect, edit the test document and sync again. Confirm complete coverage, the new text and rejection of the old revision. Record any provider caching that prevents reproducing disconnection.

### Isolated OneDrive residency trial for maintainers

Routine collection still skips cloud reparse points. The following trial is restricted to an isolated Windows test account with permission to use synthetic files. It cannot enable a provider in your settings. Stop if the client starts a content transfer.

1. Under the OneDrive account root, create a new `pm-residency-test` folder containing only `pm-local.txt` with the word Orchid and `pm-online.txt` with a different word. Wait for sync. Keep the first file on this device and make the second online-only. Close previews. Start recording provider transfers and availability.
2. From the checkout, run `python scripts/check_onedrive.py --synthetic-folder "C:\Test\OneDrive\pm-residency-test"` with your test path. It checks registration, cloud tags, sync status, file identity and the bytes reported on disk before reading the local control. It never asks Windows to download or pin anything. It checks the online control without opening its content.
3. Require the local word, refusal of the online control, unchanged availability and zero document downloads in provider logs. Repeat after making the local control online-only and after withdrawing access. Both runs must refuse the read. Record the provider, Windows build and client version. A successful script result alone cannot verify the absence of downloads. Leave routine use restricted until independently validated.
