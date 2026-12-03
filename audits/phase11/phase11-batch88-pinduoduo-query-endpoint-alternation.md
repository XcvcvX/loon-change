# Phase 11 · Batch 88 · Pinduoduo seven-query endpoint matcher alternation

## Scope

Reduce repeated URL matcher evaluation in the Pinduoduo request rewrite group without changing the endpoint set or reject behavior.

## Finding

The reviewed Pinduoduo query matcher group contained seven separate anchored request rules. Each rule used the same HTTPS host prefix and the same `reject_dict(200)` action, differing only by endpoint path. This required the rule engine to evaluate up to seven independent regex matchers for requests in that group.

## Change

- Replace the seven reviewed rules with one anchored host matcher containing a non-capturing alternation of the same seven endpoint paths.
- Keep the shared action `reject_dict(200)` and case-insensitive option unchanged.
- Preserve the path-prefix semantics of each original rule, including paths with query strings or suffixes.
- Keep unrelated Pinduoduo request, response, splash, marketing, and MRK rules unchanged.
- Update the Pinduoduo optimizer so source synchronization recreates the consolidated rule, with fail-closed inventory checks and idempotence validation.
- Extend the manifest to require the consolidated matcher and reject all seven superseded rules.

## Validation

- Tests compare the combined regex result against the union of the seven former regexes across positive paths, query strings, suffixes, and negative host/path examples.
- Tests verify the generated plugin contains exactly one consolidated rule, no legacy per-endpoint matchers, and remains idempotent.
- Repository PR and upstream synchronization workflows remain the final merge gates.

## Expected effect

For requests reaching this matcher group, reduce seven independent URL-regex evaluations to one combined regex evaluation. No device-level latency, CPU, temperature, or battery benchmark is claimed.
