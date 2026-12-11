# Phase 12 · Batch 14 — Weibo push-active lazy serialization

## Baseline

- Main baseline: `34956191f217c32c396e1830091d5879cec1803e`.
- Runtime handler: `scripts/weibo/weibo-rstore.js`, `/2/push/active` response route.
- The route previously rewrote the red-packet `starttime`, `interval` and `endtime` fields on every matching response.
- The shared response state defaults to modified for most routes. The push-active branch did not reset it or compare values, so even a response with no red-packet object, or with all three fields already normalized, reached the whole-response `JSON.stringify` call.

## Change

- Give the push-active branch its own `modified = false` baseline.
- Cache the `feed_redpacket` object reference and compare each target field before assigning it.
- Set `modified = true` only for fields that differ; leave an absent red-packet object untouched.
- Keep the same target timestamp values, route matcher, shared final callback, and all other Weibo paths unchanged.
- Add the optimizer pass to the pinned R-Store generation path. It is idempotent and fails closed when the route or field anchors drift.

## Validation

- Node VM regression covers a fully normalized object, a missing red-packet object, and a response with two non-normalized fields.
- Normalized/missing cases each parse once, perform zero tracked field writes, return `$done({})`, and perform zero whole-response serializations.
- The dirty case writes only the two differing fields and serializes exactly once; an unrelated field is preserved.
- Static invariants require the marker, per-field comparisons and dirty flag, and forbid the three unconditional assignments.

## Cost boundary

The optimization removes three redundant field writes and one whole-response serialization/replacement from a matching response when the red-packet data is already normalized; it also avoids serializing matching responses without the red-packet object. JSON parsing and Body waiting remain necessary and unchanged. These are source-level operation-count tests, not measurements of iPhone CPU, energy, memory, latency or temperature.
