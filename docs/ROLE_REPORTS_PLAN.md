# Role reports and a personal snapshot

> **Historical planning record.** Shipped behaviour may differ. See [current commands](../README.md), [accessibility requirements](ACCESSIBILITY.md) and the [roadmap](../ROADMAP.md). This record grants no implementation authority.

Shipped in 0.13.0, then revised in 0.14.0.

0.13.0 gave the analyst, the developer, and the service designer one shared
`work` report with people's names removed. 0.14.0 separates role from
privacy. Those three roles now have their own reports, their own files, and
their own last-run memory. `work` remains the generic internal report you
ask for with `--audience work`. The sections below are the 0.13.0 design.
Where they say those three roles share `work`, the installed behaviour is
the 0.14.0 profiles in `core/report_profiles.py`. Where they describe
`--advanced` as the only way to see every flag, the installed help shows
that syntax on `pm <command> -h`. The journeys in
[JOURNEYS.md](JOURNEYS.md) match the installed commands.

[REPORTING_PLAN.md](REPORTING_PLAN.md) stays as it was: it shipped the three
audiences this builds on.

## The decision

Only the product manager's report names individual people: assignees, comment
authors, the person who edited a page, and the owner of a register entry.
Every other report describes the work and leaves the names out.

Two more reports are about one person, and they ignore role:

- A **snapshot** of that person's open work, as it stands today. It is not
  "what changed since last time."
- A **summary** of that person's work over a sprint or a stretch of days.

An analyst, a developer, and a service designer do not each get their own
report shape. They share one detailed report with the names removed. Leadership
stays the short report. Partner stays the report that is safe to send outside
the team.

## Where a name is kept

Only the `pm` shape names people:

- The sources table has an Assignee column (`core/report_render.py`,
  `sources_appendix`).
- Changed pages can say who edited them (`docs_block`, "by {name}").
- Register entries can show an Owner (`register_block`).
- Comments are `2026-09-22 Dana: the excerpt` (`core/comments.py`,
  `format_line`).
- The material sent to the model includes `Assignee:` (`core/model.py`,
  `_item_line`).

`work`, `leadership`, and `partner` leave those fields off. Partner
redaction still runs after that, for any name the model wrote into the
prose.

`pm today`, `pm daily`, `pm show`, `pm lint`, and `pm ready` keep names.
They are working screens. `pm today` is the open Sprint for the whole
project, plus the decisions in it.

`pm me` is the snapshot and the summary. It ignores role. With no window
it is open issues for the signed-in user (`assignee = currentUser()`).
A window is what finished and what is still open.

A weekly report with no flags starts at the last run for that shape and
then moves that memory. `--since`, `--days`, and `--sprint` leave the
memory where it was (`core/window.py`).

## Shapes

Four shapes.

| Shape | People | What the file contains |
|---|---|---|
| `pm` | Yes | The full weekly report: Epics, child items, pages, registers, comments, and the sources table with assignees. |
| `work` | No | The same full report, with every person field omitted. |
| `leadership` | No | The short file: Epic table, signal, target, headline delivery numbers. Person fields that still slip through are removed. |
| `partner` | No | Labelled Epics and pages only, in plain status words. The existing redaction stays. Person fields are removed before that pass. |

`pm metrics --audience partner` still stops. `work` uses the full metrics
tables, which already speak in counts rather than names. Leadership keeps
the headline table.

## Role

`role` is the setting a person writes once. It chooses the shape for
`pm report`, `pm metrics`, `pm release-notes`, and the first `pm brief`
for a meeting. A later brief for that same meeting keeps the depth it
already saved.

| `role` | Shape |
|---|---|
| `pm` | `pm` |
| `leadership` | `leadership` |
| `partner` | `partner` |
| `analyst` | `work` |
| `developer` | `work` |
| `service-designer` | `work` |

Missing `role` means `pm`. Current installs keep today's behaviour.

```yaml
role: pm
```

Resolution for one run:

1. `--audience`, when passed, wins. Add `work` to the allowed values.
2. Otherwise `role`, when set, maps to a shape.
3. Otherwise `audiences.default`.
4. Otherwise `pm`.

`audiences.default` stays so a file that already sets it keeps working.
On a new install, set `role` and leave `audiences.default` at `pm`. When
`role` is set, it wins over `audiences.default`. The config comment says
that, so the two lines cannot be read as a tie.

`--audience work` lets a product manager preview the nameless file without
changing `role`.

`pm brief` on a new meeting uses this same resolution instead of a hardcoded
`pm`. A saved meeting depth still wins over `role`.

