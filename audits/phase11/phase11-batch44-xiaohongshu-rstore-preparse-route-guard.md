# Phase 11 batch 44 — R-Store Xiaohongshu pre-parse route guard

## Finding

The R-Store Xiaohongshu response script parsed and serialized every non-empty response reaching the script, even when its URL matched none of the script's supported response handlers. That creates avoidable JSON object allocation and traversal on unrelated responses. Two cache-dependent routes already had a cache-miss fast exit; the remaining unsupported-route path did not.

## Change

- Add an explicit supported-route preflight covering every existing response-handler family before persistent cache reads and before `JSON.parse`.
- Keep the existing live-photo-save and comment-video-download cache reads conditional on their exact route families.
- Reuse the supported-route result in the existing fast-exit condition; unrelated responses now return the original body without parsing or serializing it.
- Preserve the existing handler bodies, rewrite order, cache schema, and cache-miss behavior for supported routes.
- Add Node VM regression tests that count parse/stringify calls for unrelated, supported, and cache-miss responses.

## Validation boundary

The expected operation count for an unrelated response is zero JSON parses and zero JSON serializations; a supported hot-list response still performs one parse and one serialization and retains its existing rewrite; a live-photo cache miss still returns the original body without parsing. This is structural/runtime regression evidence, not a measured iPhone CPU, battery, thermal or latency benchmark.
