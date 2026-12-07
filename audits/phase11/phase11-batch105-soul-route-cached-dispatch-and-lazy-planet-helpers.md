# Phase 11 · Batch 105 · Soul cached route dispatch and lazy planet-config helpers

## Scope

- Runtime: `scripts/soul/soul.js`
- Generator: `tools/optimize_soul.py`
- Regression coverage: `tests/test_soul_performance.py`
- Runtime invariant: `optimization_invariants.json`

## Finding

The shared Soul response handler serves nine configured response triggers and checks twelve supported endpoint paths before parsing JSON. After parsing, it rescans the URL to determine whether the response belongs to one of eight data-removal routes, the chat-limit route, or the planet configuration route. Those repeated substring checks do not add coverage beyond the first supported-route classification.

The game-title matcher and the recursive game-card compactor are also declared at script scope, although they are only called from the `/v6/planet/config` branch. Other Soul response routes and unrelated invocations therefore initialize two unused helper functions.

## Change

- Replace the supported-route boolean and later URL rescans with a single ordered route classifier. The twelve original path predicates and their supported-route behavior are retained.
- Reuse the cached route ID for the existing eight data-removal endpoints, `/chat/limitInfo`, and `/v6/planet/config` branches.
- Move the existing title matcher and recursive compactor, unchanged in logic, into the planet-config branch that consumes them.
- Preserve the cross-route `coreCards.style` normalization fallback, including its behavior on the other existing Soul triggers.
- Extend the optimizer with idempotent, fail-closed structural checks, runtime invariants, and Node regression tests that cover helper scope and the existing response cleanup behavior.

## Expected effect

- Supported URL classification is performed once per invocation rather than rechecking route substrings after JSON parsing. The previous worst-case route decision could perform up to 22 `req_url.includes` calls; the cached classifier performs at most 12.
- The two game-card helper functions are created only when the planet-config branch is entered, not for other Soul response routes.
- JSON parsing, mutation order, response serialization, endpoint coverage, and non-planet `coreCards.style` cleanup remain unchanged.

These are source-level execution and function-initialization reductions. CI regression tests verify the code paths and output behavior; this is not a physical-device CPU, memory, battery, temperature, or latency benchmark.
