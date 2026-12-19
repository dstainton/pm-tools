# Level 2 | Candidate verification

**Original evidence before R1 to R10.** See [first corrections at 412d8a1](LEVEL2-CORRECTIONS.md) and [current verification](LEVEL2-RECHECK.md). The original wheel digest below applies only to the earlier build. These observations cover the unpublished 0.19.0rc1 candidate on 2026-12-18. See the [command inventory and journey matrix](LEVEL2.md), [owner walkthrough](LEVEL2.md#owner-walkthrough), [installer and rollback](../INSTALL.md#update-an-existing-installation) and [build instructions](CONTRIBUTING.md#candidate-build). The PR records subsequent hosted results separately.

## Identify the implementation

The [candidate commit](https://github.com/dstainton/pm-tools/commit/66bb5cd4309aab76282c5d9ae1cf64b6489cab93) has the [0.18.0 baseline](https://github.com/dstainton/pm-tools/commit/b8513148545061b2476053f577b1898a5e867304) as its parent. Its 79-file diff matched the previously verified patch byte for byte. All 146 packaged Python files and resources matched the Git archive, including the settings template and scheduler script. The external installer scripts also matched the original review bundle.

| Local review item | SHA-256 |
|---|---|
| Original Git binary diff | `21dd75800166c76a5ccef101de6689ff17da549a070c57e2ec508fa4aaf981b2` |
| 0.19.0rc1 wheel | `dcf89ae829d8e0d1b21bd6c667d39a3f9531f50813a489fb30a2c17b65e7bae3` |
| 0.18.0 rollback wheel | `2f8f83604cc242de1a0084aba2e61c2cb1195e39a996e0206aa4805414002b3b` |

To check the original diff from a checkout with both commits, use `git diff --binary b8513148545061b2476053f577b1898a5e867304 66bb5cd4309aab76282c5d9ae1cf64b6489cab93 | sha256sum` on Linux with default Git formatting. Later review evidence is separate. Build times and tooling can change archive digests. Verify the digest for the exact wheel supplied. No distribution binaries are included.

## Installed terminal sessions

One synthetic Jira project, one workstream and a verified Confluence source were available. The [overview fixture](../tests/test_home.py) supplies two open issues, one with a blocker marker. Five pages lack exact edit dates. A register match does not settle approval. Each command below ran with an explicit profile in a Linux pseudo-terminal, accepted no input and exited with status 0. These are excerpts. The temporary profile path is abbreviated to `example profile.yaml`.

### Shared overview

```text
$ pm --config 'example profile.yaml' --perspective mixed
Shared overview | All Jira projects in settings (1) | Workstreams 1
Saved scope only. No live check or comparison since your last visit.
Jira verification began 2026-12-18 17:13 UTC.
Coverage limits apply. Check source status for details.
Outstanding in 2 issues reviewed: 2 open, 1 marked blocked.
Latest issue edits in 24h to scan start: 1 of 2.
Missing exact edit dates: 1.
Confluence verification began 2026-12-18 17:13 UTC.
Coverage limits apply. Check source status for details.
Decision register matches: 1 outstanding, 3 unknown of 5.
Latest page edits in 24h to scan start: 0 of 5.
Missing exact edit dates: 5.
Build today's numbered actions
  pm --config 'example profile.yaml' today
Review coverage and omissions
  pm --config 'example profile.yaml' knowledge status
See other perspectives
  pm help roles
```

### Product manager

```text
$ pm --config 'example profile.yaml' --perspective pm
Product manager | All Jira projects in settings (1) | Workstreams 1
Open issues with blocker links: 0. Check the other end.
Decision register matches: 1 outstanding, 3 unknown of 5.
Review commitments and decisions
  pm --config 'example profile.yaml' report --facts --audience pm
```

### Business analyst

```text
$ pm --config 'example profile.yaml' --perspective analyst
Business analyst | All Jira projects in settings (1) | Workstreams 1
Acceptance gaps flagged among 1 eligible issues checked: 1.
Unavailable inputs: 0. Full readiness requires a separate check.
Check readiness rules and gaps
  pm --config 'example profile.yaml' ready
```

### Scrum Master

```text
$ pm --config 'example profile.yaml' --perspective scrum-master
Scrum Master | All Jira projects in settings (1) | Workstreams 1
Status transitions observed in 24h to scan start: 2.
Sprint goal and membership require a live check.
Check sprint movement and impediments
  pm --config 'example profile.yaml' daily
```

### Developer

```text
$ pm --config 'example profile.yaml' --perspective developer
Developer | All Jira projects in settings (1) | Workstreams 1
Open issues with blocker links: 0. Check the other end.
Assignment unverified. Use pm show with a known issue key.
Check my assigned work
  pm --config 'example profile.yaml' me
```

### Service designer

```text
$ pm --config 'example profile.yaml' --perspective service-designer
Service designer | All Jira projects in settings (1) | Workstreams 1
Confluence verification began 2026-12-18 17:13 UTC.
Decision register matches: 1 outstanding, 3 unknown of 5.
Latest page edits in 24h to scan start: 0 of 5.
Missing exact edit dates: 5.
Review service changes
  pm --config 'example profile.yaml' report --facts --audience service-designer
```

## Local verification and limits

The original Debian 13 runs used synthetic data, a disposable home, mocked sources and loopback test servers. On Python 3.9.25 and 3.13.5, `python -m unittest discover -s tests` ran 1,153 tests per interpreter. Each had 1,152 passes, one native Windows skip and zero failures. Both launchers listed all 32 commands. All 72 catalogue examples parsed. Compact and advanced help differed for each of the 31 commands besides help itself. A saved note's printed follow-up command targeted the correct profile with a space in its path. Clearing the reminder retained the note.

| Matched invocation | 0.18.0 lines | Candidate lines | 0.18.0 seconds | Candidate seconds |
|---|---:|---:|---:|---:|
| New `pm` | 58 | 6 | 1.218 | 1.041 |
| New `pm help` | 58 | 14 | 1.331 | 1.050 |
| Configured `pm` without a scan | 22 | 9 | 1.051 | 1.043 |
| Missing credential | 22 | 3 | 1.409 | 0.852 |

Each row required one command and zero prompts. Timings are single observations on a shared host. With eligible evidence the six sessions used 18 to 20 rows at 80 columns and 21 to 23 at 60 columns, estimated from plain text. Longer paths and warnings can add rows. These measurements cannot establish independent usability.

- **Installation.** Python 3.12.14 and 3.13.18 with pipx 1.8.0 exercised clean install and replacement from 0.18.0 respectively. The newer pipx 1.21.8 refused metadata writes under this Cloud filesystem's ownership rules. The [lifecycle check](../scripts/check_install.py) verified repeat installation, refusal of foreign or missing launchers, both names in fresh shells, preview, checksum failure, uninstall and reinstall. Settings, environment references, a note, a knowledge store and representative state files survived software changes. A separate SIGINT trial interrupted pipx during replacement. After verifying ownership and restoring 0.18.0, both launchers recovered the saved note. Its hash and the settings hash were unchanged. This covers one interruption point.
- **Trust and recovery.** A 500-issue synthetic interruption produced the same evidence digest after resume. Two-process refresh checks verified SQLite integrity across 10,000 to 100,000 records. The overview reads up to 100 eligible records per source including history. Files need separate access checks. Missing fields, missing scope and incomplete scans limit conclusions.
- **Still open.** Older installed 0.16 and 0.17 upgrades, customized environments, workplace permissions, real schedules, synchronized storage, managed installation policy and assistive technology need separate validation. [M1.3 independent observation](ADOPTION.md) remains pending and [ADR 0004](decisions/0004-terminal-entry.md) remains proposed. The owner [subsequently accepted the corrected implementation](LEVEL2-RECHECK.md#implementation-acceptance). No release or distribution is implied.
