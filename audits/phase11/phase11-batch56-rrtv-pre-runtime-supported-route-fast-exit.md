# Phase 11 batch 56 — RRTV pre-runtime supported-route fast exit

## Finding

The RRTV handler already avoided JSON parsing for unmatched URLs, but it still created the lightweight runtime adapter and entered an immediately-invoked route-dispatch closure before discovering that none of its eight routes matched. The script is attached to multiple broad response triggers, so unrelated responses could pay this per-invocation setup cost.

## Change

- Add an exact eight-route allowlist immediately after the empty-response guard.
- Return an empty response override for unmatched URLs before constructing the runtime adapter or entering the route-dispatch closure.
- Reuse the request URL snapshot for the existing substring dispatch; retain the existing route constants and branch order.
- Keep all eight supported routes, response mutations, playback string rewrites, and fail-open handling unchanged.
- Extend the upstream optimizer and invariant manifest so regeneration is idempotent and fails closed if the route inventory or insertion point drifts.

## Validation

The existing RRTV runtime suite verifies unmatched URLs return an empty response override with zero JSON parses and zero serializations. Static optimizer tests verify all eight allowlist paths and that the guard precedes runtime construction. Full repository CI is required before merge.

This is a source-level reduction in per-invocation setup for unrelated responses. It does not claim measured iPhone CPU, battery, latency, or thermal improvements.
