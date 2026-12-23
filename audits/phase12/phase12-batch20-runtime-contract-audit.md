# Phase 12 · Batch 20 · Runtime Script / MITM contract audit

- Date: 2026-12-23
- Baseline main commit: \`ee597aefe2b70d5815b9245a08fde15912f04f34\`
- Scope: fail-closed configuration contracts plus read-only runtime-cost inventory. No app filtering action or MITM hostname is removed by this batch.

## Checks added

1. **Script assets:** resolve every local repository raw-script URL against the current checkout; missing files and path traversal fail CI.
2. **Argument wiring:** validate modern \`argument={name1,name2}\`, legacy placeholder lists, JSON-like argument strings and \`enable=\${name}\` references against declarations in [Argument].
3. **Cross-App ownership:** compare the aggregate plugin against the exact active local Script-owner inventory in both directions. The current aggregate has 27 local runtime assets. The shared iQIYI/MangoTV/Youku handler is \`scripts/cntv/cntv.js\`; Xiaohongshu routes use \`scripts/xiaohongshu/xiaohongshu-rstore.js\`. \`scripts/cnftp/cnftp.js\`, \`scripts/xiaohongshu/xiaohongshu.js\` and \`scripts/xiaohongshu/xiaohongshu-v4.js\` are retained source/optimizer snapshots, not additional active Script owners. They must remain present and their tests must remain included in both \`pr-unit\` and \`sync-unit\`. The Fliggy local handler is explicitly included in the active inventory.
4. **URL/MITM relationship:** extract provable HTTPS host candidates from Script and Rewrite matchers and compare them with positive/negative MITM declarations. Known intentional exclusions are honored. Complex patterns remain explicit unparsed candidates. Host-only/root-wide HTTP Script matchers are reported separately from generic maintenance/manual jobs.
5. **Runtime cost candidates:** report exact duplicate Script triggers, duplicate response URL patterns across script handlers, high-fanout script URLs, same-scope repeated JSON.parse expressions, repeated direct request/response body access, broad Script matchers, generic jobs, wildcard MITM declarations and unreferenced MITM candidates.
6. **CI hygiene:** remove a duplicated Xingjiu JavaScript syntax-check step; invoke the new contract audit against the final generated plugin and upload its JSON/Markdown reports with the existing audit artifact.

## CI failure policy

The audit fails only for provable contract breakage: a missing local script file, an undefined Argument, an identical duplicate Script trigger, an active runtime-owner inventory mismatch, a missing source-only regression snapshot, or a required cross-App regression module missing from either CI suite. A matcher shared by different scripts, uncovered host candidates, complex patterns, unreferenced MITM entries and wildcard scopes are reported for review, not automatically deleted. This avoids changing Loon first-match behavior or SSL-pinning/business-host exclusions based on approximate static matching.

## Runtime ownership and cross-App regression

The initial production-build audit exposed a mistake in the first inventory draft: three source/optimizer snapshots were incorrectly treated as active URL-triggered handlers, while the actively used Fliggy handler was absent from the list. The corrected inventory distinguishes active runtime owners from test-only source snapshots. CNFTP/iQIYI/MangoTV/Youku share the active CNTV handler; Xiaohongshu's aggregate route owner is the R-Store script. The original CNFTP and Xiaohongshu source variants stay in the repository for optimizer reproducibility and continue to be guarded by their dedicated test modules. The audit also verifies the relevant CNFTP/CNTV, Xiaohongshu and Xingjiu regression modules are present in both PR and production-sync test suites.

## Performance interpretation

The report makes configured overlap and source-level repeat candidates visible; it does not treat configured trigger counts as execution counts. Repeated body/property access and JSON parsing are measured within the same JavaScript brace scope. Loon's first-match behavior means a duplicate URL pattern routed to different scripts is a selection/ownership risk, not evidence that both scripts execute for one response. Generic jobs are reported separately from HTTP request matchers. No device-side CPU, memory, battery, temperature or latency improvement is claimed.

## Validation boundary

PR and production-sync test suites own the new unit tests. The production sync runs the contract audit on the final temporary build before publishing the aggregate plugin. Script v2 syntax, plugin structure, optimization invariants and existing app-specific tests remain active; the new checker supplements rather than replaces them.
