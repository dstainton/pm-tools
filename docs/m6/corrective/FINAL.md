# Final M6 corrective review

[Disposition register](README.md#independent-findings-register) · [Architecture and API review](DESIGN.md) · [Meeting and recovery guide](../../REFRESH.md) · [PR #128](https://github.com/dstainton/pm-tools/pull/128)

All five findings have implementation and synthetic verification. The review compares [f598cb9](https://github.com/dstainton/pm-tools/commit/f598cb98882eef3956e526e2677d1751d7ca187e) with the [tested product](https://github.com/dstainton/pm-tools/commit/b1bec5dd44d37270a084559a5e4871c91a709007). The PR records the exact review head including this evidence and the final hosted runs. The dependency remains open at #127. No deployment, release, version change, merge, production schedule change or workplace access.

## Findings and replay

| Finding | Reviewed behaviour | Result and evidence |
|---|---|---|
| IR15 | Unavailable Confluence suppressed a Jira read on ordinary, adaptive and full paths. | Each eligible source refreshes independently. Explicit continuation skips finished work. Independence covers checkpoints, folders, both guided menus and scheduled dispatch. |
| IR16 | An old comment returned, a new issue disappeared without warning and a scan reversed denial. | Families covers edits, history, child removal, overlap, missing pages, byte changes at identical file times and delayed inventories. A live disagreement withholds the affected family. Independent verification can settle it. SelectionTests checks a withheld report comparison and an available sibling. |
| IR17 | A one-item reminder survived growth to two and recurrence after zero. | Lifecycle and Incidents separate deferrals from evidence access. They exercise growth, recurrence, failed writes, changed settings, skipped files, failures, declining counts, automation and damaged memory. |
| IR18 | A targeted read visited every evidence row while holding the SQLite writer. | The indexed lookup visits only the requested family, twice if a competing commit invalidates the first lookup. The migration test interrupts the backfill, reopens it, checks partial schemas and verifies the query plan. |
| IR19 | Truncated histories required individual reads. | History checks identity, duplicate pages, missing groups, denial, unsupported operations and equal references. The paired experiment measures endpoint counts and separates extrapolation from observation. |

Use disposable trees, the repository dependencies and a private empty home. In the reviewed tree, set CANDIDATE to the absolute candidate checkout. This [regression subset](../../../tests/test_final_corrective.py) produced eight failing assertions across five tests on f598cb9. Repeat in the candidate to see the corrections.

```sh
PYTHONPATH=. python -m unittest discover -s "$CANDIDATE/tests" -p test_final_corrective.py \
  -k test_unavailable_peer -k test_deleted_child_same_parent -k test_lagging_inventory \
  -k test_denied_requires_direct_recheck -k test_live_growth_and_recurrence
PYTHONPATH=. python "$CANDIDATE/scripts/measure_live.py"
PYTHONPATH=. python "$CANDIDATE/scripts/measure_fallback.py"
```

## Immediate retrieval and contention

[Experiment](../../../scripts/measure_live.py) · [Reviewed observations](live-before.jsonl) · [Final observations](live-after.jsonl)

Each direct read makes three requests with 80 ms of sleep each. The table shows measured wall seconds including those waits, local family lookup in milliseconds, rows examined, writer duration in milliseconds and Python peak KiB. Each pair gives **reviewed / final**. The first read includes lazy imports. Measurements include Python tracing and simulated data preparation. They exclude installation, first-open migration, process startup for the live reader and native SQLite allocations. Writer time starts after BEGIN IMMEDIATE succeeds and includes commit. Lookup time includes metadata conversion. Both are contained in elapsed time and can overlap. The visit counter counts metadata rows, excluding separate parent and marker lookups.

| Issues | Records | Read | Seconds | Lookup ms | Examined | Lock ms | Peak KiB |
|---:|---:|---|---:|---:|---:|---:|---:|
| 2,000 | 10,000 | unchanged | 0.709 / 0.354 | 390.847 / 1.045 | 10000 / 6 | 393.248 / 15.938 | 2304 / 2328 |
| 2,000 | 10,000 | during | 0.568 / 0.306 | 316.711 / 1.608 | 10000 / 12 | 324.458 / 9.077 | 30 / 24 |
| 2,000 | 10,000 | conflict | 0.584 / 0.258 | 334.511 / 0.922 | 10000 / 6 | 340.801 / 10.466 | 28 / 25 |
| 6,000 | 30,000 | unchanged | 1.387 / 0.29 | 1141.198 / 1.816 | 30000 / 6 | 1143.955 / 7.766 | 28 / 23 |
| 6,000 | 30,000 | during | 1.255 / 0.326 | 998.334 / 3.808 | 30000 / 6 | 1003.515 / 43.059 | 30 / 24 |
| 6,000 | 30,000 | conflict | 1.474 / 0.249 | 1223.447 / 0.989 | 30000 / 6 | 1229.828 / 5.13 | 28 / 25 |
| 10,000 | 50,000 | unchanged | 2.099 / 0.249 | 1853.779 / 0.48 | 50000 / 6 | 1855.067 / 5.407 | 28 / 23 |
| 10,000 | 50,000 | during | 1.811 / 0.5 | 1554.875 / 1.682 | 50000 / 12 | 1560.357 / 6.669 | 30 / 28 |
| 10,000 | 50,000 | conflict | 1.975 / 0.252 | 1723.455 / 0.677 | 50000 / 6 | 1731.739 / 7.07 | 28 / 25 |
| 10,000 | 100,000 | unchanged | 3.146 / 0.253 | 2898.44 / 0.946 | 100000 / 11 | 2900.525 / 5.596 | 36 / 32 |
| 10,000 | 100,000 | during | 5.219 / 0.251 | 4951.542 / 1.071 | 100000 / 11 | 4975.98 / 5.388 | 38 / 34 |
| 10,000 | 100,000 | conflict | 5.745 / 0.25 | 5461.906 / 0.566 | 100000 / 11 | 5492.506 / 4.876 | 37 / 37 |

Each inventory varies description and comment sizes and alternates family sizes around five or ten records. The first issue returns six or eleven records. The **during** trial starts after a second process commits at least one full-scan page. The concurrent writer finishes with one outstanding live check. A different run terminates the process after a saved page and resumes from the same scan start. Every integrity check returned ok. Times below use local doubles without service waits for scan requests. Disk measures the database after initial indexing, excluding journals. The earlier harness omitted initial wall time.

| Records | Disk KiB before / after | Overhead | Initial s | Full alone / competing s | Saved before kill | Resume s |
|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | 46,748 / 48,332 | 3.4% | 5.27 | 1.91 / 1.98 | 126 | 2.15 |
| 30,000 | 140,152 / 144,956 | 3.4% | 18.08 | 6.47 / 4.24 | 126 | 5.90 |
| 50,000 | 233,760 / 241,852 | 3.5% | 30.87 | 6.39 / 7.98 | 126 | 8.33 |
| 100,000 | 389,096 / 405,292 | 4.2% | 48.71 | 13.86 / 11.05 | 251 | 10.43 |

The 100,000-record unchanged lookup examined 11 rows and took under 1 ms locally. Ordinary targeted work scales with the family and indexed lookup, while long child collections still need more pages. Shared host load varied across single passes. Differences between competing and isolated scans include scheduling noise. A shorter concurrent pass does not establish acceleration. Large page commits, first-open backfill, removal and FTS rebuilds can still delay other writers. A new document skips an unindexed label deletion that previously scanned growing FTS data on every insert.

## Synchronization under degraded conditions

[Experiment](../../../scripts/measure_fallback.py) · [Reviewed observations](fallback-before.jsonl) · [Final observations](fallback-after.jsonl)

For 200 issues, two products and two workstreams in one project, each final cell gives **measured requests / projected seconds**. The projection adds 80 ms per serial request to measured local elapsed time. The raw observations also include 250 ms projections and separate endpoint counts. No real network latency was measured. The reviewed column gives incremental requests only. Recovery resumes a deliberately interrupted second inventory page. Sum the stop and recovery cells for total cost.

| Scenario | Reviewed | Initial | Incremental | Full | One issue | Stop | Recovery |
|---|---:|---:|---:|---:|---:|---:|---:|
| No children | 6 | 410 / 32.99 | 6 / 0.53 | 410 / 32.91 | 3 / 0.27 | 5 / 0.42 | 4 / 0.35 |
| Typical | 6 | 410 / 33.21 | 6 / 0.60 | 410 / 33.06 | 3 / 0.26 | 5 / 0.50 | 4 / 0.42 |
| Comments incomplete 10% | 26 | 410 / 33.35 | 26 / 2.28 | 410 / 33.06 | 3 / 0.25 | 15 / 1.32 | 14 / 1.22 |
| Comments incomplete 50% | 106 | 410 / 33.36 | 106 / 8.70 | 410 / 33.05 | 3 / 0.25 | 55 / 4.52 | 54 / 4.41 |
| Comments incomplete 100% | 206 | 410 / 33.34 | 206 / 16.61 | 410 / 33.01 | 3 / 0.26 | 105 / 8.54 | 104 / 8.41 |
| Histories incomplete 100% | 206 | 410 / 33.27 | 10 / 1.03 | 410 / 33.00 | 3 / 0.25 | 7 / 0.63 | 6 / 0.56 |
| Mixed | 156 | 410 / 33.10 | 58 / 4.76 | 410 / 32.95 | 3 / 0.24 | 31 / 2.55 | 30 / 2.46 |
| Large comments | 46 | 430 / 35.37 | 46 / 4.01 | 430 / 34.72 | 4 / 0.33 | 25 / 2.15 | 24 / 2.07 |
| Long histories | 46 | 430 / 35.36 | 20 / 1.98 | 430 / 34.78 | 4 / 0.40 | 12 / 1.13 | 11 / 1.06 |
| No bulk issues | 408 | 410 / 33.28 | 407 / 32.78 | 410 / 33.04 | 3 / 0.25 | 206 / 16.64 | 205 / 16.53 |
| No bulk histories | 206 | 410 / 33.27 | 207 / 16.76 | 410 / 33.09 | 3 / 0.25 | 106 / 8.60 | 105 / 8.51 |
| Visibility reduced | 6 | 410 / 33.38 | 6 / 0.71 | 410 / 33.05 | 3 / 0.25 | 5 / 0.50 | 4 / 0.43 |
| Transient 429 | 7 | 410 / 33.38 | 7 / 0.77 | 410 / 33.07 | 3 / 0.25 | 5 / 0.53 | 4 / 0.43 |

Typical issues have one to four comments and one to six events. Mixed truncates comments for 25% and histories for 50%. Heavy trials give every tenth issue 125 comments or 155 changes, including the direct target. History pages split after 250 changes even if more were requested. The restricted trial removes previously visible comments for 25% of issues without editing parents. The rate trial injects one 429 with zero retry delay. The adverse endpoint trials return 404. Unsupported history adds one probe. The issue endpoint probe is likewise limited to once per feed.

The 52 completed indexed phase pairs matched on ordered eligible revision references and memberships. Each run also checks that only the intended permission reduction changes the indexed set. Targeted phases compare record counts. Interrupted phases verify checkpoint recovery. Empty digests during these phases do not prove evidence equivalence. Incremental calls fell from 206 to 10 with incomplete histories and from 156 to 58 in the mixed case. All-incomplete comments still require 206 calls. Transfer size, proxies, rate windows and actual service times can dominate. Initial and full verification deliberately keep separate child requests. At 250 ms, even a 410-call pass spends 102.5 seconds waiting before local work. Do not extrapolate the under-two-minute objective to every inventory.

## Verification and limits

- Debian, Python 3.13.5. Run `python -m unittest tests.test_final_corrective tests.test_corrective tests.test_leadership.SelectionTests` and `python -m unittest discover -s tests`. The final product archive ran 1,086 tests with one platform skip. The [leadership selection test](../../../tests/test_leadership.py) uses synthetic data and mocked services.
- Install f598cb9 into a disposable environment. Seed private settings with a credential reference, comment, model settings and disabled embeddings. Verify ten synthetic text documents, save a question, reduce availability to four and keep a reminder. Install the candidate over the same 0.16.0 version. Compare hashes before and after dry-run and applied config-only review. Settings, bookmark, reminder file and source files matched byte for byte. The original evidence columns, scan state, memberships, vector table and indexed documents matched after migration. Status and the reopened answer matched, including four citations. Installed help and continuation worked. All 18 examples in the [refresh guide](../../REFRESH.md) parsed.
- Early trials caught an incomplete folder fixture, a missing recovery variable and two response comparisons that needed to distinguish new activity labels from retained fields. A process launched during development opened an interim database without a newly added column. The upgrade now checks each column independently. The completed trials use fixed source revisions. Never run mixed versions against a working profile.
- The public Atlassian specification and REST pages remained inaccessible through the proxy. [Secondary evidence and limits](DESIGN.md) identify what requires independent service validation. Confirm field and child visibility, bulk endpoint behaviour, eventual consistency, quotas and waits only in an approved workplace trial. Validate Windows provider metadata and hydration, network storage, scheduling after sleep, PowerShell, assistive technology and unaided return with actual participants. Keep workplace use paused pending independent review and acceptance.
