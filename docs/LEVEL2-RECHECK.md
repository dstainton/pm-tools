# Level 2 | Assignment coverage

This record concerns PR #132. See the [subsequent product completeness review](LEVEL2.md#product-completeness-review) for J01 through J08.

## Implementation acceptance

On 2026-12-18, product owner Drew Stainton accepted the [Level 2 implementation at 5ee523d](https://github.com/dstainton/pm-tools/commit/5ee523d956431766f41a717973d6342ebfd8ba93) in [PR #132](https://github.com/dstainton/pm-tools/pull/132). Independent review confirmed the final R5 corrections for failed assignment searches and repeated continuation tokens. All findings R1 through R10 are resolved.

The [push checks](https://github.com/dstainton/pm-tools/actions/runs/50414481496) and [pull request checks](https://github.com/dstainton/pm-tools/actions/runs/50414486105) passed at the accepted commit. The candidate remains unpublished at `0.19.0rc1`. [Workplace, accessibility, operational and M1.3 checks](LEVEL2.md#verification-limits) remain open. The historical records below describe the status and evidence at each earlier revision.

## Assignment failures and recovery

2026-12-18. Independent review of [8b701d6](https://github.com/dstainton/pm-tools/commit/8b701d6a21dc203f28abc3f59b1b4692698915b9) confirmed the [four UTC cases](#bounded-assignment-searches). The final R5 review covered search failure and pagination at the configured limit. R1 through R4 and R6 through R10 had already passed.

The [CLI tests](../tests/test_me_coverage.py) use disposable profiles and synthetic Jira responses. The snapshot used `pm me --plain --refresh`. The date and sprint summaries added `--since 2026-12-01` and `--workstream WT --sprint open` respectively. For each selection, detailed searches returned HTTP 401, 403 or 503 after a valid report. Sprint membership, board and sprint checks succeeded.

| Installed build | Result in all nine cases |
|---|---|
| 07247eb | Stopped on the first failed search, explained the cause and preserved the file. |
| 8b701d6 | Exited successfully and replaced the report with no findings. |
| R5 correction | Exited unsuccessfully, identified each failed search and preserved the file byte for byte. |

The corrected snapshot attempted one detailed search. Each summary attempted both. A first run with access denied created no report. After recovery, `--cached` fetched the affected searches again. The terminal distinguished sign-in, permission and service failures without printing the synthetic secret or response body. When a search succeeded or an earlier page supplied usable findings, the terminal and Markdown kept the evidence and identified the failed search with [recovery guidance](EVERYDAY.md#check-assignments-and-blockers).

With a maximum of two and page size one, ALT-13 and ALT-14 arrived on successive pages with the same continuation token. Both builds flagged limited coverage and retained the two findings. After restoring valid pagination and replacing ALT-14 with ALT-20, 8b701d6 reused ALT-14. The correction made two completed-work requests and no open search on `--cached`, showing ALT-20. A valid continuation at the limit and a confirmed final page at that limit both needed zero assignment requests on subsequent reuse. Only the capped result carried a warning. The three scope and sprint checks remain live.

All 83 focused checks passed locally. All ten assignment tests also passed against the installed candidate, including the four UTC cases below. The PR records full suite and hosted checks. Live Jira and workplace permissions remain unverified.

## Historical verification at 8b701d6

2026-12-18. This correction on [PR #132](https://github.com/dstainton/pm-tools/pull/132) follows the independent review of [07247eb](https://github.com/dstainton/pm-tools/commit/07247ebb2d21f36737910ed731e55211d30651f0). The reviewer cleared R1 to R4 and R6 to R10 and confirmed the earlier R5 fixes. The remaining R5 question concerns incomplete assignment searches. The PR records the final revision and local and hosted results. At that revision, independent review and product owner acceptance were still open.

## Bounded assignment searches

The reviewed implementation fetched open assignments before collecting limitations. Both searches used the ordinary list cache. The UTC margin could therefore consume the allowance without communicating Jira’s continuation to the report. The terminal’s general caution did not identify the affected search and the saved file had no warning.

[CLI regressions](../tests/test_me_coverage.py) run with disposable profiles, synthetic UTC data and comments disabled to isolate search requests. WT inherits project ALT. The active sprint covers 2026-12-01 through 2026-12-14. No assignments are open. ALT-15, resolved at 08:00 UTC on the 15th, precedes ALT-13, resolved at noon on the 13th. The first response at a limit of one has `isLast=false` and a continuation token. Run the following against this fixture.

```text
pm me --workstream WT --sprint open --plain --refresh
pm me --workstream WT --sprint open --plain --cached
```

| Eligible | Maximum | Page size | Shown on both builds | 07247eb warning | Corrected coverage | Completed-work requests on refresh |
|---:|---:|---:|---:|---|---|---:|
| 1 | 1 | 1 | 0 | None | Incomplete | 1 |
| 500 | 500 | 100 | 499 | None | Incomplete | 5 |
| 500 | 501 | 100 | 500 | None | Complete | 6 |
| 499 | 500 | 100 | 499 | None | Complete | 5 |

The installed wheel and source agreed. The terminal and Markdown retained identical issue sets and coverage on cache reuse. Refresh made 5, 9, 10 and 9 requests respectively, including one open search and three scope and sprint checks. Each cached run made only those three checks. The sixth completed-work request in the 501 case asked for one record. A confirmed final page exactly at the maximum needs no extra request.

With a limit of one, the earlier file said only “No confirmed completions in this window” under Finished. The corrected terminal and file include the following guidance.

```text
Incomplete evidence for completed work.
A search limit or an unfinished request may hide assignments.
Check Jira for missing work or narrow the scope and run again with --refresh.
```

The corrected file qualifies the empty section. ALT-13 remains outside the retrieval allowance in that case. A narrower selection can help. Repeating the same capped search cannot guarantee more evidence.

The 78 focused checks include partial open assignments, genuinely empty results, interrupted and malformed continuations, invalidation of an earlier complete result, rejection of list-only cache entries, snapshot counts, UTC boundaries, project inheritance, comparison history and shared readers. The [existing cache](../core/cache.py) retains its account scope and expiry rules. A new search key isolates assignment results and stores a completeness flag with the minimized records. No migration, broader access or extra retrieval was introduced.

The unpublished Linux verification wheel has SHA-256 `04a24c5478b2bafa446446c36cf1335b9a3f30afa55c6ff44947d848f596a2dd`. The digest applies only to this build. Real Jira behaviour, workplace permissions, assistive technology and [independent adoption](ADOPTION.md) still need human validation.

## Historical verification at 07247eb

The delivery, sprint and overview observations and build digest below apply to [07247eb](https://github.com/dstainton/pm-tools/commit/07247ebb2d21f36737910ed731e55211d30651f0).

2026-12-18. [PR #132](https://github.com/dstainton/pm-tools/pull/132) remains the review location for the unpublished 0.19.0rc1 candidate. This follow-up starts at [412d8a1](https://github.com/dstainton/pm-tools/commit/412d8a1bf0e5a9142d74c167da624b37e77986c6). The independent reviewer passed R1, R3, R4, R6, R7, R9 and R10 at that revision. R2, R5 and R8 returned for independent review at that stage.

See the [original implementation record](LEVEL2-REVIEW.md), [first corrections](LEVEL2-CORRECTIONS.md) and [assignment inventory](LEVEL2.md). The PR records the final revision and platform checks. All accounts and responses used here are synthetic.

## Delivery

[Standalone publishing](../tests/test_publish.py), [reports and briefs](../tests/test_cli_end_to_end.py) use the same reviewed file and approval path. A paired run used an existing Confluence page at version 4, its update to version 5, a global label and a text webhook. The same responses were exercised against an archive of 412d8a1 and the corrected code.

| Response or setting | 412d8a1 | Current result |
|---|---|---|
| Label HTTP 200 with HTML sign-in or empty JSON object | Three successes including Teams | Page success, label uncertain, no Teams request |
| Webhook HTTP 200 with embedded HTTP error 429 | Three successes | Page and labels successful, webhook failure |
| Webhook set to `pending-configuration` | Approval and both wiki writes before local rejection | No lookup, approval or send |
| HTTP 202 with empty body | Uncertain | Accepted, unconfirmed and unsuccessful exit |

The publisher validates all destinations locally before discovery. A page confirmation requires HTTP 200 JSON with the right page identity, type, space, title and version. For creation with embedded labels, the response must also confirm the requested global names. Missing evidence retains the verified page ID and stops the sequence. A separate label operation requires a valid results list covering all requested names. See the Confluence REST references for [content](https://developer.atlassian.com/cloud/confluence/rest/v1/api-group-content/) and [labels](https://developer.atlassian.com/cloud/confluence/rest/v1/api-group-content-labels/).

The existing webhook sends only a JSON `text` field. Recognized retired Office connector hosts are refused. The only affirmative text response recognized from a compatible endpoint is HTTP 200, plain text `1`. That acknowledges the endpoint request. It cannot verify a flow run, channel visibility or readership. Empty, arbitrary or malformed acknowledgements give no positive evidence. A reported error takes precedence over HTTP success. A 202 response indicates acceptance only. No new integration, permission, flow or migration was added.

The owner identified the retirement of Office 365 connectors. See Microsoft's [retirement notice](https://devblogs.microsoft.com/microsoft365dev/retirement-of-office-365-connectors-within-microsoft-teams/), [incoming webhook guidance](https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/add-incoming-webhook) and [connector response guidance](https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/connectors-using). The review environment denied live access to the Microsoft and Atlassian documentation hosts. Current provider wording, tenant behaviour and endpoint compatibility require independent verification. Keep Teams disabled pending an approved compatible destination. Workflows support requires a separate owner decision.

The regression cases cover confirmation and cancellation, changed files, required parents, private preparation, labels of the wrong scope, missing identifiers, redirects and timeouts. A synthetic webhook whose path resembles Jira search receives one attempt even on HTTP 429. The audit keeps the successful prefix of the sequence. The original file remains available. [Recovery](EVERYDAY.md#check-delivery) requires checking the actual destinations and completing only missing work.

## Sprint windows

[Assignment tests](../tests/test_me.py) cover the inherited ALT project in workstream WT. The reviewed code chose Jira ID 138 (ALT Sprint 7 in June) for the bare number 138. The corrected command stops before issue search and lists both choices. `--sprint id:138` selects June. `--sprint "ALT Sprint 138"` and `--sprint id:905` select December. The number still works without a conflict. With equal latest closed end dates, reversing the response previously changed the answer from 905 to 138. Both orders now require clarification. Copies with the same ID count once.

For the default active sprint from 2026-12-01 to 2026-12-14, the old upper bound was `resolved <= "2026-12-14"`. The screen and Markdown included a 17 December edit and comment. The corrected search retains assignment and project scope, adding these date conditions with a one-day allowance for Jira account time zones.

```text
resolved >= "2026-11-30" AND resolved < "2026-12-16"
```

Local filtering requires a resolution instant from 2026-12-01 00:00 UTC up to but excluding 2026-12-15 00:00 UTC. Tests include the first midnight, noon on the last day and 18:59:59 at UTC-05:00 on the 14th. They exclude the previous second before the window and midnight immediately after. Current open work remains visible separately. Latest edits use the same bounds. A one-comment limit still reached the last in-window comment on page two after skipping later comments. A cap on issues or an unreadable thread can leave incomplete evidence. Saved comparison history stays unchanged.

The first full run exposed a rendering caller that supplied only a start and report date. The renderer now uses that report date as its end when absent. Sprint selection still requires both dates. The existing [citation test](../tests/test_reference_links.py) exercises this distinction. Other window callers retain their original behaviour.

## Overview

[Overview regressions](../tests/test_home.py) exercise all six perspectives. On 412d8a1 the two limited sources produced five suggestions. Jira alone without an index produced four. A relative store repeated its warning four times with Jira alone. The same inputs now yield three actions, three actions and one storage warning respectively. One Doctor visit can carry both reasons. Waiting or blocked access can displace a live action. Source-specific checks retain their own scope. The active profile stays pinned where safe. `pm help roles` includes coverage and return commands.

The installed launcher ran in a Linux pseudo-terminal outside the checkout with a disposable profile containing spaces. Each scenario ran once per width and perspective, with no input. All 96 runs exited successfully. Rows below estimate wrapping from captured lines. Longer paths and additional warnings can still require scrolling.

| Synthetic situation | Rows at 80 columns | Rows at 60 columns |
|---|---:|---:|
| Two limited sources | 20–22 | 22–24 |
| Expired Jira evidence | 15–17 | 16–19 |
| Interrupted scan | 15–17 | 16–19 |
| Denied Jira access | 14–15 | 17–19 |
| Held evidence warning | 20–22 | 23–25 |
| Access denial and service wait | 11 | 14–15 |
| One Jira workstream without an index | 10–12 | 12–16 |
| Relative storage | 6–7 | 8–11 |

## Build and limits

The local Linux verification wheel has SHA-256 `8387cb7bb69c067e293ef0a2f75850649cdc8e81fee3b3b5f6cbddae219cb997`. The digest identifies this build only. [Rebuild and lifecycle instructions](CONTRIBUTING.md#candidate-build) use the [0.18.0 baseline](https://github.com/dstainton/pm-tools/commit/b8513148545061b2476053f577b1898a5e867304). [Installation and rollback](../INSTALL.md) and the retained-state requirements are unchanged.

Independent workplace validation remains open for real permissions, managed deployment, assistive technology, shared folders, retention, live publishing and [M1.3 adoption](ADOPTION.md). [ADR 0004](decisions/0004-terminal-entry.md) remains proposed. Product owner acceptance was outstanding at 07247eb.
