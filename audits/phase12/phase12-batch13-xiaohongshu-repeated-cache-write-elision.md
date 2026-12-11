# Phase 12 · Batch 13 — Xiaohongshu repeated live-photo cache write elision

## Baseline

- Main baseline: `0f51b41cd0fd632a80b6eda8b4a6d44b3cbbf160`.
- Runtime: `scripts/xiaohongshu/xiaohongshu-rstore.js`, comment-list response route.
- The comment handler collects live-photo references from the current page, merges them into the per-note persistent cache, and then unconditionally serializes and writes the cache whenever at least one live-photo reference is present.
- Repeated comment pages can return the same live-photo IDs already stored for the same note. In that case the dedupe helper leaves the logical cache unchanged, but the previous path still allocates a JSON string and performs a persistent-store write.

## Change

- Change the merge helper to report whether it actually modified the cached list: it detects removal of legacy duplicate IDs and newly appended IDs.
- Persist the merged cache only when it is newly created, replaced because the note ID changed, or the helper reports a real change.
- Preserve cache normalization: legacy duplicate entries are still compacted and persisted; new live-photo entries are still appended; note switching still replaces the prior cache.
- Apply the change in `tools/optimize_xiaohongshu_rstore.py` so the pinned upstream integration regenerates the optimized runtime consistently.
- No response matcher, trigger count, Body phase, route coverage, Rewrite, Rule, or MITM entry changes.

## Validation

- Optimizer tests verify idempotence and fail-closed behavior when the helper or persistence guard drifts.
- Node VM tests cover three cases: repeated page with no cache change (zero stringify and zero store writes), a new video (one stringify/write), and legacy duplicate-cache normalization (one stringify/write).
- These tests are part of the existing `pr-unit` and `sync-unit` suites.

## Cost boundary

The no-op repeat-page case removes one cache JSON serialization and one persistent-store write per matching response where all returned video IDs are already present and the stored list has no duplicates. It does not avoid parsing the current response, the embedded video metadata, or the existing cache; those remain necessary for this merge algorithm. Structural operation-count evidence is not a device-side CPU, energy, memory, latency, or temperature measurement.
