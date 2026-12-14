# Telegram Loon 候选脚本静态审计（2026-12-14）

## 范围

本次从 `xingjiu29` 上游仓库读取了候选插件所引用的 JavaScript 依赖。以下指标是源码静态计数（字符串命中/代码行数），不是运行时 CPU 或内存测量，也不能直接等同于实际性能消耗。

## 脚本规模与处理特征

| 应用 | 文件 | 字符数 | 行数 | JSON.parse | JSON.stringify | for/while 循环 | 初步判断 |
|---|---|---:|---:|---:|---:|---:|---|
| 挖煤姬 | Meruki.js | 2,172 | 84 | 1 | 3 | 0 | 小型脚本；仍需确认 body 结构及 stringify 次数是否可减 |
| 飞猪 | Fliggy.js | 4,268 | 139 | 1 | 3 | 7 | 已有本地优化版本，不能用上游文件覆盖 |
| 淘宝 | Taobao.js | 52,021 | 1,370 | 5 | 6 | 56 | 高复杂度；多层对象/数组遍历与多类页面处理 |
| 淘宝 | TaobaoBadge.js | 2,756 | 96 | 1 | 1 | 8 | 小型独立处理 |
| 淘宝 | TaobaoGlobal.js | 9,072 | 296 | 1 | 2 | 27 | 仍有较多对象/数组遍历 |
| My3 | 3HK.js | 1,368 | 53 | 1 | 2 | 2 | 小型脚本 |
| 盒马 | Freeshippo.js | 5,115 | 197 | 1 | 2 | 8 | 中小脚本；插件自身有多路 response-body 触发器 |
| 大麦 | Damai.js | 7,139 | 270 | 1 | 1 | 7 | 中等规模，响应体解析一次 |
| 山姆 | SamsClub.js | 3,627 | 130 | 1 | 1 | 4 | 中小规模 |
| 大众点评 | Dianping-Home.js | 22,353 | 508 | 2 | 2 | 64 | 高复杂度；含自实现 AES/压缩/二进制结构处理代码 |
| 大众点评 | Dianping-Halo.js | 407 | 10 | 0 | 0 | 0 | 极小脚本，直接做字符串替换 |
| 大众点评 | Dianping-Search.js | 14,184 | 303 | 1 | 1 | 54 | 高复杂度；与 Home 脚本存在 AES/二进制处理代码重复 |
| 大众点评 | Dianping-Feed.js | 3,882 | 75 | 0 | 0 | 1 | 轻量，主要是简单字段处理 |

## 关键观察

### 1. 淘宝不能整包导入

- `Taobao.plugin` 有多个 response-body 脚本入口，重复调用 `Taobao.js`，另挂载 `TaobaoBadge.js` 与 `TaobaoGlobal.js`。
- `Taobao.js` 约 52 KB / 1,370 行，静态扫描到 5 次 JSON.parse、6 次 JSON.stringify、56 个 for/while 循环。
- 源码内包含多个不同页面响应结构的处理分支；并非每个循环都会在每次请求执行，但必须按 URL 分支逐一确认实际运行路径。
- 应优先保留精确 URL 匹配、只对确实需要净化的响应体读取；评估首页/搜索/购物车/商详/订单/菜鸟驿站分支能否拆成按需触发。
- 上游说明还涉及 QUIC/TNet 阻断与交易流冷启动退化；这类网络策略不复制到融合插件，除非真机证明无断流/长等待。

### 2. 大众点评存在明显的高成本候选

- `Dianping-Home.js` 与 `Dianping-Search.js` 都包含 AES/二进制结构处理代码，分别有 64 与 54 个循环静态命中。
- 两个脚本分别绑定多个页面接口，且多个触发器要求二进制响应体处理。需要确认实际请求量与解密/解压路径是否每次都执行。
- 不能只按插件文件体积判断成本；需优先验证搜索/首页高频接口的脚本触发次数。
- `Dianping-Feed.js`、`Dianping-Halo.js` 相对轻量，可优先独立评估。

### 3. 盒马、大麦、山姆的 QUIC 规则是额外风险

这些插件除响应体脚本外，还会拒绝 QUIC 和 443 非 HTTPS，并修改压缩相关请求头。其目的与 MITM 解密有关，但可能影响连接协商与冷启动。融合版不应无差别复制这些规则；需要单独对照 Loon 的当前协议行为和真机网络日志。

### 4. 上游 Fliggy 不能覆盖本地优化文件

