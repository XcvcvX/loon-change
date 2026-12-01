# Phase 11 batch 57 — CNTV iQIYI player-detail switch compaction

## Finding
The iQIYI `/views_plt/` response branch created a 24-item literal array inside its per-card predicate callback. The array could be allocated once for every card traversed, in addition to callback dispatch.

## Change
- Replace the predicate callback with a dedicated indexed read/write compaction loop.
- Use a switch over the exact 24 active aliases, avoiding per-card array allocation and membership scans.
- Cache the response cards reference and length once.
- Replace the three-key temporary array and loop with direct property deletes.
- Preserve intentionally commented-out aliases and all non-removal cards.

## Validation
- Generator is idempotent and fails closed if the upstream branch drifts.
- Add source-level and Node runtime tests with callback APIs disabled.
- Extend optimization invariants and audit index.
- Require PR CI and post-merge sync workflow success.

This is a source-level reduction in per-response allocations and callback dispatch. No device-side performance measurements are claimed.
