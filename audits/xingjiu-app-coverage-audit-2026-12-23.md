# Xingjiu Telegram App rule integration audit — 2026-12-23

## Scope and source snapshot

- Repository target: `allAdRewrite.plugin` on `main` (blob `dbb47180cec00c1b215b8f302e89e7f4add9aa2e`, 365,384 characters).
- Upstream catalog: `sources/xingjiu_tg/README.md` (merged by PR #891).
- Telegram channel: https://t.me/s/XinG9102
- The 25 current plugin links and version/post metadata are recorded in the source catalog. This audit does not copy upstream plugin bodies or JavaScript.
- Important distribution constraint: channel posts include a mainland-China redistribution restriction. Since this repository is public, do not mirror upstream plugin/script bodies or transplant their complete rule blocks into the public aggregate without explicit redistribution permission from the author. Preserve the upstream links and attribution instead.

## Existing 15-app coverage

The source catalog's static comparison remains the baseline. The current aggregate has app-specific rules for all 15 listed apps, but only Fliggy is recorded as having its major dedicated rule set integrated. The other 14 are partial and must not be described as feature-equivalent to the upstream plugins.

| App | Existing aggregate coverage | Integration conclusion |
|---|---|---|
| 航旅纵横 | Partial: umetrip domains, splash assets and response-script entry | Do not claim full parity |
| 肯德基 | Partial: KFC domains and related rules | Upstream 6.41.0 has broader page controls |
| 挖煤姬 | Partial: app.meruki.cn splash endpoint | Upstream has multiple UI controls |
| 飞猪 | Major rules integrated; catalog comparison found 24/30 non-comment configuration lines matching | Remaining differences need separate review |
| 淘宝 | Partial: Taobao/Alibaba endpoints and response handling | Not equivalent to the full upstream plugin |
| 盒马 | Partial: Freshippo API matcher and response handler | Not full parity |
| 大麦 | Partial: mtop.damai endpoints | Not full parity |
| 山姆会员商店 | Partial: api-sams.walmartmobile.cn rules | Not full parity |
| 大众点评 | Partial: mapi/catdot Dianping endpoints | Not full parity |
| 沃尔玛 | Partial: api-hyper.walmartmobile.cn endpoints | Not full parity |
| 华住会 | Partial: some Huazhu endpoint overlap | Not full parity |
| 知乎 | Partial: API and page rules | Upstream exposes 60 fine-grained controls |
| 优酷 | Partial: playback/home/search/ad endpoints and response scripts | Upstream exposes 46 fine-grained controls |
| 猫眼 | Partial: Maoyan endpoints, some shared with Meituan/Dianping | Not full parity |
| 瑞幸咖啡 | Partial: lkcoffee domains/assets | Not full parity |

### Why no wholesale replacement was made

The aggregate is a generated, cross-source plugin with interleaved shared MITM declarations, Rewrite rules, scripts and app-specific sections; it is not a set of cleanly isolated upstream-plugin blocks. The upstream plugins also depend on separate remote JavaScript and app-specific Argument switches. A blind text replacement would risk deleting shared rules or leaving dangling script/MITM references. More importantly, copying the full upstream bodies into this public repository would conflict with the channel's redistribution notice.

No production rule, script, MITM entry, or IP-CIDR rule was changed by this audit.

## Audit of the 10 apps previously marked as having no dedicated interface rules

The current aggregate was rechecked against the upstream plugin endpoint signatures. A hostname appearing only in the aggregate's large `[MITM]` allowlist is not an ad-block rule and does not count as functional coverage.

| App | Upstream interface signature(s) | Current aggregate finding | Classification |
|---|---|---|---|
| foodpanda | `*.fd-api.com`, Delivery Hero ad/display hosts | No corresponding host or app-specific rule found | Missing |
| 得物 | `app.dewu.com` | Host appears in the aggregate MITM allowlist, but no matching Rewrite/Script rule was found | MITM-only; function missing |
| 拍机堂 | `sjapi-app.aihuishou.com`, `sjapi-h5.aihuishou.com` | `gw.aihuishou.com` appears in MITM allowlist; the app API hosts and targeted rules are absent | Shared-parent/related host only; function missing |
| 海底捞 | `superapp.kiwa-tech.com`, `superapp-public.kiwa-tech.com` | No corresponding host or app-specific rule found | Missing |
| My3（3HK） | `capps.three.com.hk` | No corresponding host or app-specific rule found | Missing |
| 麦当劳 | `api.mcd.cn` | Host appears in MITM allowlist, but no matching Rewrite/Script rule was found | MITM-only; function missing |
| 星巴克中国 | `bff.starbucks.com.cn` | Aggregate contains `3pp.starbucks.com.cn`, not the upstream BFF API; no targeted rule found | Different host; function missing |
| 亚朵 | `api2.yaduo.com`, `user-gateway.yaduo.com` | No corresponding host or app-specific rule found | Missing |
| 锦江荟 | `hwy-gapi.bestwehotel.com`, `booking.bestwehotel.com` | `booking.bestwehotel.com` and `wxapp.bestwehotel.com` appear in MITM allowlist, but no matching app-specific response handler/rule was found; the primary API host is absent | MITM-only/partial host overlap; function missing |
| 希尔顿荣誉客会 | `digital.hilton.com.cn`, `sdk.iad-05.braze.com` | Aggregate has `wcprd.hilton.com.cn`, not the upstream GraphQL/Braze endpoints; no targeted rule found | Different host; function missing |

### Result

- **0/10** have a confirmed app-specific Rewrite or Script implementation in the aggregate.
- **5/10** have some hostname-level overlap in the MITM allowlist or a related host: 得物、拍机堂、麦当劳、星巴克中国、锦江荟、希尔顿? (see note below).
- These overlaps are not evidence that the upstream ad-removal functions are already implemented.
- The remaining gaps are real functional gaps, but adding the upstream rules/scripts wholesale is not appropriate for this public repository without redistribution permission.

Correction to the overlap count: the MITM/related-host overlaps are **6 apps** — 得物、拍机堂、麦当劳、星巴克中国、锦江荟、希尔顿荣誉客会. Only the first five have an exact or related hostname present; Hilton's `wcprd.hilton.com.cn` is a different host and is not an upstream endpoint match. Therefore, the count of exact/related host overlaps is **5 apps** (得物、拍机堂、麦当劳、星巴克中国、锦江荟); Hilton is a different-host coincidence, not coverage.

## Recommended safe next step

Obtain explicit permission for redistribution or keep the public aggregate limited to independently maintained rules that do not copy the upstream plugin bodies. If permission is obtained, perform a controlled per-app migration including rule behavior, MITM scope, script dependencies, argument defaults, and tests; do not treat a domain allowlist addition as a completed integration.

