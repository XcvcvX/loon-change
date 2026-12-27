# R-Store base × 独立 App 去广告合集（Loon）

本项目将 R-Store base 与经过筛选的独立 App 规则整合为**一份 Loon 综合插件**，由 GitHub Actions 自动构建、校验和同步。默认只需安装一个插件，不需要分别维护多个 App 订阅。

## 快速开始

1. 在 Loon 的插件页面添加以下订阅地址，或直接导入仓库中的 [allAdRewrite.plugin](https://raw.githubusercontent.com/XcvcvX/loon-change/main/allAdRewrite.plugin)：

   `https://raw.githubusercontent.com/XcvcvX/loon-change/main/allAdRewrite.plugin`
2. **只启用这一份综合插件。** 已整合的京东纯净、飞猪、百度地图、淘宝、阿里巴巴、菜鸟、Spotify、高德等功能不要再与旧的独立试用插件重复启用。
   JDPure 已整合进 `allAdRewrite.plugin`；详细说明见 [京东纯净规则说明](docs/jdpure-loon.md)。
3. 通过 Loon 更新插件。遇到 App 登录、图片、支付、导航或播放异常时，先停用定位问题，不要叠加整域拦截规则。

## 当前产物统计

以下统计由生产同步工作流自动更新，请勿手动修改区块内容。

<!-- AUTO_PLUGIN_STATS:START -->
**由 GitHub Actions 自动更新的最新产物统计**

| 区块 | 条目数 |
|---|---:|
| [Argument] | 176 |
| [Rule] | 571 |
| [Rewrite] | 2246 |
| [Script] | 348 |
| [MITM] hostname 条目 | 1184 |
| 唯一远程脚本 URL | 138 |
<!-- AUTO_PLUGIN_STATS:END -->

## 项目特点

- **单一发行产物：** 以 `allAdRewrite.plugin` 为统一入口，减少重复订阅和多插件之间的功能冲突。
- **来源可追溯：** 固定版本、来源映射、本地兼容快照与运行时依赖均纳入校验。
- **先保业务，再清广告：** 优先处理有证据的开屏和广告请求，保护登录、搜索、商品图片、支付、地图与媒体播放。
- **保守自动化：** 构建和审计发现异常时优先阻止发布，不会仅凭静态候选自动删除规则或 MITM 主机。

来源范围与合并顺序见[上游来源清单](docs/source-inventory.md)，拦截边界见[规则与安全策略](docs/rule-policy.md)。

## 仓库导航

| 文档 | 内容 |
|---|---|
| [文档索引](docs/README.md) | 用户说明与维护文档总入口 |
| [上游来源清单](docs/source-inventory.md) | 上游组成、固定来源与合并优先级 |
| [规则与安全策略](docs/rule-policy.md) | 开屏优先、业务保护、IP-CIDR、QUIC 与 MITM 边界 |
| [运行时性能原则](docs/runtime-performance.md) | Script / Body / Rewrite / MITM 的优化顺序与测量边界 |
| [自动构建与发布](docs/automation.md) | Actions 工作流、定时任务、发布门禁和报告 |
| [仓库目录与文件归属](docs/repository-layout.md) | 哪些文件可整理、哪些路径属于构建或运行时契约 |
| [工具索引](tools/README.md) | 构建、优化、校验与审计脚本 |
| [测试索引](tests/README.md) | CI 测试分组、fixture 与兼容路径 |
| [审计报告索引](audits/README.md) | 按阶段归档的专项审计与历史记录 |
| [规则来源追溯](rule-provenance.json) | 逐条 Rewrite / Script / Rule 的来源与后处理记录 |
| [上游版本报告](source-report.json) | 本轮构建采用的上游版本与依赖信息 |

## 本地检查

```bash
python3 tools/run_ci_tests.py --list
python3 tools/run_ci_tests.py pr-unit
python3 tools/check_script_v2.py allAdRewrite.plugin
python3 tools/validate_plugin.py allAdRewrite.plugin
```

完整测试分组和生产同步上下文见 [tests/README.md](tests/README.md)；不要把依赖工作流暂存文件的专项测试当作普通本地全仓测试。

## 自动更新与安全边界

生产同步每日执行两次，并在 PR / main 推送时运行相应检查；只有构建、来源校验和回归测试通过后才发布。生产插件同步成功后，再由独立工作流同步 Gist。详见[自动构建与发布](docs/automation.md)。

静态检查不能代替 Loon 真机验证。项目不允许无 App / 域名范围的全局 UDP/443 REJECT；拼多多已移除的 IP-CIDR / IP-CIDR6 REJECT 规则不得从上游或旧快照恢复。复杂正则、动态主机和共享 CDN 的实际命中仍需结合日志与业务回归判断。

完整的阶段性优化记录和逐批证据统一收录在[审计报告索引](audits/README.md)，不再重复堆放在本 README。
