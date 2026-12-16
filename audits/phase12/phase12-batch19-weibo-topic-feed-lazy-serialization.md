# Phase 12 · Batch 19 · Weibo topic-feed lazy response serialization

- Date: 2026-12-16
- Baseline commit: 9d9f7049262ec7e20f27aca894497104f429efb5
- Scope: `scripts/weibo/weibo-rstore.js`, `tools/optimize_weibo_rstore.py`, and Weibo Node VM regression tests.
- No Rule, Rewrite, Script matcher, `requires-body`, MITM hostname, or upstream source behavior changes.

## Evidence

The `/2/statuses/container_timeline_topic` response route inherited the script-level `modified = true` default. Even when the topic-feed response contained no removable or normalizable content, it still reached the shared root `JSON.stringify(obj)` and replaced the response body.

The route also had several mutations that were not individually reported to the shared `modified` flag. The previous always-serialize behavior masked those missing mutation signals. A safe lazy-serialization change therefore must both initialize the route as clean and account for every existing mutation.

## Changes

- Reset `modified = false` at the start of the topic-feed route.
- Mark deletion of `header.data.follow_guide_info`, the “新人导师” title, nested `common_struct`, and `style.topHover`.
- Mark replacement of the `tab_search_input` hotwords list.
- Mark nested group-array and outer item-array compaction only when their lengths actually change.
- Avoid writing either array's `length` property when no items were removed.
- Add an idempotent, fail-closed optimizer pass so scheduled upstream regeneration preserves the change.

## Regression coverage

Node VM tests verify:
- Clean topic-feed response: one JSON parse, zero root serializations, and `$done({})`.
- Dirty response: exactly one root serialization and preservation of all existing cleanup behavior.
- Follow-guide, title, hotword, nested-group, common-struct, top-hover, and outer-array mutations are all retained.
- Optimizer idempotence and rejection of partially applied mutation tracking.

## Cost impact and limits

For matching topic-feed responses that need no cleanup, the structural saving is one complete response JSON serialization and response-body replacement. The response body still must be read and parsed once. No reduction in Body wait or JSON parsing is claimed, and no device-side CPU, battery, memory, or temperature percentage is asserted without controlled Loon/iPhone measurements.
