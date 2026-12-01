# Phase 11 batch 34 — Pinduoduo duplicate mrk matcher removal

## Finding

The active `[Rewrite]` section already has a consolidated request matcher covering `t-dsp.pinduoduo.com/dspcb/i/mrk_` and `images.pinduoduo.com/(mrk|marketing_api)/`. A later legacy rule independently matches the `images.pinduoduo.com/(mrk|marketing_api)/` subset with the same `reject(404)` action. Every request matching that legacy rule is therefore already handled by the consolidated matcher.

## Change

- Remove the redundant images-only request matcher.
- Preserve the existing `Pinduoduo mrk matcher consolidation v1` marker used by the cross-app optimizer; add a separate `Pinduoduo duplicate mrk matcher removal v1` marker.
- Extend `optimize_pinduoduo.py` to remove the duplicate from older snapshots, enforce exact matcher inventory, and fail closed on drift.
- Update aggregate plugin snapshot tests to assert the canonical combined matcher and absence of the obsolete narrow matcher.
- Update `optimization_invariants.json` to require the canonical matcher/markers and forbid the duplicate.

## Expected effect

Matching requests no longer evaluate the duplicate narrow matcher after the consolidated matcher. The broad matcher and its case-insensitive scope, hosts, paths, and `reject(404)` action are preserved.

## Validation boundary

Repository tests and generated-plugin checks validate matcher coverage and idempotence. This is a deterministic reduction of one redundant rule evaluation; no physical iPhone CPU, battery, or thermal benchmark is claimed.
