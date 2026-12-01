# Phase 11 Batch 52 — Jingdong floor ID single-read cache

## Scope

- Runtime: `scripts/jingdong/jd.js`
- Generator: `tools/optimize_jd.py`
- Regression coverage: `tests/test_jd_lazy_serialization.py`
- Invariant manifest: `optimization_invariants.json`

## Change

The personal-center `processFloors` loop already reads each floor's `mId` into a local `id` for exclusion checks. Previously, `cleanFloorData(floor)` read `floor.mId` again for each of its three cleanup branches. It now receives the cached `id` as `cleanFloorData(floor, id)`, and all branch comparisons use that value.

## Expected effect

For each retained floor passed to `cleanFloorData`, this removes the helper's repeated `mId` property reads (up to three additional reads in the prior branch chain) while retaining the same branch order, excluded floor IDs, mutations, and stable in-place compaction. The change does not alter response parsing or serialization behavior.

## Validation

The generator's idempotent path requires the new helper signature and call site. The optimizer test verifies the generated helper no longer reads `floor.mId`; runtime behavior remains covered by the existing person-center cleanup regression case. Full CI is the merge gate.

This is a code-level reduction in property accesses, not a claim of measured device battery or temperature improvement.
