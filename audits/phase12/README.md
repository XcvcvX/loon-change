# Phase 12 · Runtime cost optimization

本目录归档 20 份专项审计记录。历史报告仅供追溯；当前行为以主分支脚本、生成器与自动化测试为准。

This phase follows the single-comprehensive-plugin strategy recorded in the repository [README](../../README.md#长期项目方向与运行时性能优化原则).

- [Batch 1 — Single-plugin baseline and HTTP body audit](phase12-batch1-runtime-baseline.md)
- [Batch 2 — JDPure request-body scope reduction](phase12-batch2-jdpure-request-body.md)
- [Batch 3 — Meituan image header-stage routing](phase12-batch3-meituan-image-header-stage.md)
- [Batch 4 — Fliggy lazy response serialization](phase12-batch4-fliggy-lazy-serialization.md)
- [Batch 5 — Weibo detail/video/topic lazy serialization](phase12-batch5-weibo-detail-lazy-serialization.md)
- [Batch 6 — Youku comment lazy serialization](phase12-batch6-youku-comment-lazy-serialization.md)
- [Batch 7 — Xiaohongshu R-Store all-route lazy serialization](phase12-batch7-xiaohongshu-rstore-lazy-serialization.md)
- [Batch 8 — RRTV fixed-field lazy response serialization](phase12-batch8-rrtv-lazy-serialization.md)
- [Batch 9 — Zhihu all-route lazy response serialization](phase12-batch9-zhihu-lazy-serialization.md)
- [Batch 10 — Bilibili splash no-op fixed-field writes](phase12-batch10-bilibili-splash-noop-writes.md)
- [Batch 11 — Bilibili profile VIP no-op scalar writes](phase12-batch11-bilibili-profile-vip-noop-writes.md)
- [Batch 12 — Fliggy iterative DSL cleanup](phase12-batch12-fliggy-iterative-dsl-cleanup.md)
- [Batch 13 — Xiaohongshu duplicate live-photo cache persistence elision](phase12-batch13-xiaohongshu-repeated-cache-write-elision.md)
- [Batch 14 — Weibo push-active lazy serialization](phase12-batch14-weibo-push-active-lazy-serialization.md)
- [Batch 15 — Xiaohongshu V4 video-feed lazy serialization](phase12-batch15-xiaohongshu-v4-lazy-serialization.md)
- [Batch 16 — SMZDM recursive no-op property-write elision](phase12-batch16-smzdm-recursive-write-elision.md)
- [Batch 17 — iQIYI home-feed callback-free indexed traversal](phase12-batch17-cnftp-iqiyi-home-callback-free.md)
- [Batch 18 — Xiaohongshu V4 image-feed callback-free indexed scans](phase12-batch18-xiaohongshu-v4-imagefeed-callback-free-scans.md)
- [Batch 19 — Weibo topic-feed lazy response serialization](phase12-batch19-weibo-topic-feed-lazy-serialization.md)
- [Batch 20 — Runtime Script/MITM contract audit](phase12-batch20-runtime-contract-audit.md)

New batches should record the baseline commit, code or configuration evidence, behavior-preservation tests, structural cost reduction, and any device-side measurement separately.
