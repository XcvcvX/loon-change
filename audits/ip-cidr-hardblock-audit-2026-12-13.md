# IP-CIDR 硬拦截专项审计（2026-12-13）

## 审计范围

只检查默认分支当前生成产物 `allAdRewrite.plugin` 中的 `IP-CIDR` / `IP-CIDR6` 规则，以及其来源追溯和重点 App 误伤面。本报告不把 HTTPDNS、QUIC 或明确域名规则作为本轮批量修改目标，也不把静态风险推断写成已发生故障。

## 当前产物静态盘点

当前 `allAdRewrite.plugin` 共 **223 条 IP 规则**：

| 项目 | 数量 |
|---|---:|
| IPv4 | 211 |
| IPv6 | 12 |
| IPv4 单地址 /32 | 210 |
| IPv6 单地址 /128 | 12 |
| 非单地址网段 | 1（`203.107.1.0/24`） |
| REJECT | 218 |
| DIRECT | 5 |

规则均为 IP 层匹配；来源插件的 App 名称不会让最终的裸 `IP-CIDR` 自动获得 App 级作用域。除非 Loon 规则本身带有可靠的请求约束，否则此类 IP 规则可能影响连接到同一地址的其他 App。

## 来源追溯盘点

当前 `rule-provenance.json` 对 IP 相关来源事件的统计：

- 226 条输入事件；
- 223 条进入最终产物；
- 2 条被现有安全门禁排除；
- 1 条精确重复被去重。

最终 223 条中，来源组为：
- `aoomee`（历史兼容槽，现映射到 ifflagged/Romeo 独立 App 插件）：156 条；
- `zmjgen`（历史通用槽，现映射到 Romeo 的 Kelee 通用插件）：67 条。

**后续来源追溯已补齐（2026-12-13）：** 当前 `rule-provenance.json` 的 226/226 条 IP 规则事件均已包含精确来源文件、原始 1-based 行号和原始规则文本；未映射事件为 0。当前 223 条生效规则按来源文件分布为：滴滴 33、美团 31、拼多多 87、Soul 5、通用 HTTPDNS 64、通用广告拦截 1、通用去广告 2。另有 1 条精确重复和 2 条安全门禁排除。后续构建已对 Romeo IP 事件缺失上述字段设置 fail-closed 校验。

### 已核实的通用来源

`zmjgen` 对应的三个上游通用插件为：

- `Modules/Loon/Kelee/Official/Block_HTTPDNS.lpx`
- `Modules/Loon/Kelee/Official/BlockAdvertisers.lpx`
- `Modules/Loon/Kelee/Official/Remove_ads_by_keli.lpx`

其中 `Block_HTTPDNS.lpx` 的说明明确将自己定位为所有去广告插件的 HTTPDNS 依赖拦截器。其规则中包含大量直接 IP REJECT，不是仅针对某个 App 的规则。

## 高优先级候选

### 1. `203.107.1.0/24`：唯一的宽网段拦截

- 当前产物：`IP-CIDR,203.107.1.0/24,REJECT,no-resolve`。
- 上游位置：`Block_HTTPDNS.lpx`，属于通用 HTTPDNS 来源。
- 影响范围：/24 覆盖 256 个 IPv4 地址，不是单 IP。
- 外部网络资料将该网段归属到 AS37963（Hangzhou Alibaba Advertising Co.）；公开反向解析记录还将网段内部分地址指向 `resolvers-cn.httpdns.aliyuncs.com`、`httpdns-sc.aliyuncs.com` 等 HTTPDNS 主机。

来源参考：
- https://ipinfo.io/ips/203.107.1.0/24
- https://robtex.com/en/as-numbers/AS45102/prefixes/203.107.1.0-24

**判断：高风险、但用途明确为 HTTPDNS 基础设施拦截。** 不能把它归类成“只承载广告的 IP”。用户目前没有反馈这组 HTTPDNS 规则造成故障，因此本次不删除、不缩小，也不改为 DIRECT；后续只需将它列为跨 App 网络调度回归项，不能把它误写成已经发生故障。

### 2. 美团 `202.90.*`：上游与最终产物存在差异

已核实的上游文件：
- 仓库映射：`romeo_resource_map.json` 中 `meituan.lpx` 指向 `Modules/Loon/ZenmoFeiShi/MT.lpx`。
- 固定来源版本：`ifflagged/Romeo` commit `58187090c323c52999634ad864ce0772da93634e`。
- 上游插件头部标注版本 `美团App 12.67.403`、更新日期 `2026.10.25`。
- 上游文件的 Rule 段包含 10 条 `202.90.*` /32 REJECT，其中包括用户举例的 `202.90.108.13/32` 和 `202.90.110.46/32`。

但当前 `allAdRewrite.plugin` 只包含以下 8 条美团 `202.90.*` /32：

```
202.90.108.69
202.90.110.45
202.90.108.68
202.90.110.48
202.90.108.67
202.90.110.36
202.90.108.54
202.90.108.55
```

