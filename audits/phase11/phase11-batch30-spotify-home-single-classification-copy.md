# Phase 11 batch 30 — Spotify Home protobuf single-classification copy

## Scope

- Runtime: `scripts/spotify/spot-NoHomeAd.js`
- Upstream regeneration: `tools/integrate_spotify.py`
- Regression coverage: `tests/test_integrate_spotify.py`

## Change

Spotify Home protobuf responses were already validated in one pass, but an ad-bearing response was parsed again during reconstruction. The second pass re-read each field's key and length and re-ran the section-name/content-field classifier for every retained section.

The changed-response path now records only the start/end offsets of removed sections during the validation/classification pass. After the output buffer is allocated, it copies contiguous retained byte ranges using those offsets. This avoids reparsing and rematching the retained sections. The offset list is allocated lazily only after the first ad section is found.

## Preserved behavior

- Clean responses still return without output-buffer, range-list, or `subarray` allocations.
- Malformed field boundaries still fail closed and leave the response unchanged.
- Ad sections are removed by the same section-name and content-field rules.
- Non-section length-delimited fields and trailing bytes are preserved.
- The upstream integration generator emits the same optimized implementation and validates the single-classification structure idempotently.

## Validation

The runtime test uses a feed with 48 retained sections and one ad section. It verifies byte-for-byte output and bounds the reconstruction to at most three retained-range `subarray` views (prefix, suffix, and optional trailing fields), rather than one view per retained section.

This is a structural reduction in repeat parsing and byte-view creation. It is not a device-level CPU, battery, thermal, or latency benchmark.
