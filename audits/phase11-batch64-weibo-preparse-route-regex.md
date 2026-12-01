# Phase 11 batch 64 — Weibo pre-parse supported-route regex matcher

## Finding

The Weibo response script checks 37 supported URL substrings in a chained `url.includes(...)` expression before parsing JSON. This gate runs for each response reaching the script, including unrelated responses that should exit without parsing. It preserves the correct parse fast-exit, but performs a sequence of up to 37 separate substring checks.

## Change

- Replace the 37-call boolean chain with one non-global regular-expression test over the same literal substrings.
- Keep all 37 patterns and their substring semantics, including generic matches such as `finder` and `container_timeline`.
- Keep downstream route dispatch, response parsing, filtering predicates, mutation order, and serialization unchanged.
- Make the optimizer verify the route inventory on both initial generation and subsequent idempotent runs; a newly added or removed upstream URL route fails closed.
- Add Node-based equivalence fixtures covering each route as a raw substring, URL path, prefixed/suffixed string, query value, and non-matching routes.

## Validation boundary

The route matcher now makes one regex test call instead of a chain of up to 37 `String.includes` calls. The regression test verifies semantic parity against the previous substring matcher. This is a source-level reduction in matcher invocations, not a device-side CPU, battery, latency, memory, or thermal benchmark. Full CI is required before merge.
