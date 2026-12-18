# Partner

The author can open `pm` first. Check that the announced audience is **partner** before using the draft. Working perspective never grants distribution approval.

[Role guides](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Recipients can read the reviewed report without installing pm-tools. The instructions below are for the person preparing it.

A partner reads a page you are willing to forward. The page names the work
they are allowed to see, in plain status words. It leaves out ticket keys,
links, and people's names unless the settings say otherwise.

Keep the brief and private terminal output with you. Start with `pm report --facts --audience partner`. Verify the filtered report or release notes, recipient permissions, and destination before sending anything.

## Mark what they may see

An Epic they should see carries the label `partner-visible`, or the
workstream is marked partner-visible. A page they should see carries the
same label. Anything labelled `internal` stays out of the release notes.
Those names live under `audiences.partner` in the settings file.

## Write the page

```text
pm report --audience partner
pm release-notes --audience partner --since 2026-08-01
```

Each audience has its own file and its own memory. A partner report does
not move the window of your product-management report.

Send it after you have read it:

[Check the destination and delivery result](../EVERYDAY.md#check-delivery). Legacy Teams connectors are retired. If delivery is uncertain, check the destination before attempting anything else.

```text
pm publish ~/.pm-tools/out/weekly_report_partner_2026-09-28.md
```

## Prepare the meeting

```text
pm brief --for "Partner review" --audience partner
```

The file says it is internal. It is the list you walk in with. It is not
the page you forward.

`pm metrics` has no partner view. The command stops if you ask for one.

## One team

```text
pm report --workstream RT --audience partner
```

When preparing a report for a partner who shares only some products, use
`--product` or `--workstream`, the same way [leadership](leadership.md)
does. For teams with separate credentials, use separate settings and storage.
That pattern is written out on the leadership page.

## The setting

```yaml
role: partner
```

`pm report` is then the partner page. Comment authors and decision owners
are filtered. Check the result for names and sensitive wording that may remain. The design is in the [plan](../ROLE_REPORTS_PLAN.md).
