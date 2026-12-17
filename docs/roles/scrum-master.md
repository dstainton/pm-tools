# Scrum Master

[All roles](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Start with a workstream such as Routing in the Juniper product. These tasks use Jira and work without AI.
There is no dedicated Scrum Master configuration or report. Leave your existing role in place.

If you use estimates, [check the Jira story point field](../START.md#check-story-points) before relying on readiness or totals.

## Before Daily Scrum

Choose **Prepare for Daily Scrum** from Today or run `pm daily`.
Use recent movement, comments, and work in progress to ask what changed and where the team needs help.
Check the time window. If the team last met three days ago, use `pm daily --days 3`.

Look at `pm today` for impediments and ageing work. Open the original issue to confirm a blocker.
A quiet issue alone tells you little about someone’s progress.

## Before Sprint Planning

Run `pm ready --plan`. Review the stories grouped by Epic and why individual items fail readiness.
Use the recent throughput as context for the team’s forecast. Check missing estimates and dependencies
with the team before agreeing to a commitment.

## After an interruption

Run `pm changes` to see delivery changes since your previous successful catch-up.
Choose **Capture a commitment** in Today for a follow-up and **Resume saved work or follow-ups** to revisit it.
Check [where notes are stored](../REFERENCE.md#where-your-files-are) before including private information.

If a workstream looks unexpectedly empty, run `pm doctor --guided` and choose **Check live access**.
Review membership and [coverage limits](../EVERYDAY.md) before interpreting the report.
