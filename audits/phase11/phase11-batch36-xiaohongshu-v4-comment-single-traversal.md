# Phase 11 batch 36 — Xiaohongshu v4 comment and red-id single traversal

## Finding

The v4 comment-list and sub-comment response routes first walked the complete response subtree to move `red_id` into `fmz200`. After that full walk, a second pass visited every top-level comment, its picture list, each sub-comment and its pictures, and the top-level comment video list to normalize comment types and extract compact live-photo/video cache entries.

Those passes touched the same potentially large comment object graph and repeated array iteration.

## Change

- Fuse comment-type normalization and cache extraction into the existing iterative `red_id` traversal.
- Add specialized cursor frames for the root comments, top-level pictures, sub-comments, sub-comment pictures and top-level videos arrays. Each frame snapshots its source array length and reads each entry once.
- Preserve the exact extraction ordering: top-level comment pictures, its sub-comment pictures in order, then that comment's videos, before advancing to the next top-level comment.
- Preserve the first top-level comment's `note_id` as the video-cache note ID, the compact cache schemas, stream selection, video parse error handling and stable red-id conversion.
- Retain the previous path as a fallback for non-array `comments` payloads.
- Add Proxy-backed array read counters, Node VM behavior regressions, manifest invariants and this phase audit.

## Validation boundary

Regression coverage verifies red-id conversion at the root/comment/sub-comment/picture/video levels; comment type normalization; live-photo and video cache contents, ordering and note IDs; and one length read plus one indexed item read per visited comment-related array entry. This is a deterministic operation-count and behavior check, not an iPhone CPU, battery, thermal or latency benchmark.
