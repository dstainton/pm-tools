# Measured synchronization and recovery

**One late timeout saved 50 feed calls and a manual invocation.** The unchanged 25-issue refresh still requires 51 feed calls. The optimization reduced full-generation SQL recounts from 20 to one for a complete 500-issue inventory. The timing data do not justify a general speed claim.

## Reproduce

Use Python 3.13.5 with the project dependencies on Linux. With clean, disposable homes and no credentials, run `PYTHONPATH=. python /path/to/M6/scripts/measure_m6.py` from the root of each checkout. Alternate the [baseline](https://github.com/dstainton/pm-tools/commit/ebe6e725025eda0bbe40ec9a517aaba1c5114c7c) and [candidate](https://github.com/dstainton/pm-tools/commit/3bd2a93d431e2a9549df5424936f3b8fec138ac9) three times. Repeat with [measure_recovery.py](../../../scripts/measure_recovery.py) for the transport trial. The [feed script](../../../scripts/measure_m6.py) injects mock responses and a deterministic membership set. No remote access or real scheduler. Measurements include Python conversion, SQLite writes, full-text indexing and tracing. There is no simulated network latency. The request column excludes separate membership queries. Peak is traced Python allocation during the operation, excluding native SQLite memory. Disk is the combined regular files in the isolated state folder after the phase. Times include instrumentation and are subject to concurrent host load.

[Baseline 1](baseline-1.jsonl) · [2](baseline-2.jsonl) · [3](baseline-3.jsonl) · [Candidate 1](candidate-1.jsonl) · [2](candidate-2.jsonl) · [3](candidate-3.jsonl). Earlier single samples [before](before.jsonl) and [after](after.jsonl) recorded during M6.3 are retained separately.

## Median results

Every pair is baseline / candidate. Children means comments **and** events per issue. Each phase follows the previous one in the same database. Revoked removes all visible comments. The late row injects a failure above the retry layer. Only committed pages count towards saved records. The next line resumes the interrupted generation.

| Issues | Children each | Phase | Feed calls | Saved | Full recounts | Seconds | Peak KiB | Disk KiB |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 25 | 1 | initial | 51 / 51 | 75 / 75 | 1 / 1 | 0.0757 / 0.066 | 874 / 1004 | 340 / 340 |
| 25 | 1 | unchanged | 51 / 51 | 75 / 75 | 1 / 1 | 0.0368 / 0.0339 | 139 / 147 | 340 / 340 |
| 25 | 1 | one_edit | 51 / 51 | 75 / 75 | 1 / 1 | 0.0363 / 0.0327 | 140 / 146 | 348 / 348 |
| 25 | 1 | late | 51 / 51 | 0 / 0 | 0 / 0 | 0.0149 / 0.0163 | 125 / 131 | 348 / 348 |
| 25 | 1 | continue | 51 / 51 | 75 / 75 | 1 / 1 | 0.032 / 0.0354 | 140 / 149 | 348 / 348 |
| 25 | 1 | revoked | 51 / 51 | 50 / 50 | 1 / 1 | 0.0324 / 0.0299 | 110 / 117 | 348 / 348 |
| 500 | 1 | initial | 1020 / 1020 | 1500 / 1500 | 20 / 1 | 1.4192 / 1.2492 | 296 / 385 | 4676 / 4676 |
| 500 | 1 | unchanged | 1020 / 1020 | 1500 / 1500 | 20 / 1 | 0.6209 / 0.6192 | 285 / 373 | 4680 / 4680 |
| 500 | 1 | one_edit | 1020 / 1020 | 1500 / 1500 | 20 / 1 | 0.6096 / 0.5894 | 282 / 374 | 4692 / 4688 |
| 500 | 1 | late | 1020 / 1020 | 1425 / 1425 | 19 / 0 | 0.653 / 0.5895 | 286 / 369 | 4692 / 4692 |
| 500 | 1 | continue | 51 / 51 | 1500 / 1500 | 1 / 1 | 0.0387 / 0.0591 | 150 / 262 | 4692 / 4692 |
| 500 | 1 | revoked | 1020 / 1020 | 1000 / 1000 | 20 / 1 | 0.546 / 0.5272 | 228 / 314 | 4712 / 4712 |
| 25 | 30 | initial | 51 / 51 | 1525 / 1525 | 1 / 1 | 0.8379 / 0.7955 | 2067 / 2072 | 3752 / 3752 |
| 25 | 30 | unchanged | 51 / 51 | 1525 / 1525 | 1 / 1 | 0.3935 / 0.3912 | 2036 / 2041 | 3752 / 3752 |
| 25 | 30 | one_edit | 51 / 51 | 1525 / 1525 | 1 / 1 | 0.3867 / 0.3827 | 2045 / 2044 | 3760 / 3760 |
| 25 | 30 | late | 51 / 51 | 0 / 0 | 0 / 0 | 0.0969 / 0.1009 | 1987 / 1997 | 3760 / 3760 |
| 25 | 30 | continue | 51 / 51 | 1525 / 1525 | 1 / 1 | 0.4099 / 0.3849 | 2058 / 2067 | 3760 / 3760 |
| 25 | 30 | revoked | 51 / 51 | 775 / 775 | 1 / 1 | 0.2481 / 0.4242 | 1230 / 1238 | 3776 / 3784 |

The digests over ordered revision references and memberships matched across all 54 paired phase observations. References incorporate identity, original record, evidence metadata and citation URL. Exact-reference, membership, denial and revocation tests supplement these checks. The old database may still hold inaccessible rows after a failed refresh. Matching stored digests alone would not prove retrieval safety.

## Late failure with transport recovery enabled

The [baseline](recovery-before.jsonl) timed out on request 1,020 of 1,020, leaving 1,425 observations in 19 completed pages. A manual continuation took 51 calls. The [candidate](recovery-after.jsonl) retried only the history request after one mocked wait. It committed all 1,500 records after 1,021 calls. For a keyboard interruption both versions retained 1,425 observations and required 51 calls on resumption. All four final digests matched. Real retry delays, latency, availability and tenant throttling remain unmeasured.

The bounded transport retries GET and the Jira search POST only. For verified knowledge reads a timeout, connection failure or temporary service failure can retry once, with at most three retry attempts per source pass. A short server wait takes precedence. Longer waits and exhausted service limits are recorded where a response provides them. Writes do not repeat. An unstable inventory, permission failure or repeated no-progress condition needs review. A checkpoint covers a whole inventory page and its children. A hard interruption can repeat that one page.

The extra identity sets use memory proportional to issue count. Changing batch size trades fewer inventory calls for more repeated child requests after a late failure. Version reuse saves description hydration but cannot prove comment or history visibility. A bulk or incremental replacement needs authoritative per-child completeness, deletion and permission semantics, with equivalence demonstrated before approval. No extension to freshness, tenant permissions or read scope was made.
