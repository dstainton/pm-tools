<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/branding/pm-tools-logo-light.webp">
  <img src="docs/branding/pm-tools-logo.webp" width="380" alt="pm-tools">
</picture>

# Start with pm

**The Juniper routing change still needs a decision.** In this fictional example, Jira issue APP-17 says ready. The design note proposes an exception. The approval register is unavailable. Keep the decision open and ask its owner before promising a date.

pm-tools helps you check the sources behind an update like this one. It runs in a terminal. If you only need the reviewed report, ask its author for the file. You need no installation.

[Get started](#install) · [Return tomorrow](#everyday-work) · [Find a guide](docs/README.md)

## What you can do

- Open `pm` to see a short overview and where the evidence ends. Open `pm help` offline.
- Connect Jira to assess a project, check readiness or prepare a factual update. No AI is required.
- With permission to store organizational information, search approved evidence and keep a private record of a question. Check shared inbox locations before capturing a thought.
- Optionally connect approved local AI for drafting or meaning-based search. Review proposed edits and distribution before approval.

## Install

This checkout describes an **unpublished review candidate**. Use the reviewed bundle and SHA-256 supplied by your reviewer. For an existing installation [check the upgrade steps first](INSTALL.md#update-an-existing-installation). Ask IT for approved Python 3.9 or later, pip, access to the package index and secure storage.

### Windows

In PowerShell, open the extracted bundle folder. Follow the [Windows instructions](INSTALL.md#windows) to verify the files and run `install.ps1`. The installer checks both command names and uses an isolated pipx installation.

### macOS

Use the [Mac or Linux wheel instructions](INSTALL.md#macos-or-linux) with an approved Python installation.

### Linux

Use the [same wheel instructions](INSTALL.md#macos-or-linux) with your distribution's Python and virtual environment support.

## Set it up

Open a fresh terminal in your home folder and type `pm`. A new installation says **No project connected**. You can stop here.

1. In a private terminal, run `pm setup`. Paste your authorized Jira Cloud project link, such as `https://example.atlassian.net/projects/APP`. Check the destination before entering your email.
2. Prefer an approved [token variable](docs/REFERENCE.md#keeping-your-token-out-of-the-file). Never type a token into a command. Private paste stores a plain-text token in settings if you approve. Check access, encryption and retention first.
3. Review the verified project and approve saving. Cancel to discard unfinished answers. Setup returns to the shell.
4. When ready to save a local assessment, run `pm assess`. Check coverage, omissions and the detailed report path. Project-only use is supported.

### Get your daily view

To group issues, run `pm setup` again and add a workstream such as Routing (RT). Optionally add a product such as Juniper (JUN) first in its own step. Check the matching count before saving. Use `pm workstreams check` to review scope. [Check estimates](docs/START.md#check-story-points) separately.

## Everyday work

Open `pm` again tomorrow. It reads eligible local evidence without replacing your action list. `pm today` explicitly gathers daily work and saves new numbers. Use only numbers from the latest successful list.

### Try a task for your role

The overview suggests up to three actions. Use `pm help roles` to change perspective, check coverage or return to the saved view. Your report audience stays separate.

| Task | Command |
|---|---|
| [Product manager](docs/roles/product-manager.md) catching up | `pm changes` |
| [Business analyst](docs/roles/analyst.md) checking acceptance gaps | `pm lint` |
| [Scrum Master](docs/roles/scrum-master.md) preparing Daily Scrum | `pm daily` |
| [Developer](docs/roles/developer.md) checking assignments | `pm me` |
| [Service designer](docs/roles/service-designer.md) checking changes | `pm report --facts --audience service-designer` |
| Return to private work | `pm knowledge resume` |
| Check sign-in or coverage | `pm doctor --guided` |

Prepare distinct [leadership](docs/roles/leadership.md) and [partner](docs/roles/partner.md) drafts. Check coverage and permission before sharing either file.

## Find answers and use AI

In a meeting, read one live issue with `pm knowledge sync --issue APP-17`. Substitute your own key.
Start wider collection only with approval. A live read alone won’t build a searchable copy.

**May you keep and index Jira information locally?** If so, collect Jira first and check coverage.
Replace the Juniper question with one about your project.

```text
pm knowledge sync --source jira
pm knowledge status
pm knowledge ask "Who approved Juniper routing?" --lexical
```

Open the citations and check dates and authority. If coverage is incomplete or sources disagree,
leave approval open. [Add Confluence and approved folders](docs/INVESTIGATE.md) to look for the decision.
Search can include local, network, and synchronized files. Direct SharePoint access supports reports.

Word and link search works without AI. For [local AI](INSTALL.md#local-model), choose **More options**
in guided setup, then **Local AI**. Choose chat to draft and summarize, or **E** to enable search by meaning.
Omit `--lexical` to try meaning-based search. Fixed rules compare evidence. Review drafts before sharing.

## Help and next steps

For sign-in problems, choose **s** in setup or guided Doctor.
A missing credential opens [sign-in recovery](docs/START.md#restore-sign-in) directly. For skipped files, use `pm doctor --guided`.
Use `pm help` to rediscover commands. [First session](docs/START.md) · [All guides](docs/README.md) · [Installation and uninstall](INSTALL.md#uninstall)

Your working data stays local by default. Check [storage and permissions](docs/REFERENCE.md#where-your-files-are)
and your model server’s routing and retention policies before sending information.

[Sixern Software](https://sixern.ca) intends to release pm-tools as open source.
[Licence selection is pending](docs/LICENSING.md).
