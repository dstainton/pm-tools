# M7 onboarding review

[Introduction](../README.md) · [Guide index](README.md) · [Licensing decision](LICENSING.md) · [Adoption protocol](ADOPTION.md)

The product owner accepted [M7 at 17a0a05](https://github.com/dstainton/pm-tools/commit/17a0a05e6dad6316992a95c3d4a9d80d722fa064) on 2026-12-17 for **0.18.0**. [#130](https://github.com/dstainton/pm-tools/pull/130) merged at [5ea9a20](https://github.com/dstainton/pm-tools/commit/5ea9a20802fad96f0ba0f196f4dd6d310f9e04d8) with the same tree. The [0.17.0 baseline](https://github.com/dstainton/pm-tools/commit/25d5926f9a64e4b689845036b57b78292c876f9d) includes [#127](https://github.com/dstainton/pm-tools/pull/127), [#128](https://github.com/dstainton/pm-tools/pull/128), and [#129](https://github.com/dstainton/pm-tools/pull/129). The [evidence rules](decisions/0003-hybrid-knowledge.md) still apply. M7 requires no new service or data migration.

All six [PR jobs](https://github.com/dstainton/pm-tools/actions/runs/50110459220) passed. The duplicate push workflow lacked a macOS runner. The measurements below describe synthetic walkthroughs. Independent adoption, assistive technology, and workplace qualification remain open.

## What changed for a first visit

| Indicator | 0.17.0 walkthrough | M7 walkthrough |
|---|---|---|
| Introduction | 546 lines | 170 lines including the logo |
| Commands after installation to see the assessment | 4 including init and Doctor | 1 guided session |
| Commands through product, workstream, check, and daily view | 8 | 1 |
| Questions through first assessment with an existing token variable | 4 | 6 including explicit destination and local report approval |
| Documents for install and first result | README and INSTALL | README |
| Required terminal restarts with tools already on the command path | 0 | 0 |
| Windows after adding pipx to the command path | 1 in the manual guide | 0 with helper in the current session |
| Reconnect after saving a product | Run guided setup again, then check and open Today separately | Reopen guided setup, add a workstream, and accept Today |
| Repeat sign-in questions on return after saving | 0 | 0 |
| Controlled median through assessment | 103 ms | 32 ms |

The old count follows the documented path. Doctor and init were already optional for some users. M7 deliberately adds two safety decisions. The three entry points are a design choice. Recall and successful independent use have not been measured.

Timing used Linux, Python 3.13, five measured runs after one warm-up for each tree, fresh temporary homes, the same loopback Jira fixture, scripted responses, and in-process parser calls. The earlier sequence included init, guided setup, Doctor, and assess. The new sequence included opening the next menu and leaving it. The difference includes fewer parser calls and checks. It excludes software installation, process startup, real servers, and human reading or typing.

## Walkthroughs for repeat verification

Use a synthetic project and isolated state. The automated [first session](../tests/test_onboarding.py) substitutes a local service after parsing an example Cloud link. The [CLI fixtures](../tests/test_cli_end_to_end.py) and [guided checks](../tests/test_guided.py) exercise command behaviour separately. No live access or model downloads are needed.

| Journey | Action and observable check |
|---|---|
| 1. First assessment | Install in a clean profile. Follow the README. Find the summary, coverage, and detailed file. |
| 2. Daily view | Add a product and component workstream. Check membership and a saved daily list. Repeat with labels and no components. |
| 3. Analyst | Run lint and readiness. Compare findings with known incomplete stories. |
| 4. Scrum Master | Open Daily Scrum. Compare movement with fixture dates and review the planning groups. |
| 5. Developer | Run me. Compare the open list with the signed-in account. |
| 6. Service designer | Use [the investigation](INVESTIGATE.md) to check approved research against a decision and issue. Verify the citations and gaps. |
| 7. Meeting | Change one comment. Check the live issue, defer verification, and confirm older citations stay withheld. Approve a recheck. |
| 8. Sources | Try a wrong site, then add a verified page, register, and approved folder. Decline collection and check that no refresh ran. |
| 9. Local AI | Select an installed model on a simulated local server. Confirm search by meaning remains off until separately authorized. |
| 10. Without AI | Obtain the assessment and daily list without probing a model. Check lexical retrieval and factual reporting. |
| 11. Interrupted setup | Stop after the product save. Resume without entering credentials or creating a second product. |
| 12. Access failure | Decline the destination or deny project access. Check the original settings and hidden credential. |
| 13. Existing profile | Install over 0.17.0. Compare settings, working files, saved citations, and database integrity. |
| 14. Return after time away | Use Today to reopen a saved selection by description and review a follow-up. |
| 15. First-time navigation | Check help, menu labels, cancellation defaults, and direct recovery links. Observe unaided readers separately. |

## Review findings and checks

An independent agent tried the first session against synthetic sources and challenged the documentation and recovery steps. The review found that an unmapped Jira field made estimated stories look incomplete. The guided field choice now requires approval. Lint, readiness, Today, and saved report tables distinguish unverified values. The same leadership report showed **Unverified** before mapping and 11 open points after mapping. The [regression](../tests/test_onboarding.py) reads the saved table.

Other corrections cover Windows starter files, returning from optional setup, missing model keys, sign-in after a timeout, hidden token entry, optional search coverage, and assigned issues grouped by direct component. The [investigation](INVESTIGATE.md) identifies the separate decision to collect more evidence after a live check.

### Corrective review after [110017c](https://github.com/dstainton/pm-tools/commit/110017c1d20d7dcfbeec3e0071ee02ecd6566665)

| Finding | Before | Corrected journey |
|---|---|---|
| M7-IR01 | A missing token variable blocked the help menu. A rejected token left the user to replace it manually. | [Restore sign-in](START.md#restore-sign-in) opens for a missing credential. Choose **s** to check a saved one. Verify the destination and account before approving a new variable reference. |
| M7-IR02 | The first example ended with one live issue. | The [Juniper example](../README.md#find-answers-and-use-ai) covers permission, collection, coverage, search, citations, and optional local AI. |
| M7-IR03 | A label with no matches ended setup. | Correct the label, choose a component where available, or return to setup. A retry keeps the workstream and product answers. |

The [credential tests](../tests/test_credential_recovery.py) check private prompts, access failures, shared and separate references, cancellation, and competing edits. The independent challenge also tested model verification with a proxy configured, Windows line endings, a conflicting account, and a credential changed at the save prompt. The corrected paths isolate local requests, handle Windows text, and stop on conflicting identity or credential changes.

## Boundaries

The evidence covers scripted walkthroughs, regression tests, and inspection of the reading order, approvals, feedback, and recovery paths. Review the PR for exact runs and limitations. Nothing here demonstrates unaided adoption. Still needed are independent human observation, assistive technology checks, real permission and retention review, managed software and shell policies, synchronized provider behaviour, and approved local server qualification. No workplace deployment or scheduler registration is part of this change.
