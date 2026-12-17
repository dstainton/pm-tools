# M6 extended corrections | independent review

> [The product owner accepted M6](../../../ROADMAP.md#authority-and-status) on 2026-12-17 for 0.17.0. Review status below is historical. Workplace and independent human validation remain open.

**[IR20 and IR21 acceptance readiness](READINESS.md)** supersedes earlier operational descriptions where they differ. [IR15 to IR19 report and measurements](FINAL.md).

[PR #128](https://github.com/dstainton/pm-tools/pull/128) · [User guide](../../REFRESH.md) · [Measured results](PERFORMANCE.md) · [Architecture and API evidence](DESIGN.md) · [F01 through F26](../IMPLEMENTATION.md#finding-dispositions) · [Accepted assessment](../README.md)

## Executive summary

A person in a meeting can get a current Jira issue, authorized Confluence page or approved document while the index writer is busy. The result explicitly identifies live extracts and the unverified wider scope. Search and saved investigations still require verified indexed evidence. A detected conflict can withhold an older indexed family until a later verification. For 500 unchanged issues with complete child expansions, the controlled request count including membership fell from 1,027 to 17. One changed issue requested directly took three calls. Read the [experiment conditions](PERFORMANCE.md) before interpreting elapsed times.

Ordinary interactive Today offers one route to refresh, maintenance, confirmed follow-ups, saved questions and meetings. Material declines survive repeated scans. Individual reminders can be moved without hiding evidence restrictions. No automatic schedule changes or inference expansion.

No approval is needed to review the restricted implementation. Independently authorizing partial release of overlapping Confluence inventories, changing the provider admission rules, integrating either PR, releasing or deploying requires a separate decision. Human adoption and workplace validation remain open.

## Independent findings register

The original finding numbers remain in [the implementation record](../IMPLEMENTATION.md). References below are commits on this branch. Named regression groups are in [test_corrective.py](../../../tests/test_corrective.py) with the [earlier tests](../../../tests/test_m6.py) and [complete suite](../../../tests).

| IR | Original findings | Disposition, changes and verification | Remaining boundary |
|---|---|---|---|
| IR01 | F10 F11 | Implemented, ab65632 and e4b5d10, core/knowledge.py. Incidents tests cover 100 to 6 to 6, 4, failure, recovery, accepted counts and scope change. | Calibrate 5% materiality against actual inventory changes. |
| IR02 | F08 F10 F11 F22 | Implemented, ab65632 and d668dee. core/answers.py, commands/knowledge.py, awareness, brief and report. Incidents covers positive, absent, scoped, saved, hybrid fallback and exact results. | Shared reports receive no private diagnostics. Confirm relevance with real audiences. |
| IR03 | F04 F08 F19 F23 | Implemented, ab65632. The knowledge recovery decision and commands/maintenance.py replace a changed folder inventory after approval. Incidents and Library cover stabilization, interruption and churn. | A repeatedly changing folder needs intervention. |
| IR04 | F11 F19 F24 | Implemented, ab65632 and e4b5d10. core/health.py keeps local dates per incident. Incidents covers independent deferral, deterioration, recovery and recurrence. | Weekdays exclude weekends only. No background notification service. |
| IR05 | F17 F18 F19 | Implemented, ab65632 and e4b5d10. Typed incidents route to actions independently of text. Incidents tests contradictory messages and corrupt reminder storage. | Unknown causes require investigation. |
| IR06 | F03 F05 F07 | Implemented with tenant validation pending, d8c0ffe. core/jira_refresh.py, knowledge_sources.py and http.py. Batched verifies equal references, removals and fallback. | Still linear bytes and processing. Incomplete child windows cost more requests. Current vendor pages could not be fetched directly. |
| IR07 | F02 F04 F05 F06 F07 F20 | Implemented, d8c0ffe, d668dee and e4b5d10. pm.py, commands/knowledge.py and core/live.py. Batched, Immediate and Everyday cover modes, scopes and conflicts. | Incremental uses full identity overlap. Live reads do not update the index. A product requires configured member streams. |
| IR08 | F06 F07 F16 | Implemented with conservative withholding, d668dee and 5c1046f. core/live_checks.py and knowledge.py. Immediate and Integration interleave live reads with collection and test sibling access, denial, identity and older revisions. | No independent publication of unverified generations. Application locks are local. |
| IR09 | F04 F05 F10 | Implemented, 745048e. commands/schedule.py, register-pm-task.ps1, core/health.py and knowledge.py. Everyday and Maintenance verify generated jobs, cadence, lock conflicts and legacy defaults. | Real registration, sleep and reconnection require operator observation. |
| IR10 | F23 F26 | Implemented, 745048e and 5c1046f. pm.py and commands/intentions.py. Integration tests interactive entry, failed Today, plain and JSON dispatch. | Human discovery remains unobserved. |
| IR11 | F13 F19 F24 | Implemented for established selections, 745048e. intentions.py, maintenance.py and existing private_context. Integration checks reopening after repair. | Explicit saves and committed pages only. No inferred obligations or unsaved draft recovery. |
| IR12 | F12 F18 F23 F25 F26 | Implemented on revised paths, 745048e and e4b5d10. Menus, approval defaults, scoped recommendations and bounded excerpts. Everyday and Intentions verify navigation and dispatch. | Observe reading burden, keyboard use and assistive technology. |
| IR13 | F08 F09 F20 | Implemented metadata diagnosis with restrictions, 06f39cc. core/file_sources.py and guided Doctor. Diagnostic and WindowsSafety check exclusion reasons, no content reads and ordinary Win32 handles. | LAN, OneDrive, SharePoint and managed providers remain unverified. |
| IR14 | F03 F04 F05 F16 | Measured, b95e809. [Experiment](../../../scripts/measure_corrective.py), 48 original and 72 corrective observations including visibility, denial, timeout, interruption and concurrent reads. | Synthetic timing with tracing. Confirm real quotas, latency, response shapes and power use. |
| IR15 | F05 F10 F19 | Implemented, f5b670c and 4261901. Per-source refresh and explicit continuation. Independence tests cover CLI, Today, Doctor and adaptive scheduling. | Scheduled wake and real cadence require observation. |
| IR16 | F03 F06 F07 F16 | Implemented, 67cc211, 4261901 and b1bec5d. Complete family checks, direct denial recovery and omission handling. Families and SelectionTests cover saved and shared use. | Eventual consistency and tenant access require confirmation. |
| IR17 | F10 F11 F19 | Implemented, c829db5. Independent episodes, recovery, escalation, critical alerts and storage failures. Lifecycle and Incidents cover persisted dates. | Recovery must be observable. Old incompatible keys may need new dates. |
| IR18 | F05 F16 | Implemented, 927d371, 67cc211 and b1bec5d. Indexed family lookup and transactional upgrade. [Trials](FINAL.md) include process interruption and up to 100,000 records. | Allow space and time for first open. Repeat on approved devices. |
| IR19 | F03 F05 F07 | Implemented, c753edc. Verified paginated history batching, endpoint fallback, first-insert optimization and progress. History tests and [paired trials](FINAL.md) cover degraded paths. | Incomplete comments remain individual. API and quota confirmation pending. |
| IR20 | IR16 IR17 IR18 | Implemented. [Collective rechecks, incident routing, concurrency and costs](READINESS.md). Recovery tests include approval, interruption, stale expansions, authorization, moves and recurrence. | Validate permission transitions, quotas, provider paths and usability at work. |
| IR21 | IR19 | Implemented. [Jira history compatibility](READINESS.md#jira-history). Dates tests cover raw and normalized forms, legacy records, citations, as-of filtering and endpoint equivalence. | Ambiguous numeric creation times require independent confirmation. |

## Returning to work

These comparisons describe executable paths and synthetic exercises. They are not participant observations.

| Situation | Previously | Current path and remaining work |
|---|---|---|
| Return after two weeks | Read Today, remember how to find catch-up and check status separately. | Open Today, accept tasks, inspect the comparison date and gaps. Choose catch-up, refresh or saved selections. No checkpoint means no assumed history. |
| APP-123 changes | Wait for a project scan or inspect Jira manually. | Choose Refresh and enter APP-123 and a question. Read the attributed extracts. Update the index before reusing the change in saved work. |
| A page changes during a meeting | Check the source separately or start collection. | Paste the page link into Refresh. Check the approved hierarchy and source link. |
| Terminal closes | Decide whether to restart. | Return to Doctor and continue the eligible checkpoint. Approve a new inventory only for a changed root. |
| A source disappears | Interpret a symptom and choose a separate command. | Use the recommended access, binding or folder route. Check permissions or approve a replacement, then verify. |
| An interruption must wait | Defer every open issue together for one day. | Pick one check, choose a date and keep other checks active. |
| A saved question matters again | Remember a name or reconstruct search scope. | Choose the dated question and reopen with its saved scope. |
| A search misses evidence | A repeated degraded scan could appear healthy. | Review the persistent warning before interpreting either hits or a miss. Confirm the original. |
| Repair interrupts work | Reopen the question or meeting independently. | Accept the maintenance detour after reopening. Returning from Doctor rechecks the same selection. |
| An unfamiliar task arises | Look up command names. | Choose an intention on the first page or press m. Enter returns at numbered menus. |

## Verification and review boundary

- Assessed main [70dec40eea281ec0694d1108b7476991ce620974](https://github.com/dstainton/pm-tools/commit/70dec40eea281ec0694d1108b7476991ce620974). Open [PR #127](https://github.com/dstainton/pm-tools/pull/127) dependency [ebe6e725025eda0bbe40ec9a517aaba1c5114c7c](https://github.com/dstainton/pm-tools/commit/ebe6e725025eda0bbe40ec9a517aaba1c5114c7c). Reviewed M6 baseline [c98cbba41935e0d817921e76eba5389ab6fb0bab](https://github.com/dstainton/pm-tools/commit/c98cbba41935e0d817921e76eba5389ab6fb0bab).
- Frozen [corrective build e4b5d10823e8336e45a1adeb87730f8b6f2141ed](https://github.com/dstainton/pm-tools/commit/e4b5d10823e8336e45a1adeb87730f8b6f2141ed) ran 1,057 tests in 197.367 seconds under Debian 13 and Python 3.13.5. One Win32-only skip. [Push](https://github.com/dstainton/pm-tools/actions/runs/50052694886) and [PR](https://github.com/dstainton/pm-tools/actions/runs/50052705137) passed Ubuntu Python 3.9 and 3.13 and Windows 3.13. The [subsequent hardening](https://github.com/dstainton/pm-tools/commit/5c1046ff05d46d7bba0011e9802835335ae5d29e) passed 60 focused tests with one platform skip. [PR #128](https://github.com/dstainton/pm-tools/pull/128) records the exact final review SHA and reruns including documentation.
- A new disposable environment installed the reviewed checkout, initialized an isolated profile and upgraded from a local archive at the same version. Both dry-run and applied configuration reviews preserved the profile byte for byte, including a credential reference, custom model endpoint, disabled embeddings and comment. Installed help and JSON status succeeded. No production credentials, organizational records, remote writes, model calls or schedule registration were used.
- Earlier runs found a local name collision, a test helper refusing the expected inventory failure, a URL treated as a character list and missing bulk API compatibility. The first broad run caught an extra format warning. Intentional exclusions are counted in diagnosis without duplicating the normal warning. A navigation fixture lacked a required anchor. The installed upgrade with a verified folder also exposed an incorrect unused-setting warning. Treat file_roots as user data in core/config_template.py. The configuration review regression checks byte preservation. These issues were corrected and retested. See [measurement corrections](PERFORMANCE.md) for the initial fixture and scope limits.
- One [earlier Windows push job](https://github.com/dstainton/pm-tools/actions/runs/50053918501/job/154307126898) refused an inbox save during the four-process trial. The sanitized error does not identify the precise OS failure. The matching PR build and both next Windows runs passed. Apply the existing bounded replacement retry to inbox and comparison checkpoints. A [fault-injection test](../../../tests/test_inbox_storage.py) verifies the same closed temporary file is retried only for known Windows errors and permanent failure preserves the original. No Jira filing, note creation or remote write is repeated.
- After separate acceptance of #127, reconcile the PR base, inspect the effective changes and rerun verification before any integration. Keep workplace use paused pending independent review.

## After acceptance

Follow [upgrade and backup instructions](../../../INSTALL.md#update-an-existing-installation). Validate one authorized Jira issue with restricted comments, moved work, removal and a changed membership. Compare bulk and direct reads before trusting the optimization. Repeat with a permitted wiki page and a denied sibling. Follow [the folder checks](../../FILES.md#windows-folder-validation), [scheduler guide](../../AUTOMATION.md#knowledge-refresh) and [independent adoption protocol](../../ADOPTION.md). Observe both PowerShell hosts, narrow windows, a screen reader and an unaided two-week return. Stop on unexpected access, missing warnings, provider downloads or conflicting revisions. Record counts, timings and sanitized symptoms only.
