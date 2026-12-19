# Service designer

Open `pm --perspective service-designer` for one visit. Use `pm setup --perspective service-designer` to save this view without changing reports.

[Role guides](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Use your own issue key, product, and workstream in place of APP-17, Juniper (JUN), and Routing (RT).

You follow the service end to end: what a person experiences, what staff
do, and which systems sit behind that. Journey maps, research, and
blueprints live in Confluence beside the backlog. You need the pages, the
decisions, and the Epics. You do not need a report that names who holds
each ticket.

Use [the Juniper walkthrough](../INVESTIGATE.md) to compare authorized research with APP-17 and the decision register. [Check the source](../EVERYDAY.md#return-to-an-investigation) of a design decision before a workshop. Keep [private preparation](../EVERYDAY.md#private-meeting-preparation) separate from shared findings. Record unresolved questions as dated follow-ups.

## What changed in the service

```text
pm report --sprint
pm report --workstream RT --sprint
```

With `role: service-designer`, changed research, journey, blueprint, and
service pages come first, then decisions and risks that affect the
experience, then Epic movement. The header names the service designer
role. Assignees, page editors, and comment authors stay off the page.
`--sprint` is the open Sprint and does not move the memory of the last
report. Delivery metrics are not appended.

## A design review

```text
pm brief --for "Design review"
```

What changed since you last prepared that meeting, including changed
service documentation. After the review:

```text
pm brief --for "Design review" --debrief notes.md
```

## One story that touches a step

```text
pm show APP-17
```

## What just shipped

```text
pm release-notes --since 2026-09-15
```

## Your own settings file

If the service crosses a team that already has a file, `--workstream` is
enough. If you keep research in a different Confluence space, use a
settings file of your own. Creating a second file is written out on the
[leadership](leadership.md) page.

```text
pm report --config ~/.pm-tools/service.yaml --sprint
```

## Your report

```yaml
role: service-designer
```

That selects the service-designer report. It is not the analyst report
and it is not the developer report. `--audience work` is the older generic
internal report, for one run.

```text
pm me
```

`pm me` is your own open work as a snapshot, and it ignores role.
