<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/branding/pm-tools-logo-light.webp">
  <img src="docs/branding/pm-tools-logo.webp" width="380" alt="pm-tools">
</picture>

# Less searching. Less remembering. More doing.

**pm-tools is a free-to-use product from [Sixern Software](https://sixern.ca).**

It’s an AI-assisted work and knowledge companion for product managers and their teams.
It runs in a terminal, a window where you type a command and choose what to do next.

Imagine you’re about to meet the Juniper team. A Jira issue says the new route is ready.
A Confluence page describes an exception. Which decision still applies, and who needs a follow-up?

With pm-tools you can check the issue, find the decision in approved documents,
compare the evidence, and keep a reminder for your next conversation.

[Get started](#install) · [Return to work](#everyday-work) · [Find a guide](docs/README.md)

## What you can do

- **Find the evidence.** Search authorized Jira issues, Confluence pages, and files together.
  Follow citations to the originals. See when information is missing, conflicting, or out of date.
- **Use local AI.** Find relevant passages even when the wording differs.
  Draft clearer stories and acceptance criteria, summarize pages, or prepare an update for review.
- **Act on what you find.** Assess a backlog, spot risks and dependencies, check planning readiness,
  or prepare for a meeting. Review proposed changes before approving a write.
- **Pick up where you left off.** Save an investigation, capture a commitment, or catch up after time away.

pm-tools is designed with **ADHD and cognitive accessibility** in mind.
Short menus, visible progress, and saved steps help everyone spend less effort remembering how to get back to work.

## Install

Reviewing M7 before it merges? [Install the review checkout](docs/M7-REVIEW.md). The commands below install the main branch.

Already using pm-tools? [Update your installation](INSTALL.md#update-an-existing-installation) or [start your day](#everyday-work).

For a first install, you need **Python 3.9 or newer with pip**, **Git**, and permission to install software.
Use a private terminal in your home folder. On a managed computer, ask IT for approved tools and storage.
Choose your operating system below. The installer uses pipx to keep pm-tools separate from other programs.

### Windows

Open [install.ps1](install.ps1), select **Download raw file**, and review the saved script.
If scripts are allowed and you saved it in Downloads, open PowerShell and run this command.

```powershell
& "$HOME\Downloads\install.ps1"
```

Look for **pm-tools is ready**. Leave this window open.
If another command is already installed or scripts are restricted, follow the [Windows guide](INSTALL.md#windows).

### macOS

In Terminal, use [Homebrew](https://brew.sh/) if approved.

```sh
brew install pipx
pipx install git+https://github.com/dstainton/pm-tools.git
pipx ensurepath
```

### Linux

Use your distribution’s pipx package. On Ubuntu or Debian with administrator approval, run these commands.

```sh
sudo apt install pipx
pipx install git+https://github.com/dstainton/pm-tools.git
pipx ensurepath
```

On macOS and Linux, look for **installed package pm-tools**.
If `pm` isn’t found, reopen the terminal once. [Check the command path](INSTALL.md#install-and-check) if needed.

## Set it up

Have your **Jira Cloud project or issue link**, Atlassian email, and an approved
[API token](https://id.atlassian.com/manage-profile/security/api-tokens) ready.
Use a location approved for local copies. Settings, reports, and search results can contain sensitive information.

```text
pm setup --guided
```

1. Paste your own link, such as `https://example.atlassian.net/browse/APP-17`.
   Check the site and project before typing **y**. Stop if either is unexpected.
2. Enter your email. Give the name of a token environment variable if one is already set.
   Otherwise press Enter to paste privately. Saving a pasted token stores it in the local settings file in plain text.
3. Setup verifies access. Check the preview and type **y** to save.
4. Choose **y** to assess the project. Look for **Backlog assessment**, the coverage information,
   and the path to your detailed report. You can stop here without setting up AI.

### Get your daily view

In the same menu, choose **Add a workstream**. A workstream groups issues you follow together.
For example, name it **Routing**, use **RT** as its short name, and choose your Jira component.
If several groups belong together, add a product such as **Juniper** first and select it when prompted.

No components? For your first workstream, choose an existing Jira label instead.
If neither fits, keep using the project assessment and [investigate a decision](docs/INVESTIGATE.md).

Check the preview, approve the save, and review the number of matching open issues.
Choose **y** to open Today. If interrupted, run `pm setup --guided` again. Saved steps stay in place.

If your team estimates stories, reopen setup and choose **More options**, then **Connect Jira story points**.
[Check the field](docs/START.md#check-story-points) before relying on planning totals.

## Everyday work

| I want to… | Start here |
|---|---|
| See my day or resume saved work | `pm today` |
| Connect a source or change settings | `pm setup --guided` |
| Fix a problem or check access | `pm doctor --guided` |

In Today, choose **y** when offered tasks. Use **m** for more choices. Enter backs out of a menu.
With a project alone, Today opens the task menu directly.

### Try a task for your role

Once you have a workstream, choose the task in Today or use the direct command.

- **[Product managers](docs/roles/product-manager.md)** · After time away, use `pm changes` to see what moved.
  Choose **Capture a commitment** for a follow-up or **Brief my director** for a factual update.
- **[Business analysts](docs/roles/analyst.md)** · Before refinement, use `pm lint` to find gaps.
  Use `pm ready` to see which stories pass your team’s rules and why.
- **[Scrum Masters](docs/roles/scrum-master.md)** · Use `pm daily` for recent movement and work in progress.
  Before planning, use `pm ready --plan` to group candidate stories by Epic.
- **[Developers](docs/roles/developer.md)** · Use `pm me` for your assigned work.
- **[Service designers](docs/roles/service-designer.md)** · Trace a design decision back to [research and delivery evidence](docs/INVESTIGATE.md).

Prepare separate [leadership](docs/roles/leadership.md) and [partner](docs/roles/partner.md) reports.
Recipients can read the reviewed file without installing pm-tools.

## Find answers and use AI

In a meeting, check a current issue with `pm knowledge sync --issue APP-17`. Substitute your own key.
To search across sources, [follow the Juniper investigation](docs/INVESTIGATE.md).
You can add approved local, network, and synchronized folders. Direct SharePoint access supports reports.
Search uses eligible files in an approved local copy of a library.

Choose **More options** in guided setup for local AI.
Chat can help draft work and organize notes. A separate choice enables search by meaning.
Evidence checks use fixed rules. Verify sources, dates, gaps, and drafts before sharing.
Without a model you can still search by words and links, assess work, and prepare factual reports.

## Help and next steps

Start with `pm doctor --guided` for connection problems or skipped files.
Use `pm help` to rediscover commands. [First session](docs/START.md) · [All guides](docs/README.md) · [Installation help](INSTALL.md)

Your working data stays local by default. Check [storage and permissions](docs/REFERENCE.md#where-your-files-are)
and your model server’s routing and retention policies before sending information.

[Sixern Software](https://sixern.ca) intends to release pm-tools as open source.
[Licence selection is pending](docs/LICENSING.md).
