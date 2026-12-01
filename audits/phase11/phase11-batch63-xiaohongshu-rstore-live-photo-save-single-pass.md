# Phase 11 batch 63 — Xiaohongshu R-Store live-photo save single-pass index

## Finding

The R-Store `/note/live_photo/save` handler first copied cached live-photo records into `newDatas`. The `replaceUrlContent` helper then walked that newly built array a second time to construct a `Map` keyed by `file_id`. Each save response therefore performed two full passes over the same cache records.

## Change

- Cache the persisted array length and traverse it with a bounded indexed loop.
- Cache `file_id`, `video_id`, and `url` once per record.
- Build the fallback `newDatas` response array and the `file_id` lookup map in the same pass.
- Preserve duplicate records and original order in fallback output; for URL replacement, retain the existing first-record-wins behavior for duplicate `file_id` keys.
- Change `replaceUrlContent` to consume the already-built Map rather than rebuilding it.
- Add an idempotent, fail-closed generator transform, getter-count and iterator-count tests, duplicate-key behavior tests, and runtime invariants.

## Validation boundary

The tests measure cache-array traversals and property access counts and verify normal URL replacement and fallback response semantics. This is a source-level reduction in redundant traversal, not a device-side CPU, battery, memory, latency, or thermal benchmark.
