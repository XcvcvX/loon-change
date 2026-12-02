# Phase 11 batch 78 — Weibo status-extend lazy serialization

## Finding

The Weibo `/2/statuses/extend` response previously inherited the global eager-modification flag, so even a status-extension payload with no removable trend data, no removable root fields, already-approved menu actions, and disabled guide flags was serialized again. The custom-action compaction also rewrote retained items at their original indexes and truncated the same-length array on every non-empty request.

## Change

- Reset the route-local `modified` flag on entering the status-extend branch.
- Mark the response dirty only when a trend, optional root field, menu action, common-struct flag, or comment-guide flag is actually changed.
- Check own properties before deleting optional root fields.
- Preserve allowed menu actions without writing them back to the same array index.
- Collect copy-link actions and move them to the front in the same reverse encounter order as the prior `unshift` behavior.
- Truncate the custom-action array only when the final count differs from its input count; keep the array itself rather than allocating a replacement.
- Extend optimizer idempotence/fail-closed checks, runtime JSON stringify and Proxy write counters, and the root optimization invariants.

## Validation

A normalized menu-only fixture must return `$done({})`, invoke JSON serialization zero times, and perform zero menu-array index/length writes. A dirty fixture validates trend/root-field cleanup, menu filtering, copy-link priority order, flags, and exactly one response serialization.

## Validation limits

These tests count property writes and JSON serialization calls and verify response semantics. They do not establish measured iPhone CPU time, energy use, memory, heat, or end-to-end latency.
