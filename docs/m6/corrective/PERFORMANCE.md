# Measured refresh costs

[Final scale, contention and fallback trials](FINAL.md) extend these historical IR01 to IR14 results.

**500 unchanged issues took 17 requests including membership, down from 1,027.** A single known issue took three requests, including during an unfinished scan. Comparable indexed references and memberships matched in all 48 paired phases. A live read never counted as a verified project.

[Reviewed measurements](before.jsonl) · [Corrective measurements](after.jsonl) · [Experiment](../../../scripts/measure_corrective.py) · [Verification choices](DESIGN.md)

The [final product repeat](repeat.jsonl) reproduced all 72 corrective endpoint counts, eligible reference digests, live record counts and outcomes after the final response-shape and Today changes. The table uses the first completed corrective trial. Both trials are synthetic.

Each cell below gives **requests / elapsed seconds** for one controlled run. These are synthetic observations. The 25-issue run adds 30 ms per request. Larger runs add 0.5 ms to measure scaling with bounded runtime. Compare within each size only. No service throughput guarantee follows. The old build required a project sync for the indexed workflow and had no equivalent live command.

| Operation | 25 | 500 | 1,000 | 2,000 |
|---|---:|---:|---:|---:|
| Initial full, reviewed | 54 / 1.812 | 1027 / 2.563 | 2052 / 6.208 | 4102 / 14.444 |
| Initial full, corrective | 54 / 1.714 | 1027 / 3.657 | 2052 / 5.092 | 4102 / 12.536 |
| Unchanged, reviewed | 54 / 1.715 | 1027 / 1.577 | 2052 / 4.541 | 4102 / 8.015 |
| Unchanged, corrective | 5 / 0.192 | 17 / 0.808 | 32 / 1.386 | 62 / 3.626 |
| One changed, reviewed | 54 / 1.708 | 1027 / 1.601 | 2052 / 4.420 | 4102 / 8.292 |
| One changed, corrective | 5 / 0.217 | 17 / 0.966 | 32 / 1.874 | 62 / 3.788 |
| Five changed, reviewed | 54 / 1.714 | 1027 / 1.594 | 2052 / 4.177 | 4102 / 8.336 |
| Five changed, corrective | 5 / 0.217 | 17 / 1.003 | 32 / 1.796 | 62 / 3.887 |
| Live issue, corrective | 3 / 0.151 | 3 / 0.076 | 3 / 0.139 | 3 / 0.313 |
| Three live issues, corrective | 1 / 0.040 | 1 / 0.081 | 1 / 0.139 | 1 / 0.331 |
| Live product, corrective | 4 / 0.164 | 12 / 0.867 | 22 / 1.003 | 42 / 2.725 |
| Live workstream, corrective | 4 / 0.161 | 12 / 1.017 | 22 / 0.988 | 42 / 2.381 |
| Late timeout, reviewed | 55 / 2.736 | 1028 / 2.614 | 2053 / 4.581 | 4103 / 8.720 |
| Late timeout, corrective | 6 / 1.265 | 18 / 1.931 | 33 / 2.447 | 63 / 4.675 |
| Rate limit, reviewed | 55 / 1.724 | 1028 / 1.638 | 2053 / 3.857 | 4103 / 8.137 |
| Rate limit, corrective | 6 / 0.244 | 18 / 1.017 | 33 / 1.421 | 63 / 2.901 |
| Interrupted, reviewed | 54 / 1.705 | 1027 / 1.637 | 2052 / 4.237 | 4102 / 6.116 |
| Interrupted, corrective | 2 / 0.070 | 17 / 0.619 | 32 / 1.282 | 62 / 3.018 |
| Continuation, reviewed | 54 / 1.710 | 58 / 0.137 | 63 / 0.236 | 73 / 0.236 |
| Continuation, corrective | 5 / 0.197 | 9 / 0.182 | 14 / 0.222 | 24 / 0.322 |
| Denied, reviewed | 1 / 0.046 | 1 / 0.011 | 1 / 0.016 | 1 / 0.011 |
| Denied, corrective | 1 / 0.046 | 1 / 0.011 | 1 / 0.012 | 1 / 0.010 |
| Denied again, reviewed | 1 / 0.038 | 1 / 0.012 | 1 / 0.009 | 1 / 0.010 |
| Denied again, corrective | 1 / 0.041 | 1 / 0.009 | 1 / 0.010 | 1 / 0.009 |
| Comment removed from visibility, reviewed | 54 / 1.702 | 1027 / 1.677 | 2052 / 3.696 | 4102 / 6.108 |
| Comment removed from visibility, corrective | 5 / 0.208 | 17 / 0.760 | 32 / 1.525 | 62 / 3.530 |
| Issue leaves inventory, reviewed | 52 / 1.637 | 1025 / 1.602 | 2050 / 3.385 | 4100 / 6.373 |
| Issue leaves inventory, corrective | 5 / 0.196 | 17 / 0.741 | 32 / 1.596 | 62 / 3.211 |
| Live while writer owns unfinished scan, corrective | 3 / 0.129 | 3 / 0.094 | 3 / 0.167 | 3 / 0.286 |
| Resume older full scan, corrective | 52 / 1.633 | 1025 / 1.596 | 2050 / 3.295 | 4100 / 6.675 |

