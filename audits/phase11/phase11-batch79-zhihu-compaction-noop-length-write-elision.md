# Phase 11 batch 79 — Zhihu compaction no-op length-write elision

## Finding

Zhihu's shared `compactInPlace` helper already avoided assigning retained values back to their original array indexes, but it still assigned `items.length = write` for every non-empty input. When all entries survived filtering, this wrote the existing length back to the same array. The helper is reused by multiple high-fanout feed, tab, question, and recommendation response routes.

## Change

- Keep the original array reference and stable in-place compaction behavior.
- Snapshot the input length once outside the loop, then assign the final length only when filtering actually removed one or more entries.
- Preserve filter predicates, retained item order, offset callback behavior, and response serialization behavior.
- Make the transformation reproducible from the upstream Zhihu source and fail closed if the expected helper shape drifts.
- Add Node.js Proxy-based runtime tests for zero writes on an unchanged array and exactly one index move plus one truncation when an item is removed.
- Add both runtime and generated-artifact invariants so a future upstream refresh cannot silently restore the no-op write.

## Validation

The runtime fixture verifies that an unchanged selected-section array performs zero index or length writes. A fixture with one filtered activity tab verifies one required index move and one final length truncation, with identical retained content and order.

## Validation limits

The tests count JavaScript property writes and validate response semantics. They do not establish measured iPhone CPU time, energy use, memory, heat, or end-to-end latency.
