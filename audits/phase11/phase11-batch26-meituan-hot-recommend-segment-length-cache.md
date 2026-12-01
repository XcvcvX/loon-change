# Phase 11 batch 26 — Meituan hot-recommend segment length cache

## Scope
- Runtime: `scripts/meituan/meituan.js`
- Regression coverage: `tests/test_meituan_performance.py`

## Finding
The hot-recommend response cleaner compacts `data.segmentsV2` in place, but its loop condition read `segments.length` on every iteration and the final mutation check read it again. This is a repeated array-property access proportional to the number of segments in each matched response.

## Change
- Snapshot `segments.length` once as `segmentLength`.
- Reuse the snapshot for both the indexed traversal bound and the final changed/no-op comparison.
- Preserve nested hotword compaction, segment order, empty-segment removal, bubble cleanup, and lazy serialization.
- Add a Node runtime regression test using a Proxy-backed array to assert the segments array length getter is read exactly once during cleanup.

## Validation boundary
The new test measures property-read count and output semantics, not wall-clock latency or iPhone CPU, battery, thermal, or memory impact.
