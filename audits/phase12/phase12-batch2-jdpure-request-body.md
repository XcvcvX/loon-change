# Phase 12 · Batch 2 · JDPure request-body scope reduction

- Date: 2026-12-09
- Baseline: Phase 12 Batch 1; generated `allAdRewrite.plugin` at main commit `07e6dfaaa520c88867e8fcc69a6db94630d6f1c4`
- Scope: narrow one Request Script's Body-enabled matcher without removing JDPure functionality or changing Rule / Rewrite / MITM.

## Evidence

The eight Request Script triggers configured with `requires_body=true` were mapped to their exact source files and body accessors.

- Seven triggers genuinely consume request payload bytes: Cotti and Yunda parse `$request.body`; 12306 parses `$request.body`; YouTube request handlers consume request Body / binary BodyBytes; Maasea YouTube initplayback reads `request.bodyBytes`. These seven remain unchanged.
- The JDPure trigger was broader than its Body dependency. In the pinned JDPure v17 source, the local settings handler reads `$request.body` only inside the branch requiring both `POST` and a URL containing `/jdpure/save` (source lines 596–604). The settings-page rendering and reset branches do not access Request Body (lines 606 onward).

## Change

The previous broad Body-enabled matcher:

- `^https?://pro.m.jd.com/jdpure/` with `requires_body=true`

is now emitted as two ordered Request Script entries:

1. **Body stage:** only `POST /jdpure/save`, with `requires_body=true`.
2. **Header stage:** the broader `/jdpure/` page handler, with no Body requirement, placed immediately after the specific save trigger.

Both invoke the same pinned JDPure v17 script with the same user arguments. The save branch still receives its request body and persists the local settings as before. Settings display, reset and other local-page routes can be handled from request headers without waiting for a body.

The local override generator also migrates the previous broad Body-enabled line to the two new entries, detects partial / duplicate trigger inventories, and is idempotent after migration.

## Validation

- Added a regression test for the exact POST + `/jdpure/save` Body matcher and the header-only fallback.
- Added a migration and idempotence test for the previous broad trigger.
- Updated the checked-in snapshot test to expect one migration followed by a no-op second pass.
- Full PR `pull-request-check` and `sync` workflows passed on the PR head containing this change (run `48216116539`).

## Cost impact and limits

- The configured count of `requires_body=true` remains 302 because the one necessary POST save handler still requires its body.
- The Script section is expected to increase from 324 to 325 entries after the next main-branch generated artifact is published, because the old broad matcher is replaced by two narrower entries.
- The measurable structural improvement is narrower Body waiting: requests to settings, reset and other `/jdpure/` routes no longer match the Body-enabled trigger. No percentage of CPU, RAM, battery or temperature reduction is claimed; device-side measurement is still required.
- No Rule, Rewrite action or MITM hostname was changed in this batch.