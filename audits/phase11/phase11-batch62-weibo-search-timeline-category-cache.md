# Phase 11 batch 62 — Weibo search timeline category single-read cache

## Scope

- Runtime: `scripts/weibo/weibo-rstore.js`, limited to the `/2/search/container_timeline` branch
- Generator: `tools/optimize_weibo_rstore.py`
- Regression coverage: `tests/test_weibo_rstore_performance.py`

## Finding

The search-result timeline dispatch checks the same item's `category` in a four-branch chain (feed, card, cell, group). A card/cell/group item can therefore invoke the same property getter multiple times before its branch is selected. The path already caches item data and nested array references; this batch closes the remaining repeated category-dispatch read without changing branch logic.

## Change

- Read `item?.category` once into `itemCategory` per top-level search timeline item.
- Reuse the cached scalar for all four branch conditions.
- Keep data access lazy in feed/card branches and preserve existing card-type filtering, group compaction, stable ordering, and response serialization behavior.
- Add an idempotent, fail-closed generator transform and pin the generated marker/structure in runtime invariants.
- Extend the existing Node Proxy test to count category getters for feed, card, group, and cell items; each must be read exactly once.

## Validation boundary

The regression test measures property-access counts and verifies the existing search timeline output fixture. Full CI is required before merge. This is a source-level reduction in repeated property access, not a device-side CPU, battery, memory, latency, or thermal benchmark.
