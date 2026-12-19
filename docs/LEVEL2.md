# Start with pm | Review guide

**Implementation accepted on 2026-12-18.** Product owner Drew Stainton accepted [PR #132](https://github.com/dstainton/pm-tools/pull/132) at [5ee523d](https://github.com/dstainton/pm-tools/commit/5ee523d956431766f41a717973d6342ebfd8ba93) after successful independent review. [All findings R1 through R10 are resolved](LEVEL2-RECHECK.md#implementation-acceptance).

The candidate remains unpublished at `0.19.0rc1` and builds on [0.18.0](https://github.com/dstainton/pm-tools/commit/b8513148545061b2476053f577b1898a5e867304). See [build and verification](CONTRIBUTING.md#candidate-build), [installation and rollback](../INSTALL.md) and [design](ARCHITECTURE.md). [ADR 0004](decisions/0004-terminal-entry.md) remains proposed.

[Original candidate verification and six terminal sessions](LEVEL2-REVIEW.md) · [First corrections at 412d8a1](LEVEL2-CORRECTIONS.md) · [Assignment coverage and earlier review evidence](LEVEL2-RECHECK.md)

## Command inventory

Both `pm` and `pm-tools` retain the same 32 entries. The plain interactive launch now shows an overview. A redirected launch and explicit help show orientation. Use `pm help all`, `pm help roles`, `pm help report` or `pm report -h --advanced`. No command was added for a persona.

| Entries on both sides | Current behaviour | Regression modules under tests |
|---|---|---|
| help, init, setup, doctor, update | Short and full help, optional sample, verified connection, one repair, reviewed wheel and separate settings review | test_help, test_home, test_onboarding, test_guided, test_credential_recovery, test_update |
| products, workstreams, assess, coverage, discover | Scope, membership, project assessment and coverage remain explicit. Frozen experiments retained | test_products_cmd, test_workstreams_cmd, test_assess_command, test_discovery |
| today, do, changes, triage | Explicit daily numbers, preview, scoped comparison and queue | test_today, test_changes, test_continuity, test_cli_end_to_end |
| me, show, daily | Assignments, exact issue lookup and meeting window | test_me, test_me_coverage, test_daily_window, test_cli_end_to_end |
| lint, ready, refine, review | Check, plan, draft and approve separately | test_readiness, test_refine, test_review_queue, test_writes |
| note, inbox, knowledge, brief | Private capture, retrieval, live or indexed evidence and meeting preparation | test_home, test_personal_workflows, test_knowledge, test_m6 |
| report, metrics, release-notes, publish | Audience-specific drafts, measures, release summaries and approved distribution | test_audience, test_leadership, test_metrics, test_role_reports, test_publish |
| schedule, warm, mcp | Deliberate automation and integration entry points | test_schedule, test_operational, test_cli_end_to_end, test_help |

The old Today selector had 18 tasks with workstreams. **P** marks the ten also available with just a project. The eleventh project task was assessment. Each row replaces one shortcut. Commands use fictional Juniper data. Only run them against an authorized fixture.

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
| Refinement | `pm lint` | test_readiness |
| Planning | `pm ready --plan` | test_readiness |
| Assignments | `pm me` | test_me |
| P Search | `pm knowledge ask "Juniper routing" --lexical` | test_knowledge |
| P Setup and optional AI | `pm setup` or `pm setup --section model` | test_guided, test_local_models |
| Project only | `pm assess` | test_assess_command |

The sign-in shortcut **s** remains in setup and guided Doctor. Targeted refresh includes one issue or page, folder or document, epic, scope, hierarchy, register, auto, full, incremental, continuation and verification. Review [recovery](MAINTENANCE.md) for permissions, reminders, schedules, settings and source maintenance. After repair, repeat only an unfinished read. Verify remote state and the audit log before retrying a write.

### What changed for existing users

- `pm today --guided` and interactive project-only Today lead to the overview. Regular Today with workstreams still builds the list. There is no automatic task selector after an outcome. Private resume and targeted refresh retain selectors for the item to act on.
- Plain interactive setup and `pm setup --guided` share verified onboarding. Project-link automation, explicit field edits, `pm init`, `pm setup --review` and section commands remain. Assessment, adding a group and opening Today are independent choices.
- The Windows Git bootstrap and `-FromPath` are retired. Review any script that invoked those installer options before switching. Use the [wheel installer](../INSTALL.md) for Windows and the same Python helper on macOS and Linux. Current software update requires a supplied digest and artifact. No automatic Git, pip or unrelated environment replacement. Keep older virtual environments intact. Editable installs use the [contributor path](CONTRIBUTING.md). Check [settings and rollback](../INSTALL.md#update-an-existing-installation) separately. See test_update and scripts/check_install.py.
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

1. Start the [disposable Windows trial](../INSTALL.md#isolated-windows-review). Check both versions, `pm` and `pm help`. Stop here without a training project. Never enter production information in this trial.
2. With an approved synthetic tenant, use `pm setup` and an environment reference. Confirm the project, then run `pm assess`. Add Routing through setup. Check membership. Only with storage approval run `pm knowledge sync --source jira`. Inspect coverage with `pm knowledge status`.
3. Open `pm --perspective analyst`. Save with `pm setup --perspective analyst` if desired. Try `pm --perspective scrum-master`, then reopen `pm` to check the saved choice.
4. Start without the training token variable in the trial process. Check that `pm` withholds findings. Restore the variable through the approved tool. Run `pm doctor --guided` and check sign-in. Verify any incomplete source before relying on it.
5. Run `pm note`, type “Check Juniper routing” and use the printed command for the saved number. Return later in the same trial via `pm`, then `pm inbox`. Clear the reminder and retrieve the original note.
6. Use `pm report --facts --audience leadership`. Verify the audience, sources, comparison and saved file. Compare with `pm report --facts --audience partner`. Keep both private during review. Close the trial shell to leave.

## Verification limits

[M1.3 independent adoption](ADOPTION.md), [accessibility checks with assistive technology](ACCESSIBILITY.md) and [operational validation](OPERATIONS-REVIEW.md#pending-operational-validation) remain open. Workplace checks still include managed installation, live tenant permissions and publishing, retention, synchronized storage, performance and real schedules. Older 0.16 and 0.17 upgrades and customized environments need separate verification.

The overview samples up to 100 eligible records per source including history, so a large inventory may show few issues. Files require separate access checks. Unknown assignment, sprint goals, capacity and authorization cannot be inferred from a local status. Use the indicated direct command when permitted. The scan window describes recorded edits and transitions. There is no new last-visit checkpoint.

The Linux check exercises real package installation and replacement in a disposable account directory. It simulates an interrupted installation by moving a launcher, checking refusal, then restoring it. For a separate installation interrupt trial see the [candidate verification](LEVEL2-REVIEW.md). No production credentials, external publication, real scheduler registration, independent adoption or assistive technology observation was attempted. Inspect the review evidence for actual runs, timings and outstanding platforms.
