# Xingjiu App rule integration — implementation work plan

Date: 2026-12-23
Target: `allAdRewrite.plugin`
Upstream index: `sources/xingjiu_tg/README.md`
Related coverage audit: `audits/xingjiu-app-coverage-audit-2026-12-23.md`

## Scope and acceptance criteria

This work tracks two separate groups:

1. **15 requested full replacements**: remove the old app-specific implementation for each named app and replace it with a complete, independently maintained implementation of the requested app-cleanup behavior. “Complete” includes relevant Rewrite, Script, MITM, Argument, request/response handling and app-specific switches where applicable; it does not mean blindly deleting shared infrastructure.
2. **10 additional apps**: retain any already-working shared rules and add only app-specific behavior that is demonstrably missing.

The public repository is hosted on GitHub. The upstream channel's distribution notice is recorded as source metadata, not as a claim about this repository's geographic location. This repository should retain attribution and source links. New implementation work should be maintainable and should not copy entire upstream source files verbatim.

## Group A — full replacement targets (15)

| App | Existing coverage snapshot | Replacement work |
|---|---|---|
| 航旅纵横 | Partial: startup/home endpoints and response-script entry points exist | Inventory old app-only rules; separate shared travel/flight logic; replace app-specific behavior |
| 肯德基 | Partial: KFC resource/ad hosts exist | Replace old KFC-only logic; preserve generic food-ordering shared rules |
| 挖煤姬 | Partial: Meruki splash endpoint exists | Replace app-only splash/UI cleanup |
| 飞猪 | Strongest existing overlap; most upstream non-comment config lines already represented | Replace app-specific block only; preserve Taobao/Alibaba shared matchers used by other apps |
| 淘宝 | Partial: multiple Alibaba ad APIs and response handlers | Replace Taobao-only logic; preserve shared Alibaba/MTOP handlers required by Fliggy/Damai and other apps |
| 盒马 | Partial: Freshippo/MTOP shared matchers and response-script entry points | Replace Freshippo-only behavior; preserve shared Taobao/Freshippo infrastructure |
| 大麦 | Partial: Damai MTOP endpoints | Replace Damai-only logic; preserve shared Alibaba infrastructure |
| 山姆会员商店 | Partial: Sam's Club API host | Replace Sam's Club-only logic |
| 大众点评 | Partial: Dianping API hosts and shared Meituan coverage | Replace Dianping-only behavior; preserve shared Meituan logic used by Maoyan/other apps |
| 沃尔玛 | Partial: Walmart API hosts | Replace Walmart-only behavior; preserve shared Walmart-family dependencies |
| 华住会 | Partial host/interface overlap; equivalence not established | Map exact endpoints and response behavior before replacement |
| 知乎 | Partial: Zhihu API hosts; upstream advertises many granular controls | Implement app-specific cleanup and controls; verify no duplicate Zhihu handlers |
| 优酷 | Partial: playback/home/search/ad endpoints and response scripts | Implement app-specific cleanup and controls; preserve shared Youku playback dependencies |
| 猫眼 | Partial: Maoyan/Meituan/Dianping hosts and shared rules | Replace Maoyan-only behavior; preserve shared Meituan/Dianping logic |
| 瑞幸咖啡 | Partial: Luckin API/image hosts | Replace Luckin-only behavior |

## Group B — add only missing behavior (10)

Static hostname/handler review did not identify a confirmed app-specific Rewrite/Script implementation for any of these apps. Hostname presence in MITM alone is not accepted as coverage.

| App | Existing overlap | Work |
|---|---|---|
| foodpanda | No confirmed app-specific implementation | Add only after endpoint/response mapping |
| 得物 | `app.dewu.com` is in MITM allowlist; no confirmed matching handler | Add app-specific cleanup; avoid broad host-only MITM expansion |
| 拍机堂 | Related AiHuiShou host exists in MITM; app API hosts lack confirmed handlers | Add targeted app API behavior |
| 海底捞 | No confirmed app-specific implementation | Map startup/home carousel payloads and add targeted cleanup |
| My3 / 3HK | No confirmed app-specific implementation | Map campaign modal and home entry behavior |
| 麦当劳 | `api.mcd.cn` is in MITM allowlist; no confirmed matching handler | Add targeted startup-ad cleanup |
| 星巴克中国 | Existing `3pp.starbucks.com.cn` is not the upstream BFF host | Map BFF response and app-specific UI cleanup |
| 亚朵 | No confirmed app-specific implementation | Add targeted home/search/account cleanup with explicit arguments |
| 锦江荟 | Some related hosts are in MITM; app-specific response behavior not confirmed | Map primary API and implement targeted cleanup/arguments |
| 希尔顿荣誉客会 | No confirmed app-specific implementation; existing Hilton host is not the same endpoint | Map digital API/Braze-related behavior and implement targeted cleanup |

## Required engineering sequence

### Phase 0 — isolate ownership before deletion
- Build a rule-to-app ownership map from the current `allAdRewrite.plugin`.
- Identify shared script files, shared JSON parsing, shared MTOP/Meituan handlers, and shared MITM host dependencies.
- Do not delete a rule merely because one app's block is being replaced if another app still depends on it.
- Record each old rule's exact replacement or explicit removal rationale.

### Phase 1 — implement and validate Group A
- Replace app-specific blocks in small batches, starting with apps whose dependencies are isolated.
- Preserve upstream behavior coverage while consolidating duplicate parsing and overlapping URL matchers.
- Keep Argument names/defaults consistent and ensure every referenced script exists in the repository.
- Validate syntax, script paths, hostname declarations, duplicate matchers, and accidental cross-app deletion.

### Phase 2 — implement and validate Group B
- Add only endpoint-specific rules supported by the plugin's observable configuration and stable API behavior.
- Avoid broad wildcard MITM entries and avoid adding IP-CIDR/IP-CIDR6 REJECT rules.
- Require evidence of a matching request/response handler before marking an app covered.

### Phase 3 — regression and performance checks
- Compare before/after rule counts and MITM host counts.
- Detect duplicate and shadowed Rewrite matchers.
- Detect duplicate response-body reads and repeated JSON.parse on the same payload.
- Check scripts for unnecessary global traversal, repeated serialization, and work on unrelated app traffic.
- Verify all script references, Arguments, and required hostnames resolve.
- Run repository CI and inspect failures before merging.

## Status definitions

- **Not started**: no production plugin change yet.
- **In progress**: ownership mapping or implementation underway.
- **Implemented**: code added, static checks passed.
- **Validated**: app behavior tested against captured fixtures or real traffic; no false positives/regressions found.

A hostname in the MITM allowlist does not by itself move an app to Implemented or Validated.

## Current status

- Coverage audit PR #892 is merged.
- This plan is a tracking artifact only; it does not claim that production plugin rules have been replaced.
- Production changes must be delivered in separate reviewable commits/PRs with explicit regression and CI results.
