# Start with pm | Review guide

This page records earlier reviews. The current [task guide](JOURNEYS.md) starts with an interactive `pm` menu. The former summary is `pm overview`. See [commands and guided work](ARCHITECTURE.md#commands-and-guided-work) for the current execution contract.

## Product completeness review

**Implementation accepted on 2026-12-19.** Product owner Drew Stainton accepted [PR #133](https://github.com/dstainton/pm-tools/pull/133) at [`d77ca5d5a32324948843eb14a1769518b3b45a1c`](https://github.com/dstainton/pm-tools/commit/d77ca5d5a32324948843eb14a1769518b3b45a1c) after successful independent review. J01 through J08, J01a through J08a, J06b, J06c and J08b are resolved.

The 2026-12-18 assignment built on the [PR #132 merge](https://github.com/dstainton/pm-tools/commit/96ec1849892f602c86106e8a8f578617f962c23a). The [earlier acceptance](#earlier-implementation) stands. [Choose an outcome](JOURNEYS.md) describes the current experience.

| Finding | Review with synthetic evidence | Expected result |
|---|---|---|
| J01 | Start with `pm`, open `pm task`, and select an outcome for each working role | Complete one task, then return to the shell. Try General, cover, expiry, and a one-time override. |
| J02 | List APS, then try the same number unscoped, after reordering, after removal, and after replacement | Only the original eligible proposal can reach approval. Verify the actual issue in the mock send. |
| J03 | Share APS-50 between workstreams, then cap SDX at two records | Distinct totals, limited coverage in both views, and separate planning and readiness files |
| J04 | Set only the size rule to block and the limit to one point | A two-point story fails both preparation paths even with no matching lint recommendation. |
| J05 | Use a blank factual worksheet, then change the title in Jira during approval | No placeholder payload. A changed or missing record stops the send. Verify each completed or uncertain attempt separately. |
| J06 | Remove a credential variable, capture a note, close the terminal, and reopen | Read the original, add and clear a reminder, then repair a sign-in for a scoped read. |
| J07 | Prepare different scopes and audiences on one day, then edit a reviewed file or interrupt delivery | Earlier versions survive. A changed file stops distribution. Check delivery before retrying. |
| J08 | Follow each [role guide](roles/README.md) from the professional objective | Match the result and return path to the installed program. No installation is required for a recipient. |

Run [the journey regressions](../tests/test_journeys.py) and [safety regressions](../tests/test_task_safety.py) with the [contribution checks](CONTRIBUTING.md). Keep service responses synthetic and external writes mocked. Keep [human adoption](ADOPTION.md), assistive technology, and workplace checks open.

### Independent review corrections

The [reviewed implementation](https://github.com/dstainton/pm-tools/commit/4d3dda2595063e46c174817b73dd4dc665e51ae6) remains the comparison point for [PR #133](https://github.com/dstainton/pm-tools/pull/133). These [regressions](../tests/test_journey_corrections.py) supplement J01 through J08. [Independent human adoption](ADOPTION.md) remains open.

| Finding | What to check |
|---|---|
| J01a | Correct a malformed key and an unconfigured project while retaining SDX, or cancel. |
| J02a | Change the due date or replace the list during selection. Verify zero sends. Approve unchanged APS-30 once, then check the audit and blocked replay. |
| J03a | Locate APS-12 under APS-1 and APS-31 under APS-3. Remove parent access and check the unverified group. |
| J04a | Limit Sprint size to one point. Compare the same ITK issue in Today, Planning, and Refinement with a hidden recommendation and missing field access. |
| J05a | Edit a worksheet, decline, return from cover, and reopen. Changed credentials, evidence, or settings during approval must still stop submission. |
| J06a | Select an overdue open Sprint explicitly. Reopen after another starts, then change the original dates. Check the unchanged comparison. |
| J07a | Block draft storage, interrupt a paired output, and fail registration. Check previous bytes, recovery paths, and the next successful comparison. |
| J08a | Inspect findings and shortcuts with multiple workstreams and another profile. Factual preparation must stay factual. |

Linux simulation on 2026-12-19 used the installed launchers outside the checkout, disposable profiles, and loopback Jira and Confluence. Across 51 terminal sessions, the checks covered six perspectives, seven report and meeting audiences, 60 and 80 columns, correction, interruption, reopening, privacy, and draft storage recovery. Ten further sessions checked the daily write boundary. The synthetic server received exactly one approved PUT for APS-30. Stale, foreign-profile, and repeated requests sent none. The installed test suite also exercised setup and sign-in recovery with mocks. These checks cannot establish human comprehension or live permissions.

### Sprint and reporting recheck

Use the [historical Sprint regressions](../tests/test_reporting_periods.py), [query overlap checks](../tests/test_reporting_window.py) and [register checks](../tests/test_registers.py). The [verification limits](#verification-limits) still apply.

| Finding | Synthetic recheck |
|---|---|
| J06a | Compare active, overdue, future, closed, ambiguous and undated records. Verify the planned end, Jira state and current goal guidance. |
| J06b | Close Sprint 42, ID 10, from 2026-08-27 through 2026-09-10. Seed later comparison history. Check both dates, 2026-09-06, neighbouring days and December across catch-up, briefs, reports and optional model input. Check incomplete coverage and current outstanding risks separately. |
| J06c | Assign APS-10 alone. Check APS-1 as roadmap context, missing parents as unverified and overlapping issue keys once per workstream. Check distinct estimates across shared rows. |
| J08b | Follow the local full-source shortcut for an explicit factual SDX draft. Inspect both formats, actual queries, model calls, comparison files and attempted writes. Try relative storage and check recipient copies for local commands. |

Installed Linux simulation used both launchers outside the checkout and disposable loopback services. The factual report, replay, catch-up and private meeting sent no inference or write requests. Optional drafting received the eligible comments and documents. A separate daily preview sent nothing, approval sent one PUT for APS-30 and replay stopped. These observations do not establish live permissions, workplace accessibility or operational readiness.

### Installed walkthrough observations

Linux simulation with disposable profiles, the two installed launchers, synthetic Jira and Confluence, and no chat calls. The comparison used the accepted build and the follow-up on the same loopback backlog at 80 columns. Counts include menu text and progress lines visible to a pseudo-terminal with input echo disabled. Times are single wall-clock samples, including process startup. They cannot predict workplace speed.

| Objective | PR #132 | Follow-up |
|---|---|---|
| Orient without choosing | 6 lines, 0.28 s | 8 lines, 0.33 s. The task entry is visible. |
| Prepare for planning | The earlier guide required four commands and three uses of the scope identifier. Assessment, lint, readiness, and refinement totalled 47 lines and 1.01 s. The separate expert planning command took 54 lines and 0.32 s. | Starting from the overview, `pm task` needed two choices, Planning and SDX. No copied ID or guide lookup. The menu, progress, and expanded plan totalled 83 lines and 0.40 s. |
| Check overlapping scope | Nine items and 18 points for eight distinct two-point issues | Eight items and 16 points. A separate two-record cap produced a coverage warning. |
| Revisit two leadership drafts from the same day | Two generations left one conventional filename | Both scope-specific drafts remained available. Selection by date, audience, and scope required no regeneration. |
| Draft without a model | A blank exercise proposed instructional criteria. The size-only failure disappeared. | No placeholder proposal. The size failure remained visible. A later competing edit prevented approval. |

The new first menu exposes common work directly. A less frequent task can require **Find another task** and filtering. Longer preparations still scroll. Keep the saved plan or draft when switching tasks. The selection tests exercise a 60-column terminal as well as 80 columns. The observed interaction cost includes selecting a task instead of remembering the direct operation. These are scripted choices with known fixtures. Independent learnability and accessibility remain unverified.

The installed walkthrough included six perspectives, all seven audiences, assignments, individual inspection, Daily Scrum, meeting preparation, private bookmarks, note recovery, comparison windows, and targeted refresh. The first live issue fixture lacked comment and event identifiers and was rejected. With those identities supplied the same check returned the issue, comment, and status transition. The installed parser and handlers also ran with mocked input for setup, credential repair, conflicting decisions, supersession, and send failures. No live workplace, distribution, or scheduler was used.

## Earlier implementation

**Implementation accepted on 2026-12-18.** Product owner Drew Stainton accepted [PR #132](https://github.com/dstainton/pm-tools/pull/132) at [5ee523d](https://github.com/dstainton/pm-tools/commit/5ee523d956431766f41a717973d6342ebfd8ba93) after successful independent review. [All findings R1 through R10 are resolved](LEVEL2-RECHECK.md#implementation-acceptance).

The candidate remains unpublished at `0.19.0rc1` and builds on [0.18.0](https://github.com/dstainton/pm-tools/commit/b8513148545061b2476053f577b1898a5e867304). See [build and verification](CONTRIBUTING.md#candidate-build), [installation and rollback](../INSTALL.md) and [design](ARCHITECTURE.md). [ADR 0004](decisions/0004-terminal-entry.md) remains proposed.

[Original candidate verification and six terminal sessions](LEVEL2-REVIEW.md) · [First corrections at 412d8a1](LEVEL2-CORRECTIONS.md) · [Assignment coverage and earlier review evidence](LEVEL2-RECHECK.md)

## Command inventory

Both `pm` and `pm-tools` retain all 32 entries from PR #132. The follow-up adds `task` and `role`. That revision showed an overview at launch. The task menu now includes a route back to it. A redirected launch and explicit help show orientation. Use `pm help all`, `pm help roles`, `pm help report` or `pm report -h --advanced`. No command was added for a persona.

| Entries | Current behaviour | Regression modules under tests |
|---|---|---|
| task, role | Choose one outcome, try a role, save a default, or cover a colleague | test_journeys, test_task_safety |
| help, init, setup, doctor, update | Short and full help, optional sample, verified connection, one repair, release, branch or reviewed package and settings review | test_help, test_home, test_onboarding, test_guided, test_credential_recovery, test_update |
| products, workstreams, assess, coverage, discover | Scope, membership, project assessment and coverage remain explicit. Frozen experiments retained | test_products_cmd, test_workstreams_cmd, test_assess_command, test_discovery |
| today, do, changes, triage | Explicit daily numbers, preview, scoped comparison and queue | test_today, test_changes, test_continuity, test_cli_end_to_end |
| me, show, daily | Assignments, exact issue lookup and meeting window | test_me, test_me_coverage, test_daily_window, test_cli_end_to_end |
| lint, ready, refine, review | Check, plan, draft and approve separately | test_readiness, test_refine, test_review_queue, test_writes |
| note, inbox, knowledge, brief | Private capture, retrieval, live or indexed evidence and meeting preparation | test_home, test_personal_workflows, test_knowledge, test_m6 |
| report, metrics, release-notes, publish | Audience-specific drafts, measures, release summaries and approved distribution | test_audience, test_leadership, test_metrics, test_role_reports, test_publish |
| schedule, warm, mcp | Deliberate automation and integration entry points | test_schedule, test_operational, test_cli_end_to_end, test_help |

Use [task discovery](JOURNEYS.md) for guided execution. The following direct routes document compatibility. The old Today selector had 18 tasks with workstreams. **P** marks the ten also available with just a project. The eleventh project task was assessment. Each row replaces one shortcut. Commands use fictional Juniper data. Only run them against an authorized fixture.

| Former task | Direct route | Test module |
|---|---|---|
| P Resume | `pm knowledge resume` to select, reopen or forget. Also `pm inbox` | test_m6 |
| Time away | `pm changes` | test_changes |
| Meeting | `pm brief --for "Juniper" --facts --save-private routing`, then `pm brief --reopen routing` | test_personal_workflows |
| P Refresh | `pm knowledge sync --issue APP-17` for a live read or use the [refresh choices](REFRESH.md) in Doctor | test_corrective, test_final_corrective |
| P Remember | `pm note`, then `pm inbox list 1` for note 1 | test_home |
| P Repair or check coverage | `pm doctor --guided` or `pm knowledge status` | test_m6 |
| P Commitment | `pm note --follow-up` or `pm inbox edit 1 --follow-up` for note 1 | test_home |
| P Decision | `pm knowledge ask "Who approved Juniper routing?" --lexical --save routing` | test_decisions, test_continuity |
| P Outstanding risks | `pm knowledge ask "outstanding risks" --lexical` for leads. Check the register | test_knowledge, test_registers |
| Product overview | `pm report --facts --product JUN` | test_role_reports |
| P Add or change a source | `pm knowledge add-folder`, `pm setup` or guided Doctor | test_file_sources, test_confluence_setup |
| Director | `pm report --facts --audience leadership` | test_leadership |
| Daily Scrum | `pm daily` | test_daily_window |
| Refinement | `pm task refinement` | test_readiness |
| Planning | `pm ready --plan` | test_readiness |
| Assignments | `pm me` | test_me |
| P Search | `pm knowledge ask "Juniper routing" --lexical` | test_knowledge |
| P Setup and optional AI | `pm setup` or `pm setup --section model` | test_guided, test_local_models |
| Project only | `pm assess` | test_assess_command |

The sign-in shortcut **s** remains in setup and guided Doctor. Targeted refresh includes one issue or page, folder or document, epic, scope, hierarchy, register, auto, full, incremental, continuation and verification. Review [recovery](MAINTENANCE.md) for permissions, reminders, schedules, settings and source maintenance. After repair, repeat only an unfinished read. Verify remote state and the audit log before retrying a write.

### What changed for existing users

- `pm today --guided` chooses and executes a task. Interactive project-only Today retains the overview. Regular Today with workstreams still builds the list. There is no automatic task selector after an outcome. Private resume and targeted refresh retain selectors for the item to act on.
- Plain interactive setup and `pm setup --guided` share verified onboarding. Project-link automation, explicit field edits, `pm init`, `pm setup --review` and section commands remain. Assessment, adding a group and opening Today are optional steps in one session.
- The Windows Git bootstrap and `-FromPath` are retired. Review any script that invoked those installer options before switching. Use the [installer](../INSTALL.md) for Windows and the same Python helper on macOS and Linux. Updates now support exact GitHub commits resolved from release and branch choices alongside verified local packages. No automatic Git, pip or unrelated environment replacement. Keep older virtual environments intact. Editable installs use the [contributor path](CONTRIBUTING.md). Check [settings and rollback](../INSTALL.md#update-an-existing-installation) separately. See test_update and scripts/check_install.py.
- The reference and test_home mention guided Today to document and exercise compatibility. The architecture points to earlier handler boundaries. CHANGELOG entries by version, PLAN, the 0.17 and 0.18 upgrade guides, M6 records and M7 review describe their original versions. Earlier decision and discovery records preserve their own context. None is a candidate install path.

## Journey checks

These are synthetic regression and walkthrough criteria. The module names below supplement the inventory.

| Journey | Check at the shell | Additional coverage |
|---|---|---|
| Connect or resume | Verify destination before sign-in, cancel save, resume and approve once. No assessment runs | test_onboarding, test_credential_recovery |
| Scope or assess | Check inventory omissions and saved location. Preview membership before saving a group | test_guided, test_assessment |
| Start, catch up or triage | Separate obligations from comparison changes. Replace the daily list and reject the old number | test_continuity, test_today |
| Inspect work | Check selected membership and date. Compare `pm show APP-17 --refresh` with an explicitly scoped live read | test_me, test_sources |
| Prepare planning | Check missing estimates, unreadable checks, unclaimed work and grouped candidates. Review capacity separately | test_readiness, test_assessment |
| Draft or apply | Draft alone makes no Jira edit. Review a competing change and cancel. Check approval and audit | test_review_queue, test_writes |
| Daily Scrum | Compare meeting window, transitions and blocker markers. Check an empty result without inferring inactivity | test_daily_window, test_personal_workflows |
| Capture or retrieve | Cancel with EOF or Ctrl+C. Save, follow up, clear and reopen the same ID | test_home, test_inbox_storage |
| Investigate | Compare conflicting citations. Reopen by name after access changes. A live read does not renew an index | test_answers, test_citations, test_final_corrective |
| Meeting | Distinguish private saved selections from newly verified information and report history | test_continuity, test_personal_workflows |
| Update | Compare leadership and partner redaction and history. Check the existing saved file after failed delivery | test_report_profiles, test_publish |
| Recover | Deny a source, restore access, resume verification and inspect competing writers, checkpoints and jobs | test_m6, test_corrective, test_schedule |

## Owner walkthrough

For the accepted PR #133 implementation, begin each [professional scenario](JOURNEYS.md) knowing only `pm`. Check recognition, scope, review, and return before trying shortcuts. The following steps preserve the earlier PR #132 walkthrough.

1. Start the [disposable Windows trial](../INSTALL.md#isolated-windows-review). Check both versions, `pm` and `pm help`. Stop here without a training project. Never enter production information in this trial.
2. With an approved synthetic tenant, use `pm setup` and an environment reference. Confirm the project, then run `pm assess`. Add Routing through setup. Check membership. Only with storage approval run `pm knowledge sync --source jira`. Inspect coverage with `pm knowledge status`.
3. Open `pm --perspective analyst`. Save with `pm setup --perspective analyst` if desired. Try `pm --perspective scrum-master`, then reopen `pm` to check the saved choice.
4. Start without the training token variable in the trial process. Check that `pm` withholds findings. Restore the variable through the approved tool. Run `pm doctor --guided` and check sign-in. Verify any incomplete source before relying on it.
5. Run `pm note`, type “Check Juniper routing” and use the printed command for the saved number. Return later in the same trial via `pm`, then `pm inbox`. Clear the reminder and retrieve the original note.
6. Use `pm report --facts --audience leadership`. Verify the audience, sources, comparison and saved file. Compare with `pm report --facts --audience partner`. Keep both private during review. Close the trial shell to leave.

## Verification limits

[M1.3 independent adoption](ADOPTION.md), [accessibility checks with assistive technology](ACCESSIBILITY.md) and [operational validation](OPERATIONS-REVIEW.md#pending-operational-validation) remain open. Workplace checks still include managed installation, live tenant permissions, retention, synchronized storage, performance, actual distribution and execution of scheduled jobs. Older 0.16 and 0.17 upgrades and customized environments need separate verification.

A later document edit can hide an earlier revision. Current issue records alone cannot establish historical status or backlog placement. Check the [reporting period](JOURNEYS.md#choose-a-period) and source history before drawing conclusions.

Client-side conflict checks cannot prevent a remote edit after the final read. Local locks do not coordinate separate hosts. After an uncertain write, check the destination and audit log before retrying.

The overview samples up to 100 eligible records per source including history, so a large inventory may show few issues. Files require separate access checks. Unknown assignment, sprint goals, capacity and authorization cannot be inferred from a local status. Use the indicated direct command when permitted. The scan window describes recorded edits and transitions. There is no new last-visit checkpoint.

The Linux check exercises real package installation and replacement in a disposable account directory. It simulates an interrupted installation by moving a launcher, checking refusal, then restoring it. For a separate installation interrupt trial see the [candidate verification](LEVEL2-REVIEW.md). No production credentials, external publication, real scheduler registration, independent adoption or assistive technology observation was attempted. Inspect the review evidence for actual runs, timings and outstanding platforms.
