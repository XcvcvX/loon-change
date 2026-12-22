# Rewrite / Rule / MITM 跨段重叠审计（2026-12-21）

## 审计基线

本次以 `main` 分支生成的 `allAdRewrite.plugin` 为准，不以单一上游源或中间合并文件代替最终产物。基线来自 2026-12-20 的主分支构建提交 `3f32429592c020a4a4e952063c517969a4051bd5`。

| 区段 | 基线条目 |
|---|---:|
| Rule | 497 |
| Rewrite | 2,217 |
| MITM hostname | 1,161 |

审计同时读取 `rule-provenance.json`，把最终规则追溯到来源插件、原始段和原始行号。

## 本轮确认并固化的清理

### Rule → Rewrite：HTTP 淘宝 AMDC 端点

- Rule：`URL-REGEX, "^http:\\/\\/amdc\\.m\\.taobao\\.com\\/amdc\\/mobileDispatch", REJECT`
- 被覆盖 Rewrite：HTTP `amdc.m.taobao.com/amdc/mobileDispatch` 的请求拒绝规则。
- 上游来源：Romeo 兼容插件中的 `plugins/amap.lpx`、`plugins/goofish.lpx`、`plugins/taobao.lpx`；合并器已把三份相同语义的规则去重为一条。
- 处理：从最终 Rewrite 产物移除该 HTTP 规则，因为 Rule 已在相同 HTTP URL 前缀处终止请求。未删除其他 HTTPS 规则。

### Rule 内部：Huya HTTPDNS 子集重复

- 保留较宽的 HTTP Rule：`^http://cdn.wup.huya.com/launch/queryHttpDns`
- 移除被其完全包含、动作相同的窄 Rule：`^http://cdn.wup.huya.com/launch/queryHttpDns$`
- 来源：保留的 `Plugin/Block_HTTPDNS.lpx` 与 `Plugin/Remove_ads_by_keli.lpx`。
- 处理：窄 Rule 只有在宽 Rule 精确存在时才移除；来源追踪会记录本地排除原因。

### 闲鱼：旧版整接口规则遮挡新版精细规则

追溯到 Romeo `plugins/goofish.lpx` 与 Kelee `Plugin/FleaMarket_remove_ads.lpx`。移除旧规则，保留新版精细处理：

- `idle.playboy.recommend/2.0`：旧响应字段清理被新版 `/recommend/` 请求拒绝覆盖。
- `idle.local.home.top`：旧整接口请求拒绝会阻止新版保留指定首页卡片的响应过滤。
- `idlemtopsearch.search.discover/1.0`：旧请求拒绝会阻止新版只删除 `MarketHotSpot` 的响应过滤。
- `idle.trade.full.info`：旧的排除 `bannerVO` 响应过滤，被新版只保留订单状态、地址和订单信息组件的 allow-list 过滤覆盖。

### 高德：相同路径重复命中

- 移除旧的 `m5.amap.com` 三路径规则；R-Store 基础规则已覆盖所有 `m数字.amap.com` 主机上的同三条路径。
- 移除旧的 `m5-zb.amap.com/.../transportation/diversion/resource/driving` 单路径规则；新版分组 matcher 已包含该路径。
- 将高德主页面分组 matcher 收窄到仅保留 `main-page-aiqs` 与 `usr-profile-fc/homeV2`。原有 `main-page-assets`、`main-page-location`、`ridewalk-end-fc` 已由 R-Store 基础 matcher 覆盖，没有删除仍有独立覆盖价值的路径。

## Rule / Rewrite / MITM 对照增强

`deep_audit.py` 新增独立 `URL-REGEX REJECT/DROP Rule` 与 Rewrite matcher 的对照：
- 只有 Rule 是固定字面 URL 前缀、并覆盖 Rewrite 的所有协议分支时，才标记为“完全覆盖”。
- HTTP Rule 与 `https?://` Rewrite 只相交 HTTP 分支时，标记为“部分协议交集”，不推断 Rewrite 全部失效。
- AND 复合 Rule、复杂动态正则和未能证明包含关系的情况不会自动删除。
- 原有 DOMAIN / DOMAIN-SUFFIX / DOMAIN-KEYWORD / IP-CIDR 与 MITM hostname 的交叉审计继续保留。

