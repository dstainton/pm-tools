# ADR 0002: Shared local evidence for product knowledge

**Status:** Accepted by product owner Drew Stainton under M0C D01. Supersedes [ADR 0001](0001-pm-knowledge-graph-foundation.md).

**Date:** 2026-12-14

## Context

People need traceable answers and a simple way to configure their work. Existing collectors and local search operate independently of experimental classification. Inference experiments confused component names with products and produced unsupported assertions. Requiring semantic discovery before setup or retrieval would make both depend on unproven results.

## Decision

Share a local-first, evidence-first foundation. Reuse collection, normalization, storage, indexing and retrieval. Prefer existing SQLite, full-text search, structured metadata and explicit relationships initially, subject to implementation validation.

Preserve original evidence and provenance within authorized retention limits. Represent source context, applicability, temporal information, authority, uncertainty, conflicts and supersession explicitly. Follow the [knowledge requirements](../KNOWLEDGE-INTEGRITY.md). Prefer deterministic processing and retrieval. Limit authorized local inference to relevant evidence and identify derived interpretations. Establish configuration through guided questions and validated source references.

## Alternatives

Comprehensive classification, embedding retrieval, a property graph, GraphRAG and dedicated graph infrastructure remain optional research approaches. Reconsider only for demonstrated product needs after comparison with the simpler baseline on representative tasks, including accuracy, missed evidence, operating burden and privacy.

## Consequences

Full-text matches alone cannot settle identity or authority. Preserve evaluation assets and measure these limitations. Experimental semantic discovery is frozen under D06. Extension or removal requires separate owner approval. This decision grants no implementation, migration, installation or data access permission.
