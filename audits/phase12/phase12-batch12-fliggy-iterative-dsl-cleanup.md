# Phase 12 · Batch 12 — Fliggy iterative DSL cleanup

- Date: 2026-12-10
- Baseline: `0a306156848012a7b9fc0cf27361c60ac593e07a`
- Runtime asset: `scripts/fliggy/Fliggy.js`
- Fixed upstream snapshot: `xingjiu29/Fliggy@b070bea699bd9e95ee8f6c23fa56fbfc1830a396`
- Routes: `ssif.pattern.home`, `guide.pattern.route`, and `thirdscreen.get`
- Scope: local runtime implementation only; no source pin, trigger, Body, MITM, Rewrite, or matcher changes.

## Findings

On the DSL routes, `hasBlockWord` serialized every candidate subtree to a temporary JSON string before scanning its contents. The hierarchy cleanup allocated a replacement array with `filter` for each array whenever any DSL entry was removed, even if that individual array contained no removed IDs. It also used `Object.keys().forEach` for the map, hierarchy, and data-source objects.

The detail-page title cleaner recursively walked the response with a fresh `Object.keys` array and callback per object, and removed matching array members with repeated `splice`.

## Changes

- Keyword detection now scans parsed object keys and string values through a reusable explicit stack and one precompiled alternation regex. It no longer serializes each candidate subtree.
- DSL object traversal uses own-property `for...in` loops. Removed-key membership uses a null-prototype lookup object, avoiding repeated linear `removed.indexOf` checks.
- Hierarchy ID lists are compacted in place with a write cursor and truncated only when an ID was actually removed. Already-clean lists keep their reference and incur no element or length writes.
- Detail-page title cleanup uses an explicit object stack and stable in-place array compaction. It avoids recursive calls, `Object.keys` key arrays, callback iteration, and repeated `splice` shifts while preserving retained-item order.

## Verification

- The no-op DSL case now performs zero calls to `JSON.stringify` for candidate inspection and still returns the original response.
- Changed DSL cases perform only one final response JSON serialization; final Base64/UTF-8 encoding still occurs once when the response is modified.
- Regression covers keyword hits in nested object keys and string values, hierarchy list write counts/reference preservation, and title removal from nested arrays.
- Guarded runtime cases replace `Object.keys`, `Array.prototype.filter`, `forEach`, and `splice` with throwing implementations.
- Shared optimization invariants require the new markers and forbid the previous allocation-heavy patterns.

## Performance boundary

This structurally removes per-candidate JSON serialization strings, avoids hierarchy replacement-array allocation, and replaces repeated splice/recursive traversal with a linear stack walk. It does not avoid parsing the incoming Fliggy response. No iPhone/Loon device benchmark was run; no CPU, battery, or temperature percentage improvement is claimed.
