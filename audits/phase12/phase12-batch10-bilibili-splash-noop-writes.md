# Phase 12 · Batch 10 — Bilibili splash no-op fixed-field writes

- Date: 2026-12-10
- Baseline main commit: `0089b383d0741d1c50b94bea2a2428b80376110b`
- Script: `scripts/bilibili/bilibili-json.js`
- Optimizer: `tools/optimize_bilibili.py`
- Route: existing Bilibili `/splash` response route (route ID 8 of 10).
- Body stage: unchanged; this batch does not narrow or remove the existing response-body trigger.

## Evidence

The Bilibili splash branch already compared each list item against the target values and set the shared `modified` flag only when at least one field differed. However, after that combined comparison it still assigned all four fixed properties unconditionally. Thus, already-normalized splash items avoided root JSON serialization but continued to receive four redundant property writes per item.

## Change

Each field assignment is now guarded independently:

- `duration` is written only when it is not `0`.
- `enable_pre_download` is written only when it is not `false`.
- `begin_time` is written only when it is not `3818332800`.
- `end_time` is written only when it is not `3818419199`.

Each real assignment marks the response modified. The cleanup targets, fixed values, route dispatch, and root serialization behavior remain unchanged.

## Regression coverage

A Node VM Proxy fixture counts writes to all four splash-item properties. A fully clean item must produce zero writes, one JSON parse, zero serializations, and no replacement body. A partially dirty item whose `duration` and `begin_time` are incorrect must produce exactly one write to each of those fields and zero writes to the already-correct fields, while serializing once and preserving the exact normalized output. The optimizer also checks idempotence and fails closed if any field guard drifts. The final-output preservation manifest requires the new guard structure and forbids the previous combined-condition/unconditional-assignment pattern.

## Cost boundary

This batch removes repeat writes to the four target properties for already-clean splash entries and avoids writing unchanged fields on partially dirty entries. It does not reduce response-body waiting or JSON parsing, and it makes no device-level CPU, battery, or temperature claim.
