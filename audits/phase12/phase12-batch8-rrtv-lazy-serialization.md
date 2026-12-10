# Phase 12 · Batch 8 — RRTV fixed-field lazy response serialization

- Date: 2026-12-10
- Baseline main commit: `7f2e72e936eb9fe3d0e3480ca0a4fa204db510dd`
- Script: `scripts/rrtv/rrtv.js`
- Optimizer: `tools/optimize_rrtv.py`
- Trigger inventory: 9 Response Script references to the same local RRTV handler.
- Body stage: all 9 remain `requires-body=true`; no Body-stage narrowing is claimed.

## Evidence

The RRTV handler already used a single-pass route classifier and route-local helpers. The homepage section compactor returned a mutation flag, the ad-list branch skipped serialization for an empty list, and playback routes skipped the response rewrite when all target flags already held their desired values.

The remaining unconditional root serialization was concentrated in four fixed-field branches:

- `/app/config/h5NativeBar`: `data.homeBarPage`
- `/v3plus/index/channel?pageNum=1&position=CHANNEL_MY`: `data.sections`
- `/user/personal`: `data.user.medalList`, `privilegeList`, `vipMedal`, and `vipInfo`
- `/level/info`: the `data` object

## Change

A route-local JSON deep-value comparator now skips field replacement when the current JSON value already matches the required value. Object key order is ignored; array order and primitive values remain significant. A depth guard at 32 levels fails conservatively (treats the value as different), so unusually deep input follows the original replacement-and-serialization behavior rather than risking an unbounded recursive comparison.

Each changed branch still installs the exact existing static payload and performs one final `JSON.stringify(obj)`. No route matcher, Script trigger, body requirement, field payload, or unrelated branch is changed.

## Regression coverage

Node VM tests cover each of the four branches in three conditions: initial normalization, already-normalized content with object keys reversed, and a deliberate field mismatch. No-op responses must produce one JSON parse, zero root JSON stringifications, and `$done()`; dirty responses must produce exactly one root serialization and the original normalized output.

Existing tests continue to cover homepage array compaction, ad-list clearing, playback flags, empty-body and unmatched-route exits, route dispatch count, and optimizer idempotence.

## Cost boundary

This batch skips a redundant full-response serialization and response-body replacement when the four targeted static fields are already correct. It does not remove response-body waiting or JSON parsing, because the script still parses the response to inspect the target fields. No iPhone/Loon device benchmark was available, so no measured CPU, memory, battery, or temperature improvement is claimed.
