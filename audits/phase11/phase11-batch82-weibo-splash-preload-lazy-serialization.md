# Weibo splash/preload lazy serialization

## Scope

The Weibo response script normalizes splash-ad settings on four supported paths: app-icon metadata, v1/v2 ad preload, and cached-ad preload. The generic response flag started enabled for these paths, so clean or empty responses could still be serialized.

## Change

- Reset the change flag only inside the three targeted route families.
- Cache the app-icon card type once and write it only when a truthy value is not already `2`.
- Compare each splash-ad field with its target value before writing; mark the response dirty only when a field changes.
- Preserve the existing route matches, array traversal, field values, and single top-level JSON parse.
- Keep the optimizer idempotent and fail closed if its source anchors drift.

## Validation

Node VM regression tests cover normalized and changed responses for app-icon, v1/v2 ad preload, and cached-ad routes. They count JSON parse/stringify operations and tracked property reads/writes. Clean responses must retain the original body with zero new serialization; changed responses must serialize exactly once and preserve the established target values.

## Expected effect

Avoids unnecessary response serialization on empty or already-normalized preload payloads and skips redundant property writes. This is a source-level operation-count result, not a measured claim about device battery, heat, CPU time, or latency.
