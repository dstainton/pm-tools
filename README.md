<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/branding/pm-tools-logo-light.webp">
  <img src="docs/branding/pm-tools-logo.webp" width="380" alt="pm-tools">
</picture>

# pm-tools

pm-tools is a command-line application that helps product and delivery teams keep track of their work, prepare for meetings, find information, and communicate what's important.

## Why I'm building pm-tools

I like having projects on the go that give me an opportunity to experiment and learn. In this case, I'm particularly interested in accessibility, service design, and user experience.

I thought it would be interesting to get back to basics. Take away most of the visual elements of a modern application and see what it takes to make a command-line application genuinely accessible and easy to use.

I'm also curious about how useful local AI can be on an ordinary work laptop.

There's an added benefit, too. As a product manager, I thought I had a pretty good handle on what goes into preparing for sprint planning. Then I tried designing a tool to help someone else do it.

My daughter used to study biology by explaining what she'd learned in class to me. Every so often, she'd stop, look something up, correct herself, and carry on.

Apparently, I'm studying product management by explaining it to a computer.

## Start with pm

You run pm-tools in a terminal, the window where you type commands. It brings together Jira work, project documents, and personal reminders so you can check what changed or find the evidence behind a decision.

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

For project work, choose **Connect Jira or change scope and sources**. If you cannot see it, choose **Find another task** and type `/setup`. Open a Jira issue in your browser and copy its address. Check the site and project code before signing in. Paste an approved API token only at the hidden prompt. If your organization supplies a variable, type its name instead.

Review the connection before saving. Press [Enter] to finish after saving, [A] for a private assessment or [M] for all setup tasks. For a daily list, choose **Add a workstream for Today**. For example, choose the Refunds component to follow those Jira issues in Today. Check the count before saving. Run `pm setup --guided` to return after any save. [First session and recovery](docs/START.md)

## Everyday work

Your role puts likely tasks first. General shows a mix. Choose **Find another task** to see more. Each task returns you to the terminal. Open `pm` again whenever you need it.

| Your work | Try this task | What to check |
|---|---|---|
| [Product Manager](docs/roles/product-manager.md) | Review today’s priorities and follow-ups | Commitments and numbered actions |
| [Business Analyst](docs/roles/analyst.md) | Prepare for refinement | Missing criteria and proposed edits |
| [Scrum Master](docs/roles/scrum-master.md) | Prepare for Daily Scrum | Recent movement and blockers |
| [Developer](docs/roles/developer.md) | Inspect an issue | Your assignment, its parent and dependencies |
| [Service Designer](docs/roles/service-designer.md) | Investigate a decision | Citations, conflicting accounts and unanswered questions |

[Read Today and Changes](docs/EVERYDAY.md#read-today-and-changes) to check coverage before acting. Your own blocked or inactive work gets a personal review. After a catch-up, check the saved file and comparison date separately.

Choose **Manage settings and connections** to set your role, cover a colleague or manage sign-ins. Press [M] to see the next settings page or enter any setting number from 1 to 12. By default you see the commands pm-tools runs for you. You can try them later or choose **Show the commands pm-tools runs for me** to turn them off. For example, `pm overview` shows saved information without collecting new data. `pm today` checks the day’s work and rechecks matching actions. Use `pm task saved` to return to actions, follow-ups, notes, files, questions, meeting choices and unfinished checks.

## Find answers and use AI

Choose **Refresh sources** for a live check of an issue or page. Get separate approval before keeping searchable local copies of Jira, Confluence or [documents](docs/FILES.md). New local folders are checked in batches. [Windows OneDrive](docs/FILES.md#check-onedrive-availability-on-windows) supports manual availability counts only. Collection and search remain disabled for these locations. [Check progress or resume a folder](docs/FILES.md#check-progress-or-continue). [Investigate a decision](docs/INVESTIGATE.md) and follow the citations. A proposal alone cannot prove approval.

Search works by matching words and links. You can separately authorize local AI to find related passages or help draft text. Check server routing and retention first. Review dates, gaps and sensitive details before sharing. Sending a draft requires a separate decision.

## Help and next steps

Choose **Get help** for offline help. For missing access choose **Repair access**. After an interrupted change, check the original before retrying.

[All guides](docs/README.md) · [Choose a task](docs/JOURNEYS.md) · [Commands and storage](docs/REFERENCE.md) · [Local AI](INSTALL.md#local-model) · [Uninstall](INSTALL.md#uninstall)

[Sixern Software](https://sixern.ca) intends to release pm-tools as open source. [Licence selection is pending](docs/LICENSING.md).
