# Phase 11 · Batch 98 · Meituan route-scoped response helpers

## Finding

The consolidated Meituan response script selected the Linglong image path and a supported JSON route before doing useful work, but all image and JSON cleanup helpers were still declared at IIFE scope. Every invocation therefore created the JSON handlers even for Linglong image requests and unrelated URLs; every supported JSON response also initialized handlers for the other routes.

## Change

- Move the three Linglong-only helpers behind the existing image-host gate.
- Keep the mini-program cleaner inside its own route branch.
- Initialize the shared JSON object predicate only after a supported non-image JSON response is parsed.
- Initialize each JSON cleanup handler only in its consuming route branch; the shared area cleaner is limited to shopping-cart and startup-picture routes.
- Preserve route matching, payload predicates, in-place compaction, mutation behavior, and lazy response serialization.

## Verification

- Node VM instrumentation counts each helper initializer and verifies all nine JSON routes create only their selected cleaner (plus the shared object predicate where needed).
- Linglong image requests create only image helpers; unrelated routes create no cleanup helpers and perform no JSON parse.
- Existing functional tests cover cleanup output, ordering, parse/stringify counts, AI-skill handling, nested arrays, and route dispatch.
- Optimization invariants reject regression to IIFE-scope helper declarations.

## Expected effect and boundary

Non-Meituan URLs and Linglong image requests no longer initialize JSON cleanup handlers. A supported JSON request initializes only its selected route cleaner instead of all route cleaners. This is deterministic function-initialization validation, not a device-side CPU, memory, battery, thermal, or latency benchmark.
