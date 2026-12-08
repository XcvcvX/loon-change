# Surge → Loon 转换器

仓库自有的保守型 Surge 模块转换器，参考 Script Hub 的实际输出与 Loon Script v2 语法，不依赖在线转换服务。

使用：python3 tools/convert_surge2loon.py -i input.sgmodule -o output.plugin --report conversion-report.json

增加 --strict 后，只要存在未映射区块、脚本类型或参数，命令就以非零状态退出。输出仍会写入供检查；报告有警告时不要直接导入日常使用。

当前映射边界：
- [Rule]：当前原样保留，不猜测策略或逻辑表达式的等价关系；每条都会标记为未经验证并使 `safe_to_import=false`。
- [URL Rewrite]、[Header Rewrite]、[Body Rewrite]：合并到 Loon [Rewrite]，仅将 reject-tinygif 规范化为 reject-img；其余每条都标记为未经验证并使 `safe_to_import=false`。
- [Script]：目前只自动转换 http-request / http-response。按类型生成 Script v2 request if / response if，保留 URL pattern、脚本 URL、tag、timeout、requires_body、binary_body_mode、argument 与 enable。
- Script 参数引号未闭合时停止转换；第一个区块前出现非注释、非元数据内容时会写入报告，避免静默丢失。
- 同一条 Script 声明中若重复出现同一参数（包括连字符 / 下划线别名或 script-path 别名），整条脚本会停止自动转换并报告，不采用“最后一个值覆盖前一个值”的不确定行为。
- max-size、engine、ability、script-update-interval、wake-system 等不保证存在 Loon 等价字段；报告警告，不伪造映射。
- [MITM]：汇总 hostname 并去除完全相同的重复项；注释正常保留，其他 MITM 指令原样保留并警告。
- 未知区块、[General] 等不会被静默丢弃：写入 JSON 报告。

原则：语义不明时宁可报告；不强制把所有 Rewrite 转成脚本；不扩大 matcher 或 MITM 范围。任何未经验证的 Rule / Rewrite 直通行都会令 `safe_to_import=false`，避免把“原样复制”误报成“语义兼容”。即使 `safe_to_import=true`，也只表示未发现未映射项，不代表设备运行时完全等价。生成文件仍须通过仓库校验器并在目标 Loon 版本实测。


## 真实模块验证：淘宝闪购 v20（2026-12-08）

验证样本来自上游 `Hey-sayiwanna/Surge-Modules` 的 `TaobaoFlash/TaobaoFlashPure.sgmodule`（blob SHA `2f2489064190e4e5f557bbb4ef732e9701a8e0eb`）。上游同时维护 `TaobaoFlash/TaobaoFlashPure.plugin`，仅作为语法与功能拆分的参考，不作为性能基准或推荐实现；本仓库不复制上游模块或脚本文件。

样本结构统计：
- Rule：46 条有效规则，3 条注释。
- Header Rewrite：6 条；URL Rewrite：4 条。
- Map Local：11 条。
- Script：2 条（http-request / http-response）。
- MITM：1 条 hostname 声明，使用 Surge 模块指令前缀 `%APPEND%`。

对当前转换器的静态执行路径审计：
- 46 条 Rule 与 10 条传统 Rewrite 会保留原文并逐条标记 `unverified_passthrough`，因此不会误报可安全导入。
- 11 条 Map Local 会被报告为未支持区块，不能静默视为已迁移。
- 2 条 Script 的 `requires-body=1` 原先会被误报为非法布尔值；`max-size`、`engine`、`script-update-interval` 仍属于无可靠等价字段，必须继续警告。
- 原先 MITM 解析会把 `%APPEND%` 当成 hostname 输出，这是一个真实兼容性缺陷，已在本次修复中剥离模块操作前缀。

本次新增回归覆盖 Surge 数字布尔值、MITM `%APPEND%`、以及淘宝闪购 v20 具有代表性的 Rule / Rewrite / Map Local / Script 混合结构。此验证不代表在 Loon 设备上完成运行时测试。

与上游 Loon 插件的差异及性能风险：上游 Loon 插件把原始 2 条 Script 声明拆成 10 条 http-request 触发器和 1 条 http-response 触发器，共 11 个脚本触发入口（共享同一个 JS URL）。每个匹配请求都会触发脚本入口；这与源模块的 2 条脚本声明并非同等运行成本。响应阶段脚本还包含响应体字符串扫描、特定路由 JSON.parse、结构定位与改写等逻辑。是否产生明显卡顿需要目标设备的请求频次与耗时数据确认，但不能仅凭“共享一个脚本文件”就认为成本等于 1 次，也不能将该 Loon 插件视为性能优化基准。

上游 Issues 也出现过 Loon 插件页面加载慢、参数开关失效 / 保存失败等反馈（[Issue #2](https://github.com/Hey-sayiwanna/Surge-Modules/issues/2)），以及 PDD 刷新后规则失效、与其他插件组合后页面加载异常等报告（[Issue #3](https://github.com/Hey-sayiwanna/Surge-Modules/issues/3)、[Issue #4](https://github.com/Hey-sayiwanna/Surge-Modules/issues/4)）。这些是风险信号，不等于已证明本插件卡顿的具体根因。用户在 iPhone / Loon 上实测该 Loon 版本明显卡顿、而 Script-Hub 转换版仅 2 条脚本且体验更好；该实测反馈应优先纳入后续验证，不以作者维护的 Loon 版反向定义转换目标。

通用转换器尚未实现依赖脚本行为的 Map Local 迁移，当前应保持 fail-closed；不应将生成文件直接用于日常配置。
