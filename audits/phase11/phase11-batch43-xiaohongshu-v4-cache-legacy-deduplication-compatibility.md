# Phase 11 batch 43 — Xiaohongshu v4 cache legacy deduplication compatibility

## Finding

The preceding unique-append optimization built a Set from the existing cache and skipped duplicate incoming IDs, but it did not remove duplicate IDs that were already present in the persisted cache. The previous implementation compacted the combined array on every merge, so a cache containing duplicates from an earlier initial write would be cleaned on the next update. The new helper must retain that compatibility.

## Change

- Compact existing entries in place while building the Set, keeping the first existing entry for each `videId`.
- Truncate the existing array only when duplicates were actually found.
- Append incoming entries only when their IDs are not already present.
- Preserve stable order, first-entry-wins behavior, note-ID replacement, and serialization timing.
- Extend the runtime fixture with pre-existing duplicate photo/video IDs and assert that the first cached URL remains authoritative.

## Validation boundary

The regression test covers both live-photo and comment-video caches, including legacy duplicates and newly arriving duplicate/new IDs. The implementation performs one pass over existing entries and one pass over incoming entries without allocating a replacement cache array. This is structural evidence only; no iPhone CPU, battery, thermal or latency benchmark is claimed.
