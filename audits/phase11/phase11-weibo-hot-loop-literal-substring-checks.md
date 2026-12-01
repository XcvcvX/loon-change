# Phase 11 — Weibo hot-loop literal substring checks

## Scope

Optimized the active R-Store Weibo response handler's repeated card and menu filtering loops.

## Changes

- Replaced six simple literal regular-expression tests across five patterns with direct optional-chained `String.includes` checks.
- Covered the container/asyn interest-card filter, flow-channel recommendation and super-topic filters, hot-search image filter, and two reward-menu filters.
- Preserved the original literals, branch order, filter decisions, in-place array compaction, and response serialization behavior.
- Added a fail-closed generator transform with marker/idempotence checks, mirrored generator test source, runtime invariant checks, and a focused unit test.

## Expected runtime effect

Avoids constructing/executing regular-expression matching for these fixed substring checks in repeated response loops. The change does not reduce JSON parsing or array traversal counts, and no device-level CPU, battery, or thermal measurements are claimed.

## Validation

The PR CI must pass the Weibo optimizer unit tests, generated-artifact invariants, and repository-wide checks before merge.
