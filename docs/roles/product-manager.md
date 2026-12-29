# Product Manager

To decide what needs attention before planning, type `pm` and choose **Review today’s priorities and follow-ups** or **Prepare for Sprint Planning**. Use **Find another task** for anything outside the first list. Each result returns you to the shell.

Check **Status today** before acting. For your own blocked work, review the expected resolution date privately. In Changes, check current risks before the sprint entries. A partial file leaves the comparison date intact.

## Prepare for Sprint Planning

Choose **Prepare for Sprint Planning**, then **Routing**. Read the candidates by Epic. A subtask can have a Story as its immediate parent. Review any unverified ancestry before relying on the grouping. A shared story counts once across the selection. An item can meet the team’s rules and still have an unresolved dependency. For example, APP-17 lacks an estimate and waits on an interface decision. Discuss that decision before making a commitment.

Check the average for seven full weeks separately from the current week. Reopen earlier plans from **Saved files**. Blocked work contributes no ready points, even when it meets the other criteria. A rate in items per week cannot tell you how many points fit. Check missing estimates, retrieval limits, and unverified membership. Use all configured workstreams when authorized to check wider overlap and unclaimed work. Stop with the saved plan. The direct equivalent is `pm ready --workstream RT --plan`.

## Understand a gap

Choose **Inspect an issue** and select an assignment or enter APP-17. Check its parent, status, and blocker marker. If the problem concerns ownership across the project, choose **Assess a Jira space**. The detailed assessment identifies gaps and coverage. Either result stands alone. Shortcuts are `pm show APP-17 --workstream RT` and `pm assess`.

## Start the day or catch up

Choose **Capture a commitment or follow-up** to capture a follow-up immediately. **Review today’s priorities and follow-ups** shows existing commitments alongside action numbers. Today and triage keep separate numbers. Saved work shows both on one row for the same condition. Choose **Review a saved daily action** to preview one. **Catch up on changes** compares the selected scope to its own earlier review. A continuing blocker can appear without a new transition. Use `pm today` or `pm changes --workstream RT`.

## Explain a risk to leadership

Choose **Prepare an update**, Routing, Leadership, the period, and Markdown. Review delivery risks, dates, decision requests, and omissions. An unavailable register leaves approval unresolved. Return to the draft through **Return to saved work**. Check the actual recipients and destinations before approving distribution. Check the dates first. A direct draft for the Sprint still open in Jira is `pm report --sprint --workstream RT --facts --audience leadership`.

[Choose another outcome](../JOURNEYS.md) · [All roles](README.md)
