# Repository structure and workflow maintenance · 2026-12-03

## Scope and inventory

This review covers the tracked repository tree, the three GitHub Actions workflows, the test/tool directory layout, and the Phase 9–11 audit indexes.

At the time of review, the repository contains 361 tracked files. The main working directories are clearly separated:

- `scripts/`: Loon runtime handlers grouped by app
- `sources/`: cached upstream plugin and dependency snapshots
- `tools/`: converters, source staging, optimizers, validators, and audit utilities
- `tests/`: unit/runtime tests and fixtures
- `audits/`: historical implementation and maintenance records
- `.github/workflows/`: production sync, Gist publication, and Script v2 validation

No duplicate Git blobs, accidental Python bytecode, `__pycache__`, editor swap files, or temporary build outputs were found in the tracked tree. Large generated/provenance files such as `rule-provenance.json` are intentional pipeline outputs and are not misplaced source files.

## Layout decisions

The root directory is intentionally kept small and contains the production plugin, persistent source/provenance state, optimization contracts, and the project README. Moving runtime scripts, source snapshots, or tools would alter paths referenced by the plugin and build workflow, so this maintenance pass does not rename or relocate them.

Several entries under `tests/` are relative symbolic links to root files, `tools/`, `scripts/`, `sources/`, and `patches/`. They provide a test-root view of shared project assets and are intentional. In particular, `tests/optimization_invariants.json` must remain the relative symlink `../optimization_invariants.json`; a regression test now verifies both the link target and content equivalence.

## Workflow improvements

- Replaced the long, manually maintained per-file path lists in `sync.yml` with directory-level triggers for `.github/workflows/**`, `scripts/**`, `sources/**`, `tests/**`, and `tools/**`, plus explicit root build inputs and generated state files. New tests and optimizers will now trigger validation without requiring every new filename to be added to the workflow.
- Updated Checkout, Setup Python, and Upload Artifact actions to their Node 24-compatible v7 major lines. Hosted runners currently satisfy the Node 24 runner requirement. Checkout v7 also includes safer handling for fork pull requests and workflow-run contexts.
- Added explicit 45-minute and 60-minute limits to the PR validation and production sync jobs so a stalled upstream fetch/build cannot occupy a runner indefinitely.
- Kept the existing main-branch concurrency policy, PR production-build preflight, Gist publication success gate, and the independent Script v2 guard.
- Added root-level generated diagnostic filenames to `.gitignore` because `rule-diff.json`, `source-health.json`, and `rule-risk.json` are transient sync diagnostics; the durable `source-report.json`, `rule-provenance.json`, and `rule-history.json` remain tracked.

## Audit index correction

Phase 11 now contains 101 individual reports (excluding its README index). The phase README and the top-level audit index have been synchronized to this actual count. The Phase 9 and Phase 10 report counts remain unchanged.

## Remaining observations

The main sync workflow remains intentionally comprehensive: its PR preflight checks freshly regenerated upstream runtime files, and its production job validates the complete generated plugin before publishing it. Some test coverage is therefore repeated across the PR and production-preflight jobs, but the two jobs validate different source/build stages; this review leaves that safety coverage intact.

The checked-in plugin is a generated subscription artifact. Runtime and source files remain the editable inputs; ad-hoc edits to the generated plugin should continue to be applied through the source/override pipeline rather than treated as the source of truth.

## 2026-12-03 后续维护补记

- PR #713 将四组 CI 测试及 21 个历史插件快照排除项集中到 `tests/ci_test_suites.json`，工作流不再手写长模块列表。
- 新增 `tools/run_ci_tests.py`，校验测试模块存在、排除方法存在，并由回归测试验证所有 `tests/test_*.py` 模块均归属到 CI 测试组或独立 Script v2 工作流。
- PR #713 的 PR 校验和生产同步预检均通过后合并；本次不移动工具脚本或运行时资源路径。
- 补充 `tools/README.md` 与 `tests/README.md`，明确职责索引和符号链接用途；根 README 的本地检查命令同步改为新的统一入口。

## 2026-12-03 工具目录检查补记

- 将 PR 与生产同步工作流中重复维护的 Python 文件编译清单改为 `python3 -m compileall -q tools`，完整扫描所有工具模块，包括独立/手动优化器。
- 新增回归断言，确保 `tools/README.md` 列出的 Python 文件与仓库实际顶层工具文件集合完全一致。
- 根 README 的本地 Python 语法检查命令已与 CI 对齐；Python 编译缓存由现有 `.gitignore` 忽略。
