# Phase 11 batch 74 — Weibo preload array reference and length cache

## Finding

The Weibo R-Store handler still used iterator-based loops in three response branches: app-icon list normalization, splash-ad preload payloads, and cached splash-ad payloads. Each loop depended on a repeated nested property path or the array iterator's live length checks after a separate positive-length guard.

## Change

- Cache the app-icon list reference and its initial array length, then use an indexed loop.
- Cache the preload ads array and its initial length; reuse the same reference for the optional creatives array.
- Cache the cached-ad array and its initial length.
- Keep the existing route dispatch, truthy `cardType` condition, splash timestamps/counters, mutation order, and lazy response serialization unchanged.
- Extend the reproducible Weibo optimizer, optimization invariants, and Node runtime tests.

## Validation

The runtime test wraps each response array in a Proxy. It asserts exactly one `length` read per traversed array, zero iterator requests, and unchanged mutation results for all three routes. The optimizer must be idempotent and fail closed when the cached-length structure is damaged.

## Validation limits

This proves bounded property access and output behavior under the Node harness. It does not establish measured iPhone CPU time, energy use, memory, heat, or end-to-end latency.
