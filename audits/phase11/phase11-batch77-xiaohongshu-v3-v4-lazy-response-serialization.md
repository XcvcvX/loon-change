# Phase 11 batch 77 — Xiaohongshu V3/V4 lazy response serialization

## Finding

The R-Store Xiaohongshu V3/V4 video-feed handler always serialized the complete parsed response at the end of the supported-route dispatch. In already-normalized V3 payloads, the download action and save flags may already have the desired values. In V4 payloads, the handler may only update the separate `redBookVideoFeed` persistent cache while leaving the response object unchanged. In these cases the root response serialization was redundant.

## Change

- Track response-object mutations independently from the V4 video URL cache write.
- In V3, only assign the three media-save flags when their values differ, and mark the response dirty only for those changes or when adding the missing download action.
- In V4, mark the response dirty only when adding the missing download action.
- Return `$done({})` for a clean video-feed response so Loon keeps the original response body; continue to serialize the root object once when an actual response mutation occurred.
- Preserve V4 `redBookVideoFeed` cache JSON serialization and persistence even when the response body itself is unchanged.
- Extend the optimizer, idempotence/fail-closed tests, runtime serialization counters, and optimization invariants.

## Validation

Fixtures cover clean and dirty V3 and V4 responses. Clean V3 must perform zero JSON stringifications. Clean V4 must perform only the separate cache serialization and zero root-response serializations. Dirty V3/V4 must serialize the root response exactly once, with expected fields and cache outputs preserved.

## Validation limits

The tests count JavaScript serialization calls and verify response/cache behavior. They do not establish measured iPhone CPU time, energy use, memory, heat, or end-to-end latency.
