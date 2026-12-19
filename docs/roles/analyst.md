# Business analyst

Open `pm --perspective analyst` for one visit. Use `pm setup --perspective analyst` to save this view without changing reports.

[Role guides](README.md) · [Set up a workstream](../../README.md#get-your-daily-view)

Use your own issue key, product, and workstream in place of APP-17, Juniper (JUN), and Routing (RT).

You get stories ready for planning: a missing title, acceptance criteria,
or estimate, and a draft you can edit before anything is written to Jira.
Keep personal notes private unless sharing is explicitly authorized. You
do not need a report that names who on the team holds each ticket.

[Resume an investigation](../EVERYDAY.md#return-to-an-investigation) before refinement. Compare the acceptance criteria with cited decisions. Record missing evidence as a question. Keep any [dated follow-up](../EVERYDAY.md#current-matters) private unless sharing is authorized.

If you use estimates, [check the Jira story point field](../START.md#check-story-points) before relying on readiness or totals.

## The refinement session

For drafting with `pm refine`, use [approved local chat](../../INSTALL.md#local-model). The assessment, lint, and basic readiness checks work without it.

```text
pm lint --workstream RT
pm ready --workstream RT
pm refine --workstream RT
```

`pm lint` lists the gaps. The result follows fixed rules. `pm ready` is a
pass or fail against the team's working agreement. `pm ready --plan` groups
what is ready and what still needs refinement by Epic, with the reason, and
sets the ready points beside recent throughput. That throughput is context,
not a Sprint commitment. `pm ready --deep` also asks the model and lists
what it flags as suggestions beside the verdict. A suggestion never makes
an item fail; read it before you act on it.

`pm refine` writes a worksheet. Delete a field to leave it unchanged.
Apply what you kept:

```text
pm refine --apply --workstream RT
```

The command shows the write and asks first. It uses the Jira token of
whoever runs it.

Titles and criteria, as a suggestion. `pm review` is deprecated and will be
removed:

```text
pm review --workstream RT
```

## One ticket while you write

```text
pm show APP-17
```

## A request that is not a ticket yet

```text
pm note "the export should include the audit id"
pm inbox
```

`pm inbox create 1` turns note 1 into a ticket after you confirm.

## The same decisions as the product manager

Only with approval for everything in the folder, set `state.shared_path` in both settings files to a synced folder. Snooze
decisions, the inbox, and `pm brief`'s memory of each meeting are shared. The morning list, the cache, and the
write log stay on each machine.

```yaml
state:
  shared_path: "~/OneDrive/pm-tools-shared"
```

## Tickets no team owns

```text
pm coverage
```

Open tickets no workstream claims, tickets two workstreams both claim, and
Components nobody uses.

## Your report

```yaml
role: analyst
```

`pm report --sprint` is then the analyst report: decisions that affect
requirements, changed requirement pages, dependencies, and Epic context.
People's names stay off the page. Delivery metrics stay on `pm metrics`.

```text
pm me
pm me --sprint
```

Check the [inclusive UTC dates](../EVERYDAY.md#check-assignments-and-blockers). A sprint number can also be a different sprint’s Jira ID. Use the full quoted name or `pm me --sprint id:905` after verifying which one you mean.

`pm me` is your own open work as a snapshot. `pm me --sprint` is that work
over the open Sprint. A report about a colleague is the product manager's
command. The design is in the [plan](../ROLE_REPORTS_PLAN.md).
