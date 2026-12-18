# Archived Pinduoduo filter snapshot

- Original source path: `Modules/Loon/ishowshu/pdd-filter.lpx`
- Original repository: `https://github.com/ifflagged/Romeo`
- Pinned source commit: `21af8b052d662595200ada0e8c11475de3d9f7f0`
- Original upstream lineage: AOOMEE `pdd-filter.lpx` (the original AOOMEE Loon repository is no longer available)
- Archived file: `pdd-filter.lpx`
- SHA-1 Git blob: `41d6f064d803367ee3ebf094d8b6457410157758`
- Contents: 87 `IP-CIDR ... REJECT,no-resolve` rules plus the original Pinduoduo domain rules and plugin header.

This snapshot is retained unchanged for rollback and audit. The current test change removes all 87 IP-CIDR rejects from the generated plugin while preserving the domain rules and unrelated Pinduoduo Rewrite/Script handling.
