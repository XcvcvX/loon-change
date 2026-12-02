# Phase 11 batch 83 — Jingdong start-splash property read cache

## Finding

The Jingdong `functionId=start` response handler checked `obj.images` and `obj.showTimesDaily` and then accessed each property again when clearing it.

## Change

- Cache `obj?.images` and retain the existing truthy-length test.
- Cache `obj?.showTimesDaily` and retain the existing truthiness test.
- Preserve output assignments, `modified` tracking, route dispatch, and lazy serialization.
- Extend the upstream generator, runtime, invariants, and Node VM proxy tests.

## Validation boundary

The runtime test asserts exactly one pre-serialization read per property and verifies the same cleanup output. The optimizer is idempotent and fails closed on source drift.

This is a source-level property-read reduction only; no device battery, thermal, CPU-time, or latency benchmark is claimed.
