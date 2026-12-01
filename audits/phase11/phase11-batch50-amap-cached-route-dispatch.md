# Phase 11 batch 50 — Amap cached route dispatch

## Scope

- Runtime: `scripts/amap/amap.js`
- Generator: `tools/optimize_amap.py`
- Regression tests: `tests/test_amap_rstore_performance.py`

## Change

The Amap R-Store handler classified supported URLs in its pre-parse guard, then repeated the same substring checks in the response dispatch chain. The optimization computes route predicates once and reuses the booleans in both the supported-route guard and response branches.

The generator rebuilds the route cache deterministically after restoring the canonical guard, so upstream refreshes remain reproducible and the transformation remains idempotent. Distinct predicates remain distinct, including the intentionally different `/updatable/1` pre-parse guard and `/updatable/` dispatch condition.

## Validation

- Regression test checks that route substring scans are confined to the route-cache declarations.
- Generator idempotence and existing Amap response mutation tests remain enabled.
- CI validates generated output, syntax, and runtime regression behavior.

This reduces repeated URL substring scans; it is not a device-level CPU, battery, thermal, or latency benchmark.
