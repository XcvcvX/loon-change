# 京东纯净：Loon 独立试用版

## 试用文件

仓库根目录的 [JDPure-Loon-Test.plugin](../JDPure-Loon-Test.plugin) 是独立插件。它不会自动加入或修改 `allAdRewrite.plugin`。

插件基于上游 `Hey-sayiwanna/Surge-Modules` 的 JDPure v18 模块说明与 v17 JavaScript 处理脚本制作。为了遵守上游仓库注明的转载/二次打包限制，仓库不复制上游 JS；插件直接调用上游原始脚本，并固定到以下不可变 commit：

- 上游仓库：https://github.com/Hey-sayiwanna/Surge-Modules
- 模块说明：`JDPure.sgmodule`（v18）
- 脚本：`JDPure.v17.js`
- 固定 commit：`1a56c85e6fc86a675a7a81361c3498eb2d2c9a71`
- 运行时 URL：`https://raw.githubusercontent.com/Hey-sayiwanna/Surge-Modules/1a56c85e6fc86a675a7a81361c3498eb2d2c9a71/JDPure.v17.js`

上游 README 限制转载、二次打包、售卖及商业传播。本仓库只保存 Loon 兼容配置和适配说明，不镜像 JS 内容；请遵循上游使用条款，仅作个人测试，不作商业用途。以后更新上游时应重新审查差异并更新固定 commit，而不是盲目改为 `main`。

## 已适配内容

- 使用 Loon 3.5.1(983)+ 的 Script v2 `request` / `response` 语法。
- 主响应脚本与 H5 脚本超时均设为 8 秒，与上游一致；保留 `uniformRecommend7` 商品详情半屏商品信息及购物车相关处理，同时排除可能承载大量商品卡片的 `uniformRecommend9/93` 首页/特价大流。
- 京东主 API、京东外卖秒送 API 的 JDPure Core 响应处理，按 `functionId` 白名单触发。
- 两个 H5 活动页处理。
- 京东「我的 → 设置 → 去广告设置」本地设置页；三个参数可在插件设置里调整，页面保存项使用 Loon `$persistentStore`。
- 将上游的 `j-e-c`、`j-e-h`、`available-dictionary` 请求协商头删除转换为 Loon 原生 Request Header Rewrite。必须在请求发出前删除 `available-dictionary`，让京东服务器不要协商返回 `dcb` 字典压缩响应；在响应阶段删除响应头已经太晚，无法解码已压缩的 Body。
- 仅声明脚本实际需要的六个 MITM hostname。

## 为降低冲突而暂缓移植的部分

这是一版功能适配试用，不是把 Surge 配置逐行翻译。以下内容没有导入：

- Surge 专用 `AND / PROTOCOL / DEST-PORT` 私有链路规则、整组 QUIC 拦截、HTTPDNS IP/CIDR 和 DNS 屏蔽。
- `DOMAIN-SUFFIX` 广告/统计域名屏蔽，以及 `DIRECT` 路由规则。
- `*.jddebug.com` Host 劫持。
- 上游 `[Map Local]` 的统计上报、广告点击、空广告接口、透明图等 Mock。
- 上游大批图片 CDN、Lottie、动态配置、XView 和购物车素材拦截规则。

原因是这些项和综合插件现有京东规则/用户自己的路由策略重叠概率较高，而且可能改变请求结果或网络路径。特别是图片 CDN 规则不能简单按域名粗略转换，否则会连商品图片一起误伤。首轮优先验证响应 JSON 清理、H5 页面和设置页，不把 DNS、QUIC 或全局路由变化混入试用。

上游模块的 Header Rewrite 是请求阶段处理：它删除客户端发给京东网关的压缩协商 Header，尤其是 `available-dictionary`，避免商品详情接口协商到 `Content-Encoding: dcb` 字典压缩响应。Loon 版本必须使用 `request.header.del`，不能在收到响应后再删除这些 Header。此次修正前误用了 Response Header 阶段，可能导致 `wareBusiness` 商品详情数据及其后续资源初始化无法正常处理。

