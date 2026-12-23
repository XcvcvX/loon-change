# Xingjiu 25-app rule ownership and dependency map

Date: 2026-12-23
Target: `allAdRewrite.plugin`
Baseline blob: `dbb47180cec00c1b215b8f302e89e7f4add9aa2e`
Related: `audits/xingjiu-app-coverage-audit-2026-12-23.md`, `audits/xingjiu-implementation-plan-2026-12-23.md`.

This is a static source/config inventory, not real-device validation. Upstream counts are descriptor section line counts; they exclude referenced external JS files. Existing baseline counts are approximate host/path signature hits and may include shared logic, so they are not exclusive per-app rule counts.

## Group A — 15 full-replacement targets

| App | Upstream Argument / Rule / Rewrite / Script / MITM | Current baseline signature hits | Dependency notes |
|---|---:|---:|---|
| 航旅纵横 | 0 / 2 / 2 / 1 / 1 | 3 Rewrite + 2 Script | Current response handler spans multiple Umetrip subdomains; preserve shared flight routes. |
| 肯德基 | 6 / 7 / 0 / 2 / 1 | No confirmed app-specific Rewrite/Script | Six UI switches; request + response script. Upstream includes four IP-CIDR REJECTs; do not import pending side-effect review. |
| 挖煤姬 | 6 / 0 / 0 / 1 / 1 | 1 Rewrite | Existing splash rule covers only a small part of upstream's six UI controls and response transformation. |
| 飞猪 | 0 / 4 / 24 / 1 / 1 | 6 Rewrite + 2 Script | Existing managed integration. Keep Fliggy paths separate from shared Taobao MTOP routes. |
| 淘宝 | 20 / 21 / 20 / 8 / 1 | Approx. 77 Rewrite + 14 Script | Largest shared dependency surface; Taobao config/scripts also cover Ele.me and common MTOP. Preserve routes used by Fliggy, Freshippo and Damai. |
| 盒马 | 2 / 2 / 2 / 9 / 1 | 9 Rewrite + 3 Script | Nine upstream response routes. Current bundle shares Taobao/Freshippo MTOP handlers; avoid duplicate route ownership. |
| 大麦 | 0 / 4 / 2 / 3 / 1 | 2 Rewrite | Upstream scripts target Damai, Alibaba EMAS and Film MTOP endpoints. Keep path-specific routing on shared Taobao hosts. |
| 山姆会员商店 | 0 / 2 / 3 / 1 / 1 | 9 Rewrite (Walmart family overlap) | Separate `api-sams` from `api-hyper`; don't infer cross-app coverage. |
| 大众点评 | 6 / 1 / 1 / 16 / 1 | No confirmed Dianping response handlers; one shared blocklist rule | Sixteen upstream script routes use binary response mode. Keep Maoyan/Meituan shared routes separate. |
| 沃尔玛 | 2 / 2 / 2 / 1 / 1 | 13 Rewrite (Walmart family overlap) | Distinct API namespace from Sam's Club; route ownership must be explicit. |
| 华住会 | 12 / 0 / 0 / 7 / 1 | 11 Rewrite | Twelve switches; scripts span manager, hotel, personal-center and static config hosts. Exact existing/upstream route equivalence remains to be checked. |
| 知乎 | 60 / 1 / 0 / 8 / 1 | 26 Rewrite + 8 Script | Existing local `scripts/zhihu/zhihu.js`; upstream has 60 controls and settings endpoint. Map every argument to transformations before replacement. |
| 优酷 | 46 / 43 / 0 / 7 / 1 | 5 Rule + 5 Rewrite + 6 Script | Upstream has IP-CIDR REJECT entries. Current Youku routes use shared `scripts/cntv/cntv.js`; retain CNTV handlers. |
| 猫眼 | 17 / 24 / 1 / 6 / 1 | 1 Rule + 23 Rewrite | Upstream explicitly spans Maoyan, Meituan and Dianping. Split app-only routes from shared Shark/Meituan rules. |
| 瑞幸咖啡 | 7 / 15 / 1 / 2 / 1 | 8 Rewrite | Upstream has IP-CIDR REJECT entries; review separately. Preserve valid LK Coffee routes. |