## Resource cost for an unchanged inventory

| Issues and build | JSON bytes | Request wait s | Database handlers s | CPU s | Peak KiB | Local KiB | Record visits |
|---|---:|---:|---:|---:|---:|---:|---:|
| 25 reviewed | 19722 | 1.6288 | 0.0359 | 0.08311 | 207 | 424 | 100 |
| 25 corrective | 21516 | 0.1505 | 0.01921 | 0.03518 | 221 | 444 | 100 |
| 500 reviewed | 452277 | 0.60247 | 0.45841 | 0.90309 | 531 | 6688 | 2001 |
| 500 corrective | 488329 | 0.01017 | 0.45319 | 0.76275 | 1713 | 6712 | 2001 |
| 1000 reviewed | 905071 | 1.29464 | 1.60219 | 2.9168 | 559 | 13340 | 4000 |
| 1000 corrective | 977390 | 0.01908 | 0.81014 | 1.30358 | 1723 | 13360 | 4000 |
| 2000 reviewed | 1815876 | 2.44901 | 2.72753 | 5.21458 | 906 | 26548 | 8001 |
| 2000 corrective | 1962695 | 0.04115 | 2.09584 | 3.46056 | 2061 | 26536 | 8001 |

## What the numbers cover

- With complete embedded child windows, the feed alone went from 51 to 2 calls for 25 issues and from 1,020 to 10 for 500. Membership adds 3 and 7 respectively. Each 100-issue batch requires an inventory call and bulk call. Missing or incomplete windows add individual child reads. A server without the bulk route also needs fallback hydration. Initial full reconciliation retains the per-issue checks. Fewer requests do not imply fewer response bytes or lower peak memory.
- Each synthetic issue has a stable identity, a variable summary, one to three comments of varying lengths and a history entry. Children reference an epic. Membership queries are paginated. The synthetic product and workstream each cover all members. Removal of a comment without a parent edit and disappearance of an issue exercise visibility loss and departure from scope. The fixture makes no causal claim about deletion versus movement.
- Timeout or 429 occurs on the last history request or bulk page. The rate trial uses zero server wait. Repeated 403 withholds the source. Interruption resumes from the last committed page. The earlier full writer is paused by an injected interrupt while it still owns the lock. The live answer is available immediately. The older writer's resumed generation withholds the overlapping family. A separate test interleaves an actual inventory callback with a second database connection. The subprocess test uses a loopback Jira service with a held writer lock.
- Bytes are serialized response payload estimates without headers, compression or outgoing bodies. Wait sums the actual injected sleeps and excludes backoff, which remains in elapsed time. Handler time wraps record, removal, count and checkpoint routines and includes Python work, excluding some transaction and commit costs. Peak is traced Python allocation, excluding native SQLite. Disk is regular files in the private fixture after the phase. Record visits count calls to the database insertion routine, including unchanged comparisons. Output digests cover ordered eligible revision references and memberships. Matching empty digests on a denied phase must be read with its status. Raw records provide endpoint counts, status and all measurements for each phase.
- The initial fixture exceeded the configured inherited-parent limit because it incorrectly returned every issue as an anchor. The corrected service returns one epic and no directly tagged children. An initial 1,000-issue live cap stopped the largest scoped trial. Live reads now use the requested page budget, 20 batches by default, and the entire candidate run was repeated.

## Reproduction

Use disposable checkouts with the project dependencies installed and an empty local profile. Set SCRIPT to the absolute path of the experiment from this review. Run `PYTHONPATH=. python "$SCRIPT" --baseline` in [the reviewed tree](https://github.com/dstainton/pm-tools/commit/c98cbba41935e0d817921e76eba5389ab6fb0bab) and `PYTHONPATH=. python "$SCRIPT"` in the candidate. Capture each JSON line separately. No credentials, external connections or live timers are required. These measurements used Debian 13 and Python 3.13.5 with tracing enabled. Concurrent host load varied. Repeat on authorized infrastructure before drawing operational timing conclusions.
