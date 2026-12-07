# Phase 11 · Batch 107 · Bilibili single-pass route dispatch

## Scope

- Runtime: `scripts/bilibili/bilibili-json.js`
- Generator: `tools/optimize_bilibili.py`
- Regression coverage: `tests/test_bilibili_json_performance.py`
- Invariant coverage: `optimization_invariants.json`

## Finding

The shared Bilibili JSON response handler classified ten supported URL families before parsing so unsupported responses could exit early. After parsing, the main response chain checked the same URL fragments again to select the corresponding cleanup branch. A supported route at position N in the ordered list therefore performed the same first N substring checks twice.

## Change

- Preserve the original ten URL fragments and their order.
- Replace the boolean pre-parse guard with a numeric route classifier that exits on route ID zero or an empty response body.
- Replace the second URL-matching chain with a `switch (route)` dispatch.
- Keep each route's response mutation body in its own scoped case, preserving branch precedence and existing output behavior.
- Add runtime instrumentation to count calls to `String.prototype.includes` on the request URL and test each supported route, along with unsupported-route early exit.
- Update the optimizer to generate, validate, and idempotently retain the cached dispatch; extend the PGC and story-feed optimizer checks to the new case boundaries.

## Expected effect

The runtime source contains ten request-URL matchers instead of twenty. A supported route now performs N request-URL substring checks once rather than repeating the same N checks in both the pre-parse guard and post-parse dispatch; this is a 50% reduction in those URL scans for each of the ten supported route positions. Unsupported requests still evaluate the ten route patterns once and continue to skip JSON parsing. This is a source/runtime-operation count verified by regression tests, not a physical-device CPU, battery, or temperature benchmark.
