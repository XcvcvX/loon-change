# Phase 12 · Batch 20 · Runtime Script / MITM contract audit

- Date: 2026-12-23
- Baseline commit: `a1f761bc74c8d33e64de73accfd5fdfe613ea0f3`
- Scope: fail-closed configuration contracts plus read-only runtime-cost inventory. No app filtering action or MITM hostname is removed by this batch.

## Checks added

1. **Script assets:** resolve every local repository raw-script URL against the current checkout; missing files and path traversal fail CI.
2. **Argument wiring:** validate modern `argument={name1,name2}`, legacy placeholder lists, JSON-like argument strings and enable-variable references against declarations in [Argument].
3. **Cross-App ownership:** require the reviewed local JavaScript owners currently wired into the aggregate plugin. A future retirement must explicitly update the inventory and its regression suite.
4. **URL/MITM relationship:** extract provable HTTPS host candidates from Script and Rewrite matchers and compare them with positive/negative MITM declarations. Known intentional exclusions are honored. Complex patterns remain explicit unparsed candidates.
5. **Runtime cost candidates:** report exact duplicate Script triggers, identical URL matchers routed to multiple script URLs, same-scope repeated JSON.parse expressions, repeated direct request/response body access, generic triggers, wildcard MITM declarations and unreferenced MITM candidates.
6. **CI hygiene:** remove a duplicated Xingjiu JavaScript syntax-check step; invoke the new contract audit against the final generated plugin and upload its JSON/Markdown reports with the existing audit artifact.

## CI failure policy

The audit fails only for provable contract breakage: a missing local script file, an undefined Argument, an identical duplicate Script trigger, or a missing reviewed cross-App local handler. A matcher shared by different scripts, uncovered complex host patterns, unreferenced MITM entries and wildcard scopes are reported for review, not automatically deleted. This avoids changing Loon first-match behavior or SSL-pinning/business-host exclusions based on approximate static matching.

## Performance interpretation

The report makes configured overlap and source-level repeat candidates visible; it does not treat configured trigger counts as execution counts. Repeated body/property access and JSON parsing are measured within the same JavaScript brace scope. The checks do not claim device-side CPU, battery, memory, temperature or latency improvements.

## Validation boundary

PR and production-sync test suites own the new unit tests. The production sync runs the contract audit on the final temporary build before publishing the aggregate plugin. Script v2 syntax, plugin structure, optimization invariants and existing app-specific tests remain active; the new checker supplements rather than replaces them.
