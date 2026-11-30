# Phase 11 batch 34 — Pinduoduo duplicate mrk matcher removal

## Finding

The active `[Rewrite]` section already has a consolidated request matcher covering `t-dsp.pinduoduo.com/dspcb/i/mrk_` and `images.pinduoduo.com/(mrk|marketing_api)/`. A later legacy rule independently matches the `images.pinduoduo.com/(mrk|marketing_api)/` subset with the same `reject(404)` action. Every request matching that legacy rule is therefore already handled by the consolidated matcher.

## Change

- Remove the redundant `images.pinduoduo.com/(mrk|marketing_api)/` request matcher.
- Upgrade the consolidation marker to v2.
- Extend `tools/optimize_pinduoduo.py` to migrate older v1 snapshots, enforce exact matcher inventory, and fail closed if the broad matcher or expected legacy duplicate changes.
- Add regression coverage for both image hosts/path families and the `t-dsp` `/mrk_` path; update the plugin invariant manifest.

## Expected effect

Matching requests no longer evaluate the duplicate narrow matcher after the consolidated matcher. The broader matcher is retained unchanged, including its case-insensitive behavior and `reject(404)` action.

## Validation boundary

Repository tests and generated-plugin checks validate matcher coverage and idempotence. This is a deterministic reduction of one redundant rule evaluation; no physical iPhone CPU, battery, or thermal benchmark is claimed.
