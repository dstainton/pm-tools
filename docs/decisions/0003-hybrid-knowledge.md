# ADR 0003 · Retrieve evidence and reason deterministically

**Status** Accepted by the product owner for M4 product direction. Implementation review and merge are separate.

**Date** 2026-12-16

## Context

In the [M4 evaluation](https://github.com/dstainton/pm-tools/pull/123), hybrid retrieval found 92 of 94 required records across 63 varied synthetic questions. Lexical retrieval found 76. Both produced 39 correct outcomes. Finding a relevant record does not establish that it answers the question. In the desktop qualification, all 306 replies met the structural contract, yet both retrieval paths produced unsupported decisions in eight of nine archive conflicts. A follow-up pilot still chose between authorities without evidence of precedence. These configurations failed grounding. The results do not establish a general limit on local models.

## Decision

Prefer hybrid retrieval when a local embedding model is authorized and available. Retain lexical-only operation and automatic fallback. Apply [ADR 0002](0002-evidence-first-knowledge.md) to both paths and derived data. Use deterministic checks for scope, revision, authority, explicit relationships and calculations. Cite the evidence and identify unresolved questions.

## Alternatives and consequences

Semantic-only ranking missed explicit connections. No particular model or runtime is required. Keep the evaluation tools and earlier results. Defer further model-assisted interpretation, iterative gathering and generated synthesis until demonstrated user needs warrant reconsideration. Any future proposal must show practical gains and verify claim support beyond citation validity. Experimental configuration discovery remains frozen.
