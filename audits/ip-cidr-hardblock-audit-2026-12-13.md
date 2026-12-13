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

注意：当前来源报告能追溯到来源组，但 `rule_events` 对这些 IP 规则没有逐条填入 `source_file` 和原始行号。因此不能仅凭 `source_entry_index` 把每个 IP 精确归到某个插件文件。后续应补齐规则级文件/行号追溯，并增加构建一致性测试。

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

**判断：这是来源文件与构建产物之间需要进一步查明的差异。** 不能说当前综合插件已经封锁这两个 IP，也不能在未查明构建遗漏原因、未核验业务用途前，直接把它们补回生产规则。用户如果在美团遇到这两个 IP 的问题，故障来源也可能是其他已安装规则/插件，而不是当前 `allAdRewrite.plugin` 中这组 IP。

上游文件：
https://github.com/ifflagged/Romeo/blob/58187090c323c52999634ad864ce0772da93634e/Modules/Loon/ZenmoFeiShi/MT.lpx

## 重点 App 误伤审查原则

- **滴滴：** 上游独立插件包含多条 /32 IP REJECT。即使来源是滴滴插件，合并后的 IP 规则仍是全局 IP 匹配；需保护叫车、定位、地图、价格预估、订单和支付。
- **拼多多：** 上游独立插件包含大量 /32 IP REJECT。需保护商品图片、搜索、详情、购物车、下单和支付；不能只根据来源插件名认定 IP 只被拼多多使用。
- **高德、YouTube、京东、百度：** 本轮未发现足够证据把当前 223 条 IP 规则逐条映射到这些 App 的特定业务请求。应先补全逐条来源与目标域名/请求证据，再做真机回归；不凭 IP 所属 ASN 猜测业务归属。
- **美团：** 当前最终产物只包含上述 8 条 /32；用户提到的另外 2 条只在已核实的 Romeo 上游 MT 插件文件中看到。

## 本轮处理结论

1. **没有修改任何生产 IP 规则。** 不以“看起来可疑”为理由批量删除，也不把历史上游 IP 直接加入当前插件。
2. 已确认最值得优先追踪的是 `203.107.1.0/24` 的全局 HTTPDNS 影响面，以及美团 MT 上游 10 条与最终产物 8 条之间的差异。
3. 下一步工程任务应是：为所有 Rule/IP 事件补齐 `source_file`、原始行号、上游 commit；为源文件 Rule 数与最终产物建立可解释的逐条差异校验；只有证据充分后才调整生产规则。
4. 明确域名规则、用户目前没有遇到问题的 HTTPDNS/QUIC 现状保持不变。

静态审计不能代替 Loon 真机命中日志或 App 业务回归；本报告不声称已验证这些 IP 在当前网络中仍然承载广告。
