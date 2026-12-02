# Phase 11 batch 72 — Xiaohongshu V4 image traversal array-length snapshot

## Finding

The V4 image-feed enhancer uses an explicit depth-first stack to traverse the original image-list graph and nested arrays. Its array-frame loop compared the cursor with the current array length on every iteration, including the terminating check. Large image payloads therefore repeated the same length property read for every item in each visited array.

## Change

- Snapshot each array's length when its traversal frame is created, including the root image list and nested child arrays.
- Compare the frame cursor against the cached length instead of resolving the array length on every iteration.
- Leave object-key traversal, property order, depth-first order, live-photo extraction scope, image URL rewriting, and original-quality first-match behavior unchanged.
- Add Proxy-backed runtime coverage that counts array-length reads across root, nested, and deeper arrays and validates transformed image URLs.
- Add a manifest invariant so the cached-frame implementation remains explicit.

## Validation boundary

The runtime test verifies one length read per traversed array frame and checks that the same image URLs are rewritten. This is a deterministic property-access count and functional regression test; it does not claim measured iPhone CPU, battery, thermal, or latency gains.

The shared optimization manifest is updated at the repository root; the legacy `tests/optimization_invariants.json` symlink remains intact.
