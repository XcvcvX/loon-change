# Phase 11 batch 41 — Xiaohongshu v4 video-save lazy cache read

## Finding

The standalone Xiaohongshu v4 response script read and parsed the persistent `redBookVideoFeed` cache before checking the save response's `note_id`. When the ID is the empty string, no cache entry can match, so the storage read and parse are unnecessary.

## Change

- Read `note_id` once and guard the persistent cache read and parse with the existing non-empty-ID condition.
- Preserve the existing iteration and URL assignment for non-empty IDs.
- Keep download-restriction cleanup outside the guard so it continues to run for empty IDs.
- Extend the Node VM test harness to count persistent cache reads and add empty/non-empty ID fixtures.
- Add a runtime invariant and audit entry. This standalone v4 script has no dedicated upstream rewrite generator in the current build path; the source invariant makes unexpected drift fail CI.

## Validation boundary

The empty-ID fixture deliberately seeds invalid JSON and verifies zero reads of `redBookVideoFeed`, while confirming the response still clears restriction fields. The non-empty fixture verifies one cache read, the expected URL, and unchanged cleanup. These are operation-count and behavior checks, not device-level CPU, battery, thermal or latency benchmarks.
