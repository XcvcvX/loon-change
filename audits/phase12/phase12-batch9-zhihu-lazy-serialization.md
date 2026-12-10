# Phase 12 · Batch 9 — Zhihu all-route lazy response serialization

- Date: 2026-12-10
- Baseline main commit: `f4630f12144f2e05009a83982503a0b84abef5fc`
- Script: `scripts/zhihu/zhihu.js`
- Optimizer: `tools/optimize_zhihu.py`
- Trigger inventory: 8 Response Script references to the same local Zhihu handler.
- Body stage: all 8 remain `requires-body=true`; no Body-stage narrowing is claimed.

## Evidence

Zhihu already had a supported-route guard before parsing, cached each of its 18 route checks, and used stable in-place array compaction. However, every supported route still reached an unconditional final `JSON.stringify(obj)`, including cases where no target entries were removed and all fixed fields already held their desired values.

Mutation candidates included related-query clearing; cloud and app-cloud configuration fields; v4 / VIP / question metadata deletions; in-place feed compaction; and recommendation-card video IDs and offsets.

## Change

A single response-level dirty flag now tracks JSON-visible mutations. Array compaction marks dirty only when its length is shortened. Static scalar fields, activity-tab values, recommendation video IDs, and offsets are assigned only when their values differ. Deletions mark dirty only when the existing response contains the target property. The original `delete obj` expression in the floating-layer branch is left untouched; it does not change the parsed object, so that branch now correctly avoids a redundant body replacement.

Only dirty responses call the root `JSON.stringify` and replace the response body. Clean responses call `$done({})`, allowing Loon to retain the original body. All route matchers, cleanup targets, output values, eight triggers, and Body requirements remain unchanged.

## Regression coverage

Node VM coverage checks all 18 supported route families in already-clean conditions: each still performs one JSON parse, zero root serializations, and no body replacement. Representative dirty cases cover related queries, cloud configuration, v4 article metadata, app-cloud flags, feed compaction, and recommendation offsets; each serializes exactly once. Existing tests continue to cover video-ID repair, ad-card filtering, stable compaction writes, unsupported-route early exit, and optimizer idempotence / fail-closed migration.

## Cost boundary

This batch removes redundant full-response serialization and body replacement from already-clean supported-route responses. It does not reduce the eight Body-enabled triggers, response-body waiting, JSON parsing, or the number of route checks. No iPhone/Loon device benchmark was available, so no measured CPU, memory, battery, or temperature improvement is claimed.
