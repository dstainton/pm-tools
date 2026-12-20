<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/branding/pm-tools-logo-light.webp">
  <img src="docs/branding/pm-tools-logo.webp" width="380" alt="pm-tools">
</picture>

# Start with pm

**The Juniper routing change still needs a decision.** In this fictional example, Jira issue APP-17 says ready. The design note proposes an exception. The approval register is unavailable. Keep the decision open and ask its owner before promising a date.

pm-tools helps you check the sources behind an update like this one. It runs in a terminal. If you only need the reviewed report, ask its author for the file. You need no installation.

[Get started](#install) · [Return tomorrow](#everyday-work) · [Find a guide](docs/README.md)

## What you can do

Remember **`pm`**. It shows the current working role, scope, eligible evidence, and gaps, then returns to the shell. It starts no collection and leaves your action numbers alone.

**Preparing for Sprint Planning?** Open **`pm task`**. Choose **Prepare for Sprint Planning**, then **Routing**. If the choice is off screen, choose **Find another task** and type `/planning`. Read the candidates together by Epic. For example, APP-17 needs an estimate, APP-21 belongs to two teams, and a restricted search leaves the total uncertain. The saved plan keeps the reasons. You can stop there.

- **`pm role`** lets you try a role once, save a usual role, or cover a colleague. Scope and audience stay separate.
- **`pm ready --workstream RT --plan`** goes directly to the same planning operation. Scripts can keep their existing commands.
- **`pm help`** works offline. [Choose another task](docs/JOURNEYS.md) for meetings, reports, investigations, notes, or repairs.

The guided routes use fixed rules. Optional, separately authorized local AI can help with writing and search. Choosing a task requires no model.

## Install

To install the published release, use the [reviewed installer scripts](INSTALL.md#what-you-need). This branch contains **unpublished 0.19.0rc1**. For development builds, isolated evaluation or an upgrade from 0.18.0, [choose your target first](INSTALL.md#update-an-existing-installation). The examples below the installation steps describe the candidate.

### Windows

In PowerShell in the installer folder, run `.\install.ps1`. [Windows help](INSTALL.md#windows)

### macOS

Run `python3 pm_install.py` in the installer folder. [Mac installation](INSTALL.md#macos-or-linux)

### Linux

Run `python3 pm_install.py` in the installer folder. [Linux installation](INSTALL.md#macos-or-linux)

## Set it up

Open a fresh terminal in your home folder and type `pm`. A new installation says **No project connected**. You can stop here.

1. In a private terminal, open `pm task` and choose **Connect a project**. Paste your authorized Jira Cloud project link, such as `https://example.atlassian.net/projects/APP`. Check the destination before entering your email.
2. Prefer an approved [token variable](docs/REFERENCE.md#keeping-your-token-out-of-the-file). Never type a token into a command. Private paste stores a plain-text token in settings if you approve. Check access, encryption and retention first.
3. Review the verified project and approve saving. Cancel to discard unfinished answers. Continue in setup or stop at this checkpoint.
4. Accept the offer to assess Jira now or run `pm assess` later. Check coverage, omissions and the detailed report path. Project-only use is supported.

### Get your daily view

To group issues, continue in setup and add a workstream such as Routing (RT). Optionally add a product such as Juniper (JUN) first. Check the matching count before saving and approve opening Today. Use `pm workstreams check` to review scope. [Check estimates](docs/START.md#check-story-points) separately.

## Everyday work

Use `pm today --guided` to choose and complete a task. Try `pm task commitment` to save a follow-up. To update the software itself, use `pm update`.

Open `pm` again tomorrow. It reads eligible local evidence without replacing your action list. `pm today` explicitly gathers daily work and saves new numbers. Use only numbers from the latest successful list.

### Try a task for your role

Choose by number or name in `pm task`. The order follows your working role. Press Enter to leave a menu without a default.

| Responsibility | Choose | Result |
|---|---|---|
| [Product Manager](docs/roles/product-manager.md) | Review my day | Commitments and numbered priorities |
| [Business Analyst](docs/roles/analyst.md) | Prepare for refinement | Failed criteria and an editable worksheet |
| [Scrum Master](docs/roles/scrum-master.md) | Prepare for Daily Scrum | Movement, impediments, and discussion points |
| [Developer](docs/roles/developer.md) | Inspect an issue | Choose an assignment and see its parent and blockers |
| [Service Designer](docs/roles/service-designer.md) | Investigate a decision | Evidence, contradictions, and outstanding questions |
| General | Return to saved work | Reopen a note, meeting, investigation, or draft |

Prepare distinct [leadership](docs/roles/leadership.md) and [partner](docs/roles/partner.md) drafts. Check coverage and permission before sharing either file.

## Find answers and use AI

In a meeting, choose **Refresh sources**, then a live issue or page. A live check leaves the search index unchanged.

With permission to keep organizational evidence locally, choose **Refresh sources** and review the proposed collection before approving. Check coverage. Choose **Investigate a decision** and ask “Who approved Juniper routing?” Enter a private bookmark name if you want to revisit the question.

Open the citations and check dates and authority. If coverage is incomplete or sources disagree,
leave approval open. [Add Confluence and approved folders](docs/INVESTIGATE.md) to look for the decision.
Search can include local, network, and synchronized files. Direct SharePoint access supports reports.

Word and link search works without AI. For [local AI](INSTALL.md#local-model), choose **Configure optional local AI**
in `pm task`. Choose chat to draft and summarize, or **E** to enable search by meaning.
See [search options](docs/INVESTIGATE.md) for meaning-based search. Fixed rules compare evidence. Review drafts before sharing.

## Help and next steps

For sign-in problems, choose **s** in setup or guided Doctor.
A missing credential opens [sign-in recovery](docs/START.md#restore-sign-in) directly. For skipped files, use `pm doctor --guided`.
Use `pm help` to rediscover commands. [First session](docs/START.md) · [All guides](docs/README.md) · [Installation and uninstall](INSTALL.md#uninstall)

Your working data stays local by default. Check [storage and permissions](docs/REFERENCE.md#where-your-files-are)
and your model server’s routing and retention policies before sending information.

[Sixern Software](https://sixern.ca) intends to release pm-tools as open source.
[Licence selection is pending](docs/LICENSING.md).
