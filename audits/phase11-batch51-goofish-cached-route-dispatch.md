# Phase 11 Batch 51 — Goofish cached route dispatch

## Scope
- Consolidated Xianyu/Goofish response handler: `scripts/xianyu/goofish.js`
- Upstream regeneration: `tools/optimize_xianyu.py`

## Change
- Replace the supported-route boolean whitelist followed by a second series of URL substring checks with one ordered route classifier.
- Reuse the route key in all eight response dispatch branches.
- Keep the splash endpoint as a separate early path so it still bypasses the ordinary response JSON parser and traversal.
- Preserve route precedence, existing endpoint substrings, mutation logic, and the unsupported-route early return.

## Expected runtime effect
- Supported Goofish routes perform one ordered classification rather than the whitelist scan plus a repeated dispatch scan.
- The route checks short-circuit at the same endpoint order as the existing whitelist.
- This is a static/runtime operation-count optimization, not a device battery or thermal benchmark.

## Regression coverage
- Generator idempotence and fail-closed source drift checks.
- Static assertion that only the splash check and eight-route classifier retain URL substring checks.
- Node runtime instrumentation verifies bounded URL substring calls and unchanged response behavior.