## Names come out everywhere except `pm`

One predicate, `names_people(shape)`, is true only for `pm`. Render and
prompt code ask it. The gathered records can still carry assignee and
author; the file and the model prompt are what change.

When the shape is not `pm`:

- The sources table omits the Assignee column.
- Page lines omit "by {name}". The date and the title stay.
- Register lines omit Owner, including leadership decisions.
- Comment lines are `2026-09-22: the excerpt`, with the author removed.
- `_item_line` does not append `Assignee:`.
- Partner redaction still runs after that, for keys, links, and any name
  that arrived inside model prose.

`pm today`, `pm daily`, `pm show`, `pm lint`, and `pm ready` keep names.
They are working screens, not the role report. A Daily Scrum still says
who moved a ticket.

## Snapshot

`pm me` with no window flags.

This is a point in time. It does not read or write the weekly-report
memory, and it does not remember the previous snapshot. Running it twice
in one day can produce the same file. Role is ignored: a service designer
and a product manager get the same kind of page, about the signed-in
account.

Who it includes:

- The signed-in Jira user (`assignee = currentUser()`), inside the
  configured projects.
- Open issues only. Finished work belongs in the summary.
- Issues that sit outside every workstream still appear, under a heading
  "Outside your workstreams", so a missing Component does not hide your
  own ticket.

What it shows, without calling the model:

- The date, and the line "Snapshot. This is where the work stands, not what changed since last time."
- The open Sprint's name and goal, when any of these issues are in that Sprint.
- Counts: open, in progress, blocked, overdue.
- One block per workstream, then per Epic. Each issue shows key, summary, type, status, Sprint, due date, and days since it was updated. Blocked issues say so.

Printed to the terminal and written to `me_snapshot_{date}.md` under the
output directory.

## Summary

`pm me` with a window: `--sprint`, `--since YYYY-MM-DD`, or `--days N`.
`pm me --summary` uses the usual window from config when you do not want
to type it:

```yaml
me:
  summary: sprint    # or a number of days, such as 14
```

Missing `me.summary` means the open Sprint. `--sprint`, `--since`, and
`--days` override that for one run. The window is a read. It does not move
the weekly-report memory or any personal memory.

The summary covers issues assigned to the same person, in the same
projects:

- Finished in the window.
- Still open, and updated in the window.
- Comments on those issues in the window, author included, because the
  subject is this person and the comment is about their work.
- Still open at the end, even if nothing moved, as a short list of what
  remains.

Grouped by Epic. No model in the first version. The file is
`me_summary_{stamp}.md`, where the stamp is the sprint id or the start
date, plus today's date.

## Asking about someone else

`--who "A. Lee"` selects a person other than the signed-in user, for either
the snapshot or the summary. Lookup uses the existing user search
(`core/sources.py`, `resolve_assignee`).

Only a product manager can pass `--who`. The check is the effective shape:
it must be `pm`, from `role`, from `audiences.default`, or from
`--audience pm` on that run. Anyone else gets a one-line refusal and the
report does not run. Their own `pm me` still works.

A product manager's own `pm me`, with no `--who`, is the signed-in account,
not the whole team. The team, with names, remains `pm report`.

## Files to touch

- `core/audience.py`: shapes include `work`. `resolve_shape(cfg, args)`
  implements the order above. `names_people(shape)`. Role names and the
  map live here.
- `core/config.py`: `role` is one of the six names when present. `work` is
  a legal `audiences.default`. `me.summary` is `sprint` or a positive
  integer.
- `config.yaml`: comments and the `role` and `me` examples. No
  `config_version` bump. Both keys are optional, and missing means today's
  behaviour plus "summary uses the open Sprint" once `pm me` exists.
- `core/report_render.py`, `core/model.py`, `core/comments.py`: the name
  omissions. `format_line` gains an author switch rather than a second
  formatter.
- `commands/report.py`, `commands/brief.py`, `commands/release_notes.py`,
  `commands/metrics.py`: ask `resolve_shape`. Brief's first meeting uses
  it. Metrics accepts `work` and refuses `partner` as it does now.
- `commands/me.py`: snapshot and summary. New.
- `pm.py`: `pm me`, `--who`, `--summary`, and the window flags already used
  by `pm report`. `--audience` choices gain `work` on report, brief,
  metrics, release notes, and `pm me` (so a product manager can pass
  `--audience pm --who` from a non-pm default).
- `docs/JOURNEYS.md` and the README line that points at it: follow this
  plan once it is agreed. The config comment for `audiences.default`
  mentions `role`.

## Steps

