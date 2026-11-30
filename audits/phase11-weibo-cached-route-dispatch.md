# Phase 11 — Weibo R-Store cached route dispatch

## Scope
- Runtime: `scripts/weibo/weibo-rstore.js`
- Generator: `tools/optimize_weibo_rstore.py`
- Tests: `tests/test_weibo_rstore_performance.py`

## Change
The handler previously scanned the URL in a long pre-parse allowlist and then scanned it again through the dispatch if/else chain. An ordered classifier now selects a route once and dispatches using the cached route identifier. The splash SDK response remains a separate special branch, selected through the same classifier.

The classifier preserves the original dispatch condition order, including grouped routes and broad timeline/finder checks, so overlapping URL patterns retain existing first-match behavior. The original modified-state initialization is unchanged.

## Expected effect
For routes that previously matched late in the dispatch chain, this removes the second sequence of URL substring checks. It does not claim reduced response parsing, payload traversal, battery use, or thermal output.

## Validation
- Generator idempotence and fail-closed route-drift checks.
- Runtime instrumentation checks that cardlist performs the two pre-existing modified-state checks plus one route classification, without dispatch rescans.
- Existing route-specific tests and full CI remain the merge gate.
