# Phase 12 · Batch 18 — Xiaohongshu V4 image-feed callback-free indexed scans

- Baseline: `main` at 2026-12-14 source revision `150bb1d1922a5672d7f9d84bfd06b1a76f561a6f`
- Scope: `scripts/xiaohongshu/xiaohongshu-v4.js`, `/note/imagefeed?` and `/note/feed?` routes
- Trigger URL patterns, response fields, MITM hosts, persistent-store keys, and image enhancement traversal: unchanged.

## Finding

For each note item in an image-feed response, the script used:

- `function_switch.forEach(...)` to enable the `image_download` switch.
- `note_text_press_options.some(...)` to detect an existing `copy` action.

These callback helpers were executed inside the per-note loop. The second scan also needed only a boolean and could stop at the first matching option.

## Change

- Replace the function-switch callback with a cached-length indexed loop.
- Replace the `some` callback with a cached-length indexed loop that exits immediately when `copy` is found.
- Keep the same switch field assignment, copy-option object, array order, and append-only behavior.
- Leave the existing hash-tag compaction and single-pass image/live-photo traversal untouched.
- Add fail-closed source invariants and a Node VM regression that makes `Array.prototype.forEach` and `Array.prototype.some` throw while the image-feed route executes.

## Regression coverage

- Multiple note items with enabled/disabled image switches.
- Existing copy option remains unique and unchanged.
- Missing copy option is appended exactly once.
- Empty option arrays receive one copy option.
- Existing media-save flags retain their target values.
- Callback methods are unavailable during the targeted runtime test, proving this path no longer depends on them.

## Cost boundary

The change removes two callback invocations per note item and avoids allocating callback closures for those scans. The option scan retains early-exit behavior; the indexed version additionally snapshots each array length once. It does not change response parsing, response serialization, request-body handling, or other routes. This is a source-level operation-count improvement, not a measured iPhone CPU, battery, or thermal result.
