# Phase 11 batch 28 — Xiaohongshu v4 video-feed length snapshot

## Scope
Optimize the active `/v4/note/videofeed` array compaction in `scripts/xiaohongshu/xiaohongshu-v4.js`.

## Changes
- Snapshot the response array length once before the indexed read/write compaction loop.
- Reuse the cached length for the loop bound and final change check.
- Skip the array-length assignment when no ad/live/non-note entries were removed.
- Preserve stable item order, the existing note/ad filtering predicate, per-note processing, and video-cache serialization.

## Verification
- Existing Node runtime tests continue to cover filtering, retained note processing, and stale-cache clearing.
- Added Proxy-backed runtime assertions: an unchanged feed reads `length` once and performs no length write; a compacted feed reads it once and performs one truncation write.
- No device-level benchmark is claimed.

## Performance boundary
This removes repeated array-length reads from the feed loop and avoids a no-op array-length write for feeds without removed entries. It is a structural operation-count reduction, not a measured battery, CPU, or thermal result.