## Group B — 10 add-only targets

| App | Upstream Argument / Rule / Rewrite / Script / MITM | Current baseline status | Add-only scope |
|---|---:|---|---|
| foodpanda | 0 / 3 / 0 / 1 / 1 | No confirmed app-specific handler | One GraphQL response transformation plus three ad-domain rules. Review wildcard MITM scope. |
| 得物 | 0 / 0 / 6 / 1 / 1 | CDN image reject only; app API host in MITM | Add six API response transformations; CDN image blocking is not UI cleanup. |
| 拍机堂 | 0 / 1 / 6 / 0 / 1 | Related AiHuiShou host only | Six path-scoped request/response transforms on `sjapi-app` / `sjapi-h5`. |
| 海底捞 | 0 / 0 / 0 / 5 / 1 | No confirmed handler | Five response routes for splash, ad slots and activity/task content. |
| My3 / 3HK | 0 / 0 / 0 / 2 / 1 | No confirmed handler | Two response routes for banner modal and app config. |
| 麦当劳 | 0 / 0 / 0 / 1 / 1 | API host in MITM; no handler | One splash response transformation. |
| 星巴克中国 | 0 / 0 / 0 / 5 / 1 | Existing 3pp host is not BFF host | Five BFF routes for startup, popup, home, mine and order banners. |
| 亚朵 | 10 / 0 / 0 / 2 / 1 | No confirmed handler | Ten switches across two API response routes. |
| 锦江荟 | 8 / 0 / 0 / 5 / 1 | Some hosts in MITM; no matching response logic | Five request/response routes with eight switches. |
| 希尔顿荣誉客会 | 7 / 0 / 0 / 2 / 1 | Existing Hilton host differs from upstream API | Two response routes for GraphQL content and Braze campaign payloads. |

## Shared ownership clusters

1. **Alibaba / MTOP** — Taobao, Fliggy, Freshippo and Damai share `acs.m.taobao.com`, `guide-acs.m.taobao.com`, `trade-acs.m.taobao.com`, Alibaba config hosts and common MTOP response paths. Replace per-app paths, not shared transport/header logic wholesale.
2. **Meituan / Dianping / Maoyan** — Maoyan's upstream descriptor includes Meituan and Dianping domains. Attribute every path to one handler before consolidating.
3. **Walmart / Sam's Club** — separate `api-hyper` and `api-sams` routes.
4. **Youku / CNTV** — current Youku routes use shared `scripts/cntv/cntv.js`; retain CNTV-specific behavior.
5. **Umetrip** — existing response handler spans multiple Umetrip subdomains; don't narrow MITM before proving request coverage.

## Performance and compatibility constraints

- Never reintroduce Pinduoduo `IP-CIDR` or `IP-CIDR6` REJECT rules.
- KFC, Youku and Luckin upstream descriptors contain IP-CIDR REJECT entries. They are not approved for import until justified and tested for collateral impact.
- Use one shared response handler only when schemas are genuinely shared; otherwise keep app-specific transformations separate.
- Prefer request-stage rejection or simple body rewrite over full JSON parsing when possible.
- Do not set `requires-body=true` on request-only or header-only routes.
- Keep binary-body mode only on endpoints whose payloads are actually binary.
- MITM entries must correspond to active handlers; host presence alone is not functional coverage.

## Execution order

1. Add-only, low-dependency routes: McDonald's splash, My3 banner/config, foodpanda GraphQL, Haidilao ad endpoints.
2. Isolated replacements: Meruki and KFC after script/argument behavior mapping.
3. Medium dependencies: Atour, Jinjiang, Hilton, Starbucks, Poizon, Paijitang.
4. Shared clusters last: Huazhu, Umetrip, Sam's/Walmart, Luckin, Dianping/Maoyan, Youku/CNTV, Freshippo/Damai/Fliggy/Taobao, Zhihu.
5. Each batch must pass syntax, duplicate/shadowed matcher, script/Argument, MITM reachability, fixture/regression and CI checks before merge.

## Status

This is an ownership inventory only; it does not change production rules. The next production batch should add isolated missing coverage rather than deleting shared Alibaba or Meituan blocks. Real-device behavior remains unverified without captured request/response fixtures or device testing.
