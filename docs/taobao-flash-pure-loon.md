# 淘宝闪购去广告与界面精简（Loon 独立版）

本目录插件由 Surge 模块 `taobaoflashpure.sgmodule` 转换而来，业务对象是**淘宝闪购 / 饿了么**，不是淘宝 App。

- 上游模块作者：Hey-sayiwanna
- 上游模块版本：v7（2026-12-06）
- 上游脚本：`TaobaoFlashPure.v7.js`
- 本移植使用固定版本源码快照：`ifflagged/Romeo@38c4619` 中的 `Hey-sayiwanna_TaobaoFlashPure.v7.js`
- 独立插件：`plugins/TaobaoFlashPure.plugin`
- 不属于 `allAdRewrite.plugin`，不参与综合插件合并。

## 保留的功能

首页广告/竞价店/横幅净化、首页顶部频道按钮三种模式（默认精简/自选显示/全部去除）、首页静态容灾数据恢复、开屏/视频/红包弹窗/冷启动弹窗拦截、消息中心推广与红包助手清理、商超底栏福利入口、个人页冗余模块清理、购物车常买推荐清理，以及本地设置页面。

## Loon 适配

- Surge `[Map Local]` 转换为 Loon `[Rewrite]` 的 Mock 响应。
- Surge `[Header Rewrite]` 转换为 Loon 请求 Header 删除规则。
- Surge `REJECT-NO-DROP` 与 `pre-matching` 不直接照搬，分别映射为 Loon `REJECT` 与普通规则。
- Surge 脚本中的本地设置页面通过 Loon Request Script 的 `$done({response:{...}})` 返回；设置数据使用 Loon `$persistentStore`。
- 两条 Script 规则共用一个脚本文件，分别负责设置页请求和核心响应净化。

## 使用

添加 `plugins/TaobaoFlashPure.plugin` 的 Raw URL 作为 Loon 插件订阅。当前可先使用 PR 分支 Raw URL 测试；确认后合并时再把插件中的脚本引用切换到 main：

`https://raw.githubusercontent.com/XcvcvX/loon-change/feat/taobao-flash-pure-loon/plugins/TaobaoFlashPure.plugin`

## 测试注意

首次验证建议只启用本插件，观察 Loon 请求/脚本日志与闪购首页、消息中心、我的页面、购物车和设置页。若同时启用其他闪购/饿了么去广告模块，可能出现重复拦截或 Mock 覆盖。确认功能后再决定是否与综合插件集成；本次变更不会改动 `allAdRewrite.plugin`。
