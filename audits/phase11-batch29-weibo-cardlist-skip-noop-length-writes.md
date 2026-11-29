# Weibo cardlist no-op length-write elimination

## Scope

Route: `/2/cardlist` in `scripts/weibo/weibo-rstore.js`.

## Change

The cardlist response compaction already computes read/write cursors and detects whether items were removed. It previously assigned `array.length = write` unconditionally for both each nested `card_group` and the top-level `cards` array, even when no elements were filtered.

The update now performs each length assignment only when the write cursor differs from the cached original length. Filtering predicates, stable ordering, in-place compaction, and the `modified` response guard remain unchanged.

## Regression coverage

A Node.js VM test wraps both arrays with write-counting Proxies. It verifies:
- A no-filter cardlist performs zero array-length writes.
- A filtered cardlist performs exactly one write for the affected nested group and one for the top-level cards array.
- Retained card/group ordering and filtering output remain unchanged.

## Performance interpretation

This removes redundant array-length setter operations on unchanged cardlist responses. It is an operation-count reduction, not a measured iPhone CPU, battery, thermal, or latency benchmark.
