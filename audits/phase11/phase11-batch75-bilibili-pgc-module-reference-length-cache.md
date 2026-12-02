# Phase 11 batch 75 — Bilibili PGC module reference and length cache

## Finding

The Bilibili `/pgc/page/` response walker had repeated reads in its module dispatch path:

- The modules array reference and length were fetched once for the entry condition and again for loop setup.
- Each module's style was read again across banner/function/tip branches.
- The four removal module IDs were read through the same property repeatedly.
- Banner/function arrays had their length read for the branch guard and again inside `compactBilibiliList`.
- Special/tip modules repeatedly traversed the nested `items` property path.

## Change

- Cache the outer modules reference and one initial length before the indexed walk.
- Cache each module style once, and read its module ID only after banner/function branches do not match.
- Cache the nested `items` reference and its length only on branches that consume that array.
- Pass the known length to the compactor so banner/function arrays are not measured a second time.
- Preserve the original branch precedence, allowlist predicates, item order, and the clearing behavior for module IDs 241, 1283, 1284, 1441 and tip modules.
- Extend the reproducible optimizer, runtime Proxy counters, and optimization invariant manifest.

## Validation

The Node runtime harness asserts one modules-array length read, one style read per module, one item-array reference and length read on each consumed module, and unchanged retained/cleared items. The optimizer migration test upgrades the previous loop form, verifies idempotence, and fails closed when the cached structure is changed.

## Validation limits

The tests measure property reads and output behavior. They do not establish measured iPhone CPU time, energy use, memory, heat, or end-to-end latency.
