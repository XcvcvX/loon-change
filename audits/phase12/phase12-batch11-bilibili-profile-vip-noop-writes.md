# Phase 12 · Batch 11 — Bilibili profile VIP no-op scalar writes

- Date: 2026-12-10
- Baseline: `1d03830cbee0b13af5dfe33df7dad1338869e9e6`
- Runtime asset: `scripts/bilibili/bilibili-json.js`
- Optimizer: `tools/optimize_bilibili.py`
- Routes: `/account/mine?` (route 2) and `/account/myinfo` (route 4)
- Scope: scalar property write elision only; no trigger, Body, MITM, Rewrite, or route-scope changes.

## Finding

Both VIP normalization branches run when `obj.data.vip.status === 0`. The previous code unconditionally assigned all target scalars, even when `vip_type`, `type`, `due_date`, `nickname_color`, or `role` already held the target value. The `status` field is different: it must transition from 0 to 1 and therefore always requires one write.

## Change

A shared `setTrackedValue(target, key, value)` helper now compares each scalar before assignment and marks the response dirty only when a value changes. It covers the profile route's top-level `vip_type` plus nested `type`, `status`, `due_date`, `nickname_color`, and `role`, and the overlapping `type`, `status`, `due_date`, and `role` fields in `/account/myinfo`.

The profile `vip.label` object is deliberately still replaced exactly as before, so its object replacement semantics remain unchanged.

## Verification

- Node VM Proxy counters assert that already-correct scalar fields receive zero writes, while `status` receives exactly one write on both routes.
- A mixed-value profile fixture confirms each mismatched scalar receives exactly one write and normalized output retains the same target values.
- Both routes still perform one JSON parse and one JSON stringify because `status: 0 → 1` is an actual response mutation.
- Optimizer migration is idempotent and fails closed when guarded assignments drift.
- `optimization_invariants.json` requires the helper/guarded writes and forbids the former unconditional scalar assignments.
- Production trigger inventory and Body requirements remain unchanged.

## Performance boundary

This batch reduces redundant scalar property assignments where response values are already normalized. It does **not** remove JSON parsing, final response serialization, Body waiting, or any trigger. No iPhone/Loon device benchmark was run; no CPU, battery, or temperature percentage improvement is claimed.
