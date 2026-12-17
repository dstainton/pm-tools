# M6 acceptance readiness | IR20 and IR21

> [The product owner accepted M6](../../../ROADMAP.md#authority-and-status) on 2026-12-17 for 0.17.0. Review status below is historical. Workplace and independent human validation remain open.

[PR #128 and exact review head](https://github.com/dstainton/pm-tools/pull/128) · [Register](README.md#independent-findings-register) · [Recovery guide](../../REFRESH.md) · [Earlier 15 to 19 review](FINAL.md) · [Original workplace scenarios](../SCENARIOS.md)

This round starts at [311fe93](https://github.com/dstainton/pm-tools/commit/311fe93df20b9cc5eb4bacd6fa4499ca3bf42449). The [tested implementation](https://github.com/dstainton/pm-tools/commit/698b7fb147307cb1f77e378e71258bd7fc11c1f5) stays on #127. The PR records the final documentation revision, suite totals and hosted runs. Independent acceptance is outstanding. No version change, merge, release, production registration or workplace access.

## IR20 | Collective recovery

**Implemented.** A timeout affecting 100 issues used to leave 100 individual checks even after a successful batch and verification. The replay now clears all 100. Doctor can also recheck the group against a still-current complete inventory in one approval. A new comment after a matching read previously led back to the same ineffective verification. Doctor now orchestrates a fresh issue and child read. It can confirm the independent candidate without collecting an entire project. A separate approval covers source verification when the index needs new evidence.

[Live selection](../../../core/live.py) validates the configured boundary, including project membership, page ancestry or approved folder protections. Workstream recovery retains the validated issue keys once membership is known. It makes no new workstream claim. Failure during membership discovery cannot establish which issues were selected. Repeat the named selection after restoring access. An uncollected source has no indexed copies to restore.

[Checks](../../../core/live_checks.py) record each family of parent and children. [Recovery](../../../core/live_recovery.py) operates only on outstanding checks for one authorized source. The account, credential, configuration, generation status and original deadline still govern eligibility. Direct reads never insert live bodies into the index. An approved recheck can release an existing exact copy only after fresh access to the complete family, no known revision regression, no competing hold and agreement with the eligible generation. It never advances the verification time. Ordinary live reads cannot release earlier holds by themselves.

| Observation | What it establishes and how to proceed |
|---|---|
| Matching read | Leave available copies unchanged. Retain the comparison through the next independent scan. |
| New or changed observation | Withhold conflicting indexed copies. Collect the change independently. A later scan must include the stable parent and child set with matching or demonstrably newer revisions. |
| Timeout, lost connection, server failure, cancellation, login failure, service limit or request budget | No proof of present permission or change. Withhold attempted families and preserve prior stronger restrictions. Recheck eligible Jira keys together. Restore login first. Honour the wait even across sessions. |
| Not reached | Known members after the interruption have a separate cause. Their copies stay protected pending a fresh check. They acquire no inferred denial. |
| Partial, malformed or ambiguous batch | Inventory remains strict. Targeted reads accept only uniquely identified, validated families. Report an incomplete selection without returning partial extracts. Separate an omission from a denial. Retry omitted keys together, then use individual reads for repeated omissions, ambiguous batches or unsupported bulk recovery. A malformed child cannot establish access. |
| Confirmed denial, conflicting overlap, previously missing resource returning | Individual authority required. Neither search, bulk expansion nor a concurrent older read can remove this restriction. Restore access first. |
| Specific missing response | A later full omission can retire the warning. Keep the restriction on reappearance. A child error or bulk omission cannot demonstrate parent absence. |
| Inventory behind, child set differs, same-time edits, restored comments or changed bytes | Keep the family out of answers. Check individually against the candidate, including separate child endpoints, page ancestry or file bytes. A known older response stays blocked. For repeated disagreement check access, location and revision with the owner before retrying. |
| Moved or reused identity | Track a stable Jira ID across an inventory move and require an individual check under the approved project. Protect conflicting aliases. Unresolved identity changes require review. Recheck the current Confluence plan and page identity. No new scopes, exclusions or permissions. |

Recovery uses the process writer lock, leaving immediate reads available. Each completed group commits atomically. A hard stop can cost the in-flight group. Ordered outstanding checks, cause, attempt count, fingerprint, private locator and reminder episode survive restart. Recheck details show opaque codes first and confirmed identifiers only after fresh verification. Purge removes the local source checks and waits. Earlier markers without a locator are matched to existing indexed metadata by digest. An irrecoverable hash alone cannot identify a previously removed item. Review the original scope and verify again when access returns. Protect the private database and backups.

The default pass covers up to 200 items with 400 HTTP attempts, including pagination and retries. Jira groups contain at most 100 keys. One retry per eligible read and three shared retries per pass. A service wait over five seconds stops the request. Persistent waits also cover failures before membership is known. Repeated transport failures back off from five seconds to five minutes, respecting longer service waits. No automatic polling or new worker pool. An unusually large family must fit a single pass. Use the [documented budget](../../REFRESH.md#direct-commands) after assessing the cost.

## Jira history

**IR21 implemented.** The supplied [Atlassian Issues examples](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) show `1492071429` on POST `/rest/api/3/changelog/bulkfetch` and `1970-01-18T06:27:50.429+0000` on GET `/rest/api/3/issue/{issueIdOrKey}/changelog`. The number interpreted as milliseconds gives that exact instant. Seconds would give 2017-04-13 at 08:17:09 UTC. The examples alone do not establish a universal unit. Direct retrieval of the official page and [OpenAPI document](https://dac-static.atlassian.com/cloud/jira/platform/swagger-v3.v3.json) returned proxy HTTP 403. The generated [group](https://github.com/MrRefactoring/jira.js/blob/bcc65102a25ef5c3b6ad1baf5661f1d21a593aab/src/cloud/models/issueChangeLog.ts) uses [Changelog](https://github.com/MrRefactoring/jira.js/blob/bcc65102a25ef5c3b6ad1baf5661f1d21a593aab/src/cloud/models/changelog.ts) with optional date coercion. JavaScript numeric dates use milliseconds. This is corroborating implementation evidence, insufficient to trust arbitrary numeric payloads.

- [Collection](../../../core/knowledge_sources.py) uses complete individual pagination when a bulk or expanded history contains an uncertain date. It requires the same event IDs. A mismatch stops verification. No stale expansion is substituted. The authoritative raw representation and route stay available separately from normalized metadata.
- [Normalization](../../../core/jira_time.py) preserves date-only precision. Offset instants, including Z and offsets with or without a colon, compare in UTC at microsecond resolution. Reject impossible dates, naive instants, excess precision and arbitrary numeric or structured values. The individual response can still establish the event without establishing its date.
- Compatible spellings share a reference, child digest and search time. Different content, dates and unsupported originals remain distinct. Raw representation and route can be refreshed on an unchanged revision. Old numeric records are possible. Normalize on retrieval and again at the citation boundary. Existing evidence stays in place until verified recollection. A legacy reference may retire on recollection. Reopening a saved investigation runs its question again. Exact inspection never substitutes a different revision.
- Dated questions exclude unknown or later events before applying the answer limit. Order selected changes by date with deterministic ties. Undated changes carry a gap and cannot establish timing. Decision effective dates and supersession still use the decision records. A date filter cannot reconstruct historical project state. Reports retain their existing audience and evidence gates. The experimental discovery importer is unchanged. The approved collector supplies canonical event time or null to the shared search index.
- The generated [bulk issue response](https://github.com/MrRefactoring/jira.js/blob/bcc65102a25ef5c3b6ad1baf5661f1d21a593aab/src/cloud/models/bulkIssueResults.ts) describes omissions and [errors by ID](https://github.com/MrRefactoring/jira.js/blob/bcc65102a25ef5c3b6ad1baf5661f1d21a593aab/src/cloud/models/issueError.ts). The additional positional error shape used in the internal challenge is synthetic. It is accepted only for disjoint failed positions matching the omitted keys. Neither shape is taken as direct proof of denial.

## Internal challenge and reproduction

An independent agent challenged [b3e1adb](https://github.com/dstainton/pm-tools/commit/b3e1adb82f523a34c770ccfead9701cd6badcfc8) using original synthetic service responses, overlapping sessions and the workplace scenarios. It repeated the consequential cases against [5cd3d22](https://github.com/dstainton/pm-tools/commit/5cd3d22976ef6aa35fef0064177e4e3653044f1a). The following results include the subsequent corrections.

| Challenge | Observed result after correction |
|---|---|
| Stale bulk comments or same-time parent from search contradict direct reads | Both families stay withheld. Fresh individual checks replace search fallback. |
| Changed record alongside denial, lost locator on deletion, moved key and alias collision | Doctor offers independent verification even while a denial remains. Retain authorized locators through omission. Follow stable IDs. |
| Overlapping 429 and success, or 429 during membership | The deadline survives. Early recovery sends zero requests. |
| Existing malformed creation and modification dates, date-limited saved question, conflicting fallback IDs | No concatenation crash or invented blocker date. Filter before truncating. Divergent history cannot pass verification. |
| 99 successes with one identified failure | First recheck originally cost 298 calls. The second challenge identified the same cost on the initial live path. Final replay makes one individual attempt for the omitted issue and keeps the confirmed denial. Duplicate IDs invalidate the batch. |
| Confluence failure alongside Jira timeout, deferred reminder worsening to denial | The critical incident returned. Two requests recovered 99 of 100. The unavailable source and denied issue remained excluded. |
| Expired verification, changed credentials, older generation or overlapping denial | Unverified copies remain unavailable. The recheck cannot extend the deadline or bypass a change of account. |

Run from a clean installation with the repository on the import path. The first three named cases also run against an archive of 311fe93 by pointing unittest discovery at the candidate tests while importing the older product. The old failures were 100 remaining holds, an ineffective sync recommendation and a TypeError.

```sh
python -m unittest discover -s tests -p test_readiness.py \
  -k independent_timeout_sequence -k new_comment_after_agreement -k original_citation_exception
python -m unittest tests.test_readiness tests.test_final_corrective tests.test_corrective tests.test_knowledge
python -m unittest discover -s tests
PYTHONPATH=. python scripts/measure_live_recovery.py
```

[Regression cases](../../../tests/test_readiness.py) · [Earlier family and incident checks](../../../tests/test_final_corrective.py) · [Performance experiment](../../../scripts/measure_live_recovery.py) · [Observations](recovery.jsonl)

## Recovery measurements

Local Linux, Python 3.13.5, synthetic requests with 5 ms delay per attempt. Times in milliseconds, rounded. Writer time sums SQLite BEGIN IMMEDIATE through commit across the pass, excluding network waits. Approvals count explicit recovery actions. Menu navigation and restoring access are separate. The initial timeout used two attempts including a one-second retry delay. No service latency or quota is predicted.

| Scenario | Requests | Elapsed | Writer | Outstanding before to after | Approvals |
|---|---:|---:|---:|---|---:|
| One issue | 3 | 21.61 | 3.50 | 1 to 0 | 1 |
| Ten | 1 | 16.20 | 6.02 | 10 to 0 | 1 |
| One hundred | 1 | 64.72 | 23.68 | 100 to 0 | 1 |
| Partial, then restored | 1 + 1 | 50.50 + 35.84 | 16.34 + 12.30 | 100 to 50 to 0 | 2 |
| Repeated timeout, then early retry | 2 + 0 | 1038.02 + 1.00 | 11.66 + 0 | 100 to 100 | 2 |
| Temporary plus one denial, then access restored | 2 + 3 | 67.64 + 20.76 | 21.69 + 3.17 | 100 to 1 to 0 | 2 |
| Resume after termination on 100,000 rows | 1 | 70.88 | 21.54 | 100 to 0 | 1 after restart |
| 100 simultaneous same-version conflicts, individual confirmation | 300 | 2084.26 | 433.18 | 100 to 0 | 1 |

The large run started with 200 pending issues. A second process completed 100 and paused before the next simulated response. A concurrent targeted read returned 11 rows in 307 ms including three 80 ms waits. It examined 11 records and held the writer for 4.12 ms. Terminating the recovery process left exactly 100 outstanding with SQLite integrity OK. Each conflict requiring individual authority cost three reads with these small child collections. Actual pagination, fallback and latency may raise costs.

## Preservation and acceptance boundary

A disposable offline install of 311fe93 followed by a same-version upgrade preserved the configuration, credential reference, disabled embeddings, saved question, reminder and ten synthetic files byte for byte. The original scan, evidence, membership, vector and search document columns matched. Status and the four-citation reopened answer matched. Config-only preview and application, installed help, continuation and the 21 refresh examples were checked. A separate forced exit halfway through a 100,000-row legacy backfill rolled the transaction back. Reopening rebuilt the index and passed integrity checks. The guided meeting trial verified three citations, none during withholding, then three after approval.

Keep workplace use paused for independent acceptance. External validation includes tenant-specific timestamps, permission changes and lag, real quotas, Windows PowerShell and synchronized library behaviour, scheduler wake-up, assistive technology and unaided return after time away. Synthetic process tests cannot establish those outcomes. Preserve the conservative file exclusions and the existing consent and release boundaries.
