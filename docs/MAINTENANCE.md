# Returning to work and keeping evidence current

## Start with the task

Run `pm today` for your normal screen. Answer **y** at the optional task offer to [refresh information](REFRESH.md), reopen work or enter Doctor. Reopening a saved selection offers a return after maintenance when health checks are open. **Use `pm today --guided` in a private terminal** to pick a task without remembering its command. Enter goes back at a numbered menu. Type `m` for more choices. A confirmation defaults to no. These menus are optional. Existing unattended calls never need to answer them.

- After time away, choose **Catch up after time away**. This compares with catch-up memory for that scope. The daily view alone does not represent everything since your last visit.
- For a meeting, choose **Prepare for a meeting**. Give the meeting a name and optionally check a private topic. For distribution, choose **Brief my director**. Review the factual leadership report yourself before sharing. Neither action publishes.
- To check a decision or look for risks, use the question or risks choice. It searches authorized local evidence. A search for risks is a starting point, not a full register audit. An empty search cannot prove absence.
- Use **Remember something** for a note. Choose **Capture a commitment** to confirm a follow-up. If your inbox uses a shared location, everyone with access to it may see the note. Review that choice before writing.
- **Resume saved work or follow-ups** shows explicit selections by date and subject, confirmed follow-ups and outstanding checks. Saved items are bookmarks. Reopening rechecks current access and can produce a different result. Clearing a follow-up keeps the note. Forgetting a bookmark leaves evidence intact.

The chooser uses the full configured scope. Use the direct commands for narrower filters or specialized settings. A new project without workstreams can still use the chooser, notes, Doctor and project assessment. Add a workstream before running workstream reports.

## Something is missing

For a missing or expired credential, choose **s** in Today’s tasks, setup, or guided Doctor. [Restore sign-in](START.md#restore-sign-in) before retrying the task.

Choose **Fix a problem or verify coverage** or run `pm doctor --guided`. This starts from local observations. Choose **Check live access** for fresh service checks. A successful login alone cannot verify the source tree or the contents of a register.

For an interrupted live read, [recheck affected items together](REFRESH.md#recover-after-an-interruption). The group is saved privately across sessions. A recheck cannot repair credentials or approve a new scope.

1. Read the first problem and the list of usable sources. An unverified source is withheld even if local records were saved. A limited scan can provide leads with omissions.
2. For an interruption, choose **Continue verification**. Approve the stated source. Each pass takes up to 20 inventory pages. Keep going from the last saved page as needed. An expired inventory or inconsistent identity requires a new inventory. Check the cause before restarting.
3. For a moved or missing page, select **Manage Confluence links and registers**. Pick the affected team, product, workstream, register or explicit tree and **Replace using a link**. Copy the full address from the authorized site. For example, use `https://example.atlassian.net/wiki/spaces/DOC/pages/123/Plan` or `https://example.atlassian.net/wiki/spaces/DOC/folders/123`. Short links and redirects cannot establish identity. Check the proposed scope, approve only the correct location and accept the verification offer. A missing page may mean access was withdrawn. A stable ID survives a rename when the hierarchy still matches.
4. If interrupted after saving, return to verification. A new or changed source stays unverified until collection succeeds. You do not need to save it again. If you stopped before saving, start the edit again. No proposed link or partial form is retained.
5. Check the result, deadline and omissions. Confirm a known original in each important scope. Directory contents behind a skipped boundary are unknown. Choose **Manage individual checks and reminders** for tomorrow, the next weekday or a specific local date. Resuming clears just that reminder. Deterioration can bring it back sooner. Critical warnings and knowledge restrictions continue. Live disagreements, inventory declines, skipped content and failed scans have separate reminders. A recovered problem loses its old date. A new denial or damaged private memory needs attention immediately. Deferring a reminder never makes withheld material usable. There is no background notifier.

**One Confluence inventory shares a verification result.** A broken required root withholds that source as a whole. Other sources have separate checks. An explicit collection list replaces implicit selection. Review the whole list and overlapping permissions before making that change. A product link alone does not add it to an explicit list. Register URLs may intentionally identify independent approved roots. A product or workstream link within a team must prove its expected ancestry. Ambiguous aliases, unsupported sites, missing parents and custom configurations that cannot be safely edited require the settings owner to resolve them. Do not substitute a page on title alone.

## What changes when you edit

**Show active settings** displays the path, selection reason, projects, folders and embedding consent without printing credentials. A missing or invalid explicit file stops the command. Check the location and permissions or correct the override. An explicit command-line file takes priority over `PM_CONFIG`. With neither override, normal reads check the working folder, home, then the installation. Setup and init default to home and can create a new file with `--path`. Update targets an explicit file or home. Use `pm --config FILE doctor --guided` to keep work on a specific existing file. The installation template is protected.

Use **Add or change a folder** to select the location and name, optionally set scope or advanced settings, and approve the preview. Blank scope permits general organizational search, subject to authorization. See [file safeguards](FILES.md). No content is sent to remote sources by collection.

- Stopping collection changes the settings. Review overlapping roots and schedules. Content can remain on disk.
- **Delete retained evidence** separately removes one source's local evidence, indexes, derived vectors and scan. A later authorized refresh can collect it again. The operation does not securely erase storage media or backups.
- **Forget this selection** removes a private question or meeting bookmark only. Check local backup and retention rules separately.

## Private operational state

The local knowledge database holds a current scan, trusted and last completed counts, unresolved coverage changes, live checks with hashed evidence fingerprints, service waits and private recovery locators (issue keys, page IDs or previously approved relative file paths), current failure and continuation data and the latest refresh. Purging the source removes its scan. The profile-specific `maintenance-*.json` under `state.local_path` (normally `~/.pm-tools`) contains only the latest scheduled-start time, review flag and start, up to 128 reminder digests with their source digests, incident types and local dates, and up to 512 hashed legacy binding pairs. A digest is not encryption. Protect this folder and backups. No task history is inferred. With pm-tools stopped, the settings owner can archive or remove the associated maintenance file under retention policy. This forgets reminders and historical binding checks. Convert legacy titles to verified IDs first. Process-owned lock files contain no note text and may persist. Never delete them to interrupt a writer.

## After an accepted upgrade

Follow [installation and backup instructions](../INSTALL.md). Keep schedules paused until you have checked the active settings and reverified the authorized sources. Existing remote evidence from before M6 needs one fresh verification. Older file evidence with a different signature also needs a fresh check. There is no automatic change to embedding consent. Review optional settings in guided Doctor, use Enter to keep current values and `q` to save completed review answers and stop. Return to Doctor to resume. See [automation](AUTOMATION.md) before renewing any schedule.
