# M6 review | Coming back to work with pm-tools

> [The product owner accepted M6](../../ROADMAP.md#authority-and-status) on 2026-12-17 for 0.17.0. Review status below is historical. Workplace and independent human validation remain open.

[Extended corrective report and IR01 through IR14](corrective/README.md) supersede the earlier operational descriptions where they differ. The original review record follows.

[Subsequent implementation and independent review](IMPLEMENTATION.md). The assessment below records the original baseline.

**Assessment and proposals for Drew Stainton · Independent review pending**

[Assessed main at 70dec40](https://github.com/dstainton/pm-tools/commit/70dec40eea281ec0694d1108b7476991ce620974) · 0.16.0 · 2026-12-16

## A. Executive assessment

**Can I return after two weeks with one command? Partly.** With a working configuration and workstream, `pm today` brings back dates, blockers, unresolved matters and personal reminders. It can flag stale knowledge. Its movement window normally covers one day. It cannot tell me everything since I left, resume a repair or establish that my refresh job still runs. If setup or the operational read fails, I may never see the local knowledge check. A project-only user is directed to assessment or setup.

**Will it tell me when trust is impaired? Inconsistently.** A failed scan correctly withholds evidence. A finished scan can still miss whole folders. The same generic advice covers waiting for a server and correcting a bad record. A failed project count can even appear healthy. The main burden is having to infer what the application knows, then remember which checks remain.

### Where the evidence changes priorities

1. **Protect the intended scope and saved work first.** A missing explicit config can silently select another file. A space-wide title match can attach a workstream to a page outside its expected parent. Two simulated note captures both confirmed number 1 and only one survived. These are demonstrated paths, with no evidence of an actual workplace disclosure or lost note. See F01, F02 and F13.
2. **Explain failures before asking people to repeat expensive work.** In the 43-minute Jira run, 28,928 saved records were withheld. The last visible stage cannot establish why. Multiple synthetic failures reproduced that message and retained a usable cursor. A single unresolved Confluence title or register stopped the default plan before the first descendant read. Correcting just a wiki field can cost Jira and file verification too. See F03 to F07.
3. **Separate a finished scan from useful coverage.** Six indexed files and 869 uncertain entries justify a warning on first use. There is no reliable denominator. Preserve conservative Windows exclusions and test the provider before considering greater access. Monitor expected refreshes separately from evidence age. See F08 to F11.
4. **Give the user one route back.** Prioritize impact in the daily view. Offer one guided step, remember the last safe point and confirm recovery only after verification. Keep optional improvements below operational failures. An analyst preparing a decision, a scrum master checking blockers and a PM preparing a leadership report need different scope warnings. None should have to manage a second task list.

### Keep what works

Reuse project-only guided setup, explicit previews, deterministic readiness and assessment, numbered daily actions, dated private reminders, scoped comparisons and saved investigations. Retain per-page SQLite transactions, separate file roots, the process-owned knowledge lock, exact citations, access and freshness gates, lexical fallback, reviewed leadership selections and audience isolation. Preserve all [accepted M0 through M5 decisions](../../ROADMAP.md), [M5 acceptance](../M5-REVIEW.md), [#126 closure and pending checks](../OPERATIONS-REVIEW.md), [ADR 0002](../decisions/0002-evidence-first-knowledge.md) and [ADR 0003](../decisions/0003-hybrid-knowledge.md). Semantic discovery remains frozen. [PR #127](https://github.com/dstainton/pm-tools/pull/127) was open and unmerged at review. Its proposed defaults are outside this baseline.

### Decisions for the owner after independent review

| Decision | Recommendation and consequence |
|---|---|
| D1. Compatibility and trust | Approve explicit failure when a selected config is missing, and intervention on ambiguous legacy bindings. Scripts that relied on fallback need transition guidance. Never silently widen access. |
| D2. Verification boundaries | Commission a dependency map and migration proof. Keep source-wide withholding. Consider independent Confluence units only through a separate governance review. No approval to surface withheld material is assumed. |
| D3. Maintenance interaction | Trial a small private section on Today and an interactive doctor mode. Decide which sources, registers and schedules are expected, what may be deferred and how long to keep private operational history. |
| D4. Recovery and provider risk | Permit bounded retries of proven read operations only after cost tests. Require provider-specific evidence of zero unintended hydration before any Windows exception. |
| D5. Adoption | Review new workplace reports against the register, then select one bounded assignment. Keep workplace validation and [M1.3 independent observation](../ADOPTION.md) open. |

## Reading paths

- [B. Findings register](FINDINGS.md) gives severity, evidence, workarounds and testable corrections.
- [Operational analysis](OPERATIONS.md) traces failure, health, permissions, configuration, file safety and concurrent use.
- [C. User journeys and proposed terminals](JOURNEYS.md) covers the fourteen scenarios, cognitive measurements and examples.
- [D. Proposed roadmap and E. Permanent requirements](ROADMAP.md) separates fixes from decisions and defines independent gates.
- [F. Verification and remaining trials](VERIFICATION.md) records tests, reproductions, limits and workplace protocols.

No implementation, change in authority, acceptance amendment, release or rollout is proposed for execution in this review.
