# Phase 11 batch 48 — Spotify nested protobuf message-start preflight

## Scope

- Runtime: `scripts/spotify/spot-NoSearchAd.js`, `scripts/spotify/spot-NoScrollAd.js`
- Upstream regeneration: `tools/integrate_spotify.py`
- Regression coverage: `tests/test_integrate_spotify.py`

## Change

The depth-limited protobuf walker recursively attempted to parse every length-delimited payload as a nested message. Spotify responses also contain ordinary strings and opaque byte fields; those attempts could immediately throw on unsupported wire types and be caught by the parent walker.

Before recursion, the walker now checks the first tag byte. Empty payloads, field-number-zero starts, and unsupported group/reserved wire types are skipped without entering the recursive parser. Valid protobuf wire types (0, 1, 2 and 5) still follow the original depth-limited traversal and ad-field matching.

## Preserved behavior

- Search keeps its existing 12,000-byte threshold; Scroll keeps its field-30 match.
- Valid nested messages are still recursively inspected to the same maximum depth.
- Matching fields and ancestor lengths are rebuilt by the existing range-replacement path.
- Non-message payloads remain byte-for-byte untouched.
- The generator enforces the marker and emits the same change idempotently.

## Validation

The runtime harness checks both scripts. Existing valid nested-message and ad-field cases remain covered. A new opaque string payload beginning with an unsupported wire type confirms the recursive varint parser is not entered (two top-level varint reads only), with no output rewrite or byte-view allocation.

This is a bounded parser-work reduction demonstrated by the runtime harness, not a device-level CPU, battery, thermal or latency benchmark.
