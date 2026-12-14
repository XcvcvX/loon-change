# TelegramFusion 独立候选插件

本目录仅存放独立导入的候选插件，不属于 `allAdRewrite.plugin`，也不会被自动构建进综合插件。

## 当前候选

| 插件 | 内容 | 执行成本 | 状态 |
|---|---|---|---|
| `TelegramFusion.plugin` | 挖煤姬 Meruki + My3 | 两个精确响应接口组；脚本按实际修改才序列化 | 静态候选，待真机回归 |
| `NeteaseMusic.plugin` | 网易云音乐广告域名与推广接口 | 无脚本；本地规则 + MITM 响应整体替换 | 静态候选，待真机回归 |
| `Damai.plugin` | 大麦广告、弹窗、首页/我的/搜索/电影推广 | 单脚本、精确接口联合触发；仅改动后序列化 | 静态候选，待真机回归；Loon 3.5.3(1014)+ |
| `SamsClub.plugin` | 山姆搜索推广、弹窗、发现页/首页模块广告 | 单脚本精确接口 allowlist；模块数组原地压缩 | 静态候选，待真机回归；Loon 3.5.4(1028)+ |

## 大麦候选（第二批）

- 上游：`xingjiu29/Damai`；插件 commit `c1c6759bdd5f55d6d3f892eb1dde6600caa919e6`，脚本 blob `41fd13b27ef25cdaf7e8ae7192c21c5613885e89`。
- 本地文件：`Damai.plugin` + `Damai.js`。
- 将上游 3 个共享脚本触发器合并为 1 条接口联合匹配规则，只对脚本实际处理的 `mtop.damai.*`、更新提示和 `mtop.film.*` 路径读取响应体；同时把 Accept-Encoding / dictionary 请求头调整限定在同一批接口。
- MITM 移除未被本插件脚本/规则使用的 `*.gds.alibabadns.com`，只保留 `acs.m.taobao.com` 和 `guide-acs.m.taobao.com`。
- `mec.aristotle.get` 之外不解析 Argument；递归节点过滤改为稳定原地压缩，避免每层节点数组额外创建 `out` 数组；保留上游 changed-only 序列化。
- 上游最低版本为 Loon 3.5.3(1014)+。保留两主机 QUIC/非 HTTPS 443 防护，可能导致 API 回退 TCP；该接口域名为淘宝共享网关，仍需检查大麦登录、购票、支付、订单链路。尚未真机回归。

## 山姆候选（第三批）

- 上游：`xingjiu29/SamsClub`；插件 blob `9d9f2dfe731cd87960b4dff9fbe25ed7a0217050`，脚本 blob `e07e1f0d051a72a79eed5b890d3422deb0d22b67`。
- 本地文件：`SamsClub.plugin` + `SamsClub.js`。
- 上游响应脚本原本匹配整个 `/api/v\d+/sams/`，会对该 API 主机大量无关响应体执行脚本；本地改为只匹配脚本真正处理的搜索词、搜索排行、发现页、首页模块、弹窗等 12 类路径。
- `Accept-Encoding` / 字典头调整同样限定到上述脚本接口和单独的 `cartRecommend` 规则，不再覆盖整个 API 主机。
- 首页/发现页模块数组由临时 `next` 数组改为两遍稳定原地压缩：先确认确有黑名单模块，再执行读写指针删除；没有命中时不触碰原数组，保留上游无修改语义。其余字段净化和 changed-only 序列化保持不变。
- 上游最低版本为 Loon 3.5.4(1028)+，高于 Meruki/My3/Damai。QUIC/非 HTTPS 443 防护仍保留；可能影响该 API 主机连接协商。需真机回归搜索、发现页、首页、购物车、会员弹窗及下单。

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
