# Xingjiu 15-app functional integration status — 2026-12-23

## Scope

This PR moves the next independent implementations into the generated `allAdRewrite.plugin`. It does not mirror upstream JavaScript. The local dispatcher is `scripts/xingjiu/app-response.js`; it uses path-scoped response triggers, bounded JSON transformations, and app-specific Arguments. Existing locally maintained handlers are retained where they already provide broader shared coverage.

The 15 apps are **not all fully migrated in this PR**. Several upstream integrations use binary protobuf/AES or request-phase cache/config negotiation. Those are deliberately not replaced with unsafe JSON-only approximations.

## New independent response implementations in this PR

| App | Local implementation | Arguments | Notes |
|---|---|---:|---|
| 肯德基 | Added | 6 | Cleans app-home/bootstrap, feed, splash config, ordering search prompts, AI welcome, member/calendar and magic-cube response fields. Existing request-phase Rewrite blocks remain; response trigger avoids the broad dynamicad request reject. |
| 挖煤姬 | Added | 6 | RPC-name scoped cleanup for home banners, category zones, goods, coupons, hot search and notice activity. |
| 大麦 | Added | 3 | Removes only promotion/AI/recommendation nodes from named response routes; preserves ticket/order payloads. |
| 山姆会员商店 | Added | 0 | Removes search prompts, ad modules and popup payloads; keeps useful discovery modules. |
| 沃尔玛 | Added | 2 | Filters newcomer/marketing modules and search/discovery ad payloads. The existing request reject for `/search/ad/all` remains authoritative; no duplicate response handler is attached to that blocked path. |
| 华住会 | Added, response phase | 12 | Cleans startup/popup/banner, tabbar, home, personal and hotel-detail response fields. The upstream static-config request/cache negotiation is not reimplemented yet. |
| 猫眼 | Added, JSON response phase | 17 | Cleans home/search/movie/show modules and promotional fields. Binary network-tunnel processing and some upstream special cases remain outside this JSON handler. |

## Existing implementations retained

| App | Current owner in this repository | Treatment |
|---|---|---|
| 航旅纵横 | Existing Umetrip request/response integrations | Retained pending independent protobuf implementation. Upstream response is binary protobuf; do not replace it with a JSON parser. |
| 飞猪 | `scripts/fliggy/Fliggy.js` + `tools/integrate_fliggy.py` | Retained as the local managed implementation; preserve Alibaba/MTOP shared coverage. |
| 淘宝 | `scripts/taobao/taobao.js` and existing local Rewrite consolidation | Retained; do not remove shared MTOP handlers used by 飞猪/盒马/大麦/饿了么. |
| 盒马 | Existing shared R-Store Freshippo response handlers | Retained for now because some routes overlap Taobao trade/cart flows; migration needs a separate route-by-route ownership pass. |
| 大众点评 | Existing binary response handlers and duplicate-trigger cleanup | Retained; upstream uses binary-body processing. Do not replace with JSON-only processing or remove Meituan shared handlers used by 猫眼. |
| 知乎 | `scripts/zhihu/zhihu.js` + canonical response trigger consolidation | Retained; do not add all 60 upstream switches unless each is connected to a verified local transform. |
| 优酷 | `scripts/cntv/cntv.js` shared handler | Retained; preserve CNTV/iQIYI shared ownership and avoid duplicate Youku-only script execution. |
| 瑞幸咖啡 | Existing narrow request-side ad-position block | Still needs an independent response implementation. Upstream module payloads include encrypted/encoded handling and several independent route families. |

## Duplicate and safety decisions

- No broad MITM wildcard was added. Only exact KFC/Huazhu/Maoyan hosts required by the new response handlers were ensured in MITM.
- KFC's broad `dynamicad.kfc.com.cn/api` request reject remains in place. The new response trigger is limited to response routes that are not swallowed by that rule.
- Damai's `mtop.damai.mec.popup` response transform was omitted because the existing request-phase reject already owns that endpoint.
- Walmart's `/search/ad/all` response transform was omitted because the existing request-phase reject owns it.
- Maoyan's `sns/common/feed/channel/v2/list.json` response trigger is excluded because the existing request-side reject owns that path.
- Existing shared Taobao/Fliggy/Hema, Meituan/Dianping/Maoyan and Youku/CNTV logic is preserved.
- No Pinduoduo IP-CIDR/IP-CIDR6 REJECT rules are added or restored.

## Validation in this PR

- `tools/apply_local_overrides.py` persists Arguments, response triggers and required MITM hosts after multi-source rebuilds.
- `tests/test_apply_local_overrides.py` checks single insertion, path scoping, host presence and idempotency.
- Full CI and generated sync output still need to pass before merge.
