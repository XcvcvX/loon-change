# Phase 11 · Batch 101 · CNFTP Youku route-local walker initialization

## Scope

- Runtime: `scripts/cnftp/cnftp.js`
- Generator: `tools/optimize_cnftp.py`
- Regression coverage: `tests/test_cnftp_performance.py`
- Invariant coverage: `optimization_invariants.json`

## Finding

The shared CNFTP response script defines two sizable Youku-only walkers at script scope:

- `compactYoukuHomeFeed` is used only by the `columbus.home.feed` route.
- `compactYoukuHomeQuery` is used only by the `columbus.home.query` route.

The same response handler also serves iQIYI, Mango TV, and other Youku routes. Those invocations did not need either walker, but the global declarations were initialized whenever the shared script was evaluated.

## Change

- Move each existing function unchanged into its only consuming route branch.
- Keep each helper declaration before its route call and preserve the existing callback-free traversal and mutation logic.
- Extend the CNFTP optimizer with idempotent, fail-closed relocation and route/marker boundary checks.
- Add required/forbidden invariant markers so global helper declarations cannot silently return.
- Move the two Youku home-query tests above the `unittest.main()` entry point. They were previously placed after that top-level entry point and therefore were not discovered during normal module import.
- Add explicit assertions that both walkers are declared only inside their matching route branches.

## Expected effect

- iQIYI, Mango TV, and unrelated CNFTP response routes no longer initialize the Youku home-feed/home-query helper functions.
- The two Youku target routes retain the same filtering behavior and stable array traversal.
- The previously undiscovered home-query optimizer and runtime regressions now participate in CI.

This is a source-level allocation reduction. It is not a physical-device benchmark and does not quantify battery or temperature changes.
