# Phase 11 · Batch 93 · Amap empty-object first-key comparison

## Scope

- Runtime: `scripts/amap/amap.js`
- Generator: `tools/optimize_amap.py`
- Regression coverage: `tests/test_amap_rstore_performance.py`

## Finding

Amap's mutation-aware `sameValue(current, next)` helper handles exact object comparisons by enumerating own keys from both objects. Four cleanup call sites replace response properties with an empty object: the walking-navigation end card, two nearby-promotion fields, and the coupon-info response data. When the existing response object is non-empty, the old comparison still walked every existing own key even though the first key already proved the empty replacement differed.

## Change

- Add an explicit `nextIsEmptyObject` hint to `sameValue` and `setIfDifferent`.
- Pass that hint at exactly the four reviewed empty-object replacement call sites.
- In the hinted path, return `false` on the first own enumerable key; return `true` when the current object has no own enumerable keys.
- Preserve the original generic object comparison for non-empty object literals and retain existing array equality logic.
- Add an idempotent, fail-closed generator migration, optimization invariants, and runtime instrumentation using a Proxy around a 250-key response object.

## Validation target

- A non-empty 250-key object should require no more than two own-property descriptor reads before replacement with `{}`.
- An already empty object should remain unchanged and skip JSON serialization.
- Existing Amap route output, mutation tracking, array compaction, and lazy serialization tests remain in force.

## Expected effect

For the four empty-object cleanup call sites, the comparison avoids a full property scan once it finds the first own key. The improvement is proportional to the number of keys avoided in those specific route responses. It is not a device-level CPU, memory, thermal, battery, or latency benchmark.
