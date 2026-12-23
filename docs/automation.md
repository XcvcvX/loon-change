# 自动构建与发布

## 工作流入口

| 工作流 | 职责 |
|---|---|
| [生产同步](https://github.com/XcvcvX/loon-change/actions/workflows/sync.yml) | 获取并校验来源、构建综合插件、执行回归和审计，成功后提交生成结果 |
| [Gist 同步](https://github.com/XcvcvX/loon-change/actions/workflows/sync-alladrewrite-gist.yml) | 在生产插件更新后同步并验证综合插件及运行时资源 |
| [Script v2 检查](https://github.com/XcvcvX/loon-change/actions/workflows/script-v2-guard.yml) | 独立检查插件中的 Script v2 语法 |
| [上游来源监控](https://github.com/XcvcvX/loon-change/actions/workflows/upstream-watch.yml) | 只读检查上游 HEAD、固定版本漂移和兼容快照候选 |

## 触发方式

生产同步每日两次：GitHub Actions 使用 UTC 的 `01:07` 和 `13:23`，对应北京时间 `09:07` 和 `21:23`。工作流也会按配置响应 PR、main 推送和手动触发。

## 生产构建流程

1. 按来源注册表和固定版本获取 R-Store base、Romeo 及专项来源。
2. 检查来源内容是否为空、截断、变成 HTML 错误页，核对必需插件、依赖和来源版本。
3. 合并通用规则与独立 App 插件，应用本地覆盖和优化器，生成来源追溯数据。
4. 运行插件结构、Script v2、MITM、来源健康、规则风险和回归测试。
5. 全部硬门禁通过后才替换并提交 `allAdRewrite.plugin` 及生成状态文件；失败时保留上一版有效产物。

来源监控与生产同步分离：上游出现新版本或文件差异，只产生报告和候选，不会直接覆盖生产来源。

## 产物与报告

- `allAdRewrite.plugin`：Loon 使用的正式综合插件。
- `source-report.json`、`rule-provenance.json`、`rule-history.json`：生产构建更新的来源、逐条规则追溯和变化历史状态。
- 深度审计、运行时性能和运行时契约报告：通常以 Actions Artifacts 形式提供，不需要把每次临时诊断文件提交到仓库。
- Gist 同步在生产同步成功后独立执行；Gist 失败可在其专属工作流中排查。

## 本地测试入口

```bash
python3 tools/run_ci_tests.py --list
python3 tools/run_ci_tests.py pr-unit
python3 tools/run_ci_tests.py plugin-overrides
python3 tools/check_script_v2.py allAdRewrite.plugin
python3 tools/validate_plugin.py allAdRewrite.plugin
```

`sync-unit` 和 `amap-upstream-smoke` 属于生产构建上下文的测试组，需要工作流先准备对应来源或本地覆盖；不要将其当作独立的普通本地命令运行。
