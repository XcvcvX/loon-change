# Phase 11 batch 39 — RRTV callback-free homepage compaction and in-place ad-list clearing

## Finding

The active RRTV homepage route used the generic `compactInPlace(items, keep)` helper with a newly created arrow callback on each response. The callback was invoked for every section and read `sectionType` up to three times through the chained predicate. The ad/getAll route also replaced a non-empty `adList` array with a newly allocated empty array.

## Change

- Replace the generic callback-driven helper with a specialized indexed homepage-section compactor.
- Snapshot the sections array length once and read each section's `sectionType` once, retaining the exact original exclusion set (`AD`, `SINGLE_IMAGE`, `SHORT_VIDEO`) and stable order.
- When `adList` is an array, clear it by setting its existing length to zero rather than allocating and assigning a replacement array.
- Preserve the previous fallback for non-array values that expose a non-zero `length`: replace that malformed/legacy value with an empty array as before.
- Keep the empty-list no-op serialization path and all other route behavior unchanged.
- Extend Node VM regression tests with Proxy operation counters for one array-length read, one section-type read per item, preservation of the original array references and a single serialization on changed responses.

## Performance boundary

The homepage no longer allocates a per-response filter callback or invokes it once per section. The ad/getAll array path no longer allocates a replacement empty array when the parsed field is already an array. Tests assert operation counts and behavior; no iPhone CPU, battery, thermal or latency benchmark is claimed.
