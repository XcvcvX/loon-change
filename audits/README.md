# 审计与历史记录索引

优化审计报告按阶段归档，避免所有批次文件堆在同一目录。报告记录历史实现与验证范围，不参与 Loon 运行时加载；当前行为以主分支代码和自动化测试为准。

## 阶段归档

- [第十二阶段（20 份报告，进行中）](phase12/README.md)：单一综合插件策略、运行时 Body / Script / MITM / Rewrite 成本审计与性能门禁。

- [第九阶段（4 份报告）](phase9/README.md)
- [第十阶段（74 份报告）](phase10/README.md)
- [第十一阶段（111 份报告）](phase11/README.md)

## 综合历史汇总

- [optimization history part1](optimization-history-part1.md)
- [optimization history part2](optimization-history-part2.md)
- [optimization history part3](optimization-history-part3.md)

## Xingjiu App 专项整理（2026-12-23）

- [Xingjiu 15 款 App 功能整合状态](xingjiu-15-app-functional-integration-2026-12-23.md)：记录本 PR 新增的本地响应处理、现有实现归属、二进制/请求阶段未迁移项及重复规则保留原因。
- [Xingjiu 剩余 10 款 App 补缺整合](xingjiu-10-app-gap-integration-2026-12-23.md)：只记录缺失功能的新增项，以及麦当劳、星巴克旧接口、锦江横幅、希尔顿旧开屏等已有规则的保留/跳过决策。

- [Xingjiu 25 款 App 规则覆盖审计](xingjiu-app-coverage-audit-2026-12-23.md)：逐项核对 15 款替换目标与 10 款增补目标的现有覆盖，区分 MITM 主机存在与实际规则处理能力。
- [Xingjiu 上游规则归属映射](xingjiu-rule-ownership-map-2026-12-23.md)：记录 25 款上游插件的配置项计数、共享依赖集群及高风险规则，避免误删淘宝/飞猪/盒马/大麦、点评/猫眼等共享逻辑。
- [Xingjiu App 实施计划](xingjiu-implementation-plan-2026-12-23.md)：定义 15 款专项替换、10 款仅补缺的实施边界、顺序和验证门槛。

## 当前审计（2026-12-22）

- [Rewrite 候选逐对完整包含与动作等价判定（2026-12-22）](rewrite-overlap-pair-analysis-2026-12-22.md)：对上轮 74 组/76 对交叉候选逐对记录完整匹配语言包含关系、Rewrite 阶段和动作等价；明确只有 2 对可安全去重，其余部分交集、跨阶段、动作差异及 unknown 均保留。行号对应清理前快照。

- [Rewrite 部分交集、动作差异与跨来源覆盖复核（2026-12-22）](rewrite-overlap-followup-cross-source-2026-12-22.md)：复核 48 对部分交集、25 对完整包含/等价但动作不同的规则，并追溯跨来源重复覆盖及 Rule/MITM/Rewrite 冲突；不将动作差异误删为重复项。\n\n- [Rewrite 全量重复命中与覆盖扫描（2026-12-22）](rewrite-full-scan-duplicate-coverage-2026-12-22.md)：基于最新主分支同步产物，扫描 2,198 条 Rewrite；确认 73 组交集均无安全删除项，识别百度开屏同匹配器不同动作冲突，并复核精确重复、JSON 路径重复和字面前缀覆盖。\n\n## 当前审计（2026-12-21）

- [Rewrite / Rule / MITM 重复命中与跨层覆盖复核（2026-12-23）](rewrite-rule-mitm-overlap-audit-2026-12-23.md)：基于 2,205 条 Rewrite 的最新生产产物复核 74 组交集、百度动作冲突、Rule/MITM/URL-REGEX 跨层候选及共享 Script/MITM 引用；本轮没有满足安全删除条件的规则。

- [Rewrite / Rule / MITM 跨段重叠审计（2026-12-21）](rewrite-rule-mitm-overlap-audit-2026-12-21.md)：以生成插件为基线，追溯 Rule 完全覆盖的 Rewrite、闲鱼旧版整接口规则、高德重复路径及 MITM 覆盖策略；新增 URL-REGEX Rule 与 Rewrite 交叉审计。

## 当前审计（2026-12-18）

- [拼多多请求风暴相关规则清理（2026-12-18）](pinduoduo-request-storm-rule-cleanup-2026-12-18.md)：根据设备测试移除 meta 域名、重复 hotquery 拦截、IPv4 HTTPDNS 泛规则及两条精确 IP 拦截，保留合并后的 HTTPS 查询规则和 IPv6 HTTPDNS。

- [Byteimg 泛广告域名规则范围审计（2026-12-18）](byteimg-ad-keyword-rule-scope-2026-12-18.md)：确认 \`-ad-\` + \`byteimg.com\` 是通用广告 CDN 主机名拦截，不是开屏专用规则；仅移除该泛匹配，保留更窄的广告域名和路径规则。

## 当前审计（2026-12-16）

- [非广告遥测类全局域名拦截清理（2026-12-16）](non-ad-telemetry-domain-block-cleanup-2026-12-16.md)：审计并移除 86 条与开屏广告交付无直接关系的全局统计、事件、日志、性能诊断及归因/SDK 域名拦截，同时保留实际广告投放与开屏素材规则。

## 当前审计（2026-12-14）

- [本地 Rule 排除项逐条来源核对（2026-12-14）](local-rule-exclusion-audit-2026-12-14.md)：核对 25 条本地排除的上游固定版本、原始文件/行号、守卫代码与理由。
- [IP-CIDR 硬拦截专项审计（2026-12-14）](ip-cidr-hardblock-audit-2026-12-14.md)：以当前生产插件及 Romeo 固定版本重新统计 222 条 IP 规则。
- [IP-CIDR 跨来源重叠审计（2026-12-14）](ip-cidr-cross-source-overlap-2026-12-14.md)：检查精确重复、动作冲突及不同网段范围重叠。
- [Meituan brandCpt 开屏图片覆盖（2026-12-14）](meituan-brandcpt-splash-image-coverage-2026-12-14.md)：当前美团外卖唯一设备验证的路径级开屏 Rewrite。

## 其他审计与维护记录

- [Manhuaren splash MITM coverage 2026-12-13](manhuaren-splash-mitm-coverage-2026-12-13.md)
- [amap rstore runtime optimization](amap-rstore-runtime-optimization.md)
- [dushu365 runtime optimization](dushu365-runtime-optimization.md)
- [redundancy audit 2026 11 26](redundancy-audit-2026-11-26.md)
- [repository structure and workflow maintenance 2026-12-03](repository-maintenance-2026-12-03.md)
- [RRTV response trigger audit 2026-12-13](rrtv-response-trigger-audit-2026-12-13.md)
- [IP-CIDR hard-block audit 2026-12-13（历史快照）](ip-cidr-hardblock-audit-2026-12-13.md)
- [IP-CIDR cross-source overlap audit 2026-12-13（历史快照）](ip-cidr-cross-source-overlap-2026-12-13.md)

> 历史报告保留其生成时的计数、来源版本和判断，不随当前规则自动改写。涉及当前规则数量、上游 commit 或生产行为时，请优先查看日期最新的专项报告以及主分支 `rule-provenance.json`。
