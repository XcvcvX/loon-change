# Phase 11 batch 80 — CNTV/Youku no-op array write elision

## Finding

The shared CNTV response compactor and several Youku response walkers assigned an array's final length even when every item was retained. The Youku comment route also compacted its parent comment list despite having no parent-level filtering predicate, making its parent index and length writes guaranteed no-ops.

## Change

- Snapshot the generic compaction helper's source length outside the loop and truncate only when the retained count differs.
- Apply the same conditional truncation to Youku home-feed, personal-center, and comment-child arrays.
- Remove the comment route's unnecessary parent-array compaction entirely; it now traverses parent comments read-only and mutates only the two child-list types that have explicit ad-removal conditions.
- Preserve all existing allowlists, comment-child predicates, retained order, and response serialization behavior.
- Add optimizer idempotence/fail-closed checks, canonical source invariants, and Proxy-backed runtime tests counting array index/length writes.

## Validation boundary

The tests verify that the unchanged comment parent array receives zero index or length writes, that each filtered child list performs only the required move and truncation, and that an all-retained generic list receives zero writes. CI also checks generated source consistency and existing CNTV/iQIYI/MGTV/Youku behavior. These are operation-count/source guarantees, not measured iPhone CPU time, energy, temperature, memory, or end-to-end latency.
