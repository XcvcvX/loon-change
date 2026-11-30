# RRTV cached substring route dispatch

## Scope

The RRTV response handler dispatched across eight supported endpoints using eight regular-expression objects and repeated RegExp.test calls against the request URL.

## Change

- Cache the request URL once per invocation.
- Replace eight simple path/query regular expressions with literal substring constants and String.includes checks.
- Preserve endpoint match strings, dispatch order, response transformations, and all nine plugin triggers.
- Update the upstream generator, runtime tests, and optimization invariants.

## Validation

The existing RRTV Node VM suite covers homepage filtering, ad-list clearing, playback flag rewriting, user profile/level routes, and unmatched requests. New assertions require all eight route checks to use the cached URL and reject the old RegExp.test dispatch.

## Expected effect

Reduces regular-expression matching and repeated request URL access on each RRTV response. This is a small dispatch-path reduction, not a claim of measured device battery or thermal gains.
