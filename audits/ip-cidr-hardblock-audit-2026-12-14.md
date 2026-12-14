# IP-CIDR 硬拦截专项审计（2026-12-14）

## 当前生产快照

本报告以主分支当前 `allAdRewrite.plugin` 和对应 `rule-provenance.json` 为准，不沿用 2026-12-13 旧报告的规则数量。

- 生产同步提交：[`8731c0491a564c91c7145684f5a44dd39d73dbbd`](https://github.com/XcvcvX/loon-change/commit/8731c0491a564c91c7145684f5a44dd39d73dbbd)
- 综合插件 Blob SHA：`bf254194294c299d2511cc8ed4ceaac7b8459e9e`
- Romeo 固定来源版本：[`1c29096a829a38d83dc5bdf6dda83aae91ad9a62`](https://github.com/ifflagged/Romeo/tree/1c29096a829a38d83dc5bdf6dda83aae91ad9a62)

### 最终产物数量

| 项目 | 数量 |
|---|---:|
| IP-CIDR / IP-CIDR6 总数 | **222** |
| IPv4 | 210 |
| IPv6 | 12 |
| IPv4 单地址 /32 | 209 |
| IPv6 单地址 /128 | 12 |
| IPv4 非单地址网段 | 1（`203.107.1.0/24`） |
| REJECT | 217 |
| DIRECT | 5 |

这些是全局 IP 匹配项。来源插件的名字（例如 Didi / PDD / Meituan）不会让裸 `IP-CIDR` 自动变成 App 级规则；只要其他 App 连接到同一 IP，也可能命中。不能把上游插件名当作 IP 专属归属证明。

## 来源账本核对

来源账本共包含 228 条 IP 规则事件：

| 状态 | 数量 | 说明 |
|---|---:|---|
| `included` | 222 | 进入当前综合产物 |
| `excluded_local_override` | 3 | 三条美团 IP 由明确本地策略排除 |
| `excluded_safety_guard` | 2 | 腾讯云 HTTPDNS 的两个精确 IPv4 地址由安全门禁排除 |
| `duplicate_exact` | 1 | 与滴滴来源完全相同的 HTTPDNS IP 去重 |

最终 222 条按来源文件分布：

| 来源文件 | 最终保留 |
|---|---:|
| Romeo Didi `plugins/didi.lpx` | 33 |
| Romeo Meituan `plugins/meituan.lpx` | 30 |
| Romeo Pinduoduo `plugins/pdd-filter.lpx` | 87 |
| Romeo Soul `plugins/soul-new.lpx` | 5 |
| Romeo HTTPDNS `Plugin/Block_HTTPDNS.lpx` | 64 |
| Romeo 广告平台 `Plugin/BlockAdvertisers.lpx` | 1 |
| Romeo 通用去广告 `Plugin/Remove_ads_by_keli.lpx` | 2 |
| **合计** | **222** |

## 上游逐条对照

所有以下对照均使用 Romeo 固定 commit `1c29096a829a38d83dc5bdf6dda83aae91ad9a62` 的原始插件文本；精确对照规则字符串，不以来源文件名推断实际流量用途。

| 上游插件 | 上游 IP 规则 | 当前最终保留 | 差异 |
|---|---:|---:|---|
| `Modules/Loon/ishowshu/didi.lpx` | 33 | 33 | 全部保留 |
| `Modules/Loon/ishowshu/pdd-filter.lpx` | 87 | 87 | 全部保留 |
| `Modules/Loon/ZenmoFeiShi/MT.lpx` | 33 | 30 | 3 条本地明确排除 |
| `Modules/Loon/Kelee/Official/Block_HTTPDNS.lpx` | 67 | 64 | 2 条安全排除、1 条跨来源精确重复 |

### 美团三条本地排除

| 原始规则 | Romeo 行号 | 当前状态 | 理由 |
|---|---:|---|---|
| `202.90.108.13/32` | 22 | `excluded_local_override` | 用户批准的 3.5.4.1028 checkout-isolation 策略 |
| `202.90.110.46/32` | 23 | `excluded_local_override` | 同一临时 checkout-isolation 策略 |
| `103.37.155.60/32` | 42 | `excluded_local_override` | 启动隔离诊断排除；PR #796/#797/#798 已记录 |

对应原始上游文件：`Modules/Loon/ZenmoFeiShi/MT.lpx`。这些是有意排除，不是合并器漏抓；只有新的设备证据才能支持是否恢复。

### HTTPDNS 两条安全排除

`Block_HTTPDNS.lpx` 中的 `119.29.29.98/32` 与 `119.29.29.99/32` 未进入最终插件，账本状态为 `excluded_safety_guard`。本报告不把它们描述成广告 IP；它们属于腾讯云 HTTPDNS 活跃端点的安全保护例外。

### 唯一精确重复

`139.199.240.84/32` 同时出现在：
- Romeo Didi `Modules/Loon/ishowshu/didi.lpx:13`；
- Romeo HTTPDNS `Modules/Loon/Kelee/Official/Block_HTTPDNS.lpx:206`。

两边动作均为 `REJECT,no-resolve`，通用 HTTPDNS 来源的重复项标记为 `duplicate_exact`，最终只保留一条。此重叠不证明地址只服务滴滴或只服务 HTTPDNS。

## 高风险范围观察

`203.107.1.0/24` 是当前唯一非单地址 IPv4 网段，覆盖 256 个地址，来源为通用 HTTPDNS 插件。它不应被表述为“专用广告 IP 段”；更合适的风险分类是 HTTPDNS/网络解析基础设施的全局拦截。用户没有提供当前连接故障证据，本轮不删除、不缩小，也不改为 DIRECT。

其他 209 条 IPv4 /32 与 12 条 IPv6 /128 仍应视为全局 IP 层规则。即使某条来自专项 App 插件，也不能证明它只会影响该 App。

## 本轮结论

1. 当前 IP 总数为 222，而 2026-12-13 报告中的 223 是旧构建快照，不再是当前主分支数字。
2. Didi 33/33、PDD 87/87 上游 IP 条目全部进入最终产物；Meituan 33 条中 30 条保留、3 条明确排除。
3. HTTPDNS 67 条上游规则事件中，64 条保留、2 条安全排除、1 条与 Didi 精确重复。
4. 没有因为静态 ASN/云厂商归属而删除、恢复或扩大生产 IP 规则。
5. 本报告是静态来源和地址清单审计；不等于当前网络实际命中、服务器仍承载广告或设备业务安全的证明。重点 App 的最终评估仍需 Loon 连接日志与真机回归。
