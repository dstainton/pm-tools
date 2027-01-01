# Get current information

Type `pm` and choose **Refresh sources or verify current information**. Select a live target to answer an immediate question. For approved local collection, choose the appropriate batch or full check and review its effect first. Use **Continue unfinished checks only** to return after an interruption. **Check source freshness** shows outstanding gaps. **Repair access** opens the recovery choices.

## In a meeting

Run `pm knowledge sync --issue APP-17` for the fictional Juniper issue. Substitute an authorized issue key. For a guided live check, use `pm doctor --guided`, then **Refresh or read current information**. Pick the target and optionally enter words to find. [Enter] at a numbered choice cancels.

**Live extracts only** means the source answered now. Check the retrieval time, original link and wording. A match is a lead. No match proves nothing about the rest of the project. The terminal shows up to 12 extracts of 1,500 characters each. Use the original for more detail. Structured output contains all selected extracts and may contain sensitive information. Keep it private.

These reads work during a longer collection. They never update Jira or Confluence. They do not add live content to the search index, a report, a model or a saved question. A conflicting older local copy can be withheld. To use the new revision in saved investigations or approved report evidence, update the index, check coverage and review the citation again.

### From a meeting back to a saved question

1. Read the issue or page individually. If the result differs from local evidence, use the live extract for this discussion and check its link. The disputed family stays out of indexed answers, even if other records remain available.
2. Use **Verify a source** in `pm doctor --guided` if you are ready to update local evidence. If another check is running, let it finish. A check that began before your live read cannot settle a conflict. Choose **Verify a source** in Doctor after it finishes. You can decline and return later.
3. If verification disagrees or a read stops, run `pm doctor --guided`. Follow the [recheck steps](#recover-after-an-interruption). A search listing can lag. A missing response and a later full inventory can retire a warning without authorizing future access.
4. Check the result for outstanding live checks, coverage changes and the deadline. Run `pm knowledge resume`. Reopening runs the question again. Review the new citations. A previously saved citation may no longer be available.

## Read knowledge status

Run `pm knowledge status` to see the last recorded refresh and the current state of each local source. The refresh result describes that attempt. Each source has its own verification window. A successful live Jira read in Today does not update the local copy.

- **Failed operation** identifies the Jira or Confluence read that stopped a scan. Check the **HTTP status** when available. For example, a register search can work even if listing the pages below a starting page fails. The operation and code help distinguish those requests without showing private addresses or response content. Older scans may have only a stage and cause.
- **Last successful check** shows the completion time in UTC. Unknown means no verified time is available.
- **Automatic continuation paused** applies to that source. Three failed attempts without saving another page, restricted access, a required restart, or an expired unfinished scan can pause it. Other eligible sources can still run.
- **Service wait** gives the earliest retry time. Respect the wait even if access has been restored.
- **Recovery options** lists applicable checks. Reading status does not run them. For a connection failure, check the network, service, and sign-in with `pm doctor`. For a denied folder, confirm that it is available offline and readable. For example, `pm knowledge diagnose --folder Plans` checks metadata for the approved folder named Plans. It cannot grant access.
- **Scan details** are available with `pm knowledge status --details`. To inspect just Jira, use `pm knowledge status --source jira --details`. Check the counts, elapsed time, and deadline before deciding whether to change a page budget.

After resolving the cause, open `pm doctor --guided` and choose **Verify a source**. Review the scope before approving a check. An unfinished scan that expired needs a fresh check. Increasing the page budget cannot restore a connection or grant access.

### Read the counts

Start with `pm knowledge status --source confluence` or `pm knowledge status --source jira`. Status reads the local database. Sync and refresh show the same information after checking the selected sources.

- **Saved** counts distinct records in this scan. Jira issues, comments and history events have separate rows. Confluence separates pages, blog posts and direct comments. An inventory batch can contain many records. The `--pages` limit applies to batches.
- **Indexed** counts records with a local search entry. A title or metadata may be all the index contains. **Searchable records** counts only eligible entries. Unfinished changes and expired results are withheld. Outstanding live checks can withhold individual records.
- **This run** counts records added to the scan during this attempt. For example, 100 saved earlier plus 25 saved on resumption gives 125 records. Read the Issues row to see how many are Jira issues. A failed batch adds nothing. A skipped source retains its **Last run**. Time spent between attempts counts towards the verification deadline but stays out of the latest run time.
- **Scan so far** gives progress across attempts. **Previously indexed** describes the earlier completed check. Those counts do not grant access to an older copy.

The first completed scan establishes a baseline. The next scan compares each record with the last completed check under the same settings. **New** means newly observed in this collection. An old issue that becomes visible can be new here. **Updated** means the saved revision changed, including changes to collected metadata. **Unchanged** means the revision matched. Only a completed check reports **No longer seen**. A permission change or a move can explain an absence. Check the original before concluding that something was deleted.

For a closer look, run `pm knowledge status --source jira --details` or `pm knowledge status --source confluence --details`. The same option works during an approved collection, for example `pm knowledge sync --source jira --continue --details`. A live lookup of one issue or page has no collection totals.

Details show the latest attempt's HTTP requests including retries, inventory batches, duplicate observations, exclusions, indexing gaps and the size of the shared local database. For a verified source with no unresolved live checks or count drops, review indexed issues by project or pages by space. Product and workstream groups can overlap. One issue in two workstreams counts once in their shared product. The update windows cover the past 24 hours, 7 days and 30 days. They overlap and use source update times. Missing, date-only, invalid and future times are excluded.

## Recover after an interruption

A search can use only eligible local information. A failed check leaves a gap. The time an update began cannot establish when it succeeded. If you see **unknown**, check access before relying on the result. After a question, select an outdated copy when offered. You can also choose **Verify one source** under **Refresh sources** to review the proposed copy, respect any waiting period and approve a check. Repeat the question when verification finishes. Authorization for a schedule does not give a question permission to copy more information.

The saved overview (`pm overview`) reads the saved state of each source separately. A problem with Jira can leave verified Confluence evidence available. Use the suggested command for that profile and return to the selected perspective after the check. For example, with Jira selected, use these routes.

| Local observation | Next step |
|---|---|
| Never collected | If authorized, run `pm knowledge sync --source jira` |
| Resumable scan | `pm knowledge sync --source jira --continue` |
| Restart needed or unfinished verification expired | Review the source and checkpoint replacement in `pm doctor --guided` |
| Service wait | Check `pm knowledge status --source jira` and wait until retry is allowed |
| Denied, authorization changed or live checks outstanding | Use guided Doctor to review access, individual checks and the source separately |
| Completed verification expired | Refresh the selected source if still authorized |
| Empty or limited inventory | Check status, scope and omissions before interpreting results |

Opening the overview never starts these operations. A repeated sync alone cannot authorize a restart.


1. Run `pm doctor --guided`. Check the affected source, count and reason. Keep working with other verified records. An incomplete source stays unavailable until verification finishes.
2. Restore your VPN, sign-in or approved access if needed. Respect any service wait. Choose **Recheck current information** and **Recheck affected items now**. This approves a group of reads. Leave the list to pm-tools. It can read issues together or check them separately when permissions or comments are in doubt. **Show private check details** uses short codes to avoid exposing restricted names. After a successful recheck it shows the corresponding confirmed identifiers. Only use it in a private terminal.
3. Check the number remaining. You can stop and come back. Completed groups stay saved. **Continue working** keeps the checks in Doctor. Use **Manage individual checks and reminders** to defer eligible reminders. Access problems stay visible.
4. Approve source verification separately to index a real change, check omissions or finish an expired scan. A recheck alone can confirm matching copies within an existing verification window. It never extends that window. If a record keeps disagreeing, confirm its current location, access and revision with the owner before trying again. A structural Confluence error needs binding repair. A moved file must still pass the approved folder checks.

**History dates** use UTC for instants. A date without a time keeps its calendar day. If Jira cannot confirm a date, the change is labelled undated and excluded from dated questions. A saved question reuses its date. This filter applies to changes and decision dates. It cannot recreate the entire project as it looked on a past date.

## Which check to use

| Need | Choice | What you can rely on |
|---|---|---|
| A specific issue, page or document now | Read a current issue or page, or choose a document | The selected authorized extracts only. Ask a new question by reading again. |
| Finish a stopped check | Continue unfinished checks only | Resumes eligible checkpoints and leaves completed or unstarted sources alone. |
| One source was skipped | Verify one source | Select it here or use **Verify a source** in Doctor. Review the prompt before restarting a changed inventory. |
| Recent changes for ordinary work | Update the index with recent changes | Refreshes each eligible source independently and resumes unfinished checks. After a recent full check, batches Jira reads. The first check or a full check due after 12 hours uses comprehensive collection. |
| A batch check now | Run a batch update now | Checks the current inventory and reuses verified unchanged material. A missing or incomplete batch withholds that source. |
| Initial collection, major changes or reconciliation | Verify all sources in full | Checks removals, current visibility, memberships and history. Rechecks completed sources too. Each source returns to use after its own verification. |
| One folder | Check one folder or document, then leave the document path empty | Updates only the selected root after approval. Check skips and unreadable files before drawing conclusions. |

Both modes withhold pending changes until verification finishes. For [new folders](FILES.md), search can recheck matches from the previous index within its original deadline. Manual sync keeps checking these folders in batches unless you set `--pages`. Scheduled jobs keep their budgets. A checkpoint keeps its mode on continuation. Use a fresh inventory only after reviewing the impact. Every verified scan expires 24 hours from its start. Neither opening a saved question nor reading one issue extends that deadline. Jira search can lag behind direct reads. Confluence and folder updates still recheck inventory, access and direct comments or bytes. No fast change feed is assumed for these sources.

**Refreshed** means this invocation completed a new scan. **Resumed** continues a checkpoint. Check whether it finished. **Attempted** can mean only part of the work was saved. **Skipped** means no new check and no new deadline. **Unchanged** counts matching indexed revisions. **Unavailable** sources and **withheld** records cannot support an answer. Other verified records can still help. When individual comment or history checks take longer, you can interrupt and resume from the last saved page.

If a full check encounters an unfinished batch, it finishes the batch first and uses any remaining page budget for the full check. If the full check is still due, choose it again. A batch request resumes an unfinished full check in its original mode. A full check never overrides an access failure, service wait or required restart.

## Direct commands

Replace the examples with approved names on your site.

```text
pm knowledge sync
pm knowledge sync --continue
pm knowledge sync --full --pages 200
pm knowledge sync --incremental --source jira
pm knowledge sync --issue APP-123 --question "What changed for APP-123?"
pm knowledge sync --issue APP-123 --issue APP-456
pm knowledge sync --epic APP-100
pm knowledge sync --workstream RT
pm knowledge sync --product JUN
pm knowledge sync --url https://example.atlassian.net/browse/APP-123
pm knowledge sync --url https://example.atlassian.net/wiki/spaces/DOC/pages/123/Plan
pm knowledge sync --page 123 --question "approval"
pm knowledge sync --tree 123
pm knowledge sync --register Decisions
pm knowledge sync --folder Plans
pm knowledge sync --folder Plans --document "Meetings/Launch.docx"
pm knowledge recover --source jira
pm knowledge recover --source confluence
pm knowledge recover --folder Plans
pm knowledge diagnose --folder Plans
pm knowledge status
```

Use `recover` for outstanding live checks on one source. The default is up to 200 items and 400 HTTP attempts, including retries. `--pages` from 1 to 100 allows ten items and twenty attempts per unit. A single large history must fit the request budget. Increase the budget only after reviewing the cost. Rerun to continue, or review outstanding checks in Doctor. Exit status is nonzero while checks remain.

Use `--continue` alone or select one source or folder. **Refresh sources** and **Repair access** use the same result as a direct check. Declining a check leaves the earlier coverage in place. A sync with incomplete verification, a pending full check or unresolved live checks returns a nonzero exit status. Structured coverage includes `activity`, `detail` and the actual scan mode when known.

Choose one target per request. Repeat only the issue option. Jira scopes follow configured workstream membership. Product reads combine the configured member streams. An epic read covers its direct children in the same project. A live Jira selection has a default budget of 20 batches of up to 100 issues. Adjust with `--pages` from 1 to 100. A larger selection stops before downloading issue bodies. A Confluence tree or register is limited to 1,000 pages and existing authorized ancestry. A page URL requires the configured HTTPS site, correct space and stable ID. A broken required root can still prevent a live page read.

## If coverage changes

Open `pm doctor --guided`. An unavailable source cannot support a conclusion. A smaller verified inventory can still provide evidence, with a warning before conclusions. Use **Manage individual checks and reminders** to reopen a repair, choose tomorrow, the next Monday to Friday working day, or a future local date. Critical problems stay active. Deferral never changes which evidence is available.

If you have confirmed an expected reduction independently, choose **Review coverage** and approve the new expected counts. This does not restore excluded content or fix permissions. Otherwise decline acceptance and check again. A changed folder may need a new inventory. Approving it replaces just that folder's checkpoint. Repeated instability requires a stable copy or a narrower approved scope.

[Return to saved work](MAINTENANCE.md) · [Approved automation](AUTOMATION.md#knowledge-refresh) · [Folder checks](FILES.md#windows-folder-validation)
