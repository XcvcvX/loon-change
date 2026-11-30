# Phase 11 batch 33 — SMZDM shadowed footer script trigger removal

## Finding

The composite `allAdRewrite.plugin` already applies a response Rewrite to `/ajax_app/ajax_get_footer_list` that deletes both `data.tuiguang_ad` and the complete `data.activity_banner` object. The SMZDM response script was also attached to the same URL as trigger `SMZDM-9`; its only route-specific work was to iterate `activity_banner.hot_widget` and delete each item's `pic_url`. That nested field is inside the object already removed by the Rewrite.

## Change

- Remove the redundant `SMZDM-9` body-reading script trigger from the composite plugin.
- Remove the now-unreachable footer branch from the local response handler and its reproducible optimizer.
- Teach the optimizer to prune this trigger from both freshly localized upstream plugin input and an already-localized older plugin, while requiring exactly eight remaining SMZDM script triggers.
- Preserve the existing static Rewrite that removes `data.tuiguang_ad` and `data.activity_banner`.
- Upgrade the SMZDM runtime marker to v3 and retain migration support for prior v1/v2 snapshots.

## Expected effect

This URL no longer invokes the SMZDM JavaScript response handler, avoiding one redundant response-script execution, response-body JSON parse, and footer-array traversal. The remaining eight SMZDM response triggers are unchanged. The existing Rewrite continues removing the same ad-bearing fields.

## Validation

- Optimizer tests cover the original nine-trigger inventory, removal of exactly the shadowed footer trigger, preservation of the static Rewrite, idempotence, and fail-closed partial/mixed URL inventories.
- Runtime regression tests verify the removed handler is absent; existing SMZDM mutation and lazy-serialization fixtures remain in place.
- Repository CI validates generated scripts and the composite plugin against `optimization_invariants.json`.

## Performance boundary

This is a deterministic reduction in one response-trigger execution, not an iPhone CPU, battery, thermal, or latency benchmark.
