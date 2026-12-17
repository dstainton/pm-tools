# D. Proposed M6 implementation roadmap

[Review index](README.md) · [Findings](FINDINGS.md) · [Scenario tests](JOURNEYS.md)

**Planning only.** The [accepted roadmap](../../ROADMAP.md) still governs. Each package below is a review gate. Where a package contains separate corrections, lettered slices are independent candidate assignments, each with its own approval and review. No sequence authorizes the next assignment. Recheck main, #127 and new workplace evidence before choosing the first slice.

## Order and rationale

| Priority | Candidate work | Why now |
|---|---|---|
| First | P1a–d, P2a–c | Prevent unintended reads and acknowledged data loss. Make the next long failure diagnosable and first-run coverage honest. These address observed harm without relaxing retrieval. |
| Next | P3, P4, P5 | Stabilize remaining writers and let everyday use surface and carry unfinished work. |
| Then | P6, P7 | Make common repairs durable and limit expensive repetition once outcome and cost are observable. |
| Separate decisions | P8, P9 | Narrow invalidation or support cloud placeholders only after equivalence and safety evidence. Windows observation under existing safeguards can inform priorities earlier. |

D1 through D5 are [owner decisions](README.md). P1 and P2 can be reviewed independently for unaffected paths. Pilot the wording with representative users before committing to additional commands. A confirmed loss, scope violation or provider transfer takes precedence over convenience.

### P1. Protect trusted inputs and personal memory

- **Scope and reuse.** (a) Pin explicitly selected settings for interactive and scheduled reads, surface selection reason and sanitize diagnostic exceptions. (b) Validate legacy wiki ancestry and conflicting aliases before collection. (c) Detect repeated Jira issue identities across pages and resumptions. (d) Protect local notes and decisions through validated load, edit and atomic save. Reuse path resolution, existing tree helpers, current generation records, inbox validation and pending markers.
- **Dependencies and limits.** F01–F03, F13–F14, F22. D1 for changed fallback and ambiguous bindings. No mass rebinding, historical data cleanup, acceptance change, distributed lock or new write authority. Preserve explicitly approved independent roots.
- **Architecture and regressions.** Fail closed before an unintended request. Use existing SQLite evidence identity for a generation and a per-file guard for private stores. Test missing overrides, conflicting title/ID, duplicate token versus distinct-token duplicates, overlapping legitimate wiki roots, malformed state, two processes and external filing interruption.
- **Documentation and independent exit.** Update config precedence, scheduling, scope and inbox recovery guides. Reviewer replays X1, C2, J3, H2 and R1 for the relevant slice. Require zero wrong-profile or wrong-tree calls beyond approved validation, no false complete duplicate inventory, no raw canary and no falsely confirmed lost edit. Document compatibility changes before approval.

### P2. Make completion and failure understandable

- **Scope and reuse.** (a) Safe typed source and stage information, retained page, retry eligibility and expiry for sync, refresh and status. (b) Distinct scan and coverage outcomes, file counters, diagnostic unknowns and miss warnings. (c) Width-safe progress and clean cancellation. Reuse current status, limitations, knowledge renderers, progress lifecycle and terminal width helpers.
- **Dependencies and limits.** F04, F06, F08, F10–F12, F17, F22. Use P1 redaction conventions. Independent of fingerprint migration. No retry expansion, provider exception, scheduler change or new service.
- **Architecture and regressions.** Add backward-readable reason codes and optional counters to existing state. Preserve consumer schemas and exit meanings. Exercise J1, H1/H2, C1, L1, T1, SQLite rollback and cancellation. Include unknown exceptions, redirected stdout/stderr, narrow screens and a conflicting writer.
- **Documentation and independent exit.** Update knowledge, CLI progress, files and troubleshooting examples. Reviewer identifies saved progress, withheld unit, action and automatic plan from each result. Require all injected cases classified or explicitly unknown, no false all-clear, no repaint wrapping and no JSON contamination. PowerShell rendering requires Windows evidence.

### P3. Protect concurrent resources without blocking useful reads