## 明确保留的项目

- Huya 的 HTTPS Rewrite 保留：HTTP URL-REGEX Rule 并不能覆盖 HTTPS 分支。
- 携程 `m.ctrip.com` 的两条 HTTPS Rewrite 暂不删除。该 hostname 被共享 MITM 风险策略有意跳过；仅凭“不在 MITM hostname”不能证明请求阶段 Rewrite 一定无效，也不能证明删除安全。需要独立验证 Loon 对该请求阶段规则的处理后再决定。
- `*.iqiyi.com` 与 `-i.vip.iqiyi.com` 是正向 MITM 通配与显式负向例外，不当成重复 hostname 删除。
- 其他仅有 URL/域名交集、但无法证明其中一条完全覆盖另一条的规则先保留。

## 自动化与验证边界

本轮修改放在合并后的持久化覆盖层，防止日常上游同步重新导入已确认的遮蔽规则；`finalize_provenance.py` 将把确认的 Rule 排除和 Rewrite 覆盖记录到 provenance。测试要求清理操作幂等、覆盖项缺失时失败关闭。

CI 完成后，以 PR 的生产构建预检、深度审计报告和最终生成的 `allAdRewrite.plugin` 为验收依据。静态审计不能替代 iPhone / Loon 真机回归，因此本报告不声称已实机验证。

## 本轮追加清理：同阶段 Rewrite 覆盖命中（2026-12-21）

### 滴滴个人中心布局：v5 旧处理被 v\\d 新处理覆盖

- 旧规则来源：Romeo `plugins/didi.lpx`，仅匹配 `/common/v5/usercenter/layout`，删除 `center_marketing_card`、`center_tool_card`、`center_widget_list`、`center_res_light_guide`。
- 新规则来源：`Plugin/DiDi_remove_ads.lpx`，匹配 `/common/v\\d/usercenter/layout`，覆盖 v5，并以 allow-list 保留指定卡片、筛选钱包卡片。
- 两条规则处于同一响应阶段。旧规则额外删除 `center_tool_card`，而新规则明确把该卡片列入保留项，构成重复处理及行为冲突。
- 处理：仅当新版 v\\d 规则存在且唯一时，移除旧 v5 规则；新版规则缺失时保留旧规则，出现未审阅变体时失败关闭。

### 招商银行模块接口：HTTPS 子集规则

- 保留：`https?://mbmodule-openapi.paas.cmbchina.com/graphic/v2/module/graphic` 的通用协议 matcher。
- 移除：同路径的 HTTPS-only matcher。
- 两条 matcher 的大小写标志一致，通用规则覆盖 HTTPS 子集；清理只在保留规则精确存在时执行。

这两项均为静态覆盖分析和回归测试结果，尚不等同于 iPhone / Loon 真机验证。


### 生产产物复核补充（2026-12-21）

- 首次合并后的生产产物显示，滴滴 v5 旧规则仍然存在：旧的 DidiAds 脚本触发器已不在上游输入中，原清理函数因此走了保留原始行的提前返回分支。
- 修正：把已验证的 v5 覆盖清理从该条件分支中独立出来，在主覆盖流程中无条件调用；只在 v\\d 新规则存在时删除旧规则。
- 新增整包 `apply()` 回归断言，要求最终插件不含旧 v5 规则且保留 v\\d 新规则。


## 追加：Rewrite 交叉命中逐组复核（2026-12-22）

### 审计范围与结论

本次以主分支生产产物（2,211 条 Rewrite）及同一构建的 `rule-provenance.json` 为准。深度审计对 2,041 条可安全解析的规则生成 2,014 个唯一样本 URL，得到 15 组交叉命中候选。另有 170 条因 lookaround、复杂正则或样本生成限制而跳过，不能据此推断它们不存在交叉命中。

