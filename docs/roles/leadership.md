# Leadership

The author can open `pm` first. Check that the announced audience is **leadership** before using the draft. Working perspective never grants distribution approval.

[Role guides](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Recipients can read the reviewed report without installing pm-tools. The instructions below are for the person preparing it.

You read the short report: one line per Epic, what is at risk, and whether
the open work has a landing date. You do not need the refinement worksheet
or the names of individual people.

Put `role: leadership` in the settings file and the short report is the
default. `--audience` still wins for one run. The leadership file leaves
out assignees, comment authors, and decision owners.

Start with `pm report --facts --audience leadership`. Check [coverage, commitments, and reviewed evidence](../EVERYDAY.md#director-update). A restricted or omitted source can leave a gap. Check recipients before distributing the file. Keep private meeting preparation separate.

## One team in the file

When several teams share a Jira project and one settings file, name the
team:

```text
pm report --workstream RT --audience leadership --sprint
pm metrics --workstream RT --audience leadership
pm release-notes --workstream RT --audience leadership --since 2026-08-01
```

`--product JUN` is the same idea for a whole product. `--sprint` uses the
open Sprint and does not move the memory of the last leadership report.

Before the meeting:

```text
pm brief --for "Leadership" --audience leadership
```

The first run has no "since last time". The next one remembers this meeting.

## Several teams, one config each

Use a separate settings file when the teams do not share a Jira project, a
Confluence space, or a token. Choose products, workstreams, and an output folder for each team to avoid overwriting reports.

Create one file per team. Separate config files still share default local state and output locations. Keep private data and accounts isolated. Use [guided setup](../../INSTALL.md#fill-in-the-config) for each team.

```text
pm init --path ~/.pm-tools/app.yaml
pm setup --guided --path ~/.pm-tools/app.yaml
pm init --path ~/.pm-tools/des.yaml
pm setup --guided --path ~/.pm-tools/des.yaml
```

Use an approved credential for each team. To keep a token outside the file, reference its environment variable under `jira`.

```yaml
api_token: "${ENV:JIRA_TOKEN}"
```

Give each file its own output folder:

```yaml
output:
  directory: "~/.pm-tools/out/app"
```

The settings flag can go before or after the command name. Pass it once.
On Windows PowerShell, with `role: leadership` in each file:

```powershell
pm doctor --config $HOME\.pm-tools\app.yaml
pm --config $HOME\.pm-tools\app.yaml report --sprint
pm report --config $HOME\.pm-tools\des.yaml --sprint
```

On macOS or Linux, `~/.pm-tools/app.yaml` is the same path. `PM_CONFIG`
points a whole terminal session at one file:

```powershell
$env:PM_CONFIG = "$HOME\.pm-tools\app.yaml"
pm report --sprint
```

Check each file on its own. `pm doctor` tells you what is wrong in the file
it opened.

```text
pm doctor --config ~/.pm-tools/app.yaml
pm doctor --config ~/.pm-tools/des.yaml
```

## What you can skip

`pm lint`, `pm refine`, and numbered actions are the product manager's tools. The
leadership file is `pm report`, `pm metrics`, `pm release-notes`, and
`pm brief`.

## The setting

```yaml
role: leadership
```

With that line, `pm report --sprint` is the short Epic report. Decision
owners and comment authors stay off the page. The design is in the
[plan](../ROLE_REPORTS_PLAN.md).
