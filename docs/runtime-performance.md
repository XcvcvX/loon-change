# 运行时性能原则

## 目标

默认发行形态是一份完整的 `allAdRewrite.plugin`。优化目标是减少真实请求路径上的无效匹配、重复解析和不必要的数据处理，同时保持 App 功能与规则覆盖；不以插件数量、配置条目数或文件大小作为真实性能结论。

## 优化顺序

- **P0 — Script 与 Body 成本：** 追踪 Request / Response Script 的实际 Body 访问路径，检查宽泛触发器、第一命中遮蔽、重复 JSON 解析和无变化响应的重复序列化。
- **P1 — MITM 与 Rewrite：** 将 HTTPS 主机与实际 Rewrite / Script 用途关联；清理确定重复或被遮蔽的 matcher，保留动作差异、来源优先级与业务行为。
- **P2 — Rule 与外围资源：** 处理高复杂度正则、重复分流和已确认无效的远程依赖。普通 DOMAIN / DOMAIN-SUFFIX 不是首要优化对象，除非有明确冗余证据。

## Loon 执行语义

- HTTP Request Script 与 Response Script 分别选择；每个阶段按配置顺序选择第一条完整命中的规则，两个阶段不能合并统计。
- Cron、Network Changed 和 Generic 等非 HTTP 触发器不适用 HTTP 第一命中规则。
- `requires_body=true` 表示该 Script 需要等待对应的完整 Request / Response Body，不代表所有流量都会读取 Body；只有命中相关 Script 的流量才受影响。
- 单条 Rewrite 中以 `|` 连接的 Action 按从左到右执行。不同 Rewrite 规则之间的短路和覆盖顺序不在静态优化中擅自推断。
- MITM hostname 数量描述解密覆盖范围，不等于 CPU、内存或电量消耗。

## 验证与度量

每项优化应记录基线 commit、触发器 / matcher、关联脚本、执行阶段、Body 需求、变更前后行为、回归测试和静态审计结果。需要区分：

- **结构性变化：** 例如减少重复解析、无效遍历、Body 等待范围或 no-op 序列化。
- **设备实测：** iPhone / Loon 环境中的 CPU、内存、功耗、温度和业务表现。

没有设备侧数据时，只报告已验证的结构变化，不宣称节省了具体电量、CPU 百分比或温度。

## 历史记录与当前报告

2026-12-09 的历史基线为 723 条 Rule、2315 条 Rewrite、324 条 Script、1210 个 MITM hostname 和 136 个唯一远程脚本 URL。该数据只用于说明早期基线，不代表当前产物；当前条目统计以根目录 README 自动生成区块为准。

逐批优化说明按阶段保存在 [审计报告索引](../audits/README.md)，最近运行的 Runtime Contract / Performance 审计细节通过生产同步 Actions 的 Artifacts 提供。README 不再重复粘贴各批次的实现说明。
