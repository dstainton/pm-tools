# Everyday commands

Type `pm` and choose **Review today’s priorities and follow-ups**, **Catch up on changes**, or **Review issues that need attention**. Daily priorities and saved commitments can predate the comparison period. Triage has its own numbers. Select the proposal, check the exact payload, and decline or approve. A changed, ambiguous, or replaced action requires a fresh review.

For a team meeting choose **Prepare for Sprint Planning**, **Prepare for refinement**, or **Prepare for Daily Scrum**. Each produces its own result. [Find the outcome you need](JOURNEYS.md) or use the direct commands below.

In a private terminal review the numbered actions from `pm today`. [Read a live issue or page during a meeting](REFRESH.md) even while the index is busy.

Start with `pm`. Use `pm changes` to catch up and `pm knowledge resume` to [reopen saved work](MAINTENANCE.md). Use `pm doctor --guided` for incomplete collection, settings review or deferred verification.

**Before you start**

- `pm report` and `pm changes` update memory only after required local files are written. If publishing stops, [check delivery](#check-delivery) before retrying. If saving memory fails, the next run can repeat items. Current register status is separate from period changes. Older open risks and decisions remain visible in internal reports and `pm changes`. Check unfamiliar or missing statuses in Confluence. Each register now checks up to 2,000 accessible pages across dates. At the limit, check Confluence directly. Narrow the register or raise `confluence.catalogue_limit` up to 10,000 and retry. Missing roots or detected limits leave comparison memory unchanged.
- View stored notes with `pm inbox` without using a model. For drafts on active notes, request `pm inbox --suggest`. Filing with `pm inbox create` still requests a suggestion. Keep notes private. See [inbox recovery](#inbox-recovery) if saving or filing fails.

Choose **Capture a thought** or **Capture a commitment or follow-up** to save something without connecting Jira. Use `pm task commitment` for a follow-up or `pm task note` for an ordinary thought.

After [guided setup](../INSTALL.md#fill-in-the-config), start with `pm today` for a workstream or `pm assess` for a project.

- `pm today` each morning. Use `pm do 17` only after checking the saved Today action numbered 17. `pm changes` shows changes since your last catch-up for that selection. A new product or workstream subset starts from the existing full comparison if available, then keeps its own date. It leaves the full comparison unchanged. If an older filtered run may have moved the shared date, use `pm changes --since YYYY-MM-DD` from the last known full review. `--since` and `--sprint` do not move comparison memory.
- `pm lint` prints the findings, then writes the file. Severity is a word (`Error`, `Warn`, `Review`).
- `pm ready` is the team's working agreement, as a pass or a fail.
- `pm refine` is the queue for titles, criteria, and estimates.
- `pm note` and `pm inbox` are capture and filing.
- `pm assess` reads every open issue in the Jira project, including issues no workstream claims, and writes a Markdown assessment.
- `pm report` and `pm brief` narrate a period. With no flags they mean "since last time". `--since YYYY-MM-DD` and `--sprint 138` ask for a window. A named window does not move the "last time" memory. `role` chooses the report: product management, analyst, developer, service designer, leadership, or partner. `--audience work` is the older generic internal report. `--audience` overrides the role for one run. Reports keep separate profile memory. Briefs remember the meeting name and its last profile. A missing `role` means product management. `--sources full` adds the source tables. The default keeps the inline citations.
- `pm ready --plan` is the planning view. `pm metrics --sprint` is the Sprint review. `pm today` includes explicit blocker links. Full delivery tables stay on `pm metrics`.
- `pm me` is your own open work as it stands today. `--sprint`, `--since`, or `--days` is that window. It does not move the weekly-report memory.
- After `pm knowledge sync`, ask `pm knowledge ask "What changed for APP-17?"`. Check the retrieval mode, gaps and cited sources. [Authorized hybrid search](REFERENCE.md#search-approved-evidence) falls back to words and links when unavailable. Add `--lexical` to keep models off.
- `pm show APP-17` is one issue, on screen.

The [personal summary](#check-assignments-and-blockers) uses the selected sprint as a period. An assignment can be in scope without belonging to that sprint.

## Read Today and Changes

Read **Status today** first. Check the date, products, workstreams, retrieved open issues, and source warnings. **Local knowledge** shows the last verification time for each source. Jira can return current issues even when its local index is stale. Read **Limitations** before interpreting the results, then use **Recovery options** if needed.

A **Review only** notice above the **Needs you** list applies to every suggestion. A notice beside a single issue applies only to that item. You can still read the saved suggestions. If status changes are unconfirmed, some moves may be missing. Check access with Doctor. For example, to retry Routing with fresh operational reads, use

```
pm today --workstream RT --refresh
```

Local search has a separate verification date. Check it with `pm knowledge status`. For [scan counts and deadlines](REFRESH.md#read-knowledge-status), use `pm knowledge status --details`. For skipped files, use the folder name from settings, for example `pm knowledge diagnose --folder OneDrive`. Choose `pm doctor --guided` to review recovery options. These checks do not authorize collection.

**My follow-ups** appears when there are reminders to show. Check global reminders in the full view. Then read the sprint goal, current matters, movement, and **Needs you**. **Refinement gaps** counts retrieved items in each workstream. The same issue can belong to two workstreams. Missing evidence can leave readiness uncertain. **Aging** measures days since the last update. A change of status may have happened earlier.

### Personal review or Jira change

Today and triage compare Jira accounts on this site. For your own blocker, review the blocker and expected resolution date. For inactive work, review progress and decide what to do next. These reminders prepare no comment and change no date. An overdue item can still have a separate due date proposal. If the assignment is unclear, check Jira. An empty assignee field confirmed by Jira can still lead to a self-assignment proposal.

For another verified assignee, review the suggested comment before approving it. The assignee is checked again before sending. Reassignment can stop a saved request even after approval. Reopen Today or triage and check the new suggestion. Personal choices remain available from saved work. If the outcome of a send is uncertain, check Jira and the write log before trying again.

### Catch up after time away

Start with **Catch-up status**. Check the comparison period, selected work, and coverage. Read **Limitations** before interpreting the results. For partial results, **Recovery options** offers checks and a retry for the same selection. These commands appear only in the terminal.

Under **Decisions and risks**, read current register entries across all dates separately from changes in the period. A newly found proposal still needs a decision.

Under **Sprint changes**, each issue key appears beside its workstream and summary. Wrapped lines continue under the summary. Counts include repeated issues across movements and workstreams. Under **New work**, the backlog and future sprint list shows exceptions. An issue missing both an Epic and an estimate appears once per matching workstream.

Check **Saved report** for the actual file and comparison result. A partial file can be useful while the previous date stays in place. An explicit start or sprint also leaves that date alone. After an interruption, inspect any retained copy privately, check storage and access, and verify the date. Retry the same selection, for example

```
pm changes --workstream RT --since 2026-11-01 --refresh
```

## Current matters

Start with `pm today`. Use the number shown beside an action. Check the separate current matters before reading recent movement. A Jira target on a numbered action is the recorded date. The proposed change still needs review. A blocking link identifies both tickets even when neither has a Blocked label. An unconfirmed link records the relationship. Check the named tickets in Jira before treating it as an outstanding blocker. Either endpoint can need verification. The view uses the configured workstream queries and accessible links. It cannot establish that every commitment is recorded.

Wait for the daily list to finish before using its numbers. Matching actions keep their numbers. Changed or recurring conditions receive fresh numbers. Check the current selection and scope before acting. Never substitute the same position in a new list. The screen or JSON must print successfully before pm-tools replaces the action list. If the run stops or saving fails, the previous selections remain. Fix any reported storage problem and run `pm today` again before acting. For JSON, check that the command exited successfully.

The screen shows up to two additional dates, links, risks, decisions and follow-ups each. Use `pm today --all` for the remaining retrieved items and Confluence references. The catalogue limit still applies. Leadership requests and urgent deadlines appear ahead of lower priority entries within their groups. Check missing sources directly. Use `--refresh` for operational reads and `pm knowledge status` for the separate local snapshot. The daily screen itself never synchronizes or searches knowledge. Run `pm knowledge sync --source jira` separately only when authorized to index Jira. `--json` stays actions only.

Capture as usual with `pm note "Call supplier"`. Use `pm note --follow-up "Call supplier"` to keep a reminder on the daily screen. For a saved note use `pm inbox edit 7 --follow-up`. Clear it with `pm inbox edit 7 --clear-follow-up` to keep the note. Filing or dropping retires the note. No dates or promises are inferred. Global reminders have their own group even on filtered days. Tagged reminders follow the selected scope.

```text
pm note "Ask supplier for consent"
pm inbox --find supplier
pm inbox edit 7 --review 2027-03-08 --due 2027-03-12
pm inbox edit 7 --review 2027-03-10
pm inbox edit 7 --clear-follow-up
pm inbox list 7
```

Use your actual note number. Either date also works on capture. Review defers attention until that local date. A deadline due within three days or already overdue always brings the reminder back. Clearing completes the reminder and removes both dates. The original text stays searchable.

Protect the screen and logs. Default redirected daily output hides reminder text. **The expanded view includes private text even when redirected.** Check who can read your inbox folder before enabling shared state.

## Return to an investigation

Check `pm knowledge status` after a [manual or scheduled refresh](AUTOMATION.md#knowledge-refresh). Review the [indexed counts and changes](REFRESH.md#read-the-counts) before relying on the results. Use `pm knowledge status --details` for project, space, product and workstream counts. Search Jira, Confluence, and [approved files](FILES.md) together. Use a distinctive issue key or subject.

```text
pm knowledge ask "What did the board approve for Juniper?" --lexical --save juniper
pm knowledge resume juniper
pm knowledge resume juniper --inspect 1
```

Resume checks current access and searches again. Inspect uses the original citation number. If the revision has changed, check the new evidence. A file may provide a lead while a cited decision or calculation remains useful in a partial answer. Check the original wording, effective date, and authority. Use `pm knowledge forget juniper --yes` to remove the selection.

## Private meeting preparation

```text
pm brief --for "Routing review" --topic "What was approved for Juniper?" --note 7 --facts --documents --save-private routing
pm brief --reopen routing
```

The same meeting can keep separate comparisons for different product and workstream selections. Return to the same selection to continue it. Older product-only history stays in place. A partial selection starts separately.

Saving keeps the meeting settings, topic, period choice, and note numbers locally. A Sprint selection keeps its Jira ID and dates. Date-only selections in older records cannot establish a Sprint. If you need a specific Sprint, make a new selection. Reopening reads the sources again and shows current factual preparation privately. It leaves files and comparisons alone. A removed note or unavailable revision may no longer be visible. Remove the selection with `pm knowledge forget routing --yes`.

Repeat `--note N` to select more active notes. A topic and notes are independent. A note never supplies search terms. Private preparation goes to standard error, separate from the saved Markdown, meeting memory and publishing. Keep terminal history and captured streams private. Review the file and audience before any distribution. Partner preparation omits the extra Jira list.

Use comma-separated product or workstream selections for a broader topic. Read each scope separately. The [knowledge search controls](REFERENCE.md#search-approved-evidence) apply. `--lexical` covers topic retrieval only. Existing operational page summaries have their own model settings. `--hybrid` authorizes local embeddings for the question and scoped evidence. Check the reported fallback, citations and gaps. A proposal cannot establish replacement. Confirm unresolved conflicts with the decision authority. Use `pm knowledge ask` for a deeper search.

A Confluence collection limit means earlier changes may be missing. Meeting memory stays unchanged even when filtering leaves fewer pages. Check the affected workstreams in Confluence, sorting by last modified and reviewing back to the date shown. The limit is conservative because a full batch can also be the final batch.

Leadership and partner briefs use the corresponding report audience rules before document summaries and publishing. Keep the private terminal stream separate. It can show authorized detail omitted from the shareable file. Check recipients and review the file before distribution. Source labels and known restrictions cannot establish every recipient's access.

A shorter document list alone does not stop the comparison date advancing. The brief considers the first five collected pages per product for its regular document section and applies audience filters. Internal views count omitted documents separately from register entries. Use `--documents` for all collected non-register document details privately. Truncated bodies, title-only reads and inaccessible pages still require checking the original. Use `--since YYYY-MM-DD` to revisit a period without moving meeting memory.

For deliberate factual output, run `pm report --facts` or `pm brief --for Planning --facts`. A drafting failure stops further optional calls and labels the fallback. Check any earlier generated text. A missing or stale snapshot leaves operational preparation available. Failed required output and detected incomplete register, page read or Jira limit checks leave comparison memory unchanged. Explicit windows leave memory unchanged too. Jira status comparisons use the previous meeting snapshot. A missing issue needs verification.

### Synthetic walkthrough

With an existing snapshot, one flagged reminder and an open decision last edited in 2020, these command sequences recovered the same requested facts in synthetic runs against M4 and M5A. Counts exclude setup and capture.

| Task | M4 | M5A |
|---|---|---|
| Check the daily screen, pending decision, reminder text and snapshot status | `pm today --all`, `pm changes --since 2025-02-01`, `pm inbox`, `pm knowledge status` | `pm today --all` |
| Prepare Board with note 1 and check the accepted Juniper decision against a proposal | `pm brief --for Board`, `pm inbox`, `pm knowledge ask Juniper --lexical` | `pm brief --for Board --topic Juniper --note 1 --lexical` |

The examples count commands, with mocked source reads. They do not measure elapsed time or human adoption.

## Director update

Choose **Prepare an update for an audience**, the teams, dates and **Leadership**. Review the file before sending. Read the source warnings first. If the register could not be checked, ask its owner about outstanding decisions. A separate warning about local search tells you what investigations can use. It does not change the coverage of the draft.

Start with `pm report --audience leadership --product JUN`. Replace JUN with your product. Add `--since YYYY-MM-DD` or `--sprint` to revisit a period without updating memory. Use `--refresh` for fresh operational reads.

Use `--facts` on report or brief for a factual view without models. If drafting fails, check the fallback notice and verify any earlier summaries. Complete factual output still updates normal comparison memory. Read any generated summary as a draft. Check the Jira comparison against the previous report for each workstream, even for a named window. The window controls document and register changes and a named Sprint selects Sprint work. Check current Epic targets, open decisions and highlighted risks separately. An outstanding risk explicitly requesting leadership attention remains visible even below the usual priority threshold. A missing item needs verification. A goal gives context. Delivery counts alone cannot show whether the goal was met.

- Look for **Leadership attention requested** on current items. Use an explicit label such as `needs-leadership` or a configured register field such as `Needed from` with value `Leadership`. Check unknown statuses directly.
- Read **Work under** as a link involving an issue within that Epic. Confirm an unconfirmed endpoint in Jira before describing a blocker as outstanding. Use `pm today --all` privately for ticket details. Only the accessible sprint and roadmap results are checked here. The report shows up to five distinct blocking descriptions and five open or uncertain Jira items of type Milestone or Commitment per workstream. Epic dates remain in the delivery table.
- If a source limit is reached, check Jira or Confluence directly. Narrow the workstream or adjust the approved limit and retry. Jira must confirm the final page, even for a short result. An exact-limit result can be complete. A full Confluence batch still triggers a conservative warning. Detected incomplete collection leaves comparison memory unchanged.

Leadership exclusions apply before summaries and exports. With configured leadership label exclusions, links to endpoints outside the visible workstream results and SharePoint files without label information are omitted. Check those sources privately. Register material stays in the register view, including when the same pages appear in a general search.

### Add a reviewed decision

This step is optional. Keep private preparation, terminal logs and notes out of the file. Use the following example only where the organization authorizes leadership sharing and recognizes the Confluence label `leadership-visible` for that purpose.

1. Privately run `pm knowledge ask Juniper --product JUN --lexical` or `pm knowledge search Juniper --product JUN`. Check gaps, open the source links and review each full revision. Use `pm knowledge show REFERENCE` to inspect the retained passage. Include any competing decisions or replacements in the review.
2. Check the recipients, destination, permissions, names, title, opening passage and decision fields. If unsure, leave the evidence private. Never add a label to work around a restriction.
3. If you saved the question with `--save juniper`, inspect each original citation with `pm knowledge resume juniper --inspect 1`. Use `--leadership-selection juniper:1,2` in place of the reference flags below. Use the original numbers even if a fresh search orders results differently. Keep the confirmation flag. Only eligible Confluence revisions can pass.
4. Otherwise copy the references printed below the chosen records. Replace FIRST and SECOND in the example. Use one to five selections for one decision history.

```text
pm report --audience leadership --product JUN --leadership-ref FIRST --leadership-ref SECOND --confirm-leadership-sharing --json
```

The confirmation attests to distribution permission. It grants no access and does not approve publishing. Only current, in-scope Confluence pages with **only** the leadership sharing label can qualify. A workstream filter requires matching workstream membership. The tool checks a complete recent snapshot and reads each page again. It must also confirm that the page and all its ancestors have no user or group read restrictions. If the service cannot supply these checks, keep the comparison private. Space permissions and recipient authorization still need human review. A missing, changed, excluded, restricted or unsuitable excerpt withholds the entire comparison. Cached-only operation also withholds it. Check `pm knowledge status`, refresh authorized evidence if needed, review the new references and retry. Optional context has no comparison memory of its own.

Check the recorded status, revision, source block, effective date and any unresolved precedence before forwarding. The comparison covers selected records only. A newer proposal alone cannot replace an approved decision. Review the complete Markdown file and destination before using `pm publish`. Partner reports never accept these selections.

## Inbox recovery

With the M2.1 fix, only a missing `inbox.json` starts an empty inbox. If reading fails, stop and check folder access and synchronization. Keep a private copy of a damaged file before restoring a verified backup. Do not delete it to start over. A failed save leaves the previous inbox in place. Check space, permissions and file locks before trying a local edit again.

**If filing stops, check Jira before retrying.** An empty `inbox-N.pending` file beside the inbox protects note N from another submission. Check the reported issue key and Jira description against the note. The local `write-log.jsonl` may help, but a missing entry does not prove creation failed.

- If the issue exists, record its key. After fixing local storage, use `pm inbox drop 7` with your note number with the note number. This retires the note locally and clears the marker without changing Jira. It does not recreate a missing audit entry or attach the key to the note.
- If the outcome is unclear, leave the marker in place and ask the Jira administrator to verify. Only if no issue was created and no filing is running, remove that note's marker and retry.

The inbox uses `state.shared_path` when configured. The write log stays local. Use one writer at a time and let shared folders finish syncing before switching devices.

## Check delivery

Review the saved file first. `pm publish FILE --dry-run` previews enabled destinations. Report and brief publishing use the same approval. Keep the private preparation stream separate from the file. The Confluence account must be able to verify the exact space and page. A configured parent must resolve before creation. Failed, partial or ambiguous lookups stop all sends. The preview shows the page, version or parent where applicable, any separate label operation, and a fingerprint for the configured Teams webhook. The webhook address stays private.

Leave Teams disabled unless an approved endpoint already accepts the existing JSON `text` payload. Microsoft has [retired Office 365 connectors](https://devblogs.microsoft.com/microsoft365dev/retirement-of-office-365-connectors-within-microsoft-teams/). Its [Teams guidance](https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/add-incoming-webhook) points to Workflows. This candidate neither creates a flow nor verifies a flow run. Pasting a new URL cannot establish compatibility. A compatible endpoint’s acknowledgement cannot prove that a person saw the message.

Use HTTPS. Plain HTTP is limited to loopback testing. Missing or invalid URLs and recognized retired endpoints stop the entire request before preview. A valid URL alone cannot prove access or delivery.

Approve only the shown operations. Enter declines. Use `--yes` only for an explicitly approved automated send. Check each attempt in the private write log. A page can succeed before its label fails. A timeout or unconfirmed response can mean the destination already received the file. Check the actual page, labels and Teams channel with the destination owner. Keep the reviewed file and complete only missing steps. A new publish command can repeat a successful delivery.

Only a confirmed operation records `success` and permits the next operation. The other outcomes stop the command with a nonzero exit.

| Log outcome | What to check |
|---|---|
| `accepted` | The service accepted a request for processing. Ask the destination owner to verify completion. |
| `failure` | Check the rejected operation, even when the service returned HTTP 200 with an error. |
| `uncertain` | A timeout, redirect, sign-in page, missing label or unexpected response leaves the result unknown. Check what already exists. |

## Check assignments and blockers

Use `pm me --workstream RT --sprint` or `pm me --product P --summary` for the selected sprint window when summary defaults to a sprint. Check the displayed sprint and dates. If several sprints are active, specify the name or ID. When access is incomplete, check permissions or use an explicit date with `--since`. The summary uses dates for completed work and shows open assignments in the selection.

For example, a workstream can have Sprint 7 with Jira ID 138 and Sprint 138 with ID 905. In that case `pm me --workstream WT --sprint 138` stops. Choose `--sprint "ALT Sprint 138"` or `--sprint id:905` for the latter, and `--sprint id:138` for the former. Use `name:` inside the quotes to force a literal name. `last` needs one closed sprint with the latest end date. Missing dates, multiple active sprints or a tie require a clearer selection or `--since`.

Personal summaries use UTC calendar dates, including both displayed dates. A window from 2026-12-01 through 2026-12-14 includes noon on the 14th and ends just before 00:00 UTC on the 15th. **Finished** uses resolution time. **Updated and still open** uses the latest edit, so a later edit can obscure earlier work. **Still open** shows current assignments regardless of activity date. Comments use creation time. Later comments do not use up the per-issue allowance. Search, issue and thread limits still apply. These summaries leave comparison history alone.

**If the summary says “Incomplete evidence”**, check which search is affected. A search for completions includes a day on either side to account for Jira time zones. An issue outside the displayed dates can use up part of the search limit before the date check. A blank section can therefore mean that no matching work was retrieved. Open assignments can also be partial. The warning stays in the saved report.

**If the search reached its limit**, check the missing work in Jira or select a narrower workstream and retry with `--refresh`. Refresh keeps the configured limits. `--cached` retains the warning on a limited result.

**If a search failed**, check the message for that search. Check your credentials for a sign-in failure or your permissions for access denied. For a temporary outage or inconsistent pages, retry when Jira is available. Repeat the same command with `--refresh`. Even `--cached` can contact Jira to retry a failed search or verify scope and sprint dates.

If all required searches fail and there are no usable findings, the command exits unsuccessfully. It leaves an existing report unchanged and creates no new report. Check the date before relying on an older file. When a search succeeds or earlier pages contain usable work, the report keeps that evidence and flags any failed search. A verified empty result is a successful check.

Use `pm daily --print` to see the saved Daily Scrum report in the terminal. It checks retrieved work in progress. Personal snapshots check open assignments and the overview checks its bounded sample. All use exact, case-insensitive `blocked.statuses` and `blocked.labels` matches. Defaults are `Blocked` and `blocked`. An empty list disables that marker. Missing enabled inputs can leave a check unavailable. A confirmed marker count cannot establish that other work is clear.
