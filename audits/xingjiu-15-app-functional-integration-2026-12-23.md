# Xingjiu 15-app functional integration status — 2026-12-23

## Scope and approach

This integration completes the remaining independent response handlers identified in the 15-app inventory while retaining the repository's already managed Fliggy, Taobao, Zhihu and Youku/CNTV implementations. It does not wholesale mirror the upstream JavaScript. Rules are kept app- and path-scoped; binary processing is bounded and fails open on unknown layouts.

The table below describes repository coverage, not a claim that every upstream option or every private server response schema has been exhaustively reproduced. Device traffic and account-specific flows still require real-device verification.

## 15-app coverage

| App | Local owner and integration | Arguments | Coverage / caveats |
|---|---|---:|---|
| 航旅纵横 | New `scripts/xingjiu/umetrip-response.js` Protobuf handler | 0 | Handles the recognized native response hierarchy, home section groups, my-page groups and the four known empty-page RPIDs. Body cap 300 KB; unknown/malformed protobuf passes through. The separate existing request-side Umetrip handler is retained. |
| 肯德基 | `scripts/xingjiu/app-response.js` | 6 | Home/bootstrap, feed, ordering, AI welcome, member and calendar response fields. Existing request-side blockers remain authoritative. |
| 挖煤姬 | `scripts/xingjiu/app-response.js` | 6 | RPC-scoped home, notice, category, goods, coupon and hot-search cleanup. |
| 飞猪 | Existing managed `scripts/fliggy/Fliggy.js` + integration tool | Existing | Retains the local six-endpoint response trigger and Alibaba MTOP ownership; shared Taobao MTOP paths are not duplicated. |
| 淘宝 | Existing `scripts/taobao/taobao.js` and local Rewrite consolidation | Existing | Preserved as the canonical MTOP owner for overlapping Taobao/Fliggy/Hema/Damai flows. No new response read was added. |
| 盒马 | New bounded JSON routes in `scripts/xingjiu/app-response.js` | 3 | Covers splash, index/search/my-page, single-scene, tab-feed, channel-feed and no-shop-banner routes. Member-card, toolbar and savings-card controls are separate. The unrelated Taobao trade route and legacy `shyhhema.com` rule are retained. |
| 大麦 | `scripts/xingjiu/app-response.js` | 3 | Home, search, AI page and selected MTOP recommendation fields; request-side rejects continue to own blocked popup endpoints. |
| 山姆会员商店 | `scripts/xingjiu/app-response.js` | 0 | Search prompts, discovery modules and specific popup/ad payloads; host and route matching is limited to the Sam API family. |
| 大众点评 | New `scripts/xingjiu/dianping-response.js` DPObject handler | 6 | AES-CBC + GZIP DPObject parsing/serialization for home tabs, operation modules, my-page, search and feed. Parsing is bounded (2.5 MB, depth 40, 100k nodes) and fails open. The feed-hide response uses a known-good DPObject response fixture so it does not synthesize an incomplete protocol object. |
| 沃尔玛 | `scripts/xingjiu/app-response.js` | 2 | Newcomer and marketing rows on targeted API-Hyper routes. The existing request reject for the search-ad endpoint remains the owner. |
| 华住会 | `scripts/xingjiu/app-response.js` | 12 | Response-phase startup, tabs, home, personal-center and hotel-detail transformations. Upstream static-config request/cache negotiation is not claimed as migrated. |
| 知乎 | Existing local `scripts/zhihu/zhihu.js` and consolidated rules | Existing | Local response trigger family retained; no bulk import of unconnected upstream switches. |
| 优酷 | Existing shared `scripts/cntv/cntv.js` | Existing | Local Youku handlers remain shared with CNTV/iQIYI ownership; no duplicate Youku-only parser was introduced. |
| 猫眼 | `scripts/xingjiu/app-response.js` | 17 | JSON response-phase home, search, show and movie modules. Binary Meituan tunnel/network handling is not represented as part of this JSON handler. |
| 瑞幸咖啡 | `scripts/xingjiu/app-response.js` | 7 | Includes AES-ECB/Base64 response decoding, gatekeeper module flags, home promotion modules, AI button, recommendation, task bar, carousel, gift card and calendar routes. The upstream request-side UID/session and Alipay query-cache synchronization is not represented as migrated. |

## Trigger ownership and performance controls

- Four remaining app response integrations are added: Umetrip, Hema, Dianping and Luckin. Each response trigger is limited to named hosts and endpoint families; no global response-body trigger is used.
- Umetrip's prior Romeo response script is replaced with the local Protobuf handler. The existing request-side Umetrip rule is retained because it is a separate request-phase owner.
- Hema is removed from the overlapping broad R-Store Taobao/Freshippo response matcher, while the Taobao half of that matcher remains. The separate Taobao trade/cart route and legacy `shyhhema.com` handler are retained.
- Dianping's binary transforms use the documented Loon native AES/GZIP API. Unsupported payload shapes are passed through instead of guessed.
- Luckin's response handler decodes the observed AES-ECB/Base64 wrapper only on Luckin resource routes. Non-matching or invalid encrypted payloads are passed through.
- Existing Fliggy, Taobao, Zhihu and Youku/CNTV local handlers remain the owners of their existing routes.
- No Pinduoduo IP-CIDR/IP-CIDR6 REJECT rules are introduced or restored. No IP range from the Xingjiu upstream plugins is imported.

## Runtime requirements and limitations

The Dianping binary handler depends on Loon native `$crypto.aes` and `$utils.gzip/$utils.ungzip` APIs (Loon Build 988+). The Luckin encrypted-response decoder uses native AES-ECB (also Build 988+). On older builds or when any payload does not match the expected protocol, the scripts leave the original response untouched.

The Protobuf and DPObject handlers have defensive bounds and fail-open behavior, but CI can only validate source syntax, transformation inventory, override idempotency and generated-plugin structure. It cannot validate live user sessions, server-side schema drift, or app rendering. The Luckin request-side identity/cache handshake and Huazhu static-config request negotiation remain explicit follow-up parity gaps.

## Validation

The new test module `tests.test_xingjiu_remaining_apps` is registered in `pr-unit`, `sync-unit` and `plugin-overrides`. Final status is determined by the PR workflows and the post-merge main/Gist sync checks.
