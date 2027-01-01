# Changelog

## Unreleased

- [Windows OneDrive](docs/FILES.md#check-onedrive-availability-on-windows) locations can be saved for manual availability checks. Guided Doctor counts online-only files without opening documents. These locations stay out of scheduled scans, collection and search.

- [Knowledge reports](docs/REFRESH.md#read-the-counts) separate Jira issues, comments and history from Confluence pages, blog posts and direct comments. Status, sync and refresh show saved and indexed totals, changes since verification and progress on resumed scans. Add `--details` for group counts, recent updates and request totals.

- [Knowledge status](docs/REFRESH.md#read-knowledge-status) explains paused checks by source and groups recovery options by cause. Failed Jira and Confluence reads now show the operation and HTTP status when available. Use `pm knowledge status --details` for counts and verification deadlines.

- [Changes](docs/EVERYDAY.md#read-today-and-changes) shows the comparison period, scope, and limitations before recovery commands. Sprint goals and issue summaries follow the same wrapping conventions as Today.

- [Today](docs/EVERYDAY.md#read-today-and-changes) separates current Jira reads, local verification times, limitations, and recovery options. Review-only lists show one notice above the suggestions. Wrapped titles stay aligned with their issues.

- [Today and Changes](docs/EVERYDAY.md#read-today-and-changes) show coverage first, preserve linked titles, and separate file saves from comparison updates. Today and triage keep self-directed follow-ups as personal reviews. Reassignment stops obsolete requests before sending.

- Under review, [guided tasks](docs/JOURNEYS.md) group work by purpose, retain action numbers across reviews and reopen dated plans, briefs and update pairs. Separate settings control command display, working role and update audience.

- A [workstream update](docs/JOURNEYS.md#prepare-an-update) excludes unrelated and unassigned product documents. Select the whole product to include general material. Prepare a fresh copy if an earlier draft’s workstream scope cannot be verified.

- [Updates](docs/JOURNEYS.md#prepare-an-update) search from each workstream’s comparison date for the selected audience. A change to either saved file during preparation keeps the draft private and preserves the previous comparison.

- Reviewing one workstream retains shared actions in others. Partner updates filter staff and Sprint references. Incomplete saves stay private. Report JSON records the [actual comparison dates](docs/REFERENCE.md#complete-one-task).

- In the [unpublished candidate on `main`](INSTALL.md#development-version-on-main), type `pm` to choose a task, save a note before setup or change settings. `pm overview` opens the earlier read-only summary. Command examples start on. [Choose a task or role](docs/JOURNEYS.md).
- [Move existing tokens out of settings](docs/START.md#restore-sign-in) with approval. Use protected input or an approved environment variable. Commands no longer accept literal secrets as setup flags.
- Check source limitations near the beginning of a draft and see whether AI helped. The installer identifies known downgrades before confirmation.

- Report results with `--result-json` now distinguish incomplete report sources from gaps in optional local knowledge. The `limited` field still describes report coverage alone.

- Current software leaves settings unchanged. Replacement respects the selected profile and temporary Windows PATH. Failed reports can return to setup, credential repair requires a private terminal, and private selections show scope and save time. File result diagnostics omit document previews.

- Choose a release or branch with `pm update`. [Upgrade from 0.18.0](INSTALL.md#update-an-existing-installation) with the new installer.
- Connect through Today in one session. Guided Today runs tasks. Repair missing sign-ins during reads, record commitments directly and verify saved sources immediately. Choose authorized hybrid or lexical investigation and save private work without naming it.
- [Use current output paths](docs/REFERENCE.md#locate-the-current-output) for planning and paired reports with `--result-json`.

- Daily actions recheck Jira before preview and after approval, and block repeat attempts. In a private terminal, use `pm task action` to review a new list. Older lists need refreshing.
- [Level 2 review corrections](docs/LEVEL2.md#independent-review-corrections) cover issue entry, verified Epic ancestry, shared readiness rules, returning to edited worksheets, Sprint dates, draft registration, and scoped guidance.

- [Choose a task](docs/JOURNEYS.md) from `pm task` and use `pm role` to try a role, save a usual role, schedule cover, or return early. The overview stays read-only.
- Planning groups distinct candidates and identifies gaps, dependencies, and limited coverage. Daily Scrum shows movement and discussion points. Refinement uses the same ready agreement and verifies the original issue before approved changes.
- Triage numbers refer to saved proposals. Private selection includes ordinary notes and drafts. Local capture works during credential outages. Separate output revisions preserve earlier work. Review [storage and recovery](docs/REFERENCE.md#where-your-files-are) before applying or distributing anything.

- When all assignment searches fail and there are no usable findings, `pm me` [leaves the saved report unchanged](docs/EVERYDAY.md#check-assignments-and-blockers) and exits unsuccessfully. Partial reports identify failed searches. A repeated page token at the retrieval limit forces a fresh check of that search.

- `pm me` now identifies [incomplete assignment searches](docs/LEVEL2-RECHECK.md#bounded-assignment-searches) in the terminal and saved Markdown, including cached results. The configured limit still applies before UTC date filtering.

- [Second independent review](docs/LEVEL2-RECHECK.md) stops unconfirmed publishing steps, clarifies sprint numbers and Jira IDs, and includes the full last UTC day in assignment summaries. The overview offers at most three next actions. Legacy Teams connectors are retired.

- [Independent review corrections](docs/LEVEL2-CORRECTIONS.md) protect publishing destinations, settings previews, active profiles and saved items. Sprint summaries, blocker markers and recovery guidance follow the selected evidence. The installer checks pipx backend support before replacement.

- Open `pm` for a read-only overview. Choose a [working perspective](docs/roles/README.md) separately from the report audience.
- Connect one project with `pm setup`, assess with `pm assess` and reopen saved work with `pm knowledge resume`. Each task finishes at the shell. [Previous shortcuts](docs/LEVEL2.md#command-inventory).
- Install or replace a reviewed [local wheel](INSTALL.md). Check the target and checksum before making changes. No publication or user-data migration.

## 0.18.0 - 2026-12-17

- Start with a shorter [introduction](README.md) and simpler installation steps. Follow the [guide for your role](docs/roles/README.md) in product management, business analysis, Scrum, development, or service design.
- Use `pm setup --guided` to connect Jira and assess the project right away. Add a workstream by component or label and open Today in the same session. Correct a mistake without repeating unrelated answers. Reopen setup after an interruption to continue from saved steps.
- Use `pm today` to start or resume work. With only a project connected, Today opens the task menu. Estimates remain unverified until the correct Jira field is connected.
- Use `pm doctor --guided` to resolve problems. Missing or empty credential variables open recovery directly in guided sessions. Choose **s** to check an existing sign-in and approve a verified replacement variable.
- [Investigate a decision](docs/INVESTIGATE.md) with live information or authorized local evidence. Follow citations, check gaps, and choose whether to use local AI for search or drafts.

[Upgrade directly from 0.16.0 or 0.17.0](docs/UPGRADE-0.18.md). Back up your work and keep existing settings. Reverify Jira and Confluence scans from 0.16.0. No new migration is needed from 0.17.0.

## 0.17.0 - 2026-12-17

- Start with `pm today` to choose a task, return to a saved investigation, or review a commitment. Guided Doctor helps you repair links, retry related failures together, and set separate reminders.
- Check a current issue, page, or document [during a meeting](docs/REFRESH.md). Routine Jira checks batch requests and compare timestamps consistently. Interrupted scans can resume.
- See incomplete coverage and withheld results. Older indexed copies stay out of answers when access or content is in doubt. Coordinated writes protect notes, daily numbers, settings, and comparison history.
- Review local AI options with `pm setup --section model`. Existing model choices carry forward. New installations start with chat off.

**Upgrading from 0.16.0?** [Back up your work and follow the upgrade steps](docs/UPGRADE-0.17.md). Reverify earlier Jira and Confluence scans before using their evidence. Allow extra time and disk space for the first database open. Check legacy job status and individual reminders in Doctor.

<details>
<summary>More changes since 0.16.0</summary>

### Getting started and everyday work

- M0 through M5 established a local-first direction, guided Jira Cloud setup, project assessment, and more reliable personal workflows. Add workstreams, Confluence pages, and registers progressively. M1.3 independent adoption and workplace validation remain pending.
- Search authorized Jira and Confluence evidence with citations, exact revision checks, and explicit gaps. Hybrid ranking is opt-in. [ADR 0003](docs/decisions/0003-hybrid-knowledge.md) keeps conclusions deterministic.
- Prepare private meetings and audience-specific team and leadership reports. Keep reviewed excerpts, permissions, and publication decisions separate from private notes.
- [PR #126](https://github.com/dstainton/pm-tools/pull/126) added approved file collection, optional knowledge refresh, saved investigations and meetings, dated reminders, and factual preparation. Daily numbers survive interruptions without reuse. Filtered catch-ups preserve the full comparison. Briefs filter leadership material before drafting. Scheduled file scans can recover once from a changed inventory. Improved citations preserve more applicable wording.

### Local inference and upgrades

- New installations start with chat off. `pm setup --section model` checks local servers, offers platform and memory guidance, and separates chat from authorized embedding search. Qwen4 is an option on suitable hardware. Smaller models remain useful. FLM embedding requests use one input at a time.
- Guided setup offers Qwen4 on suitable Lemonade and Ollama installations and excludes BF16 builds from recommendations. Loopback chat ignores environment proxies and automatic credentials. Doctor reports the requested thinking setting. Verify the effective behaviour in the server. Qwen4 drafts and page summaries are cached separately from earlier requests.
- Updates preserve existing choices. Review changed defaults before switching. The chat and page caches now distinguish server and request settings, so the first run may need new calls. Legacy Windows Qwen scripts are historical. See [installation and recovery](INSTALL.md) and [first session](docs/START.md).

### Other command changes

- `pm changes` is the catch-up since you last ran it: decisions still open,
  issues added to or removed from the sprint, new Epics and backlog demand,
  and new or status-changed risks, decision notes, and ADRs. It writes a
  Markdown file and does not ask the model to summarise. The first run uses
  `comments.report_days`. `--since` and `--sprint` do not move the memory,
  which stays on this machine next to `today.json`.
- `pm ready --deep` no longer fails an item on the model's view of its
  title or acceptance criteria. Those reviews are listed under "Model
  suggestions (not part of the verdict)", so the pass or fail, and
  `--fail-under`, rest on the team's rules alone.
- `pm today --json` prints only the actions JSON on standard output.
  Progress, warnings, and the scope line go to standard error.
- `pm mcp` runs the read-only command a client calls and returns its
  output. Each tool takes only the scope options its command accepts.
- `pm brief --since` and `--sprint` no longer move the memory of when you
  last met that audience, the same as `pm report`.
- `pm daily` uses `daily.lookback_days` when `--days` is not given.
- `pm refine --apply` with no `--workstream` applies every worksheet it
  finds and skips workstreams without one, instead of stopping. It also
  reads the newest worksheet, so a draft from an earlier day still applies.
- Overrides of `release_notes.since`, `release_notes.version`,
  `confluence.window`, `registers.descendants`, and `registers.children`
  under `queries:` now take effect.
- `pm schedule` on Windows works from an installed copy: the Task
  Scheduler script now ships with the package. A failed registration says
  why, arguments with spaces stay quoted, and `pm schedule remove` deletes
  the entry.
- `install.ps1` checks the new install with `pm help all`.
- `pm` and `pm help` show each heading once per role. `pm help all` lists
  `pm review` with the backlog commands, and the leadership list includes
  `pm release-notes`.
- `audiences.leadership.max_docs_per_product` is retired. No report read
  it; `pm update` lists it with the other settings this version ignores.
- `pm metrics` shows story points and the fiscal year and quarter. The
  year-end defaults to 31 March (`metrics.year_end: "03-31"`). The fiscal
  year is the year of the next year-end, written F27 for fiscal 2027.
  Quarter 1 starts the next day, and each quarter is three calendar months.
  A quarter is written `F27-Q3`, and a span `F27-Q2–Q3`.
- Metrics and report tables use clearer labels, such as "Completed
  issues/week", "Completed points/week", "Median cycle time (days)",
  "Open issues", "Open points", and "Planned points at start".
- Workstream and product sections of the weekly report add a line such as
  "Story points (current report scope): 21 Done, 34 open; 3 of 18 issues
  unestimated." These are current-status totals, not points completed
  that week.
- New `pm assess` reads every open issue in a Jira project, including
  issues no workstream claims, and writes a short terminal view and a
  Markdown assessment with retrieval completeness, findings, and an
  investigation queue. Completed and excluded work are separate
  approximate counts. Statuses are grouped by Jira category by default;
  `assessment.dispositions` overrides that per status or per project. It
  makes no Jira writes and no model calls.
- The experimental `pm discover` command collected Jira and Confluence
  evidence for configuration proposals. Semantic discovery remains frozen.
  Its candidates cannot establish configuration or ownership.
- With explicit authorization through `knowledge.allow_embeddings`,
  `pm knowledge ask` uses `classification.endpoint` and `classification.model`
  for local passage ranking. Those settings originated in the experimental
  classifier. Use `--lexical` to skip embeddings.
- The earlier Phase 1 and Phase 2 plan and ADR 0001 are historical.
  [ADR 0002](docs/decisions/0002-evidence-first-knowledge.md) superseded
  ADR 0001. [ADR 0003](docs/decisions/0003-hybrid-knowledge.md) governs
  hybrid retrieval and deterministic reasoning. The [roadmap](ROADMAP.md)
  records M0 through M5 acceptance and outstanding validation.
- `docs/CUSTOMISING.md` explains how to override a prompt or query, and
  lists each query's placeholders. The guides, settings comments, and
  help text were corrected against the current commands.
- Landing is the mean date, plus or minus one standard deviation of the
  weekly rate, and the same window in sprints at the open sprint's length.
  When the slow rate is not positive, the report says that date or later.
  The projection stays hidden until three items finish in the window.
- Reports that used to say "no model" now say "no inference model used".
- `pm doctor` prints the command for each warn or FAIL line, and lists
  those commands again at the end. `ok` lines are unchanged. A disabled
  cache says to set `cache.enabled: true` and does not write it.
- `pm setup --section confluence --workstream SDX` (or `--product`) writes
  that folder, or removes `confluence_space` when the key makes the
  workstream read the whole shared space. `--drop-content-type` removes a
  type the site rejected. `--section registers` adds one register, or
  updates the page on an existing one. Each write shows the lines and
  asks once. A pipe needs `--yes`.
- PowerShell and CMD link the reference itself. A Jira key such as
  `APS-4958`, a Confluence page title, and a SharePoint file name are the
  clickable link. The address is not printed beside the name. A pipe and
  `--plain` still show the address after the name.

</details>

## 0.16.0 - 2026-09-29

- `pm update` adds every setting the template has and your file lacks,
  with its default and its comment, even when `config_version` has not
  changed. Before, only keys with a migration were added, so
  `audiences.work` never reached a config written before it existed. Your
  own values, comments, and order are kept. A block that needs your
  details (SharePoint, or Confluence when the file has none) is listed and
  not added. Products, workstreams, and registers are never touched.
- `pm update` then says what changed: the settings it added, shipped
  defaults that changed since your last review (for example `model.name`
  from `qwen-local` to `qwen3:4b`, and the old `~/.pm` paths), old names
  that still work (`confluence.root_title`), and settings this version no
  longer reads (`lint.vague_title_terms`). `--dry-run` shows the same list
  and the diff.
- `pm setup --review` steps through that list. For each item, Enter keeps
  it, `d` takes the new default, or you type a value; `q` stops and saves.
  A new block is one question. Every answer is validated before it is
  kept. `--all` steps through every setting. Outside a terminal it lists
  the items and writes nothing.
- A small record next to the config (`config.reviewed.json`) holds the
  defaults you have reviewed. `pm init` writes it; the first `pm update`
  on an older config writes the record that config implies.
- The template now shows `model.no_think_suffix`, `lint.estimate_types`,
  `membership.by`, `membership.field`, and `scopes.refine_history`, which
  were read but not listed.
- A bad `membership.by` value now names the fix instead of stopping with
  a traceback.

## 0.15.0 - 2026-09-29

- Every Jira issue and Confluence page a report names is a link again.
  0.14.0 left plain text in Needs attention (Epics, decisions, risks,
  ADRs, service pages), blocker lines, `pm me`, `pm brief` (the change
  block's `[APS-10]` tags, Epics, decision pages), `pm ready` (ready items,
  Definition of Done gaps, the plan), `pm metrics` (aging work and the
  Sprint review), `pm release-notes` (issues, Epics, decisions, further
  reading), and the partner report's Input needed. A key the model writes
  without brackets is linked when it is in the material. Partner pages
  still link only when `include_jira_links` or `include_confluence_links`
  is set. `pm review` links the key in the heading instead of "Open in
  Jira".
- The screen is no longer raw Markdown. `pm report` (its preview),
  `brief`, `daily`, `me`, `metrics`, `ready --plan`, and `release-notes`
  print headings, lined-up tables, and bullets. A link is clickable in
  Windows Terminal, VS Code, and Unix terminals. The classic Windows
  console (CMD or PowerShell outside Windows Terminal) and a pipe show the
  address after the name. A table wider than the window, or any table
  under `--plain`, becomes one labelled line per cell. Emoji are dropped
  where the console cannot draw them. Files stay Markdown.
- The classic Windows console gets colour only after it accepts
  virtual-terminal mode, so an old console no longer shows escape codes.
  `pm today`, `triage`, `coverage`, `lint`, and `refine` share that
  detection. `FORCE_HYPERLINK=1` or `0` overrides the guess.

## 0.14.0 - 2026-09-28

- A role chooses the report. Privacy stays separate. `analyst`,
  `developer`, and `service-designer` no longer share one generic file.
  Each profile keeps its own report file and its own last-run memory.
  A missing `role` is still product management. `--audience work` is still
  the generic internal report. `--audience` still wins for one run.
- The product-management report opens with what needs attention, then a
  shorter glance table, then Epic state. Generated Progress and Roadmap
  prose are no longer requested. Definition of Done stays in the settings
  and is printed for Sprint review and planning, not on every weekly file.
  A compact delivery pulse replaces the full metrics appendix. Full tables
  remain `pm metrics`. Landing dates are labelled as projections.
- Default reports keep inline citations. `pm report --sources full` prints
  the source tables.
- The service-designer design-review brief includes changed service
  documentation. Developer briefs elevate ADRs. Analyst briefs elevate
  requirement documents.
- The leadership report puts the Product Goal back under the product
  heading and adds scope-change context to Delivery. A decision is not
  described as a leadership decision unless the register marks it that way.
- The partner table shows status and items complete. A percentage of
  backlog items is off unless `show_backlog_percent` is set. Input needed
  appears only when a partner-visible decision says the partner must act.
- `pm ready --plan` groups ready and not-ready work by Epic and sets it
  beside recent throughput, without choosing a Sprint load.
- `pm metrics --sprint` is a Sprint review: goal, forecast, delivered,
  added, carried in, carried out, completed work, and incomplete work.
- `pm today --all` and the product-management report list blocker links
  for blocked items.
- `pm` and `pm help` are the discovery page, and they follow `role` when
  a settings file can be read. `pm help all` lists every command.
  `pm help <command>` matches `pm <command> -h`, which shows positionals,
  choices, and every flag. `pm help roles` explains the sets.
  `--advanced` is that same complete page.

## 0.13.0 - 2026-09-28

- `role` in the settings file chooses the report shape. `pm` names people.
  `analyst`, `developer`, and `service-designer` share `work`: the same
  detailed report with assignees, comment authors, page editors, and
  decision owners left out. `leadership` stays the short Epic report.
  `partner` stays the page you can send outside the team. `--audience`
  wins for one run, then `role`, then `audiences.default`, then `pm`.
  A file with no `role` behaves as before. The first brief for a meeting
  uses that same resolution. A depth already saved for the meeting stays.
- `pm me` is the open work assigned to the signed-in account, as it stands
  today. It does not call the model and does not move the weekly-report
  memory. `--sprint`, `--since`, `--days`, or `--summary` is what finished
  and what is still open in that window. `--who` names a colleague only
  when the report shape is `pm`.
- `pm`, `pm help`, and `pm -h` list everyday commands with one example.
  `pm help --advanced` lists every command. `pm report -h` lists the usual
  flags, and `pm report -h --advanced` lists every flag.
- `--config` works before the command name as well as after it. Pass it
  once.

## 0.12.1 - 2026-09-28

- `pm report --sprint` finds the open sprint when the board has a long
  history. Jira returns 50 sprints at a time, oldest first, so Sprint 139
  was past the first page and the command said "No open Sprint." The same
  lookup reads every board for the project, not only the first five.

## 0.12.0 - 2026-09-25

- Long commands say what they are doing. A report names each step (Jira,
  Confluence, comments, writing the section), and the same line counts the
  seconds in a terminal. A scheduled run prints the step, then a reminder
  every 15 seconds until it finishes. This covers report, brief, today,
  daily, lint, triage, ready, review, metrics, release notes, warm, and
  coverage, and any model call that would otherwise sit there quietly.
- The weekly report is organised by Epic. Citations are Jira keys and page
  titles. Confluence pages changed in the same window are included, and a
  decision log, risk register, or ADR list can be configured as a register.
- Prompts, queries, and team conventions are configurable. Defaults stay in
  the tool, so an unconfigured install behaves as before. See
  `docs/CUSTOMISING.md`.
- `pm update` installs the new program and then runs the config migration
  in a new process, so the steps that shipped with that program are applied
  on the same run.
- `pm report`, `pm brief`, `pm release-notes`, `pm metrics`, and `pm warm`
  take `--audience pm|leadership|partner`. Each audience has its own file
  and memory. `pages.scope: space` reads every changed page in a workstream
  space; set `pages.scope: labelled` to keep the previous label filter
  (`config_version` 6, applied by `pm update`).
- A product may set `confluence_space`. SharePoint files are listed by title
  in Documentation changed and Sources. `pm warm` runs review, page
  summaries (including changed register entries), the report, then the inbox.
- The shipped model is Ollama at `http://127.0.0.1:11434/v1/chat/completions`
  with `qwen3:4b` (about 2.5 GB). A 32 GB machine is pointed at a 27B
  model when one is being served. An endpoint or name you already set is
  left alone, including the previous llama.cpp default.
- Confluence can live in one space. `confluence.space` and `root_title`
  (or `root_page_id`) name the team page. A product or workstream may set
  `confluence_page` or `confluence_page_id` so reads stay under that folder.
  A register may set `under` when the same title exists in more than one
  folder, and `split: label` to file each entry by the product or workstream
  abbreviation on its labels. A page that matches more than one register is
  listed once: on the workstream, then the product, then the portfolio. A
  workstream `confluence_space` with no page still reads the whole space.
  `pm setup --section confluence` writes the shared space and folder titles
  when they are blank. `pm doctor` checks those folders. `pm products add`
  and `pm workstreams add` take `--confluence-page`. `pm update` does not
  insert these keys.
- Several teams can share one Confluence space. `confluence.team_page` (or
  `team_page_id`) names your team's top page, and `confluence.space` takes
  the space name as well as its key. Under the team page, a page or folder
  whose title names a product or workstream is used without any setting,
  for example "Secure Data Exchange (SDX)"; `confluence_page: false` turns
  that off for one entry. A workstream folder is looked for inside its
  product folder first. `pm report` lists product-folder pages under the
  product and pages in no folder once, as team pages. A register with no
  `under` looks in its own folder, then the product folder, then directly
  under the team page; `under` may name a page elsewhere in the space.
  `confluence.skip` lists pages and folders that are never read, with
  everything inside them. `pm setup` writes `team_page`
  (`--confluence-team-page`; `--confluence-root` still works) and shows the
  folders it found. `pm doctor` shows the space key, the team page, and how
  each folder was found, and warns when a workstream reads the whole shared
  space.
- `pm setup` probes the local servers in `local_models.endpoints`, lists
  the models each one is serving, and recommends one that fits installed
  RAM (`config_version` 7). When none answer, it can install Ollama or
  Lemonade Server after you type `yes`. `model.api_key` is an optional
  bearer token for that server. `pm update` inserts `local_models:` only
  when the block is missing.

## 0.11.0 - 2026-09-24

- `pm setup` fills a blank config one step at a time and will not replace a
  value that is already set. `pm init` remains the hand-edited path.
- `pm today` gives one number per issue. An ended Sprint is an alert, not
  the current Sprint Goal. A suggested due date uses the Sprint end.
  `pm do` says when the numbered list was written.
- `pm today --all` is the triage queue. `pm triage` says so.
- Issue links use the key as the link text. Lint severity is a word.
  `--plain` and `NO_COLOR` drop glyphs and terminal links.
- `pm report` and `pm brief` take `--since` and `--sprint`. A named window
  does not move the last-run memory. Confluence pages use a `pages:` budget
  (`config_version` 5) instead of the 180-character issue detail cap.
- `pm show KEY` prints one issue. `pm mcp` is a read-only stdio server and
  stays off until `--yes-i-understand`.
- Landing dates need three finished items in the window. `pm doctor` keeps
  the status word when a config path is long.

## 0.10.1 - 2026-09-23

- `pm today` shows each Sprint Goal once. Jira's board search returns every
  board whose filter mentions the project, so the same active sprint was
  printed once per board.
- The sprint name is on its own line. Each numbered goal is on its own line,
  and a wrapped line starts under the first word. The indent includes the
  space after the number, so the continuation is not one column short.
- Issue keys on that screen are links when stdout is a terminal. Windows
  Terminal, which hosts PowerShell, opens the Jira issue from the key. A
  pipe stays plain text.

## 0.10.0 - 2026-09-23

- `pm report`, `pm brief`, `pm daily`, and `pm release-notes` read Jira
  comments inside the window that command already uses. The whole thread
  is not kept. `pm report` uses the time of the last report, or 7 days on
  the first run and when an older state file has no timestamp. `pm brief`
  uses the last time that audience was briefed. `pm daily` uses `--days`.
  `pm release-notes` uses `--since`, or the newest few comments when only
  a fixVersion is given. `pm triage` quotes the comment that named you.
- Caps, in the `comments` block: 3 comments per issue, 25 issues per
  workstream, 240 characters each, and 6000 characters of comment text in
  one model section. `comments.enabled: false` turns that fetch off for
  report, brief, daily, and release notes. `pm triage` still reads
  comments so it can notice a mention. `pm lint`, `pm ready`, `pm review`,
  `pm refine`, `pm metrics`, and `pm coverage` stay on the ticket fields
  they already use.
- `config_version` 4. `pm update` inserts the `comments` block when it is
  missing. A value you already set, including `enabled: false`, is not
  replaced.

## 0.9.1 - 2026-09-23

- `pm update` reinstalls a pipx install from git. `pipx upgrade` was leaving
  the old 0.9.0 files in place when the version number did not change, so
  the Teams-webhook fix never reached `pm products`.
- Windows `install.ps1` reinstalls with `pipx install --force` when pm-tools
  is already installed, for the same reason.

## 0.9.0 - 2026-09-23

### Tranche 3

- Windows `install.ps1` runs the `pm.exe` pipx installed, not whatever `pm`
  is first on PATH. An older `pm.exe` in Python's Scripts folder, left by
  `pm-helper`, is removed.
- A `${ENV:VAR}` inside a block with `enabled: false` may be unset. The
  Teams webhook in the template no longer stops `pm products` when
  `PM_TEAMS_WEBHOOK` is not set. Turning Teams on still requires it.
- `pm metrics` classifies Done and in-flight from the project's status
  category, using the status id on the changelog. A workflow named Complete
  or Shipped counts. The old English name lists remain only when the status
  list cannot be loaded. Sprint scope change matches sprint ids, so Sprint
  42 no longer matches Sprint 421.
- Blocked is configuration. `blocked.statuses` and `blocked.labels` match
  exactly. The default is a status named Blocked and a label named blocked.
  `Unblocked` does not count. `pm workstreams check` warns when a configured
  status is not a status on the project.
- `pm triage` treats an `@mention` as the account id on the comment, and
  falls back to a whole-word name match. A link counts as blocked-by only
  in that direction, not when this issue is the one doing the blocking.
- `pm brief` loads risk pages by the Confluence label, not by the word
  "risk" in the title.
- `pm lint` flags a title that is too short or that is only a vague word.
  It no longer flags a clear title because it contains "fix". Acceptance
  criteria count when the field is filled, or the description has an
  acceptance-criteria heading or a Given/When/Then scenario. The word
  "when" on its own does not. Both findings point at `pm review`.
- Model replies are cached under the fetch cache, keyed on the prompt.
  `--cached` and `--refresh` apply. A second `pm inbox` on an unchanged
  inbox does not call the model. `model.total_timeout` caps a whole run.
  A multi-call command prints the call count and an estimate from the
  round trip `pm doctor` last measured.
- `pm warm` fills that cache. It is read-only. `pm schedule add warm --at
  07:00` runs it on the scheduler that already ships. There is no
  background service.

### Config

- User data lives in `~/.pm-tools`: the config, the cache, output files,
  `today.json`, the write log, and `schedule.json`. The Windows setup
  scripts keep llama.cpp and the model files there too. Nothing was
  installed under `~/.pm`, so there is no move.
- `config_version` 3. `pm update` inserts `blocked.statuses`,
  `blocked.labels`, `model.total_timeout`, and `cache.model_ttl_seconds`
  when those keys are missing. A value you already set is not replaced.
  Products and workstreams are left alone.

## 0.8.0 - 2026-09-23

### Tranche 2

- `pm coverage` lists open issues no workstream claims, open issues two or
  more workstreams claim, and Jira components no workstream names. It exits
  1 when unclaimed work exists. `pm schedule add coverage` is allowed.
- `pm today` adds a Sprint Goal risk line when the active sprint has an end
  date: "Sprint ends in N days. Not started: K. Blocked: M." It does not
  name an issue as being on the goal path.
- Optional `product_goal:` on a product. `pm products add --goal` sets it.
  `pm report` and `pm brief` print the sentence under the product heading.
  Empty means the line is omitted. The migration does not add it to existing
  products.
- `ready.blocking_criteria` may include `too-big-for-a-sprint`. It is off
  unless listed. The threshold is `ready.max_points` (default 8). An item
  with no estimate does not also fail that rule.
- `pm ready` calls the result a team working agreement. The pass/fail table
  stays.
- Optional `definition_of_done:` on the config or on a product. `pm report`
  prints it in the Increment section. A line may set `label:`, and then
  `pm ready` warns when a Done item lacks that label. Other lines are
  reminders. There is no `pm done` command.
- `pm metrics --sprint` reports forecast points at the start, points done,
  points added after the start, and items carried in.
- `pm release-notes --since DATE` and `--version NAME` list done issues,
  grouped by product and workstream. The model drafts prose when it is up
  and does not choose the issues. Otherwise the command says the model was
  skipped.
- `pm inbox edit N` corrects the title, workstream, or acceptance criteria
  in `inbox.json` before create. Stored edits win over the model suggestion.

### Config

- `config_version` 2. `pm update` inserts `ready.max_points: 8` when that
  key is missing and leaves the token, products, and workstreams alone.
  A `max_points` you already set is not replaced.

## 0.7.0 - 2026-09-22

### pm-tools

- The package name is `pm-tools`. The daily command is still `pm`. `pm-tools`
  calls the same program.
- First install is `install.ps1` on Windows, or `pipx install` of the GitHub
  repo elsewhere, then `pm init`. The Qwen setup scripts no longer install
  the CLI.
- `pm update` upgrades the installed program, then migrates `~/.pm-tools/config.yaml`.
  It never replaces that file. `config_version: 1` is the shape `pm init`
  writes. There is no migration from older shapes, because this is the first
  install.
- `pm init` on an existing file leaves it alone and points at `pm update`.
  `pm init --force` is the only replace path.

### The first config

- Reports, lint, ready, daily, refine, metrics, and brief files go to
  `output.directory` (`~/.pm-tools/out`), including `report_state.json`.
- `pm daily` replaces `pm standup`. Scopes are `daily_moved` and `daily_wip`.
- Lint says `missing-parent`. The ready criterion is `linked-to-parent`.
- `pm lint --fail-on` and `pm ready --fail-under` exit non-zero. The default
  is still success. `pm schedule add` can pass those flags through.
- Missing config sections are filled in memory. A section of the wrong type
  is named when the file loads.
- `pm doctor` fails when `config_version` is behind the installed template.
  `pm doctor --discover-fields --yes` writes a field ID only when that ID
  is blank.
- `--workstream` and `--product` accept the full name as well as the abbreviation.
- SharePoint search queries escape apostrophes. A Jira 429 waits for
  `Retry-After` and tries once more.
- Commands print UTF-8, so a Windows console on cp1252 does not stop at an
  arrow or a warning mark.
- Help and the README name `--out`, full product and workstream names, and
  what `pm review` and `pm doctor --discover-fields --yes` actually do.
- Stale in-progress items use the last status change when a changelog is
  present. `refactor` and `test` are vague only as a whole title.
- Items that drop out of the weekly report keep their reference tag.
- Confluence search is still the v1 content API.

## 0.6.0 - 2026-09-03

### `pm metrics`

- Deterministic delivery numbers per product and workstream: throughput,
  cycle time (median / 85th percentile), aging WIP, sprint scope change,
  forecast accuracy, and a plain landing date.
- `--weeks` and `--json`. The weekly report appends the same table.

### `pm brief`

- Prep is one page per audience, with memory of the last time you met
  *that* audience. Decisions needed and recent risks sit under each product.
- `--debrief notes.md` extracts decisions and actions. `--apply` creates
  the action tickets after a preview.

### `pm publish` and `pm schedule`

- Confluence and/or Teams, via `publish:` (enable one, the other, or both).
  `pm report --publish` and `pm publish FILE` use the shared write path.
- `pm schedule add` only accepts read-only commands. Windows gets a Task
  Scheduler shim; elsewhere a crontab snippet is written.

## 0.5.0 - 2026-09-03

### Jira writes

- One write path: preview the payload, confirm once (`--yes` skips the
  prompt, `--dry-run` stops after preview), send, append a line to
  `~/.pm-tools/write-log.jsonl`. Nothing on this path runs on a schedule.
- Non-interactive runs (tests, scripts, a missing TTY) must pass `--yes`
  or `--dry-run`. A hang waiting for input is refused.
- `pm do N` now writes after that confirmation.

### Decisions stick

- `pm lint --snooze KEY --until … --why "…"` hides a finding until a date
  (`YYYY-MM-DD`, `14d`, `2w`, or `next-sprint`).
- `pm lint --accept KEY --why "…"` hides it until `--all`.
- `pm lint --assign KEY --to <person> --why "…"` hides it from the default
  lint, lands it in that person's refine queue, and writes the Jira
  assignee. A person, not a role.
- Memory lives in `state.shared_path` when that is set (a synced folder
  so the PM and the BA see the same queues), otherwise `~/.pm-tools`. Cache,
  write-log and `today.json` stay local.

### `pm triage`

- Deterministic "waiting on me" queue, grouped by product, numbered
  actions. `--apply N` uses the shared write path.
- Tunable in `triage:`: unassigned in the Sprint, blocked (status / label
  / blocked-by link), mentions, new bugs, untouched in-sprint work, overdue.

### `pm refine`

- Drafts titles and acceptance criteria (model, batches of 8) and a
  median estimate from closed similar stories. Writes `refine_<ws>_<date>.md`.
- `--apply` parses the file and writes only the fields you left. A deleted
  field is not written.
- `pm review` is a deprecated alias for one release.

### `pm note` / `pm inbox`

- Capture is instant and offline. `pm inbox` lists with a model filing
  suggestion. `pm inbox create N` / `drop N`. Create uses the write path.

### Team project

- A Jira project is the team; components name products and workstreams.
  `pm products check` verifies components in `jira.project`, not a
  one-project-per-product mapping.

## 0.4.0 - 2026-09-03

### Products above workstreams

- New `products:` block. A product is a name, an abbreviation, and optional
  defaults (Jira project, scopes). Each workstream may set `product: <abbrev>`.
  A workstream with no product lands in an implicit Unassigned product, so
  existing configs keep working.
- `pm products` — `list`, `add`, `remove`, `check`. Same comment-preserving
  edit as `pm workstreams`. Removing a product that workstreams still name is
  refused.
- `--product` / `-p` on every config-driven command, and it composes with
  `--workstream`. A typo fails with the list of valid names.
- Workstream `project` now inherits from its product, then `jira.project`.
  Product `scopes:` sit between the global block and the workstream override.
- Weekly report gains a portfolio summary, then a section per product, then
  per workstream. Lint / ready / standup summary tables gain a Product column.
- Bundled template wraps SDX, APS and ITK in product "Integration Platform"
  (`IP`). The product abbrev is not `APS` — that already names a workstream.

### Fetch cache and `pm doctor`

- Jira searches (and approximate counts) are cached under `cache.path`
  (default `~/.pm-tools/cache`) for `cache.ttl_seconds` (default 300). `--cached`
  reuses a hit even if it is stale; `--refresh` ignores the cache. The two
  flags cannot be combined.
- `pm doctor` verifies config, Jira credentials, every project in play,
  custom-field IDs, membership counts (including unclaimed open work), the
  local model (thinking off), and the cache. `--discover-fields` lists
  likely field IDs and prints a YAML snippet; it does not write the file.

### `pm today` and `pm do`

- `pm today` is the habit command: Sprint Goal (when the Agile API is there),
  a capped NEEDS YOU list, movement since yesterday, aging in-progress work,
  and refinement gaps against the team's ready agreement.
- Numbered actions are written to `today.state_file` (default `~/.pm-tools/today.json`).
- `pm do N` prints the exact Jira payload that action would send, then stops.
  Writes are not enabled in this release.

## 0.3.1 - 2026-09-03

### Prompts and sampling for Qwen3.8-27B Q3_K_M

- Report and review prompts rewritten for Qwen3.8 in instruct (non-thinking)
  mode: short numbered rules, a fill-in heading skeleton, and one worked JSON
  example. Format goes last so a 3-bit quant does not lose it.
- Every model call turns thinking off (`chat_template_kwargs.enable_thinking:
  false` plus a `/no_think` prefix). Leftover `<think>` blocks are stripped
  before JSON is parsed.
- Default sampling matches Qwen's instruct profile, with a cooler
  `json_temperature` of 0.2 for `pm review`. `review.batch_size` dropped from
  15 to 8; report material is capped so the prompt stays short.
- `setup-windows-qwen-large.ps1` now downloads Qwen3.8-27B Q3_K_M and starts
  llama.cpp with `--jinja --reasoning-budget 0`. The small-model script uses
  the same thinking-off flags.

## 0.3.0 - 2026-09-03

### Jira Cloud search API (breaking, upstream)

- Every Jira fetch now uses `/rest/api/3/search/jql` with `nextPageToken`
  paging. Atlassian has removed the `/rest/api/3/search` endpoint the previous
  versions called, so no command worked against a live Jira Cloud site.
- Item fetches page instead of stopping at `max_results`. `jira.max_results` is
  now the cap on how much one query pulls back, with `jira.page_size` per
  request.
- Searches are sent as POST, so a long generated query cannot exceed the URL
  length limit.
- Added `approximate-count`, `myself`, project component and per-issue changelog
  calls, used by `pm workstreams check`.

### Workstreams without JQL

- A workstream is now `name`, `abbrev` and `components`. `jira.project` names the
  project once for all of them.
- Membership is resolved from Jira in two parts: an issue's **own** Component,
  and inheritance from its parent. This adds cases the previous `parentEpic`
  scope missed — a Story tagged directly under an Epic belonging to no
  workstream, the Sub-tasks of such a Story, an issue with no parent at all, and
  a workstream with no tagged Epic, which used to be skipped entirely.
- New `membership:` block: `epic_types`, `inherit_from_parent`,
  `child_component_wins`, `max_parent_keys`.
- New `scopes:` block replaces the six `*_jql` strings per workstream with plain
  options (`status`, `sprint`, `assignee`, `types`, `exclude_types`,
  `labels_any`, `labels_none`, day windows, and `extra_jql` as an escape hatch).
  Overridable globally or per workstream.
- Confluence queries are built from `confluence_space` and `confluence_labels`.
- Config is validated when it loads: unknown options, mistyped values, duplicate
  abbreviations and workstreams with no way to be found all fail with the fix
  named.
- Legacy configs are unchanged in behaviour: `jira_project`/`epic_components`
  are read as aliases, `*_jql` values still work (as an extra filter on a
  Component-based workstream, or as the whole query without one).

### New command

- `pm workstreams` — `list`, `add`, `remove`, `check`. `add` and `remove` rewrite
  the config in place, preserving comments, and refuse to write a file that
  would not load. `check` verifies Component names against the project,
  suggests close matches for typos, counts what each scope resolves to, and
  prints the generated JQL with `--show-jql`. Exits non-zero on problems.

### Fixes

- `pm report` crashed with `AttributeError` before its first fetch: a local
  variable shadowed the `workstreams` module.
- `pm standup` falls back to the per-issue changelog endpoint on sites that do
  not expand changelogs on search, instead of reporting no movement.

### Tests

- 99 tests, no network required. `tests/fake_jira.py` stands in for Jira and the
  local model, answering searches by evaluating the generated JQL against an
  in-memory backlog, so membership resolution is asserted for real.
- End-to-end coverage of every command through the CLI, including paging,
  component inheritance, `child_component_wins`, config editing and the
  Definition-of-Ready gate.

### Docs

- `docs/FEATURE_PROPOSALS.md`: what the tool does, what was broken, and a
  prioritised list of proposed features.

## 0.2.0 - 2026-08-24

### Jira workstream inheritance

- Added Epic-component workstream scoping for a shared Jira project.
- Workstreams can now declare `jira_project` and `epic_components`.
- `pm` resolves matching Epics once per workstream and uses `parentEpic` to
  include Stories, Tasks, Bugs, and nested Sub-tasks without copying Components
  to every child issue.
- `jira_jql`, `roadmap_jql`, `lint_jql`, `review_jql`, `ready_jql`, and standup
  JQL are now interpreted as additional filters when Epic-component mode is in
  use.
- Legacy direct-JQL workstreams remain supported unchanged.

### Command behaviour

- `report`: sprint scope is Epic descendants; roadmap scope is the Epics.
- `lint` and `review`: scope includes workstream Epics and their descendants.
- `ready` and `standup`: scope includes Epic descendants.
- Child issues no longer receive `missing-component` findings when their
  workstream is inherited from the Epic.

### Local model setup

- Default model endpoint changed to llama.cpp on `127.0.0.1:8080` with alias
  `qwen-local`.
- Added Windows setup scripts for a small Qwen3-4B Q4_K_M model and the larger
  Qwen3.8-27B Q4_K_M model.

### Tests

- Added unit coverage for JQL resolution, Epic caching, pagination, legacy JQL,
  standup substitutions, and inherited-component lint/readiness behaviour.
