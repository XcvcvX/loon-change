# Telegram 第二来源与 2026-12 新增 Loon 插件候选

更新：2026-12-14

## 来源状态

### 来源 A：广告必须死

- Telegram：`https://t.me/Aa28413761`
- 频道用户名：`@Aa28413761`
- Peer ID：`-1001699360169`
- 状态：公开 Web Preview 可读取；本次读取到 2026-12-14 当天页面内容。
- 公开预览页面：`https://t.me/s/Aa28413761`

### 来源 B：用户提供的第二来源

- Telegram：`https://t.me/XinG9102`
- 用户提供的 Peer ID：`-1005985272032`
- 状态：本次尝试 `https://t.me/s/XinG9102` 与直接链接均未返回可读消息正文；搜索索引也未能确认其频道/群组名称、公开性或历史内容。
- 不将它误认成第一来源，也不把第一来源转发的作者消息冒充第二来源的群消息。
- 可继续使用第一来源中明确指向的作者 GitHub 仓库追溯文件；若第二来源为私有群/邀请制群，需要用户提供可公开访问的单条消息分享链接，或群内消息转发内容。无需 Telegram Desktop。

## 从第一来源最新公开消息发现的 Loon 插件

以下插件已从 Telegram 一键导入链接反向解析出原始 GitHub 文件，并通过 GitHub Contents API 取得正文。日期为相应源文件最近一次提交日期，不等同于 Telegram 转发日期。

| 插件 | 上游文件 | 最近提交 | 文件大小 | 初步结论 |
|---|---|---:|---:|---|
| 挖煤姬 | https://github.com/xingjiu29/Meruki/blob/main/Meruki.plugin | 2026-12-04 | 914 B | 新候选；1 个响应体脚本触发器，依赖 Meruki.js；3.5.3(1014)+ |
| 飞猪 | https://github.com/xingjiu29/Fliggy/blob/main/Fliggy.plugin | 2026-12-07 | 2.8 KB | **已纳入本仓库**：upstream_sources.json 的 pinned_commit 正是 b070bea699bd9e95ee8f6c23fa56fbfc1830a396；不得重复合并 |
| 淘宝 | https://github.com/xingjiu29/Taobao/blob/main/Taobao.plugin | 2026-12-12 | 10.1 KB | 高价值但高开销；多条 response-body 脚本、多个 JS 依赖；要求 Loon 3.5.4(1028)+ |
| My3 / 3HK | https://github.com/xingjiu29/3HK/blob/main/3HK.plugin | 2026-12-11 | 791 B | 新候选；2 个 response-body 脚本触发器，单一 capps.three.com.hk 主机 |
| 盒马 | https://github.com/xingjiu29/Freshippo/blob/main/Freshippo.plugin | 2026-12-13 | 3.5 KB | 高价值；多个页面共用响应体脚本；额外阻断 QUIC/非 HTTPS 并改写压缩头，需谨慎 |
| 大麦 | https://github.com/xingjiu29/Damai/blob/main/Damai.plugin | 2026-12-12 | 2.0 KB | 新候选；使用淘宝网关域名，涉及 QUIC/非 HTTPS 阻断与响应体脚本 |
| 山姆 | https://github.com/xingjiu29/SamsClub/blob/main/SamsClub.plugin | 2026-12-13 | 1.0 KB | 新候选；单域名、一个响应体脚本，含 QUIC/非 HTTPS 阻断 |
| 大众点评 | https://github.com/xingjiu29/Dianping/blob/main/Dianping.plugin | 2026-12-14 | 4.9 KB | 高价值但响应体开销高；多个 Home/Feed/Search/Halo 脚本钩子，需拆分评估 |

## 对照当前 loon-change 主分支 allAdRewrite.plugin

静态字符串比较结果（不是功能等价或真机测试）：

- 飞猪：当前仓库来源登记和生产合集均已包含 xingjiu29-Fliggy；登记的 pinned_commit 与上游 2026-12-07 最新提交一致。保留现有来源追溯，不再复制一份插件。
- 淘宝：主插件的 MITM 主机总表已有淘宝相关主机，但没有发现候选插件中的多数具体 mtop 页面路径处理。当前插件已有部分淘宝广告域规则；不能据此认定首页/消息/购物车/搜索/商详/订单/菜鸟驿站的功能已覆盖。
- 盒马：主插件的 MITM 总表包含 `acs-m.freshippo.com`，但未发现候选中的 `mtop.wdk.render.*` 等具体页面路径处理。属于“域名已在、页面净化未证实”。
- 大麦：主插件 MITM 总表包含淘宝网关域名，但未发现 `mtop.damai.*` 和相关页面处理路径。
- 山姆：主插件 MITM 总表包含 `api-sams.walmartmobile.cn`，但未发现 `goods-sr-portal/cartRecommend` 与候选脚本触发路径。
- 大众点评：主插件 MITM 总表包含 `mapi.dianping.com`，但未发现候选中的 `mapi/dphomepage/*`、`mapi/search* ` 等精确处理路径。
- 挖煤姬：主插件 MITM 总表包含 `app.meruki.cn`，但未发现候选的 Sig.Front 请求脚本处理。
- My3：未发现 `capps.three.com.hk` 现有覆盖。

## 性能/兼容性门禁

1. 不把这些插件直接拼接到 `allAdRewrite.plugin`。先取得所有 JS 依赖，记录大小、解析方式、JSON/字符串处理、是否多次 stringify/parse、是否遍历大对象、请求触发频率和脚本执行次数。
2. 淘宝候选明确包含多个 `requires-body=true` 触发器，且同一 `Taobao.js` 在首页/我的/搜索/闪购等多个请求上重复执行；另有 `TaobaoBadge.js`、`TaobaoGlobal.js`。要先评估是否能合并路由、减少响应体读取，尤其不能破坏交易流冷启动。
3. 盒马、大麦、山姆候选均含 QUIC 与非 HTTPS 阻断及响应头处理；必须验证是否影响 App 登录、商品列表、购物车和结算，不能因去广告盲目复制。
4. 大众点评候选使用多个二进制响应体处理脚本（`binary-body-mode=true`），先确认 Loon 当前版本兼容性和脚本实际输入格式，再考虑合并/按需拆分。
5. 新候选原作者为杏九或共同作者；保留署名与源文件链接。禁止移除作者信息。
6. 本阶段只做候选抓取、来源登记、静态差异和性能分析；通过门禁后才生成独立 `TelegramFusion.plugin`，不直接改生产合集。

## 下一步执行

- 尝试取得第二来源 `@XinG9102` 的可读消息页或可公开分享的消息链接；目前不声称已抓取其群消息。
- 拉取本表各插件的所有 JS 依赖文件，检查是否存在不必要响应体读取、重复 JSON 解析和大对象遍历。
- 把真正新增、性能可接受的规则按 Loon 3.5.1/当前语法约束组装成独立候选插件；保留高版本特性门槛，不能把 3.5.4+ 插件假装成 3.5.1 可用。
