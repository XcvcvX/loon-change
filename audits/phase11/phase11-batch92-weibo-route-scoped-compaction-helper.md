# Phase 11 · Batch 92 · Weibo route-scoped compaction helper

## Scope

- Runtime: `scripts/weibo/weibo-rstore.js`
- Generator: `tools/optimize_weibo_rstore.py`
- Regression coverage: `tests/test_weibo_rstore_performance.py`

## Finding

The seven-mode `compactWeiboInPlace` helper was declared before response-body and supported-route gates. It is not used by the SDK splash-ad response path, which has a dedicated parser and cleanup branch, yet the helper was part of script setup for that path and for empty or unsupported invocations.

## Change

- Move the existing helper into the ordinary JSON-response branch, after the SDK splash-ad branch and before its JSON parse.
- Preserve all seven modes, mode predicates, in-place compaction, known-length support, route matching, and response serialization.
- Extend the optimizer with an idempotent, fail-closed migration from the previous top-level helper placement.
- Add static migration/placement tests and a Node runtime test that instruments the helper's block entry on unmatched, SDK, and ordinary supported routes.
- Add the new placement marker to the runtime invariants.

## Expected effect

Empty/unmatched requests that exit at the pre-parse gate no longer enter the helper's initialization scope. SDK splash-ad responses also bypass it. The helper remains initialized once for the generic JSON-response branch where the existing compaction call sites live.

This is a script-setup/cold-path reduction. It is not a measured iPhone CPU, memory, battery, temperature, or latency benchmark.