上游原始 Surge Script 配置对主响应脚本设有 `max-size=2097152`（2 MB）。Loon Script v2 的公开 `with` 选项目前没有等价的 Body 大小上限；本插件不伪造这个参数，也不修改上游 JS。为降低成本，首版排除了 `uniformRecommend9/93` 这类大商品流，但保留 `uniformRecommend7`：上游明确说明它可能承载 0.01 元红包半屏商品详情与凑单商品流，不能像广告接口一样直接拒绝。其余命中接口仍需观察实际响应体大小与 8 秒超时日志。若实测出现超大响应或延迟，应进一步收窄接口范围，而不是放宽超时或复制上游脚本。

## 与现有 allAdRewrite 的冲突点

### 1. Response Script 的单响应互斥

当前 `allAdRewrite.plugin` 第 3170 行把以下接口交给 `scripts/jingdong/jd.js`：

- `start`
- `welcomeHome`
- `deliverLayer`
- `orderTrackBusiness`
- `getTabHomeInfo`
- `myOrderInfo`
- `personinfoBusiness`
- `readCustomSurfaceList`

上游 JDPure Core 与其中前七个 `functionId` 重叠；它没有处理 `readCustomSurfaceList`。Loon 对同一响应最多选择一条 Response Script，并按最终配置顺序取第一条完整命中的规则。因此两份脚本不会安全地串行叠加；靠后的脚本不会再执行。

**共存试用时，将本插件放在 `allAdRewrite.plugin` 之前。** 这样重叠的七类接口优先交给 JDPure；`readCustomSurfaceList` 仍由后面的 allAdRewrite 脚本处理。若其他京东插件也注册了相同响应 URL 的 Response Script，应关闭其中一个重叠处理器或调整顺序，不要假定脚本会合并执行。

### 2. allAdRewrite 仍有请求级拦截

综合插件原先把 `uniformRecommend7` 与 `searchBoxWord` 等广告接口一起拒绝；这会误伤商品详情半屏商品信息及凑单流。本次修复已在本地覆盖流水线中移除 `uniformRecommend7` 这一项，其他广告接口（如 `searchBoxWord`、`lite_advertising`）仍按原规则处理。

### 3. Rewrite 与 Script 的优先关系

Loon 的 Response Body Rewrite 命中会阻止对应 Response Script 执行；仅修改 Header 的 Rewrite 不会因为这一点自动禁用脚本。因此若再叠加第三方京东插件，需特别检查它是否对相同 API 做了响应 Body Rewrite，而不只检查是否有相同域名。

## 安装与试用顺序

1. 在 Loon 中添加独立插件：  
   `https://raw.githubusercontent.com/XcvcvX/loon-change/main/JDPure-Loon-Test.plugin`
2. 将它放在 `allAdRewrite.plugin` 之前。
3. 试用期间不要再启用其他会处理相同京东 API 响应体的去广告脚本；若要比较另一个京东模块，先单独测试，不要让两份响应脚本争抢同一个 URL。
4. 默认参数为：保留首页「特价」、隐藏「新品」、隐藏「我的」钱包。可在插件参数中更改；也可按上游脚本提供的京东本地设置页进行保存。
5. 逐项测试京东主 App、秒送页、京东外卖 App、商品详情、搜索、我的页、消息页和 H5 页面；同时确认登录、搜索、商品图、加购、下单及支付流程正常。

## 反馈时请提供

- Loon 日志中命中的 URL（可遮掉订单号、用户标识和查询参数里的隐私值）。
- 出问题的页面/操作，以及是否同时启用了其他京东插件。
- 预期效果、实际效果和是否可以稳定复现。

用户反馈正常后，再评估哪些功能可合并到 `allAdRewrite.plugin`。合并前会再次做规则去重、脚本路由归属和 MITM 覆盖审计；目前不会自动合并。
