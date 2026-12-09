# Phase 12 · Batch 4 · Fliggy lazy response serialization

- Date: 2026-12-09
- Baseline main commit: `5753345b81b4f402f29add7ecf7e79063d48ee0a`
- Scope: local `scripts/fliggy/Fliggy.js`; no matcher, Body flag, Rule, Rewrite or MITM change.

## Evidence

The generated plugin has one Body-enabled Fliggy response trigger covering the six reviewed Fliggy API families. All supported branches parse the response body, so the trigger remains Body-enabled.

Before this batch, the script always ran `JSON.stringify(j)`, UTF-8 encoding and Base64 encoding after dispatch, even when a branch found nothing to remove. For example, a badge response whose `badgeDTOList` was already empty and a hotword response whose `data` was already an empty array were rewritten despite having no data change. The recursive third-screen title filter and DSL pruning helper also returned the original object rather than reporting whether they actually removed anything.

## Change

- `removeByTitle` now returns a boolean indicating whether a matching title was actually removed.
- `pruneDsl` now returns whether its existing module-pruning branch removed any module. Existing key matching, word matching, hierarchy cleanup and data-source cleanup are unchanged.
- The route dispatcher accumulates a `modified` signal. The splash-strategy branch remains unconditionally modified; badge and hotword branches avoid rewriting values that are already empty; third-screen and DSL branches only mark a response as changed when their helper reports a removal.
- Final JSON serialization, UTF-8 conversion and Base64 encoding run only when `modified` is true. Otherwise the script calls `$done({})`, leaving the original response untouched.

This is a response-processing optimization, not a Body-stage reduction: all six supported API families continue to use the existing Body-enabled matcher because their handlers inspect the response payload.

## Regression coverage

A Node VM harness supplies the Loon `$request`, `$response` and `$done` globals and instruments `JSON.stringify` calls. Tests cover unchanged and changed badge data, unchanged and changed hotword data, third-screen title removal/no-op, DSL module plus hierarchy cleanup, and splash-strategy replacement. The no-op badge and hotword paths must perform zero JSON serializations; the no-op DSL path performs only its candidate check and must not serialize the full response.

## Cost impact and limits

The optimization avoids a full response serialization and subsequent UTF-8/Base64 round-trip for supported Fliggy responses on which no target data changes. It does not eliminate the required initial JSON parse, reduce the Body-enabled trigger count, or change any filtering rule. The expected generated plugin counts remain Rule 723, Rewrite 2,315, Script 326 and MITM hostname 1,210. This is structural evidence only; no device CPU, memory, battery or temperature percentage is claimed.
