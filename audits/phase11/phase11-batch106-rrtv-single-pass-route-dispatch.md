# Phase 11 · Batch 106 · RRTV single-pass route dispatch

## Scope

- Runtime: `scripts/rrtv/rrtv.js`
- Generator: `tools/optimize_rrtv.py`
- Regression coverage: `tests/test_rrtv_performance.py`
- Runtime invariant: `optimization_invariants.json`

## Finding

RRTV had an early supported-route guard for eight URL paths, then repeated URL substring checks for route-specific homepage/playback helper initialization and again in the main response switch. The generated script contained 19 `requestUrl.includes` calls in total: eight in the guard, three in helper setup, and eight in response dispatch.

## Change

- Replace the supported-route boolean plus later URL checks with one ordered numeric route classifier. The order follows the original response-switch precedence: channel index, native bar config, channel my, ad list, drama detail, watch v4, user info, and level info.
- Reuse the cached route ID for the pre-runtime exit, homepage compactor initialization, playback helper initialization, and all eight response branches.
- Keep the helper bodies, JSON mutation logic, playback text replacements, empty-body exit, and no-op serialization behavior unchanged.
- Extend the upstream generator's structural validation, runtime invariants, and Node tests. The regression suite asserts that each route performs only the includes checks needed to reach its first matching route and that unmatched URLs use all eight checks before exiting.

## Expected effect

The current response script performs 19 URL substring checks across its three route-selection stages. The cached dispatcher performs at most 8, stopping at the first match, and later stages perform no further URL classification. The response-route coverage and branch precedence are retained.

These are source-level matcher-count reductions. The tests validate route selection and existing response behavior; this is not a physical-device CPU, memory, battery, temperature, or latency benchmark.
