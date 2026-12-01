# Phase 11 batch 58 — BaiduMap lazy Protobuf schema preflight

## Finding
The BaiduMap binary response script eagerly constructed the complete Protobuf Root from its schema before checking whether the response contained any target ad creative. Many Ads segments are passed through after the raw-byte signature scan, so schema construction was unnecessary for those responses.

## Change
- Reuse the existing raw-byte signature scanner across the complete response before schema construction.
- Return the original response immediately when neither supported creative signature is present.
- Construct the Protobuf Root only after a candidate signature is found.
- Keep the existing Ads-segment-local signature check, bounds validation, decode, mutation gate, MD5 and multi-segment reconstruction unchanged.

## Validation
- Add source-order invariant for the raw scan before Root.fromJSON.
- Instrument runtime tests to count Root.fromJSON calls.
- Assert zero schema initialization for non-target and no-Ads responses, and exactly one for target creative responses.
- Preserve binary reconstruction and bounds regression tests.
- Generator is idempotent and fails closed on source drift.

This removes avoidable schema graph construction on responses without supported ad signatures. No device-side benchmark results are claimed.
