# Phase 11 Batch 45 — Weibo R-Store pre-parse route guard

## Scope
Add a fail-closed route preflight to `scripts/weibo/weibo-rstore.js` before parsing the response body.

## Change
- Enumerate every URL substring currently used by the Weibo response handler, including the dedicated splash-ad endpoint and all ordinary response branches.
- For unrelated routes, skip `JSON.parse`; the existing final response path returns `$done({})` because `modified` is false.
- Preserve the existing supported-route handlers, route matching semantics, body transformations, and modified-response serialization behavior.
- Preserve the original SDK splash-ad parser and the special initial `modified` state for cardlist/comment routes.
- Extend `tools/optimize_weibo_rstore.py` so fresh upstream generation and already-marked regeneration retain and validate the route inventory and parse guard.
- Add invariant checks and Node VM regression coverage for unmatched and supported routes.

## Validation
The runtime regression test instruments JSON operations and asserts:
- Unmatched URL: 0 parses, 0 stringifications, and unchanged-response `$done({})`.
- Supported `/2/checkin/show` URL: exactly 1 parse and 1 stringify, with the original field mutation preserved.

This is a deterministic operation-count regression test, not an iPhone battery or thermal benchmark.

## Maintenance
When adding a new Weibo response branch, update `ROUTE_PATHS` in the generator and keep the generated route guard synchronized. The generator validates the route inventory and fails closed on drift.
