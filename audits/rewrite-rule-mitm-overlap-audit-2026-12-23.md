# Rewrite / Rule / MITM 重复命中与跨层覆盖复核（2026-12-23）

## 基线与范围

- 生产同步运行：`51294343096`（2026-12-23）
- 主分支产物：`allAdRewrite.plugin`，本次读取的 blob：`1a2fac2bc1e3ab3d4bf2f877b913ea3fec8fe33e`
- 深度审计产物：`deep-audit-sync.json` / `deep-audit-sync.md`
- 审计覆盖：生成插件的 Rule、Rewrite、MITM、Script 与跨层关联；只读，不修改运行时规则。

## Rewrite 完整性与匹配关系

| 指标 | 结果 |
|---|---:|
| Rewrite 条目 | 2,205 |
| 成功解析 | 2,205 |
| 未解析 | 0 |
| 安全 URL 样本 | 10,657 |
| 生成匹配见证 | 10,718 |
| 交集候选组 / 配对分析 | 74 |
| 同阶段候选 | 65 |
| 跨阶段候选 | 9 |
| 动作等价配对 | 24 |
| 可安全去重配对 | **0** |
| 未证明的嵌套量词规则 | 3 |

配对关系为：等价 1 组、左侧包含于右侧 7 组、右侧包含于左侧 18 组、部分交集 48 组。完整包含不等于冗余：只有同阶段、完整语言覆盖且 Action 语义等价时才可去重。本轮没有满足全部条件的配对。

### 同匹配器、不同动作

当前只有一组归一化后相同的匹配器：

- Rewrite 第 1675 行：`^https?://mime\.baidu\.com/v\d/start_screen_ads/list` → `reject(404)`
- Rewrite 第 1678 行：同一匹配器 → `reject-dict`（空 JSON，200）

两种动作语义不同，不能按重复规则删除其中一条。应保留并继续作为动作冲突候选监测。

## Rule / Rewrite / MITM 跨层检查

### Rule 与 MITM / Rewrite 交叉候选

审计发现 5 条 DOMAIN REJECT 与 MITM 主机覆盖重叠：

- `ssp.soulapp.cn`：同时存在 DOMAIN REJECT、MITM hostname 和一条旧式 Rewrite（`/api/q`）。
- `dns.iqiyi.com`、`doh.iqiyi.com`、`dns.qiyipic.iqiyi.com`：被 `*.iqiyi.com` 覆盖。
- `dns.weibo.cn`：被 `*.weibo.cn` 覆盖。

其中只有 Soul 的组合同时命中 Rewrite/Script 触发器，是明确的跨层复核候选；其余四条属于域名拒绝与通配 MITM 覆盖共存。它们不自动等于无效规则：域名拒绝可能是有意阻断 DNS/广告请求，而通配 MITM 也可能服务同一主域的其他端点。

Loon 官方文档明确 Rewrite 在规则匹配前执行，因此不能仅凭 DOMAIN REJECT 与 Rewrite 同主机，就断言 Rewrite 被规则遮蔽。当前不删除上述规则或 hostname。

### URL-REGEX Rule 与 Rewrite

共发现 5 组部分协议/前缀交集，没有完整覆盖项：

- `amdc.m.taobao.com/amdc/mobileDispatch`：一条 Rule 与两个 appkey 专项 Rewrite 交集。
- `cdn.wup.huya.com/launch/queryHttpDns`：HTTP Rule 与 HTTP/HTTPS Rewrite 交集。
- `p.kuaidi100.com/mobile/mobileapi.do` 与 `/advertisement/`：HTTP Rule 与 HTTP/HTTPS Rewrite 交集。

这些 Rule 仍覆盖 Rewrite 未覆盖的协议或路径分支；部分动作也不同，不能直接删除或把 Rule 收窄为仅 HTTPS。

## MITM 与 Script 结构检查

| 指标 | 结果 |
|---|---:|
| MITM 正向唯一 hostname | 1,183 |
| MITM wildcard | 65 |
| 被 wildcard 覆盖的显式 hostname | 0 |
| 未被字面 Rewrite/Script 引用的 hostname 候选 | 130 |
| 动态或语义不明确的主机引用 | 381 |
| Script 触发器 | 334 |
| 唯一远程脚本 URL | 136 |
| 被多个触发器复用的脚本 URL | 50 组 |

脚本 URL 被多个不同路径复用是预期的共享处理器模式，不等于触发器重复。MITM 的 130 个未引用候选中，部分可能由动态主机、通用触发器或嵌入式引用使用；没有足够证据自动裁剪。

本轮对新整合的 Xingjiu 响应处理器也做了触发器检查：`app-response.js` 与 `ten-app-response.js` 各有多个独立路径触发器；未发现完全相同的 Script phase + matcher + script URL 触发器组。不同 App 共用同一个处理脚本属于有意复用，不做拆分。

## Rule 文本候选

Rule 区域另有两对仅大小写不同的 User-Agent 字符串：

- `httpdns*` / `Httpdns*`
- `httpsdns*` / `Httpsdns*`

当前项目没有对 Loon USER-AGENT 通配符值大小写等价作出可验证证明，因此仅记录为文本候选，不将其折叠为一条规则。

MITM hostname 清单未发现大小写归一化后的精确重复项。未发现可据此删除的 Rule 或 MITM 项。

## 决策

1. 本轮不修改生产 Rule、Rewrite、Script 或 MITM。
2. 不删除百度同匹配器不同动作规则。
3. 不把部分交集、跨阶段交集或 URL-REGEX 协议分支重叠误判为完整覆盖。
4. 不因共享脚本 URL 或 MITM 字面未引用而自动删除配置。
5. 不恢复任何拼多多 IP-CIDR / IP-CIDR6 REJECT 规则。
6. 后续只有出现完整匹配语言证明、相同阶段、相同 Action 语义和来源证据时，才执行自动去重。

本报告是 2026-12-23 主分支产物的静态审计，不代表 iPhone / Loon 真机业务验证，也不推断设备功耗收益。
