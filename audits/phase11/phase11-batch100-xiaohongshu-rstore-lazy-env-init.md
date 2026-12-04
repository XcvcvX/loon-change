# Phase 11 · Batch 100 · Xiaohongshu RStore lazy Env initialization

## Scope

- Runtime: scripts/xiaohongshu/xiaohongshu-rstore.js
- Generator: tools/optimize_xiaohongshu_rstore.py
- Regression coverage: tests/test_xiaohongshu_rstore_performance.py

## Finding

The response script constructed new Env('小红书') before the empty-body fast exit and before its supported-route guard. The Env constructor creates a wrapper object with logging, HTTP, storage, timing, and supporting state. Most response routes do not read or write persistent storage, so they paid this setup cost without using the instance.

## Change

- Replace eager construction with a single lazy getEnv() accessor.
- Migrate every persistent-store access to getEnv().getdata() or getEnv().setdata().
- Keep the same Env object for the whole invocation after its first use.
- Extend the upstream optimizer with an idempotent, fail-closed transformation.
- Add runtime instrumentation to verify that empty-body, unrelated, and storage-free supported routes construct no Env instance, while image-feed and cache-backed routes still initialize one and preserve cache behavior.

## Expected effect

- Empty response body: Env constructions reduced from 1 to 0.
- Unsupported or storage-free routes: Env constructions reduced from 1 to 0.
- Routes that use persistent storage: still create exactly 1 Env instance, on first use.

The count is verified by runtime instrumentation around the Env constructor's Date initialization. This is not a physical-device benchmark and does not quantify battery or temperature changes.
