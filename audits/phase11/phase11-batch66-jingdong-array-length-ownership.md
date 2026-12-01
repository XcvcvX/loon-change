# Phase 11 batch 66 — Jingdong array helper length-read ownership

## Finding

The Jingdong runtime already used in-place compaction helpers, but several route branches checked an array's `length` before calling a helper that immediately read the same `length` again. The nested virtual-service-center path repeated this for each `serviceList`. The profile-floor helper itself also read `floors.length` once in its empty guard and again for the indexed loop.

## Change

- Make `compactJdInPlace` the sole owner of the array guard and length snapshot at all five route call sites.
- Keep the `Array.isArray` safety check for nested `serviceList`, but let `compactJdServiceList` own its length read.
- Cache profile floor array references once and let `processFloors` perform one length read, including the empty-array early return.
- Preserve the existing allowlists, order, in-place mutation, optional welcome exclusions, and lazy serialization behavior.
- Update the source generator, checked-in runtime, runtime proxy tests, and fail-closed optimization invariants together.

## Validation boundary

Node VM regression fixtures count `.length` property reads before serialization. For non-empty target arrays, each helper now reads the array length once: welcome floor list; both dark and normal custom-navigation arrays; delivery and order floor lists; nested virtual-service-center service lists; and both profile-floor arrays. Existing cleanup fixtures continue to verify the exact kept/removed entries and one-time serialization.

This is a source-level reduction in redundant array-property reads. No device-side CPU, battery, latency, memory, or thermal benchmark is claimed.
