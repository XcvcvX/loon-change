# Phase 11 · Batch 90 · Amap route-local static filter arrays

## Scope

Reduce per-response allocation in the local Amap script while preserving every static cleanup field and the existing 28-route dispatch behavior.

## Finding

Seven static filter arrays were declared at the top of the script, before the empty-body check and supported-route guard. Each array was consumed by exactly one route branch, but every script invocation initialized all seven arrays, including invocations whose selected branch did not use any of them. The largest list contained more than one hundred entries. The same audit found that the supported-route gate stopped at routes 01–26 even though route-dispatch branches 27 and 28 already existed, making those two existing branches unreachable.

## Change

- Move each list to the unique route branch that consumes it:
  - isAmapRoute22 — route 22 taxi data
  - isAmapRoute03 — hotel user filter card
  - isAmapRoute07 — navigation route plan
  - isAmapRoute23 — promotion resource
  - isAmapRoute28 — layer configuration
  - isAmapRoute09 — POI detail modules
  - isAmapRoute15 — operation-location modules
- Keep each array's exact literal contents and preserve the existing deleteIfPresent / setIfDifferent loops.
- Update the Amap generator so upstream rebuilds continue to produce route-local declarations; migration is idempotent and fails closed if the route/array inventory changes.
- Update optimization invariants and add runtime instrumentation tests that count route-local array initializations while checking the seven original cleanup behaviors.

## Validation

- Verify the final runtime contains seven route-local list declarations and no top-level AMAP_STATIC_ITEMS_* declarations.
- Run all existing Amap response compaction, R-Store, source consolidation, dependency, and syntax tests.
- Runtime fixtures cover every list-consuming route and confirm exactly one list is initialized on that route; an Amap route that does not use these lists and an unsupported URL both initialize zero.

## Expected effect

On the seven list-consuming routes, six of the seven static array objects are no longer initialized. On all other supported routes and unsupported requests, all seven are avoided. The change keeps the same seven list payloads and route actions; it reduces temporary array-object allocation, but is not a device-level CPU, memory, thermal, or battery benchmark.
