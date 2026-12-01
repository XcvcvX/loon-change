# Phase 11 batch 67 — Meituan AI-skill single-hit object reset

## Finding

The Meituan `/assistant/getAppClientHornConfig` handler parses a JSON string nested inside the response. Its cleanup previously enumerated every own key in `data.skills`, called `hasOwnProperty` for each key, and deleted every entry individually. The required serialized result is an empty `skills` object while retaining all sibling fields.

## Change

- Keep the existing type checks and nested JSON parse.
- Search only until the first own enumerable skill key is found.
- Replace the populated skills object with `{}` once, then serialize the nested JSON once.
- Preserve the no-op path for an already-empty skills object: it returns without nested or outer serialization.
- Add a Proxy-backed Node VM fixture with 512 skills, checking the result, single object-key enumeration, bounded descriptor reads, and zero per-key deletes.
- Extend the canonical optimization invariants so the old full delete loop cannot return unnoticed.

## Validation boundary

This reduces the script's per-key deletion and ownership-check work when skills are present. The nested JSON still must be parsed and serialized to preserve the string-valued response field. Runtime tests measure traversal/deletion operations, not wall-clock latency or device CPU, battery, thermal, or memory impact.
