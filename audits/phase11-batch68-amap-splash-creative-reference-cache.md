# Phase 11 batch 68 — Amap splash creative nested-reference cache

## Scope

- Runtime: `scripts/amap/amap.js`
- Generator: `tools/optimize_amap.py`
- Regression tests: `tests/test_amap_rstore_performance.py`

## Finding and change

The splash-screen response handler accessed the same first creative object twice per ad item, once for `start_time` and again for `end_time`. It also traversed `item.set.setting` inline. Cache the splash ad collection, setting object, and first creative object in local references, then apply the same three mutation helpers to those references.

The handler keeps its route, iteration order, original field values, timestamp constants, mutation tracking, and lazy serialization. The optimizer recreates the transformation after upstream refresh, validates its exact branch structure, and remains idempotent/fail-closed.

## Validation boundary

Regression coverage checks the cached references, absence of repeated `item.creative[0]` access, optimizer repair/idempotence, and the existing splash response output. This is a source-level property-access reduction on the splash route, not a device-level CPU, battery, thermal, or latency benchmark.
