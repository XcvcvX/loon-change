# Phase 11 · Batch 91 · Didi route-scoped compaction helper

## Scope

- Runtime: `scripts/didi/didi.js`
- Generator: `tools/optimize_didi.py`
- Regression coverage: `tests/test_didi_performance.py`

## Finding

The Didi in-place array compactor is used only by four supported response routes, but its function declaration sat at the top level before both the empty-body guard and the supported-route gate. Empty bodies and unrelated URLs could therefore pay the helper's script-setup cost despite immediately returning without processing a response.

## Change

- Move `compactDidiByField` into the non-empty, supported-route `else` branch, after the route gate and before JSON parsing.
- Keep all seven fixed-key compaction loops, route predicates, nested array handling, filtering conditions, and lazy serialization unchanged.
- Extend the generator with an idempotent migration that validates the unique helper definition and exact placement; fail closed when its anchors or inventory change.
- Add regression tests for legacy-layout migration, scope ordering, and structural drift. Existing runtime tests continue to verify that empty bodies and unrelated URLs skip JSON parsing and serialization, while supported routes preserve their output.

## Expected effect

Empty-body and unrelated-route invocations no longer instantiate the compaction helper when an early-return branch is taken. Supported non-empty Didi routes still instantiate it once and retain existing cleanup behavior.

This is a cold-path setup/allocation reduction. It is not a measured iPhone CPU, memory, battery, temperature, or latency benchmark.
