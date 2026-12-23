# 上游来源与合并优先级

本页说明综合插件的来源边界。来源文件和版本信息以根目录的 `upstream_sources.json`、`romeo_resource_map.json` 及每轮生成的 `source-report.json` 为准；本页不代替实际版本报告。

## 来源组成

### 基础规则

- **R-Store base** 是综合规则的唯一通用基础。
- 不额外叠加 blockAdsV2、Thelongdarkorg、MyBlockAds 或其他大型通用过滤器，避免重复的 Rule、Rewrite 和 MITM。
- 独立 App 来源只补充 base 未覆盖或确实提供不同功能的部分。

### 独立 App 与专项来源

- **Romeo Loon 模块：** 作为主要独立 App 来源，按固定 commit 同步；多个历史来源槽与其脚本 / JQ 依赖共用同一版本映射。
- **AOOMEE 兼容快照：** Romeo 没有完整等价版本的 7 个专项插件保存在 `sources/romeo_legacy/`，对应的两份脚本保存在 `scripts/romeo_legacy/`。它们只读监控，不会被未知上游版本自动覆盖。
- **历史 zmjde 规则：** 原引用的 8 个 App / 通用插件映射到 Romeo 的 `Modules/Loon/Kelee/Official`；不再单独克隆 zmjde 仓库。
- **高德地图 RuCu6：** 插件及 JS / JQ 依赖从固定 Romeo 来源同步，依赖缓存到 `sources/amap/`，发行插件引用仓库内资源。
- **瓜子影视：** 使用 Romeo 中的 ddgksf2013 规则文件，保留原有 QuanX → Loon 转换及优先级。
- **wool_scripts：** 仅作为 CNFTP 和小红书部分本地响应脚本的上游输入；不导入其综合 blockAds 插件。
- **飞猪：** 使用固定上游版本，响应脚本镜像到 `scripts/fliggy/Fliggy.js`，由综合插件统一触发。
- **Spotify：** 使用 Romeo devchristian1337 的 Spotify 插件快照及 4 份脚本；单独记录上游 commit 与文件指纹，构建时抽取并整合。
- **支付宝小程序：** 使用 Romeo 的 zirawell AlipayAdBlock 文件，仅补充未覆盖的精确 Loon v2 Rewrite。
- **微信 / 微店：** Romeo Kelee 微信公众号、微信小程序和微店插件及其 14 个响应脚本依赖按固定版本校验。
- **金十数据：** 使用 Romeo 的 ddgksf2013 插件；与 base 已覆盖的规则按优先级去重。
- **肯德基：** 引入 BruceWae 的 KFC_AdBlock 专项规则，保留接口级广告处理，不扩展为整域 REJECT。
- **京东 JDPure：** 使用单独版本化的上游脚本，经本地覆盖整合到综合插件；新版本属于候选升级，需先审查请求触发范围、Body 成本和业务回归，不自动跟随最新版本。

来源是否可用、实际使用的 commit、缓存文件和依赖数量，以 [上游版本报告](../source-report.json) 为准。

## 合并优先级

| 来源层 | 优先级 / 处理方式 | 说明 |
|---|---:|---|
| 高德地图 RuCu6 | `-1` | 最高优先级，保留其专项规则和本地依赖映射 |
| Romeo 映射的 Kelee App 槽 | `0` | 原 zmjde 兼容槽 |
| QuanX 单文件 App 来源 | `1` | 先转换为 Loon，再参与合并 |
| Romeo / AOOMEE 兼容槽 | `2` | 保留历史兼容行为 |
| R-Store base | 按原有顺序 | 通用规则基础 |
| AlipayAdBlock | `8` | 最低优先级，只补充精确 Loon v2 Rewrite |

优先级不仅决定来源排序，也用于处理已被独立 App 来源覆盖的请求拒绝规则。低优先级通用规则只在静态证据足够时收窄或移除确定重叠范围；响应 JSON / Header 操作、带额外条件的规则和无法安全判定的复杂表达式不会仅凭文本相似度自动删除。

## 维护约定

1. 固定版本、文件路径和依赖关系必须进入来源注册表或映射清单。
2. 上游变更先生成差异与候选报告；来源监控不会自行替换生产来源。
3. 修改来源映射时，同步检查构建工作流、回归测试、依赖镜像和来源报告。
4. 不要把历史快照当作自动更新源，也不要因某个旧上游仓库仍存在就重新添加其综合规则。
