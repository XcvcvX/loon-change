# Phase 11 batch 38 — Weibo status-extend in-place menu compaction

## Finding

The Weibo R-Store `/2/statuses/extend` response branch ran on each matching response with two avoidable allocation patterns:

- It created a 12-key temporary array and a `forEach` callback only to delete those fixed properties from the response object.
- It built a second full `newActions` array to keep allowed menu actions, while calling `unshift` for `mblog_menus_copy_url`. Multiple copy actions therefore caused repeated front-insertion work and copied every retained action into a new array.

## Change

- Replace the fixed-key array and callback with direct property deletions.
- Reuse `custom_action_list` and compact allowed ordinary actions in place with one indexed pass.
- Collect only the special copy-URL entries in a lazily allocated small array, then shift the retained ordinary actions once and prepend the special entries in reverse encounter order. This preserves the old `unshift` ordering exactly, including multiple copy-URL entries.
- Keep every other status-extend transformation and menu allow/deny decision unchanged.
- Add a deterministic Node VM regression fixture that checks all fixed deletions, menu filtering, copy-URL ordering, flags, and preservation of the original action-array reference. Add idempotence/fail-closed optimizer tests and manifest invariants.

## Performance boundary

The hot branch no longer allocates the fixed 12-element key list, its callback, or a full output array for all retained menu actions. The only temporary array is created when one or more priority copy-URL entries are present, and its size is limited to those entries. Ordinary retained actions reuse the input array. This is an operation/allocation-structure improvement, not an iPhone CPU, battery, thermal, or latency benchmark.
