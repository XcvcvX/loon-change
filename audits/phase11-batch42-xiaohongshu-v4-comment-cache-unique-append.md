# Phase 11 batch 42 — Xiaohongshu v4 comment cache unique append

## Finding

When comment live-photo or comment-video cache already existed for the same note, the handler appended every incoming item and then scanned/compacted the entire combined cache to remove duplicate `videId` values. The compaction preserved the first existing entry, but performed redundant appends and a second full-array pass.

## Change

- Replace append-all plus full-array compaction with `appendUniqueByVideoId(existing, incoming)`.
- Build a Set from existing IDs, then append only incoming IDs not already present.
- Preserve insertion order and first-entry-wins semantics for both live-photo and comment-video caches.
- Keep note-ID mismatch replacement and cache serialization behavior unchanged.
- Add regression coverage for duplicate existing IDs, new IDs, both cache types, and the previous first-value-wins behavior.

## Validation boundary

Tests compare exact resulting IDs and URLs for both caches. The optimization avoids appending entries that would immediately be discarded and avoids the subsequent compaction pass. This is structural operation-count evidence, not an iPhone runtime, battery, thermal or latency benchmark.
