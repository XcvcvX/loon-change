# Rewrite / Rule / MITM 跨段重叠审计（2026-12-21）

## 审计基线

本次以 `main` 分支生成的 `allAdRewrite.plugin` 为准，不以单一上游源或中间合并文件代替最终产物。基线来自 2026-12-20 的主分支构建提交 `3f32429592c020a4a4e952063c517969a4051bd5`。

| 区段 | 基线条目 |
|---|---:|
| Rule | 497 |
| Rewrite | 2,217 |
| MITM hostname | 1,161 |

审计同时读取 `rule-provenance.json`，把最终规则追溯到来源插件、原始段和原始行号。

## 本轮确认并固化的清理

### Rule → Rewrite：HTTP 淘宝 AMDC 端点

- Rule：`URL-REGEX, "^http:\\/\\/amdc\\.m\\.taobao\\.com\\/amdc\\/mobileDispatch", REJECT`
- 被覆盖 Rewrite：HTTP `amdc.m.taobao.com/amdc/mobileDispatch` 的请求拒绝规则。
- 上游来源：Romeo 兼容插件中的 `plugins/amap.lpx`、`plugins/goofish.lpx`、`plugins/taobao.lpx`；合并器已把三份相同语义的规则去重为一条。
- 处理：从最终 Rewrite 产物移除该 HTTP 规则，因为 Rule 已在相同 HTTP URL 前缀处终止请求。未删除其他 HTTPS 规则。

### Rule 内部：Huya HTTPDNS 子集重复

- 保留较宽的 HTTP Rule：`^http://cdn.wup.huya.com/launch/queryHttpDns`
- 移除被其完全包含、动作相同的窄 Rule：`^http://cdn.wup.huya.com/launch/queryHttpDns$`
- 来源：保留的 `Plugin/Block_HTTPDNS.lpx` 与 `Plugin/Remove_ads_by_keli.lpx`。
- 处理：窄 Rule 只有在宽 Rule 精确存在时才移除；来源追踪会记录本地排除原因。

### 闲鱼：旧版整接口规则遮挡新版精细规则

追溯到 Romeo `plugins/goofish.lpx` 与 Kelee `Plugin/FleaMarket_remove_ads.lpx`。移除旧规则，保留新版精细处理：

- `idle.playboy.recommend/2.0`：旧响应字段清理被新版 `/recommend/` 请求拒绝覆盖。
- `idle.local.home.top`：旧整接口请求拒绝会阻止新版保留指定首页卡片的响应过滤。
- `idlemtopsearch.search.discover/1.0`：旧请求拒绝会阻止新版只删除 `MarketHotSpot` 的响应过滤。
- `idle.trade.full.info`：旧的排除 `bannerVO` 响应过滤，被新版只保留订单状态、地址和订单信息组件的 allow-list 过滤覆盖。

### 高德：相同路径重复命中

- 移除旧的 `m5.amap.com` 三路径规则；R-Store 基础规则已覆盖所有 `m数字.amap.com` 主机上的同三条路径。
- 移除旧的 `m5-zb.amap.com/.../transportation/diversion/resource/driving` 单路径规则；新版分组 matcher 已包含该路径。
- 将高德主页面分组 matcher 收窄到仅保留 `main-page-aiqs` 与 `usr-profile-fc/homeV2`。原有 `main-page-assets`、`main-page-location`、`ridewalk-end-fc` 已由 R-Store 基础 matcher 覆盖，没有删除仍有独立覆盖价值的路径。

## Rule / Rewrite / MITM 对照增强

`deep_audit.py` 新增独立 `URL-REGEX REJECT/DROP Rule` 与 Rewrite matcher 的对照：
- 只有 Rule 是固定字面 URL 前缀、并覆盖 Rewrite 的所有协议分支时，才标记为“完全覆盖”。
- HTTP Rule 与 `https?://` Rewrite 只相交 HTTP 分支时，标记为“部分协议交集”，不推断 Rewrite 全部失效。
- AND 复合 Rule、复杂动态正则和未能证明包含关系的情况不会自动删除。
- 原有 DOMAIN / DOMAIN-SUFFIX / DOMAIN-KEYWORD / IP-CIDR 与 MITM hostname 的交叉审计继续保留。

## 明确保留的项目

- Huya 的 HTTPS Rewrite 保留：HTTP URL-REGEX Rule 并不能覆盖 HTTPS 分支。
- 携程 `m.ctrip.com` 的两条 HTTPS Rewrite 暂不删除。该 hostname 被共享 MITM 风险策略有意跳过；仅凭“不在 MITM hostname”不能证明请求阶段 Rewrite 一定无效，也不能证明删除安全。需要独立验证 Loon 对该请求阶段规则的处理后再决定。
- `*.iqiyi.com` 与 `-i.vip.iqiyi.com` 是正向 MITM 通配与显式负向例外，不当成重复 hostname 删除。
- 其他仅有 URL/域名交集、但无法证明其中一条完全覆盖另一条的规则先保留。

## 自动化与验证边界

本轮修改放在合并后的持久化覆盖层，防止日常上游同步重新导入已确认的遮蔽规则；`finalize_provenance.py` 将把确认的 Rule 排除和 Rewrite 覆盖记录到 provenance。测试要求清理操作幂等、覆盖项缺失时失败关闭。

CI 完成后，以 PR 的生产构建预检、深度审计报告和最终生成的 `allAdRewrite.plugin` 为验收依据。静态审计不能替代 iPhone / Loon 真机回归，因此本报告不声称已实机验证。

## 本轮追加清理：同阶段 Rewrite 覆盖命中（2026-12-21）

### 滴滴个人中心布局：v5 旧处理被 v\\d 新处理覆盖

- 旧规则来源：Romeo `plugins/didi.lpx`，仅匹配 `/common/v5/usercenter/layout`，删除 `center_marketing_card`、`center_tool_card`、`center_widget_list`、`center_res_light_guide`。
- 新规则来源：`Plugin/DiDi_remove_ads.lpx`，匹配 `/common/v\\d/usercenter/layout`，覆盖 v5，并以 allow-list 保留指定卡片、筛选钱包卡片。
- 两条规则处于同一响应阶段。旧规则额外删除 `center_tool_card`，而新规则明确把该卡片列入保留项，构成重复处理及行为冲突。
- 处理：仅当新版 v\\d 规则存在且唯一时，移除旧 v5 规则；新版规则缺失时保留旧规则，出现未审阅变体时失败关闭。

### 招商银行模块接口：HTTPS 子集规则

- 保留：`https?://mbmodule-openapi.paas.cmbchina.com/graphic/v2/module/graphic` 的通用协议 matcher。
- 移除：同路径的 HTTPS-only matcher。
- 两条 matcher 的大小写标志一致，通用规则覆盖 HTTPS 子集；清理只在保留规则精确存在时执行。

这两项均为静态覆盖分析和回归测试结果，尚不等同于 iPhone / Loon 真机验证。


### 生产产物复核补充（2026-12-21）

- 首次合并后的生产产物显示，滴滴 v5 旧规则仍然存在：旧的 DidiAds 脚本触发器已不在上游输入中，原清理函数因此走了保留原始行的提前返回分支。
- 修正：把已验证的 v5 覆盖清理从该条件分支中独立出来，在主覆盖流程中无条件调用；只在 v\\d 新规则存在时删除旧规则。
- 新增整包 `apply()` 回归断言，要求最终插件不含旧 v5 规则且保留 v\\d 新规则。
