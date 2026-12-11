# Phase 12 · Batch 15 — Xiaohongshu V4 video-feed lazy serialization

- Baseline: `e6111509177eb9e464bd30e158335983a62ecd93`
- Scope: `scripts/xiaohongshu/xiaohongshu-v4.js`, route `/v4/note/videofeed`
- Trigger / Body / MITM / Rewrite / Rule configuration: unchanged.

## Findings

The V4 video-feed handler previously re-assigned media-save flags and download-switch state on every retained item, even when values were already correct. It also always serialized the complete root response at the shared final `$done` call. On a clean feed, this meant a full response serialization despite no response mutation.

## Changes

- `processVideoFeedItem` now compares media-save flags and download-switch state before writing. It returns whether the response item actually changed.
- The feed compaction loop marks mutation only when it removes an item, moves a retained item, changes a media/download field, or inserts a missing download entry.
- The route sets `serializeResponse` from that mutation state. A clean V4 feed calls `$done({})`; a changed feed serializes the root object exactly once.
- The existing video-feed persistent cache is still refreshed, including an empty result to clear stale IDs.
- Other V4 routes keep their previous serialization behavior.

## Regression coverage

Node VM tests instrument root response serialization separately from the small cache serialization:
- Clean feed: root response serialization = 0; persistent video cache still contains the matching ID / URL.
- Changed feed: root response serialization = 1; filtered output and download permissions remain correct.
- Existing feed-length regression continues to verify one `length` read and avoids a no-op array-length write.

## Evidence boundary

This proves fewer root response serializations and redundant scalar/array writes in the scripted runtime path. It does not quantify iPhone CPU, battery, heat, or real-world latency; those require Loon device measurements.
