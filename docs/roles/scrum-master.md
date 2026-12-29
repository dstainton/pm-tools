# Scrum Master

Type `pm` and choose the meeting you are preparing for. Use **Find another task** for the remaining choices.

In Changes, count sprint movements separately from distinct issues. The same issue can move twice. In Today, aging measures time since the last update. Check the history before reporting how long an item has been blocked.

## Before Daily Scrum

Choose **Prepare for Daily Scrum** and Routing. Check the planned end against Jira’s open state before treating a goal as current. Review the available goal, recent movement, current work, and explicit blocker markers. For example, APP-17 moved to review while a certificate check remains blocked. Ask who can resolve it. No visible transition may mean missing observations. Confirm uncertain status with the team. Stop with the screen and dated file. The shortcut is `pm daily --print --workstream RT`.

## Before Sprint Planning

Choose **Prepare for Sprint Planning**. Select the teams involved or all configured workstreams. Discuss each Epic, unmet conditions, missing estimates, dependencies, and shared issues. Historical items per week describe previous delivery. The team chooses its own load. Keep the plan for the session. For Routing use `pm ready --workstream RT --plan`.

## After an interruption

Choose **Catch up on changes** and the period. A completed default review updates that scope’s comparison. For a read without moving it, choose a date or Sprint. **Review today’s priorities and follow-ups** separately shows obligations that may have stayed open throughout. If you were covering a colleague, use `pm role back` to return early. The selected report audience stays in place.

[Choose another outcome](../JOURNEYS.md) · [All roles](README.md)
