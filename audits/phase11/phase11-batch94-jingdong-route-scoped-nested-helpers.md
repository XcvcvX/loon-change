# Phase 11 · Batch 94 · Jingdong route-scoped nested helpers

## Scope

- Runtime: `scripts/jingdong/jd.js`
- Generator: `tools/optimize_jd.py`
- Regression coverage: `tests/test_jd_lazy_serialization.py`

## Finding

The local Jingdong response runtime already classified eight endpoint families once, parsed supported responses once, and skipped serialization for unchanged data. A further scope audit found three helper functions whose only consumers were narrower than the supported-request gate:

- `compactJdServiceList` is called only from the `myOrderInfo` array compaction mode, but was declared for every supported route.
- `cleanFloorData` and `processFloors` are used only by the `personinfoBusiness` branch, but were function declarations at IIFE scope after the response completion call. Function declarations are hoisted and their bindings are created for every invocation, including unrelated Jingdong routes.

## Change

- Move the service-list helper into the `mode === "order"` branch and use a local function expression.
- Move the two profile-floor helpers into the `personinfoBusiness` branch, before their first use.
- Keep their loop bodies, floor ID filtering, mutation checks, lazy `floor.data` reads, nested array cleanup, and serialization behavior unchanged.
- Extend the JD generator with an idempotent, fail-closed migration and add runtime instrumentation that counts helper initialization markers on seven route families.
- Add optimization invariants against top-level eager helper declarations.

## Validation target

- Routes other than `myOrderInfo` initialize zero order-only service-list helpers.
- Routes other than `personinfoBusiness` initialize zero profile-floor helpers.
- The two consuming routes initialize their respective helpers exactly once.
- Existing nested service-list cleanup, profile floor filtering, array-length read, lazy serialization, and plugin-trigger tests remain in place.

## Expected effect

Seven of the eight supported request route families avoid initializing the order-only helper; seven of the eight avoid initializing the two person-info helpers. Function expressions are now evaluated only after the corresponding route/mode has been selected. This is a code-level initialization reduction, not a device-level CPU, memory, thermal, battery, or latency benchmark.
