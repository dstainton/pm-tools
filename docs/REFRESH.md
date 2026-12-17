# Get current information

## In a meeting

Open `pm today` in a private terminal. After the daily screen, answer **y** to open tasks. **Refresh information or read a current issue or page** lets you paste a link, enter a page number or list Jira keys separated by spaces. Enter a few words such as **release date** to find matching extracts. Leave that field empty for all selected records. Choose **m** for more options. Enter at a numbered menu goes back. If the daily service is unavailable, accept the recovery offer. You can also open the same tasks directly with `pm today --guided`.

**Live extracts only** means the source answered now. Check the retrieval time, original link and wording. A match is a lead. No match proves nothing about the rest of the project. The terminal shows up to 12 extracts of 1,500 characters each. Use the original for more detail. Structured output contains all selected extracts and may contain sensitive information. Keep it private.

These reads work during a longer collection. They never update Jira or Confluence. They do not add live content to the search index, a report, a model or a saved question. A conflicting older local copy can be withheld. To use the new revision in saved investigations or approved report evidence, update the index, check coverage and review the citation again.

## Which check to use

| Need | Choice | What you can rely on |
|---|---|---|
| A specific issue, page or document now | Read a current issue or page, or choose a document | The selected authorized extracts only. Ask a new question by reading again. |
| Recent changes for ordinary work | Update the index with recent changes | Resumes eligible work. After a recent full check, batches Jira reads. The first check or a full check due after 12 hours uses comprehensive collection. |
| A batch check now | Run a batch update now | Checks the current inventory and reuses verified unchanged material. A missing or incomplete batch withholds that source. |
| Initial collection, major changes or reconciliation | Verify all sources in full | Checks removals, current visibility, memberships and history. Completed sources can remain available while another continues. |
| One folder | Check one folder or document, then leave the document path empty | Updates only the selected root after approval. Check skips and unreadable files before drawing conclusions. |

Full and incremental scans both withhold the active source until all its pages finish. A checkpoint keeps its mode on continuation. Use a fresh inventory only after reviewing the impact. Every verified scan expires 24 hours from its start. Neither opening a saved question nor reading one issue extends that deadline. Jira search can lag behind direct reads. Confluence and folder updates still recheck inventory, access and direct comments or bytes. No fast change feed is assumed for these sources.

## Direct commands

Replace the examples with approved names on your site.

```text
pm knowledge sync
pm knowledge sync --full --pages 200
pm knowledge sync --incremental --source jira
pm knowledge sync --issue APP-123 --question "What changed for APP-123?"
pm knowledge sync --issue APP-123 --issue APP-456
pm knowledge sync --epic APP-100
pm knowledge sync --workstream ABC
pm knowledge sync --product PRODUCT
pm knowledge sync --url https://example.atlassian.net/browse/APP-123
pm knowledge sync --url https://example.atlassian.net/wiki/spaces/DOC/pages/123/Plan
pm knowledge sync --page 123 --question "approval"
pm knowledge sync --tree 123
pm knowledge sync --register Decisions
pm knowledge sync --folder Plans
pm knowledge sync --folder Plans --document "Meetings/Launch.docx"
pm knowledge diagnose --folder Plans
pm knowledge status
```

Choose one target per request. Repeat only the issue option. Jira scopes follow configured workstream membership. Product reads combine the configured member streams. An epic read covers its direct children in the same project. A live Jira selection has a default budget of 20 batches of up to 100 issues. Adjust with `--pages` from 1 to 100. A larger selection stops before downloading issue bodies. A Confluence tree or register is limited to 1,000 pages and existing authorized ancestry. A page URL requires the configured HTTPS site, correct space and stable ID. A broken required root can still prevent a live page read.

## If coverage changes

Open **Fix a problem or verify coverage**. An unavailable source cannot support a conclusion. A smaller verified inventory can still provide evidence, with a warning before conclusions. Use **Manage individual checks and reminders** to reopen a repair, choose tomorrow, the next Monday to Friday working day, or a future local date. Critical problems stay active. Deferral never changes which evidence is available.

If you have confirmed an expected reduction independently, choose **Review coverage** and approve the new expected counts. This does not restore excluded content or fix permissions. Otherwise decline acceptance and check again. A changed folder may need a new inventory. Approving it replaces just that folder's checkpoint. Repeated instability requires a stable copy or a narrower approved scope.

[Return to saved work](MAINTENANCE.md) · [Approved automation](AUTOMATION.md#knowledge-refresh) · [Folder checks](FILES.md#windows-folder-validation)
