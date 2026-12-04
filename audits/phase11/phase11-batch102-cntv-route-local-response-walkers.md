# Phase 11 · Batch 102 · CNTV route-local response walkers

## Scope

- Runtime: `scripts/cntv/cntv.js`
- Generator: `tools/optimize_cntv.py`
- Regression coverage: `tests/test_cntv_performance.py`
- Invariant coverage: `optimization_invariants.json`

## Finding

The shared CNTV response handler is referenced by 26 configured response triggers spanning iQIYI, Mango TV, and Youku. Three sizable callback-free walkers were declared before route dispatch even though each is called by exactly one route:

- `compactCntvYoukuHomeQuery`: `columbus.home.query`
- `compactCntvIqiyiHomeCards`: `/views_home/`
- `compactCntvIqiyiPlayerCards`: `/views_plt/`

The declarations were evaluated for every non-empty response entering the shared script body, including supported routes that never call them.

## Change

- Move each function body unchanged into its sole consuming route branch, before its call site.
- Keep the generic `compactInPlace` helper global because multiple routes use it.
- Extend the optimizer with idempotent, fail-closed helper relocation and route-scope validation.
- Update existing helper validators to accept the new route-local indentation on subsequent source-generation runs.
- Add explicit required/forbidden invariants and tests for route scope, idempotence, migration from the previous global layout, and failure on marker drift.
- Existing Node.js runtime tests continue to cover the three target route behaviors and output ordering.

## Expected effect

Non-target CNTV routes no longer create the three Youku/iQIYI-specific helper functions. The filtering conditions and array traversal bodies are unchanged. This is a source-level allocation reduction; it is not a physical-device benchmark and does not quantify battery or temperature changes.
