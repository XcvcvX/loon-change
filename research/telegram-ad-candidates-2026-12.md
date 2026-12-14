# Telegram「广告必须死」候选源盘点（2026-12-14）

## 范围与抓取说明

- Telegram peer ID：`-1001699360169`（用户重复提供的两个 ID 完全相同；公开索引识别为频道 `@aa28413761`，名称「广告必须死」）。
- 观察窗口：2026-10-14 至 2026-12-14。
- 数据来源：Telegram 公开 Web Preview（`https://t.me/s/aa28413761` 及带 `before=` 的分页）与频道公开索引。
- 本文件只登记可在公开预览中核验的发布信息和原始链接。预览不保证覆盖全部历史消息；频道转发的原作者更新时间、消息发布日期和当前上游文件更新时间必须分开记录。
- 公开页面可读，但本次运行环境无法取得 lodepuly GitLab Raw 文件正文（请求被 GitLab 登录/人机验证页拦截）。因此没有伪造插件内容，也没有把 QX 脚本当成 Loon 脚本。

## 已发现的 Loon 原生插件候选

| 应用/插件 | Telegram 声明的功能 | 原始文件 | 版本/限制 | 与本仓库初步比对 |
|---|---|---|---|---|
| 脉脉 | 开屏、信息流、横幅、相关推荐 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/MaiMai_remove_ads.plugin | 仅 Loon；频道提示需最新测试版，暂不支持商店版 | **已有较多覆盖**：综合插件已有 `api.taou.com`、`open.taou.com/maimai` 的开屏/礼物/推荐流规则；需文件级比较后决定是否有新增 |
| Keep | 开屏、应用内广告/弹窗、首页活动/关注/相关推荐 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/Keep_remove_ads.plugin | 仅 Loon | 当前字符串命中不足以证明同功能，待原文件 |
| 薄荷健康 | 记录页推荐、弹窗、广场横幅、代谢中心净化 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/BooHee_remove_ads.plugin | 仅 Loon | **部分覆盖**：现有插件已有 Boohee 域名及部分广告接口规则；频道摘录中的 meta-interface、float-bubbles、tool-buttons、merged-messages 等路径需逐条比较 |
| 有道翻译官 | 开屏、横幅推广 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/YoudaoTrans_remove_ads.plugin | Loon 插件 | 现有综合规则包含 `gorgon.youdao.com` 等广告域，但未证明等价覆盖 |
| 美颜相机 | 开屏、应用内弹窗、首页/我的页 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/MeituMYXJ_remove_ads.plugin | Loon >= 3.2.2(751) | 未找到明确同名专项文件；待源文件和业务范围核验 |
| 123 云盘 | 开屏、应用内横幅 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/123NetWorkDisk_remove_ads.plugin | Loon 插件 | 未找到明确同名专项文件；待源文件 |
| YY | 开屏、弹窗、底栏及我的页 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/YY_Voice_remove_ads.plugin | Loon 插件；频道提示首次使用可能短暂网络异常 | 未找到明确同名专项文件；待源文件和业务回归 |
| 快递100 | 横幅、弹窗、首页 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/KuaiDi100_remove_ads.plugin | Loon 插件 | **部分覆盖**：当前已有 `p.kuaidi100.com` 的移动 API/广告路径规则；需精确差异 |
| 丰巢 | 弹窗、首页及生活服务净化 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/FC_Box_remove_ads.plugin | 需要 IPA 签名注入；App Store 版不可直接使用 | 不适合作为普通 App Store 用户的默认规则 |
| 驾校一点通 | 开屏、页面横幅、弹窗、社区广告 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/JiaXiaoDrive_remove_ads.plugin | Loon 插件 | **高度疑似已有覆盖**：当前综合插件含多个 `kakamobi.cn` 广告/推荐接口；待路径级比较 |
| 驾考宝典 | 开屏、横幅、悬浮窗、社区帖子广告、我的页 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/JiaKaoBaoDian_remove_ads.plugin | Loon 插件 | 待文件级比较 |
| 迅雷 | 开屏、首页横幅、我的页 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/XunLei_remove_ads.plugin | Loon 插件 | **部分覆盖**：现有规则已包含迅雷广告图片与 slots 接口；需确认新插件是否有未覆盖页面 |
| 夸克 | 阅读广告、我的页精简 | https://gitlab.com/lodepuly/vpn_tool/-/raw/master/Tool/Loon/Plugin/QuarkBrowser_remove_ads.plugin | 初版，作者说明尚未处理全部内容 | **部分覆盖**：现有规则包含 `ucdc.upaas.quark.cn` 等条目；需检查剩余阅读页接口 |

