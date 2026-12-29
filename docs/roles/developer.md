# Developer

Type `pm` and choose **Review my assignments** for the work list, or **Inspect an issue** when you want to follow one item. Use **Find another task** to see additional choices.

For a blocker assigned to you, Today and triage suggest a personal review of the blocker and expected resolution date. No Jira comment is prepared.

## Understand an assignment

Choose Routing, then **My assignments** in the inspection task. Select a displayed title. You can finish without copying an issue key. If you choose manual entry, correct a typo, an unknown project, or a key outside the selected scope at the same prompt. Press **[Q]** to leave. Read the status, parent, direct component matches, and blocker marker. APP-17 might have no Routing component but belong through its parent. Check membership rules before moving it. Stop at the detail view. The shortcut with a known key is `pm show APP-17 --workstream RT`.

## Account for recent work

Choose **Review my assignments**. [Enter] accepts open work now. Select a Sprint or a calendar date for completed work and recent comments. Check limits and unreadable dates. For example, two returned assignments can be only the retrieved subset. Keep the saved personal view. Shortcuts include `pm me` and `pm me --days 7`.

## Bring an impediment to the team

Choose **Prepare for Daily Scrum** and the team scope. Check movement separately from current blockers. An inaccessible dependency needs confirmation before you infer delay. Keep the saved discussion points. Use `pm daily --print --workstream RT` next time.

[Choose another outcome](../JOURNEYS.md) · [All roles](README.md)
