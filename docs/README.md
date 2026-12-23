# 文档索引

本目录保存项目使用说明、来源策略、运行边界和维护流程。Loon 实际加载的发行文件是根目录的 `allAdRewrite.plugin`；这里的 Markdown 只用于说明，不参与运行时。

## 项目与使用

- [上游来源清单](source-inventory.md)：R-Store base、独立 App 来源、兼容快照和合并优先级。
- [规则与安全策略](rule-policy.md)：开屏优先、重点 App 业务保护，以及 IP-CIDR、QUIC、MITM 的保守边界。
- [京东纯净规则](jdpure-loon.md)：JDPure 的来源版本、触发器归属、MITM 范围与设备回归边界。
- [Surge → Loon 转换器](surge-to-loon.md)：转换范围、未映射项处理、严格模式和样本验证。

## 维护与自动化

- [运行时性能原则](runtime-performance.md)：Script / Body / Rewrite / MITM 优化顺序、Loon 执行语义和测量边界。
- [自动构建与发布](automation.md)：生产同步、来源监控、Script v2 检查、Gist 发布和 CI 入口。
- [仓库目录与文件归属](repository-layout.md)：运行时路径、生成文件、维护输入和临时诊断文件的区别。
- [工具索引](../tools/README.md)：构建、优化、来源校验和审计脚本。
- [测试索引](../tests/README.md)：CI 测试组、fixture 与兼容路径。
- [审计报告索引](../audits/README.md)：当前专项审计与各阶段历史报告。

机器生成的来源、规则追溯和风险趋势资料见根目录的 `source-report.json`、`rule-provenance.json` 与 `rule-history.json`。这些文件有的由工作流更新，不应当作手工编辑的说明文档。
