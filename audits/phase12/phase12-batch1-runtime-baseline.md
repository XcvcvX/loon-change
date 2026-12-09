# Phase 12 · Batch 1 · Single-plugin baseline and HTTP body audit

- Date: 2026-12-09
- Baseline branch: `main`
- Baseline commit: `07e6dfaaa520c88867e8fcc69a6db94630d6f1c4`
- Scope: strategy documentation and read-only baseline audit; no production filtering rule or MITM hostname was removed in this batch.

## Decision

Keep `allAdRewrite.plugin` as the single default distribution artifact. The project must accommodate a changing app set without asking users to manage dozens of individual plugins. Adding an app should flow through source mapping, merge, semantic deduplication, provenance, validation and regression tests. Plugin count is not a runtime-performance metric; the previous multi-plugin setup materially increased duplicate Rule / Rewrite / MITM entries, so splitting is not a goal by itself.

## Baseline

| Section / metric | Count |
|---|---:|
| Rule | 723 |
| Rewrite | 2,315 |
| Script | 324 |
| MITM hostname entries | 1,210 |
| Unique remote script URLs | 136 |
| Script triggers with `requires_body=true` | 302 |
| Response Script triggers with `requires_body=true` | 294 |
| Request Script triggers with `requires_body=true` | 8 |

The 302 figure is a count of configured triggers, not a count of executed scripts, buffered responses, or requests per session.

Loon Script v2 independently selects at most one Request Script per request and one Response Script per response, using the first complete match in final configuration order. When `requires_body=true`, the corresponding HTTP script waits for the complete request or response body; otherwise it can run at the header stage. See the official [Script v2 documentation](https://nsloon.app/docs/Script/script_v2/) and [Script API documentation](https://nsloon.app/docs/Script/script_api/).

## First source-code verification

A source-to-trigger mapping identified 123 body-enabled trigger entries that reference 24 JavaScript files maintained in this repository. All 24 files were checked for body accessors; each contains request or response body access code. This group is **not** a candidate for blanket `requires_body=false` conversion.

The remaining 179 body-enabled trigger entries point to scripts outside the repository's local JavaScript set. Their source behavior has not yet been verified in this batch. They remain unchanged until their exact upstream content or pinned dependency is inspected.

## Changes made in this batch

1. Documented the single-comprehensive-plugin distribution strategy and long-term runtime-cost priorities in the repository README.
2. Extended `tools/runtime_performance_audit.py` to report Request Script body candidates separately from Response Script candidates. Previously the audit exposed response candidates but omitted a matching per-request breakdown.
3. Added unit-test coverage for both legacy `http-request` and Script v2 `request if` forms with `requires-body` / `requires_body`.
4. Left all production Rule, Rewrite, Script actions and MITM hostnames unchanged. No body flags were removed without evidence.

## Next audit steps

- Inspect the 179 externally sourced Body-enabled triggers against the exact script version or pinned upstream commit; classify body access as required, not required, uncertain, or runtime-path-dependent.
- Review Request / Response trigger order and first-match shadowing across merged sources; only remove a trigger where the selected behavior is provably redundant.
- Build a reliable HTTPS Rewrite / Script-to-MITM hostname reference map; report orphan candidates without deleting them automatically.
- Continue exact matcher + action analysis for Rewrite; never de-duplicate different actions solely because their matcher is equal.

## Evidence limits

This batch establishes configuration counts and source-code access patterns. It does not establish per-app request frequency, device CPU time, peak memory, battery impact, thermal impact, or a numerical performance improvement. Such claims require controlled Loon-on-iPhone measurements.
