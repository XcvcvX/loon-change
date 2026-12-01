# Phase 11 Batch 46 — Meituan pre-parse route guard

## Scope
Avoid parsing unrelated Meituan response bodies in the consolidated Meituan response cleaner.

## Change
- Preserve the existing Linglong image branch and its early return.
- Add a narrow allowlist for every response route that can invoke a JSON mutation handler.
- Restrict Lycoris feed matching to the two scene IDs the existing cleaner actually mutates.
- Unmatched URLs return with `$done({})` before reading/parsing the response body.
- Add runtime operation-count regression coverage and optimization invariants.

## Validation
Node VM tests assert 0 JSON parses and 0 stringifications for an unrelated large response, while a supported tab-area response still parses and serializes exactly once and retains existing cleanup behavior.

This is deterministic operation-count validation, not a physical iPhone battery or thermal benchmark.
