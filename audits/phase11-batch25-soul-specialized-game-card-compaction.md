# Phase 11 batch 25 — Soul game-card specialized compaction

## Scope
- Runtime: `scripts/soul/soul.js`
- Reproducible upstream optimizer: `tools/optimize_soul.py`
- Regression coverage: `tests/test_soul_performance.py`

## Finding
The `/v6/planet/config` response handler filtered three potentially large arrays (game cards, core cards, and nested second cards) through a shared `compactInPlace(items, keep)` helper. Each element incurred an arrow-function callback and a linear `indexOf` lookup against the same fixed eight-title removal list.

## Change
- Replace callback-based filtering with one specialized indexed read/write compactor shared by the three game-card arrays.
- Replace the per-item eight-entry `indexOf` scan with direct scalar title comparisons.
- Preserve stable ordering, in-place array mutation, all eight blocked titles, nested second-card filtering, and the existing changed/no-op serialization behavior.
- Keep the separate core-card style normalization pass and all nine response triggers unchanged.
- Extend runtime tests to reject `Array.filter`, `Array.map`, and `Array.indexOf` during execution, while checking all eight titles across the three levels.

## Validation boundary
The regression harness verifies filtering semantics and that the hot path no longer uses per-element callback dispatch or linear array membership. This is a structural reduction in per-card work; it is not a measured iPhone CPU, battery, thermal, memory, or latency benchmark.
