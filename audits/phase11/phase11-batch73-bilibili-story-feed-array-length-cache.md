# Phase 11 batch 73 — Bilibili vertical story-feed single array-length read

## Finding

The `/feed/index/story` response branch checked `obj.data.items.length`, read `items.length` again into `originalItemLength`, and read it a third time for the loop's separate `itemLength`. It also assigned `items.length = itemWrite` even when no entries had been removed. These repeated array operations occur while walking the vertical recommendation feed.

## Change

- Cache the `items` reference once and snapshot its initial length once before the loop.
- Use that same snapshot as the loop bound and for the final compaction comparison.
- Assign the new array length only when compaction actually removed entries.
- Preserve filter rules, item order, field deletions, and lazy response serialization.
- Add Proxy-backed runtime tests for unchanged and compacted feeds, including length getter/setter counts.
- Extend the Bilibili source optimizer and optimization invariants to preserve the transformation.

## Validation boundary

The tests verify one array-length read per response, zero no-op length writes, one required shrink write after filtering, and unchanged item results. They measure deterministic property-access counts, not iPhone CPU time, memory, battery, temperature, or user-visible latency.
