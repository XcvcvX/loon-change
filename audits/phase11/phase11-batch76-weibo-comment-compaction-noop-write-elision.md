# Phase 11 batch 76 — Weibo comment compaction no-op write elision

## Finding

The Weibo `/2/comments/build_comments` route compacts the selected `datas` or `root_comments` array in place. Even when every comment survives at its original index, the old loop wrote each item back to the same slot and assigned the array's unchanged length. These writes do not change the response but still trigger array write operations.

## Change

- Write a retained comment only when its destination index differs from the read index.
- Assign the final array length only when filtering actually removed an item.
- Apply the same guarded behavior to the `datas` and `root_comments` branches; leave the read-only reply-comment branch unchanged.
- Preserve filter predicates, branch precedence, item order, decoration cleanup, and lazy response serialization.
- Add optimizer idempotence/fail-closed checks, runtime Proxy get/set counters, and required/forbidden source invariants.

## Validation

The runtime fixture verifies zero array-index and length writes for unchanged comment arrays. When a leading item is filtered, it verifies exactly one required move and one final truncation, with the same retained output and order.

## Validation limits

Proxy counters and fixture output validate JavaScript property operations and behavior. They do not establish measured iPhone CPU time, energy use, memory, heat, or end-to-end latency.