- 上游 `Fliggy.plugin` 最新提交：2026-12-07，commit `b070bea699bd9e95ee8f6c23fa56fbfc1830a396`。
- 当前 `upstream_sources.json` 的 Fliggy `pinned_commit` 与该插件提交一致，来源追溯正确。
- 但本仓库 `scripts/fliggy/Fliggy.js`（6,974 字符）与上游最新 `Fliggy.js`（4,268 字符）内容不同。
- 这说明本地运行时文件包含独立改动/优化，不能因为上游更新就覆盖。下一步应保留本地版本，并把两者做语义差异审计，确认哪些本地改动是性能优化、哪些是上游功能新增。

## 当前融合建议

- **可优先评估**：Meruki、3HK、SamsClub、Damai（先确认业务影响及 QUIC 规则必要性）。
- **分拆后评估**：Freshippo（多个 response-body 入口）、Dianping Feed/Halo（低成本部分优先）。
- **暂缓整包**：Taobao、Dianping Home/Search（复杂度、重复脚本、响应体处理次数较高）。
- **不重复导入**：Fliggy（已在生产来源清单内；本地脚本与上游版本差异需要保留并解释）。

## 安全检查说明

静态扫描没有发现这些候选 JS 中明显的 `eval`、`new Function`、外部网络请求 API 或 Loon 偏好存储调用。该检查仅为简单关键字扫描，不能替代完整人工代码审查或沙箱运行。脚本中引用的上游地址、解码逻辑及混淆数据仍需继续审查。

## 结论

此批上游资源已从“消息中发现”推进到“插件正文与主要 JS 依赖已取回并完成第一轮静态成本盘点”。尚未生成可安装融合插件，也未修改生产插件。下一步应先做 Fliggy 本地/上游语义差异、淘宝与点评脚本路由裁剪、低成本候选兼容性测试，再输出独立候选插件。


## 5. Fliggy 本地版本与上游版本的语义差异（已完成第一轮）

本轮直接对比了 main 中的 `scripts/fliggy/Fliggy.js` 与上游 `xingjiu29/Fliggy/main/Fliggy.js`：

- 两者保留相同的 Base64/UTF-8 转换、JSON 入口，以及开屏、徽章、热搜、第三屏“看了又看”、首页/路线 DSL 等净化目标。
- 本地版本新增显式迭代栈扫描（`hasBlockWord`），避免对每个候选 DSL 子树调用 `JSON.stringify` 后再逐词扫描；上游为每个候选对象序列化后逐个字符串查找。
- 本地版本将递归遍历改为显式栈；数组删除由反向 `splice` 改为稳定的读写指针压缩，减少数组搬移与递归调用。
- 本地版本在 DSL 节点删除时使用哈希表记录被删 key，避免上游 `removed.indexOf(id)` 的重复线性查找。
- 最重要的行为优化：本地版本通过 `modified` 标记，仅在实际修改响应体时才执行 JSON.stringify、UTF-8 编码和 Base64 编码；上游每次命中脚本都会重新序列化响应体。
- 本地版本增加异常安全的 body 解析失败退出；上游也有 parse 失败保护。保留本地版本，不回退覆盖。

**结论：** 本地 Fliggy 是有意的性能优化分支，不是遗漏同步。上游仍应继续追踪功能新增，但合并时必须以语义差异为单位 cherry-pick，不可整文件覆盖。上述结论基于静态代码阅读，未声称完成真机 CPU/耗时基准。

## 6. 首个独立候选：Meruki（挖煤姬）

已在 `research/telegram-fusion/TelegramFusion.plugin` 与 `research/telegram-fusion/Meruki.js` 建立研究版候选，未进入生产插件：

- 保留上游作者杏九署名、上游仓库和上游插件 commit：`65a6e184648328840b8fb89085c2cdcd3b3230b6`。
- 沿用六项用户可配置开关和上游对应字段处理。
- 将触发范围从所有 `Sig.Front.*` 缩窄到六个确实处理的 RPC；脚本入口再做一次 allowlist 快速退出，避免无关响应体 JSON.parse。
- 对每个分支记录是否实际修改；无修改时返回空结果，不再对未变化响应执行 JSON.stringify。
- 移除每个请求的两条诊断 console.log。
- MITM 只保留 `app.meruki.cn`，不引入无关主机，不复制 QUIC/UDP 443 阻断规则。
- 插件最低版本仍遵循上游要求 Loon 3.5.3(1014)+；不伪装成 3.5.1 可用。