逐组回查了最终行、来源优先级和动作。**本轮没有把任何一组直接删除**：15 组均存在协议、大小写、路径、响应阶段或拒绝返回行为差异；样本命中只能证明交集，不能证明一条规则的完整匹配集合被另一条覆盖。保留这些规则比仅按“都属于 block”合并更安全。

### 逐组复核记录

| 最终行 | 交叉命中端点 | 来源 | 复核结论 |
|---|---|---|---|
| 824 / 832 | `pic.k.sohu.com/img8|img数字/wb/tj/` | base / base | 仅部分覆盖：`img8` 与 `img\d` 范围不同；`reject-200` 与 `reject(404)` 返回行为不同。保留。 |
| 1012 / 1616 | `issuecdn.baidupcs.com/issue/netdisk/guanggao/` | base / base | 同阶段前缀交集，但一个以斜杠结尾、一个更宽，拒绝状态分别为 200 与 404。保留。 |
| 1315 / 1316 | `ut.xiaojukeji.com/ut/kappa/api/owner/index/dialog` | base / base | 请求拒绝与响应正文替换跨阶段交集；不能把正文替换视为同动作重复。保留。 |
| 1359 / 2295 | `qadx.qinlinad.com/ad/` | base / zmjgen | HTTPS + 忽略大小写的窄路径与 http(s) 大小写敏感规则交集；动作分别为 404 与 JSON 200。保留。 |
| 1485 / 2258 | `shopapi.io.mi.com/.../homePage/pageConfig` | base / zmjgen | 协议与大小写范围不同；虽然两者均指向 200 拒绝，但不能证明覆盖集合等价。保留。 |
| 1589 / 1592 | `mime.baidu.com/v数字/start_screen_ads/list` | base / base | 端点高度重叠，但分别为 404 与 reject-dict；需保留返回行为差异。 |
| 1742 / 2292 | `lanfanapp.com/api/v1/ads/` | base / zmjgen | base 覆盖多个版本，zmjgen 仅 v1 HTTPS 且忽略大小写；动作分别为 404 与 JSON 200。保留。 |
| 1805 / 2294 | `cdn.cmgadx.com/sdk/pool/` | base / zmjgen | base 只匹配 JSON 文件，zmjgen 覆盖目录下更广资源；不是完整子集关系。保留。 |
| 2010 / 2240 | `appconf.mail.163.com/.../urlConfig.do` | base / zmjgen | matcher 仅大小写标志不同，后者扩大大小写范围；动作分别为 404 与 JSON 200。保留。 |
| 2114 / 2423 | `mcsp.cloudpnr.com/api/miniapp/popular/T_MINIAPP` | base / aoomee | 请求阶段拒绝与响应阶段删除 JSON 字段交集；大小写范围也不同。不能在没有 Loon 阶段行为验证时删除响应规则。保留。 |
| 810 / 2248 | `api.jr.mi.com/v数字/adv/` | base / zmjgen | base 路径前缀更宽；新规则要求斜杠且忽略大小写，拒绝状态不同。保留。 |
| 1153 / 2284 | `sfo.mddcloud.com.cn/api/v2/sfo/popup_displays` | base / zmjgen | 版本范围、协议表达式及末尾 s 可选性不同；不能证明窄规则被宽规则完全覆盖。保留。 |
| 954 / 2293 | `api.flydigi.com/android/v2/ad` | base / zmjgen | base 的版本/平台匹配较宽，但大小写范围和拒绝返回行为不同。保留。 |
| 719 / 2299 | `m.client.10010.com/mobileService/customer/accountListData.htm` | base / zmjgen | legacy reject-img 与响应 JSON mock 的动作语义不同；不能仅凭同 URL 样本认定响应 mock 永远不可达。保留。 |
| 2448 / 2451 | `*.chelaile.net.cn/adpub/` | aoomee / aoomee | 广泛子域 matcher 与 api/cdn.api 子集相交；动作分别为 reject(404) 与 legacy reject，返回行为未证明等价。保留。 |