- **Scope and reuse.** (a) Unique temp writes for model, timing and page caches. (b) Shared edit checks across config writers and review records. (c) Collision checks for saved selections, scoped outputs, comparison memory and audit. (d) Reconcile scheduler and update state transitions. Reuse fetch cache, guided save, state replacement and action numbering.
- **Dependencies and limits.** F13–F16. Build on P1 local writer discipline. No global single-instance gate, distributed synchronization or production task intervention.
- **Architecture and regressions.** Guard only the actual target, including path aliases. Validate revisions after slow work or approval. Test synchronized starts, crash, unreadable state, output failure, same and disjoint paths, OS task success plus local failure and package success plus migration failure.
- **Documentation and independent exit.** Publish a two-terminal compatibility table and safe recovery examples. Reviewer repeats R2/R3 on supported systems. Require no corrupt cache, duplicate private name success, stale replacement or checkpoint advance on failed output. Unrelated reads and writes must complete.

### P4. Surface material health through normal work

- **Scope and reuse.** (a) Collapse and prioritize status in Today and doctor with separate evidence and operational windows. (b) Compare approved baselines and expected refresh slots. (c) Carry relevant limitations through ask, search, show, private briefs and audience-safe report disclosure. Reuse maintenance, scans, scheduled intent and awareness.
- **Dependencies and limits.** F08, F10–F11, F17–F19. P2 and D3. P3 for mutable state. No remote monitoring, new database, automatic schedule, telemetry or private data in shared views.
- **Architecture and regressions.** Minimal bounded private history in existing local storage. Distinguish manual and scheduled attempts and unknown legacy records. Test missing, sleeping, overlapping and recovered jobs, clock shifts, baseline changes, first run, expected exclusions, hidden reminders, missing snapshots and no-workstream fallback.
- **Documentation and independent exit.** Update Today, Automation, everyday and audience guides. Reviewer checks scenarios 1, 6, 7 and 12. Require one grouped incident per underlying failure, due and resolved transitions, no warning for an absent optional schedule, actions-only JSON unchanged and zero private canaries in exports, model inputs or MCP.

### P5. Resume a repair and understand an upgrade

- **Scope and reuse.** (a) Trial guided doctor backed by current checks, preview and review tools. (b) Add active settings inspection and guided file change or stop. (c) Provide post-upgrade change summary and pending verification. Reuse dated reminder semantics, setup review and migration records.
- **Dependencies and limits.** F01, F19–F21. P1, P3, P4, D3 and #127 reconciliation. No competing configuration system, migration of private notes, automatic approval, new inference or silent purge.
- **Architecture and regressions.** Private step state tied to configuration revision. Test interruption before and after approval, file conflict, missing secret reference, unsupported YAML, stale comments, custom model, due deferral, restart after save and schedule failure. Keep unattended paths non-interactive.
- **Documentation and independent exit.** Update install, upgrade, folder and recovery guides with path examples. Reviewer completes scenarios 8, 9, 13 and 14 in fixtures. Zero manual edits on supported paths. Cancellation preserves settings. Verified recovery is distinguishable from pending. Human adoption stays open.

### P6. Repair Confluence references by URL

- **Scope and reuse.** Extend the existing trusted page input to reviewed replacement and conversion for team, product, workstream and each register type. Separately validate folder and explicit-scope routes. Reuse adapters, config validation, tree and register helpers.
- **Dependencies and limits.** F02, F06, F20. P1 and P5, D1. Never use pasted network destinations directly, auto-rebind, expand a tree, alter publishing targets or expose a partial scan.
- **Architecture and regressions.** One normalized resolver across validation and collection where semantics agree. Preserve different operational filters. Test unsupported site, redirect, ambiguous title, wrong parent, moved space, 404, denied, archived, overlapping roots and explicit scopes. Check previews and post-save synchronization.
- **Documentation and independent exit.** Publish supported link forms, title compatibility and migration examples. Reviewer repeats C1/C2 and scenarios 2–3. Require zero credentials to untrusted hosts, zero silent replacement, unambiguous preview and matching access plus retrieval before closure.

### P7. Bound recovery cost

- **Scope and reuse.** Trial bounded transient read retries, persistent cooldown, recurring fault detection and continuation guidance. Reuse HTTP helper semantics, existing page commits and authorized refresh.
- **Dependencies and limits.** F04–F05, F10. P2, P4 and D4. No changed write retries, background worker, link expansion, child omission, relaxed freshness or unmeasured increase in parallelism.
- **Architecture and regressions.** One retry budget per source run with persisted next eligible time. Compare the [cost workloads](OPERATIONS.md) and J1/J2 with identical budgets and injected clocks. Include interrupted wait, repeated failure, malformed history, high latency and expiry.
- **Documentation and independent exit.** Explain time limits, cancellation, continuation and when a restart loses work. Reviewer requires no early 429 retry, no retries of permanent invalid input, exactly equivalent eligible references after recovery and measured cost before tuning. Retain baseline if benefit is unproven.

