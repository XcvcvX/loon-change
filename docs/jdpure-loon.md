# 京东纯净规则：已合并至 allAdRewrite

京东 JDPure 已从独立试用插件整合进仓库根目录的 `allAdRewrite.plugin`。用户已在 iPhone 上确认京东首页、「我的」页面和商品详情页均正常；本次合并保留这轮设备验证过的处理方式。

## 整合方式

- 不再需要单独安装或启用 `JDPure-Loon-Test.plugin`。
- allAdRewrite 直接调用上游固定版本的 JDPure JavaScript，不在本仓库复制或二次打包上游脚本：
  - 上游仓库：https://github.com/Hey-sayiwanna/Surge-Modules
  - 固定脚本版本：`JDPure.v18.js`
  - 固定 commit：`d52745fc8135d07a3dab28f841ac8820047195ca`
  - 运行时地址：https://raw.githubusercontent.com/Hey-sayiwanna/Surge-Modules/d52745fc8135d07a3dab28f841ac8820047195ca/JDPure.v18.js
- 保留三个可配置参数：首页顶栏保留特价、首页顶栏保留新品、「我的」页保留钱包。当前默认值为关闭特价、关闭新品、保留钱包。
- 参数使用 Loon 新版 Script 的**对象型插件参数**，字段名与上游一致：`top_keep_tejia`、`top_keep_new`、`keep_wallet`。此方式要求 Loon 3.5.1 Build 983 或更新版本；上游 v18 已明确增加对 Loon 对象型 `$argument` 的支持。
- 保留主 API、秒送 API、两个 H5 活动页、本地设置页处理。v18 同时补齐京东 16.2 新架构钱包楼层识别，并修正 Loon 本地设置恢复默认时的存储删除方式。
- 保留请求阶段移除 `j-e-c`、`j-e-h`、`available-dictionary` 的 Header Rewrite。必须在请求发出前移除压缩协商头，不能等收到响应后再删除。
- 只增加脚本实际使用的 MITM 主机：`beta-api.m.jd.com`、`api-ai.jd.com`、`color.jddj.com`、`pro.m.jd.com`、`h5static.m.jd.com`。原有 `api.m.jd.com` 已在 allAdRewrite 中。

## 京东响应脚本归属

Loon 对同一个响应不会把多个 Response Script 自动串行执行，因此已消除重复处理：

- JDPure 负责它覆盖的京东主 API / 秒送 API 响应接口，包括 `start`、`welcomeHome`、`wareBusiness`、`uniformRecommend7` 等。
- 原有本地 `scripts/jingdong/jd.js` 仅保留 JDPure 不处理的 `readCustomSurfaceList`。
- 原来与商品详情页相关的 `uniformRecommend7` 已从 allAdRewrite 的拒绝规则中排除；其他明确的广告接口拦截保持不变。
- 为降低响应体处理成本，继续排除上游大流量 `uniformRecommend9/93`，不对它们启用 JDPure 全量遍历。

## 上游许可与维护

上游 README 对转载、二次打包和商业传播有明确限制。本仓库仅保存 Loon 适配规则与固定 commit 的远程脚本引用，不镜像脚本正文。后续升级必须固定到新的 commit 并重新审查接口覆盖、脚本重叠和实际运行效果，不应直接改成上游 `main`。

## 使用

更新现有 `allAdRewrite.plugin` 即可，不要再同时启用旧的独立试用插件。若此前在京东「设置 → 去广告设置」保存过单独的开关值，请更新后进入该页连续点击两次「恢复默认」，清除优先级更高的本地保存值，之后才会使用 Loon 插件参数。刷新插件并完全退出后重开京东；当前默认效果是隐藏特价和新品、保留「我的」页钱包。
