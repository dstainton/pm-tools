# Choose an outcome

The task menu is in the [unpublished review build](../INSTALL.md#try-the-task-menu). For published 0.18.0, start with `pm help`.

In a private terminal, type `pm`. Choose by number or type the name shown. `pm task` and `pm today --guided` open the same menu. Opening it makes no service request. Complete the chosen outcome, then return to the shell. Examples use fictional Juniper (JUN), Routing (RT), and Jira space APP.

## Keep your place

- Choose by number, name, or task identifier. **Find another task** opens the remaining choices. Use **[M]** for more or `/word` to filter a long list. Use the numbers on screen. [B] returns from a task group. When you back out of a task selected from a search, the matching tasks appear again. Type `/update` to choose between a draft, a source refresh and a software update. Use any setting number from 1 to 12 on either page. Filtering keeps the original numbers. `pm task find` starts with six purposes. A search result needs a separate selection.
- [Enter] takes the displayed default. At a menu without a default it leaves. At approval it declines. Use **[Q]** in selectors or [Ctrl+C] to stop. Unsaved answers are discarded. Approved changes and completed saves remain.
- Use the same profile and original folder on return. **Return to saved work** finds notes, reminders, investigations, meetings, drafts, and pending checks. A saved copy shows what was prepared. Match a question or meeting by scope and UTC save time. Entries in the same second have separate numbers. Check the selection again before reopening or forgetting it. Reopening a saved question or meeting rechecks eligible evidence.
- Before storing work, check private and shared locations. The inbox can be deliberately shared. Use a private profile and local storage for sensitive work. Never put a credential, private note, or sensitive question in a shell command.

## Change settings or get help

**Manage settings and connections** opens roles, sign-ins, sources, workstreams, report preferences and local AI. For storage details, type `/storage` there and choose **See where settings and work are stored**. This runs `pm maintenance settings` even before you connect Jira. Keep the displayed paths private. Use **Show the commands pm-tools runs for me** to control learning. It starts on. Commands appear as they run, including the steps in a sequence. Private inputs and approvals can be withheld. **Get help** always comes last. Use `pm task help` offline for the menu path, prerequisites, command and result for any task. Help shows the syntax even with learning off.

Choose **Find another task**, type `/summary`, then choose **Review my saved overview** to read saved information without contacting services (`pm overview`). Choose **Review product delivery and risks** for a new product report (`pm task overview`).

Choose **Review new or changed settings** on page two to inspect defaults. Stopping before an answer leaves the file alone. If a review proposes file changes, check the effect on other tasks before saving. [Enter] at the save prompt declines.

## Choose your working role

**Working role** changes what appears first. **Scope** selects the work. **Audience** determines what may appear in a draft. Leadership and Partner are audiences. A Scrum Master uses an existing audience. Changing roles cannot grant access, impersonate a colleague, or approve a write.

Open **Change my working role** in `pm` or use `pm role`. Choose Product Manager by number or name and select **Make this my usual role**. Review the change and confirm it to save. [Enter] leaves your usual role and any cover unchanged. **One-time overview** opens the chosen overview. For one task try `pm task --perspective analyst`. Neither changes your saved settings.

For cover, choose Scrum Master and **Temporarily cover this role**. [Enter] accepts today and no end date. Enter dates as YYYY-MM-DD. The dates include both local calendar days. The role starts automatically and expires after the end date. A role chosen for this visit comes first, then active cover, then your usual role, then General. A future assignment leaves your usual role in effect until the start.

| Shortcut | Effect after approval |
|---|---|
| `pm role scrum master` | Choose once, temporary, or usual |
| `pm role scrum master --starts 2027-01-04 --ends 2027-01-15` | Cover both dates and resume your usual role on 2027-01-16 |
| `pm role scrum master --ends 2027-01-15` | Start today and cover through 2027-01-15 |
| `pm role analyst --starts 2027-01-04` | Start on that day with no end date |
| `pm role back` | Cancel an active or future assignment |

Use current or future dates when trying these examples. Only one assignment is saved per profile. Review replacement dates before confirming. For one task, use `pm task --perspective scrum-master`. For one saved overview, use `pm role scrum master --once`. While acting, open **Prepare an update**, choose Routing, **Leadership**, the period, and the output. The acting reminder stays in your terminal. The report follows leadership disclosure rules and leaves your usual audience alone.

## Find the work

| Choose in `pm` | Decisions and outcome | Direct route |
|---|---|---|
| Connect Jira or change scope and sources | Check the Jira site and project before signing in. Review the connection before saving. Stop there, assess the project or create a workstream for Today. Check the issue count before saving the rule. [First session and recovery](START.md) | `pm setup --guided` |
| Assess a Jira space | Select the project. Check unclaimed work, overlaps, missing fields, and coverage in the detailed file. | `pm assess` |
| Check project coverage | Review open issues outside groups and components. Exit 1 flags unclaimed work or incomplete retrieval. | `pm coverage` |
| Capture a commitment or follow-up | Check storage and type the commitment once. For dates use `pm task commitment --due 2027-01-15`. | `pm task commitment` |
| Update pm-tools software | Choose a release, main or a branch. Check the commit before approving. Read the summary for your next step. For a stakeholder draft choose Prepare an update instead. | `pm update` or `pm update --details` for package and settings details |
| Review today’s priorities and follow-ups | Select scope. Check status before due follow-ups. Your own blocker needs only a personal review. Select a visible row to review a suggestion. | `pm today` |
| Catch up on changes | Select scope and period. Check the linked report. Only a complete default save advances that scope’s history. An explicit date or Sprint leaves it intact. | `pm changes --workstream RT` |
| Review issues that need attention | Select an issue for personal review or to preview an eligible Jira change. Decline or approve at the preview. Press [P] for personal choices instead. Unchanged proposals retain their triage numbers. | `pm triage --workstream RT` |
| Inspect an issue | Choose scope and **My assignments**, then select the issue. Check its parent, direct component matches, dates, and blocker markers. | `pm task issue --workstream RT` |
| Review my assignments | Choose open now, a date, or a Sprint. Check limits before assuming all work is visible. | `pm me` |
| Find outstanding risks | Search eligible indexed evidence, including in project-only use. Verify leads against the register. | `pm task risks` |
| Review product delivery and risks | Choose the product. Read the product management draft and verify outstanding risks with owners. | `pm task overview --product JUN` |

## Review a daily action safely

Choose **Review a saved daily action** in the original profile and folder. Check the scope and the proposed values. A preview reads Jira even if the daily screen used a cache. A second check follows approval. Declining leaves the action available while the list and evidence remain current. A stale date, changed issue, unavailable account, ambiguous membership, or incomplete search stops the action. Review your day again after resolving the cause.

If the send was interrupted, check the issue and the local write log. A recorded attempt can mean the process stopped before sending. Generating another list cannot authorize a repeat against that same revision. Reconcile with the issue owner before making any missing change in Jira.

A row number chooses what is visible on the current page. The saved number belongs to Today or triage. Use `pm saved actions --workstream RT` to see one row per condition with both saved numbers. For a personal decision, identify the list, for example `pm saved actions 18 --from-list today --workstream RT --decision handled`. A reminder, handled status or dismissal survives a title edit. Jira changes still require a current revision. A new due date for overdue work or a recurrence after resolution gets a fresh number. Incomplete evidence cannot close an action. You can review an action from a product or one of its workstreams when the original scope and current membership are verified. A linked commitment remains a separate inbox entry. Handling a suggestion leaves the underlying risk in Jira.

An issue can belong to two workstreams. Reviewing just one keeps the other membership with its last check. **Earlier membership** means the latest review did not cover that workstream. Choose it to check the issue there again. The same suggestion keeps its Today and triage numbers and your personal choice. If the list says **unverified**, refresh that workstream before acting. A complete review can remove a membership while keeping the action elsewhere.

## Prepare the team

| Choose | Result and stopping point | Shortcut |
|---|---|---|
| Prepare for Sprint Planning | Pick Routing. Review distinct candidates by Epic, gaps, dependencies, and seven complete weeks of delivery and this week so far. Keep the dated plan. Wider membership can be unknown in a narrow selection. | `pm ready --workstream RT --plan` |
| Prepare for refinement | Choose Routing. Read failed criteria and advisory findings. Keep the editable worksheet. Blank fields stay unchanged. | `pm refine --facts --workstream RT` |
| Prepare for Daily Scrum | Review recent movement, current work, confirmed impediments, Sprint context, and uncertainties on screen. Use the discussion points, then keep the file. | `pm daily --print --workstream RT` |
| Review a saved daily action | Select from the current profile’s list. Check the issue, payload, and identity before approval. | `pm task action` |

**No Epic** means the visible chain ended without an Epic. **Epic unverified** means the chain could not be established. Check the parent in Jira before grouping that work. Today evaluates the retrieved lint selection. Planning and Refinement evaluate the ready selection. All three use the same blocking criteria and size limit.

To propose an improvement, edit the displayed worksheet in a text editor. Keep its reference and issue headings. Fill in supported fields or remove a suggestion. In **Review a draft, apply edits, or distribute an update**, choose the worksheet, then review the actual Jira changes. Decline to keep editing. Returning from temporary cover or changing your usual working role preserves the file and your edits. Reopen it in the same profile. If a colleague changed the record, compare a fresh draft and transfer only the intended edits. Check Jira and the audit after any interruption. Never replay an uncertain send.

## Keep private context

| Choose | Essential choices and outcome | Shortcut |
|---|---|---|
| Capture a thought | Type the text at the prompt. Keep the saved number. | `pm note` |
| Return to saved work | Choose **Notes and reminders** and the note. Read the original, then optionally add a follow-up. Choose a follow-up later to clear its reminder while keeping the note. | `pm task saved` |
| Investigate a decision | Choose scope, ask the question, and type y to save privately, enter an optional name or press [Enter] to skip. Authorized AI search runs automatically. For words and links only, use `pm task investigate --lexical`. Check citations, currency, authority, and conflicts. | `pm task investigate` |
| Prepare a meeting brief | Select work, name the meeting, choose the period and pick the audience. The name appears in the file and heading. Optionally ask a private question, select several notes by number and save the choices under a private name. Read private material on screen separately from the saved audience file. | `pm task meeting` |

## Choose a period

Choose **Review open Sprints and dates**. Select a Sprint even if only one is listed. The work filter still applies. Jira can leave a Sprint open past its planned end. Choose it explicitly to work with that period, choose **Another period** to return to the period menu, or press **[Q]** to stop. When Sprint dates cannot be verified, use a calendar date or return after checking access.

Today shows the planned end separately from Jira closure. For an overdue open Sprint, confirm the current goal with the team before acting. Multiple records can make a project’s open issue counts ambiguous.

Before choosing a period, check the previous dates and available file links. A meeting, a catch-up and each update audience have separate histories. [B] at the update period returns to the audience and keeps your work selection. An explicit period includes both dates on this computer’s calendar. A due date stays on the date entered. Catch-up uses dated Sprint additions and removals and issue creation dates. Reports and briefs use comments created in the period and documents whose latest edit falls inside it. A later edit can hide an earlier revision. Missing dates, restricted access and collection limits can leave gaps. Check source history before concluding that nothing happened.

Read current status, estimates, roadmap, commitments and unresolved register entries as context at preparation time. A Sprint link on a story does not put its parent Epic in that Sprint. The report distinguishes membership confirmed by the Sprint query from roadmap context. Child totals cover current delivery across the Epic. Explicit reports omit rolling delivery metrics.

Reopening a private Sprint meeting checks its original ID and dates, even after another Sprint opens. A change to those dates requires a new selection. A saved comparison uses the current meeting history. A date selection starts at the saved date. Current issue status and outstanding matters can change between visits.

## Prepare an update

Choose **Prepare an update**. Select work, audience, period, and Markdown alone or Markdown with JSON. Product management JSON can include names and additional source details. A successful default run updates comparison memory for the audience and included workstreams. Explicit periods preserve it. Use Product management, Team, Business analyst, Developer, Service designer, Leadership, or Partner. For a leadership shortcut try `pm task report --workstream RT --audience leadership --period comparison --format markdown`.

Choose a workstream to see only documents tied to that work. For example, `pm report -w RT --facts` can include a page from a shared product space if it has a confirmed link to a Routing Epic. A page can also name that Epic or sit under a page linked to it. A parent Epic shown only for context does not qualify. To include general product documents, choose the whole product or run `pm report --product JUN --facts`. Partner visibility still requires separate permission.

For each workstream, the default update looks for Confluence edits from the last successful comparison for that audience. On a first look, the search starts seven days before today. A shared product or team search starts at the earliest date its workstreams need. A page linked to an Epic counts only within the owning workstream’s period. If a source check is incomplete, the next comparison still starts from the previous successful check.

A workstream review includes its own registers and entries assigned to it by a shared register’s label rules. Entries with missing or ambiguous assignments stay outside that review. A meeting brief follows the same selection. For private questions, a shared space alone cannot identify the workstream. Older local indexes affected by this change need a fresh authorized check before they can supply evidence.

Leave the Markdown and any companion JSON unchanged until the save finishes. If either file changes or disappears during the save, treat the remaining files as private. Prepare a fresh update before sharing.

If a draft fails, check free space and access to both the output directory and the local `drafts` folder. Preserve any file occupying that folder’s name. Inspect retained files privately at the reported location or through **Saved files**. **Incomplete save** and **Save not verified** mean the copy cannot be sent. This includes older reports without a completion record. Check the last successful comparison and prepare a fresh copy after resolving the problem. A retry keeps the previous files. If the save finished just before interruption, check Saved work before repeating it.

For full source tables, use the local shortcut when offered. Check the selected Sprint dates again if Jira has changed. A start date runs through the day you repeat the command. With relative storage, return to the original folder and profile. Keep the same scope, audience, factual mode and period when adding `--sources full` to a direct report command. A fresh default comparison can advance history. Recipients can follow citations or ask the author for the tables.

Stop at the local draft. Later choose **Return to saved work**, **Saved files**, and the desired date, scope, audience, and filename. Review the exact content, completeness, and source permissions. Distribution is separate. Use the registered report directly. A file link or another name for the same file cannot change its eligibility. Check every configured destination and approve only if each is appropriate. Prepare a new Partner update if the draft predates the sharing checks. A failure leaves the draft available. Check the audit and each destination before acting. Complete only missing steps at the destination after a partial delivery.

## Return to saved work

Choose **Return to saved work** or run `pm task saved --workstream RT`. The six groups show outstanding actions, follow-ups, notes and reminders, files, saved questions and meeting choices, and unfinished checks. Personal decisions, draft approval and rerunning a question are separate operations. If one group says **unavailable**, check its storage and permissions. Other readable groups remain available. A zero count means no matches in the selection.

- A product draft can cover just one workstream and still contain product-wide material. Choose the product to find that draft. If an older update says **Earlier workstream scope unverified**, inspect it privately and prepare a fresh update before sharing.
- In **Saved files**, press [F] to narrow by work, type, audience or companion availability. Open a report first. Choose **Open companion JSON** to read the paired data or **Prepare a fresh update** to run the saved choices again when available. A fresh comparison can advance history. Earlier reports and reports with private selections may require a new selection.
- Filter with `pm saved drafts --kind planning --workstream RT`. Open the first match with `pm saved open 1 --kind planning --workstream RT`. A number alone uses the last direct list in this profile. For a specific list, include the displayed `--revision` value and the same filters, especially when using several terminals. If the list changes, list the files and choose again. If a file is unavailable, check its location, permissions and companion before proceeding.
- The usual update name includes the work code, audience and date. For example, the second pair can be `update_rt_leadership_2026-12-24-v2.md` and `update_rt_leadership_2026-12-24-v2.json`. Custom templates still apply. Use `pm saved drafts --companion` and `pm saved open 1 --companion` for local import data.
- Meeting notes must match the selected work and be added or due in the period. Keep the audience file separate from the private preparation shown afterwards. A Partner meeting file contains internal preparation only. Reopen a saved meeting by name with `pm brief --reopen board`. Follow-ups remain open.
- An update and **Review product delivery and risks** share comparison history only for Product management and the same workstreams. A catch-up and a meeting keep independent histories. A partial write may leave a local file. Check the saved list before relying on it.

## Restore access or refresh

Choose **Repair access** for diagnosis, **Restore a sign-in** for a credential, or **Check source freshness** for gaps. A missing credential can be repaired before a selected read continues. A failed or uncertain write requires a fresh decision. **Refresh sources** offers targeted live checks and authorized collection, including unfinished checks. **Review or schedule source checks** shows current jobs before any change. **Configure optional local AI** keeps model selection separate from source approval.

[First session](START.md) · [Refresh and recovery](REFRESH.md) · [Role guides](roles/README.md) · [Command reference](REFERENCE.md)
