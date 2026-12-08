# Surge → Loon 转换器

仓库自有的保守型 Surge 模块转换器，参考 Script Hub 的实际输出与 Loon Script v2 语法，不依赖在线转换服务。

使用：python3 tools/convert_surge2loon.py -i input.sgmodule -o output.plugin --report conversion-report.json

增加 --strict 后，只要存在未映射区块、脚本类型或参数，命令就以非零状态退出。输出仍会写入供检查；报告有警告时不要直接导入日常使用。

当前映射边界：
- [Rule]：当前原样保留，不猜测策略或逻辑表达式的等价关系；每条都会标记为未经验证并使 `safe_to_import=false`。
- [URL Rewrite]、[Header Rewrite]、[Body Rewrite]：合并到 Loon [Rewrite]，仅将 reject-tinygif 规范化为 reject-img；其余每条都标记为未经验证并使 `safe_to_import=false`。
- [Script]：目前只自动转换 http-request / http-response。按类型生成 Script v2 request if / response if，保留 URL pattern、脚本 URL、tag、timeout、requires_body、binary_body_mode、argument 与 enable。
- max-size、engine、ability、script-update-interval、wake-system 等不保证存在 Loon 等价字段；报告警告，不伪造映射。
- [MITM]：汇总 hostname 并去除完全相同的重复项；注释正常保留，其他 MITM 指令原样保留并警告。
- 未知区块、[General] 等不会被静默丢弃：写入 JSON 报告。

原则：语义不明时宁可报告；不强制把所有 Rewrite 转成脚本；不扩大 matcher 或 MITM 范围。任何未经验证的 Rule / Rewrite 直通行都会令 `safe_to_import=false`，避免把“原样复制”误报成“语义兼容”。即使 `safe_to_import=true`，也只表示未发现未映射项，不代表设备运行时完全等价。生成文件仍须通过仓库校验器并在目标 Loon 版本实测。
