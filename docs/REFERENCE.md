# Commands and settings

[Guide index](README.md) · [First session](START.md) · [Install and update](../INSTALL.md)

[Products](#products-and-workstreams) · [Confluence](#confluence-optional) · [Knowledge](#search-approved-evidence) · [Commands](#all-commands) · [Storage](#where-your-files-are) · [Troubleshooting](#when-something-is-not-right)

## Open the overview

`pm` and `pm-tools` open a task menu in a private terminal and show help on redirection. Choose **Review my saved overview** or type `pm overview` for a read-only summary. `pm today --guided` opens the role-aware task picker. `pm today` gathers a new list. `pm knowledge resume` lets you select a private question, meeting or reminder. Give a saved name to rerun a question directly.

Use `pm --perspective analyst` once or `pm setup --perspective analyst` to save the optional top-level `perspective` setting. Values are `mixed`, `pm`, `analyst`, `developer`, `service-designer` and `scrum-master`. Use mixed for a shared overview. The setting has no report or collection effect.

Saving a working role follows the active personal settings file, including an existing working-folder `config.yaml` ahead of the home file. Check the path before approving. The completion command reopens the selected file. Report audience, role, credentials and source permissions stay separate. Leave a bundled template untouched. For other setup or migration operations, select the personal file explicitly.

The overview shows up to three distinct next actions. Urgent source recovery takes priority. Identical Doctor commands share one suggestion. A relative store gets a single reminder to use the original folder. See `pm help roles` for coverage, switching and return routes.

## Complete one task

`pm task` offers prioritized choices. Use `pm help tasks` for all identifiers, `pm help planning`, `pm help refinement`, or `pm help meeting` for a specific outcome, and `pm task -h --advanced` for flags. A direct intention keeps supplied selections. In a private terminal missing choices are offered where needed. Redirected input cannot drive a menu.

- `pm task planning --workstream RT` produces the same plan as `pm ready --workstream RT --plan`. `pm task refinement --product JUN --facts` prepares factual worksheets. With authorized local AI, interactive tasks can include draft suggestions unless you choose `--facts`.
- `pm task assignments --period snapshot` shows open work. `pm task issue --workstream RT` lets you select an assignment. `pm task scrum --days 2` shows the two-day view.
- `pm task report --audience leadership --workstream RT --period comparison --format both` writes Markdown and JSON. Use `--format markdown` for the draft alone. `--out` selects a directory. A date or Sprint preserves comparison history.
- `pm task saved` opens the private picker. `pm task drafts` goes directly to reports, briefs, and worksheets. `pm task repair` opens guided Doctor.

[Manage working roles](JOURNEYS.md#choose-your-working-role) with `pm role`. `--once` opens one overview. `--usual` saves `perspective`. Supplying `--starts` or `--ends` creates temporary coverage. One optional `acting_role` string stores the role identifier, local start date, and inclusive end date or `open`. Cancellation writes `none`. No timer runs. `--yes` explicitly approves a fully specified settings change. The setting `role` still selects a default reporting profile.

The report’s companion JSON records local calendar dates. For a default comparison, read `window.comparisons`. Each entry gives the workstream, its previous `start` and `first_look`. A missing previous date is `null`. The single `window.start` is `null` unless every included workstream shares a known start. Partner entries cover only eligible work and omit workstream identifiers. An explicit date or Sprint uses `window.start` and `window.end` directly and omits the comparison list.

For example, a comparison on 2026-12-27 against 2026-12-13 searches Confluence from 2026-12-13 through 2026-12-27. A first look on the same day searches from 2026-12-20 and keeps the previous date empty. Comments use the saved time when available. Current Jira status and outstanding register entries can predate the period. See [Prepare an update](JOURNEYS.md#prepare-an-update) for shared pages and recovery if either file changes.

Use `pm task find` to browse by purpose and `pm task help` for offline help. `pm task settings` shows the current values, six at a time. `pm setup --change audience` changes the usual update audience. The older `role` setting still takes precedence over `audiences.default`. Use `pm coverage --project=APS` to check one Jira space. Unclaimed issues have no matching workstream. A workstream without a product still has its own membership rules.

`pm task overview --product JUN --since 2026-12-01` prepares Product management Markdown. `pm task summary` and `pm overview` read local state. [Return to saved work](JOURNEYS.md#return-to-saved-work) covers filters and versioned copies.

## Review proposals safely

[Personal reviews](EVERYDAY.md#personal-review-or-jira-change) have no Jira operation. In `pm today --json`, a null `preview` means there is no executable proposal. A number identifies a suggestion and grants no permission. Refresh older lists if assignment evidence is missing.

`pm triage --workstream RT` retains numbers for matching proposals. Use the same profile, folder, and scope to apply one. For example, if the displayed number is 7, `pm triage --workstream RT --apply 7 --dry-run` previews it. A stale, replaced, ambiguous, or attempted selection requires a new review. A queue and a daily list have separate counters.

`pm task action -w RT` opens saved suggestions. For example, if Today shows 18, `pm saved actions 18 -w RT --from-list today --decision later --until 2027-01-15` saves a reminder. Choose a future date. Other choices are `handled`, `dismiss` and `outstanding` without a date. These commands affect personal review only. For a Jira proposal, use the original list and number. A live check precedes the preview and another follows approval.

`pm refine --facts --workstream RT` prepares a worksheet. Earlier unbound worksheets remain readable. Compare them with a new worksheet before applying edits. With several revisions, use the draft picker or supply `--worksheet` with the exact path and a single workstream on `pm refine --apply`. Keep the original reference and headings. Only allowed fields with real values can be proposed. An uncertain or partial send leaves attempted items recorded. Verify the audit and Jira before preparing further changes.

## Advanced setup

For scripts, use `pm setup --project-url https://example.atlassian.net/projects/APP --email user@example.org --token-env JIRA_TOKEN`. Set the variable in your environment. Add `--yes` to approve saving. The settings store only the variable reference.

### Existing setup options

Use [guided sign-in recovery](START.md#restore-sign-in) to replace a saved credential with a verified system store or environment reference. The section flags only fill blanks or starter values.

Interactive `pm setup` and `pm setup --guided` verify the Jira connection before saving. Explicit field edits can fill blanks without verification. Use `pm setup --project APP` to fill a blank project key. Substitute your own key. For individual settings, use `pm setup --section confluence`, `pm setup --section registers`, or [local model setup](../INSTALL.md#local-model).

Use `pm doctor` to identify missing settings and next steps. Project-only checks are narrower. The full check can contact configured sources and ping the selected chat model. `pm doctor --discover-fields` previews Jira fields. Add `--yes` only to fill blank field IDs.

### Keeping your token out of the file

Use [the sign-in guide](START.md#restore-sign-in) for each service. SharePoint and Teams use a matching environment variable. They have no live sign-in test here. Prefer **Check, replace, or remove a sign-in** under **Manage settings and connections**. `pm signin` offers verification, replacement, approved migration from a file and removal of stored entries. A `${STORE:…}` reference belongs to this settings path, service, account and destination. Moving a profile or changing those fields can require a new sign-in. Never copy a reference between services. Unlock the operating system store or use a variable. Secret flags `--token` and `--model-api-key` are refused. Use `--token-env` or `--model-api-key-env` with a name only. Keep environment references for approved automation and integrations without interactive sign-in. Protect the settings file itself against edits that change destinations.

Any setting can read its value from your computer's environment instead of
the file. Write it like this:

```yaml
api_token: "${ENV:JIRA_TOKEN}"
```

pm-tools then reads the token from an environment variable named
`JIRA_TOKEN`.

---

## Products and workstreams

These examples use Juniper, a fictional product with a Routing workstream in the APP project. Substitute your own names and keys. The fragments illustrate individual settings. Keep each top-level section unique.

`pm setup --guided` supports components and existing label or field membership. On the first workstream you can choose a Jira label in place of components. This applies across the file. Check the open issue count in setup, then run `pm workstreams check` to investigate scope. Field membership needs the field configured first. Use `pm assess` for project coverage independent of these groupings.

pm-tools groups your work in two levels:

- A **product** is something you are responsible for, for example
  "Juniper".
- A **workstream** is a team or an area of work inside a product, for
  example "Routing".

With component membership, a workstream is found in Jira by its **Component**. That is the Component
field on your Epics. Anything under an Epic with that Component belongs to
that workstream, and so does any ticket that carries the Component itself.
You do not have to add the Component to every Story or Sub-task.

In the settings file it looks like this:

```yaml
products:
  - name: "Juniper"
    abbrev: "JUN"

workstreams:
  - name: "Routing"
    abbrev: "RT"
    product: "JUN"
    components: ["Routing"]
```

The `abbrev` is a short name you can type instead of the full one.

You can add and remove them without editing the file by hand:

```text
pm products add --name "Juniper" --abbrev JUN
pm workstreams add --name "Intake" --abbrev IN --components "Intake" --product JUN
pm workstreams remove IN
```

Then check Jira agrees:

```text
pm workstreams check
```

It tells you if a Component name is misspelt, suggests the closest match,
and shows how many tickets each workstream will see.

### Looking at just one product or workstream

Where supported, narrow the selection with `--product` or `--workstream`.

```text
pm today --product JUN
pm lint --workstream RT
pm report -p JUN -w RT,IN
```

You can use the short name or the full name, in any capitals.

---

## Confluence (optional)

pm-tools can include Confluence pages that changed during the week in your
report, and it can follow your decision logs, risk registers, and
architecture decision records (ADRs).

Choose **Connect a Confluence page or folder** in guided setup. Confirm the approved site before reusing your Jira sign-in. Setup and guided Doctor accept full browser addresses containing `/wiki/spaces/APP/pages/123`, `/wiki/spaces/APP/folder/456` or `/wiki/spaces/APP/folders/456`. Use your own space and number. Open short sharing links in the browser first. pm-tools checks that the item matches the link before offering to save it.

If the account check fails, the page or folder has not been requested. Check your Confluence access on that site. If the page or folder check fails, open that item in the browser with the same account. Choose **1** to retry the failed check or **2** to enter a different link when offered. An HTTP code is the number the server returned. If you need help, share the failed step and code. Keep your token private.

On Confluence Cloud the link check reads the page or folder details, verifies the space and checks its location in the tree. It does not copy the page text or comments into local search. You can keep existing links, including folders saved by number.

For manual settings use an approved variable in `confluence.api_token`. Then
tell pm-tools where each team keeps its pages. There are two common
layouts.

**Each workstream has its own space.** Give the workstream the space key:

```yaml
workstreams:
  - name: "Routing"
    abbrev: "RT"
    components: ["Routing"]
    confluence_space: "RT"
```

**Several teams share one space, and each team has its own team page.**
Under your team page are pages or folders for your products, and inside
those, pages or folders for workstreams. Say which space you use and the
title of your team page:

```yaml
confluence:
  space: "Juniper delivery"                          # the space name or its key
  team_page: "Juniper team"
```

That is often all you need. pm-tools looks under your team page for a page
or folder whose title matches each product and workstream, by its name or
its short name. For example, a folder called "Routing (RT)" is
used for a product named "Routing" or with the short name
`RT`. Other teams' pages in the same space are left out.

When a folder's title does not match, name it on the product or workstream:

```yaml
products:
  - name: "Juniper"
    abbrev: "JUN"
    confluence_page: "Juniper Home"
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
    name: "RT risks"
    title: "Risks"          # the title of the register page or folder
    product: JUN
```

- `under` names the folder to look in, when you need to. Without it, pm-tools looks in the
  register's own workstream or product folder first, then directly under
  your team page, so check the resolved identity in Doctor. Prefer page IDs. `under` can
  also name a page elsewhere in the space, for a register shared by several
  teams.
- `product` or `workstream` says where the register appears in the report.
  Leave both off to show it at the top, for the whole portfolio.
- `page_id` can be used instead of `title` and `under`.
- `title` needs a space: the register's own `space:` key, or
  `confluence.space`.

If you keep one shared list for every product, label each entry in
Confluence with the product or workstream short name (for example `RT`),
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

**SharePoint has two separate paths.** Optional direct access uses configured Microsoft Graph credentials for operational pages. It does not populate the knowledge snapshot. A locally synchronized library can be an approved file root. Check [provider behaviour](FILES.md#windows-folder-validation) before relying on it.

## Search approved evidence

Only collect content you are authorized to retain locally. Check your configured projects, Confluence spaces, page trees and registers first. A Jira project alone is enough. No model is needed.

- To include local, LAN or synchronized documents, use `pm knowledge add-folder`. Read [folder permissions and formats](FILES.md) before approval.
- To keep the snapshot current, opt into [scheduled refresh](AUTOMATION.md#knowledge-refresh). Check readiness on `pm today`.
- For a private investigation, run `pm knowledge ask "Juniper" --save routing`. Resume with `pm knowledge resume routing` or check an original citation with `pm knowledge resume routing --inspect 1`. Resume runs a new lexical search by default. Use `--context` for a personal clarification and `--save` with a new name to keep it. Remove a question or meeting selection with `pm knowledge forget routing --yes`.

```text
pm knowledge sync
pm knowledge status
pm knowledge status --source jira --details
pm knowledge ask "What changed for APP-17, and when?"
pm knowledge ask "Which risks threaten the rollout?" --product Juniper --json
pm knowledge ask "Which policy applies to Juniper?" --as-of 2025-04-01
pm knowledge search "capacity decision"
pm knowledge search "capacity" --project APP --limit 5 --offset 5
pm knowledge show REFERENCE
```

For a failed Confluence scan, `pm knowledge status --source confluence` reads the [saved diagnostic](REFRESH.md#read-knowledge-status) without contacting the service. In JSON, `coverage.confluence.operation` identifies the failed read and `coverage.confluence.http_status` gives the numeric HTTP error or redirect status when available. Jira uses the same optional fields under `coverage.jira`. A new attempt clears the previous diagnostic. A skipped check preserves it.

For [inventory and changes](REFRESH.md#read-the-counts), use `pm knowledge status --details --json`. Collection sync and refresh accept the same options. Under `coverage.jira` and `coverage.confluence`, `by_type` and `indexed_by_type` give saved and indexed counts. An absent type in these maps has zero records. `searchable` gives the eligible total. `last_run` records progress, duration in milliseconds, HTTP attempts and retries. If a full check follows an incremental check in one command, the result keeps the incremental phase in `earlier_phase`.

When available, `previous_verified` holds the previous completed counts and `changes` counts new, updated and unchanged records by type. Only a completed comparison includes `no_longer_observed`. Older checkpoints can lack attempt or comparison data. With `--details`, `database_bytes` covers all sources and `breakdown` gives eligible group and time counts. These reports require no extra service requests.

Ask quotes the selected records and flags gaps, proposals and possible conflicts. Match each numbered observation to its source below. Check the original before acting. Use a specific name or Jira key. Add `--context "Juniper"` to clarify a missing subject or flag a correction for this question. Context cannot override an approved decision. Your shell may keep command history.

Suppose a record says “SDX was renamed to P2P.” Ask “What was SDX renamed to?” or “Are P2P and SDX the same thing?” to see the documented change. Check current product documentation before using the names interchangeably. The change alone cannot confirm a reverse rename or that SDX stands for P2P. A checklist that mentions P2P adds no proof of either claim.

“Was P2P previously known by the name SDX?” and “Is P2P what SDX became?” both ask about the same change. If the page calls that change a myth, rejects it or only proposes it, you may still see the passage. A rejected claim leaves both directions unconfirmed.

The checks recognize common wording and nearby cautions. They can miss qualifications farther away. If the answer is unclear, ask “What was SDX renamed to?” and check the surrounding text in the original before relying on it.

Ask uses the local snapshot without an automatic refresh. It follows explicit renames, abbreviations, Jira blockers and replacement decisions. It can compare a measured value with a matching target. Paraphrases, competing rules and indirect connections can still be missed. It shows up to five records by default. Narrow a broad question or use `--limit 10` for more. `--as-of` compares decision effective dates using retained evidence. It cannot reconstruct a past snapshot.

**Choosing how to search**

- **Lexical** uses words and explicit links. Use `pm knowledge ask "What changed for APP-17?" --lexical` to prevent all model calls.
- **Hybrid** adds matches based on meaning. It sends the question and scoped titles and passages to a local embedding server. Check its access, logging and retention settings first. Use `--hybrid` to authorize one question.
- For automatic hybrid search, choose **E** in `pm setup --section model` and follow [embedding setup](../INSTALL.md#embedding-search). This sets `classification.endpoint` and `classification.model`. Enable the following only with explicit permission.

```yaml
knowledge:
  allow_embeddings: true
```

Ask reports the retrieval mode and warns when it falls back to lexical search. JSON includes `retrieval` and `fallback`. The first hybrid query can take time. The unencrypted snapshot retains passage vectors until evidence changes or is removed. Use a distinct model ID when changing weights. Only an explicit save retains your question, optional context, filters and citation references. Private selections stay under local state until removed separately. Question vectors are never saved.

Separately, `--assist` can send the question alone to an approved local chat model for alternate terms after a miss. It cannot be combined with `--lexical`. Answers use source extracts and deterministic comparisons. [Generated synthesis is deferred](decisions/0003-hybrid-knowledge.md).

Selected extracts show source wording. Related evidence and semantic leads can help narrow a question even when they cannot establish the requested fact. Check the source before relying on an interpretation.

Replace `REFERENCE` with the reference printed below a match. Search matches all words anywhere in one record, shows five matches by default and accepts a limit of 1 to 50. Ask, search and show also accept `--source jira`, `--source confluence`, `--source files`, `--product` and `--workstream`. Filters must match the same configured scope. A project hit can lack product membership. Use `--json` for structured results with progress on standard error. **Show with JSON includes the original retained content.** Protect redirected output as carefully as the source.

[Knowledge status](REFRESH.md#read-knowledge-status) shows the last recorded refresh, source checks in UTC, and recovery options. Add `--details` to status for scan counts, elapsed time, and verification deadlines. Use `--source files` to inspect folder coverage. Status reads local state. It does not retry collection.

Sync reads up to 20 inventory pages per source per run, plus comments and selected history. [New folders](FILES.md#file-count-and-size) continue in batches until verified or stopped unless you set a budget. Change the budget with `--pages` or choose one source with `--source`. Choose **Continue unfinished checks only** in [Refresh information](REFRESH.md) or use `pm knowledge sync --continue` after a cap, cancellation or temporary failure. Ordinary sync also refreshes completed sources. A skipped source received no new check. Check settings and permissions after access errors. For an expired unfinished scan, resolve the reported cause and choose **Verify a source** in `pm doctor --guided`. Review the scope before approving a fresh check. An incomplete sync exits unsuccessfully. After completion, sync again to refresh.

- **Coverage** counts observations on committed pages. Scanned includes unique retrieved records, duplicates and exclusions. Retrieved includes reused records and equals committed. Indexed plus unindexed equals committed. Empty counts records without extractable body text. These can still match titles or metadata (metadata_only). Show can inspect retained records by exact reference even without searchable text. Unsupported types, out-of-scope documents and filtered changes count as exclusions. Failed counts a failed attempt. Uncommitted counts a returned batch rolled back before saving. A request that failed partway can leave the number of unseen records unknown.
- **Confluence Cloud** counts a starting page and the pages under it. A starting folder limits the search to pages below it. A whole space scan checks pages and then blog posts. Each list can take several batches. A saved position lets the next run pick up the right list. Direct comments include comments at the bottom and comments on selected text. Replies are outside the scan.
- **Limits** include selected Jira changes such as status, parent and components. Embedded content and formatting can be lost. A complete scan covers visible responses only. Check the original link before relying on status, authority or applicability. A replaced revision can become unavailable.
- **Refresh** checks visibility separately from content. Results flag Jira descriptions reused by update time and Confluence storage reused by version. Rendered text needs a fresh read. Missing metadata stays unknown. Incomplete Jira membership, including a parent expansion limit, withholds Jira results until resolved. Follow the coverage message and repeat sync.
- **Access** is checked during collection. Offline search cannot detect later permission changes. It withholds pending changes, failed sources, sources with changed settings and copies older than 24 hours from the start of verification. During a new folder scan, search can recheck individual matches from a still-current verified index. Run sync before sensitive use. Only a completed scan removes records absent from its scope. Removal from this snapshot does not prove source deletion.
- **Removal** uses `pm knowledge purge --source confluence --yes` for one source or `pm knowledge purge --yes` for all sources. This clears local knowledge, indexes and checkpoints, including withheld data. It leaves the source, personal notes, experimental stores, exports and backups untouched. Purge promptly if retention authority changes. Keep the database in a private local folder. It is unencrypted.

## The AI model

Start without inference. Use `pm report --facts` or `pm brief --for Board --facts` to skip drafting and page summaries. With a topic, add `--lexical` to skip embeddings too. Optional drafting stops after a failure and labels the factual fallback. Verify earlier drafts.

For writing assistance, use [local model setup](../INSTALL.md#local-model). Chat can help draft titles, review criteria, summarize pages, prepare release notes, or suggest an inbox filing. Keep private notes off any unapproved server. `pm ready --deep` reports suggestions separately from the rule-based verdict. Knowledge comparisons remain deterministic under [ADR 0003](decisions/0003-hybrid-knowledge.md).

### Making it faster

`pm warm` prepares selected drafts ahead of time. It can take substantial memory and disk space. Only use it after checking source and model permissions. [Knowledge refresh](AUTOMATION.md#knowledge-refresh) maintains a separate evidence snapshot.

## All commands

**Everyday**

| Command | What it does |
|---|---|
| `pm` or `pm task` | Choose a professional outcome and complete it in this invocation. |
| `pm overview` | Read the saved summary. `pm task overview` prepares a new delivery report. |
| `pm preferences --learning off` | Hide commands for this profile. Use `pm preferences --learning on` to show them again. The default is on. |
| `pm maintenance settings` | Inspect the selected profile, personal files and inbox before or after Jira setup. |
| `pm signin` | Check a sign-in or move it out of the file. |
| `pm saved list` | Find saved work. Use `pm saved notes`, `pm saved actions` or `pm saved drafts` to list one kind. Run `pm saved drafts` before `pm saved open 1` or `pm saved send 1`. Repeat the filters. Include the displayed `--revision` for an exact selection across sessions. A changed list requires fresh selection. [Incomplete saves](JOURNEYS.md#prepare-an-update) stay private. Distribution requires separate review. |
| `pm sprints` | Check active Sprints for the selected work. |
| `pm maintenance status` | List pending checks. Use `pm maintenance settings` to inspect settings and `pm maintenance -h --advanced` for individual operations. |
| `pm role` | Try a working role, set a default, cover a colleague, or return early. |
| `pm today` | Your morning screen. [Current matters](EVERYDAY.md#current-matters) are read only. `--all` includes private follow-up text, details, mentions and new bugs. |
| `pm changes` | Compare the current selection with its own last catch-up. A partial report leaves the comparison unchanged. `--since` and `--sprint` do not move that memory. |
| `pm do 17` or `pm today --do 17` | Recheck a number from Today in this profile after a successful check. Add `--dry-run` for preview only. A changed proposal gets a fresh number. Gaps are normal. |
| `pm show KEY` | One ticket on screen. |
| `pm note "..."` | Saves a quick note for later. |
| `pm inbox` | Lists active notes without inference. Use `pm inbox --suggest` for model drafts. `edit`, `create`, and `drop` tidy them, turn them into Jira tickets, or throw them away. |
| `pm triage` | Review retrieved issues, personal suggestions, and proposed changes. |
| `pm daily` | What moved since yesterday, and work in progress. |
| `pm me` | Your open tickets. [Sprint summaries](EVERYDAY.md#check-assignments-and-blockers) use the selected projects and inclusive UTC dates. Choose `--sprint 138`, `--sprint "ALT Sprint 138"` or `--sprint id:905`. The terminal and file flag incomplete open and completed searches separately. Each search respects `jira.max_results` before local date filtering. If all required searches fail without usable findings, the command exits with a nonzero status and leaves the report untouched. |

**Backlog quality**

| Command | What it does |
|---|---|
| `pm knowledge status` | [Collect, check, ask about, search, inspect or remove local evidence](#search-approved-evidence). |
| `pm assess` | Scans all open issues in the Jira project, even outside workstreams. Prints a brief summary and writes a Markdown report to the output folder. By default it reads the projects your workstreams use, then `jira.project`; `--project APP,OPS` chooses them. Completed and excluded issues are counted separately, and an incomplete inventory is reported explicitly. |
| `pm lint` | Checks every ticket against simple rules: estimate, parent, dates, acceptance criteria, stalled work. |
| `pm ready` | Pass or fail per ticket against your team's ready rules. `--plan` groups that by Epic for planning. `--deep` also lists the AI model's suggestions on titles and criteria; they never change the pass or fail. |
| `pm refine` | Explains unmet readiness criteria and saves an editable worksheet. `--apply` verifies current membership and fields before preview and approval. |
| `pm review` | Deprecated, and will be removed. It still asks the AI model which titles are unclear and which acceptance criteria are incomplete. With `--apply` it is `pm refine --apply`. |
| `pm coverage` | Open tickets no workstream owns, tickets two workstreams both claim, and Components nobody uses. |

**Reporting**

| Command | What it does |
|---|---|
| `pm report` | The update for your role. Product management opens on what needs attention. Analyst, developer, and service designer each get a different report. [Leadership updates](EVERYDAY.md#director-update) show current commitments and optional reviewed decision evidence. Check partner content and permission before distribution. `--audience` overrides the role for one run. `--sources full` adds the source tables. |
| `pm brief --for "NAME"` | Meeting preparation for one group. Add `--topic "Juniper" --note 7` for [private preparation](EVERYDAY.md#private-meeting-preparation). `--debrief notes.md` turns your meeting notes into decisions and actions. |
| `pm metrics` | How much the team finishes each week, in issues and story points, how long work takes, and a projected finish. The projection is the mean date plus or minus days, and the same window in sprints, labelled with its fiscal quarter, for example `20 Jan 2027 ± 21 d (F27-Q4) · 4.1 ± 1.5 sprints`. It appears once three issues finish in the window. `metrics.year_end` sets the fiscal year-end (default `03-31`). `pm metrics --sprint` is the Sprint review. |
| `pm release-notes` | Finished work since a date (`--since`) or in a release (`--version`). |
| `pm publish FILE` | Previews a reviewed file for Confluence or a compatible text webhook. [Delivery and retirement limits](EVERYDAY.md#check-delivery). |

**Discovery (experimental)**

| Command | What it does |
|---|---|
| `pm discover` | Authorized source collection and offline evidence search. Semantic experiments are frozen and results are unverified. See [docs/DISCOVER.md](DISCOVER.md). |

**Setup and upkeep**

| Command | What it does |
|---|---|
| `pm setup --guided` | Connect Jira and optionally continue through assessment, grouping and Today. |
| `pm doctor` | Check configured services and read the suggested fixes. |
| `pm products` | Lists, adds, removes, or checks products. |
| `pm workstreams` | Lists, adds, removes, or checks workstreams. |
| `pm schedule` | Records read-only source commands. Knowledge refresh defaults to every 12 hours. Optional adaptive checks can run more often. Other commands use `--at 08:30` on weekdays, or `--weekly fri@16:00`. Elsewhere it writes a `schedule.cron` snippet to install with `crontab`. On Windows it registers a Task Scheduler entry under `pm\`, and says why if that fails. `pm schedule remove` deletes that entry too. |
| `pm warm` | Prepares AI answers ahead of time. |
| `pm update` | Choose a release, main or a named branch. Use `--details` for package and setting details or `--config-only` to update settings alone. See [approval and rollback](../INSTALL.md#update-an-existing-installation). |
| `pm setup --review` | Steps through new settings, changed defaults, and old names, one at a time. |
| `pm init` | Copies a starter template, if you would rather fill it in by hand. |
| `pm mcp` | Lets an MCP client run the read-only commands and read what they print. Off unless you pass `--yes-i-understand`. See [docs/AUTOMATION.md](AUTOMATION.md). |
| `pm help` | `pm help all` lists every command, `pm help roles` explains the role sets, and `pm help COMMAND` shows one command. |

Files are Markdown. The screen gets text instead: headings, lined-up tables, and a link on every Jira issue, Confluence page, and SharePoint file. The name is the link. PowerShell, CMD, Windows Terminal, VS Code, and most Mac and Linux terminals open it from that name, with no address printed beside it. A pipe and `--plain` show the address after the name, like `APP-10 <https://…/browse/APP-10>`. A table wider than the window becomes one labelled line per cell. `FORCE_HYPERLINK=1` or `0` overrides the guess about clickable links.

Use `pm help` for orientation, `pm help all` for every command and `pm help roles` for role sets. `pm today -h` shows common usage. `pm today -h --advanced` shows complete syntax.

### Options on most commands

Check `pm help COMMAND` for the options on that command. Some commands use only a subset. For example, `pm knowledge sync` uses `--source`. For lookup, project, product and workstream filter indexed evidence. With sync, a product or workstream requests current Jira extracts only.

| Option | What it does |
|---|---|
| `--product JUN`, `--workstream RT` | Limit supported views to these scopes. Use `--project APP` for a project where supported. |
| `--cached` | Prefer cached operational results. Missing entries can still fail. This cannot extend knowledge verification. |
| `--refresh` | Ignore earlier results and fetch everything again. |
| `--out FOLDER` | Save this run's files in a different folder. |
| `--plain` | No colours, symbols, or clickable links. Tables become one labelled line per cell. Setting the `NO_COLOR` environment variable does the same. |
| `--config FILE` | Use a different settings file. The flag can go before or after the command name. Pass it once. |

Use `--path FILE` to create personal settings with `pm init` or `pm setup`. On
`pm setup`, `--product` and `--workstream` choose the Confluence folder to
set with `--section confluence`. `pm update` takes `--config FILE`.

---

## What pm-tools changes

- It only changes Jira when you ask it to (a numbered action, `pm refine --apply`,
  `pm inbox create`, and a few similar commands). Each one shows you the
  exact change and asks before it writes. `--dry-run` shows the change and
  stops.
- Every change it makes is recorded in `~/.pm-tools/write-log.jsonl`.
- Scheduled commands never change Jira.
- Publishing requires approval. Legacy Teams connectors are retired. An accepted webhook request may never reach a channel.
- Check model destinations and sharing permissions. External clients may receive tool results through
  `pm mcp`, which is off unless you turn it on
  (see [docs/AUTOMATION.md](AUTOMATION.md)).

---

## Where your files are

| What | Where |
|---|---|
| Your settings | `~/.pm-tools/config.yaml` |
| Reports and other output | `~/.pm-tools/out` (change it with `output.directory`) |
| Local knowledge | `~/.pm-tools/knowledge.sqlite` |
| Remembered results | `~/.pm-tools/cache` |
| Record of Jira writes and delivery attempts | `~/.pm-tools/write-log.jsonl` |
| Triage actions and counter | `~/.pm-tools/triage.json` and `triage.json.numbers` unless `triage.state_file` overrides the path |
| Saved draft references and proposal history | `drafts/` under `state.local_path`, separated by profile |
| Daily actions, counter, and attempted writes | `~/.pm-tools/today.json` and `today.json.numbers`. Keep these with triage, the audit log and the profile’s `action-choices-*` files. |
| Catch-up history | `~/.pm-tools/changes.json` and separate files with suffixes for filtered views |
| Private questions and meetings | `~/.pm-tools/private/saved-NAME.json`. Forget separately after purging evidence. |
| Report comparisons | `report_state.json` and profile variants under the output directory |
| Scheduled jobs | `~/.pm-tools/schedule.json` and `schedule.cron` |
| Snooze decisions, notes, and meeting memory | `~/.pm-tools/decisions.json`, `inbox.json`, and `briefs/` |

Dated outputs use distinct filenames on collision, including `-v2` and later versions. Planning uses `sprint_plan_DATE.md`. The usual report path can refresh an unchanged draft for the same selection after preserving its previous version under `.pm-revisions/`. Assignment and lint views can refresh unchanged files for the same selection. Check the printed path. Keep the originals, counters, and private state together when backing up. Moving or renaming a profile can disconnect references. Existing files stay in place. Protect hidden revisions with the same access and retention rules as the report.

`state.local_path` moves local state such as knowledge, private selections, and catch-up history. Check separate `today.state_file`, `cache.path`, and `output.directory` settings. Keep personal memory private. A synced `state.shared_path` can expose the inbox, snooze decisions and meeting memory to everyone with folder access. Use it only with explicit authorization for all included content.

Relative storage paths are interpreted from the folder where you start the command. Keep the same folder for capture, numbered actions and follow-up. A note or action number can exist in more than one store. When a storage path depends on the working folder, pm withholds operational shortcuts. Return to the original folder, select the same settings, read the item and check its identity before editing. For a profile path that cannot be safely quoted, supply it yourself with `--config`. Changing a storage path does not move existing items.

An explicit settings file is authoritative. If it is missing or invalid, repair the selection before continuing. The selection order is
`--config FILE`, the `PM_CONFIG` environment variable, then automatic discovery of `config.yaml` in the
folder you are in, `~/.pm-tools/config.yaml`, then the `config.yaml`
shipped with pm-tools. `pm update` edits only `--config FILE`, `PM_CONFIG`,
or `~/.pm-tools/config.yaml`.

---

## Locate the current output

Use `pm ready --plan --result-json` or `pm report --facts --json --result-json --out reports`. Capture stdout separately from operational notices on stderr. This mode omits previews and private source details from diagnostics. Review the documents privately for details. A failed readiness threshold can leave a saved file without a success object. Require exit zero and parse the single JSON object. Read the absolute `markdown` path and, for paired reports, `json` from that object. Check `scope`, report `audience`, `limited` and the actual evidence warnings before use. Reject missing results or a failed command. Never reuse an earlier response after failure. Publishing is separate.

For reports, `limited: true` means report source coverage is incomplete. Check the original sources before using the files. A separate notice about optional local knowledge means a local search may miss evidence. You can generate a complete report without a local index. If both conditions apply, stderr shows both notices.

In 0.18.0 a plan shared `ready_report_DATE.md` with readiness. Plans now start with `sprint_plan_DATE.md` to keep those results distinct. Repeated plans and Markdown/JSON pairs can acquire matching revision suffixes such as `-v2`. The original name can still contain earlier work. Migrate fixed-path readers and date globs to the result object before upgrading. An unchanged matching Markdown-only report may move to revision history. Preserve personal edits and check the selected output directory.

## Reviewing an update

Follow [backup and update instructions](../INSTALL.md#update-an-existing-installation) before running `pm update`.

An already-current software selection leaves settings untouched. For a custom profile, use `pm --config FILE update --config-only --dry-run` to preview setting names without showing values or writing changes. Keep the same explicit path when applying them. `pm --config FILE update --config-only` updates the settings format if needed, retains existing values and comments and adds missing defaults.

The summary counts each missing setting or group once, even if a group contains several settings. It separates optional features from problems with existing sources or schedules. The local checks do not test your live Jira connection.

Add `--details` to the update command to see package checksums during installation and the detailed settings report for that run. For example, `pm --config FILE update --config-only --details` applies the settings changes and lists

- the settings it added
- groups it skipped because they need your own information
- shipped defaults that changed since you last reviewed, and whether your
  file still has the old default or a value you chose
- old names that still work, such as `confluence.root_title`
- settings this version no longer reads

To review outstanding choices later, use the same profile. For the default profile, run

```text
pm setup --review
```

For each item, Enter keeps what the file has, `d` takes the new default,
or you can type a value. A new block of several settings is one question.
`q` stops and saves the answers so far. Every answer is checked before it
is kept. `pm setup --review --all` steps through every setting, not only
the changes.

`pm update --config-only` and `pm setup --review` keep a small record of the defaults you
have seen next to your config (`config.reviewed.json`). That is how a
default that changed is told apart from a value you chose. Delete it to
review every change again.

---

## When something is not right

- **Start with `pm doctor --guided`.** Choose Check live access to test connected services.
- **A workstream shows too few or too many tickets.** Run
  `pm workstreams check`. The Component name must match Jira exactly.
- **Story points or start dates are ignored.** Your Jira may store them in
  a different field. Run `pm doctor --discover-fields` to find the right
  one, or `pm doctor --discover-fields --yes` to fill in blank fields.
- **A model command is slow or gives empty answers.** Run `pm doctor` to
  check the selected model. Try a smaller model or `--facts` for reports and briefs. If knowledge is incomplete, check `pm knowledge status` and the [recovery steps](AUTOMATION.md#knowledge-refresh).
- **An earlier command runs.** Check the [command path](../INSTALL.md#install-and-check) before using it.

Keep in mind:

- `pm lint` and `pm ready` apply fixed rules to the issues they can see. Check coverage.
  Anything written by the AI model is a suggestion. Read it before you act
  on it.
- A ticket can appear in two workstreams if its Component differs from its
  Epic's. That is on purpose, so nothing goes missing. `pm coverage` lists
  these tickets, and `membership.child_component_wins: true` makes each
  ticket count only once.
