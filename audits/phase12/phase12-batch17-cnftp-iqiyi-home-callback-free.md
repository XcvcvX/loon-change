# Phase 12 · Batch 17 — iQIYI home-feed callback-free indexed traversal

- Baseline: `0aac07e41ee3113dd2019cd850bb28873735c8c9`
- Scope: `scripts/cnftp/cnftp.js`, iQIYI `/views_home/` response handler
- Trigger inventory, route matcher, MITM, Rewrite, and ad-removal predicates: unchanged.

## Finding

The iQIYI home-feed route used the shared `compactInPlace` helper with a per-response predicate callback. For each retained card, the callback also traversed `top_banner.l_blocks` with `for…of` and re-read nested object/array references and lengths.

## Change

- Replace the home-card callback with a route-local, callback-free indexed walker.
- Cache the root cards array and its length, then keep stable in-place compaction and original card order.
- Cache each card's `top_banner`, `l_blocks`, and nested array length; use indexed iteration instead of an array iterator.
- Read each action-button array reference once and preserve the existing rule: remove `buttons` only when its value has a positive length.
- Keep the existing mutation flag and lazy response serialization. Unchanged responses still pass through without response-body stringify.
- Extend the generator with marker/anchor validation, idempotence, source migration, and fail-closed checks. Update both runtime invariant manifests.

## Regression coverage

- Static tests verify that the helper stays inside the iQIYI home route and the callback/iterator path is absent.
- A Node VM regression blocks callback-based array methods and verifies filtering, stable order, nested button cleanup, and preservation of empty/null button values.
- The clean fixture parses once, reads each visited target-array length once, and performs zero response serializations; the changed fixture serializes once.

## Evidence boundary

These tests demonstrate fewer callback/iterator operations and repeated nested-property reads in this response handler. They do not establish iPhone CPU, energy, temperature, or end-to-end latency improvements; no device-side benchmark is available.
