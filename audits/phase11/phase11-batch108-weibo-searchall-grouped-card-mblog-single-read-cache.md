# Phase 11 · Batch 108 · Weibo searchall grouped-card mblog single-read cache

## Scope

- Runtime: `scripts/weibo/weibo-rstore.js`
- Generator: `tools/optimize_weibo_rstore.py`
- Regression coverage: `tests/test_weibo_rstore_performance.py`
- Invariant coverage: `optimization_invariants.json` and `tests/optimization_invariants.json`

## Finding

The high-fanout Weibo R-Store response script processes nested groups in the `/2/searchall` route. For each group with an `mblog` object, the grouped-card cleanup repeatedly read `group.mblog` for ad classification, avatar cleanup, four optional-field checks, vote-info cleanup and the final ad flag check. The same object reference was therefore dereferenced multiple times for one group item.

## Change

- Read `group.mblog` once into `searchGroupMblog` at the start of the grouped-card branch.
- Reuse the cached reference for the existing `isAd`, `removeAvatar`, optional-field deletion, `removeVoteInfo` and `is_ad` checks.
- Preserve the existing branch order, ad filtering, cleanup targets, card retention rules and route triggers.
- Add a generator transformation with idempotence and fail-closed source-shape checks.
- Add a Node Proxy getter-count regression test covering a normal mblog, an ad mblog and a null mblog; verify one getter read per group and unchanged filtering/cleanup output.
- Add required and forbidden runtime invariants to both optimization manifests.

## Expected effect

Each grouped-card item now performs one `group.mblog` property read instead of repeated reads throughout the cleanup branch. The operation-count test verifies one read for each tested group. This reduces repeated object-property access in the per-item loop; it is not a physical-device CPU, battery, latency or temperature benchmark.
