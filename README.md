# pm-tools

pm-tools is a local-first assistant for product managers, business analysts and scrum masters working with Jira. You type short
commands such as `pm today` or `pm report`, and it reads your Jira (and,
if you like, Confluence, SharePoint and approved folders) and tells you what needs your
attention, what changed, and what is ready for the next Sprint.

It runs on your computer and supports local model assistance. Use only approved sources, storage and model endpoints. Check who may receive a report before sharing it.

- New here? Read this page, then [docs/START.md](docs/START.md).
- Already set up? [docs/EVERYDAY.md](docs/EVERYDAY.md) is the short list of
  everyday commands.
- Contributing or using an AI coding agent? Read [NORTH_STAR.md](NORTH_STAR.md),
  [ROADMAP.md](ROADMAP.md), and [AGENTS.md](AGENTS.md). The existing
  [architecture baseline](docs/ARCHITECTURE.md) and
  [decision convention](docs/decisions/README.md) provide additional context.
- Permanent requirements cover [accessibility](docs/ACCESSIBILITY.md) and [knowledge integrity and privacy](docs/KNOWLEDGE-INTEGRITY.md). [ADR 0002](docs/decisions/0002-evidence-first-knowledge.md) sets direction. Earlier graph and classifier plans are historical.
- See [current workflow limitations](docs/EVERYDAY.md) before relying on stored notes or report history.

---

## What it can do for you

