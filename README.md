# R-Store base × 独立 App 去广告净化合集 · Loon 版

把多套去广告规则融合成**一个** Loon 原生插件，并通过 GitHub Actions 跟随上游自动更新：

- [zirawell/R-Store](https://github.com/zirawell/R-Store) 的 base 规则，转换为 Loon 语法；综合规则不再额外合并 blockAdsV2、Thelongdarkorg、MyBlockAds 或独立 filter 补充源；
- [ifflagged/Romeo](https://github.com/ifflagged/Romeo/tree/main/Modules/Loon) 的独立 App 插件（固定 commit 同步，替代原 AOOMEE 上游）；
- Romeo 没有完整等价版本的 7 个 AOOMEE 专项插件保留为本地兼容快照（`sources/romeo_legacy/`），两份脚本也已随仓库保存；七个文件纳入只读上游版本监控，发现可验证候选时先做差异与业务审查，不会用未知版本覆盖现有成果；
- 原 zmjde 引用的 8 个 App/通用插件统一映射到 Romeo `Modules/Loon/Kelee/Official`，脚本与 JQ 依赖也从同一 Romeo commit 获取；不再单独克隆 zmjde 仓库。
- [RuCu6 高德地图插件](https://rucu6.pages.dev/Plugins/amap.lpx)（通过 Romeo GitHub 镜像同步；JS/JQ 依赖缓存到 `sources/amap/`，合并后使用仓库内资源地址）；
- [ddgksf2013 墨鱼手记瓜子影视规则](https://github.com/ifflagged/Romeo/blob/main/Modules/QuantumultX/ddgksf2013/Official/GuaZiVideoAds.conf)（与高德共用固定 Romeo commit；保留原有 QuanX → Loon 转换与规则优先级）；
- `fmz200/wool_scripts` 仅作为 CNFTP、小红书本地响应脚本的上游输入，不再导入其 blockAds 综合规则插件；
- [xingjiu29/Fliggy](https://github.com/xingjiu29/Fliggy) 飞猪去广告插件（固定上游 commit；替换 base 中旧飞猪规则；响应脚本镜像到本仓库，单插件运行）。
- [zirawell 支付宝小程序去广告合集](https://github.com/ifflagged/Romeo/tree/main/Modules/Loon/zirawell/Beta)（与其他 Romeo 来源共用固定 commit；只补充未覆盖的精确 Loon v2 Rewrite 规则）；
- [Kelee 微信公众号、微信小程序与微店去广告](https://github.com/ifflagged/Romeo/tree/main/Modules/Loon/Kelee)（三个插件纳入 Romeo 固定版本 App 槽；14 个响应脚本依赖逐一校验并固定到同一 commit，随综合插件合并）；
- [ddgksf2013 金十数据去广告](https://github.com/ifflagged/Romeo/blob/main/Modules/Loon/ddgksf2013/Beta/JinShiDataAds.lpx)（固定 Romeo commit 同步，无额外脚本依赖；与 base 已有的金十广告拦截规则按 base 优先去重）。
- [BruceWae KFC_AdBlock](https://github.com/BruceWae/my-loon-plugins/blob/main/Plugin/KFC_AdBlock.plugin)（KFC 广告路由及 AI 弹窗接口按实际响应结构返回空广告数据；保留其他 API 拦截与现有 KFC 路径规则，仅补充精准 splash 素材拦截，不添加整域 REJECT 或宽泛 `.*ad/` 规则）。

> **只装一个 allAdRewrite.plugin 就够了。** 综合规则以 R-Store base 为唯一规则源；保留的独立 App 插件按优先级补充各自专属功能。

## 快速开始

1. 在 Loon 中添加本仓库的综合插件订阅，或直接导入 [allAdRewrite.plugin](https://raw.githubusercontent.com/XcvcvX/loon-change/main/allAdRewrite.plugin)。
2. **只启用这一份综合插件**。京东 JDPure、飞猪、Spotify、高德等已按项目规则整合；不要再同时启用旧的独立试用版本，以免重复处理。
3. 更新后检查 Loon 的插件下载/解析结果；遇到 App 业务异常时，先查看本仓库对应专项审计，不要直接叠加其他整域拦截规则。

## 项目导航

| 入口 | 内容 |
|---|---|
| [文档索引](docs/README.md) | 用户说明、转换器和专项功能文档 |
| [仓库结构与维护约定](docs/repository-layout.md) | 文件归属、生成文件与维护文件、目录变更规则 |
| [工具索引](tools/README.md) | 构建、优化、校验和审计脚本 |
| [测试索引](tests/README.md) | 测试分组、fixture 与文档链接检查 |
| [审计报告索引](audits/README.md) | 当前审计和历史阶段报告 |
| [规则来源清单](rule-provenance.json) | 逐条规则的来源、覆盖、去重与本地变更记录 |
| [上游版本报告](source-report.json) | 当前生产同步采用的 commit、文件和依赖信息 |\n| [上游来源注册表](upstream_sources.json) | 自动更新源、固定源、AOOMEE 快照和候选源的追踪策略 |\n| [上游更新监控报告](source-watch-report.json) | 各上游 HEAD、版本漂移、文件指纹和候选状态 |
| [自动构建记录](https://github.com/XcvcvX/loon-change/actions) | PR 检查、生产同步与 Gist 发布记录 |



## 去广告目标与规则取舍（项目核心原则）

本项目的去广告优先级明确为：

1. **P0：开屏广告必须优先拦截。** 对可识别的 App 冷启动/热启动开屏广告，必须阻止广告请求、广告配置下发或开屏素材加载；不能因普通广告规则收敛而牺牲开屏拦截。优先采用有明确接口、字段或素材路径证据的精准规则；共享 CDN 只做路径级处理，绝不以整域封锁代替。
2. **第二优先级：App 内其他广告净化。** 首页信息流、弹窗、横幅、搜索推广、播放页广告、推荐卡片等作为辅助能力，不能为了多清理一个边缘广告而牺牲启动、登录、支付、下单、导航、播放或图片加载。
3. **第三优先级：隐私/统计与体验类清理。** 埋点、推荐、HTTPDNS、QUIC 等并非天然等同于广告。只有确认属于目标 App 的广告投放链路、且不会破坏核心业务时才纳入；统计/诊断/推荐请求不因名称可疑就默认拦截。

### 重点 App 的专项保护

高德地图、滴滴、拼多多、YouTube、京东、百度列为重点回归对象。每次修改通用规则、广告 SDK 域名、HTTPDNS、QUIC、IP-CIDR 或 MITM 范围时，必须额外检查这些 App：

- **高德地图：** 优先处理启动广告和明确的广告素材/广告配置接口。不得把地图瓦片、路线规划、定位、语音导航、实时路况、搜索、POI、离线资源或正常 CDN 作为广告一并拦截。高德专项插件的优先级和本地 JS/JQ 依赖映射必须保持可追溯。
- **滴滴：** 优先开屏及广告配置/素材；保护叫车、定位、地图、价格预估、订单、支付、客服和行程状态。不得把 HTTPDNS、调度、风控或统计主机仅凭名称直接视为广告。
- **拼多多：** 优先开屏接口与素材直链。保留商品图片、搜索、商品详情、购物车、下单、支付、物流及客服请求；针对 IP 直连和 QUIC 的规则必须同时具备 App/请求特征，避免扩大到其他 App 或整个网络。
- **YouTube：** 优先开屏/启动广告与可验证的广告请求；必须保护登录、账号、订阅、搜索、评论、字幕、播放清单、视频元数据和媒体分片。Google/YouTube 的 UDP 443、QUIC 与 googlevideo 规则属于高风险项：不得仅为去广告而扩大到整域/全局阻断；任何媒体传输拦截都要验证播放、清晰度、字幕和后台播放。
- **京东：** 优先开屏，再处理首页/购物车/推荐等广告位。保护登录、搜索、商品详情、价格库存、购物车、订单、支付、物流、客服；JDPure 的本地设置/保存/重置路径与脚本归属不得被通用规则遮蔽。
- **百度：** 优先开屏和明确的广告投放接口/素材。百度系域名可能承载搜索、地图、账号、图片、语音、推送与 SDK 公共服务；对 `baidu.com`、`bdstatic.com`、`百度地图` 相关主机不得使用宽泛后缀封锁。逐项区分广告主机与业务主机。

### 通用规则冲突审查准则

通用规则是补充层，不是覆盖专项 App 规则的理由。合并/更新前按以下顺序检查：

1. **开屏命中优先验证：** 对每个重点 App 建立启动阶段样本，区分广告配置接口、广告素材 URL、广告 SDK 初始化、普通启动配置。只有证据明确的接口/字段/路径才加入拦截；素材 CDN 尽量使用路径级 matcher，避免整域拒绝。
2. **业务链路白名单检查：** 对登录、验证码、定位、地图、搜索、商品图片、下单、支付、视频播放等核心路径做正反向测试。出现“广告减少但业务失败”视为回归失败。
3. **全局 SDK 的跨 App 影响：** 穿山甲、广点通、优量汇、百度广告等共享 SDK 域名可能被多个 App 共用。域名规则无法天然按发起 App 隔离；需记录跨 App 副作用，优先使用精确接口/路径或有可靠 App 标识的规则。
4. **HTTPDNS / DNS / QUIC 不默认归类为广告：** 它们可能是网络解析、调度或媒体传输基础设施。禁止无范围的 UDP/443 REJECT；针对特定 App 的 QUIC 规则也必须验证回退到 TCP 后的业务表现。对 HTTPDNS 的全局关键词、UA 或 IP 规则须核对是否误伤上述重点 App。
5. **IP-CIDR 与硬编码 IP 高风险：** CDN/云服务 IP 会变更且可能共享。单个 IP 拦截必须有近期证据、明确归属、必要的 no-resolve 语义和回归记录；不得把历史 IP 清单当作永久有效的广告主机列表。
6. **MITM 范围最小化：** 只纳入 HTTPS Rewrite/Script 确实需要解密的主机。通配 MITM、公共 CDN 和共享 API 域需要重点复核；移除 MITM 前也要确认是否还有脚本/Rewrite 引用。
7. **重复与覆盖不等于冲突：** 相同 matcher + 相同 action 才能视为精确重复；相同 matcher 但 action 不同、路径包含关系、不同脚本共享 URL、来源优先级覆盖均须单独分析，不能只按文本去重。
8. **上游时效与可追溯：** 专项规则优先采用近半年仍有维护记录的来源；固定 commit、记录原始路径和行号。上游变更先进入候选报告，经过语义审查和回归后才进入正式产物。
9. **发布门禁：** 任何新增/删除/动作变化涉及重点 App 时，必须附上规则来源、目标广告阶段（开屏/其他）、影响主机/路径、业务保护项、回归结果。不能证明安全时保持原规则，不做激进封锁。


### 补充审计重点：优先排查 IP-CIDR /32 硬拦截

根据实际使用反馈，本项目的通用规则冲突审计应将 **无域名语义的单 IP 拦截** 放在 HTTPDNS、QUIC 等规则之前。当前用户反馈明确指出，使用中遇到的问题主要来自类似美团 IP 的直接 REJECT，而不是目前仍在正常工作的明确域名规则。因此，不能把 HTTPDNS/QUIC 当作本轮首要整改对象，也不得仅凭理论风险批量删除它们。

审计要求：

1. 对所有 `IP-CIDR`、`IP-CIDR6` 规则建立清单，逐条记录 IP/CIDR、动作、来源仓库与文件、上游更新时间/提交、首次引入时间、原始用途说明、关联 App、当前是否仍有证据。
2. 优先审查 `/32`、`/128` 这种单地址硬拦截，尤其是没有相邻域名规则、没有 URL/UA 限定、没有明确 App 范围的条目。
3. 区分“广告服务器 IP”与“广告请求恰好连接到的 IP”。如果无法证明该地址只承载广告，就不能将其视为安全的永久封锁目标。
4. 对共享 CDN、云厂商、动态调度、HTTPDNS 返回地址和多业务共用地址，必须评估误伤可能；IP 归属信息只能作为线索，不能单独证明广告用途。
5. 有明确域名对应关系时，优先采用可读、可追踪的域名/路径规则；只有在域名无法识别且有近期、可复现证据时，才保留 IP 拦截。
6. 每条 IP 规则至少需要一个可追溯来源和一个用途证据。缺少来源或证据的条目标记为“待验证”，不直接判定为无效，也不自动继续同步。
7. 对重点 App（高德、滴滴、拼多多、YouTube、京东、百度）逐一检查 IP 命中是否可能影响启动、登录、地图/定位、商品图片、订单支付、视频播放等核心业务。
8. 只有完成来源核验、近期有效性核验和业务回归后，才允许删除、替换或新增 IP 拦截。不得因某个 IP 曾经被某上游列为广告地址，就永久继承该封锁。

**当前静态盘点：** 当前主分支综合产物 `allAdRewrite.plugin` 中有 **222 条** IPv4/IPv6 IP-CIDR 规则：IPv4 210 条、IPv6 12 条；其中 IPv4 `/32` 209 条、IPv6 `/128` 12 条，另有一条 `203.107.1.0/24`。动作分布为 REJECT 217 条、DIRECT 5 条。其中当前美团相关的 `202.90.*` REJECT 条目可见 8 条，地址为 `202.90.108.69`、`202.90.110.45`、`202.90.108.68`、`202.90.110.48`、`202.90.108.67`、`202.90.110.36`、`202.90.108.54`、`202.90.108.55`。用户举例的 `202.90.108.13` 与 `202.90.110.46` 当前并未出现在该综合产物这组美团规则中；外部规则资料仍能检索到这两个历史 IP，不能据此认定它们目前仍有效。后续应以仓库实际生成产物和上游来源逐条核对，不能把不同版本/不同来源的 IP 混为一谈。

HTTPDNS、QUIC 和明确域名规则继续作为常规审查项，但在没有用户实测故障或新证据时，保持现状，不作为本轮批量改动对象。

### 当前通用规则的保留边界候选（审计信息，不作为用户人工审核任务）

基于当前生成产物的静态规则可见内容，以下项目值得优先核验；它们是潜在冲突/误伤面，不代表已经确认发生故障：

- **YouTube / Googlevideo QUIC：** 当前存在对 `youtubei.googleapis.com`、`youtubei-att.googleapis.com` 的 UDP 443 拦截，以及 `googlevideo.com` 的 QUIC/UDP 443 拦截。它们可能影响媒体连接路径与播放回退，必须以真机播放、后台播放、清晰度切换和字幕回归结果决定是否保留，不能把“拦 QUIC”直接等同于“去广告”。
- **HTTPDNS 全局关键词与 UA：** 当前有 `DOMAIN-KEYWORD,httpdns`、`httpsdns` 和多个 HTTPDNS/HTTPSDNS UA 拦截。此类规则跨 App 生效，可能影响滴滴/高德/百度等网络调度。应优先缩小到有证据的广告请求或特定 App 主机，不应仅凭关键词全局拦截。
- **百度广告后缀：** 当前可见 `mobads.baidu.com`、`pos.baidu.com`、`sofire.baidu.com` 等较具体主机相对可控；仍需检查是否存在扩展到 `baidu.com` / `bdstatic.com` 的宽泛规则，以及百度地图业务域是否被公共 SDK/IP 规则覆盖。
- **拼多多 HTTP IP 直连规则：** 当前有基于私有 IP URL 与 `com.xunmeng.pinduoduo` UA 的精准条件规则，这是比无条件 IP 封锁更安全的形式；但需验证 IPv4/IPv6、HTTP/HTTPS、开屏与商品图片请求是否被区分，避免误拦商品资源。
- **高德/滴滴专属规则：** 当前可见高德若干明确主机、滴滴广告/统计候选主机以及特定 HTTPDNS DIRECT 例外。需要检查同一主机是否同时出现在 REJECT 与 DIRECT、MITM、Rewrite/Script 中，并用最终 Loon 顺序验证实际胜出动作。
- **京东：** 当前已有 `dns.jd.com` 等 DNS 相关规则及 JDPure 专项功能。DNS/QUIC/公共 SDK 规则应与京东登录、支付、图片、订单接口一起做交叉检查，避免把基础设施误判为广告。

静态扫描只能识别规则结构和候选交叉，不能证明 Loon 最终命中或真实 App 业务结果。未通过设备验证的候选不得自动删除或扩大拦截。后续审计应将“开屏覆盖率”与“其他净化覆盖率”分开统计，开屏命中率作为项目首要质量指标。

## 已整合的专项规则

- [京东纯净规则说明](docs/jdpure-loon.md)：JDPure 已整合进 `allAdRewrite.plugin`，沿用固定上游 commit；京东主 API、H5 活动页、本地设置页，以及与本地 `jd.js` 的脚本归属均有说明。

**京东纯净功能随综合插件一起启用。不要再单独启用旧的独立试用插件，以免重复处理京东响应。**

## 优先级（核心规则）

以 R-Store 转换产物为 base，独立 App 插件优先级更高。高德地图设为 `priority=-1`（最高），其次为 Romeo 映射的原 zmjde App 槽 `0`、QuanX 单文件 App `1`、Romeo（原 AOOMEE 来源槽）`2`；两个历史合并槽共用同一个 Romeo commit 与映射清单，优先级只为兼容既有规则行为而保留；通用源按既有顺序。zirawell AlipayAdBlock 为 `8`（最低，仅补充高优先级来源未覆盖的精确 Loon v2 Rewrite）。AlipayAdBlock 中的 HelloBike 规则、旧式通配图片 mock 行、重复 Eleme 脚本、Rule 与 MITM 不重复导入；既有 base 规则和 MITM 范围保持优先。

Rewrite 的优先级按所有来源层级执行，而不只按“正则完全相同”处理：独立 App 专项来源优先于 R-Store base；base 又优先于 BlockAds、Romeo 通用槽及补充来源。构建时每个低优先级来源都会与所有更高优先级来源比较，完整覆盖的 URL-only 请求拒绝规则直接移除，部分重叠则通过负向前瞻保留未覆盖的协议/路径范围。该机制不局限于 App 专项来源，因此不会把 base 已覆盖的 Romeo 通用规则继续带入成品。
本地生成阶段还会自动处理已确认的精确遮蔽关系：缩窄宽匹配器、移除由更具体同动作规则覆盖的子集，以及在存在选择性响应清理器时移除会阻断该清理器的请求拒绝。每项变更都绑定明确的源规则、保留规则和回归测试；未知/复杂规则保持原样，不要求用户逐条人工判定。

## 产物一览

| 文件 | 作用 |
|---|---|
| allAdRewrite.plugin | 单插件自包含：开关 + 分流 + 重写 + 脚本 + MITM |
| tools/validate_plugin.py | 静态质量门禁：结构、MITM、动作、Argument、重复触发器与风险提示 |
| tests/test_source_guard.py | 上游来源防损坏测试：空响应、HTML、规则数量、必需插件 |
| tests/test_validate_plugin.py | 校验器单元测试 |
| tests/test_merge_plugins.py | 合并器集成测试：重复区块、reject 动作、TLD hostname、高德最高优先级与互补动作 |
| sources/amap/ | 高德上游插件、JS 与 3 份 JQ 依赖的可追溯缓存 |
| sources/alipayAdBlock/ | zirawell AlipayAdBlock 上游 Loon 插件缓存（固定 Romeo commit） |
| sources/fliggy/ | 飞猪上游 Loon 插件与固定 commit 元数据缓存 |
| sources/romeo_legacy/ | Romeo 无完整等价版本的 7 个 AOOMEE 专项插件快照 |
| scripts/romeo_legacy/ | 随插件快照保存的两份远程脚本，避免继续依赖 AOOMEE Raw |
| 运行时外部依赖 | 拼多多脚本内部引用的 Kelee CDN 页面资源，单独登记并在同步时校验 |
| romeo_resource_map.json | AOOMEE 与原 zmjde 两批插件、Script/JQ 资源的唯一映射清单 |
| tools/stage_romeo_plugins.py | 按同一固定 Romeo commit 构建 AOOMEE 与原 zmjde 两个历史合并槽，并固定其运行时依赖 |
| tests/test_stage_romeo_plugins.py | Romeo 来源映射、快照完整性与旧脚本 URL 回归测试 |
| tools/source_guard.py | 上游响应/仓库结构完整性门禁，阻止 HTML 错误页、空文件和缺失源 |
| rule-provenance.json | 逐条 Rewrite/Script/Rule 来源、合并胜出/重复/覆盖关系与上游版本追溯 |
| Actions artifact：rule-diff.json | 每次同步生成的规则新增、删除、动作变化及上游版本差异报告（不在仓库长期留存） |
| tools/source_health_guard.py | 上游来源可靠性评分、来源追溯完整度与异常更新发布门禁 |
| Actions artifact：source-health.json | 每次生产同步的来源健康评分、规则变化幅度、警告与阻断原因报告（不在仓库长期留存） |
| tools/rule_risk_history.py | 对新增、删除、动作变化进行风险分级，并维护最近 30 次同步的来源变化趋势 |
| Actions artifact：rule-risk.json | 当前规则变更风险等级、逐条风险原因和来源评分关联（不在仓库长期留存） |
| rule-history.json | 最近 30 次成功生产同步的规则变化与来源趋势历史 |
| tools/audit_plugin.py | 基础只读审计全局 UDP/443、MITM 通配覆盖候选、Script URL 与错放 Rewrite Action |
| tools/deep_audit.py | 深度只读审计 Rewrite 宽泛匹配/动作冲突、MITM 字面守卫候选、Script URL 复用与触发类型，可输出 JSON/Markdown |
| tests/ci_test_suites.json | PR、生产同步、Amap 上游专项与本地覆盖测试的唯一分组清单 |
| tools/run_ci_tests.py | 校验测试清单、检查模块归属并执行命名测试组 |
| tools/README.md | 工具脚本按构建、优化、校验与审计职责分类的索引 |
| tests/README.md | 测试分组、fixture 与兼容性符号链接说明 |
| optimization_invariants.json / optimization_output_invariants.json | 本地性能优化及最终产物结构的 fail-closed 不变量清单 |
| docs/ | 使用说明、专项功能与仓库维护文档；入口见 [文档索引](docs/README.md) |\n| audits/ | 按阶段/批次保存优化审计记录；入口见 [审计索引](audits/README.md) |

当前产物统计由工作流自动维护：

<!-- AUTO_PLUGIN_STATS:START -->
**由 GitHub Actions 自动更新的最新产物统计**

| 区块 | 条目数 |
|---|---:|
| [Argument] | 21 |
| [Rule] | 496 |
| [Rewrite] | 2233 |
| [Script] | 308 |
| [MITM] hostname 条目 | 1162 |
| 唯一远程脚本 URL | 133 |
<!-- AUTO_PLUGIN_STATS:END -->


## 长期项目方向与运行时性能优化原则

本项目的主要发行形态是**一个完整的 `allAdRewrite.plugin` 综合插件**。默认不把用户安装方式拆成大量独立 App 插件，也不以插件文件数量作为性能目标。用户使用的 App 会随时间增加或减少；项目应通过统一上游同步、统一构建、语义去重和回归验证，持续保持广泛覆盖，而不要求用户维护几十个订阅。

### 产品与构建原则

1. **单一综合插件优先。** `allAdRewrite.plugin` 是默认且主要的发行产物。除非有明确、可验证的收益，不再把“拆分独立 App 插件”作为性能优化方向。
2. **覆盖范围优先，重复实现为零。** 可以持续纳入新的 App 和上游规则，但必须通过统一构建合并；同一语义的规则、脚本触发器和 MITM 主机应在构建阶段识别重复，保留正确优先级和来源追溯。
3. **R-Store base 作为综合规则基础。** 其他 App 专项规则只补充 base 未覆盖或确有不同功能的能力，不重新叠加多个大型通用综合源，避免规则、Rewrite 和 MITM 数量成倍膨胀。
4. **不以配置条目数代替真实性能。** 插件文件大小、插件数量、规则行数和脚本配置数量都不能单独证明设备 CPU、内存、电量或发热变化。需要同时分析匹配范围、执行阶段、请求频率、Body 处理、数据结构操作和真实设备表现。
5. **不为压低统计数字而牺牲功能。** 不盲目删除 App 覆盖、改写动作、`requires_body` 或 MITM hostname。每项精简都必须有代码、上游来源或实际匹配证据，并经过功能回归测试。
6. **自动适应 App 增减。** 用户无需手动维护 App 插件清单。新 App 通过上游来源映射和专项审查并入综合构建；移除 App 能力时同步清理已确认孤立的规则、脚本和 MITM 项。

### 运行时优化优先级

- **P0：Request / Response Script 与 Body 成本。** 逐条核对 `requires_body=true` 是否真的访问相应的 `$request.body` 或 `$response.body`；对本地脚本直接检查源码，对外部脚本追溯上游源码。只在能够证明脚本不需要完整 Body、且 Loon 规则语义允许时才取消等待。区分 Request 和 Response；不要把配置条目数量误当成实际执行次数。
- **P0：Script 第一命中、重复和遮蔽。** Loon 的 HTTP Request Script 和 Response Script 各自在一次请求/响应中最多选择一条，按最终配置顺序选择第一条完整命中的规则。审计必须检查跨来源冲突、宽泛规则遮蔽和失效触发器；合并时保留原有优先级与覆盖行为。
- **P1：MITM hostname 必要性。** 为 hostname 建立与 HTTPS Rewrite / Script 的用途关联；清理只在来源已移除、已无任何有效引用且可证明不再需要时进行。不能仅按数量压缩，也不能把路径级规则随意扩大成整域 MITM。
- **P1：Rewrite 匹配与动作成本。** 优先处理完全重复、确定被遮蔽的触发器、过宽正则以及不必要的 JSON / Body 改写。保留动作次序、优先级、互补动作和业务行为；不同动作不能仅因 matcher 相同就一概去重。
- **P2：Rule 与外围资源。** 优先精简高复杂度的 URL-REGEX、USER-AGENT、重复分流和无效远程依赖。普通 DOMAIN / DOMAIN-SUFFIX 规则不作为首要优化对象，除非发现确切冗余或错误。

### Loon 执行语义与测量边界

- HTTP Request Script 和 Response Script 分别独立选择，每个请求阶段最多一条、响应阶段最多一条；Cron、Network Changed 和 Generic 不适用 HTTP 第一命中规则。
- `requires_body=true` 表示等待相应完整 Request / Response Body；省略或设为 false 时可以在 Header 阶段执行。它不意味着所有流量都会读取 Body，只有匹配到相应 Script 的请求才相关。
- 单条 Rewrite 内用 `|` 连接的多个 Action 按从左到右执行。不同 Rewrite 规则之间的继续执行、短路和覆盖顺序，不在本项目静态优化中擅自推断；matcher 相同但 Action 不同的规则不自动合并或删除。
- MITM hostname 数量是解密覆盖范围的配置指标，不是独立的内存或 CPU 测量值。
- 静态审计只能提供结构性证据。没有 iPhone / Loon 实测数据时，不宣称具体节省了多少 MB、CPU 百分比、电量或温度。

### 历史性能基线（2026-12-09）

基线取自 `main` 在 2026-12-09 生成的 `allAdRewrite.plugin`（commit `07e6dfaaa520c88867e8fcc69a6db94630d6f1c4`）：723 条 Rule、2315 条 Rewrite、324 条 Script、1210 个 MITM hostname、136 个唯一远程脚本 URL。对 Script 的实际配置逐项统计，302 条设置了 `requires_body=true`，其中 294 条为 Response Script、8 条为 Request Script。这些数字是配置数量，不是设备上的实际执行次数。

首轮源码核对发现：其中 123 条 Body-enabled 配置引用仓库内 24 个 JavaScript 文件；这 24 个文件均存在 Request / Response Body 读取代码。其余 179 条配置引用 102 个唯一外部脚本 URL；逐一检查当前可获取的 102 份脚本源码后，均发现 Request / Response Body 读取或将 Body 传入处理器的包装层。以上仅证明这些脚本包含 Body 处理路径，不代表每条 URL matcher 在所有分支上都必然需要完整 Body；下一步仍需做触发器到具体处理分支的逐条映射。当前没有任何一项能仅凭静态检查安全地批量改为 `requires_body=false`，因此本批不修改生产 Body 标记。




**第二批 P0 运行时收敛（2026-12-09）：** 8 个 Request Script Body 触发器逐个追踪到源码后，7 个上游脚本明确读取 `$request.body` 或 `request.bodyBytes`，保留不动；唯一发现 Body 等待范围明显宽于实际 Body 访问分支的是 JDPure 京东本地设置页。JDPure v17 只在 `POST /jdpure/save` 分支读取并解析 Request Body；`/jdpure/settings`、`/jdpure/reset` 与其他页面分支不读取请求体。现已将其拆为有序的精准 POST /save Body 触发器，以及覆盖其他 `/jdpure/` 路径的 Header 阶段触发器。生成器会自动迁移旧配置，保留相同上游脚本、参数、设置页与保存/重置行为，并通过顺序与幂等回归测试。该优化不减少整个插件中的 `requires_body=true` 配置总数（精准保存触发器仍然需要 Body），而是缩小真正需要等待 Request Body 的 URL / Method 范围；预计生成 Script 项从 324 增至 325，其他 Rule、Rewrite 与 MITM 不变。此为结构性执行范围优化，不代表已测得设备 CPU、内存或电量百分比改善。


**美团外卖路径级开屏过滤测试（2026-12-13，历史方案）：** 早期版本曾尝试合并两个上游来源的六类路径过滤。经后续真机复核，未验证的接口、CDN 路径与扩大后的 MITM 不再作为当前生产策略；该阶段记录仅用于追溯，**已由 2026-12-14 的精简方案取代**。当前正式产物仅保留设备确认有效的 `img.meituan.net/bizad/bizad_brandCpt_<数字>.jpg` 精准开屏匹配及所需的 `img.meituan.net` MITM。Soul 使用的 `impdsp.meituan.com` 是独立跨 App 广告域名，必须保留，不属于美团外卖规则。详情见 [2026-12-14 美团开屏覆盖审计](audits/meituan-brandcpt-splash-image-coverage-2026-12-14.md)。

**第四批 P0 响应处理成本收敛（2026-12-09）：** 飞猪 `scripts/fliggy/Fliggy.js` 原先无论是否真正删除目标数据，都会在脚本末尾对整个响应对象执行 `JSON.stringify`、UTF-8 转换和 Base64 重编码。比如已为空的徽标列表、已清空的热词列表，以及没有“看了又看”标题或无广告 DSL 模块的响应，都会产生一次不必要的整包序列化和响应体改写。现已让递归标题清理与 DSL 清理返回真实变更信号，并由路由分支汇总 `modified`；对已经为空的徽标/热词响应也直接保留原响应，只有实际修改数据时才做最终序列化与 Base64 编码。开屏策略、徽标清理、热词清空、详情页标题清理和 DSL 模块/层级清理均保留原行为。飞猪接口仍需读取响应体，因此 Body 标记不变；不改 Rule、Rewrite、MITM 和 Script 触发器数量。Node VM 回归测试覆盖实际变更与无变化路径，并统计 JSON 序列化次数；无变化徽标/热词响应应为 0 次序列化。此为结构性成本优化，不代表已测得设备 CPU、电量或温度百分比。

**第五批 P0 微博详情 / 视频 / 超话响应惰性序列化（2026-12-10）：** 微博 R-Store 脚本的 `/2/statuses/show`、`/2/video/tiny_stream_video_list` 与超话底部频道分支此前没有按分支重置 `modified`，即使目标字段不存在、视频数组已为空或频道列表无需清理，也会重新序列化整个 JSON 响应。现为三条分支分别建立变更状态，并让 `removeFeedAd` 的商品橱窗 / 热评字段删除、赞赏信息删除、视频数组清空与超话按钮配置删除都明确标记真实修改；只有实际修改时才执行最终 `JSON.stringify`。保留原有过滤字段、条件和输出结果。该优化跳过无变化响应的最终序列化，但仍进行一次必要的 JSON 解析，Body 等待范围不变。Node VM 回归测试分别覆盖三条分支的 no-op 与实际清理路径，验证无变化时 0 次序列化、有变化时恰好 1 次。此为结构性成本优化，不代表已测得设备 CPU、内存、电量或温度百分比。

**第六批 P0 优酷评论响应惰性序列化（2026-12-10）：** CNTV 综合响应脚本由 26 条响应触发器共用，其中优酷 `columbus.ycp.query` 评论列表分支原先无论是否移除了评论守则提示、明星空降入口或评论广告节点，都会对整个响应对象执行最终 `JSON.stringify` 并替换响应体。现为该分支单独维护变更标记：默认不重建响应，仅当子节点数组长度确实缩短时才标记修改并序列化；保留评论父级数组只读、原有节点顺序和过滤条件。其他 25 条 CNTV 响应路径保持原先输出流程。优化器能从上一版脚本自动迁移、幂等复用，并对不完整变更 fail-closed。Node VM 回归覆盖干净响应（1 次解析、0 次序列化、`$done({})`）和含目标节点响应（1 次解析、1 次序列化，广告子项仍被移除）。该优化不改 26 条触发器、Body 等待、Rewrite 或 MITM；它只跳过未发生清理时的整包序列化，不代表已测得设备 CPU、电量或温度百分比。
**第七批 P0 小红书 R-Store 全路由惰性响应序列化（2026-12-10）：** 小红书 R-Store 统一响应脚本由 10 条 Response Script 触发器共用。此前只有 V3/V4 视频流按实际修改决定是否重建响应，其余图片流、实况照片、搜索、系统配置、关注/首页信息流、视频保存、评论与评论视频下载分支仍会无条件对根响应执行最终 `JSON.stringify`。现增加统一响应变更状态：字段值确实改变、字段被删除、数组压缩实际移除条目或实况 URL 真正替换时才标记 dirty；未发生响应修改时返回 `$done({})`，交由 Loon 保留原始响应体。图像增强、实况照片索引、评论视频缓存和 V4 视频流缓存的持久化写入仍独立执行；特别验证了没有响应变化的图片流仍会写入 `redBookLivePhoto` 缓存，但不重建整个响应。原有接口匹配、`requires-body=true`、过滤条件和广告清理功能不变。Node VM 回归覆盖 clean/dirty 搜索、配置、首页、评论路径及图片缓存副作用；干净路径根响应序列化为 0 次，实际修改路径恰好 1 次。响应体仍需要解析，因此不声称减少 Body 等待或 JSON 解析，也没有未经 iPhone 实测的 CPU、电量或温度百分比结论。

**第八批 P0 人人视频 RRTV 固定字段惰性响应序列化（2026-12-10）：** 同一轻量脚本由 9 条 Response Script 触发器复用。原有首页分区与广告列表已有 no-op 路径，播放详情在无目标标志时也会保留原响应；但底部导航配置、个人 VIP 权益和等级信息三个接口每次都会重新覆盖固定 JSON 字段并序列化整个响应。现为导航数组、个人用户的 4 组权益字段与等级对象增加深度 JSON 值比较：对象键顺序不影响相等判断，数组顺序和值必须一致；只有目标字段确实不同才替换并执行一次根响应序列化。保留原字段值、接口匹配、9 条触发器、`requires-body=true` 与其他路径行为。Node VM 回归覆盖四条路由的 no-op、键顺序变化与实际差异，干净路径仍需 1 次 JSON 解析但根响应序列化为 0 次；修改路径恰好 1 次。深度比较超过 32 层时保守回退为“不同”，避免递归深度影响原功能。该优化不减少 Body 等待或 JSON 解析，不宣称未经 iPhone 实测的 CPU、电量或温度变化。

**第九批 P0 知乎全路由惰性响应序列化（2026-12-10）：** 知乎本地响应脚本由 8 条 Response Script 触发器共用，原先支持路由在解析后仍无条件 `JSON.stringify` 并替换整包响应，即使过滤器没有移除任何条目、静态配置已经处于目标值或推荐流 offset / 视频 ID 无需修正。现为脚本建立统一 dirty 状态：原地数组压缩仅在长度缩短时标记变化；配置字段与视频 ID / offset 仅在目标值不同才写入；属性删除仅在目标字段实际存在时标记变化。18 类支持路由的干净响应回归均保持 1 次 JSON 解析、0 次根响应序列化并返回 `$done({})`；代表性实际修改路径仍恰好序列化 1 次，输出与原清理规则一致。保留所有 8 条触发器、`requires-body=true`、路由匹配、广告过滤及原有配置值，不改变 Body 等待或 JSON 解析成本。没有 iPhone / Loon 设备侧基准，因此不宣称实际 CPU、电量或温度百分比改善。

**第十批 P1 哔哩哔哩开屏固定字段无变化写入消除（2026-12-10）：** 哔哩哔哩共用响应脚本的开屏路由已能在目标值不变时跳过根响应序列化，但每个开屏列表项仍会无条件重写 `duration`、`enable_pre_download`、`begin_time` 与 `end_time` 四个属性。现改为逐字段比较后再赋值：完全清理过的列表项四个属性写入均为 0；部分字段偏离目标值时只写入对应字段，且保持原有归一化结果。Proxy 运行时回归验证干净项 0 次属性写入、0 次根序列化，部分脏项仅对 `duration` 与 `begin_time` 各写入 1 次并只序列化 1 次。保留 `/splash` 路由、开屏清理目标与固定时间值，不改变 Body 等待、JSON 解析或其余九类路由。该批优化减少的是重复属性写入，不代表已实测 iPhone CPU、电量或温度变化。

**第十一批 P1 哔哩哔哩个人页 VIP 标量无变化写入消除（2026-12-10）：** 个人页 `/account/mine?` 与个人信息 `/account/myinfo` 两条路由在 `vip.status === 0` 时，原先会无条件覆写 `vip_type`、`type`、`due_date`、`nickname_color`、`role` 等固定标量。现加入变更感知赋值助手，仅当字段值偏离目标值时才执行属性写入；会员状态仍必定从 `0` 转为 `1`，个人页会员标签对象仍按原逻辑整体替换，以保持原有归一化语义。因此两条 VIP 分支仍各需 1 次 JSON 解析和 1 次最终序列化，未减少 Body 等待或整包序列化；优化只减少已经符合目标值的标量属性赋值。Node VM Proxy 回归覆盖个人页与 myinfo 干净标量、全部偏离目标值的路径，并验证 status 必写、其他匹配标量 0 次写入、偏离标量各写入 1 次以及输出字段保持一致。优化器具备幂等和结构漂移 fail-closed 检查，静态不变量禁止恢复为无条件标量赋值；触发器、路由、MITM、Rewrite 与清理范围均不变。没有 iPhone / Loon 实机基准，因此不宣称 CPU、电量或温度改善。

**第十二批 P1 飞猪 DSL 与详情页递归清理的分配成本优化（2026-12-10）：** 飞猪 DSL 路由此前对每个候选子对象执行 `JSON.stringify` 后搜索 15 个关键字；层级结构清理为数组调用 `filter` 并替换引用，标题清理则递归调用 `Object.keys().forEach` 并通过多次 `splice` 删除条目。现将关键词检测改为复用显式栈，直接检查 JSON 树中的字符串值与对象键，不再为每个候选子树生成序列化字符串；DSL 主映射、层级结构和数据源结果改为自有属性索引遍历，层级 ID 数组采用原地稳定压缩，并用 null-prototype 查找表避免每个 ID 重复线性查找；详情页标题清理改为显式栈遍历和数组单次压缩，保留顺序并避免递归、回调、数组过滤副本与重复 splice。Node VM 回归验证嵌套对象键/字符串值的关键词匹配、层级数组引用不替换、目标条目稳定删除，以及深层/嵌套数组标题删除；测试在相关路由禁用 `Object.keys`、`filter`、`forEach`、`splice`，防止旧分配路径回归。DSL 变更响应仍只需一次最终 JSON/Base64 编码；未变更响应不执行最终编码。保留固定上游快照、触发器、Body 阶段、MITM 与规则范围。没有 iPhone / Loon 实机基准，因此不宣称 CPU、电量或温度改善。

首轮只读深度结构审计（来自 2026-12-09 最近一次成功生产构建的审计 artifact）进一步发现：324 条 Script 配置引用 136 个唯一脚本 URL，精确重复触发器为 0，同一响应 matcher 指向不同脚本的候选为 0；19 个脚本 URL 被 5 条以上触发器复用，这通常体现多接口复用同一处理器，不等于重复执行。2315 条 Rewrite 中未解析项、宽泛 matcher 候选、精确重复 matcher / Action 组均为 0；379 条仅属于域名路径/子域通配范围的复核候选，不应直接视为错误。抽样器检出 3 组疑似同 URL 重叠，但对应动作不同；另有 46 条复杂正则无法安全抽样，静态阶段自动保留、不擅自删除；这些条目不会转化为要求用户完成的人工审核任务。

MITM 引用分析未发现 Rewrite / Script 明确要求 HTTPS 解密却缺失 MITM hostname 的项目；同时识别出 120 个没有可确认字面引用的正向 hostname 候选，以及 397 个因动态正则、通配或主机表达式而无法可靠判定的引用。这些条目缺少足以自动删除的证据，因此暂时保留，不计作可以直接删除的冗余主机。该审计确认“MITM 精简有空间”，但现有静态证据不足以自动删改。

后续每轮优化都应记录：基线 commit、触发器 / matcher、关联脚本源码、预期执行阶段、是否读取 Body、修改前后差异、功能回归测试和静态审计结果。性能收益分为“结构上减少了什么”和“设备实测变化”两类，二者不得混写。


**第十三批 P1 小红书 R-Store 评论分页缓存写入消除（2026-12-11）：** 评论分页重复返回同一实况视频时，旧逻辑即使去重后缓存没有变化，仍会重新 `JSON.stringify` 并写入持久化存储。现让合并函数返回缓存是否真正变化，仅在首次创建、切换笔记、新增视频或清理历史重复项时保存；相同分页且缓存干净时，缓存序列化与存储写入均为 0。Node VM 回归分别验证重复页（0 次序列化 / 0 次写入）、新增视频和历史重复项清理（各 1 次序列化 / 1 次写入）。不改变响应 matcher、Body、MITM 或其他规则；没有 iPhone / Loon 实机耗电与温度测量。\n\n**第十四批 P1 微博活动红包响应惰性序列化（2026-12-11）：** `/2/push/active` 此前每次都重写红包组件的三个固定时间字段；由于该分支沿用共享 `modified=true` 初值，即使字段已是目标值或红包对象不存在，仍会序列化整包响应。现为该路由独立重置变更状态，并逐字段比较后再赋值：干净或缺少红包对象时 0 次字段写入、0 次根响应序列化；只有字段偏离目标值时才写入差异字段并序列化一次。Node VM Proxy 回归验证干净、缺对象和双字段偏离三种场景，确认无关字段保留。保留原时间值、路由匹配、其他微博分支及 Body 等待，不修改触发器、MITM、Rewrite 或 Rule。没有 iPhone / Loon 实机 CPU、电量或温度百分比结论。
**第十五批 P0 小红书 V4 视频信息流惰性响应序列化（2026-12-11）：** `/v4/note/videofeed` 在广告过滤完成、媒体保存字段已正确、下载开关及按钮已处于目标状态时，过去仍会无条件对根响应执行 `JSON.stringify`。现将该路由的字段写入改为差异赋值，并让信息流原地压缩与权限/下载项更新共同维护变更状态；无变化时通过 `$done({})` 保留原始响应体，只有删除条目或真实字段变更时才序列化一次。Node VM 回归覆盖干净数据（根响应序列化 0 次）、实际清理（1 次）、缓存仍正常写入及数组长度写入计数；其他 V4 路由继续使用原序列化行为。不改触发器、Body、MITM、Rewrite 或规则；没有 iPhone / Loon 实机 CPU、电量、温度测量。

**第十六批 P1 什么值得买首页递归净化无变化属性写入消除（2026-12-11）：** 首页接口递归净化器此前会把每个对象属性无条件重新赋值为递归结果，即使结果是未变化的字符串、数字、布尔值或同一子对象引用。现增加引用差异比较：只有当子对象因命中广告 `cell_type` 而被替换为 `null` 时才回写；根 `obj.data` 也仅在根节点本身被替换或原字段缺失时才赋值。数组仍沿用原地稳定压缩，保留原有 falsy 项清除与三类广告 `cell_type` 过滤语义。Node VM Proxy 回归用多层、无广告的干净首页树验证属性写入降为 0，根响应序列化仍为 0；既有嵌套广告回归补充对象属性命中后置为 `null` 的兼容性验证。优化器具备幂等和结构漂移 fail-closed 检查；不改变触发器、Body、MITM、Rewrite 或清理范围。没有 iPhone / Loon 真机 CPU、电量和温度实测。
\n\n## 自动更新

飞猪当前固定使用 `xingjiu29/Fliggy@b070bea699bd9e95ee8f6c23fa56fbfc1830a396`；其响应脚本已镜像到 `scripts/fliggy/Fliggy.js`。每天构建会重复应用这个固定快照，但不会擅自跟随飞猪上游 `main` 漂移；升级时需重新固定并审查上游 commit。


GitHub Actions 每天北京时间 09:07 / 21:23 执行：转换 R-Store → 拉取独立 App 来源 → 合并去重 → 静态校验 → 更新本节统计 → 有变化才提交。

同步前会检查 base、AlipayAdBlock 的有效内容量与区块结构，并核对 Romeo（包含 AOOMEE 兼容槽、原 zmjde 8 个插件映射、3 个 Kelee 微信/微店插件、金十数据插件及其 14 个 Script 依赖）、AOOMEE 独有本地快照、瓜子影视和高德插件来源文件；原 AOOMEE 与 zmjde 两批插件、其运行时 Script/JQ 资源，以及瓜子影视、高德与 AlipayAdBlock 使用同一固定 Romeo commit，来源报告记录对应路径与 commit；高德依赖脚本/JQ 同步镜像至 `sources/amap/`，防止远程依赖失效。HTML 错误页、空/截断响应、缺失必需插件或规则量相对上次报告下降超过 60% 时会触发 fail-closed。构建先写入临时目录，完整合并并通过插件校验后才替换正式产物；失败不会覆盖上一版有效插件。`source-report.json` 记录克隆仓库的 commit SHA 与来源文件数量，便于追溯。第六阶段第一批新增 `rule-provenance.json`：逐条记录 Rewrite/Script 规则的来源组、优先级、最终输出位置及同语义重复来源；Rule 记录新增、精确重复、语义覆盖和 Frontier 安全保护排除原因，并附上游版本报告。第六阶段第二批为 Thelongdarkorg、Romeo（历史来源键 aoomee）、zmjde App 多文件来源补充了精确插件文件名、原始 1-based 行号和原始行文本；其他来源暂保留提取序号，后续再逐类补齐。第六阶段第三批新增 `tools/compare_rule_provenance.py`，每次同步前将新生成的追溯报告与上次已提交的报告比较，分别识别 Rewrite、Script、Rule 的新增、删除和可确定的动作变化，并记录上游 commit 变化。只有同一 matcher 在前后版本都唯一且动作不同，才归类为动作变化；多动作歧义会保守列为新增/删除，不猜测。差异报告仅上传为 Actions artifact，比较过程不修改规则或 MITM。该报告只描述合并过程，不证明规则在设备上的实际效果，也不改变正式 MITM/规则行为。第六阶段第四批增加来源可靠性评分与异常更新门禁：检查关键来源是否齐全、内容量与历史基线是否连续、高德依赖 SHA-256 是否完整、逐条来源追溯覆盖率，以及规则删除/动作变化/输出骤减幅度。高风险破坏性变化会暂停本轮发布并保留上一版正式插件；新增量异常仅生成自动诊断提示。来源健康报告仅上传为 Actions artifact，评分仅表示来源证据质量，不代表规则运行效果。该门禁不自动修改规则、MITM 或优先级。第六阶段第五批新增 `tools/rule_risk_history.py`：新增规则默认中风险，删除和动作变化默认高风险；来源可靠性偏低时可将新增项提升为高风险。每次成功同步保留最近 30 次变化快照，按来源累计新增、删除和动作变化数量，生成 `rule-risk.json`（仅作为 Actions artifact）与 `rule-history.json`（保留为下一轮同步的历史状态基线）。风险标签用于自动化分级与诊断，不证明规则有错，也不自动修改规则、MITM 或优先级。第七阶段第一批增加只读规则质量报告，定位宽泛 Rewrite、重复 matcher、交叉命中与 MITM/Script 覆盖候选；第七阶段第二十二批修正深度审计对旧式 Rewrite 的解析：此前只保留动作 token、丢弃动作参数，导致同一 matcher 下不同 JSON/JQ 操作被误判为同动作重复。现在保留完整动作表达式，并分别报告完全重复动作组、同 matcher 多操作组和跨动作类别冲突组；每组附逐条行号、动作类别与操作内容。该改进只提高审计精度，不改动任何生产规则或 MITM。第七阶段第二批开始按已确认的 App 主机范围收敛规则。555影视本批将两条泛主机 Rewrite/Script 触发器限制到上游明确声明的 `vip7.fzwdyy.cn`、`*.qyfxgd.cn`、`*.weilai555.com`、`*.ecoliving168.com`，保留原有动作、脚本、开关和 MITM，不影响其他来源。对应变更记录在 `rule-provenance.json` 的 `scope_adjustments` 中，并有跨域名正反向回归测试。 第七阶段第二批后续优化将懒人听书 `ClientAdvertList.action` 的全主机匹配限制到上游该接口明确声明的 `118.178.214.118` 与 `dapis.mting.info`；`display.wting.info` 仅用于独立 JPEG 规则，不纳入该接口 matcher。原有动作及两条精确规则保持不变，并加入上游声明漂移失败保护和正反向回归测试。

**后处理规则删除也纳入发布硬门禁。** `finalize_provenance.py` 会将合并后每条 Rule 的保留、转换、恢复或排除写入来源账本；凡是缺少精确审核记录、却在最终产物中消失的 Rule，都会被标记为 `excluded_post_merge_unclassified`，`source_health_guard.py` 会阻止发布。同时校验汇总数字与逐条事件数量一致，防止账本统计与具体记录脱节。该门禁不会自动恢复或删除规则，只要求所有变更可解释、可追溯。

正式生产同步成功后，独立的 Gist 工作流才会同步并验证综合插件及其仓库内运行时资源；Gist 发布失败会单独显示在 [Gist 同步工作流](https://github.com/XcvcvX/loon-change/actions/workflows/sync-alladrewrite-gist.yml) 中。完整构建入口见 [生产同步工作流](https://github.com/XcvcvX/loon-change/actions/workflows/sync.yml)。

如果校验发现硬错误，工作流会失败并阻止提交。警告（例如重复触发器、全局 UDP/443、远程脚本风险）不会擅自删除规则，也不会阻止更新，需结合 Loon 实际运行情况判断。

每次定时、手动或 main 推送触发的同步构建还会上传一份 `deep-audit-sync` 深度审计报告（JSON + Markdown，保留 14 天）；可在对应 Actions 运行页的 Artifacts 中查看完整候选明细，不必从控制台日志中手动筛选。该报告只用于风险追踪，不会自动删改生产规则。

## 本地检查

CI 测试分组统一维护在 `tests/ci_test_suites.json`，可先查看可用分组：

    python3 tools/run_ci_tests.py --list

常用本地检查：

    python3 tools/run_ci_tests.py pr-unit
    python3 tools/run_ci_tests.py plugin-overrides
    python3 tools/check_script_v2.py allAdRewrite.plugin
    python3 tools/validate_plugin.py allAdRewrite.plugin
    python3 tools/audit_plugin.py allAdRewrite.plugin --summary-only
    python3 tools/deep_audit.py allAdRewrite.plugin --summary-only

生产同步使用的完整回归组为 `sync-unit`；`amap-upstream-smoke` 依赖已暂存并应用本地覆盖的高德上游源码，按工作流上下文执行。不要把两组上下文测试当作独立的全仓测试命令运行。

如需检查 Python 工具语法，可运行：

    python3 -m compileall -q tools

## 历史优化记录

阶段性优化说明已独立归档，避免 README 被长期变更日志淹没：详见 [历史记录索引](audits/README.md)，其中包含历史汇总与逐批专项审计报告。

## 安全边界

- 校验器只报告问题，不自动删改广告规则、QUIC 规则或 MITM hostname，避免静态工具造成漏拦截或 App 故障。
- 不允许无域名/应用范围限制的全局 UDP/443 REJECT：它会直接切断部分 DIRECT 网络路径；只保留有明确广告主机或 App 范围的 QUIC 拦截，并通过来源追溯记录安全排除。
- MITM hostname 检查覆盖格式、重复、已知必需主机；复杂 URL 正则的 MITM 覆盖关系仍需 Loon 日志和真实设备验证。
- 正则使用 Loon/ICU 语法，Python re 编译只作辅助提示，不能代替 Loon 解析器。
