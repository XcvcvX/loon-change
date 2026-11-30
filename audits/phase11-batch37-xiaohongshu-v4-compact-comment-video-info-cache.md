# Phase 11 batch 37 — Xiaohongshu v4 compact comment video-info cache

## Finding

The v4 comment walker already combines red-id conversion, comment-type normalization and media extraction in one traversal. However, every eligible picture and comment-video item still parsed its `video_info` JSON string independently. Repeated payload strings appearing in a top-level comment picture, a direct sub-comment picture, or the comment video list were parsed more than once.

## Change

- Add a cache scoped to one comment-response traversal, keyed by the original `video_info` string.
- Reuse stream selection results across picture and video frame roles when the raw payload is identical.
- Cache only the selected stream fields needed by the two consumers (`master_url`, dimensions, bitrate and HDR flag), rather than retaining the full parsed JSON tree.
- Preserve H.265-before-H.264 selection, picture/video output schemas, video parse error handling, comment extraction order and note IDs.
- Keep the cache request-local; it is never persisted between responses.
- Add Node VM parse counters for repeated raw strings, behavior assertions, optimization invariants and this audit record.

## Validation boundary

The regression fixture reuses one exact `video_info` string across a top-level picture, a direct sub-comment picture and a comment video. It verifies the string is parsed once while all three consumers retain their expected cache output. This is a deterministic parse-count test, not an iPhone CPU, battery, thermal or latency benchmark.
