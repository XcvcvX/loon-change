# Phase 11 · Batch 87 · BaiduMap early signature gate before embedded dependencies

## Scope

Optimize the response runtime in `scripts/baidumap/baidu-map-protobuf.js` without changing the target ad signatures, protobuf schema, payload mutation rules, or response reconstruction.

## Finding

The runtime already performed a raw-byte signature scan before creating the Protobuf root, but the embedded Protobuf and MD5 module initializers were evaluated earlier in the script on every invocation. Non-target and empty responses therefore paid the module initialization cost despite returning the original response unchanged.

## Change

- Move the existing `hasBaiduTargetAds` byte scanner ahead of the embedded dependency blocks.
- Read the platform-specific response bytes and run the same full-body signature preflight before evaluating the embedded Protobuf and MD5 modules.
- Return `$done({})` immediately for an absent response body or a body without either existing target signature.
- Preserve the existing fail-open behavior for invalid scan ranges: the scanner still returns `true` for an invalid range, allowing the established parsing and validation path to decide safely.
- Keep Protobuf root construction after the preflight, and keep all existing segment validation, per-segment mutation, MD5 calculation, and reconstruction unchanged.
- Update the generator, invariants, and audit index so upstream synchronization reproduces and verifies the runtime optimization.

## Validation

- Node runtime sentinel test verifies empty and ordinary non-target responses exit before the embedded dependency initializer is reached; a matching `_banner` signature still enters that path.
- Existing deterministic and randomized scanner equivalence tests remain in place.
- Optimizer tests cover migration from the prior layout, idempotence, and fail-closed behavior when the dependency-gate structure drifts.
- Repository CI and the upstream synchronization workflow are the merge gates.

## Expected effect

For empty and non-target responses, avoid runtime evaluation/initialization of the embedded Protobuf and MD5 dependencies. This is a code-path reduction, not a measured device CPU, temperature, or battery-life benchmark.
