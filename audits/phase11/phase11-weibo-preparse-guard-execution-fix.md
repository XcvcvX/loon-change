# Weibo pre-parse guard execution fix

## Finding

The existing R-Store Weibo route preflight called `$done({})` for unmatched URLs but then continued executing the script. A callback invocation is not a JavaScript control-flow statement, so the following `JSON.parse(body)` could still run on unrelated response bodies. The prior runtime test masked this by making its mocked `$done` throw an exception.

## Change

- Scope the response-dispatch body inside the guard's `else` branch.
- Unmatched URLs now call `$done({})` and cannot enter either response parsing branch.
- Update the generator and structural invariants so future upstream refreshes retain the scoped guard.
- Change the Node VM regression harness so `$done` records the callback but does not throw or artificially stop execution.

## Validation

The runtime regression asserts that an unmatched large response performs zero `JSON.parse` and zero `JSON.stringify` calls, while a supported `/2/statuses/show` response still performs one parse and one serialization. The no-throw harness verifies the actual JavaScript control flow rather than simulating early termination.

## Expected effect

Prevents unrelated Weibo responses from being decoded and re-encoded by this script. This reduces avoidable CPU work and temporary object allocation on non-target traffic; it is not a measured device battery or thermal benchmark.
