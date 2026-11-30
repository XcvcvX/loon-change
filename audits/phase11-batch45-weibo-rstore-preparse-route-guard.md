# Phase 11 Batch 45 — Weibo R-Store lazy status-extend menu configuration

## Scope
Move the static status-extend menu allowlist object into the only response route that consumes it.

## Change
- The `itemMenusConfig` object was previously created for every supported Weibo response, although only `/2/statuses/extend` reads it.
- The object is now initialized inside the `/2/statuses/extend` branch immediately before the menu-action compaction.
- All keys, boolean values, action ordering, filtering behavior, and the existing callback-free in-place menu compaction remain unchanged.
- The generator applies the move to fresh upstream source and validates the marker and route boundary on already-optimized source.

## Validation
Static regression checks ensure there is exactly one declaration and that it is scoped to the status-extend branch. Existing Node VM menu-order tests continue to exercise the route's filtering and ordering behavior. This removes one short-lived object allocation from every other supported response; it is not a device-level battery or thermal benchmark.
