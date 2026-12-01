# Phase 11 batch 61: Weibo topic timeline item reference cache

## Scope

Optimize only `/2/statuses/container_timeline_topic` item dispatch. The feed loop previously read `item.category` up to three times and repeatedly fetched `item.data` for feed cleanup; card filtering fetched `item.data.card_type` up to three times.

## Changes

- Cache each item's category once before branch dispatch.
- Read feed/card `data` lazily inside the matching branch, avoiding extra work for group and unrelated items.
- Cache card `card_type` once before evaluating the existing three-value exclusion list.
- Preserve group handling, nested group cleanup, ad predicates, title cleanup, filtering order, and in-place compaction.

## Validation

- Optimizer is idempotent and fails closed if the expected route structure drifts.
- Runtime fixtures verify feed/card/group behavior and preserve ordering.
- A Node Proxy regression test counts category/data/card-type getters and requires exactly one read per applicable item.
- Full CI must pass before merge. No device-side CPU, battery, or thermal benchmark is claimed.
