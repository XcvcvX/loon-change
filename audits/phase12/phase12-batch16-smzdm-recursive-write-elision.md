# Phase 12 · Batch 16 — SMZDM homepage recursive no-op property-write elision

- Baseline: `84fdf2a427637452b62dc249a43f6053f734d981`
- Scope: `scripts/smzdm/smzdm.js`, homepage API cell-type cleanup
- Trigger / Body / MITM / Rewrite / Rule configuration: unchanged.

## Findings

The homepage API cleanup recursively walks nested objects and arrays. After the earlier in-place array compaction work, each object still assigned every recursively returned child back to its parent, including unchanged primitives and unchanged object references. The root `obj.data` was also reassigned even when the returned object was identical. These writes did not change the response and were not needed for in-place nested array cleanup.

## Changes

- Cache each object's child reference and recursive result; assign the property only when the recursive result is different (or the property was inherited).
- Cache the root `obj.data` reference and replace it only when the root itself is a target ad cell or the `data` property was absent.
- Preserve the recursive algorithm, array stable compaction, falsy array-item removal, and conversion of target object properties to `null`.
- Add a generator transform with idempotent marker checks and fail-closed source anchors; extend static invariants to forbid the old unconditional assignments.

## Regression coverage

- A Node VM Proxy wraps a clean, multi-level homepage response and counts property-set attempts. The clean response must perform 0 property sets and 0 root response serializations while still parsing once.
- Existing nested filtering regression verifies that an object property whose child is a target ad cell becomes `null`; nested array ad entries and falsy array items retain their existing removal behavior.
- Existing optimizer idempotence and route/serialization tests remain in place.

## Evidence boundary

This verifies fewer response-object property writes on a clean homepage payload. It does not establish device-level CPU, energy, thermal, or latency improvements; no iPhone/Loon measurements are available.
