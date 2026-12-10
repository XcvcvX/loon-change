# Phase 12 · Batch 5 · Weibo detail/video/topic lazy serialization

- Date: 2026-12-10
- Baseline branch: main
- Baseline commit: 18d2d73b856fc8c4ad9ce0fd68729654df8b9808
- Scope: scripts/weibo/weibo-rstore.js and its source optimizer / regression tests. No Script matcher, Body flag, Rule, Rewrite or MITM change.

## Evidence

The three existing response branches previously inherited the script-level modified default (true on all ordinary routes other than the cardlist and comment routes). They did not reset it or set their own mutation signals:

- /2/statuses/show removes feed decorations, product-window fields, comment summaries, semantic-brand metadata, reward information and vote metadata.
- /2/video/tiny_stream_video_list empties statuses and tab_list when either has content.
- /2/!/huati/discovery_home_bottom_channels removes button_configs and filters the channel_list entry titled 广场.

Consequently, a clean detail response with none of those fields, an already-empty video response, or a topic-channel response with no button config and no target channel item still reached the shared JSON.stringify(obj) call. These routes can carry sizable nested response objects; the unnecessary operation is the full-response serialization and the replacement body, not the initial JSON parse.

## Change

- Each of the three route branches now resets modified = false before its existing cleanup logic.
- removeFeedAd marks common_struct, comment_summary and semantic_brand_params deletion as a real change. Existing avatar and vote-info helpers already report their deletions.
- /2/statuses/show marks deletion of reward_info.
- /2/video/tiny_stream_video_list marks each statuses / tab_list replacement only when that array was non-empty.
- The topic-channel branch marks button_configs deletion; its in-place array compactor already marks the response only when the array length changes.
- The optimizer is idempotent and validates all three route markers, reset points and mutation signals. Missing or partially applied source structure fails closed.

All existing URL checks, deletion conditions, retained response fields, and filtering order remain unchanged. The Response Script still reads and parses the response body once; no Body-enabled trigger is removed or broadened.

## Regression coverage

Node VM tests instrument JSON.parse and JSON.stringify and cover a clean and dirty payload for each of the three routes:

| Route | No-op expectation | Dirty expectation |
|---|---|---|
| status detail | 1 parse, 0 stringify, $done({}) | target metadata removed, 1 stringify |
| tiny video list | 1 parse, 0 stringify, $done({}) | both arrays emptied, 1 stringify |
| topic bottom channels | 1 parse, 0 stringify, $done({}) | button config removed and 广场 filtered, 1 stringify |

A separate optimizer regression checks idempotence and rejects missing route markers or mutation-tracking statements.

## Cost impact and limits

The structural saving is one whole-response JSON.stringify and response-body replacement avoided for each matching response that requires no cleanup. Changed responses still serialize once. The initial JSON.parse and Response Script Body wait are unchanged. No numeric CPU, memory, battery or temperature improvement is claimed; those require controlled Loon-on-iPhone measurements.
