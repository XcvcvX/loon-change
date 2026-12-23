# Xingjiu 10-app gap-only integration — 2026-12-23

## Scope and rule

This PR is a gap-only integration, not a wholesale import of ten upstream plugins. Existing repository-owned rules remain authoritative. Every new item is scoped to an app host and known path; no broad response-body matcher or Pinduoduo IP-CIDR rule is added.

## Per-app decision matrix

| App | Existing coverage retained | Missing behavior added in this PR | Deliberately not duplicated |
|---|---|---|---|
| Foodpanda | None found for its GraphQL API | Local GraphQL response filtering for HomeFeed, ShopListingPage and PreSearchPage; keeps category/filter rails while removing sponsored/promo swimlanes. Adds the two necessary ad-tech domain blocks. | `display-cdn.dh-adtech.net` is covered by the parent `dh-adtech.net` suffix rule; no redundant child suffix rule. |
| 得物 / Poizon | Existing `cdn.poizon.com` image rule and app.dewu.com MITM ownership | Local JSON response transforms for My modules, discovery entry groups, tabs, purchase tabs, search suggestions/keywords, order cards and order recommendation noise. | Does not add another CDN image reject or duplicate MITM host. |
| 拍机堂 / Paijitang | Existing generic `gw.aihuishou.com/app-portal/home/getadvertisement` request blocker is retained. | Adds the distinct `sjapi-app/sjapi-h5.aihuishou.com` ad-content/notice/case/task blockers, the task-home seller/buyer field removal. The upstream `bi-log.aihuishou.com` logging domain is deliberately not blocked because it is telemetry, not ad delivery. | Does not confuse the existing generic Aihuishou portal route with Paijitang's separate SJ API routes. |
| 海底捞 / Haidilao | No matching app-specific rules found. | Five response endpoints: splash ads, ad list, benefit dialog, first-task list and offline activity list. Uses the expected empty response shape for each endpoint family. | No broad wildcard response rule. |
| 3HK / My3 | No My3-specific rules found. | Filters the Candy Crush/Christmas banner entries and disables the two Travel AI configuration fields on the two exact My3 endpoints. | No unrelated three.com.hk domain blocking. |
| 麦当劳 / McDonald's | Existing splash response transform and api.mcd.cn MITM are already active; existing hotActivity/richpop blockers remain. | No new rule. | The upstream plugin only contributes the splash transform already present; adding its script would be a duplicate implementation. |
| 星巴克中国 / Starbucks | Existing legacy 3pp popup/banner/global request blockers remain untouched. | Adds current BFF app-config, promotion distribution, home, account profile, recommendation/banner and store-menu SSE handling. Encrypted payloads use Loon native AES-256-CBC rather than the upstream's per-script JavaScript AES round loop. | Does not re-import the old 3pp Rewrite rules or create a duplicate splash blocker. |
| 亚朵 / Atour | No app-specific response transforms found. | Implements app-launch/material empty responses; home resource, home recommendation, search and member marketing transforms with ten independent switches. | Does not import the upstream cross-runtime framework bundle. |
| 锦江荟 / Jin Jiang | Existing booking trip-hotel banner endpoint and wxapp banner route are already rejected by local rules. | Adds the remaining ad-label/alert, frame list/detail, popup config and booking-agent question handling, plus a request-body-matched empty nearby-hotel result. | Does not add the upstream response script for `booking.bestwehotel.com/proxy/trip-hotel-banner/activity/getActivityInfo`, because the existing request reject already owns that exact endpoint. Does not add a dead `listBanner` switch. |
| 希尔顿荣誉客会 / Hilton | Existing wcprd splash-ad block remains. | Adds current digital GraphQL splash/promotion slots, home layout, new hotels, member zone, popular cities and hotel promotion transforms; also handles Braze data/template/content-card routes. Seven independent switches. | Does not duplicate the existing wcprd splash blocker. |

## Runtime and performance

- New shared local handler: `scripts/xingjiu/ten-app-response.js`.
- JSON handlers use path-scoped triggers and a 2 MB maximum body size; recursive walks have explicit node/depth limits.
- Starbucks AES-256-CBC uses Loon's native `$crypto.aes` API and only runs on the Starbucks BFF endpoints. Unknown/invalid ciphertext is passed through unchanged.
- Existing app-specific MITM entries are reused where already present; only missing exact hosts are added. Foodpanda uses the upstream wildcard scope `*.fd-api.com`.
- No broad body-read trigger is added. Paijitang request-only blockers do not read response bodies.
- No Pinduoduo IP-CIDR or IP-CIDR6 REJECT rules are introduced.

## Verification boundary

CI can validate Script v2 syntax, source transformation idempotency, generated plugin structure, exact trigger inventory and regression fixtures. It cannot prove current live server schemas, authenticated user behavior or visual rendering. Real-device verification remains necessary for the response payloads that depend on private app APIs.
