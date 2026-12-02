# Phase 11 batch 86 — Jingdong lazy floor.data access

## Finding

The profile/order floor cleanup helper is invoked for every retained floor, but only three IDs have nested payload cleanup: \`basefloorinfo\`, \`orderIdFloor\`, and \`userinfo\`. The previous helper read \`floor.data\` before checking the ID, causing an unnecessary nested-property access for every ordinary floor.

## Change

- Move \`floor.data\` access inside the matching \`basefloorinfo\` and \`orderIdFloor\` branches.
- Read \`floor.data\` directly only in the \`userinfo\` branch.
- Leave the existing nested cleanup predicates, array clearing, comment-remind handling, floor filtering, and lazy serialization unchanged.
- Update the reproducible JD generator, runtime invariant, and regression tests.

## Validation boundary

The Node VM regression instruments each floor's \`data\` property. It verifies that ordinary floors are not read, while each of the three supported cleanup IDs is read exactly once. Optimizer tests cover idempotence and fail-closed behavior on structure drift.

This is a measured property-access reduction in the test harness, not a device CPU, battery, thermal, or latency benchmark.
