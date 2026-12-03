# Phase 11 · Batch 96 · Amap supported-route lazy helper initialization

## Finding

The Amap R-Store response script already skipped JSON parsing for empty bodies and unsupported URLs, but its mutation helpers, shared dynamic-ad regular expression, and multi-mode in-place compactor were declared before those early exits. The script therefore initialized this helper bundle even when it immediately passed the response through.

## Change

Moved the helper bundle as a single guarded block to the selected-response branch, after both the empty-body check and the supported-route check, and before JSON parsing. The route predicates, cleanup operations, response mutation tracking, and lazy serialization behavior remain unchanged.

The optimization is deliberately request-scoped: supported non-empty Amap routes still initialize the helpers they need once; empty responses and URLs outside the supported route inventory initialize none of them.

## Verification

- Runtime initialization counter: empty body = 0; unmatched URL with a non-empty body = 0; supported non-empty route = 1.
- The same runtime cases verify that early exits do not parse or serialize JSON, and that a supported no-op response still avoids serialization.
- Optimizer is idempotent and migrates the previous pre-gate helper layout to the guarded layout.
- Marker or helper-inventory drift fails closed.
- Amap performance tests and the repository-wide test / optimization-invariant checks run in CI.

## Expected effect and scope

Avoids creating three mutation helper functions, the shared regular expression, and the in-place compactor on Amap script invocations that exit before response processing. This is a source-level reduction in unnecessary initialization only; no device-side CPU, battery, thermal, or latency benchmark is claimed.