1. **Names.** `names_people` and the omissions in the render, the comment
   line, and the model material. Leadership and partner tests cover a
   decision owner, a comment author, and an assignee line.
2. **Shape `work`.** The pm render with names off, its own output file, and
   `--audience work`. A test that the sources table has no Assignee column
   and the Epic sections remain.
3. **`role`.** The map, the resolution order, config validation, and the
   brief's first meeting. A test that `role: service-designer` produces
   `work` even when `audiences.default` is `pm`, and that `--audience
   leadership` still wins for that run.
4. **Snapshot.** `pm me` against a fake Jira: open issues for the current
   user, an issue with no Component, nothing written to report state.
5. **Summary.** `pm me --sprint` and `pm me --days 14`. Finished versus
   still open. Report state unchanged.
6. **`--who`.** A pm role resolves a name. A `work` role is refused. The
   signed-in user's snapshot still runs.

## Tests already implied

- Partner redaction still removes a name that the model wrote, after the
  author strip.
- `pm metrics --audience work` returns the full tables. `partner` still
  exits.
- A snapshot does not call the model.
- Two shapes in one suite do not share report-state files (`work` uses the
  same `output_name` rule as `leadership`).

## Help

`pm -h` today is every command, and `pm report -h` is every flag on that
command. An everyday user has to pick a typical command out of that list.
Role pages now carry the examples ([docs/roles](roles/README.md)). The
command line should match them: a short help, and a full help behind one
flag.

### Regular help

`pm`, `pm help`, and `pm -h` show the same page. No arguments today exits
with an error because a subcommand is required. After this change, no
arguments prints regular help and exits 0.

The page is the commands from [docs/START.md](START.md), each with the
example already on the product-manager role page:

```text
pm today
pm do 2
pm note "customer wants an SSO audit export"
pm daily
pm report --sprint
pm brief --for "Leadership"
pm doctor
```

`pm setup` leads the list, with `pm setup` as the example. One line at the
bottom points at `pm help --advanced` and at
[docs/roles](roles/README.md). This page does not list flags.

### Advanced help

`pm help --advanced` lists every command, grouped the way the README groups
them: everyday, backlog, reporting, setup. Each command has one example.
Flags stay off this page. The last line of each command is
`pm <command> -h` for the common flags and `pm <command> -h --advanced`
for the rest.

`pm mcp` stays on the advanced page only. It is off until
`--yes-i-understand`.

### Help for one command

`pm report -h` is what the command does, two examples, and the flags people
actually type: `--sprint`, `--since`, `--audience`, `--publish`,
`--workstream`, `--product`, `--config`. A last line offers
`pm report -h --advanced`.

`pm report -h --advanced` is the full flag list argparse prints today.

The same split applies to every command. Common flags are a short curated
set stored next to the examples. The advanced list is the parser's own
arguments, so a new flag shows up there without a second edit.

### Where the words live

Role pages stay hand-written. A leader's two config files, a partner label,
and an analyst's worksheet do not belong on `pm -h`.

Everyday examples live in one table, `core/helptext.py`: command, one-line
description, regular example, advanced example, and the common flag names.
`pm help` and `pm <command> -h` read it. The product-manager role page uses
the same example strings, and a test fails if `pm today` or
`pm report --sprint` disappears from either side.

`build_parser` turns default help off and handles `-h` itself, so argparse
does not print the long page before the short one can.

`--config` today belongs to each command (`pm report --config FILE`).
People who keep one file per team type the file first. Accept both
`pm report --config FILE` and `pm --config FILE report`, with the same
file winning if it is passed once. The role pages show the order that
already works. The second order is part of this help step.

### Tests

- `pm help` contains `pm today` and `pm report --sprint`, and does not
  contain `pm mcp` or `--fail-on`.
- `pm` with no arguments prints that same page and exits 0.
- `pm help --advanced` contains `pm coverage` and `pm mcp`.
- `pm report -h` contains `--sprint` and does not contain `--json`.
- `pm report -h --advanced` contains `--json`.
- `pm report --config FILE` and `pm --config FILE report` open the same file.

### Step

7. **Help.** The table, the short page, the advanced page, and the
   per-command split. Role pages are already written and stay the long
   form. This step does not change report output.

## Not in this plan

- A different prose prompt per role. Analyst, developer, and service
  designer read one nameless detailed report.
- A snapshot that compares itself with the previous snapshot.
- Changing `pm today` into "assigned to me".
- Letting a non-pm role list a colleague's work.
- Any edit to `docs/REPORTING_PLAN.md` or `docs/USABILITY_PLAN.md`.
