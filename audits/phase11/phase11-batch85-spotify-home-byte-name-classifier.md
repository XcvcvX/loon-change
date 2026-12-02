# Phase 11 batch 85 — Spotify Home byte-level section-name classifier

## Finding

The Home protobuf walker built a JavaScript string one byte at a time for every section header, then ran a regular expression even when the section was an ordinary non-ad section. This allocated and decoded header strings on the common pass-through path.

## Change

- Scan the header bytes for the final `|` and compare the ASCII suffix against the existing `brand-ad`, `hpto`, and `*-ad` name patterns.
- Keep the existing protobuf content-field 20/21 match as an independent ad signal.
- Decode the header into a string only after an ad is confirmed, preserving the existing diagnostic log text.
- Keep the same section removal, range-copy, varint, and response pass-through behavior.
- Update the upstream Spotify generator, runtime invariant, and regression coverage.

## Validation boundary

The Node VM tests assert zero `String.fromCharCode` calls for normal sections, exact decoding only for matched ad sections, byte-for-byte expected output, and coverage for `brand-ad`, `hpto`, generic `*-ad`, case sensitivity, non-ASCII suffixes, multiple separators, and content-field 20 matching.

This is a source-level allocation reduction demonstrated by the runtime harness; no device CPU, battery, thermal, or latency benchmark is claimed.
