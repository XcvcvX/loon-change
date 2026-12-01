# Phase 11 Batch 53 — Ximalaya callback-free specialized response compaction

## Scope

- Runtime: `scripts/xmly/xmly.js`
- Generator: `tools/optimize_xmly.py`
- Regression coverage: `tests/test_xmly_performance.py`
- Invariant manifest: `optimization_invariants.json`

## Change

The Ximalaya response handler previously initialized two lookup `Set` instances before route classification, so even unsupported requests paid the allocation cost. Supported routes also passed per-item arrow callbacks into a generic array compactor.

The runtime now uses one mode-dispatched indexed compactor with four explicit modes: category allowlist, open/non-ad image filtering, mixed-feed ad filtering, and home entrance allowlist. The two fixed allowlists are expressed as scalar comparisons; no lookup Sets or per-item predicate callbacks are created. All array compaction remains in place and stable.

## Behavior preserved

- The same five supported route patterns and dispatch order.
- The same category types and exclusion of category ID 1005.
- The same `realLink` substring and `isAd` checks.
- The same feed ad conditions and home entrance IDs 210, 213, and 215.
- The discovery-feed header deletion behavior.
- One JSON parse for supported routes, no parse for unsupported routes, and serialization only when modified.
- Existing fail-open error handling and exactly one `$done` call.

## Validation

Runtime tests cover each route's filtering semantics, ordering, clean-response pass-through, unsupported/empty/invalid responses, and exact parse/stringify counts. The test harness makes global `Set` construction fail and forbids `Array.filter`/`Array.map`, ensuring the new path does not regress to those costs. Generator idempotence and the invariant manifest guard the specialized helper and forbid the legacy callback helper and lookup Sets.

This is a source-level reduction in per-invocation allocations and per-item callback dispatch. No physical iPhone CPU, battery, or thermal measurement is claimed.
