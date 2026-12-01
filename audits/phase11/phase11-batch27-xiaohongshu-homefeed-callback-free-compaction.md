# Phase 11 batch 27 — Xiaohongshu v6 home-feed callback-free in-place compaction

## Scope
- Runtime: `scripts/xiaohongshu/xiaohongshu.js`
- Reproducible optimizer: `tools/optimize_xiaohongshu.py`
- Regression coverage: `tests/test_xiaohongshu_performance.py`

## Finding
The `/v6/homefeed` handler traversed the feed array through the shared `compactInPlace` helper and invoked a predicate callback for every item. This is a high-frequency feed route and its keep/drop decision is specific to live/ad/card/goods conditions.

## Change
- Inline a stable indexed read/write compaction loop, removing per-item predicate callback dispatch.
- Snapshot the original feed length once and only update array length when items were removed.
- Preserve null entries, stable ordering, existing live/ad/card/goods removal conditions, and `related_ques` cleanup on retained items.
- Keep the shared helper unchanged for other routes; add optimizer idempotence and structural regression assertions.

## Validation boundary
The runtime fixture verifies retained order, null preservation, and related-question removal; source-level checks verify this route no longer calls the callback helper. This is a structural reduction in per-item work, not a measured iPhone CPU, battery, thermal, memory, or latency benchmark.
