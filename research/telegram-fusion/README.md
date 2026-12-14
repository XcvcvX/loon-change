# TelegramFusion 独立候选插件

本目录仅存放独立导入的候选插件，不属于 `allAdRewrite.plugin`，也不会被自动构建进综合插件。

## 当前候选

| 插件 | 内容 | 执行成本 | 状态 |
|---|---|---|---|
| `TelegramFusion.plugin` | 挖煤姬 Meruki + My3 | 两个精确响应接口组；脚本按实际修改才序列化 | 静态候选，待真机回归 |
| `NeteaseMusic.plugin` | 网易云音乐广告域名与推广接口 | 无脚本；本地规则 + MITM 响应整体替换 | 静态候选，待真机回归 |

## 网易云音乐候选

- 上游：FFDNS / Thelongdarkorg
- 原始文件：`https://raw.githubusercontent.com/Thelongdarkorg/loon-plugins/main/netease_cloudmusic_splash_ad_block.plugin`
- 上游文件 blob：`eacc7edf85ff25f371ccc743a62893568ea14e1d`
- 最近提交：`af4ffb22c6a1fcebb3e8ebe419ed80697c0ce87a`（2026-09-24）
- 本地文件：`NeteaseMusic.plugin`

### 保留范围

- 广告素材 CDN 拦截。
- 网易云 API 直连备用主机拦截。
- 限定网易云 API 域名的 QUIC 阻断，以便 HTTPS MITM/Rewrite 生效。
- 对广告下发、推广位、动态 tab、侧边栏推广、搜索落地页、评论推广、VIP 优惠弹窗、歌单入口和播客推荐接口进行整体替换。

### 明确不做

- 不引入远程 JS。
- 不伪装 VIP 或会员状态。
- 不尝试用 JSON/JQ 规则处理 gzip + AES 加密响应。
- 不拦截音乐播放 CDN。
- 不声称可以清理首页推荐模块、底部 tab、发现页/我的页组件或评论区等级挂件；这些需要解密后按结构改写，原生本地规则无法完成。

### 兼容与风险

- 插件使用 Loon 原生 `[Rule]`、`[Rewrite]`、`[MitM]` 语法和 `reject-dict` / `mock-response-body` 动作。
- MITM 主机限定为 `interface.music.163.com` 及 interface1–10。
- QUIC 阻断进一步收窄为 MITM 清单内的 11 个 `interface*.music.163.com` API 主机，不影响其他 `music.163.com` 子域名；这些 API 连接仍可能回退 TCP，若出现接口连接异常，应先停用本插件排查。
- main 的 `allAdRewrite.plugin` 已声明 `interface*.music.163.com` MITM 主机，但未发现网易云音乐专用广告/推广路径重写；因此主插件与本候选的 MITM 主机范围有重叠，路径规则本身不重复。与其他网易云专项插件不要同时启用，以免重复 Rewrite。
- 仓库新增专用 GitHub Actions 静态门禁：Node 检查两个脚本语法，Python 检查插件分区、脚本依赖、11 条 Rewrite 正则及代表接口命中，并防止候选误入 `allAdRewrite.plugin`。尚未在用户设备验证开屏、搜索、评论、播放列表、播客、登录及播放链路。不要把静态 CI 等同于真机通过。

## 维护原则

1. 所有候选继续留在研究分支，不自动并入 main。
2. 上游更新必须先保存原始文件、blob SHA/commit、做逐条差异，再决定是否同步。
3. 本地优化不得覆盖上游作者署名和功能边界说明。
4. 未经设备回归，不扩大 MITM 主机、不加入共享 IP 封锁或额外 QUIC/HTTPDNS 拦截。
