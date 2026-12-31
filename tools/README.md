# 工具目录索引

本目录存放仓库维护、生成构建和静态校验工具。所有可执行的顶层 Python 工具均在本索引中登记；Python 包初始化标识文件不作为独立命令行工具列出。CI 使用 `python3 -m compileall -q tools` 检查整个目录，避免手工编译清单遗漏新工具。脚本目前保留在目录根部，因为 GitHub Actions、测试模块和其他工具都直接按这些路径调用；在没有完成全仓引用迁移之前，不要仅为视觉分组而移动脚本。

## 构建与来源集成

| 文件 | 职责 |
|---|---|
| `convert_qx2loon.py` | 将 Quantumult X 规则转换为 Loon 插件格式 |
| `convert_filter_qx2loon.py` | 转换过滤器格式 |
| `convert_surge2loon.py` | 保守转换 Surge 模块为 Loon 插件，并生成未映射项报告 |
| `merge_plugins.py` | 合并 base、独立 App 和本地来源，输出插件及来源追溯数据 |
| `rewrite_source_priority.py` | 按独立 App 来源优先级收窄或移除与其重叠的 base 请求拦截规则 |
| `stage_romeo_plugins.py` | 按固定 Romeo/zmjde commit 暂存 Jacob 块、zmjde 镜像与冻结快照插件和依赖 |
| `integrate_spotify.py` | 集成 Spotify 插件及脚本依赖 |
| `integrate_fliggy.py` | 替换旧飞猪规则并集成固定版本飞猪插件 |
| `integrate_baidumap.py` | 替换旧百度地图规则并集成固定版本杏九百度地图插件（含底栏周边隐藏开关） |
| `integrate_ali_trio.py` | 集成固定版本杏九淘宝/阿里巴巴/菜鸟插件（参数前缀、脚本 fork、重叠去重） |
| `integrate_hellobike.py` | 集成固定版本哈啰净化脚本的 api 单域单向响应贴合版（防脚本风暴） |
| `integrate_meituan.py` | 集成固定版本杏九美团外卖插件（mt_ 参数前缀，删旧 wmapi reject_dict 复写） |
| `apply_local_overrides.py` | 应用仓库维护的插件本地覆盖 |
| `meituan_splash_filter.py` | 在上游合并和本地优化后仅保留美团/外卖开屏广告规则 |
| `optimize_splash_rules.py` | 合并经过核对的开屏广告重复请求规则，保留端点级拦截并对未知规则变化 fail-closed |
| `apply_amap_local_overrides.py` | 对高德上游插件应用本地覆盖 |
| `fix_script_configs.py` | 修正生成插件中的 Script 配置 |
| `build_personal_plugin.py` | 从聚合版裁剪生成个人版插件（排除未用 App、去重遮蔽清理、悬空参数 fail-closed 检查），同步工作流在聚合版门禁通过后自动重建 |

## 运行时优化器

这些工具针对单个 App 的响应脚本、路由分派或规则触发进行定向优化。它们通常由同步工作流调用，不是 Loon 运行时直接加载的文件。

- 高德与地图：`optimize_amap.py`、`optimize_amap_rucu6.py`
- 内容与媒体：`optimize_bilibili.py`、`optimize_cntv.py`、`optimize_cnftp.py`、`optimize_xiaohongshu.py`、`optimize_xiaohongshu_rstore.py`、`optimize_zhihu.py`、`optimize_xmly.py`
- 电商与生活服务：`optimize_didi.py`、`optimize_dushu365.py`、`optimize_jd.py`、`optimize_pinduoduo.py`、`optimize_taobao.py`、`optimize_xianyu.py`
- 信息流与其他 App：`optimize_weibo_rstore.py`、`optimize_rrtv.py`、`optimize_smzdm.py`、`optimize_soul.py`
- 跨 App 规则：`optimize_cross_app_triggers.py`

## 校验与保护

| 文件 | 职责 |
|---|---|
| `validate_plugin.py` | 检查插件结构、动作、MITM、触发器及静态风险 |
| `check_script_v2.py` | 检查 Script v2 语法和配置 |
| `add_default_branch_provenance.py` | 将每次生产构建实际采用的 R-Store 与 wool_scripts commit、上游 blob 指纹及本地优化脚本哈希写入来源报告 |
| `source_guard.py` | 检查上游来源是否为空、截断或结构异常 |
| `check_upstream_sources.py` | 只读追踪上游仓库 HEAD、固定版本、文件身份和旧快照候选；不覆盖生产来源 |
| `source_health_guard.py` | 评估来源健康和更新变化；未分类的合并后 Rule 删除或追溯计数不一致时阻断发布 |
| `amap_dependency_guard.py` | 检查高德插件及其本地依赖完整性 |
| `mitm_policy.py` | 共享 MITM 策略与解析逻辑 |
| `rule_semantics.py` | 共享规则语义辅助逻辑 |
| `optimization_guard.py` | 对优化前后关键不变量执行 fail-closed 检查 |

## 审计与历史追溯

| 文件 | 职责 |
|---|---|
| `audit_plugin.py` | 基础插件风险审计 |
| `deep_audit.py` | Rewrite、MITM 与 Script 深度只读审计，逐对输出 matcher 包含关系和动作等价判定 |
| `rewrite_matcher_proofs.py` | 有限自动机证明 Rewrite matcher 的完整包含关系；对安全子集的负向前瞻证明空匹配语言，失败关闭为 unknown |
| `runtime_performance_audit.py` | 运行时脚本性能热点与结构审计 |
| `runtime_contract_audit.py` | 对照 Script 路径、Argument、HTTPS 主机与 MITM；统计重复 URL matcher、JSON 解析、Body 读取和宽泛触发器 |
| `compare_rule_provenance.py` | 比较两次生成的规则来源差异 |
| `finalize_provenance.py` | 汇总并校验最终插件的来源追溯 |
| `rule_risk_history.py` | 维护规则变化风险与历史趋势 |
| `audit_ip_cidr_overlaps.py` | 从规则来源追溯数据生成跨来源 IP-CIDR 精确重叠报告（只读） |

## CI 测试入口

`run_ci_tests.py` 从 `tests/ci_test_suites.json` 读取分组，不在工作流中重复维护长模块列表。常用命令：

    python3 tools/run_ci_tests.py --list
    python3 tools/run_ci_tests.py pr-unit
    python3 tools/run_ci_tests.py plugin-overrides

`sync-unit` 和 `amap-upstream-smoke` 分别用于生产同步回归和已暂存的高德上游构建阶段。分组定义、排除项和模块归属以测试清单为准。

## 目录维护

工具保持在本目录根部，避免破坏 GitHub Actions、测试模块和其他脚本中的固定路径。新增/删除工具时同步更新本索引；修改生成逻辑时，优先补充对应测试与不变量，不要只编辑生成后的 `allAdRewrite.plugin`。
