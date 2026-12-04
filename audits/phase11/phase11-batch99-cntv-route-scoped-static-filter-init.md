# Phase 11 · Batch 99 · CNTV route-scoped static filter initialization

## Scope

- Runtime script: `scripts/cntv/cntv.js`
- Reproducible generator: `tools/optimize_cntv.py`
- Regression tests: `tests/test_cntv_performance.py`

## Finding

The CNTV/iQIYI/MangoTV/Youku response script is shared by 26 configured response triggers. Before this change, all 18 static membership arrays were declared at script scope, before the empty-body and supported-route guards. Each invocation therefore constructed arrays used only by other routes.

## Change

- Move all 18 unchanged array literals into their corresponding 13 route branches.
- Keep each array at route scope, outside per-item callbacks and loops, so it is allocated at most once for a selected route rather than once per item.
- Keep the existing filter identifiers, values, `.includes()` predicates, route ordering, JSON handling, and mutation behavior unchanged.
- Extend `optimize_cntv.py` with an idempotent, fail-closed relocation step. It checks the declaration inventory and route boundaries instead of silently relocating arrays when upstream structure drifts.
- Add a regression test that verifies no filter array is declared before the supported-route guard and that every declaration remains within its owning branch.

## Expected allocation effect

- Empty response body: 18 array allocations reduced to 0.
- Non-empty but unsupported route: 18 array allocations reduced to 0.
- Supported route: only that route's filter arrays are created; the largest group contains 3 arrays, instead of constructing all 18.

These are source-level allocation counts, not measured wall-clock, battery, or temperature improvements on a physical iPhone. Device-side benchmarking remains separate.
