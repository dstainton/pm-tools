# pm-tools output style guide

Use this guide when writing a prompt, error, command result, report, Markdown file, help page or publication preview. Start with the person’s task. Someone reading the result should know **what happened, what they can trust and what to do next**.

## Start here

1. Put the immediate decision or result first. Remove questions with no effect on the current task.
2. Give one recognisable next step. Show what Enter does. Make optional detail easy to find.
3. Say what will be read, copied, replaced, shared or left unchanged before approval.
4. Put a material limitation before the affected conclusion. Preserve it in every version.
5. Finish with the outcome, where it was saved and how to continue or recover.

**Existing requirements** come from [Accessibility by design](ACCESSIBILITY.md), [Plain language](PLAIN-LANGUAGE.md), [CLI progress](CLI-PROGRESS.md), [Knowledge integrity](KNOWLEDGE-INTEGRITY.md), [North Star](../NORTH_STAR.md) and [command boundaries](ARCHITECTURE.md). They apply today.

**Apply these conventions** to new and revised output. Examples illustrate the intended experience with fictional data. Check the actual keys and supported options for the release you are documenting. Existing safety rules, command behaviour and machine contracts take precedence.

[Guided steps](#guided-steps) · [Terminal results](#terminal-results) · [Status and progress](#status-and-progress) · [Reports and Markdown](#reports-and-markdown) · [Formats](#preserve-meaning-across-formats) · [Review checklist](#review-checklist)

## Words and structure

| Use | Convention |
| --- | --- |
| Voice | Use Canadian English, active verbs and familiar words. Address the operator as “you”. Address report readers by their real decision or role. |
| Headings | Name an outcome or task. Use sentence case in prompts, reports and documentation. Reserve short upper-case labels for terminal result sections. |
| Terms | Explain a product term at first use. A workstream is a group of Jira issues followed together. A product groups workstreams for reports. Use Jira’s exact field names where someone has to find them. |
| Numbers | Give the unit, scope and denominator when known. Use “7 open issues”, “3 of 12 shown” and “1 file skipped”. Show estimates as estimates. A failed count is unknown. |
| Dates | Use `YYYY-MM-DD`. For a check, give the date, time and zone, such as `2026-12-31 09:10 UTC`. Label schedules as local time. Pair relative ages with a date where it matters. Keep full timestamps in data. |
| Emphasis | Bold a short action or outcome when helpful. Use code styling for exact input, paths, filenames and commands. Use words for warnings and status. Avoid decorative symbols and long blocks of capitals. |

Prefer short groups, usually five items or fewer. Preserve access to settings, help and expert commands. A shorter list that forces more recall or repeated navigation is a poor trade. Use the [terminology reference](TERMINOLOGY.md) for professional terms and keep menu labels identical across the README, help, examples and prompts.

## Guided steps

### Decide whether to ask

- If the value is known, valid and already approved for this use, show it in the review. Ask again only if the scope, authority or effect needs a new decision.
- If there is one safe local next step, lead with it. If a single choice only opens another screen, skip the selector. If there is one possible **consequential** action, still obtain approval.
- If a proposed default could widen access, replace data, start collection or send content, name the scope and require an affirmative choice. Enter alone must be safe.
- Put optional tuning behind **Change** or **Details**. Keep material effects visible. Never ask beginners to predict collection size, estimate performance or choose a model to finish basic setup.

### Show one decision at a time

Use a short task heading, the relevant saved context, one explanation of the effect, an example if needed and the question. End with the keys that work here. If someone is new to a terminal, explain once that they type the choice and press Enter.

```text
Choose a folder for local search
  Use a folder you are allowed to copy for search.
  Include only approved subfolders.

  Copy the path from File Explorer.
  Example  C:\Work\Billing

Enter the folder path.
[Enter] Return to setup
```

Validate as soon as enough information is available. Preserve unrelated valid answers in the current session. Never echo or retain an unsaved secret. Where a decision affects the whole profile, explain that reach before accepting it.

### Use predictable controls

| Context | Behaviour |
| --- | --- |
| Choose | Accept a number or unique name. Keep numbers stable across filtering and paging. Explain ambiguous matches and keep the current list. |
| Continue | Label `[Enter]` with its exact effect, such as “Keep Refunds” or “Return to setup”. Apply a harmless displayed default only. |
| Navigate | Use `[M]` for more, `/word` for a filter and `[B]` for the previous step. Offer these only when available. Show how to clear a filter. |
| Review | Use a specific question and action, such as `[Y] Save folder`. Let `[C]` correct a field and `[Enter]` decline. Preserve stronger confirmations where required. |
| Stop | State what `[Q]` cancels. On end of input or interruption, identify the last completed save, unsaved step and return route. Never treat an interruption as approval. |

### Separate the decision from the result

```text
Allow local search to include Billing?
  Folder  C:\Work\Billing and its subfolders
  Scope   Jira project APP, all workstreams
  Files   PDF and Word (.docx) only
  Skip files over 8 MiB. Stop if more than 1,000 qualify.
  Stop if the scan visits over 50,000 entries.

  Saving allows future checks to copy text locally.
  Automatic checks and AI search are off.
  Saving alone does not start a scan.

[Y] Save folder    [C] Change    [Enter] Discard
```

```text
Folder saved  Billing
  No scan started. The original files are unchanged.

Copy and index eligible documents for local search now?
[Y] Start scan    [Enter] Later
```

Use the actual selected filters and settings. A real review must disclose applicable exclusions, other material limits, existing schedules and AI access. If the user defers, give a single return route. A successful check of an account, a saved location and a completed collection deserve different receipts.

## Terminal results

Use [Today](../commands/today.py) and [Changes](../commands/changes.py) as visual references. Reuse the hierarchy without forcing every command to print every section.

- Put the title at the left margin. Indent the summary two spaces. Nest detail two more. Leave one blank line between groups. Use natural wrapping and align continuation lines with their text.
- Lead with date or period, scope, source and freshness. Put applicable limitations and one recommended recovery before findings that depend on them. Keep recurring sections in a predictable order. Say “No changes found” only for a completed comparison. If the check failed, say “Changes unconfirmed”. Omit irrelevant optional sections.
- In an action list, keep the actual action number and linked issue key together. Show the plain title first, then status and scope, then one useful next action. Separate long items with a blank line. Preserve identifiers across pages.
- Put shared restrictions once above the affected list. Put exceptions next to affected items. Distinguish an item count from an action number. Never offer an unavailable preview or write.
- Finish with the saved file or state and one relevant continuation. Keep alternatives discoverable without turning the footer into another menu.

```text
STATUS TODAY
  2026-12-31
  Scope | Billing, Refunds
  Jira  | 7 open issues retrieved this run

  LIMITATIONS
    - Confluence could not be checked.
    - Register decisions may be missing.

NEEDS YOU (1 of 3)
  Review only. No previews or Jira changes.

  4 APP-42 Confirm the refund release date
           Task, blocked | Billing
           Ask the release lead to confirm timing.

List saved for review only | today.json
```

This example assumes a saved, review-only list. Derive the restriction from the actual authority state. A failed Confluence read by itself does not determine Jira write authority.

### Layout and links

Use the [terminal renderer](../core/terminal.py) and [shared rendering helpers](../core/render.py). Measure display cells, including wide letters and combining marks. Check 60 and 80 columns and resize during use. Reserve the last column for live progress safety. Keep labels with values when wrapping.

On capable terminals make the Jira key, page title or filename the link. In plain text retain a readable label and usable authorised address. Keep complete copyable commands and unbreakable addresses intact on their own lines when needed. Never hide meaning in colour, icons, links or alignment.

Show command examples in a private session unless the person has opted out. Label a command being run separately from a suggestion to type later. Show only safe, supported commands derived from the invocation. Exclude secrets, private arguments, approval overrides and instructional echoes from shared or machine output.

## Status and progress

Use the [shared progress lifecycle](../core/progress.py). Announce a slow operation and its scope before it starts. Report stage changes, actual units and elapsed time. Use a percentage only with a reliable total. A changing inventory cannot support a reliable finish time. End live output before a prompt, teaching display, error or result.

**For setup and knowledge checks**, distinguish the current attempt, the latest verified copy and what is available for use. Keep source failures separate. Report relevant units such as Jira issues, Confluence pages, comments and files. Use “new”, “updated”, “unchanged” and “indexed” only when separately measured. An indexed item may also be unchanged. Never add overlapping counters or derive new items by subtraction without evidence.

```text
LOCAL SEARCH
  Confluence | Check incomplete
    This run      12 pages saved, 9 indexed
    Last verified 2026-12-29 09:10 UTC
    The remaining pages have not been verified.
    Unverified results are withheld.

  Next step
    Continue the saved check when connected.
    pm knowledge sync --source confluence --continue
```

Show that command only for a resumable checkpoint with no active wait. Use the [recorded recovery state](REFRESH.md) to distinguish retry, continue, wait, fix access and restart. Explain lost progress before restart. A failed attempt must never replace a successful verification date.

**For a failure**, give the failed step, practical consequence, what survived and the next safe action. Add a safe service code when known. Keep technical diagnostics subordinate. Avoid guessing that permissions failed when the cause is unknown.

```text
Confluence could not open this page
  Your account check worked. The page check failed.
  No location was saved. Earlier settings are safe.

Open the page in your browser and check the full address.
[C] Correct the link    [Enter] Return to setup
```

## Reports and Markdown

### Write for the reader

| Audience | Lead with | Keep private |
| --- | --- | --- |
| Person operating pm-tools | Scope, freshness, decisions, actionable next step and recovery | Credentials and hidden input never appear. Private context stays within its authorised view. |
| Delivery team | Outstanding matters, changes, owner if known, evidence and gaps | Personal reminders, local paths, diagnostic instructions and unrelated projects |
| Leadership | Decision needed, impact, confidence and what would resolve uncertainty | Unnecessary technical detail, individual-level data and unapproved internal sources |
| Partner or external recipient | Approved facts, commitments, dependencies and next contact | Private identifiers, internal links, drafts, names and restricted evidence unless expressly authorised |

Use the [report profiles](../core/report_profiles.py) and [report rendering rules](../core/report_render.py) for the actual audience. Explain limitations before interpretation. Separate outstanding work from changes in the reporting period. Distinguish verified facts, calculations, interpretations, suggestions and unknowns. Do not infer approval from silence, progress from a count or closure from a missing record.

### Make the file useful on its own

- Write one descriptive `#` title. Use `##` for the next level and `###` only when needed. Keep headings in order. Leave a blank line around sections, lists, tables and fenced examples.
- Identify intended readers, period, scope and source currency near the top. State the decision or next action early. Preserve the evidence that makes it possible to check the conclusion.
- Use numbered lists for sequences and bullets for independent items. Use a table only for comparison. Give each column a meaningful header and unit. Avoid merged cells, empty headings, manual space alignment, layout tables and colour-only status.
- Give an authorised reader a descriptive route to the source without requiring pm-tools. Include relevant issue keys, page titles, field names, dates or versions. Remove unauthorised links and context. Explain when evidence cannot be shared.
- Keep generated text and retrieved titles safe for the destination. Escape control characters and markup. Preserve exact quotations and literal commands. Use fenced code blocks with the correct shell name for instructions. Omit prompts, real credentials and personal paths.

**The Today example as Markdown for an authorised team**

```markdown
# Billing update for the delivery team

Refunds, 2026-12-31. Jira returned 7 open issues.
Confluence was unavailable. Register decisions may be missing.

## Decision needed

Ask the release lead to confirm the refund release date.

## Evidence

[APP-42](https://example.atlassian.net/browse/APP-42)
was blocked at the Jira check on 2026-12-31.
```

The shared version retains the issue, scope and evidence gap. The operator’s action number, local filename and recovery controls stay in the private view. For a recipient without Jira access, provide an approved description of the source and someone who can verify it. Keep the same evidence and uncertainty standards for a factual fallback or a model-assisted draft.

## Preserve meaning across formats

| Destination | Presentation and acceptance check |
| --- | --- |
| Interactive terminal | Short sections, labelled controls, hanging indents, useful links and a stable final result. Test with keyboard alone and with a screen reader. |
| Plain terminal or pipe | No escape effects or cursor rewrites. Preserve reading order and safe references. Replace wide tables with labelled records. Keep redirected output free of teaching and unsolicited questions. |
| Saved Markdown or online guide | Use real headings, lists, links, text alternatives and simple tables. Inspect raw text and rendered output. Check commands against the current release and keep support routes up to date. |
| Confluence or text webhook | Preview with the intended audience and destination in mind. Check heading levels, list order, table headers, links and redaction after conversion. Require approval for distribution. Text destinations need a readable linear version. |
| JSON and other structured output | Preserve field names, values, units, timestamps, ordering guarantees and exit behaviour. Keep the data stream parseable. Send permitted diagnostics to the appropriate separate stream. Never insert prompts, decoration or progress into JSON. |
| Converted documents, if supplied | Check reading order, heading navigation, descriptive links, image alternatives, repeated table headers and page breaks in the delivered file. Record conversion losses. Do not assume a template or successful export proves accessibility. |

**Known conversion gap.** A local synthetic check of the [current Confluence converter](../commands/publish.py) produced table rows with ordinary cells, without a table wrapper or header cells. Ordered steps became paragraphs. The [text webhook](../commands/publish.py) receives a text payload. Verify the delivered format before relying on table or list structure. Prefer labelled lines for critical comparisons where the destination loses those relationships. This observation covers local conversion only.

## Review checklist

For every affected surface, attach a small synthetic before-and-after example to the review. Identify the reader, decision, current capability and expected result. Check these items before recommending release.

- [ ] The first screen makes sense without a manual. Every question affects the present task, has a clear effect and supports safe correction or exit.
- [ ] The same outcome requires no additional recall, repeated inputs, technical lookups, commands or premature exits without explicit approval. Verify first use, return, denial and interruption.
- [ ] Keyboard use, plain output, narrow widths, resizing and a long value preserve every label, warning and action. Redirected output and structured data retain their contracts.
- [ ] Empty, partial, stale, conflicting and failed results tell the truth. A failed save, deferred scan and successful operation have distinguishable endings. Earlier approved work survives.
- [ ] Each recipient sees only authorised data. The saved file, preview and converted output retain their scope, limitations and evidence. Help and examples match the labels on screen.
- [ ] Record automated results separately from independent reader and assistive-technology observations. Record untested combinations and feedback without private content. Use [the adoption protocol](ADOPTION.md) and [plain-language review](PLAIN-LANGUAGE.md).

**Maintenance.** When a pattern changes, update the example, relevant tests and matching help together. Use the project’s [feedback route](https://github.com/dstainton/pm-tools/issues) without including confidential data.
