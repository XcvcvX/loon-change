# Phase 11 · Batch 104 · RRTV route-local response helpers

## Scope

- Runtime: `scripts/rrtv/rrtv.js`
- Generator: `tools/optimize_rrtv.py`
- Regression coverage: `tests/test_rrtv_performance.py`

## Finding

The RRTV handler has nine response trigger entries. Its homepage section compactor is consumed only by the channel-index route, while the playback regex and text-rewrite helper are consumed only by drama-detail and watch-v4 routes. All three were previously initialized for every supported RRTV response.

## Change

- Keep the lightweight runtime adapter and the existing pre-runtime route guard unchanged.
- Create the homepage compaction function only when the channel-index route matches.
- Create the playback regex and rewrite function only for drama-detail or watch-v4 routes.
- Preserve helper bodies, route dispatch, response mutations, no-op behavior, and serialization behavior.
- Extend the generator's idempotent structure checks, invariants, and Node instrumentation tests to verify the correct route-to-helper initialization mapping.

## Expected effect

Supported RRTV routes that do not filter the homepage or rewrite playback flags no longer create these unused helper functions or the playback regex. Unmatched routes continue to exit before runtime setup. This is a source-structure/cold-path optimization; it is not a physical-device CPU, memory, battery, temperature, or latency benchmark.
