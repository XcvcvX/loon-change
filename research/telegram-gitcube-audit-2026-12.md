# GitCube（广告必须死Ⅱ）来源核查与现有仓库重叠审计

更新：2026-12-14

## 来源可读性与限制

- 公开频道：[@GitCube](https://t.me/GitCube)，公开预览可读。
- 关联讨论群：[@lanjieguanggao](https://t.me/lanjieguanggao)，本轮未取得可读消息正文。
- 频道公开说明：其原始仓库 `RuCu6/QuanX` 后续转为私库；频道消息也列出 Loon 插件导入目录，但 GitHub API 对 `RuCu6/Loon` 当前返回 404。因此不能把私库插件正文当作已获取，也不以频道功能描述代替源代码审计。
- 公开可追溯的一个导入地址：`https://raw.githubusercontent.com/RuCu6/Loon/main/Plugins/pinduoduo.plugin`。当前访问返回 404，状态记录为不可取回，而不是猜测插件内容。

## 频道中确认的 Loon 候选方向

公开消息可核验以下内容：

| 应用/方向 | 频道声明 | 当前处理 |
|---|---|---|
| 高德地图 | 移除商业信息模块，保留小区居住指数、周边配套 | 与本仓库 Amap 已有规则高度重叠；需拿到原始插件后做差异，不重复叠加 |
| 菜鸟 | 移除发现页角标、我的页面推广 | 已有多条菜鸟 mtop 精确路径规则，优先比对新增路径 |
| 拼多多 | 修复转圈问题，插件进入置顶列表 | 已有较多 PDD 规则；不引入未经验证的网络层修复或 QUIC 阻断 |
| 和风天气 | 替换已停止维护的彩云天气方案，移除广告 | 本仓库已有和风天气广告接口规则；仅在取得源文件后核查额外页面净化 |
| 微博 | 移除首页悬浮窗/新版发现页调整 | 已有多条微博响应规则，需检查具体 UI 功能是否新增 |
| 知乎 | 移除顶部多余 Tab 与背景图 | 已有多条知乎精确接口规则；UI 配置差异待源码 |
| 哔哩哔哩 | 频道置顶插件列表包含 B 站 | 本仓库已有 B 站广告规则，先做接口覆盖比对 |
| 网易云音乐 | 频道置顶插件列表包含网易云音乐 | 原 RuCu6/Loon 源码不可取回；已从可访问的 FFDNS/Thelongdarkorg 上游取得独立原生插件作为替代候选 |
| 闲鱼、小红书、JavDB、Soul、YouTube 等 | 频道置顶 Loon 插件目录列出 | 均需逐项核查，不能把目录列出视为当前仍维护或功能有效 |

## 与本仓库 main 的静态对照

审计对象：`allAdRewrite.plugin`（main，2026-12-14 读取；文件约 372 KB）。以下是精确路径命中/规则存在性检查，不代表每一处功能等价：

- **高德**：已有 54 条包含 Amap 标识的 request/response/reject 规则，例如启动广告 `/ws/shield/dsp/app/startup/init`、热词 `/ws/shield/search/new_hotword`、POI 广告提示 `/ws/shield/search_poi/tips_adv`、导航卡片及商业信息路径。GitCube 的“移除商业信息模块”很可能与现有规则重叠；暂不叠加。
- **菜鸟**：已有至少 15 条精确规则，覆盖 `adkeyword`、`nbnetflow.ads`、`homepage.merge`、`tabbar.marketing`、发现/活动/推荐等。GitCube 所述发现页角标和我的页推广需核实是否落在这些路径内；优先做缺口审计。
- **拼多多**：已有至少 40 条 request/rewrite/reject 规则，包括 splash、popup、热搜、首页 feed 等。频道提到的“转圈修复”不能照搬；必须判断是否会改变业务 API 返回值、DNS 或连接协议。
- **微博**：已有至少 37 条 request/response 规则，包括信息流广告卡片、红包浮层、开屏预加载等。新插件可能补充 UI 悬浮窗，但当前没有原始规则供比较。
- **知乎**：已有至少 34 条规则，包括顶部 banner、开屏、feed、搜索热词、我的页面入口等。频道所述 Tab/背景图属于 UI 配置，现有接口规则不一定覆盖。
- **哔哩哔哩**：已有至少 33 条相关规则，含漫画推荐/弹窗、搜索默认词及直播电商信息。
- **小红书**：已有至少 20 条精确请求规则，另有较多主机与功能相关条目。
- **YouTube**：已有多个播放/响应脚本，涉及 `youtubei.googleapis.com`、`googlevideo.com`；不能仅按频道“增强插件”描述替换现有来源。
- **网易云音乐**：main 已有 `interface*.music.163.com` 的 MITM 主机声明，以及 `god.gameyw.netease.com` 游戏广告接口规则；但未发现网易云音乐专用广告 CDN、`/eapi`、`/weapi` 推广路径重写。独立候选已从 FFDNS/Thelongdarkorg 可访问上游整理：广告 CDN、API 广告/推广接口和评论/搜索等接口整体替换；不处理加密 eapi 页面组件，也不伪装 VIP。与 main 的 MITM 主机范围有重叠，但没有重复路径规则。独立文件见 `research/telegram-fusion/NeteaseMusic.plugin`。

## 网易云独立候选源码审计

- 上游文件：`Thelongdarkorg/loon-plugins/netease_cloudmusic_splash_ad_block.plugin`。
- 上游文件 blob：`eacc7edf85ff25f371ccc743a62893568ea14e1d`；最近提交 `af4ffb22c6a1fcebb3e8ebe419ed80697c0ce87a`，日期 2026-09-24。
- 本地候选保留上游本地规则思路，未引入远程脚本、会员状态伪装或音乐播放 CDN 拦截。
- 静态检查：包含 `[Rule]`、`[Rewrite]`、`[MitM]`；11 条路径重写；没有 `script-path`、`script-content`、`jq-path` 或 JSON body 解析动作。
- 风险：为使 MITM 生效，保留限定于 `music.163.com` 的 QUIC 阻断；这会使 API 连接回退 TCP，尚无设备回归证据。建议独立启用测试，不与其他网易云插件并用。
- 加密限制：网易云部分 eapi 响应是 gzip + AES 密文，Loon 原生 Rewrite 无法解密后精确删字段；本插件只整体替换已识别广告/推广接口。

## 结论与下一步

1. GitCube 可作为有效的公开线索源，但其原始 Loon 仓库已不可访问；本轮不虚构源文件、不抓取私库。
2. 高德、菜鸟、拼多多、微博、知乎、B 站、小红书、YouTube 均已有较高覆盖，下一步重点是精确 endpoint 差异，不再重复堆叠。
3. 网易云音乐独立插件已整理到研究目录，不改 `allAdRewrite.plugin`；下一步重点检查其他公开上游的可访问版本、接口重复和新版本失效风险。
4. GitCube 的配置、安装提示、要求重装/改写业务数据的插件均不自动纳入用户主配置。需要重装/改写业务数据的项目必须单独标记风险。
5. 本轮只把可验证信息写入研究分支；不改 main、不替换生产合集。
