# Phase 11 batch 84 — Jingdong order comment-remind parent reference cache

## Finding

The `personinfoBusiness` floor cleaner read `data.commentRemindInfo` once to obtain `infos`, then traversed the same nested property again when clearing the array.

## Change

- Cache the `commentRemindInfo` object reference once.
- Read `infos` from the cached reference and clear it through that same reference.
- Preserve the existing `Array.isArray(infos)` and non-empty checks, empty-array assignment, and `modified` tracking.
- Extend the upstream generator, runtime invariants, and Node VM regression coverage.

## Validation boundary

A getter-backed regression test asserts one read of `commentRemindInfo` and verifies the same output. The optimizer remains idempotent and fails closed on source drift.

This is a source-level nested-property-read reduction only; no device battery, thermal, CPU-time, or latency benchmark is claimed.
