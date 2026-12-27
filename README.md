<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/branding/pm-tools-logo-light.webp">
  <img src="docs/branding/pm-tools-logo.webp" width="380" alt="pm-tools">
</picture>

# Start with pm

pm-tools helps delivery teams turn Jira work, project documents and personal reminders into plans and updates. It runs in a terminal, the window where you type commands. You can use it to prepare a meeting, check what changed or find the evidence behind a decision.

**Before Sprint Planning**, for example, you want to know which stories need attention. With a project and workstream connected, type `pm`. If planning is missing, choose **Find another task** and type `/planning`. Choose **Prepare for Sprint Planning** and select your team. You get a plan grouped by Epic. One story might lack an estimate. Another might belong to two teams. Check missing information and discuss the risks before committing.

**Reading a report?** You need only the reviewed file. Check its dates, scope and missing sources. If a register was unavailable, ask the author to confirm outstanding decisions. [Leadership guide](docs/roles/leadership.md) · [Partner guide](docs/roles/partner.md)

## Install

**Choose a version first.** The menu and sign-in instructions below describe the unpublished **0.19.0rc1 candidate**. The [guided work changes](INSTALL.md#try-the-task-menu) require this revision. Other builds can have the same version number. Check the selected commit.

- **Published 0.18.0**. Use the [standard installer](INSTALL.md#what-you-need). Start with `pm help`. This release predates the task menu.
- **Try the menu**. With permission to test development software, [check the build first](INSTALL.md#try-the-task-menu) on Windows, macOS or Linux.
- **Already installed?** [Protect your data and select an update](INSTALL.md#update-an-existing-installation). Check for a downgrade before approving.

You need Python 3.9 or later, a private account and permission to install software. For project work, have your Jira Cloud project link and approved sign-in ready. You can capture a thought without Jira. Local artificial intelligence (AI) is optional.

## Set it up

Open a private terminal in your home folder. Type the following and press **[Enter]**.

```text
pm
```

At **What would you like to accomplish?**, type a number and press **[Enter]**. To try a small task, choose **Capture a thought**. Check where the note will go and enter “Confirm the routing decision”. Run `pm` again and choose **Return to saved work** to find it or add a reminder.

For project work, choose **Connect a project or change scope and sources**. If you cannot see it, choose **Find another task** and type `/setup`. Check the site and project before signing in. You can keep the token in your operating system’s credential store or use a variable supplied by your organization. Never put a token in a command.

After verification, choose whether to see commands if asked. Review the connection before saving. You can assess the project now or stop there. For team planning, add a workstream, a group of related issues. Check which issues match, then open Today to see your priorities. [First session and recovery](docs/START.md)

## Everyday work

Your role puts likely tasks first. General shows a mix. Choose **Find another task** to see more. Each task returns you to the terminal. Open `pm` again whenever you need it.

| Your work | Try this task | What to check |
|---|---|---|
| [Product Manager](docs/roles/product-manager.md) | Review today’s priorities and follow-ups | Commitments and numbered actions |
| [Business Analyst](docs/roles/analyst.md) | Prepare for refinement | Missing criteria and proposed edits |
| [Scrum Master](docs/roles/scrum-master.md) | Prepare for Daily Scrum | Recent movement and blockers |
| [Developer](docs/roles/developer.md) | Inspect an issue | Your assignment, its parent and dependencies |
| [Service Designer](docs/roles/service-designer.md) | Investigate a decision | Citations, conflicting accounts and unanswered questions |

Choose **Manage settings and connections** to set your role, cover a colleague or manage sign-ins. Press [M] to see the next settings page or enter any setting number from 1 to 12. By default you see the commands pm-tools runs for you. You can try them later or choose **Show the commands pm-tools runs for me** to turn them off. For example, `pm overview` shows saved information without collecting new data. `pm today` checks the day’s work and rechecks matching actions. Use `pm task saved` to return to actions, follow-ups, notes, files, questions, meeting choices and unfinished checks.

## Find answers and use AI

Choose **Refresh sources** for a live check of an issue or page. Get separate approval before keeping searchable local copies of Jira, Confluence or [documents](docs/FILES.md). [Investigate a decision](docs/INVESTIGATE.md) and follow the citations. A proposal alone cannot prove approval.

Search works by matching words and links. You can separately authorize local AI to find related passages or help draft text. Check server routing and retention first. Review dates, gaps and sensitive details before sharing. Sending a draft requires a separate decision.

## Help and next steps

Choose **Get help** for offline help. For missing access choose **Repair access**. After an interrupted change, check the original before retrying.

[All guides](docs/README.md) · [Choose a task](docs/JOURNEYS.md) · [Commands and storage](docs/REFERENCE.md) · [Local AI](INSTALL.md#local-model) · [Uninstall](INSTALL.md#uninstall)

[Sixern Software](https://sixern.ca) intends to release pm-tools as open source. [Licence selection is pending](docs/LICENSING.md).
