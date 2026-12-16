# Everyday commands

**Before you start**

- `pm report` and `pm changes` update memory only after required local files are written. If publishing fails, use `pm publish` with the saved report. If saving memory fails, the next run can repeat items. Current register status is separate from period changes. Older open risks and decisions remain visible in internal reports and `pm changes`. Check unfamiliar or missing statuses in Confluence. Results use the newest 200 accessible pages per register. Missing roots or detected limits leave comparison memory unchanged.
- View stored notes with `pm inbox` without using a model. For drafts on active notes, request `pm inbox --suggest`. Filing with `pm inbox create` still requests a suggestion. Keep notes private. See [inbox recovery](#inbox-recovery) if saving or filing fails.

Once `pm setup` has run, these are the commands that fill a week.

- `pm today` each morning. `pm do N` for the number on the screen. `pm changes` is what changed since you last caught up. `--since` and `--sprint` do not move that memory.
- `pm lint` prints the findings, then writes the file. Severity is a word (`Error`, `Warn`, `Review`).
- `pm ready` is the team's working agreement, as a pass or a fail.
- `pm refine` is the queue for titles, criteria, and estimates.
- `pm note` and `pm inbox` are capture and filing.
- `pm assess` reads every open issue in the Jira project, including issues no workstream claims, and writes a Markdown assessment.
- `pm report` and `pm brief` narrate a period. With no flags they mean "since last time". `--since YYYY-MM-DD` and `--sprint 138` ask for a window. A named window does not move the "last time" memory. `role` chooses the report: product management, analyst, developer, service designer, leadership, or partner. `--audience work` is the older generic internal report. `--audience` overrides the role for one run. Each profile keeps its own file and its own memory. A missing `role` means product management. `--sources full` adds the source tables. The default keeps the inline citations.
- `pm ready --plan` is the planning view. `pm metrics --sprint` is the Sprint review. `pm today --all` includes blocker links. Full delivery tables stay on `pm metrics`.
- `pm me` is your own open work as it stands today. `--sprint`, `--since`, or `--days` is that window. It does not move the weekly-report memory.
- After `pm knowledge sync`, ask `pm knowledge ask "What changed for APP-17?"`. Check the retrieval mode, gaps and cited sources. [Authorized hybrid search](../README.md#search-approved-evidence) falls back to words and links when unavailable. Add `--lexical` to keep models off.
- `pm show APS-30` is one issue, on screen.

A Sprint is both the issues in it and the fortnight it covers. `--sprint 138` uses both.

## Inbox recovery

With the M2.1 fix, only a missing `inbox.json` starts an empty inbox. If reading fails, stop and check folder access and synchronization. Keep a private copy of a damaged file before restoring a verified backup. Do not delete it to start over. A failed save leaves the previous inbox in place. Check space, permissions and file locks before trying a local edit again.

**If filing stops, check Jira before retrying.** An empty `inbox-N.pending` file beside the inbox protects note N from another submission. Check the reported issue key and Jira description against the note. The local `write-log.jsonl` may help, but a missing entry does not prove creation failed.

- If the issue exists, record its key. After fixing local storage, use `pm inbox drop N` with the note number. This retires the note locally and clears the marker without changing Jira. It does not recreate a missing audit entry or attach the key to the note.
- If the outcome is unclear, leave the marker in place and ask the Jira administrator to verify. Only if no issue was created and no filing is running, remove that note's marker and retry.

The inbox uses `state.shared_path` when configured. The write log stays local. Use one writer at a time and let shared folders finish syncing before switching devices.
