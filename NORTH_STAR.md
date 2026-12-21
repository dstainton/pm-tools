# pm-tools North Star

A person who knows only `pm` can choose a professional task, finish it and return to work. Show commands as an optional learning aid by default. Keep every operation independently available as a command. From first visit to the recipient’s report, [use plain language](docs/PLAIN-LANGUAGE.md), explain the limits of evidence and protect access. Keep new credentials outside settings.

A person who remembers only `pm` should be able to recognize a professional task and finish it. Keep reusable commands for automation. Offer deliberate, deterministic guidance through `pm task` and working-role choices through `pm role`. Leave future inference orchestration outside this experience.

pm-tools is a local-first product management and knowledge assistant. It reduces the effort of keeping track of work, understanding organizational decisions and communicating what matters. It serves product managers, business analysts and scrum masters, including people without technical backgrounds.

## What people should be able to do

1. **Product and delivery awareness.** See what changed, what needs attention and what is ready. Assess a whole backlog, including unclaimed work, and recover it without losing history.
2. **Organizational knowledge assistance.** Find an applicable answer, see its source and understand where the evidence falls short.
3. **Leadership and team reporting.** Prepare concise, traceable updates appropriate to each audience.
4. **Personal working memory.** Capture a thought quickly, return to a decision and resume work without reconstructing context.
5. **Knowledge stewardship.** Recognize stale, disputed and superseded information while preserving the reasons for earlier decisions.
6. **Register integration.** Keep unresolved risks and decisions visible alongside changes to risk, decision and architecture decision records.

## Principles

- Design for [accessibility](docs/ACCESSIBILITY.md) from installation through everyday use. Offer one clear starting point, manageable results and an obvious next action. Open `pm` for a private-by-default overview. Finish one outcome at a time and return to the shell. Connect a Jira project when needed and refine scope progressively.
- Use evidence to connect product strategy to priorities and measurable outcomes. Weigh trade-offs against commitments and dependencies. Judge work by its intended value and maturity. Preserve assessment, readiness, metrics and reporting. Throughput alone cannot demonstrate value. An incomplete backlog is a supported starting point.
- Uphold [knowledge integrity and privacy](docs/KNOWLEDGE-INTEGRITY.md). Distinguish observations, calculations, interpretations and gaps. Explain uncertainty. Let people check material conclusions.
- Prefer simple, maintainable, deterministic processing. Keep chat and embedding search optional and separately authorized. Preserve factual preparation and lexical retrieval without inference. [ADR 0003](docs/decisions/0003-hybrid-knowledge.md) governs interpretation. Keep personal notes private and respect organizational information controls.
- Preserve useful write workflows. People review and explicitly approve consequential changes and distribution. Keep those actions auditable and check for conflicts.

## Boundaries

Jira and documentation systems remain systems of record. General-purpose enterprise search, autonomous product management, autonomous semantic configuration discovery, employee monitoring and productivity surveillance are outside scope. pm-tools must never bypass organizational controls. It operates independently of the Sixern Software factory and other software development factories.
