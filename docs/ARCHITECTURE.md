# Architecture

## Current implementation at 0.16.0

- `pm.py` routes the Python CLI and applies scope. `commands/` coordinates workflows. Setup, review and doctor use configuration editing, validation and migrations in `core/`.
- `core/sources.py` provides Jira, Confluence and optional SharePoint access. Workstream membership uses anchors, Epics, components and selectors. Whole-project inventory and assessment can include issues outside those filters.
- Operational commands gather facts directly. Metrics and readiness checks use deterministic rules. Reports share renderers and use audience-specific state. Register gathering reads Confluence page hierarchies. Personal notes and comparison snapshots use local files.
- Model-assisted workflows include drafting, page summaries, deeper review and inbox suggestions. Fetch and model caches serve different purposes. Existing write workflows include confirmation and publishing.
- Experimental `pm discover` exposes checkpointed collection, raw Jira payloads, comments, history, Confluence indexing and SQLite FTS5 search. `core/discovery_fts.py` stores citations, timestamps, digests and separate structure and label data. Collection and search can run without semantic classification.

## Approved direction

[ADR 0002](decisions/0002-evidence-first-knowledge.md) governs shared evidence. Reuse adapters, normalized facts and indexes where scope and freshness permit. Keep operational queries and business rules appropriate to their purpose. These responsibilities do not require separate layers, services or databases.

- Guide setup with questions and supported URLs. Verify the destination and access before saving a reviewed, redacted change. Basic Jira setup and whole-project assessment must work without products, workstreams or a model. Preserve existing scopes, custom fields, flags and saved data.
- Preserve valid notes and checkpoints on failure. Render and finish all required local outputs before advancing comparison state. Preserve explicit-window behaviour and audience isolation. Report external publishing separately.
- Distinguish outstanding matters from period changes. Show unresolved risks and decisions regardless of edit date, including limits on what was checked.
- Apply [accessibility](ACCESSIBILITY.md) and [knowledge integrity and information governance](KNOWLEDGE-INTEGRITY.md) to all workflows. Keep model assistance bounded and optional for basic operations.

## Known limitations

Guided setup validates Jira Cloud access before saving. Legacy setup can save before checking access. Inbox listing uses stored notes unless `--suggest` is requested. [Inbox recovery](EVERYDAY.md#inbox-recovery) protects against failed writes but cannot coordinate concurrent writers across synchronized folders. Report and changes checkpoints can advance before output succeeds. Register details depend on the reporting start date and result limits. A page catalogue cannot establish every current status. Native Confluence database rows differ from child pages.

Operational and offline collection overlap. Indexed documents can be replaced on refresh. Search hits alone do not establish revision history, authority or supersession. Confluence text loses section boundaries and older records can mix labels into body text. Preserve original structure and validate coverage before relying on reuse.

## Experimental and deferred work

Semantic configuration discovery, including profile inference, embedding classification and inferred graphs, is frozen. Preserve assets and benchmarks. Neither extension nor deletion is approved. The [previous graph decision](decisions/0001-pm-knowledge-graph-foundation.md) is historical. The [roadmap](../ROADMAP.md) sets review gates for further work.
