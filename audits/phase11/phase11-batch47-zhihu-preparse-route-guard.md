# Phase 11 Batch 47 — Zhihu pre-parse route guard

## Scope
Avoid parsing unrelated response bodies in Zhihu's high-fanout response script.

## Change
- Add a pre-parse allowlist for every URL route handled by the current script.
- Unmatched responses complete with `$done({})` before `JSON.parse`.
- Preserve all existing supported-route transformations and response serialization behavior.
- Extend the upstream optimizer to reapply the guard on regeneration and fail closed if the route inventory drifts.
- Add Node VM operation-count tests, optimizer idempotence/drift tests, invariants, and this audit record.

## Validation
The runtime regression test asserts 0 JSON parses and 0 stringifications for an unrelated response. Existing supported-route tests continue to cover topstory feed transformation and video-ID preservation.

This is deterministic operation-count validation, not a physical iPhone battery or thermal benchmark.