### P8. Prove narrower invalidation before changing it

- **Scope and reuse.** (a) Derive a per-source dependency map, preview the impact and compare signatures without changing visibility. (b) Consider independently verified wiki units only as a separate governance proposal. Reuse versioned boundaries, generation, memberships, foreign keys and purge.
- **Dependencies and limits.** F06–F07, D2 after P1/P6. No automatic conversion, stale fallback, partial retrieval or new store. A changed retrieval unit requires its own accepted decision and migration review.
- **Architecture and regressions.** Differential mutation tests for every dependency, alias, authorization change, denied ancestor, overlapping scope, current and expired cursor, saved selection, hybrid vector and reviewed audience selection. Include old environments and rollback.
- **Documentation and independent exit.** Publish a dependency and migration matrix with checkpoint consequences. Reviewer requires scenario 10 and C3 inverse controls, all original denials preserved and zero unauthorized derivatives. Unknown equivalence stays withheld. Stop after the proof for a separate decision.

### P9. Establish Windows provider compatibility

- **Scope and reuse.** Observation with synthetic files first. Compare entry, path and handle evidence with existing file checks. Consider a provider-specific exception only in a later, separately authorized assignment.
- **Dependencies and limits.** F08–F09, P2, D4 and authorized test equipment. No reparse relaxation, pin changes, implicit downloads, dependency addition or provider integration during assessment.
- **Architecture and regressions.** Retain ordinary local and LAN controls. Require the [Windows matrix](VERIFICATION.md), race tests and retrieval evidence by provider and version. Unknown safety remains unsupported.
- **Documentation and independent exit.** Publish supported configurations, known gaps, no-recall proof and safe alternatives. Reviewer requires zero unintended content transfers, zero scope escape and exact expected local controls for each claimed combination. No evidence means no compatibility claim.

## E. Proposed permanent requirements

These would amend future acceptance after owner review. They do not edit the current requirements.

| Existing obligation to enforce more strongly | Required review evidence |
|---|---|
| [Accessibility](../ACCESSIBILITY.md) already requires one start, bounded results, context, safe cancellation and usable setup. | Include an interrupted and returning-user walkthrough for each meaningful change. Identify the next action, saved work, pending work, automatic outcome and omitted information on every exit. |
| [CLI progress](../CLI-PROGRESS.md) already requires advance notice, ongoing feedback, useful failure and clean output. | Inject a slow step, resize, interrupt and redirect. Assert readable plain lines, valid machine output and safe error classification. Observe real screen-reader and PowerShell behaviour where affected. |
| [Knowledge integrity](../KNOWLEDGE-INTEGRITY.md) already requires authorized scope, provenance, uncertainty and privacy. | Include withheld, ambiguous, stale, conflicting, missing and revoked inputs. Test exact references, derivatives, citations, private streams and audience-specific exports end to end. |
| [Agent guidance](../../AGENTS.md) and D04 already protect incomplete work, approvals and checkpoints. | Require failed-output, stale-preview and re-entry tests. State what remains after partial success, including any external action and reconciliation. |

| Genuinely new proposed requirement | Falsifiable acceptance check |
|---|---|
| Maintenance effort budget | Record path counts and observed assistance. Supported routine recovery needs zero unprompted commands beyond Today, YAML edits or tasks left solely to memory. Explain exceptions and owner disposition. |
| Health semantics and persistence | Every new source declares expected units, comparable counts, freshness, scope dependencies, retry eligibility and resolution proof. Inject one first-run omission, one regression and one recovery. |
| Private incident lifecycle | Prove deduplication, dated return, changed severity, revalidation after edits, retention and private deletion. Acknowledgement cannot change evidence gates. |
| Configuration and upgrade impact | Test pinned file selection and one-field mutations across positive and negative controls. Preview verification cost and preserve chosen settings, comments and inference permissions. |
| Concurrent ownership | Name each mutable resource and commit point. Race same and different targets and terminate a writer. Verify every acknowledged durable change or an explicit refusal. |
| Automation and provider claims | Demonstrate expected versus actual job occurrence, cost within freshness limits and platform-specific no-download evidence. Record untested combinations explicitly. |

Each future review should attach the changed journey, before-and-after transcripts, synthetic regressions, platform results, privacy checks, assumptions, outstanding human tests and rollback or reconciliation instructions. Carry forward [M1.3](../ADOPTION.md) regardless of automated results.
