# Product manager

Open `pm --perspective pm` for one visit. Use `pm setup --perspective pm` to save this view without changing reports.

[Role guides](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Use your own issue key, product, and workstream in place of APP-17, Juniper (JUN), and Routing (RT).

You run pm-tools for the team. The morning screen, the backlog checks, and
the files other people read all start here. With no `role` set, this is the
report you get.

If you use estimates, [check the Jira story point field](../START.md#check-story-points) before relying on readiness or totals.

## A typical morning

```text
pm today
```

Only act on a number from the latest successful screen. If the number is 17, use `pm do 17` and review the preview. Numbers can skip. Current risks, dependencies, and personal reminders are separate. [Find and complete a dated follow-up](../EVERYDAY.md#current-matters) without filing a ticket.

Filtered catch-ups keep independent histories. [Save private meeting preparation](../EVERYDAY.md#private-meeting-preparation) for later and review `pm report --facts` before sharing.

What changed since you last looked:

```text
pm changes
pm changes --since 2026-11-01
```

Check the [current limits](../EVERYDAY.md) before relying on a catch-up.
`pm changes` lists open decisions visible in the period, issues added to or removed from the
sprint, new Epics and backlog demand, and new or status-changed risks,
decision notes, and ADRs. It does not ask the model to write a summary.
The first run covers `comments.report_days`. A date or a Sprint is a read
and does not move the memory of the last catch-up. That memory stays on
this machine.

Catch a thought without leaving what you were doing:

```text
pm note "customer wants an SSO audit export"
pm inbox
```

`pm inbox` is where that note waits until you turn it into a ticket or drop
it.

## Daily Scrum

```text
pm daily
```

What moved since yesterday, comments from that window, and who has what now.

## Before planning

```text
pm assess
pm lint --workstream RT
pm ready --workstream RT
pm refine --workstream RT
```

`pm assess` reads every open issue in the project, including issues no
workstream claims, and writes a Markdown assessment. `pm lint` lists
missing estimates, parents, and dates. `pm ready` is a pass or fail against
the team's rules. `pm refine` writes a worksheet of draft titles,
acceptance criteria, and estimates. Edit the file, then:

For drafting with `pm refine`, use [approved local chat](../../INSTALL.md#local-model). The assessment, lint, and basic readiness checks work without it.

```text
pm refine --apply --workstream RT
```

That shows the change and asks before it writes.

## The weekly file, with names

```text
pm report
pm report --sprint
```

`pm report` covers the time since the last product-management report, then
remembers this run. `pm report --sprint` is the open Sprint and does not
move that memory. This file names assignees, comment authors, and who
edited a page. It is the one report that does. It ends with a short
delivery pulse: issues and story points completed per week, median cycle
time, open work, and the landing projection. Full tables are `pm metrics`.

One product or one team:

```text
pm report --product JUN
pm report --workstream RT --sprint
```

## Files for other rooms

```text
pm report --sprint --audience leadership
pm brief --for "Leadership" --audience leadership
pm report --audience partner
pm release-notes --audience partner --since 2026-08-01
```

`--audience` is for this run only. Your next plain `pm report` is still the
product-management file.

Before a meeting that is not one of those three shapes:

```text
pm brief --for "Monthly portfolio review"
```

After it:

```text
pm brief --for "Monthly portfolio review" --debrief notes.md
```

Send a file you have read:

[Check the destination and delivery result](../EVERYDAY.md#check-delivery). Legacy Teams connectors are retired. If delivery is uncertain, check the destination before attempting anything else.

```text
pm publish ~/.pm-tools/out/weekly_report_leadership_2026-09-28.md
```

## One ticket

```text
pm show APP-17
```

## Your own work

```text
pm me
pm me --who "A. Lee"
pm me --sprint
```

`pm me` is the open work assigned to the signed-in account, as it stands
today. It does not compare with a previous date, and it does not move the
weekly report memory. `pm me --who "A. Lee"` is the same page for someone
else. That flag is only available when the report shape is `pm`.
`pm me --sprint` is the work finished and still open in the open Sprint.

Other roles: [leadership](leadership.md), [partner](partner.md),
[analyst](analyst.md), [developer](developer.md),
[service designer](service-designer.md).
