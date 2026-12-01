# Phase 11 batch 32 — Soul coreCards nested cleanup in one pass

## Scope
- Runtime: `scripts/soul/soul.js`
- Reproducible generator: `tools/optimize_soul.py`
- Regression coverage: `tests/test_soul_performance.py`
- Guard manifest: `optimization_invariants.json`

## Finding
On `/v6/planet/config`, the root `data.coreCards` array was traversed once to remove blocked game cards, a second time to compact each retained card's `secondCards`, and a third time to normalize root-card `style === 2` to `1`. The separate style pass also ran on other response routes and is still needed there.

## Change
- Extend the existing in-place game-card compactor with opt-in root-core-card work.
- While scanning root core cards, normalize retained card style and compact that card's `secondCards` before writing the retained item.
- Remove the dedicated nested-card pass from the `/v6/planet/config` path.
- Keep the fallback style pass for other Soul routes, guarded so the planet-config path does not repeat it.
- Preserve removal-title predicates, stable order, nested second-card handling, change tracking, and lazy JSON serialization.
- Upgrade the generator to emit v3 and migrate the checked-in v2 snapshot; add structural and runtime regression assertions.

## Validation boundary
Tests verify that all three cleanup operations still apply and that the other-route style handler remains active. The optimization removes two additional root-array traversals on the planet-config route, but this is not an iPhone CPU, battery, thermal, or latency benchmark.
