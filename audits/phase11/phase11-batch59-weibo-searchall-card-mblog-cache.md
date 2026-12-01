# Phase 11 batch 59 — Weibo searchall card mblog/page-card reference cache

## Finding
In the /2/searchall non-group card path, the script repeatedly dereferenced card.mblog for ad classification, avatar cleanup, optional-field cleanup and vote cleanup. It then separately re-read mblog.page_info.cards for a nested vote cleanup pass using for...of.

## Change
- Cache the card mblog reference once and reuse it through the unchanged cleanup sequence.
- Cache page_info once and pass that exact reference into the existing removeVoteInfo helper, avoiding a second page-info lookup.
- Cache the nested page-card array and its length once.
- Replace iterator-based traversal with a bounded indexed loop; preserve the same nested media_info.vote_info deletion predicate and order.
- Leave grouped cards, other routes, ad classification and all existing cleanup targets unchanged.

## Validation
- Add a fail-closed, idempotent optimizer.
- Add Node Proxy getter-count regression coverage: one read each for card.mblog, mblog.page_info, page_info.cards and the nested array length.
- Verify main and nested vote metadata are removed while unrelated card data remains.
- Update runtime invariants and audit index.

This proves fewer repeated object/array property reads and removes the nested iterator allocation structurally. It is not an iPhone device-side CPU, battery, latency or thermal benchmark.
