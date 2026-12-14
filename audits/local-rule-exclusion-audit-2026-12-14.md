# 本地 Rule 排除项逐条来源核对（2026-12-14）

## 范围与结论

本报告核对主分支当前 `rule-provenance.json` 中状态为 `excluded_local_override` 的全部 **25 条 Rule**。逐条对照来源仓库/本地快照、原始插件路径、1-based 行号、原始规则文本、执行排除的本地守卫和已登记理由。

- 当前来源账本：25 条本地审核排除，**0 条未分类的合并后 Rule 删除**。
- Romeo 来源固定版本：[`ifflagged/Romeo@1c29096a829a38d83dc5bdf6dda83aae91ad9a62`](https://github.com/ifflagged/Romeo/tree/1c29096a829a38d83dc5bdf6dda83aae91ad9a62)。
- 其中 24 条可在该固定 Romeo commit 的原始插件文件中逐行核对；另 1 条来自仓库内保留的车来了历史快照 `sources/romeo_legacy/chelaile2.plugin`。
- **本轮没有修改生产 Rule、Rewrite、Script 或 MITM。** 这是一份来源核对和说明整理，不代表所有被排除的端点已经失效。

## 逐条来源核对

| # | 被排除的规范化规则 | 原始来源文件与行号 | 执行排除的守卫 | 排除理由 |
|---:|---|---|---|---|
| 1 | `DOMAIN,ossgw.alicdn.com,REJECT` | Romeo `Modules/Loon/Kelee/Official/Taobao_remove_ads.lpx:15` | `tools/apply_local_overrides.py` | 整域 OSS 拒绝扩大到普通对象存储资源；由 `creatives-assets` 路径级规则替代。 |
| 2 | `DOMAIN,webcast-open.douyin.com,REJECT` | `sources/romeo_legacy/chelaile2.plugin:35`（账本兼容来源键：`plugins/chelaile2.plugin`） | `tools/apply_local_overrides.py` | 这是共享直播/信息流业务端点；不以主机名作为全域广告拦截。专项安全逻辑只针对已识别的直播 feed 路径。 |
| 3 | `DOMAIN,tnc3-alisc1.zijieapi.com,REJECT` | Romeo `Modules/Loon/ishowshu/leisu.lpx:28` | `tools/apply_local_overrides.py` | TNC 为共享网络基础设施；全域 REJECT 会与保留的 TNC DIRECT/诊断策略冲突。 |
| 4 | `DOMAIN,shark-mt.meituan.com,REJECT` | Romeo `Modules/Loon/ZenmoFeiShi/MT.lpx:9` | `tools/meituan_splash_filter.py` | 美团 App API/HTTPDNS 宽域规则不属于当前经过设备确认的外卖开屏图片路径；排除不表示该主机未使用。 |
| 5 | `DOMAIN,shark-default.meituan.com,REJECT` | 同上：`MT.lpx:10` | `tools/meituan_splash_filter.py` | 同上：不再以宽域名拒绝代替端点级证据。 |
| 6 | `DOMAIN,shark-dp.meituan.com,REJECT` | 同上：`MT.lpx:11` | `tools/meituan_splash_filter.py` | 同上：该宽域规则未作为当前 Waimai 开屏拦截依据。 |
| 7 | `DOMAIN,shark-ps.meituan.com,REJECT` | 同上：`MT.lpx:12` | `tools/meituan_splash_filter.py` | 同上：不因其属于美团域就认定为专用广告主机。 |
| 8 | `DOMAIN-WILDCARD,mquic-*.meituan.com,REJECT` | 同上：`MT.lpx:15` | `tools/meituan_splash_filter.py` | 通配范围涉及网络传输/调度面，当前 Waimai 开屏只保留设备确认的图片路径规则。 |
| 9 | `DOMAIN,httpdnsmultiapi.meituan.com,REJECT` | 同上：`MT.lpx:16` | `tools/meituan_splash_filter.py` | HTTPDNS 基础设施不等同于广告素材；不将其作为当前开屏规则。 |
| 10 | `DOMAIN,httpdnsmultiapivip.meituan.com,REJECT` | 同上：`MT.lpx:17` | `tools/meituan_splash_filter.py` | 同上：避免宽域阻断解析/网络请求。 |
| 11 | `DOMAIN,httpdns.meituan.com,REJECT` | 同上：`MT.lpx:18` | `tools/meituan_splash_filter.py` | 同上：排除是 Waimai-only 规则边界，不是端点失效判断。 |
| 12 | `DOMAIN,httpdnsvip.meituan.com,REJECT` | 同上：`MT.lpx:19` | `tools/meituan_splash_filter.py` | 同上：不将 HTTPDNS 宽域规则当作开屏素材过滤。 |
| 13 | `DOMAIN,dnspod.meituan.httpdns.qcloud.com,REJECT` | 同上：`MT.lpx:20` | `tools/meituan_splash_filter.py` | 第三方 HTTPDNS 解析端点；没有证据证明其只服务广告。 |
| 14 | `DOMAIN,dnspod.meituan.httpdns.start.qcloud.com,REJECT` | 同上：`MT.lpx:21` | `tools/meituan_splash_filter.py` | 同上：不以启动阶段的命名推断其可以安全整域封锁。 |
| 15 | `IP-CIDR,202.90.108.13/32,REJECT,no-resolve` | Romeo `Modules/Loon/ZenmoFeiShi/MT.lpx:22` | `tools/apply_local_overrides.py` | 临时 Meituan 3.5.4.1028 checkout-isolation 排除；这是明确的本地诊断策略，不是合并器漏抓。 |
| 16 | `IP-CIDR,202.90.110.46/32,REJECT,no-resolve` | Romeo `Modules/Loon/ZenmoFeiShi/MT.lpx:23` | `tools/apply_local_overrides.py` | 与上一条相同的临时 checkout-isolation 策略。恢复前需要新的设备流量证据。 |
| 17 | `IP-CIDR,103.37.155.60/32,REJECT,no-resolve` | Romeo `Modules/Loon/ZenmoFeiShi/MT.lpx:42` | `tools/meituan_splash_filter.py` | 用户批准的美团启动隔离诊断排除，最初记录于 PR #796，并由 PR #797/#798 持久化；没有新设备证据前不恢复。 |
| 18 | `URL-REGEX, "^http:\\/\\/103\\.37\\.155\\.60\\/fetch", REJECT` | Romeo `Modules/Loon/Kelee/Official/Block_HTTPDNS.lpx:171` | `tools/apply_local_overrides.py` | 与上面的诊断 IP 同一 HTTPDNS fetch 端点，按精确原文排除，避免通用来源重新引入已批准的本地例外。 |
| 19 | `DOMAIN,dig.bdurl.net,REJECT` | Romeo `Modules/Loon/Kelee/Official/BlockAdvertisers.lpx:21` | `tools/apply_local_overrides.py` | ByteDance 共用 HTTPDNS 服务，不是专用广告素材主机；避免影响 DNS/调度。 |
| 20 | `DOMAIN,al-log.d.meituan.net,REJECT` | Romeo `Modules/Loon/Kelee/Official/BlockAdvertisers.lpx:261` | `tools/meituan_splash_filter.py` | 统计/日志候选端点，未证实为广告交付素材；当前 Waimai-only 清理不把它当作广告规则。 |
| 21 | `DOMAIN,babel-statistics-android.d.meituan.net,REJECT` | 同上：`BlockAdvertisers.lpx:262` | `tools/meituan_splash_filter.py` | 统计/分析端点候选；未证实为广告交付主机。 |
| 22 | `DOMAIN,maplocatesdksnapshot.d.meituan.net,REJECT` | 同上：`BlockAdvertisers.lpx:263` | `tools/meituan_splash_filter.py` | 地图定位 SDK 快照候选；不能仅凭域名归属当作广告。 |
| 23 | `DOMAIN,metrics-picture.d.meituan.net,REJECT` | 同上：`BlockAdvertisers.lpx:264` | `tools/meituan_splash_filter.py` | 指标/图片统计候选；没有广告素材路径证据。 |
| 24 | `DOMAIN,route-stats.d.meituan.net,REJECT` | 同上：`BlockAdvertisers.lpx:265` | `tools/meituan_splash_filter.py` | 路线统计候选；避免因美团域名归属而误拦业务诊断流量。 |
| 25 | `DOMAIN,janapi.jd.com,REJECT` | Romeo `Modules/Loon/Kelee/Official/BlockAdvertisers.lpx:270` | `tools/optimize_jd.py` | 京东共享核心 API 主机；全域拒绝可能影响正常业务，保留更具体的广告请求过滤。 |

## 跨 App 例外：必须保留的 Soul 规则

`DOMAIN,impdsp.meituan.com,REJECT` **不属于上述 25 条排除项**。它位于 Romeo Soul 插件来源中，是 Soul 使用的第三方广告服务器；仅因域名中包含 `meituan` 而过滤会造成跨 App 误删。当前 `tools/meituan_splash_filter.py` 通过精确 allowlist 保留它，回归测试与最终来源清单也覆盖此规则。

因此，“域名含 meituan”不等于“规则归属 Meituan/Waimai”。后续对美团来源过滤必须使用来源/App 归属与精确规则身份，不可只用域名子串推断。

## 自动化保护与后续处理

- 每个被排除的合并阶段 Rule 都会在 `rule-provenance.json` 中保留原始来源文件、行号、原始文本、排除理由和守卫文件。
- 新增的 source-health 发布门禁要求所有合并后 Rule 删除都必须匹配精确审核排除/转换/恢复记录；未知删除会阻止发布。
- 本报告证明的是“来源与本地排除关系可追溯”，**不证明被排除端点已失效**，也不证明其在当前 App 版本中没有业务作用。
- 没有用户设备日志或新回归证据时，不批量恢复或删除任何一条生产规则。

## 验证基线

- 综合产物：`allAdRewrite.plugin`，当前 main 同步提交 `8731c0491a564c91c7145684f5a44dd39d73dbbd`。
- 来源账本：`rule-provenance.json`，摘要为 `excluded_local_override_rule_entries=25`、`unclassified_removed_rule_entries=0`。
- Romeo 固定版本：`1c29096a829a38d83dc5bdf6dda83aae91ad9a62`。
- 本轮只读核对，不修改生产规则。
