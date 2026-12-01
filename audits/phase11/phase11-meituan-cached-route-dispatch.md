# Phase 11 — Meituan cached route dispatch

## Change
After the existing Linglong image fast path, select one ordered route identifier and reuse it for response dispatch. This removes the second route-matching pass while leaving response parsing, cleanup, and serialization unchanged.

## Validation
Existing Meituan response tests plus a route-scan regression test are the merge gate. No device-level battery or thermal measurement is claimed.
