# Choose an outcome

Start with `pm`. It shows what this profile can establish without making a new request. Open `pm task` in a private terminal. Pick one outcome and return to the shell. Examples use fictional Juniper (JUN), Routing (RT), and Jira project APP.

## Keep your place

- Choose by number, name, or task identifier. **Find another task** opens the remaining choices. Use **m** for more or `/word` to filter a long list. Numbers are local to the displayed page.
- Enter takes the displayed default. At a menu without a default it leaves. At approval it declines. Use **q** in selectors or Ctrl+C to stop. Unsaved answers are discarded. Approved changes and completed saves remain.
- Use the same profile and original folder on return. **Return to saved work** finds notes, reminders, investigations, meetings, drafts, and pending checks. A saved copy shows what was prepared. Reopening a saved question or meeting rechecks eligible evidence.
- Before storing work, check private and shared locations. The inbox can be deliberately shared. Use a private profile and local storage for sensitive work. Never put a credential, private note, or sensitive question in a shell command.

## Choose your working role

**Working role** changes what appears first. **Scope** selects the work. **Audience** determines what may appear in a draft. Leadership and Partner are audiences. A Scrum Master uses an existing audience. Changing roles cannot grant access, impersonate a colleague, or approve a write.

Open **Try, change, or schedule a working role** in `pm task` or use `pm role`. Choose Product Manager by number or name and select **Make this my usual role**. Review the file before saving. **Just this once** opens the chosen overview. For one task try `pm task --perspective analyst`. Neither changes your saved settings.

For cover, choose Scrum Master and **Temporarily cover this role**. Enter accepts today and no end date. Enter dates as YYYY-MM-DD. The dates include both local calendar days. The role starts automatically and expires after the end date. An explicit perspective wins, then active cover, then your usual role, then General. A future assignment leaves your usual role in effect until the start.

| Shortcut | Effect after approval |
|---|---|
| `pm role scrum master` | Choose once, temporary, or usual |
| `pm role scrum master --starts 2027-01-04 --ends 2027-01-15` | Cover both dates and resume your usual role on 2027-01-16 |
| `pm role scrum master --ends 2027-01-15` | Start today and cover through 2027-01-15 |
| `pm role analyst --starts 2027-01-04` | Start on that day with no end date |
| `pm role back` | Cancel an active or future assignment |

Use current or future dates when trying these examples. Only one assignment is saved per profile. End existing cover explicitly before replacing it. While acting, open **Prepare an update**, choose Routing, the period, **Leadership**, and the output. The acting reminder stays in your terminal. The report follows leadership disclosure rules and leaves your usual audience alone.

## Find the work

| Choose in `pm task` | Decisions and outcome | Direct route |
|---|---|---|
| Connect a project | Verify the approved URL and account, then approve the settings. Stop here or return to add a grouping and preview matches. | `pm setup --guided` |
| Assess a project | Select the project. Check unclaimed work, overlaps, missing fields, and coverage in the detailed file. | `pm assess` |
| Check project coverage | Review open issues outside groups and components. Exit 1 flags unclaimed work or incomplete retrieval. | `pm coverage` |
| Review my day | Select scope. A new list replaces daily numbers and separates outstanding work from changes. | `pm today` |
| Catch up on changes | Select scope and period. Successful default comparisons advance that scope’s history. An explicit date or Sprint leaves it intact. | `pm changes --workstream RT` |
| Triage issues | Choose the proposal by issue and action. Inspect the preview and decline or approve it. A fresh queue replaces earlier triage numbers. | `pm triage --workstream RT` |
| Inspect an issue | Choose scope and **My assignments**, then select the issue. Check its parent, direct component matches, dates, and blocker markers. | `pm task issue --workstream RT` |
| Review my assignments | Choose open now, a date, or a Sprint. Check limits before assuming all work is visible. | `pm me` |
| Find outstanding risks | Search eligible indexed evidence, including in project-only use. Verify leads against the register. | `pm task risks` |
| Review product delivery and risks | Choose the product. Read the factual product management draft and verify outstanding risks with owners. | `pm task overview --product JUN` |

## Prepare the team

| Choose | Result and stopping point | Shortcut |
|---|---|---|
| Prepare for Sprint Planning | Pick Routing. Review distinct candidates by Epic, gaps, dependencies, and eight weeks of delivery history. Keep the dated plan. Wider membership can be unknown in a narrow selection. | `pm ready --workstream RT --plan` |
| Prepare for refinement | Choose Routing. Read failed criteria and advisory findings. Keep the editable worksheet. Blank fields stay unchanged. | `pm refine --facts --workstream RT` |
| Prepare for Daily Scrum | Review recent movement, current work, confirmed impediments, Sprint context, and uncertainties on screen. Use the discussion points, then keep the file. | `pm daily --print --workstream RT` |
| Review a saved daily action | Select from the current profile’s list. Check the issue, payload, and identity before approval. | `pm task action` |

To propose an improvement, edit the displayed worksheet in a text editor. Keep its reference and issue headings. Fill in supported fields or remove a suggestion. In **Review a draft**, choose the worksheet, then review the actual Jira changes. Decline to keep editing. If a colleague changed the record, compare a fresh draft and transfer only the intended edits. Check Jira and the audit after any interruption. Never replay an uncertain send.

## Keep private context

| Choose | Essential choices and outcome | Shortcut |
|---|---|---|
| Capture a thought | Type the text at the prompt. Keep the saved number. | `pm note` |
| Return to saved work | Choose **All notes and reminders** and the note. Read the original, then optionally add a follow-up. Choose a follow-up later to clear its reminder while keeping the note. | `pm task saved` |
| Investigate a decision | Choose scope, ask the question, and optionally give it a short private name. Check citations, currency, authority, and conflicts. | `pm task investigate` |
| Prepare a private meeting brief | Select scope, period, and audience. Give the meeting a name. Optionally include a question and a note, then bookmark it. Read private material on screen separately from the saved audience file. | `pm task meeting` |

## Prepare an update

Choose **Prepare an update**. Select the scope, period, audience, and Markdown alone or Markdown with JSON. A successful default run updates comparison memory for the audience and included workstreams. Explicit periods preserve it. Use Product management, Team, Business analyst, Developer, Service designer, Leadership, or Partner. For a leadership shortcut try `pm task report --workstream RT --audience leadership --period comparison --format markdown`.

Stop at the local draft. Later choose **Return to saved work**, **Drafts**, and the desired date, scope, audience, and filename. Review the exact content, completeness, and source permissions. Distribution is separate. Check every configured destination and approve only if each is appropriate. A failure leaves the draft available. Check the audit and each destination before acting. Complete only missing steps at the destination after a partial delivery.

## Restore access or refresh

Choose **Repair access** for diagnosis, **Restore a sign-in** for a credential, or **Check source freshness** for gaps. A missing credential can be repaired before a selected read continues. A failed or uncertain write requires a fresh decision. **Refresh sources** offers targeted live checks and authorized collection, including unfinished checks. **Review or schedule source checks** shows current jobs before any change. **Configure optional local AI** keeps model selection separate from source approval.

[First session](START.md) · [Refresh and recovery](REFRESH.md) · [Role guides](roles/README.md) · [Command reference](REFERENCE.md)
