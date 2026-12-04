# Phase 11 · Batch 103 · Weibo shared cleanup helper JSON-branch scope

## Scope

- Runtime: `scripts/weibo/weibo-rstore.js`
- Generator: `tools/optimize_weibo_rstore.py`
- Regression coverage: `tests/test_weibo_rstore_performance.py`

## Finding

Four shared cleanup helpers — `isAd`, `removeAvatar`, `removeFeedAd`, and `removeVoteInfo` — were declared after the supported-route block at script scope. Their call sites are all in the ordinary JSON-response branch, but their declarations were still initialized for the dedicated SDK splash-ad path and unmatched invocations.

## Change

- Move the four existing helper declarations into the ordinary JSON-response `else` branch, after the dedicated SDK splash-ad dispatch and before the generic JSON parse.
- Preserve helper bodies, call sites, route predicates, mutation logic, and serialization behavior.
- Extend the optimizer with an idempotent, fail-closed migration and structural validation.
- Add migration/placement tests and Node instrumentation proving the shared-helper scope is entered zero times for unmatched and SDK routes, and once for a normal JSON route.
- Add runtime invariant requirements and a prohibition against the old script-scope declarations.

## Expected effect

The SDK-only and unmatched paths no longer create these four helper functions. Ordinary JSON routes retain the same helpers and cleanup behavior. This is a script-setup/cold-path reduction. It does not change response parsing, array traversal, ad matching, or JSON serialization.

Validation is performed by CI regression tests and static invariants. This is not a physical-device CPU, memory, battery, temperature, or latency benchmark.
