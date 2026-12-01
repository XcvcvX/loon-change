# Phase 11 batch 31 — SMZDM callback-free fused array compaction

## Scope

- Runtime: \`scripts/smzdm/smzdm.js\`
- Reproducible generator: \`tools/optimize_smzdm.py\`
- Regression coverage: \`tests/test_smzdm_performance.py\`
- Guard manifest: \`optimization_invariants.json\`

## Finding

The SMZDM response handler had seven array-filter call sites routed through a generic callback-based compactor. Each element therefore incurred a callback dispatch. The final global \`rows\` filter also evaluated a three-element array literal and \`includes()\` for each row. Four filtered arrays were then traversed a second time by \`fixPos\` to normalize retained item positions.

## Change

- Replace the generic callback compactor with seven fixed-mode indexed loops. Mode selection happens once per array, and each loop uses direct field reads and scalar comparisons.
- Cache hot item fields such as \`zz_type\`, \`type\`, \`id\`, \`model_type\`, \`pos\`, and the row's \`ad\` value.
- Replace the per-row array literal and \`includes()\` with three direct scalar comparisons while preserving the original short-circuit check for \`ad_banner_id\`.
- Fold position normalization into the component, functions, app-home, and services compaction passes. This removes their separate \`fixPos\` traversals.
- Preserve stable item order, each original allowlist/denylist, recursive cell-type removal, and lazy response serialization.
- Upgrade the generator to migrate the already-published v1 runtime and validate all seven specialized loops. Future upstream rebuilds emit the same v2 runtime.
- Extend runtime fixtures to cover all three row ad markers and maintain the CI invariant manifest.

## Validation boundary

The regression harness checks all seven modes, allowlist behavior, stable ordering, position normalization, recursive removals, changed/no-op serialization, generator idempotence, and absence of the per-item array allocation. These checks verify source/runtime behavior; they do not measure iPhone CPU time, battery use, heat, or end-to-end latency.