| When | Command | What you get |
|---|---|---|
| Every morning | `pm today` | See delivery, current risks, decisions, dependencies and private follow-ups. Only supported actions have numbers. |
| Catching up | `pm changes` | What changed since you last ran it: decisions, the sprint, new demand, and decision, risk, and ADR pages. |
| Straight after | `pm do 2` | Carries out item 2 from this morning's list. It shows you the change first and asks before it touches Jira. |
| During the day | `pm note "..."` | Jots down an idea in a second. File it as a Jira ticket later with `pm inbox`. |
| Daily Scrum | `pm daily` | What moved since yesterday, and who is working on what now. |
| Before Sprint Planning | `pm ready` | A pass or fail for each ticket against your team's "ready" rules. |
| Checking a product decision | `pm knowledge` | [Collect, check, ask about, search, inspect or remove local evidence](#search-approved-evidence). |
| Assessing an inherited backlog | `pm assess` | A complete-project open-issue inventory, short review summary, and detailed Markdown report. |
| Tidying the backlog | `pm lint` | Tickets with missing details, such as no estimate, no parent, or dates that do not make sense. |
| Fixing the gaps | `pm refine` | Draft titles, acceptance criteria, and estimates you can edit and then send to Jira. |
| Before a meeting | `pm brief --for "Monthly review"` | What changed since you last met that group, and what you need from them. |
| End of the week | `pm report` | A written weekly update, organised by Epic, with links to every source. |
| Any time | `pm show APS-30` | One ticket on screen: status, owner, dates, and link. |

Everything else is in [All commands](#all-commands).

---

## What you need

- A computer running Windows, macOS, or Linux.
- Python 3.9 or newer.
- A Jira Cloud account, and an API token for it. You create the token at
  [id.atlassian.com → Security → API tokens](https://id.atlassian.com/manage-profile/security/api-tokens).
- Optional: a local AI model. Only the commands that write text need it
  (see [The AI model](#the-ai-model)). Everything else works without one.

---

## Install

**Windows.** Open PowerShell and paste:

```powershell
irm https://raw.githubusercontent.com/dstainton/pm-tools/main/install.ps1 | iex
```

**macOS or Linux.** Open a terminal and run:

```bash
pipx install git+https://github.com/dstainton/pm-tools.git
```

Check it worked:

```text
pm help all
```

You should see every command, including `today` and `doctor`. `pm -h` on
its own shows a shorter list for your role.

---

## Set it up

Start with `pm setup --guided` for a new file or an untouched starter template. Paste a Jira Cloud project link such as `https://example.atlassian.net/jira/software/projects/ABC/boards/1`. Check the site, provide your Atlassian email and authorized token, then approve the redacted preview. Setup checks your login and project before saving. Run `pm doctor` and `pm assess` without a product, workstream or model.

For scripts, use `pm setup --project-url https://example.atlassian.net/projects/ABC --email user@example.org --token-env JIRA_TOKEN`. Set the variable in your environment. Add `--yes` to approve saving. The settings store only the variable reference.

Run `pm setup --guided` again in a terminal to add one item at a time. Select by number, review the changes and confirm. Cancel to leave the file untouched.

- Add a product by name and short name. Then add a workstream, optionally choose its product and select a Jira component from the project. Use `pm assess` if you have no components yet.
- To add a documentation page or a risk, decision or architecture decision register, paste a Confluence page link on the same site, such as `https://example.atlassian.net/wiki/spaces/TEAM/pages/123/Plan`. For a register, use the parent of the entry pages. Choose team, product or workstream scope. Confirm permission to use your Jira login if Confluence is not configured.
- The guide adds sources without replacing existing ones. Check the result with `pm doctor`. Use `pm today` once a workstream is configured.

### Existing setup options

Run:

```text
pm setup
```

It opens the Atlassian API token page, then asks one question at a time:
the name of an environment variable that holds your token (or the token
itself), your Jira site, and your email. It then looks for an AI model on
your computer and suggests one that suits your machine, and asks about a
shared Confluence space and your team page. Press Enter to skip a question
and come back to it later. It will not change an answer you have already
given.

The original setup flow can save settings before checking access. It does not ask for your Jira project. Pass it with
`pm setup --project APS`. When the project is blank, setup lists the
projects you can see.

Your settings are saved in one file, `~/.pm-tools/config.yaml` (a folder
called `.pm-tools` in your home folder). You can open it in any text
editor. Every setting has a comment above it explaining what it does.

Then check everything:

```text
pm doctor
```

`pm doctor` tests your login, your project, your settings, and the AI
model. Most warn and FAIL lines are followed by `Run:` and the command that
fixes or rechecks that line, and the commands are listed again at the end.
Some targeted setup fixes offer a preview and confirmation. Some lines
only give a note, such as setting `cache.enabled: true`. `pm doctor` does
not change your file unless you pass `--discover-fields --yes` to fill
blank field ids.

To redo one part of setup later:

```text
pm setup --section jira
pm setup --section model
pm setup --section confluence
pm setup --section confluence --workstream SDX
pm setup --section registers
```

### Keeping your token out of the file

Any setting can read its value from your computer's environment instead of
the file. Write it like this:

```yaml
api_token: "${ENV:JIRA_TOKEN}"
```

pm-tools then reads the token from an environment variable named
`JIRA_TOKEN`.

---

## Products and workstreams

pm-tools groups your work in two levels:

- A **product** is something you are responsible for, for example
  "Integration Platform".
- A **workstream** is a team or an area of work inside a product, for
  example "Secure Data Exchange".

A workstream is found in Jira by its **Component**. That is the Component
field on your Epics. Anything under an Epic with that Component belongs to
that workstream, and so does any ticket that carries the Component itself.
You do not have to add the Component to every Story or Sub-task.

In the settings file it looks like this:

```yaml
products:
  - name: "Integration Platform"
    abbrev: "IP"

workstreams:
  - name: "Secure Data Exchange"
    abbrev: "SDX"
    product: "IP"
    components: ["Secure Data Exchange"]
```

The `abbrev` is a short name you can type instead of the full one.

You can add and remove them without editing the file by hand:

```text
pm products add --name "Billing Platform" --abbrev BILL
pm workstreams add --name "Invoicing" --abbrev INV --components "Invoicing" --product BILL
pm workstreams remove INV
```

Then check Jira agrees:

```text
pm workstreams check
```

It tells you if a Component name is misspelt, suggests the closest match,
and shows how many tickets each workstream will see.

### Looking at just one product or workstream

Add `--product` or `--workstream` to any command:

```text
pm today --product IP
pm lint --workstream SDX
pm report -p IP -w SDX,INV
```

You can use the short name or the full name, in any capitals.

---

## Confluence (optional)

pm-tools can include Confluence pages that changed during the week in your
report, and it can follow your decision logs, risk registers, and
architecture decision records (ADRs).

First add your Confluence address, email, and token in the `confluence:`
part of the settings file, or run `pm setup --section confluence`. Then
tell pm-tools where each team keeps its pages. There are two common
layouts.

**Each workstream has its own space.** Give the workstream the space key:

```yaml
workstreams:
  - name: "Secure Data Exchange"
    abbrev: "SDX"
    components: ["Secure Data Exchange"]
    confluence_space: "SDX"
```

**Several teams share one space, and each team has its own team page.**
Under your team page are pages or folders for your products, and inside
those, pages or folders for workstreams. Say which space you use and the
title of your team page:

```yaml
confluence:
  space: "POSM Chapter"                          # the space name or its key
  team_page: "API Program Services (APS) Team"
```

That is often all you need. pm-tools looks under your team page for a page
or folder whose title matches each product and workstream, by its name or
its short name. For example, a folder called "Secure Data Exchange (SDX)" is
used for a product named "Secure Data Exchange" or with the short name
`SDX`. Other teams' pages in the same space are left out.

When a folder's title does not match, name it on the product or workstream:

```yaml
products:
  - name: "Secure Data Exchange"
    abbrev: "SDX"
    confluence_page: "SDX Home"
```

In the report:

- Each workstream shows the pages inside its own folder.
- Pages in a product folder that are not inside a workstream folder appear
  once, under the product.
- Pages under the team page that are not in any product or workstream
  folder appear once near the top, as team pages.

To leave out folders or pages that don't belong in a report, such as
personal notes or work in progress, list their titles. Everything inside
them is left out too:

```yaml
confluence:
  skip: ["Life Events", "SM WIP"]
```

If two pages have the same title, use `confluence_page_id` with the page's
number instead. The number is in the page's web address. To stop pm-tools
looking for a folder for one product or workstream, set
`confluence_page: false`. Run `pm doctor` to see which folder was found for
each one.

### Decisions, risks, and ADRs

A register is a page or folder whose sub-pages are the individual
decisions, risks, or ADRs. pm-tools lists the new and changed entries in
your report, with their status.

```yaml
registers:
  - type: risk              # risk, decision, or adr
    name: "SDX risks"
    title: "Risks"          # the title of the register page or folder
    product: SDX
```

- `under` names the folder to look in, when you need to. Without it, pm-tools looks in the
  register's own workstream or product folder first, then directly under
  your team page, so another team's "Risks" page is never used. `under` can
  also name a page elsewhere in the space, for a register shared by several
  teams.
- `product` or `workstream` says where the register appears in the report.
  Leave both off to show it at the top, for the whole portfolio.
- `page_id` can be used instead of `title` and `under`.
- `title` needs a space: the register's own `space:` key, or
  `confluence.space`.

If you keep one shared list for every product, label each entry in
Confluence with the product or workstream short name (for example `SDX`),
and add `split: label`:

```yaml
registers:
  - type: decision
    name: "All decisions"
    title: "Decisions"
    split: label
```

Each decision then appears under the workstream or product named by its
label. A workstream label wins over a product label. Entries with no
matching label appear at the top of the report. You can use both layouts at
once. A page that appears in both is only listed once.

`pm doctor` checks that each folder and register can be found.

---

## Search approved evidence

Only collect content you are authorized to retain locally. Check your configured projects, Confluence spaces, page trees and registers first. A Jira project alone is enough. No model is needed.

- To include local, LAN or synchronized documents, use `pm knowledge add-folder`. Read [folder permissions and formats](docs/FILES.md) before approval.
- To keep the snapshot current, opt into [scheduled refresh](docs/AUTOMATION.md#knowledge-refresh). Check readiness on `pm today`.
- For a private investigation, run `pm knowledge ask "Juniper" --save routing`. Resume with `pm knowledge resume routing` or check an original citation with `pm knowledge resume routing --inspect 1`. Resume runs a new lexical search by default. Use `--context` for a personal clarification and `--save` with a new name to keep it. Remove a question or meeting selection with `pm knowledge forget routing --yes`.

```text
pm knowledge sync
pm knowledge status
pm knowledge ask "What changed for APP-17, and when?"
pm knowledge ask "Which risks threaten the rollout?" --product Atlas --json
pm knowledge ask "Which policy applies to Quartz?" --as-of 2025-04-01
pm knowledge search "capacity decision"
pm knowledge search "capacity" --project APP --limit 5 --offset 5
pm knowledge show REFERENCE
```

Ask quotes the selected records and flags gaps, proposals and possible conflicts. Match each numbered observation to its source below. Check the original before acting. Use a specific name or Jira key. Add `--context "Quartz"` to clarify a missing subject or flag a correction for this question. Context cannot override an approved decision. Your shell may keep command history.

Ask uses the local snapshot without an automatic refresh. It follows explicit renames, abbreviations, Jira blockers and replacement decisions. It can compare a measured value with a matching target. Paraphrases, competing rules and indirect connections can still be missed. It shows up to five records by default. Narrow a broad question or use `--limit 10` for more. `--as-of` compares decision effective dates using retained evidence. It cannot reconstruct a past snapshot.

**Choosing how to search**

- **Lexical** uses words and explicit links. Use `pm knowledge ask "What changed for APP-17?" --lexical` to prevent all model calls.
- **Hybrid** adds matches based on meaning. It sends the question and scoped titles and passages to a local embedding server. Check its access, logging and retention settings first. Use `--hybrid` to authorize one question.
- To prefer hybrid automatically, choose an approved, batch-capable `classification.endpoint` on 127.0.0.1 or ::1 and set `classification.model` to its model ID in your config. Then set the following permission. Existing installations stay lexical until authorized.

```yaml
knowledge:
  allow_embeddings: true
```

Ask reports the retrieval mode and warns when it falls back to lexical search. JSON includes `retrieval` and `fallback`. The first hybrid query can take time. The unencrypted snapshot retains passage vectors until evidence changes or is removed. Use a distinct model ID when changing weights. Only an explicit save retains your question, optional context, filters and citation references. Private selections stay under local state until removed separately. Question vectors are never saved.

Separately, `--assist` can send the question alone to an approved local chat model for alternate terms after a miss. It cannot be combined with `--lexical`. Answers use source extracts and deterministic comparisons. [Generated synthesis is deferred](docs/decisions/0003-hybrid-knowledge.md).

Selected extracts show source wording. Related evidence and semantic leads can help narrow a question even when they cannot establish the requested fact. Check the source before relying on an interpretation.

Replace `REFERENCE` with the reference printed below a match. Search matches all words anywhere in one record, shows five matches by default and accepts a limit of 1 to 50. Ask, search and show also accept `--source jira`, `--source confluence`, `--source files`, `--product` and `--workstream`. Filters must match the same configured scope. A project hit can lack product membership. Use `--json` for structured results with progress on standard error. **Show with JSON includes the original retained content.** Protect redirected output as carefully as the source.

Sync reads up to 20 inventory pages per source per run, plus comments and selected history. Change the budget with `--pages` or choose one source with `--source`. Run the same command again to continue after a cap, cancellation or temporary failure. Check settings and permissions after access errors. Use `--restart` for an expired continuation. An incomplete sync exits unsuccessfully. After completion, sync again to refresh.

- **Coverage** counts observations on committed pages. Scanned includes unique retrieved records, duplicates and exclusions. Retrieved includes reused records and equals committed. Indexed plus unindexed equals committed. Empty counts records without extractable body text. These can still match titles or metadata (metadata_only). Show can inspect retained records by exact reference even without searchable text. Unsupported types, out-of-scope documents and filtered changes count as exclusions. Failed counts a failed attempt. Uncommitted counts a returned batch rolled back before saving. A request that failed partway can leave the number of unseen records unknown.
- **Limits** include direct Confluence comments, blog posts in space scans and selected Jira changes such as status, parent and components. Embedded content and formatting can be lost. A complete scan covers visible responses only. Check the original link before relying on status, authority or applicability. A replaced revision can become unavailable.
- **Refresh** checks visibility separately from content. Results flag Jira descriptions reused by update time and Confluence storage reused by version. Rendered text needs a fresh read. Missing metadata stays unknown. Incomplete Jira membership, including a parent expansion limit, withholds Jira results until resolved. Follow the coverage message and repeat sync.
- **Access** is checked during collection. Offline search cannot detect later permission changes. It withholds a source during refresh, on failure, after relevant settings change or 24 hours after the scan began. Run sync before sensitive use. Only a completed scan removes records absent from its scope. Removal from this snapshot does not prove source deletion.
- **Removal** uses `pm knowledge purge --source confluence --yes` for one source or `pm knowledge purge --yes` for all sources. This clears local knowledge, indexes and checkpoints, including withheld data. It leaves the source, personal notes, experimental stores, exports and backups untouched. Purge promptly if retention authority changes. Keep the database in a private local folder. It is unencrypted.

## The AI model

Use `pm report --facts` or `pm brief --for Board --facts` to skip inference. If drafting fails, check the factual fallback and any missing summaries.

These commands use an AI model to write or judge text: `pm report`,
`pm brief --debrief`, `pm refine`, `pm review`, `pm ready --deep`, the
filing suggestions in `pm inbox --suggest` and `pm inbox create`, the written part of
`pm release-notes`, and `pm warm`. `pm report` and `pm brief` also ask it to
summarise changed Confluence pages while `pages.summaries` is `true` (the
default). The experimental `pm discover` uses it only with its model
options. Everything else works without one.

A long command tells you what it is doing, such as reading Jira or writing
a section. In a terminal that line counts the seconds, so you can see it is
still working. A scheduled run writes the same steps to its log and, if a
step is still going after 15 seconds, writes a reminder.

Use an approved model running on your own computer. The simplest option is
[Ollama](https://ollama.com):

1. Install Ollama from [ollama.com/download](https://ollama.com/download).
2. Download the default model (about 2.5 GB, fine for most laptops):

   ```text
   ollama pull qwen3:4b
   ```

3. Run `pm doctor` to check pm-tools can reach it.

`pm setup --section model` finds model servers already running on your
computer (Ollama, Lemonade, LM Studio, llama.cpp, and others), lists their
models, and recommends one that fits your computer's memory. If none are
running, it can install Ollama or Lemonade for you. It only does that after
you type `yes`.

A bigger model writes better summaries. On a computer with 32 GB of memory,
a 27-billion-parameter model such as `qwen3.8:27b` works well, though it
uses a lot of memory while it runs.

If your model server needs a password (an API key), put it in
`model.api_key`. Leave it blank if it does not.

On Windows, `setup-windows-qwen-small.ps1` and
`setup-windows-qwen-large.ps1` set up a llama.cpp server instead. They name
the model `qwen-local` on port 8080, so set `model.endpoint` to
`http://127.0.0.1:8080/v1/chat/completions` and `model.name` to
`qwen-local` if you use them.

### Making it faster

The first run of a model command can take a while. Answers are remembered,
so the next run only asks about what changed. `pm warm` prepares those
answers ahead of time:

```text
pm schedule add warm --at 07:00
```

---

## All commands

**Everyday**

| Command | What it does |
|---|---|
| `pm today` | Your morning screen. [Current matters](docs/EVERYDAY.md#current-matters) are read only. `--all` includes private follow-up text, details, mentions and new bugs. |
| `pm changes` | What changed since you last caught up. `--since` and `--sprint` do not move that memory. |
| `pm do N` | Carries out item N from `pm today`, after showing you the change. |
| `pm show KEY` | One ticket on screen. |
| `pm note "..."` | Saves a quick note for later. |
| `pm inbox` | Lists active notes without inference. Use `pm inbox --suggest` for model drafts. `edit`, `create`, and `drop` tidy them, turn them into Jira tickets, or throw them away. |
| `pm triage` | Everything waiting on a decision from you, with the action that clears each one. |
| `pm daily` | What moved since yesterday, and work in progress. |
| `pm me` | Your open tickets as they stand today. `--sprint` is that Sprint. |

**Backlog quality**

| Command | What it does |
|---|---|
| `pm knowledge` | [Collect, check, ask about, search, inspect or remove local evidence](#search-approved-evidence). |
| `pm assess` | Scans all open issues in the Jira project, even outside workstreams. Prints a brief summary and writes a Markdown report to the output folder. By default it reads the projects your workstreams use, then `jira.project`; `--project APS,OPS` chooses them. Completed and excluded issues are counted separately, and an incomplete inventory is reported explicitly. |
| `pm lint` | Checks every ticket against simple rules: estimate, parent, dates, acceptance criteria, stalled work. |
| `pm ready` | Pass or fail per ticket against your team's ready rules. `--plan` groups that by Epic for planning. `--deep` also lists the AI model's suggestions on titles and criteria; they never change the pass or fail. |
| `pm refine` | Drafts missing titles, acceptance criteria, and estimates into a file you edit. `--apply` sends what you kept to Jira. |
| `pm review` | Deprecated, and will be removed. It still asks the AI model which titles are unclear and which acceptance criteria are incomplete. With `--apply` it is `pm refine --apply`. |
| `pm coverage` | Open tickets no workstream owns, tickets two workstreams both claim, and Components nobody uses. |

**Reporting**

| Command | What it does |
|---|---|
| `pm report` | The update for your role. Product management opens on what needs attention. Analyst, developer, and service designer each get a different report. [Leadership updates](docs/EVERYDAY.md#director-update) show current commitments and optional reviewed decision evidence. Check partner content and permission before distribution. `--audience` overrides the role for one run. `--sources full` adds the source tables. |
| `pm brief --for "NAME"` | Meeting preparation for one group. Add `--topic "Juniper" --note 7` for [private preparation](docs/EVERYDAY.md#private-meeting-preparation). `--debrief notes.md` turns your meeting notes into decisions and actions. |
| `pm metrics` | How much the team finishes each week, in issues and story points, how long work takes, and a projected finish. The projection is the mean date plus or minus days, and the same window in sprints, labelled with its fiscal quarter, for example `20 Jan 2027 ± 21 d (F27-Q4) · 4.1 ± 1.5 sprints`. It appears once three issues finish in the window. `metrics.year_end` sets the fiscal year-end (default `03-31`). `pm metrics --sprint` is the Sprint review. |
| `pm release-notes` | Finished work since a date (`--since`) or in a release (`--version`). |
| `pm publish FILE` | Sends a report to Confluence or Microsoft Teams, after you confirm. |

**Discovery (experimental)**

| Command | What it does |
|---|---|
| `pm discover` | Authorized source collection and offline evidence search. Semantic experiments are frozen and results are unverified. See [docs/DISCOVER.md](docs/DISCOVER.md). |

**Setup and upkeep**

| Command | What it does |
|---|---|
| `pm setup` | Guided setup, one question at a time. |
| `pm doctor` | Checks everything and says how to fix problems. |
| `pm products` | Lists, adds, removes, or checks products. |
| `pm workstreams` | Lists, adds, removes, or checks workstreams. |
| `pm schedule` | Records read-only source commands. Knowledge refresh runs every 12 hours. Other commands use `--at 08:30` on weekdays, or `--weekly fri@16:00`. Elsewhere it writes a `schedule.cron` snippet to install with `crontab`. On Windows it registers a Task Scheduler entry under `pm\`, and says why if that fails. `pm schedule remove` deletes that entry too. |
| `pm warm` | Prepares AI answers ahead of time. |
| `pm update` | Installs the latest version, adds any new settings to your file, and lists what changed. |
| `pm setup --review` | Steps through new settings, changed defaults, and old names, one at a time. |
| `pm init` | Creates a blank settings file, if you would rather fill it in by hand. |
| `pm mcp` | Lets an MCP client run the read-only commands and read what they print. Off unless you pass `--yes-i-understand`. See [docs/AUTOMATION.md](docs/AUTOMATION.md). |
| `pm help` | `pm help all` lists every command, `pm help roles` explains the role sets, and `pm help COMMAND` shows one command. |

Files are Markdown. The screen gets text instead: headings, lined-up tables, and a link on every Jira issue, Confluence page, and SharePoint file. The name is the link. PowerShell, CMD, Windows Terminal, VS Code, and most Mac and Linux terminals open it from that name, with no address printed beside it. A pipe and `--plain` show the address after the name, like `APS-10 <https://…/browse/APS-10>`. A table wider than the window becomes one labelled line per cell. `FORCE_HYPERLINK=1` or `0` overrides the guess about clickable links.

`pm` and `pm help` list the commands for your role, when the settings file has one. `pm help all` lists every command. `pm <command> -h` shows how to run that command, including the required words and the flags. `pm help roles` explains the sets. `--advanced` is the same complete page.

### Options on most commands

These work on every command except `pm init`, `pm setup`, `pm update`, and
`pm help`.

| Option | What it does |
|---|---|
| `--product IP`, `--workstream SDX` | Only look at these. |
| `--cached` | Reuse earlier results, even old ones. Handy when you are offline. |
| `--refresh` | Ignore earlier results and fetch everything again. |
| `--out FOLDER` | Save this run's files in a different folder. |
| `--plain` | No colours, symbols, or clickable links. Tables become one labelled line per cell. Setting the `NO_COLOR` environment variable does the same. |
| `--config FILE` | Use a different settings file. The flag can go before or after the command name. Pass it once. |

`pm init` and `pm setup` take `--path FILE` instead of `--config`. On
`pm setup`, `--product` and `--workstream` choose the Confluence folder to
set with `--section confluence`. `pm update` takes `--config FILE`.

---

## Safety: what pm-tools changes

- It only changes Jira when you ask it to (`pm do`, `pm refine --apply`,
  `pm inbox create`, and a few similar commands). Each one shows you the
  exact change and asks before it writes. `--dry-run` shows the change and
  stops.
- Every change it makes is recorded in `~/.pm-tools/write-log.jsonl`.
- Scheduled commands never change Jira.
- Reports are sent to Confluence or Teams only when you confirm.
- Check model destinations and sharing permissions. External clients may receive tool results through
  `pm mcp`, which is off unless you turn it on
  (see [docs/AUTOMATION.md](docs/AUTOMATION.md)).

---

## Where your files are

| What | Where |
|---|---|
| Your settings | `~/.pm-tools/config.yaml` |
| Reports and other output | `~/.pm-tools/out` (change it with `output.directory`) |
| Local knowledge | `~/.pm-tools/knowledge.sqlite` |
| Remembered results | `~/.pm-tools/cache` |
| Record of Jira changes | `~/.pm-tools/write-log.jsonl` |
| This morning's numbered list | `~/.pm-tools/today.json` |
| Scheduled jobs | `~/.pm-tools/schedule.json` and `schedule.cron` |
| Snooze decisions, notes, and meeting memory | `~/.pm-tools/decisions.json`, `inbox.json`, and `briefs/` |

`state.local_path` moves local state. Keep personal memory private. A synced `state.shared_path` can expose the inbox, snooze decisions and meeting memory to everyone with folder access. Use it only with explicit authorization for all included content.

pm-tools looks for settings in this order and uses the first it finds:
`--config FILE`, the `PM_CONFIG` environment variable, `config.yaml` in the
folder you are in, `~/.pm-tools/config.yaml`, then the `config.yaml`
shipped with pm-tools. `pm update` edits only `--config FILE`, `PM_CONFIG`,
or `~/.pm-tools/config.yaml`.

---

## Updating

```text
pm update
```

This installs the latest version, then adds every setting the new version
ships that your file does not have yet, each with its default and its
comment. Your existing settings and comments are kept. A block that needs
your own details, such as SharePoint's tenant id, is listed rather than
added. `pm update --dry-run` shows what would change without changing
anything.

`pm update` then lists what you may want to look at:

- the settings it added
- shipped defaults that changed since you last reviewed, and whether your
  file still has the old default or a value you chose
- old names that still work, such as `confluence.root_title`
- settings this version no longer reads

To go through that list one item at a time, run:

```text
pm setup --review
```

For each item, Enter keeps what the file has, `d` takes the new default,
or you can type a value. A new block of several settings is one question.
`q` stops and saves the answers so far. Every answer is checked before it
is kept. `pm setup --review --all` steps through every setting, not only
the changes.

`pm update` and `pm setup --review` keep a small record of the defaults you
have seen next to your config (`config.reviewed.json`). That is how a
default that changed is told apart from a value you chose. Delete it to
review every change again.

---

## When something is not right

- **Start with `pm doctor`.** It checks each part and names the fix.
- **A workstream shows too few or too many tickets.** Run
  `pm workstreams check`. The Component name must match Jira exactly.
- **Story points or start dates are ignored.** Your Jira may store them in
  a different field. Run `pm doctor --discover-fields` to find the right
  one, or `pm doctor --discover-fields --yes` to fill in blank fields.
- **A model command is slow or gives empty answers.** Run `pm doctor` to
  check the model is reachable, then try `pm warm` or a smaller model.
- **`pm -h` shows an older program called "Product Manager Helper".** An
  earlier tool is installed with the same command name. On Windows, run
  `python -m pip uninstall -y pm-helper` and open a new PowerShell window.
  `pm-tools -h` always runs this program.

Keep in mind:

- `pm lint` and `pm ready` follow fixed rules, so their results are exact.
  Anything written by the AI model is a suggestion. Read it before you act
  on it.
- A ticket can appear in two workstreams if its Component differs from its
  Epic's. That is on purpose, so nothing goes missing. `pm coverage` lists
  these tickets, and `membership.child_component_wins: true` makes each
  ticket count only once.

---

## More reading

- [docs/START.md](docs/START.md): the five commands to begin with.
- [docs/EVERYDAY.md](docs/EVERYDAY.md): everyday commands and report windows.
- [docs/roles/README.md](docs/roles/README.md): typical commands for each role, with examples.
- [docs/JOURNEYS.md](docs/JOURNEYS.md): a week for each role, and why the reports differ.
- [docs/ROLE_REPORTS_PLAN.md](docs/ROLE_REPORTS_PLAN.md): the earlier role-report design, and what 0.14.0 changed.
- [docs/DEPTH.md](docs/DEPTH.md): going further.
- [docs/AUTOMATION.md](docs/AUTOMATION.md): scheduling, scripts, and Power Automate.
- [docs/CUSTOMISING.md](docs/CUSTOMISING.md): changing the wording sent to
  the AI model, and the searches sent to Jira and Confluence.
- [INSTALL.md](INSTALL.md): installation in more detail.
- [CHANGELOG.md](CHANGELOG.md): what changed in each release.

---

## For developers

To work on pm-tools itself, clone the repository and install it in editable
mode:

```bash
pip install -e .
```

Run the tests (no Jira, model, or network needed):

```bash
python -m unittest discover -s tests
```

`pm update` does not upgrade an editable install. Pull the repository
yourself.