此候选只完成静态实现与源代码对照；尚未在用户设备上验证登录、首页、搜索、商品瀑布流、卡券中心和开屏。尤其需验证上游接口响应字段变化后是否仍能正确净化。未通过真机回归前不要加入主配置。

- My3 / 3HK 也已加入研究版：仅挂接 `/My3App/banner` 与 `/My3App/appConfig` 两个明确接口；改用迭代栈遍历配置树，并仅在确实移除 Banner 或改写 Travel AI 配置时重新序列化。未复制上游以外的 QUIC/UDP 阻断策略。
- 研究版目前包含 Meruki 与 My3 两项；二者上游最低版本均为 Loon 3.5.3(1014)+。当前仍是静态实现，尚无设备回归数据。


## 7. 大麦（Damai）第二批低开销独立候选

上游：
- 插件：`xingjiu29/Damai/Damai.plugin`，blob `c1c6759bdd5f55d6d3f892eb1dde6600caa919e6`。
- 脚本：`xingjiu29/Damai/Damai.js`，blob `41fd13b27ef25cdaf7e8ae7192c21c5613885e89`。
- 最低版本：Loon 3.5.3(1014)+。

本地候选 `research/telegram-fusion/Damai.plugin` / `Damai.js` 的改动：
1. 将上游 3 条共享 JS 的响应触发器合并为一条联合路径匹配，只覆盖脚本中实际处理的 11 类 API 路径（首页开屏、弹窗、我的页、搜索、页面配置、更新提示、电影广告等），避免对所有 `mtop.damai.*` 响应体读取。
2. 将两条压缩/字典请求头改写限定到相同目标路径，不再覆盖整个 `acs.m.taobao.com/gw/` 与 `guide-acs.m.taobao.com/gw/`。
3. 移除未被本插件脚本或触发器使用的 `*.gds.alibabadns.com` MITM 主机。
4. 只在 `mtop.damai.mec.aristotle.get` 首页组件配置接口解析用户参数。
5. 将嵌套组件树的 `prune` 从每层创建新数组改为稳定的原地读写指针压缩，保持元素顺序与删除条件，减少临时数组分配。
6. 保留上游原有功能判定、三个 Argument 开关、异常解析保护和 changed-only JSON 序列化；没有删除 QUIC/非 HTTPS 443 防护，避免未经真机验证就改变 MITM 可用性。

风险边界：
- 两个 API 主机为淘宝共享网关，QUIC/非 HTTPS 443 规则仍按上游范围保留，可能让这些主机的请求回退 TCP。
- 需要重点回归大麦登录、首页、搜索、影院/场馆、演出详情、购票、订单、支付；未完成设备回归前不纳入生产合集。
- 当前只是静态优化候选，不宣称实测 CPU/耗时提升。


## 8. 山姆（SamsClub）第三批低开销独立候选

上游：
- 插件：`xingjiu29/SamsClub/SamsClub.plugin`，blob `9d9f2dfe731cd87960b4dff9fbe25ed7a0217050`。
- 脚本：`xingjiu29/SamsClub/SamsClub.js`，blob `e07e1f0d051a72a79eed5b890d3422deb0d22b67`。
- 最低版本：Loon 3.5.4(1028)+。

本地候选：
1. 上游原响应脚本触发器匹配整个 `/api/v\d+/sams/`，导致该主机大量无关接口响应也读取 body 并 JSON.parse。现改为 12 个实际处理路径的联合 allowlist；`cartRecommend` 仍由独立 `reject-dict` 规则处理。
2. Accept-Encoding 与字典头改写同步收窄到上述 12 个脚本路径及 cartRecommend，不再覆盖整个 API 主机。
3. 首页/发现页模块过滤由创建 `next` 数组改为两遍原地读写指针压缩：第一遍确认有黑名单模块后才进行第二遍压缩，确保无命中时不改变原数组；有命中时保留上游对 null module 的规范化行为。
4. 保留其余广告字段逻辑、原作者署名、changed-only JSON 序列化和 QUIC/非 HTTPS 443 防护。

风险与兼容：
- 上游要求 Loon 3.5.4(1028)+；不能声称兼容 3.5.3 或更低版本。
- 仍对 `api-sams.walmartmobile.cn` 阻断 QUIC/非 HTTPS 443，以配合 MITM；可能造成该主机 TCP 回退。
- 需真机验证搜索、发现页、首页、购物车、会员弹窗和结算；未验证前保持独立候选，不并入生产综合插件。
