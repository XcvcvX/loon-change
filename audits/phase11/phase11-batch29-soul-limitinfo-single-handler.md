# Phase 11 batch 29 — Soul limitInfo single-handler routing

## Finding
The merged plugin invoked both the local optimized `scripts/soul/soul.js` handler and Romeo's `ishowshu_soul_qx.js` for `api-chat.soulapp.cn/chat/limitInfo`. Both parsed and serialized the same JSON response. The Romeo handler additionally removed seven legacy message/experiment fields before setting `data.limit = false`.

## Change
- Move the seven field removals into the existing local Soul handler, guarded by the already-validated `data` object.
- Preserve the `limit=false` behavior and lazy serialization; delete only fields that are present.
- Remove Romeo's redundant `/chat/limitInfo` trigger and retain its independent `/snapchat/url` notification route.
- Extend the Soul optimizer and regression tests so daily upstream refreshes retain this routing split and fail closed on unexpected trigger inventory.
- Verify the transform is idempotent: the first pass removes exactly one `/chat/limitInfo` trigger, while subsequent passes retain the single Snapchat trigger unchanged.

## Expected execution effect
For each `/chat/limitInfo` response, remove one redundant script invocation, JSON parse, and JSON serialization. The Snapchat notification path remains active. This is a structural execution-count reduction; no device-side battery or latency benchmark is claimed.
