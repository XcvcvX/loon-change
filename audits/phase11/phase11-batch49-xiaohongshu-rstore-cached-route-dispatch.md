# Phase 11 batch 49 — R-Store Xiaohongshu cached route dispatch

## Scope

- Runtime: `scripts/xiaohongshu/xiaohongshu-rstore.js`
- Generator: `tools/optimize_xiaohongshu_rstore.py`
- Regression tests: `tests/test_xiaohongshu_rstore_performance.py`

## Change

The existing pre-parse whitelist evaluated the supported endpoint substrings, then the response dispatcher repeated the same `url.includes()` checks after JSON parsing. The V3/V4 video-feed branches also independently scanned the URL.

This change computes named route booleans once, reuses them in the `shouldProcess` guard and the response dispatch chain, and computes the V3/V4 subroute flags once. It preserves the original route predicates, branch order, cache lookups, and response transformations.

## Validation

- Generator now emits the route cache and validates its structure on already-optimized sources.
- Runtime regression tests cover generator idempotence, required route flags, absence of URL scans in the response dispatch body, and fail-closed behavior on structural drift.
- Existing endpoint tests continue to cover search hot-list response mutation, V3/V4 video-feed handling, cache-miss early exits, and unrelated-route zero-parse behavior.

This is a reduction in repeated URL substring scans, not a device-level CPU, battery, thermal, or latency benchmark.