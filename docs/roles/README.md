# Choose a workflow

The task menu is in the [unpublished review build](../../INSTALL.md#try-the-task-menu). For published 0.18.0, start with `pm help`.

Type `pm` to see tasks for your role. Choose **Find another task** for anything off the first page. For a saved overview without live checks use `pm overview`. General works without a saved role. Choose **Change my working role** for a one-time view, a usual role, or temporary cover. Confirm a change before it takes effect. [Working roles and dates](../JOURNEYS.md#choose-your-working-role) explains `pm role back`. Use the original profile and folder on return.

[Guide index](../README.md) · [Connect Jira and add a workstream](../../README.md#set-it-up)

Connect a project for assessment. Add a workstream when you want planning or reporting. For the examples, Juniper is product **JUN**,
Routing is workstream **RT**, and **APP-17** is an issue. Use your own names and numbers.

The overview keeps urgent recovery visible. It can withhold the usual live command while a source is restricted or waiting. Check coverage with `pm knowledge status`. Open `pm help roles` for switching and return commands. Reopen `pm` in the original folder and choose **Return to saved work**.

[Read Today and Changes](../EVERYDAY.md#read-today-and-changes) to distinguish a personal review from a Jira proposal and a saved report from a new comparison date.

## Product and delivery

- [Product manager](product-manager.md) · Check priorities, dependencies, commitments, and decisions. Prepare an update.
- [Business analyst](analyst.md) · Find refinement gaps, compare requirements with decisions, and check readiness.
- [Scrum Master](scrum-master.md) · Prepare for Daily Scrum and planning, check impediments, and catch up.

## Other people using pm-tools

- [Developer](developer.md) · Find assigned work and inspect a story before a discussion.
- [Service designer](service-designer.md) · Trace design decisions to evidence and prepare a workshop.

## People receiving a report

- [Leadership](leadership.md) · Review delivery outlook, risks, and decisions requiring attention.
- [Partners](partner.md) · Read a narrower update covering work approved for that audience.

Recipients need only the reviewed file. The person preparing it checks coverage, content, and permission to share.
Use `pm report --facts` for factual output. For the usual report audience, choose **Manage settings and connections** and **Choose the usual audience for updates**. A one-time `--audience` overrides that choice.
The Scrum Master workflow uses existing commands. No separate role setting is required.
