# Phase 11 batch 55 — SMZDM pre-parse supported-route gate

## Finding

The SMZDM response handler parsed every non-empty response body before checking whether the request URL matched one of its cleanup handlers. Multiple response triggers on the SMZDM host mean unrelated responses could enter the script and incur a full JSON parse before falling through unchanged.

## Change

- Add a single supported-route gate before `JSON.parse(body)`.
- Cover every top-level handler branch: VIP, utility update/loading, home list/homepage API, publish bubble, app home, detail related module, ranking/search list, and hot search tags.
- Return `$done({})` for unsupported URLs without parsing or serializing the response body.
- Keep every supported route handler, cleanup condition, in-place compaction operation, and lazy serialization behavior unchanged.
- Extend the reproducible optimizer so the route gate is regenerated idempotently and fails closed if its route inventory or insertion anchor drifts.

## Validation

Node VM tests instrument `JSON.parse` and `JSON.stringify`: unsupported routes perform zero parses and zero serializations; a supported VIP route performs exactly one parse and no serialization when unchanged. Static checks verify the gate precedes parsing and includes all top-level handler routes. Existing SMZDM behavior fixtures remain in place.

## Validation boundary

This establishes avoided parsing work for unrelated responses. It does not claim measured iPhone CPU, battery, latency, or thermal improvements.
