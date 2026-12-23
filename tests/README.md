# 测试目录索引

本目录包含仓库的 Python 回归测试和 fixture。主要文档索引中的相对链接由 `test_documentation_links.py` 检查，避免 README、工具、测试和审计入口因文件整理而失效。测试模块目前按 `test_*.py` 放在根部，模块名由自动化测试清单直接引用；新增测试时必须同步登记到 `ci_test_suites.json`，或明确纳入独立工作流。上游监控本身为只读检查，不会自动改写 `sources/`、`scripts/` 或发行插件。

## 测试分组

分组唯一来源：[`ci_test_suites.json`](ci_test_suites.json)。

| 分组 | 使用场景 |
|---|---|
| `pr-unit` | PR 阶段的校验器、来源门禁、优化器与回归测试 |
| `sync-unit` | 正式生成和发布前的生产同步回归 |
| `plugin-overrides` | 本地插件覆盖转换与 fixture 测试 |
| `amap-upstream-smoke` | 暂存并应用本地覆盖后的高德上游专项测试 |
| `upstream-source-watch` | 上游版本发现、旧快照映射、候选文件与本地快照保护测试 |

执行入口为 `python3 tools/run_ci_tests.py`；运行时契约检查覆盖 Script 本地路径、Argument、HTTPS 主机/MITM、重复触发器与跨 App 本地处理器。可单独执行上游追踪回归：`python3 tools/run_ci_tests.py upstream-source-watch`。独立的 `script-v2-guard.yml` 负责 Script v2 语法验证，其 `test_check_script_v2.py` 不重复加入多源同步测试组。

## Fixture 与兼容路径

- `fixtures/` 保存稳定的上游响应或历史脚本样本，供回归测试离线使用。
- `fixtures/legacy/` 保存已不再作为当前来源的兼容性样本；测试用例仍可验证防误拦截和历史行为。
- 目录中部分条目是指向仓库正式文件的符号链接，包括 `.github`、`allAdRewrite.plugin`、`scripts`、`sources`、`patches`，以及若干工具和不变量清单。这些链接用于兼容既有测试路径，不是重复副本。
- `optimization_invariants.json` 与 `optimization_output_invariants.json` 的测试侧链接必须保持为符号链接；`test_optimization_guard.py` 会检查链接类型和目标。

不要把这些兼容链接替换成复制文件，也不要只按文件名相似就删除 fixture。需要迁移路径时，应先更新全部测试引用并增加相应回归检查。

## 文档链接回归

执行 `python3 -m unittest tests.test_documentation_links` 可单独检查根 README、工具/测试索引、docs 文档和审计索引中的本地相对链接。该测试会忽略外部 URL 与纯页内锚点，不会验证外部网站是否在线。