### 本轮执行策略

- 没有按动作家族相同（例如都归类为 block）就合并规则；HTTP 状态码、空响应/JSON 响应和大小写范围都可能影响客户端行为。
- 没有把 request 与 response 交集直接当成响应规则无效；只有在请求阶段规则的完整覆盖范围、Loon 执行阶段和大小写/协议范围均可证明时，才允许移除后阶段规则。
- 没有改写上游源或正式插件规则，因此生产规则数量保持 2,211；本轮新增的是可追溯的复核记录，不声称减少了运行时匹配次数。
- 下一轮应优先增加成对 matcher 的保守包含关系判定与动作等价测试；对复杂正则继续标记为未知并保留，不把采样命中升级成删除依据。


## 动作等价归一化补充（2026-12-22）

根据 Loon 3.5.1+ Rewrite v2 文档与旧语法文档，审计器增加了严格的动作别名归一化，用于发现之前因新旧写法不同而漏掉的重复/覆盖：
- `reject-200` ↔ `reject(200)`
- `reject-img` ↔ `reject_img(200)`
- `reject-dict` ↔ `reject_dict(200)`
- `reject-array` ↔ `reject_array(200)`
- `reject-video` ↔ `reject_video(200)`

不把 `reject(404)`、带自定义 Body 的 `reject(200, ...)`、不同的 JSON/图片/数组响应类型、连接直接断开 `reject` 或 Action pipeline 归并为同一动作。覆盖识别仍要求阶段、协议集合、大小写方向和前缀包含关系成立，所有结果仍先作为诊断项，不自动删除。

最新正式产物中百度 `mime.baidu.com/v数字/start_screen_ads/list` 的同匹配器规则分别为 `reject(404)` 与 `reject-dict`，均来自 R-Store base 的两个原始来源条目；前者返回 404 空 Body，后者返回 200 空 JSON 对象。它们不属于上述等价别名，不能按重复动作合并。该项保留为动作冲突提示。


## 复杂 Rewrite 正则见证扩展（2026-12-22）

上一版交叉命中审计有 170 条规则未参与样本交集检查。按原始跳过原因拆分为：
- 129 条被宽泛的 lookaround 安全门槛挡住；其中大多数使用负向前瞻作为范围排除条件，而不是反向引用。
- 12 条只因旧长度上限超过 240 字符被跳过。
- 3 条只因旧 alternation 数量阈值被跳过。
- 23 条为飞猪等未锚定 URL 子串匹配，没有独立 URL 样本。
- 3 条包含嵌套量词，继续保留 ReDoS 安全门槛。

本轮新增受限的多样本生成器：
- 支持普通捕获/非捕获分组、有限分支、字符类、数字/单词字符类、可选和有限重复，以及 scoped `(?i:...)`。
- 负向前瞻仅在生成阶段暂时不参与候选构造；**每个候选 URL 都必须重新通过完整原始正则**（含负向前瞻、大小写标志）才能作为有效见证。
- 单条规则可产生多个有效 URL 见证，减少单样本漏报。
- 不带固定 URL/主机锚点的安全子串规则会加入全局候选池，对其他规则产生的全部有效 URL 见证执行完整正则匹配。
- 长度上限提升至 512 字符，alternation 上限提升至 64；仍拒绝反向引用、正向 lookaround、嵌套量词和量化 alternation。
- 如果没有候选通过完整正则，只记录 `no_verified_url_witness`；这**不证明匹配语言为空**，也不触发规则删除。

本轮仅扩展只读审计与回归测试，不修改生产 Rewrite/Rule/MITM 或来源规则。样本交集仍然只证明具体 URL 见证，不等于任意正则语言包含/等价证明。当前 3 条嵌套量词以及任何没有有效见证的规则都会保留。
