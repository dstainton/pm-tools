# M6 implementation and independent review

> [The product owner accepted M6](../../ROADMAP.md#authority-and-status) on 2026-12-17 for 0.17.0. Review status below is historical. Workplace and independent human validation remain open.

[Extended corrective report and IR01 through IR14](corrective/README.md) supersede the earlier operational descriptions where they differ. The original review record follows.

**Review requested. No merge, release, production version change or workplace deployment.**

[Pull request #128](https://github.com/dstainton/pm-tools/pull/128) · [Programme record](PROGRAMME.md) · [Accepted assessment](README.md) · [Original findings](FINDINGS.md) · [Operating guide](../MAINTENANCE.md)

## Executive summary

The common starting points are `pm today --guided` for work and `pm doctor --guided` for maintenance. A returning user can recognize saved investigations, meeting preparations and confirmed commitments. A failed collection shows the source, cause when known, saved progress and verification deadline. Repair can continue from a reviewed link or folder change into verification within one session. Explicit settings fail closed. Local writers coordinate by resource. The first M6 remote verification is a deliberate compatibility break to protect inventory integrity.

The [late-timeout trial](performance/README.md) finished in 1,021 feed requests instead of 1,071 across two invocations. An unchanged 25-issue refresh still took 51 requests. Full recounts fell from 20 to one in the larger case. Identity checks require more peak memory. The [scenario comparison](SCENARIOS.md) describes what users can recognize, where approval is required and which measurements still need people.

**Remaining limits.** A required wiki root can still block that source. Releasing a partial authorization graph would require a separate architectural decision. Unproved synchronized reparse items remain excluded. Offline replicas cannot coordinate through local process locks. First-time legacy title matches have no earlier identity to compare. Use verified IDs. Native provider, workplace, real scheduler, PowerShell, assistive technology and independent adoption checks remain outstanding. No further owner decision is needed to review this restricted implementation. Approval is still needed to merge, publish or deploy, or to broaden any restricted boundary.

## Review references

- Assessed [main 70dec40eea281ec0694d1108b7476991ce620974](https://github.com/dstainton/pm-tools/commit/70dec40eea281ec0694d1108b7476991ce620974).
- [PR #127](https://github.com/dstainton/pm-tools/pull/127) remained open at [ebe6e725025eda0bbe40ec9a517aaba1c5114c7c](https://github.com/dstainton/pm-tools/commit/ebe6e725025eda0bbe40ec9a517aaba1c5114c7c). M6 is stacked on this exact inference and onboarding head. Review its changes separately. After integration of that dependency, reconcile the base, review the effective diff and rerun checks before deciding about M6.
- [Verified product code 3bd2a93d431e2a9549df5424936f3b8fec138ac9](https://github.com/dstainton/pm-tools/commit/3bd2a93d431e2a9549df5424936f3b8fec138ac9). The PR description pins the final head including this report. [Review commits](https://github.com/dstainton/pm-tools/pull/128/commits) in order. The baseline record is e699605. Follow-up commits 7414d34 and 3bd2a93 address cross-platform, identity, privacy and verification findings.
- [Dependency map, concurrency combinations and governance](BOUNDARIES.md) · [ADR 0003](../decisions/0003-hybrid-knowledge.md) · [Reproduction fixtures](probes/README.md) · [Permanent accessibility criteria](../ACCESSIBILITY.md).

## Finding dispositions

Implemented means exercised in synthetic or hosted tests. It does not grant workplace approval. The evidence column names focused checks in [test_m6.py](../../tests/test_m6.py) or the existing [suite](../../tests). Each row includes a remaining observation or constraint.

| ID | Disposition | Primary commits and files | Verification and remaining boundary |
|---|---|---|---|
| F01 | Implemented | b57dcc3, 8b40265 · pm.py, core/config.py, commands/schedule.py | Integrity, CLI, update and schedule tests. Confirm real environment overrides and renew old jobs. |
| F02 | Implemented with legacy limits | b57dcc3, 61d5db5, 3bd2a93 · confluence_tree, registers, knowledge_sources, health | Outside-team, conflicting aliases, changed identity, wrong site, archived and redirect cases. Validate real hierarchies. Initial title resolution cannot recover a lost historical ID. |
| F03 | Implemented | b57dcc3, 3bd2a93 · core/knowledge.py, knowledge_sources.py | Duplicate key and ID across continuation, changed hydration and overlapping tree tests. A continuously mutating upstream is not a transactional snapshot. |
| F04 | Implemented | 508fb47, cb9f509 · core/diagnostics.py, commands/knowledge.py | Stage, deadline, saved counts, failure and recovery tests. Service errors can still have unknown causes. |
| F05 | Implemented with cost limit | cb9f509, 3bd2a93 · core/http.py, sources.py, knowledge.py | [Medians and transport fault](performance/README.md). Visibility still costs two child reads per issue. Measure tenant latency and limits. |
| F06 | Diagnosis implemented, isolation restricted | 508fb47, 61d5db5 · knowledge_sources.py, doctor.py | Failed hierarchy and current-root tests. Other sources remain usable. Independent wiki release needs governance and overlap proof. |
| F07 | Implemented for proven fields | 263c10b · knowledge.py, guided.py | Dependencies and vector tests. One remote recheck on migration. Other unknown changes invalidate conservatively. |
| F08 | Implemented | 508fb47, f142cc2 · file_sources.py, commands/knowledge.py | Synthetic formats, size, parser, uncertainty, skipped directory and zero-index results. Check workplace omission counts manually. |
| F09 | Conservatively restricted pending evidence | f142cc2, 7414d34 · windows_files.py, file_sources.py | Hosted Win32 handle and simulated flags. [NTFS, UNC and provider procedure](../FILES.md#windows-folder-validation) remains open. |
| F10 | Implemented, scheduler validation pending | 508fb47, 2405b17 · knowledge.py, health.py, schedule.py | Scan-start expiry, marked refresh and overdue clock cases. Legacy or unconfirmed starts do not establish scheduler failure. |
| F11 | Implemented, calibration pending | 2405b17 · health.py, knowledge.py | Stewardship tests for decline, repeated failure, deferral and recovery. A drop is an observation, not proof of revocation. |
| F12 | Implemented, terminal observation pending | 508fb47 · progress.py | Narrow resize, plain output and terminal stream tests. Check PowerShell hosts and screen reader. |
| F13 | Implemented locally | b57dcc3 · inbox.py, resources.py | Competing processes, failure and uncertain filing tests. Separate replicas require external coordination. |
| F14 | Implemented locally | b57dcc3, 7414d34 · decisions.py | Byte-preserving refusal of malformed and duplicate data. Restore a damaged shared file from a trusted copy. |
| F15 | Implemented | c264b17, 7414d34 · model_cache.py, model.py, resources.py | Four processes, one key and Win32 sharing retry. Check managed antivirus and disk restrictions. |
| F16 | Implemented for cooperating writers | c264b17, 7414d34 · resources.py, output.py, state callers | Revision conflict, interrupted replacement, checkpoints, review, selections and schedules. No distributed or multi-file transaction guarantee. |
| F17 | Implemented | 508fb47 · doctor.py, sources.py | Unknown project membership and incomplete page tests. Check overlapping tenant membership with approved fixtures. |
| F18 | Implemented | 508fb47, 3bd2a93 · doctor.py | Optional registers excluded from fixes, metadata separated from access and failed fixes prioritized. Validate tenant-specific fields. |
| F19 | Implemented, adoption pending | 2405b17, 8b40265 · health.py, maintenance.py | Deferral, approval, changed settings and return to verification. Draft input is not retained. |
| F20 | Implemented for supported settings | 8b40265, 61d5db5 · file_setup.py, wiki_setup.py, config_patch.py | Add/stop and repair-to-collection tests. Anchored YAML, complex manual bindings and unsupported sites may require settings-owner help. |
| F21 | Implemented, upgrade rehearsal pending | 8b40265 · update.py, setup_review.py | Existing migration, guided preservation, config review and inference tests. Check the accepted package in a clean workplace profile. |
| F22 | Implemented for tested diagnostics | b57dcc3, 7414d34 · diagnostics.py, writes.py, CLI handlers | Canary and structured error tests. Protect intended private output, local paths and retained data. |
| F23 | Implemented, human validation pending | 8b40265, 61d5db5, 2b7f425 · maintenance.py, intentions.py | GuidedJourney repairs and verifies without command switching. External authentication and Unix timer installation remain separate. |
| F24 | Implemented, human validation pending | 2b7f425 · private_context.py, intentions.py | Reopen by label, saved scope and confirmed follow-ups. Only explicitly stored work and actual checkpoints are recoverable. |
| F25 | Implemented on priority paths | 8b40265, 2b7f425 · file_setup.py, maintenance.py, AGENTS.md | Three ordinary folder inputs before review. Existing advanced editors retain their command conventions. Verify burden with participants. |
| F26 | Implemented, human validation pending | 2b7f425, 3bd2a93 · pm.py, helptext.py, intentions.py | Menu dispatch, help and private capture through the parser. Test task discovery without assistance across roles. |

## Verification and corrections

- The frozen product checkout ran `python -m unittest discover -s tests` in a disposable environment on Debian 13, Python 3.13.5. **1,039 tests ran in 181.740 s, 1,038 passed and one Win32-only test skipped.** [GitHub Actions](https://github.com/dstainton/pm-tools/actions/runs/49990349078) passed Python 3.9 and 3.13 on Ubuntu and 3.13 on Windows, each with 1,039 tests and one platform skip. No production accounts, live timers or organizational content were used.
- A separate Python 3.13.5 environment installed the local #127 archive, initialized a disposable home, then installed the M6 product archive at the unchanged version. A synthetic profile with an environment token reference, custom endpoint, model controls, disabled embeddings and a user comment survived `pm update --config-only`. The dry run left the bytes unchanged. Both help and structured status ran from the installed command. No inference or organizational calls were made.
- Checked relative links and anchors in 28 changed Markdown files, parsed 14 documented command forms and ran `git diff --check` and `git fsck --no-dangling`. Public Microsoft Learn access through the environment proxy was unavailable. The Windows review used MicrosoftDocs source files and CPython documentation on GitHub.
- The initial broad run found three editor helper errors, an independent-register regression and two overly generic messages. The wiki gate found a redundant register fetch. An overlapping local run imported modules from different revisions and was discarded. The frozen archive avoided that ambiguity.
- [Initial Windows CI](https://github.com/dstainton/pm-tools/actions/runs/49989052920) exposed alternate directory names and sharing violations. Check the alternate name returned by Windows itself, guard same-key commits and bound retries on sharing errors. [The next run](https://github.com/dstainton/pm-tools/actions/runs/49989706241) passed Windows and exposed a Python 3.9 optional positional parsing difference. Keep the question next to its command. All three jobs then passed.
- [Documentation CI](https://github.com/dstainton/pm-tools/actions/runs/49991670403) caught a manual change to the generated customisation guide. Added the same guidance to its generator and checked byte equality. The PR description links the final reruns.
- [Synthetic journeys](SCENARIOS.md) include path counts and scripted timings. [Baseline verification](VERIFICATION.md) remains historical. Native PowerShell, assistive technology, real organizations, deployment and human adoption are separate checks.

## Owner procedure following acceptance

1. Confirm the approved code is available through your installation channel. Pause timers and active writers. Back up settings, review records, private state, inbox, decisions, output and comparison memory together. Preserve environment-variable credentials separately under policy.
2. Follow [the installation-specific procedure](../../INSTALL.md#update-an-existing-installation). Review `pm update --dry-run` before updating. Use the same selected file throughout. An editable checkout needs its approved repository revision and the configuration-only step. Do not install this review branch into workplace use.
3. Open guided Doctor. Confirm path and overrides. Keep established endpoints, model controls, comments and consent. Review optional changes. Stop with q if needed. Check live access, then verify the intended Jira, Confluence and file sources. Compare a known reference, exclusions, membership and deadline. A failure is a reason to investigate before sharing results.
4. Run the [provider checks](BOUNDARIES.md) and [independent adoption protocol](../ADOPTION.md) with authorized controls. Renew only approved schedules and confirm a recorded start and usable outcome. Restore a matching protected backup if rollback is required. Keep older scans withheld until rechecked.