`202.90.108.13` 和 `202.90.110.46` 当前不在最终产物中，也没有被最终产物里的其他 IPv4 CIDR 网段覆盖。

**判断：这两条并非合并器漏抓，而是被仓库本地覆盖明确移除。** `tools/apply_local_overrides.py` 中的 `MEITUAN_LEGACY_HTTPDNS_IP_RULES` 与 `remove_meituan_legacy_httpdns_ip_rules()` 在 [Rule] 阶段删除这两个精确 /32；旁边的注释标记为“Temporary 3.5.4.1028 checkout isolation”。因此当前最终插件确实不拦截这两个地址，这是一个有意的临时策略排除。不能把它描述为上游缺失或 CI 构建遗漏，也不能仅凭上游存在就自动恢复。是否结束这项临时隔离，应结合美团当前连接日志与用户体验判断。

上游文件：
https://github.com/ifflagged/Romeo/blob/58187090c323c52999634ad864ce0772da93634e/Modules/Loon/ZenmoFeiShi/MT.lpx

### 3. 滴滴 / 拼多多 / 美团上游 IP 清单逐条比对

以当前固定 Romeo commit `58187090c323c52999634ad864ce0772da93634e` 的三个上游插件为基准，对每条 IP 规则与当前 `allAdRewrite.plugin` 做精确文本匹配：

| 上游插件 | 上游 IP 条数 | 当前产物匹配数 | 未匹配 |
|---|---:|---:|---:|
| 滴滴 `Modules/Loon/ishowshu/didi.lpx` | 33 | 33 | 0 |
| 拼多多 `Modules/Loon/ishowshu/pdd-filter.lpx` | 87 | 87 | 0 |
| 美团 `Modules/Loon/ZenmoFeiShi/MT.lpx` | 33 | 31 | 2 |

美团缺失的两条即 `202.90.108.13/32`、`202.90.110.46/32`。因此本轮确认：滴滴和拼多多这两个上游插件的 IP 清单均完整出现在当前综合产物；美团清单有两条未进入最终产物。

这项比对只证明规则是否出现在最终文件，不证明这些 IP 当前仍是广告服务器，也不证明它们只服务于对应 App。裸 IP-CIDR 仍然是全局 IP 匹配；即使规则来自滴滴或拼多多专项插件，也不能据此认为它只影响该 App。

## 重点 App 误伤审查原则

- **滴滴：** 当前产物包含上述 33 条上游 /32 IP REJECT。需保护叫车、定位、地图、价格预估、订单和支付。
- **拼多多：** 当前产物包含上述 87 条上游 /32 IP REJECT。需保护商品图片、搜索、详情、购物车、下单和支付；不能只根据来源插件名认定 IP 只被拼多多使用。
- **高德、YouTube、京东、百度：** 本轮未发现足够证据把当前 223 条 IP 规则逐条映射到这些 App 的特定业务请求。应先补全逐条来源与目标域名/请求证据，再做真机回归；不凭 IP 所属 ASN 猜测业务归属。
- **美团：** 当前最终产物只包含上述 31 条上游 IP 规则中的 31 条，另外两条未进入最终产物。

### 来源追溯缺陷（本轮追加核实）

在核实上述两条规则时，发现 Romeo App Rule 来源行号映射存在一行偏移：滴滴 `didi.lpx` 中被本地安全逻辑排除的 `DOMAIN,as.xiaojukeji.com,REJECT` 仍被来源索引构建器计入，导致其后的 App 规则来源行号错位。该缺陷不改变最终规则文本，但会污染来源审计。修复后，来源索引将同步跳过同一条被排除规则，并为显式排除事件保留原始来源元数据。

另一个审计缺口是最终产物对比阶段会静默丢弃“合并阶段存在、最终产物不存在”的 Rule 事件。本轮将这两条美团 IP 记录为 `excluded_local_override`，并把未知的后处理删除保留为 `excluded_post_merge_unclassified`，避免今后再次把有意删除误判为构建遗漏。

## 本轮处理结论

1. **没有修改任何生产 IP 规则。** 不以“看起来可疑”为理由批量删除，也不把历史上游 IP 直接加入当前插件。
2. 已确认最值得优先追踪的是 `203.107.1.0/24` 的全局 HTTPDNS 影响面，以及美团 MT 上游 33 条与最终产物 31 条之间的差异。
3. 已完成 Romeo IP 规则的来源文件/原始行号追溯与构建门禁；后续继续补齐其他来源的规则级映射，并对跨来源相同 IP 做自动化只读审计。只有证据充分后才调整生产规则。
4. 明确域名规则、用户目前没有遇到问题的 HTTPDNS/QUIC 现状保持不变。

静态审计不能代替 Loon 真机命中日志或 App 业务回归；本报告不声称已验证这些 IP 在当前网络中仍然承载广告。
