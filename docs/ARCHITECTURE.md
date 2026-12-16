# Architecture

## Current implementation at 0.16.0

- `pm.py` routes the Python CLI and applies scope. `commands/` coordinates workflows. Setup, review and doctor use configuration editing, validation and migrations in `core/`.
- `core/sources.py` provides Jira, Confluence and optional SharePoint access. Workstream membership uses anchors, Epics, components and selectors. Whole-project inventory and assessment can include issues outside those filters.
- Operational commands gather facts directly. Metrics and readiness checks use deterministic rules. Reports share renderers and use audience-specific state. Register gathering reads Confluence page hierarchies. Personal notes and comparison snapshots use local files.
- Model-assisted workflows include drafting, page summaries, deeper review and inbox suggestions. Fetch and model caches serve different purposes. Existing write workflows include confirmation and publishing.
- Experimental `pm discover` exposes checkpointed collection, raw Jira payloads, comments, history, Confluence indexing and SQLite FTS5 search. `core/discovery_fts.py` stores citations, timestamps, digests and separate structure and label data. Collection and search can run without semantic classification.

## Shared evidence

[`pm knowledge`](../README.md#search-approved-evidence) uses `core.knowledge.connect` and the `sync`, `status`, `retrieve` and `purge` operations. `core.knowledge_sources` reuses Jira pagination, configured membership, Confluence inventory, register properties and evidence normalization. Each inventory page, children, scope memberships, FTS5 updates and continuation commit together. Refresh rechecks visibility and children. Matching issue timestamps and space inventory versions permit reuse of descriptions and readable storage respectively. Refresh replaces mutable metadata and rechecks rendered content. Scoped page inventory can support a published v2 fallback after a v1 miss. Drafts are excluded. Tree scans can require full reads. Pagination over a changing source can miss edits. Use a fresh scan to reconcile.

The private local snapshot reuses the discovery index schema in a separate file. Existing stores lack equivalent access verification and stay untouched. Collection bypasses operational caches. A versioned settings fingerprint and a complete scan begun within 24 hours gate retrieval per source. Exact references bind instance, type, record, source representation, metadata and link. The latest representation replaces its predecessor. Jira change events remain distinct historical records. Ordered document blocks, issue fields and register indicators stay separate from the original response and ranked passages. Search ranking makes no authority judgement.

`core.answers.ask` follows [ADR 0003](decisions/0003-hybrid-knowledge.md). With `knowledge.allow_embeddings: true`, it prefers hybrid retrieval using the configured private loopback embedding endpoint. Classifier defaults alone confer no permission. `--hybrid` authorizes one request and `--lexical` bypasses models. Failed or incomplete semantic ranking falls back to lexical retrieval. The existing explicit `--assist` option can suggest alternate terms from the question alone. No model generates conclusions.

Hybrid ranking boosts overlapping lexical candidates and uses semantic leads on a miss. Both paths follow bounded terminology, dependency and decision links and recheck exact references within scope. SQLite retains passage vectors by reference, word offset and a digest of model settings, dimension and input. Replacement and purge cascade to vectors. Similarity establishes neither authority nor sufficiency. Text and JSON report the mode, fallback and evidence gaps.

Only organizational records enter this store or pass the retrieval visibility filter. Never copy private notes into it. Shared reporting requires separate distribution authorization and retention controls. Any future document converter must retain source identity, revision and structural locators independently of search text.

## Personal workflows

`commands.awareness` connects current register catalogues, scoped inbox reads, Jira due dates and explicit issue links to the personal commands. Today reads knowledge coverage only. Brief passes an optional topic and scope to `core.answers.ask` with the original workstream settings. It renders private evidence, selected notes and personal delivery context separately from the audience file. No private preparation enters shared reporting, debrief prompts or publishing. Daily screen and JSON output flush before atomic replacement of the numbered action file. Dependency checks use both Jira status categories, including available linked issue fields.

Each meeting checkpoint includes its effective product and workstream selection. Changed selections and explicit windows leave it untouched. Confluence collection limits are detected before filtering and prevent advancement. Bounded document presentation discloses omissions separately. The optional inbox `follow_up` boolean defaults to false. Existing storage, permissions and filing recovery apply.

## Leadership reporting

`commands.report` keeps product grouping, operational summaries, register catalogues and audience checkpoints. It reuses the explicit Jira link checks from `commands.awareness` with Epic-level endpoint descriptions. Leadership and partner page and register filtering runs before report summarization. Non-PM JSON uses the final audience sections and displayed table cells to avoid exporting hidden raw records. Local comparison files are private operational data. Report Jira queries use the existing pagination completeness result, including the final page indicator. They reuse only complete report searches in the fetch cache. Older list-only entries cannot establish completeness. A partial page sequence leaves the prior checkpoint intact. Audience filtering follows collection checks so excluded items cannot hide a cap.

[Reviewed context](EVERYDAY.md#add-a-reviewed-decision) runs after model work. `core.report_evidence` uses M3 exact Confluence references, an explicit distribution confirmation and the sole source label `leadership-visible`. It requires current scope, a complete scan under 24 hours old, unchanged source content and a fresh direct read. For each selected page and ancestor, the Confluence v1 [read restriction operation](https://developer.atlassian.com/cloud/confluence/rest/v1/api-group-content-restrictions/) must return explicit empty user and group results from the start, with no further page. These checks bypass the cache. The tool stores no principal lists from them. Leadership reporting reserves that label for reviewed excerpts and omits those pages from ordinary operational summaries. It also skips private, confidential, restricted and configured excluded labels. M4 supplies the opening block and deterministic decision checks. Table-only, truncated or unavailable selections fail together. Optional evidence never enters prompts or checkpoints. Existing publish preview and approval apply to the completed file.

## Approved direction

[ADR 0002](decisions/0002-evidence-first-knowledge.md) governs shared evidence. Reuse adapters, normalized facts and indexes where scope and freshness permit. Keep operational queries and business rules appropriate to their purpose. These responsibilities do not require separate layers, services or databases.

- Guide setup with questions and supported URLs. Verify the destination and access before saving a reviewed, redacted change. Basic Jira setup and whole-project assessment must work without products, workstreams or a model. Preserve existing scopes, custom fields, flags and saved data.
- Preserve valid notes and checkpoints on failure. Render and finish all required local outputs before advancing comparison state. Preserve explicit-window behaviour and audience isolation. Report external publishing separately.
- Distinguish outstanding matters from period changes. Show unresolved risks and decisions regardless of edit date, including limits on what was checked.
- Apply [accessibility](ACCESSIBILITY.md) and [knowledge integrity and information governance](KNOWLEDGE-INTEGRITY.md) to all workflows. Keep model assistance bounded and optional for basic operations.

## Known limitations

Guided setup validates Jira Cloud access before saving. Legacy setup can save before checking access. Inbox listing uses stored notes unless `--suggest` is requested. [Inbox recovery](EVERYDAY.md#inbox-recovery) protects against failed writes but cannot coordinate concurrent writers across synchronized folders. Report and changes checkpoints follow required local outputs. Brief also waits for terminal rendering and private preparation. Publishing happens separately. Current risk and decision status uses up to 200 accessible entries per register across dates. Period details remain windowed and bounded. A page catalogue cannot establish every current status. Native Confluence database rows differ from child pages.

Operational and offline collection overlap. Indexed documents can be replaced on refresh. Search hits alone do not establish revision history, authority or supersession. Experimental Confluence previews can lose section boundaries and older records can mix labels into body text. Preserve original structure and validate coverage before relying on reuse.

## Experimental and deferred work

Semantic configuration discovery, including profile inference, embedding classification and inferred graphs, is frozen. Preserve assets and benchmarks. Neither extension nor deletion is approved. The [previous graph decision](decisions/0001-pm-knowledge-graph-foundation.md) is historical. The [roadmap](../ROADMAP.md) sets review gates for further work.
