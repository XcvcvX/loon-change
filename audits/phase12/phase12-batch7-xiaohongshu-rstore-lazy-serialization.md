# Phase 12 batch 7 — Xiaohongshu R-Store all-route lazy response serialization

## Baseline

- Main baseline: \`639d39642576c0892c842d32c033b389f215bddd\`.
- Shared local script: \`scripts/xiaohongshu/xiaohongshu-rstore.js\`.
- The comprehensive plugin points ten Xiaohongshu R-Store response triggers at this one local handler; all ten retain \`requires-body=true\`.
- V3/V4 video-feed handling already had a response mutation flag. The other supported route branches still reached an unconditional final \`JSON.stringify(obj)\`.

## Change

- Introduce a shared response-mutation state and default to preserving the original body.
- Set the state only when the current route actually changes response data: values differ, keys are deleted, an in-place compaction shortens a response array, or a live-photo URL is truly replaced.
- Route the state through image URL enhancement, live-photo URL replacement, comment cleanup, and the shared in-place compaction helper.
- Preserve the independent V3/V4 video-feed mutation flag; cache writes for image-feed live photos, V4 video streams, and comment live photos remain independent of root response serialization.
- For clean responses, finish with \`$done({})\`; for dirty responses, serialize the response object exactly once.
- Keep request matchers, script trigger count, Body phase, response parsing scope, MITM, filtering predicates, and output changes unchanged.

## Validation

Node VM regression fixtures cover unchanged and modified search, config, banner, home-feed, and comment responses. An image-feed fixture verifies that the live-photo persistent cache is still written even when root response serialization is skipped. The optimizer is idempotent and fails closed when its markers or structure drift. The global optimization invariants now require the new marker and mutation-state wiring.

## Cost boundary

The optimization removes the final whole-response JSON serialization and response-body replacement on no-op branches. It does not remove the necessary JSON parse or narrow Body waiting, and it does not quantify iPhone CPU time, energy, memory, latency, or temperature. Device-side measurements remain separate from these source-level operation-count tests.
