# Phase 11 Batch 45 — Weibo R-Store pre-parse route guard

## Scope
Add a fail-closed route preflight to `scripts/weibo/weibo-rstore.js` before the response body is parsed or the status-extend menu configuration is allocated.

## Change
- Enumerate every URL substring currently used by the Weibo response handler, including the dedicated splash-ad endpoint and all ordinary response branches.
- Call `$done({})` for unrelated routes before `JSON.parse`, avoiding needless parsing and subsequent serialization work.
- Preserve all existing route handlers, route matching semantics, body transformations, and the existing modified-response serialization behavior.
- Extend `tools/optimize_weibo_rstore.py` so both fresh upstream generation and already-marked script regeneration retain and validate the guard.
- Add invariant checks and Node VM regression coverage for unmatched and supported routes.

## Validation
The runtime regression test instruments JSON operations and asserts:
- Unmatched URL: 0 parses, 0 stringifications, and an unchanged-response `$done({})`.
- Supported `/2/statuses/show` URL: exactly 1 parse and 1 stringify.

This is a deterministic operation-count regression test, not a physical iPhone battery or thermal benchmark.
