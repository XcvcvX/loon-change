# Phase 11 · Batch 95 · Didi consumer-route compactor initialization

## Scope

- Runtime: `scripts/didi/didi.js`
- Generator: `tools/optimize_didi.py`
- Regression coverage: `tests/test_didi_performance.py`

## Finding

The Didi runtime supports four route families after the pre-parse URL guard:

- `pGetSceneList`
- `homepage/v.../core`
- `ota/na/yuantu/infoList`
- `usercenter/me`

The seven-mode `compactDidiByField` helper is consumed by the scene-list, homepage-core, and user-center branches. The info-list route only removes the first `yuentu_top_banner` item using its cached top-banner reference and `splice`, so constructing the large compactor for this route is unnecessary.

## Change

- Keep the compactor declaration behind the existing non-empty supported-route gate.
- Replace the helper declaration with a conditional function expression, initialized only when `isSceneList || isHomepageCore || isUserCenter`.
- Keep the info-list top-banner splice and all seven mode bodies unchanged.
- Extend the optimizer so both new upstream builds and historical top-level / prior route-scoped helper layouts migrate idempotently and fail closed on marker or signature drift.
- Add runtime initialization instrumentation and test that `infoList` initializes zero helpers while each of the three consumer route families initializes one.
- Extend optimization invariants and this Phase 11 index.

## Expected effect

One of the four supported Didi response route families (`infoList`) now skips creation of the seven-mode compactor function. Empty bodies and unsupported URLs continue to exit before JSON parsing and therefore also skip helper initialization. The three routes that use the compactor retain exactly one initialized function expression per request.

This is a code-level function-initialization reduction only. No iPhone CPU, memory, thermal, battery, or latency benchmark is claimed.
