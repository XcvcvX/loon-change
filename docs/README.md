# 文档索引

本目录保存面向使用者和维护者的说明。生产规则以根目录的 `allAdRewrite.plugin`、生成流程、来源追溯与自动化测试为准；文档描述使用方法和设计约定，不会被 Loon 直接加载。

## 使用与专项功能

- [京东纯净规则：已合并至综合插件](jdpure-loon.md)：JDPure 的来源版本、触发器归属、MITM 范围与设备回归边界。
- [Surge → Loon 转换器](surge-to-loon.md)：支持范围、未映射项处理、严格模式和真实样本验证记录。

## 仓库维护

- [仓库结构与文件归属](repository-layout.md)：根目录、`tools/`、`tests/`、`sources/`、`scripts/`、`audits/` 的职责，以及哪些文件由构建自动生成。
- [工具索引](../tools/README.md)：构建、优化、来源校验和风险审计脚本。
- [测试索引](../tests/README.md)：CI 测试组、fixture 和文档链接检查。
- [审计报告索引](../audits/README.md)：当前报告与历史阶段归档。

## 机器生成的维护资料

- [source-report.json](../source-report.json)：固定上游 commit、路径、文件和依赖完整性信息。
- [rule-provenance.json](../rule-provenance.json)：逐条 Rewrite、Script 和 Rule 来源及合并后处理结果。
- [rule-history.json](../rule-history.json)：最近成功同步的规则变化趋势，不是生产规则本身。

需要了解插件如何构建、同步和发布时，请从根目录 [README](../README.md) 的“自动更新”及“安全边界”章节开始。
