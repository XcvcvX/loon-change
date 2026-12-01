# Phase 11 batch 35 — Xiaohongshu v4 imagefeed single traversal

## Finding

The v4 image-feed response path first traversed the first note's `images_list` to build the compact live-photo save cache, then called `imageEnhance`, which walked the same nested image tree again to rewrite image quality URLs. The two operations inspect the same object graph and repeatedly resolve live-photo/media/stream properties.

## Change

- Move live-photo metadata extraction into the existing iterative depth-first image enhancement walk.
- Restrict extraction to direct items of the original `images_list` array, preserving the prior cache scope and ordering; nested objects continue to be visited only for image URL enhancement.
- Cache `live_photo`, `media`, `stream.h265`, the first stream, file ID, video ID and master URL references during extraction.
- Remove the separate top-level live-photo loop and keep the compact cache schema unchanged.
- Add a fail-closed invariant entry and Node VM regression tests for cache contents, image URL rewrites and property-read counts.

## Expected effect

The v4 image-feed path no longer performs a dedicated second pass over the top-level image entries before the recursive image rewrite. Extraction and image rewriting share one tree walk; the existing cache fields, first-note scope, URL quality behavior and stable traversal order are preserved.

## Validation boundary

The regression harness verifies the emitted cache and transformed URLs, and instruments representative nested accessors to verify that each extraction property is read once for extraction plus once for the existing tree walk. This is a deterministic source/runtime check, not an iPhone CPU, battery, thermal or latency benchmark.
