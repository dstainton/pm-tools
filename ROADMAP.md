# pm-tools roadmap

## Authority and status

**Product-wide usability changes accepted, 2026-12-21.** Product owner Drew Stainton accepted [PR #135](https://github.com/dstainton/pm-tools/pull/135) at [`42969f164c591313e205c09a0cf2ad3d1a5522cd`](https://github.com/dstainton/pm-tools/commit/42969f164c591313e205c09a0cf2ad3d1a5522cd). Independent review confirmed resolution of all R1, R2 and R3 findings. The [task menu and working roles](docs/JOURNEYS.md) build on the recovery below. The changes also cover plain language, sign-in, command learning, reports and evidence checks.

The [PR checks](https://github.com/dstainton/pm-tools/actions/runs/50788683606) and [branch checks](https://github.com/dstainton/pm-tools/actions/runs/50788673398) passed for the accepted implementation. [Human observation](docs/ADOPTION.md), assistive technology, workplace use, live permissions, distribution and scheduling still require validation. [Evidence and conflict checks](docs/LEVEL2.md#verification-limits) retain their limits.

**Usability recovery accepted, 2026-12-20.** After independent review, product owner Drew Stainton accepted UR01 through UR10, all seven R1 corrections and UR10-B in [PR #134](https://github.com/dstainton/pm-tools/pull/134) at [`66024aaced779cf558cad036476eea6b0fbab4a3`](https://github.com/dstainton/pm-tools/commit/66024aaced779cf558cad036476eea6b0fbab4a3). The recovery covers installation and updates, guided setup, daily tasks, sign-in, commitments, verification, retrieval, private saves and output compatibility.

The [PR checks](https://github.com/dstainton/pm-tools/actions/runs/50666074692) and [branch checks](https://github.com/dstainton/pm-tools/actions/runs/50666068574) passed for the accepted implementation. [Report regressions](tests/test_recovery_boundaries.py) verified all four combinations of report source coverage and optional local knowledge availability using synthetic evidence. Assistive technology, workplace use, live tenant permissions, distribution and scheduling still require validation.

**Level 2 product completeness accepted, 2026-12-19.** After successful independent review, Drew Stainton accepted the [implementation at `d77ca5d5a32324948843eb14a1769518b3b45a1c`](https://github.com/dstainton/pm-tools/commit/d77ca5d5a32324948843eb14a1769518b3b45a1c) in [PR #133](https://github.com/dstainton/pm-tools/pull/133). [J01 through J08 and all subsequent corrective findings](docs/LEVEL2.md#product-completeness-review) are resolved. The [validation requirements and limitations](docs/LEVEL2.md#verification-limits) still apply.

**Level 2 accepted, 2026-12-18.** Product owner Drew Stainton accepted [Start with pm](docs/LEVEL2.md) after independent review confirmed resolution of R1 through R10 in [PR #132](https://github.com/dstainton/pm-tools/pull/132). Level 2 simplifies installation and lets people start from an evidence-based overview, complete one task and return to the shell.

The published release remains `0.18.0`. The [original Level 2 implementation](docs/LEVEL2-RECHECK.md#implementation-acceptance), product completeness work, usability recovery and task menu are part of the unpublished `0.19.0rc1` candidate. [M1.3 independent adoption](docs/ADOPTION.md) and workplace validation remain open. [ADR 0004](docs/decisions/0004-terminal-entry.md) remains proposed. Earlier milestones below retain their original scope.

The product owner accepted **M7 for 0.18.0** on 2026-12-17. [#130](https://github.com/dstainton/pm-tools/pull/130) integrated the simpler introduction, guided onboarding, role guides, and [all three review corrections](docs/M7-REVIEW.md). See the [Windows upgrade guide](docs/UPGRADE-0.18.md). Implementation acceptance leaves [independent human adoption and workplace validation](docs/ADOPTION.md) open.

The product owner accepted M6 on 2026-12-17 for release **0.17.0**. [#127](https://github.com/dstainton/pm-tools/pull/127) integrated local inference and installation guidance. [#128](https://github.com/dstainton/pm-tools/pull/128) integrated the [M6 implementation](docs/m6/IMPLEMENTATION.md), including [F01 through F26](docs/m6/IMPLEMENTATION.md#finding-dispositions) and [IR01 through IR21](docs/m6/corrective/README.md#independent-findings-register).

[Earlier assessments](docs/m6/README.md) record the review at each stage. Acceptance covers the implementation within its documented restrictions. Workplace permissions and performance, synchronized providers, real schedules, assistive technology, and independent human adoption still require validation. See the [historical 0.17.0 upgrade guide](docs/UPGRADE-0.17.md).

Implementation of M0 through M5 is complete and accepted. **M1.3 human adoption validation remains pending** before wider adoption.

- M0 realignment merged in [#113](https://github.com/dstainton/pm-tools/pull/113).
- M1 guided setup and M2 reliability work merged in [#114](https://github.com/dstainton/pm-tools/pull/114) and [#121](https://github.com/dstainton/pm-tools/pull/121).
- M3 unified knowledge foundation merged in [#122](https://github.com/dstainton/pm-tools/pull/122) with the documented limitations.
- M4 merged in [#123](https://github.com/dstainton/pm-tools/pull/123). The product owner accepted and closed M4 on 2026-12-16 within the revised scope of [hybrid evidence retrieval and deterministic reasoning](docs/decisions/0003-hybrid-knowledge.md).
- M5A (M5.1, M5.2 and personal M5.4 workflows) merged in [#124](https://github.com/dstainton/pm-tools/pull/124). The product owner accepted and closed M5A on 2026-12-16 with the documented limitations. [Everyday workflows](docs/EVERYDAY.md#current-matters) integrate current obligations, private follow-ups and cited topic retrieval for meeting preparation.
- M5B (M5.3 and reporting for M5.4) merged in [#125](https://github.com/dstainton/pm-tools/pull/125). The product owner accepted M5B and closed M5 on 2026-12-16. The [M5 assessment](docs/M5-REVIEW.md) records the verification results and accepted limitations.

The product owner accepted and closed the [operational maturity, cognitive accessibility and unified organizational knowledge follow-up](docs/OPERATIONS-REVIEW.md) on 2026-12-16. [PR #126](https://github.com/dstainton/pm-tools/pull/126) merged all four independent review corrections. [Workplace validation](docs/OPERATIONS-REVIEW.md#pending-operational-validation) and M1.3 remain pending.

The next phase emphasizes operational use, installation and update validation, human adoption and evidence-driven improvement. [ADR 0003](docs/decisions/0003-hybrid-knowledge.md) remains authoritative. Further model-assisted interpretation, iterative gathering and generated synthesis are deferred pending demonstrated user need.

Drew Stainton approved M0C decisions D01–D07 on 2026-12-14 and subsequently approved the roadmap, assignment identifiers and sequence below. Each implementation assignment still requires separate owner authorization.

The [North Star](NORTH_STAR.md), [architecture](docs/ARCHITECTURE.md) and [ADR 0002](docs/decisions/0002-evidence-first-knowledge.md) govern the work. Apply [accessibility](docs/ACCESSIBILITY.md) and [knowledge integrity](docs/KNOWLEDGE-INTEGRITY.md) throughout.

| Milestone | Objective | Outcome |
|---|---|---|
| M0 | Product and architectural realignment | Review coherent product, architecture and development guidance. |
| M1 | Installation and guided setup | Non-technical colleagues can independently reach useful work and refine scope. |
| M2 | Operational usefulness and reliability | Protect personal memory, trustworthy catch-up and outstanding matters. |
| M3 | Unified knowledge foundation | Reuse authorized evidence across workflows. |
| M4 | Knowledge retrieval and intelligence | Answer product questions with applicable, verifiable evidence. |
| M5 | Integrated product intelligence | Bring validated knowledge into daily decisions and communication. |
| M6 | Cognitive accessibility and operational reliability | Resume daily work, check current evidence, and recover from interruptions with guidance. |
| M7 | Product introduction and accessible onboarding | Connect a project, assess it, recover from mistakes, and reach Today in one guided session. |

## Approved decisions

- **D01** supersedes ADR 0001 with a local evidence foundation. **D02** aligns governance and makes accessibility and knowledge integrity permanent.
- **D03** permits Jira project-only setup and assessment. **D04** requires successful local outputs before checkpoint advancement. **D05** separates unresolved matters from changes.
- **D06** freezes experimental semantic discovery. Preserve assets and infrastructure. Extension or deletion requires separate approval.
- **D07** prioritizes essential reliability work before wider adoption.

## Approved assignment order

1. **M2.1 · Protect personal notes.** Preserve notes and numbering across capture, editing, filing and dropping. Fail safely on unreadable or malformed stores and interrupted writes. If Jira creation succeeds but local saving fails, identify the created issue and support reconciliation without duplicate creation.
2. **M2.2 · Protect checkpoints.** For `pm report` and `pm changes`, advance only after successful rendering and all required local outputs. Retain prior valid state on output or checkpoint failure. Preserve named windows, incomplete-read safeguards and audience isolation. Report publishing separately.
3. **M2.3 · View the inbox without inference.** Show stored notes deterministically with no model request. Keep drafting available through explicit action.
4. **M1.1 · Guide basic Jira setup.** Extend setup and doctor. Accept supported project URLs, validate destination and access before saving, preview redacted changes and obtain approval. Enable whole-project assessment without products, workstreams, a model or semantic discovery.
5. **M2.4 · Show outstanding matters.** Keep older unresolved risks and decisions visible independently of period changes. Show unknown statuses and coverage limits. Preserve audience restrictions.
6. **M1.2 · Refine configuration progressively.** Guide product, workstream, documentation and register setup through questions and supported URLs. Preserve existing settings and user data.
7. **M1.3 · Validate independent adoption (pending).** Observe non-technical colleagues installing, configuring, using and updating from published instructions. Record completion, assistance and unresolved barriers before wider adoption.

## Later milestones and review gates

| Order | Dependency and scope | Evidence for review |
|---|---|---|
| 8 · M3 (accepted) | Build on validated source scope and reliable persistence. Reuse collectors, normalization, SQLite and search without requiring semantic classification or migrating all commands. | Reconcile synthetic source counts with indexed evidence, explain every omission and reproduce citations after refresh and interruption. |
| 9 · M4 (accepted) | Prefer authorized hybrid retrieval over M3 evidence. Retain lexical operation, cited comparisons and explicit gaps. | Measure relevant evidence found and missed, unsupported claims, correct supersession and abstention on reviewed cases. Check for unauthorized disclosures. |
| 10 · M5 (accepted and closed) | Integrate evaluated M4 results into selected awareness, register and reporting tasks. Retain human decisions and approval of writes. | Compare task completion and manual follow-ups with existing workflows. Verify traceability, outstanding-item visibility and audience separation. |

Review outcomes and limitations with the owner before advancing. Additional architectural complexity requires a demonstrated need and comparative evaluation.

## Historical work

Earlier Phase 0 established governance. Phase 1 delivered whole-project assessment, dispositions and coverage. Former Phase 2 delivered checkpointed collection, structured evidence, search, benchmark tools and experimental classifiers. Its classifier-first sequence and proposed graph dependencies are historical. Existing readiness, backlog recovery, metrics, reporting, notes and approved write workflows remain in scope for preservation.
