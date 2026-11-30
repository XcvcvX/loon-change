# Phase 11 batch 40 — Xiaohongshu R-Store video-save lazy cache loading

## Finding

The active R-Store Xiaohongshu response script loaded and parsed the persisted `redBookVideoFeed` cache before checking whether the save response contained a non-empty `note_id`. With an empty ID, the subsequent lookup could never match a video entry, so the storage read and JSON parse were unnecessary.

## Change

- Keep the response data reference and read `note_id` once.
- Move the persistent cache read and `JSON.parse` inside the existing non-empty-ID condition.
- Preserve the indexed early-exit lookup for non-empty IDs, as well as the download-restriction field cleanup for all save responses.
- Update the source generator so later upstream rebuilds reproduce the optimization.
- Add Node VM tests that count reads of `redBookVideoFeed` and JSON parse operations, including an invalid persisted cache value on the empty-ID path.

## Validation boundary

For an empty `note_id`, the fixture verifies zero reads of the video-feed cache and only the response-body JSON parse; the invalid cache string is never parsed. For a non-empty ID, the fixture verifies one cache read, one cache parse, the expected video URL, and unchanged restriction cleanup. These are deterministic operation-count and behavior tests, not iPhone CPU, battery, thermal or latency benchmarks.
