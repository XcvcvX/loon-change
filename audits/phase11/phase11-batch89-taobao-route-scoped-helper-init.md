# Phase 11 · Batch 89 · Taobao route-scoped helper initialization

## Scope

Reduce per-invocation helper initialization in the local Taobao response script without changing response parsing, field mutations, branch priority, or serialization behavior.

## Finding

The Taobao runtime already exits unsupported URLs before parsing JSON, caches route classifications, parses each supported response once, and serializes only when a field changes. However, both `clearArray` and `normalizeSplashItem` helper functions were declared before the route guard. Their function objects were therefore initialized even when the request was unrelated to the functions' respective consumers.

## Change

- Move the array cleanup helper behind the supported-route guard and make its function expression conditional on CloudVideo or Poplayer being the selected branch.
- Create the Splash item normalizer inside the Splash branch, immediately before its first consumer.
- Retain the original branch priority: CloudVideo first, then Splash, then Poplayer. The `!isSplash` condition prevents a Poplayer+Splash URL from allocating an array helper when the Splash branch wins.
- Preserve helper bodies, property read/write conditions, array replacement behavior, and the existing `modified`-based response serialization.
- Update the Taobao generator, optimization invariants, and regression tests. The generator validates scope, marker uniqueness, idempotence, and fails closed on structure drift.

## Validation

- Unit tests assert the array helper is initialized after JSON parsing and the Splash normalizer is scoped inside the Splash branch.
- A Node runtime integration test verifies overlapping route signatures still select the original CloudVideo-first branch.
- Existing CloudVideo, Splash, Poplayer, property-read, array-length, pass-through, and lazy-serialization tests remain in place.
- PR checks and the upstream sync workflow are required before merge.

## Expected effect

Avoid creating the unused route helper for each supported response: CloudVideo/Poplayer create only the array cleanup helper; Splash creates only the Splash normalizer; unsupported URLs return before either helper is initialized. This is a reduction in per-invocation function initialization, not a device-level CPU, thermal, or battery benchmark.
