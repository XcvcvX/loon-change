# 仓库结构与文件归属

本仓库的默认发行产物是根目录的 `allAdRewrite.plugin`。其他目录用于保存来源、运行时依赖、构建工具、回归测试和审计资料。除非有明确的引用迁移计划，不要只为目录看起来更整齐就移动文件：Loon 插件、GitHub Actions、Python 测试和 Gist 发布工作流都可能通过固定路径引用它们。

## 顶层结构

| 路径 | 主要职责 | 维护方式 |
|---|---|---|
| `allAdRewrite.plugin` | 单一综合 Loon 插件发行文件 | **生成文件**；由生产同步工作流构建并替换 |
| `README.md` | 安装入口、产物统计、项目特点与文档导航 | 手工维护；统计区由 CI 自动更新 |
| `tools/` | 来源抓取/验证、插件合并、本地覆盖、性能优化和审计工具 | 手工维护；工具入口集中登记在 [tools/README.md](../tools/README.md) |
| `tests/` | 单元测试、集成测试、fixture、测试分组与兼容路径 | 手工维护；分组唯一来源为 [ci_test_suites.json](../tests/ci_test_suites.json) |
| `scripts/` | 被综合插件引用的本地 JavaScript 运行时处理器 | 手工维护或由固定上游优化器生成；URL 路径属于发行契约 |
| `sources/` | 固定来源插件、依赖缓存、兼容快照和上游元数据 | 手工维护的来源缓存；工作流按注册表、分支或固定 commit 追踪/校验 |
| `patches/` | 针对上游脚本或插件资源的可重复补丁 | 手工维护；同步前检查补丁能否精确应用 |
| `docs/` | 项目原则、来源策略、性能与自动化说明 | 手工维护；入口见 [文档索引](README.md) |
| `audits/` | 当前风险审计与按阶段归档的优化历史 | 手工维护；历史报告必须注明其快照日期和验证范围 |
| `.github/workflows/` | PR 检查、生产同步、Script v2 校验和 Gist 发布 | 手工维护；更改必须通过对应工作流验证 |
| `romeo_resource_map.json` | Romeo 来源插件、历史合并槽及运行时依赖的映射清单 | 手工维护；来源变更必须同步测试与 source report |
| `source-report.json` | 本轮固定上游 commit、插件/依赖文件和完整性信息 | **生成文件**；由生产同步工作流更新 |
| `upstream_sources.json` | 需要追踪的上游仓库、固定版本、文件映射和更新策略 | 手工维护；只定义监控目标，不授权自动替换来源 |
| `source-watch-report.json` | 上游 HEAD、文件指纹、固定版本漂移和兼容快照候选报告 | **生成文件**；独立只读监控工作流更新，不触发生产同步 |
| `rule-provenance.json` | 每条规则的来源、重复/覆盖、转换和排除事件 | **生成文件**；由合并与最终来源对账工具更新 |
| `rule-history.json` | 最近 30 次成功同步的变化趋势基线 | **生成文件**；由风险历史工具更新 |
| `optimization_invariants.json` | 本地运行时优化不得破坏的行为不变量 | 手工维护；必须有对应回归测试 |
| `optimization_output_invariants.json` | 最终插件必须保留的结构/行为标记 | 手工维护；由最终产物校验读取 |

## 文档分工

- 根目录 [README](../README.md) 只放安装、当前产物统计、主要特点和快速导航。
- `docs/` 说明来源组成、规则安全原则、运行时设计和自动化流程。
- `tools/README.md` 与 `tests/README.md` 分别索引可执行工具和测试分组。
- `audits/README.md` 负责索引按阶段归档的专项报告；历史实现细节不复制到根 README。

## 文件生命周期

### 维护者编辑的输入

`tools/`、`tests/`、`docs/`、`audits/`、`sources/`、`scripts/`、`patches/`、映射清单和不变量清单属于可审查的输入或证据。对这些文件的修改应保留来源、目的和验证范围。

### 构建生成的输出

`allAdRewrite.plugin`、`source-report.json`、`rule-provenance.json` 和 `rule-history.json` 会由生产构建重建。不要只手工修改生成产物来修复问题；应修改来源、优化器或本地覆盖，再让 CI 生成正式结果。README 的 `AUTO_PLUGIN_STATS` 区域也由校验器更新，不应手工维护统计数字。

### 临时诊断文件

`rule-diff.json`、`source-health.json`、`rule-risk.json` 及深度/性能审计 JSON/Markdown 通常作为 GitHub Actions Artifacts 上传，不长期提交到根目录。查看完整细节请打开对应 Actions 运行记录的 Artifacts。

## 目录变更规则

1. **先搜索引用，再改路径。** 检查 `sync.yml`、Gist 工作流、插件中的 raw URL、测试符号链接、导入语句和本地覆盖脚本。
2. **运行文档与代码链接检查。** `tests/test_documentation_links.py` 检查主要索引中的相对 Markdown 链接；它不能替代对插件 URL、JSON 映射和 GitHub Actions 路径的专项校验。
3. **保持生成与输入分离。** 不要把临时诊断结果当作源文件，也不要将历史快照覆盖为当前状态报告。
4. **历史报告不可伪装为当前事实。** 每份审计应注明采样日期、固定上游版本、统计对象、限制和“是否修改生产规则”。
5. **运行时资源路径是接口。** 如果移动 `scripts/` 或依赖文件，必须同步更新插件中的远程 URL、Gist 资源发现逻辑、测试与 README；CI 通过后再合并。
