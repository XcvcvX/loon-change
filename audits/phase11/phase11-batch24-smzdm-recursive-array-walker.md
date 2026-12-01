# Phase 11 batch 24 — SMZDM recursive array walker without per-item callback dispatch

## Scope
- Runtime: `scripts/smzdm/smzdm.js`
- Reproducible optimizer: `tools/optimize_smzdm.py`
- Regression coverage: `tests/test_smzdm_performance.py`

## Finding
The SMZDM homepage recursive cell-type filter used the shared `compactInPlace` helper with an arrow callback for every array element. Each element therefore incurred an extra callback dispatch and Boolean coercion, even though the recursive walker already owns the array traversal and knows the keep/drop condition.

## Change
- Inline the stable read/write compaction loop inside the recursive array branch.
- Snapshot each array's initial length once and avoid the callback helper for this recursive hot path.
- Preserve the original truthiness filter semantics, including removal of falsy array entries, and preserve recursive cell-type removal.
- Mark the response as changed only when an entry is removed; clean payloads still skip JSON serialization.
- Extend runtime fixtures with falsy primitive entries and keep optimizer idempotence validation.

## Validation boundary
Tests cover nested arrays, all three blocked cell types, falsy primitive filtering, stable retained-item order, changed/no-op serialization, and optimizer idempotence. This is a structural reduction in per-element callback work, not a measured iPhone CPU, battery, thermal, or latency benchmark.
