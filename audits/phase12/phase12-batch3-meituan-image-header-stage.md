# Phase 12 · Batch 3 · Meituan image header-stage routing

- Date: 2026-12-09
- Baseline main commit: `f456c6b70aa4eb6edd1d2d2679b056167509f7fb`
- Scope: split a header-only Meituan image CDN route away from Body-dependent API response cleanup, while retaining one local script and the reviewed URL inventory.

## Evidence

The prior consolidated Meituan Response Script matcher included both `p*.meituan.net/linglong/` and the reviewed Meituan API / mini-program endpoints, with `requires-body=true` on the entire union.

In `scripts/meituan/meituan.js`, the image branch is selected by `imageUrlRegex` and uses only the request URL and `$request.headers`. It checks image dimensions / trace-header presence, then returns either HTTP 204 with an empty body or an unchanged response; it exits before the API route dispatch. This branch does not read `$response.body`.

The subsequent API route handlers read `$response.body`, parse JSON, and mutate response objects. Those endpoints still require the complete Response Body and remain Body-enabled.

## Change

The local Meituan script is now reached by two disjoint, ordered matchers:

1. **Header stage / image CDN:** `p*.meituan.net/linglong/` only, with no `requires-body` setting and tag `MEITUAN-IMAGE`.
2. **Body stage / API JSON:** mini-program tabbar and aggregate endpoints, aggroup, feedguess, personal center, assistify, shopping-cart entry and startup-picture endpoints, with `requires-body=true` and tag `MEITUAN-API`.

The image route is removed from the API matcher. Existing image filtering logic, 204 response, request-header checks and all API cleanup actions remain unchanged. Both triggers still invoke the same local `scripts/meituan/meituan.js`; the project remains a single comprehensive plugin.

Both build-time layers were updated:

- `tools/apply_local_overrides.py` migrates the complete reviewed legacy 11-trigger inventory or the recognized R-Store-only three-trigger inventory into the two canonical matchers. It validates ordering, exact ownership and idempotence, and fails closed on partial / mixed input.
- `tools/optimize_cross_app_triggers.py` validates both canonical matchers, requiring the image route to be Header-stage and the API route to remain Body-enabled. Its regression tests cover legacy migration, upstream retirement, partial inventories, missing handlers and idempotence.

## Validation

- Meituan script syntax check passed.
- Cross-app trigger tests passed for both canonical routes, legacy removal, upstream-retired legacy inventory, partial legacy / canonical inventory rejection and idempotence.
- Full PR `pull-request-check` and production `sync` workflows passed on the validated PR head (`fd3ef08e141812a0db3dab3c4aa48cea1196ae7d`, run `48264193692`).
- Standalone Script v2 validation passed on the same code series (run `48264193805`).

## Cost impact and limits

- The configured global `requires_body=true` count remains 302 because the Meituan API JSON matcher still requires Body.
- The generated Script count is expected to increase from 325 to 326: one prior union matcher becomes two mutually exclusive staged matchers. Rule (723), Rewrite (2,315) and MITM hostname (1,210) are unchanged.
- The structural improvement is that Meituan image CDN responses no longer enter the Body-enabled matcher and therefore can be handled at the Header stage. No measured CPU, memory, battery or temperature percentage is claimed.
- No image filter action, API JSON cleanup action, Rule, Rewrite action or MITM hostname was removed or broadened.