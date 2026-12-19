# Developer

Open `pm --perspective developer` for one visit. Use `pm setup --perspective developer` to save this view without changing reports.

[Role guides](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Use your own issue key, product, and workstream in place of APP-17, Juniper (JUN), and Routing (RT).

You want the Sprint Goal, what moved since yesterday, whether a story is
ready, and one ticket on screen. The weekly file that names every assignee
is the product manager's. Yours is the work, plus a snapshot of what is
assigned to you.

"Developer" here means someone on the team building the product. To work on pm-tools itself, see [Contributing](../CONTRIBUTING.md).

The assigned list groups issues by direct component matches. A label or inherited match can still belong to your workstream even if it appears under **No direct component match**.

## Daily Scrum

```text
pm daily
```

What moved since yesterday, comments from that window, and work in
progress. This screen still says who moved a ticket. It is the working
view for the Scrum, not the role report.

## Before the team forecasts a story

```text
pm ready --workstream RT
pm show APP-17
```

`pm ready` is the team's working agreement as a pass or fail. `pm show APP-17`
is one ticket: status, assignee, type, due date, and link.

## What shipped

```text
pm release-notes --since 2026-08-01
pm release-notes --version 2.4
pm metrics --sprint
```

`pm metrics --sprint` is the Sprint review: the Sprint Goal, the forecast
at the start, what was delivered, what was added after the start, what was
carried in, and what is still open.

On `pm release-notes`, `--audience leadership` shortens the list to Epics,
and `--audience partner` removes keys and names, for someone outside the
team.

## One team in a shared file

```text
pm daily --workstream RT
pm ready --workstream IN
```

When your team has its own Jira project, use your own settings file. The
steps for a second file are on the [leadership](leadership.md) page:
`pm init --path ~/.pm-tools/app.yaml`, `pm setup --guided --path ~/.pm-tools/app.yaml`, then `--config` before or after the
command, as in `pm daily --config ~/.pm-tools/app.yaml`. Pass it once.

## What to leave alone

Numbered actions and `pm refine --apply` write to Jira as the person whose token is
in the file, after a confirmation. They are the product manager's writes.
`pm today` shows selected workstreams. Use `pm me` for your own tickets. [Check a dependency](../EVERYDAY.md#return-to-an-investigation) against its current sources before calling it a blocker.

## Your report

```yaml
role: developer
```

`pm report` then leads with blockers, dependencies, ADRs, and technical
decisions, plus Epic state and what shipped. It does not name assignees.
It does not forecast the portfolio. It ends with a short table for the open
Sprint: planned points at the start, completed points, points added,
carried-in issues, and unfinished issues. Full delivery history is
`pm metrics`.

```text
pm me
pm me --sprint
```

Check the [inclusive UTC dates](../EVERYDAY.md#check-assignments-and-blockers). A sprint number can also be a different sprint’s Jira ID. Use the full quoted name or `pm me --sprint id:905` after verifying which one you mean.

`pm me` is the open tickets assigned to the signed-in user, as they stand
today. `pm me --sprint` is your work over that Sprint. The design is in
the [plan](../ROLE_REPORTS_PLAN.md).
