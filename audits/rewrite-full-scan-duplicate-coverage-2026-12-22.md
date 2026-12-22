# Full Rewrite duplicate-hit and coverage audit (2026-12-22)

Base main commit: `bcfab40a35baf3eebae2abd18c16659f25f2dc34`  
Source: main sync run `51003810080`, deep-audit artifact and rule-provenance artifact.

## Scope and completeness

The generated production plugin was scanned after the 2026-12-22 upstream sync.

| Metric | Result |
|---|---:|
| Rewrite entries enumerated | 2,198 |
| Rewrite entries parsed | 2,198 |
| Unparsed entries | 0 |
| Rules included in overlap analysis | 2,195 |
| Safe URL samples | 10,640 |
| Generated matcher witnesses | 10,700 |
| Rules with multiple witnesses | 893 |
| Overlap candidate groups / pair proofs | 73 |
| Proven-empty negative-lookahead entries, inactive in production | 11 |
| Nested-quantifier entries left for manual review | 3 |

The overlap pass uses all available unique safe URL samples (no sample cap). Each candidate pair receives a full matcher-language containment proof over the configured `RFC3986_ASCII_URI_SUPERSET` proof domain. A witness demonstrates an intersection, not redundancy.

## Exact duplicate and coverage findings

The normalized matcher audit found exactly one same-matcher group:

- Rewrite lines 1587 and 1590
- Matcher: `^https?://mime\.baidu\.com/v\d/start_screen_ads/list`
- Actions: `reject(404)` and `reject-dict` (canonical `reject_dict(200)`)
- Classification: same matcher with action variants
- Safe deletion: **no**

This is an action conflict, not an exact duplicate. The two actions are not semantically equivalent; neither line is removed automatically.

The other exact-duplicate/coverage checks returned:

| Check | Findings |
|---|---:|
| Exact duplicate matcher groups | 0 |
| Exact duplicate action groups | 0 |
| Duplicate JSON deletion paths | 0 |
| Duplicate matcher groups with same action | 0 |
| Broad matcher candidates | 0 |
| Conservative literal-prefix coverage candidates | 0 |
| Unknown Rewrite actions | 0 |
| Unparsed Rewrite entries | 0 |

## Full overlap proof results

| Relation | Pairs |
|---|---:|
| Equivalent matcher languages | 1 |
| Left matcher is a subset | 7 |
| Right matcher is a subset | 17 |
| Partial intersection without containment | 48 |
| Total | 73 |

Additional dimensions:

- Same Rewrite phase: 65 pairs.
- Different phases: 8 pairs.
- Canonically equivalent actions: 24 pairs.
- Different or unknown actions: 49 pairs.
- Safe-to-dedupe pairs: **0**.

No partial-intersection pair is deleted merely because a common URL witness exists. No contained matcher is narrowed when its action differs from the broader rule. Request/response phase boundaries remain protected.

## Cross-plugin and source-provenance checks

The current provenance index contains 2,198 Rewrite records. The mapped source feeds include R-Store base, Romeo App/general, Amap, Fliggy, targeted Xianyu/JD additions, Spotify, and local transformation overrides. Provenance is used to distinguish upstream duplicates from local post-merge transformations; an output line with no direct upstream mapping is not treated as evidence of a second upstream copy.

The 73-pair proof set remains the authoritative list of witnessed intersections for this snapshot. The previously documented cross-source combinations remain review candidates, but the current full scan produces no new safe deletion or scope-narrowing candidate. A same-host overlap across sources is not enough: phase, full language containment, and action equivalence must all agree.

## Decision

- No production Rewrite line changed in this audit.
- The Baidu start-screen matcher/action conflict is retained and explicitly flagged.
- No broad rule was narrowed based on partial overlap.
- The three nested-quantifier matchers remain unproven and retained.
- The 11 proven-empty negative-lookahead entries remain absent from the active Rewrite set.
- No Pinduoduo IP-CIDR/IP-CIDR6 REJECT rule was added or restored.

This audit is static analysis of the generated plugin and source provenance. It does not claim an on-device Loon runtime test.
