# Phase 11 batch 54 — Xiaohongshu V4 pre-parse supported-route gate

## Finding

The V4 response script parsed every non-empty response body before checking whether the request URL matched any of its supported handlers. On unrelated requests that reached this script, the complete response JSON was parsed and later serialized unchanged despite no applicable cleanup branch.

## Change

- Add a single supported-route gate before `JSON.parse(rsp_body)`.
- Keep the allowlist synchronized with all 21 existing URL match patterns, including both image-feed aliases and both comment-list aliases.
- Return `$done({})` for unsupported URLs without parsing or rewriting their response body.
- Leave all existing supported route handlers, their ordering, response mutations, cache operations and final serialization unchanged.

## Validation

Node VM regression tests assert that unsupported requests skip the response-body parse entirely, supported requests parse the body exactly once, and the gate includes every existing route matcher. Existing V4 feed, image-feed, comment, cache and video-save behavior tests remain in place.

This removes a full JSON parse for unsupported requests that invoke the script. It does not claim an improvement for requests that do not invoke the script, nor a measured device battery or thermal change.