## 其他可访问的候选内容（非 Loon 原生插件）

| 应用 | 消息中的版本/日期 | 原始文件 | 格式/注意事项 |
|---|---|---|---|
| 哈啰 | 2026-11-06 | https://raw.githubusercontent.com/ZenmoFeiShi/Qx/refs/heads/main/helloobike.snippet | Quantumult X；依赖 easybike-ad.js；脚本需移植 |
| 腾讯视频 | 2026-11-03，V9.04.66 | https://raw.githubusercontent.com/ZenmoFeiShi/Qx/refs/heads/main/TxvideoAD.snippet | Quantumult X；依赖 Txvideoad.js；不直接兼容 Loon |
| 美团 | 2026-10-25，V12.67.403 | https://raw.githubusercontent.com/ZenmoFeiShi/Qx/refs/heads/main/MT.snippet | Surge/QuanX 风格；包含 HTTPDNS 和大量单 IP REJECT，列为高风险，不导入这些 IP |
| XCamera | 消息描述版本 3.0.480 | https://raw.githubusercontent.com/ZenmoFeiShi/Qx/main/xhey-ad-clean.snippet | Quantumult X；依赖 xhey-ad-clean.js；需确认发布/更新日期 |
| 虎扑 | 日期未从预览中确认 | 频道投稿内嵌 Loon v2 Rewrite | 原文的正则/引号在 Telegram 预览中存在转义异常；需要原始消息导出或作者原文件校验，不能直接复制 |
| 捷停车 | 日期未确认 | https://github.com/androidcn/userscripts/raw/refs/heads/main/jparking_AD.plugin | Loon 插件；当前仓库已包含 `e.jparking.cn` 规则，重点看插件是否有补充净化 |
| 航旅纵横 | V8.6.7 | https://raw.githubusercontent.com/xingjiu29/Umetrip/refs/heads/main/umetrip.plugin | Loon 插件；当前仓库已有飞猪等航旅专项，但未证明覆盖航旅纵横 |
| 虎扑 Apple | iOS 27.2 测试通过（投稿声明） | https://raw.githubusercontent.com/akaagiao1/quantumult-x-scripts/main/hupu/hupu-ad.conf | Quantumult X 配置，不直接导入 |

## 风险与融合策略

1. 不把 QX 的 `url script-request-body`、`url script-response-body`、`reject-dict` 等行直接复制进 Loon；必须先检查脚本 API、参数、请求体读取、MITM 主机和脚本执行频率。
2. 美团候选的 HTTPDNS、共享 IP 和大量 /32 规则不自动纳入。频道样本中的 `202.90.108.13`、`202.90.110.46` 当前不在本仓库综合产物中；它们需要近期归属/请求证据及真机业务验证，不应因上游出现就封锁。
3. 脉脉、薄荷健康、快递100、迅雷、夸克、驾校一点通等先做路径级差异，不重复导入已有规则。
4. 原生 Loon 插件按 MITM 主机数、Rewrite 条数、脚本数量/大小、响应体读取、外部依赖和执行频率评分；优先零脚本/纯本地、低频、精确路径规则。
5. 保留原作者署名、原始 URL、Telegram 消息链接、原文件 SHA-256、上游 commit/更新时间和本地修改原因。正式合并前先生成独立候选产物和差异报告。

## 当前状态

- 已验证可公开读取频道消息预览和若干 raw GitHub 文件。
- 已完成候选目录级别的初步字符串对比；此处的“部分覆盖/疑似已有”不等于功能等价。
- GitLab Raw 源文件当前被访问防护拦截，未能获得上述 Loon 原生插件的真实正文。
- **尚未生成可安装的 Telegram 融合插件，也没有修改主分支/现有 allAdRewrite.plugin。** 在拿到原始插件正文前不生成空壳或猜测规则，以免给你的 Loon 配置引入无效/冲突规则。
- 下一步需要 Telegram Desktop 导出的该频道 JSON（最好包含 2026-10-14 至 2026-12-14 的消息及文件）或上述 GitLab 插件文件。拿到后即可完成逐条差异、依赖本地化、脚本兼容审查，并生成独立候选插件。
