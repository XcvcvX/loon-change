# Phase 11 · Batch 97 · Jingdong consumer-route compactor initialization

## Finding

The Jingdong response runtime already selected one of eight supported endpoint families before parsing and had previously moved its order-only and person-info helpers into their consuming branches. The shared multi-mode `compactJdInPlace` function, however, remained an IIFE-scope function declaration. It was therefore created for every supported non-empty response, including `start`, `getTabHomeInfo`, and `personinfoBusiness`, none of which calls it.

## Change

Convert the shared compactor to a function expression and initialize it only for the five route families that call it: `welcomeHome`, `readCustomSurfaceList`, `deliverLayer`, `orderTrackBusiness`, and `myOrderInfo`. The original specialized loops, item retention rules, route dispatch, nested service-list helper, person-info helpers, mutation tracking, and lazy serialization remain unchanged.

The JD generator now migrates the previous eager declaration and validates the route-scoped layout idempotently. An unmarked partial migration or route-condition drift fails closed.

## Verification

- Runtime counter confirms zero compactor initializations on `start`, `getTabHomeInfo`, and `personinfoBusiness`.
- Runtime counter confirms exactly one initialization on each of the five consuming route families.
- Existing tests continue to check order service-list cleanup, person-info floor cleanup, route classification, parse/stringify counts, and array-length reads.
- Optimization invariants require the guarded function-expression layout and forbid the old eager declaration.

## Expected effect and scope

Three of eight supported endpoint families avoid initializing the shared multi-mode compactor. This is a request-path initialization reduction validated by runtime counters; it is not a device-side CPU, memory, thermal, battery, or latency benchmark.
