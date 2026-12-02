# Phase 11 batch 81 — Goofish compaction changed-result fast path

## Finding

Goofish routes funnel array filtering through `compactTracked()` and a shared `compactInPlace()` helper. The old path read the array length in the tracker, read it again in the helper, always assigned `items.length` even when no entry was removed, then read the length a third time to infer whether the response changed.

## Change

- Make the compaction helper snapshot the original array length once and return a boolean indicating whether any entry was removed.
- Truncate the array only when the write cursor differs from the original length.
- Let `compactTracked()` set the response-level `modified` flag directly from that boolean, eliminating its extra length read and duplicate change detection.
- Keep the helper's use private to `compactTracked()`; all endpoint-specific predicates, allowlists, ordering, and response serialization behavior remain unchanged.
- Add optimizer idempotence/fail-closed tests, Proxy-backed runtime write-count tests for both clean and filtered feeds, and canonical performance invariants.

## Validation boundary

For an all-retained Goofish feed, the new runtime test asserts zero numeric-index writes, zero array-length writes, and no response serialization. For a feed with one leading ad followed by one retained item, it asserts exactly one index move and one length truncation, one parse and one serialization, and the same surviving item/order. These operation-count guarantees are not measurements of actual iPhone CPU time, battery use, temperature, memory, or end-to-end latency.
