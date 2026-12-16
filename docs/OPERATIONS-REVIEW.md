# Operational maturity and cognitive accessibility review

This follow-up starts at main [8ba6b42](https://github.com/dstainton/pm-tools/commit/8ba6b42b83504c96234c1416d853971649d9bae4) after the accepted [M5B review](M5-REVIEW.md) at `868c02c`. The [merge](https://github.com/dstainton/pm-tools/actions/runs/49858077805) and [closure](https://github.com/dstainton/pm-tools/actions/runs/49858155901) checks passed. Milestone acceptance is unchanged. **M1.3 still requires observed human use.**

## Acceptance and closure

On 2026-12-16 the product owner accepted and closed the operational maturity, cognitive accessibility and unified organizational knowledge follow-up in [PR #126](https://github.com/dstainton/pm-tools/pull/126). All four independent review findings were resolved. The [merge commit](https://github.com/dstainton/pm-tools/commit/0f4deb6060d3fc1ca2b370bc50337ddb35b1569e) has the same Git tree as the [reviewed head](https://github.com/dstainton/pm-tools/commit/b010d56539665f51116426f36efd175fe3450d91) at `b010d56539665f51116426f36efd175fe3450d91`.

At that head, 163 focused regressions, 985 local tests, all six hosted jobs ([push](https://github.com/dstainton/pm-tools/actions/runs/49875091741) and [pull request](https://github.com/dstainton/pm-tools/actions/runs/49875104098)), whitespace checks and repository integrity checks passed. Each Windows job skipped one link creation test that can require privileges. Installed upgrade and data preservation trials passed within the isolated environments described below and in the PR. Normal work-laptop installation and updating remain unverified.

The owner accepted separate filtered catch-up histories, one bounded inventory restart, conservative Windows availability checks, deterministic passage selection and the documented extraction, retrieval and installation limits. [ADR 0003](decisions/0003-hybrid-knowledge.md) remains authoritative. Existing [information governance and distribution restrictions](KNOWLEDGE-INTEGRITY.md) still apply. No further implementation assignment is authorized.

## Pending operational validation

Implementation acceptance and hosted tests establish neither synchronized-provider compatibility nor organizational readiness. Practical validation and evidence-driven improvement come next. The following checks remain open.

- Follow the [installation and update instructions](../INSTALL.md) on the actual work laptop. Check performance and resource use during [scheduled knowledge refresh](AUTOMATION.md#knowledge-refresh).
- Validate authorized synchronized SharePoint and UNC folders with the [Windows folder procedure](FILES.md#windows-folder-validation). Verify that online-only content is withheld without unintended hydration.
- Confirm organizational authorization and live tenant behaviour using the [operational checklist](ADOPTION.md#windows-operational-check-before-routine-use). Check representative cross-source questions from ordinary product-management work against the originals.
- Validate assistive technology and observe [M1.3 independent human adoption](ADOPTION.md) before wider use.

## Independent review corrections

All four findings reproduced on [7eef441](https://github.com/dstainton/pm-tools/commit/7eef4410cb1d1f6eb59a640e4064c2c087acc942). The following results supersede the original comparisons below. All inputs were synthetic. [PR #126](https://github.com/dstainton/pm-tools/pull/126) records the corrected commit and hosted results.

### F01. Filtered catch-up

After a full review on 2026-11-24, product Q changed on 2026-11-26. A P-only review on 2026-11-27 moved the full date and the 2026-11-29 review missed Q. The same sequence now finds Q. The next P review starts on 2026-11-27 even after an explicit window and a later full review.

I kept the existing full checkpoint and used the meeting history pattern for each distinct subset of product and workstream pairs. The first subset can use the full baseline. Required output, source coverage and explicit window checks still apply. No migration can infer a previously missed interval from one date. [Replay it explicitly](EVERYDAY.md) if necessary.

### F02. Audience protection

A leadership brief included a restricted Epic. Now leadership and partner preparation reuse the report audience rules for Jira reads, Epic support, pages and registers. Reserved register descendants cannot fall back into ordinary summaries. I kept the original five-page selection boundary and separated authorized private detail before filtering.

The Board regression combines explicit restrictions, a configured staff exclusion, a hidden parent, excluded child work, a reserved page and mixed decision entries. The model input, terminal brief, file passed to the mock publisher and meeting history excluded the protected material. Eligible content remained visible and the private document stream retained the authorized page. There are no new permission queries. Check recipients separately.

### F03. Scheduled continuation

With 11 files, a one-page budget and an edit to the first file between runs, coverage went from partial to unavailable twice. Now it goes from partial to partial to complete. While partial, no evidence from the root was available. Completion returned one revised document and ten unchanged documents.

I allowed one automatic restart per unfinished scan for a changed inventory within the approved scope. The replacement starts with a fresh verification time, empty cursor and no inherited evidence. The retry is recorded before reading a batch. The existing lock, per-run budget and 24-hour expiry still apply. Tests cover interruption, repeated changes, hard limits, disconnection, denied access and expiry. [Recovery](AUTOMATION.md#knowledge-refresh) depends on the cause.

### F04. Passage selection and partial answers

All four required values were already extracted and their pages retrieved. The citation selected an unrelated opening block because the rule used the expanded term. The displayed passages now show BTL10 at 55 minutes, RTL2 at 21, ETL6 at 42 and ZTL10 at 44. I used explicit uppercase definitions in verified citations to rank blocks within the selected pages and kept adjacent exception wording. The searches and extraction limits are unchanged. Tests also cover a missing value, an unresolved rule and truncation.

| Paired lexical run | Required records before and after | Required passages before and after | Correct outcomes before and after | Expected gaps preserved |
|---|---|---|---|---|
| M4 varied review cases | 76/94 both | 72 to 76 of 94 | 39 to 43 of 63 | 23/23 both |
| Fresh synthetic check | 78/97 both | 71 to 78 of 97 | 37 to 44 of 63 | 14/14 both |

The first set is now a regression set. The second used the same varied generator, scoring and budgets below with seeds 241879, 737101 and 502173 at levels 0, 1 and 2 respectively. On the first set, 18 paraphrases still lacked shared vocabulary and two target comparisons remained ambiguous. Adjacent wording checks can miss distant qualifications. Inspect original passages before relying on them. ADR 0003 remains in force.

A skipped PDF previously suppressed the Juniper decision comparison. The answer now remains partial and explains, with citations, why the proposal cannot replace the recorded decision. A separate test retains the Jira observation of 91% against a 95% target even with a conflicting file claiming 99%. Only the verified operational records support the four percentage point difference. Files cannot supply a missing observation or settle authority, applicability or supersession.

### Verification and Windows limitations

Python 3.13 passed 163 focused tests and 985 tests in full discovery. Synthetic Windows flags covered ordinary, pinned, unpinned, offline, recall, junction, symbolic link and other reparse cases. The scanner now checks enumeration metadata before a path lookup. A simulated recall-on-open entry never reached the file reader. I chose to withhold explicitly unpinned items and retain the blanket reparse exclusion even for pinned documents.

Actual synchronized SharePoint and UNC behaviour, including unintended hydration, remains unverified. Follow the [provider procedure and Microsoft references](FILES.md#windows-folder-validation) with approved synthetic content before relying on either. The review used no live organizational access and registered no production schedules. It included no new model qualification or release.

## Original disposition and everyday tasks

All eight packages have an implementation and synthetic checks. The comparisons below distinguish measured runs from command paths inferred from the interfaces. No timing or independent usability benefit is assumed.

| Package and task | Accepted baseline | Integrated behaviour and evidence |
|---|---|---|
| A. Start the day and recover from failure | A later run could reuse a reviewed action number. A 210-entry synthetic register returned 200, indicated a cap and missed the pending item. | Reserved 8 and 9 after 7 without changing the saved list. Replaced numbers are refused. The same register returned 210 including pending Item 209. Failed output, source limits and invalid Jira continuations prevent the affected comparison from advancing. |
| B. Keep knowledge current | Remember sync and repeat it for each unfinished budget. | One optional schedule after authorization. With Jira complete and Confluence partial, refresh called sync on Confluence alone and recorded completion. A second writer was refused. Daily readiness reads coverage without starting sync. |
| C. Investigate across sources | One organizational question plus separate document searches to find the lot, prerequisite and consent condition. | One expanded question across verified sources retrieved all three details. Source inspection is still necessary. See the paired run below. |
| D. Recover a commitment | A flag stayed on until cleared. Untagged reminders could disappear when filtered. | Capture immediately, edit the dates later and find the note by number or text. A deferred global note with an overdue deadline returned on the filtered screen. Clearing the reminder retained the note. |
| E. Prepare a meeting | A different selection could not continue its own comparison. Extra documents needed a separate lookup. Private context depended on remembering the options. | Two Planning selections wrote independent histories. Board reopened with one command, selected note and collected document view. The saved selection contained no note text. The original Markdown omitted it and the checkpoint remained byte-identical on reopening. |
| F. Resume a question and review evidence | Re-enter the question, filters and context. Copy two exact references for the Juniper comparison. | Resume by name or inspect a saved number. Both paths withheld expired evidence. The same two approved selections passed via original numbers and via references, with the same audience checks. No extra model input. |
| G. Prepare a director report | Drafting or page summaries could require repeated waits. | Factual report and brief made zero chat calls. A failed endpoint received one attempt before a labelled fallback with current delivery. Reviewed evidence stays optional. |
| H. Update and continue | Existing installation supplied the notes, comparisons and verified Jira snapshot. | The installed upgrade preserved them. Details and remaining platform checks follow below. |

For operating instructions see [everyday commands](EVERYDAY.md), [folders](FILES.md), [refresh](AUTOMATION.md#knowledge-refresh) and [upgrade recovery](../INSTALL.md#protect-your-working-data).

## Original evidence and gaps at 7eef441

I ran `What was approved for Orchid?` lexically with the same mocked Jira and Confluence records from `tests/test_knowledge.py` and a synthetic library. With a limit of 20, main returned eight citations. The candidate returned those eight plus eight files. The default five on the candidate showed the decision history and Jira evidence, with a limit warning. Expand the question before assuming coverage. A larger trial exposed direct matches lost behind the twelve-record relationship traversal limit. Direct references now remain inspectable beyond that limit. Traversal is still bounded and disclosed.

| Source | Observed evidence |
|---|---|
| Jira and Confluence | APP-1 open, a recorded component change, comments, an accepted Board decision, a proposal and an unconfirmed replacement. Both runs reported partial answers. |
| Word | Heading, paragraph 2 linking the pilot to APP-1, proposed status and 2027-03-15 effective date in table rows, plus core properties. |
| PowerPoint | Slide 1 and its speaker note requiring supplier consent. |
| Excel | Named table Lots at Pilot!A1:C2, row 2 with text 0019 and formula =1+2 with absent cache. A separate fixture preserved 3 as an unverified cache. |
| PDF | Readable pause notice on page 2. |
| Markdown, text, CSV and HTML | Literal heading and link, line 2 timing, lot 0003, HTML heading and link with script text excluded. |

The Office and PDF trial used generated files from python-docx, python-pptx, openpyxl and ReportLab. These generators are outside the runtime. The regression uses small synthetic packages, a generated PDF and a mocked embedding transport in addition to lexical search. It checks distinct locations, revisions, reuse, interruptions, disconnection, changed access and unsupported content. File evidence cannot resolve the conflicting lots or prove approval. Files retain explicit wording and structural references. Document status, relationships and effective dates may need manual inspection.

I repeated the frozen M4 varied lexical run with `tests.knowledge_random.VARIED_FINAL`, `knowledge_challenges.run`, `scores` and `grade` on both trees. The results matched across seeds 802316, 376021 and 910732. Both retrieved 76/94 required records and 72/94 passages, with 39/63 correct outcomes including all 23 expected gaps. Of the 24 misses, 18 paraphrases lacked matching vocabulary, four acronym cases retrieved the records but missed a required passage, and two target comparisons lacked an unambiguous measurement under the deterministic checks. Those four extract results warrant particular caution. A displayed answer can omit a key qualification.

The accepted M4 hybrid result remains 92/94 records and 39/63 correct. No broad model requalification was run. A confirmed subject, narrower wording, a larger view and exact inspection can help. Missing predecessors, competing authorities and unsupported interpretation still require human resolution. Personal context remains unverified. If these cases recur, first collect approved examples of missed passages or unclear units and evaluate explicit clarification against fresh cases. Generated interpretation would require a separate ADR decision.

## Implementation choices and boundaries

- Reused operational pagination, renderers, audience filters, explicit-window behaviour, write preview, conflict checks and audit. Reused the inbox and pending filing marker. A local save failure after Jira creation still needs [manual reconciliation](EVERYDAY.md#inbox-recovery). Keep one writer. No distributed lock, new task store or extra Jira authority.
- Chose a 2,000-page default register catalogue, adjustable to 10,000. A full catalogue conservatively signals incomplete coverage. Period details and concise presentation have separate limits. Daily numbers can have gaps. The latest successful list is actionable. Keep the list and counter together. Review dates defer attention and deadlines override deferral within three days.
- Reused SQLite, FTS5, scope memberships, optional local embeddings, exact references and purge. Chose independent roots, ten files per page and path-based identity. A move gets a new reference. Rechecking bytes costs network and disk reads. Unavailable roots are withheld. Status describes the last scan until retrieval or refresh detects a change. A completed scan can exclude unreadable files. No scan proves deletion.
- Kept Python 3.9. The [M3 evaluation](https://github.com/dstainton/pm-tools/pull/122) identified MarkItDown compatibility and spreadsheet fidelity concerns. Used defusedxml for bounded Office XML, pypdf for readable pages and standard-library text readers. See [limits](ARCHITECTURE.md#shared-evidence). Process isolation and timeouts reduce parser risk. Memory limits vary by platform. Offline and reparse detection depends on the file provider. No OCR, formula evaluation, legacy conversion, remote library API or link crawling.
- Chose a 12-hour local task with 200 pages per source to allow retries inside the unchanged 24-hour window. This cannot guarantee completion on a sleeping or disconnected computer. Expired unfinished scans require intervention. No new service, MCP tool or owner schedule.
- Saved inputs, original reference numbers and meeting selections stay unencrypted in private local state until explicitly forgotten. They survive knowledge purge. Saved references never confer visibility. Reopening uses current access and data. Operational files can retain their existing shared paths. Protect the actual folders, credentials, shell history, redirected streams and backups. The expanded daily view includes private text. File evidence and personal notes stay out of shared drafts and publishing. Leadership sharing still requires explicit authorization.
- Factual mode is explicit. Optional drafting stops after failure with a request timeout capped at 30 seconds. The network timeout leaves total runtime dependent on source and server behaviour. Complete factual output may advance normal comparisons. No generated knowledge conclusions, new graph or classification work, historical migration or factory integration.

## Original installation and review boundary

I installed an archive of main and then the local candidate into an isolated Python 3.13 environment, using the installed entry point outside the checkout with synthetic credentials and HTTP endpoints. This exercised non-editable pip replacement and `pm update --config-only`. Inbox, daily list, changes, Planning and leadership checkpoints and the SQLite file were byte-identical immediately after upgrade. The environment reference survived. With current settings the original Jira verification time stayed available. Adding missing defaults to an older config instead caused a settings mismatch and safe withholding. Old operational cache entries are left on disk and new scoped keys may require fresh reads.

I exercised guided cancellation and approval through a pseudo-terminal, plain redirected output, the next note number, filtered daily recall, leadership facts, eight-file sync, a saved question and revision inspection. A second settings update retained the folder. The daily sample grew from 1,995 to 2,114 characters. It provides extra scope and readiness information. Concision and readability still need observation.

The initial hosted Windows run exposed inconsistent file checks. Separating handle identity from path timestamps retained before-and-after checks and passed the [three-platform rerun](https://github.com/dstainton/pm-tools/actions/runs/49865622351). The focused suite passed 89 tests across operations, continuity, file collection, leadership, knowledge, daily actions, scheduling and page summaries. Final integrated test and CI results accompany the pull request. Live tenant restrictions, the actual laptop, synchronized and UNC providers, operational scheduling, pipx and published upgrades, assistive technology and independent human adoption remain unverified. Follow the [Windows checklist](ADOPTION.md#windows-operational-check-before-routine-use) before relying on them. The implementation was merged without a release.
