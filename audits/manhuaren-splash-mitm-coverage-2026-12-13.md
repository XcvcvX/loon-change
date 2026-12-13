# Manhuaren 开屏规则 MITM 覆盖修复（2026-12-13）

## 发现

综合插件已有请求阶段 Rewrite：`.*mangaapi.manhuaren.\\w{2,4}/v\\d/public/(getStartUpMessage|getStartPageAds|getShelfActivity)`，但 MITM hostname 列表没有 `mangaapi.manhuaren` 相关主机。HTTPS 请求未进入 MITM 时，该请求阶段 Rewrite 无法看到 URL，因此“规则存在”并不代表能拦截开屏请求。

## 修复

- 在本地覆盖阶段补回两个有来源依据的精确主机：`mangaapi.manhuaren.com`、`tel.mangaapi.manhuaren.com`。
- 同步更新 `allAdRewrite.plugin` 生成快照，避免仓库当前产物与构建行为不一致。
- 不引入上游较宽的 `*mangaapi.manhuaren.*` 通配符，避免扩大到未核实的前缀和顶级域名。
- 不修改 Rewrite 匹配路径、动作或其他业务规则。

## 来源依据

- [blackmatrix7 Advertising.plugin](https://github.com/blackmatrix7/ios_rule_script/blob/master/rewrite/Loon/Advertising/Advertising.plugin)：包含 Manhuaren 启动接口规则。
- [gys619 blockAds.sgmodule](https://github.com/gys619/surge-tools/blob/main/adblock/blockAds.sgmodule)：明确列出 `mangaapi.manhuaren.com` 与 Manhuaren 通配主机，并包含 `tel.mangaapi.manhuaren.com` 相关接口规则。

## 风险边界

本次只增加两个精确 MITM hostname，不添加域名级 REJECT，也不扩大到整个 `manhuaren.com`。这会让对应主机的 TLS 流量进入 MITM，最终是否与当前 Manhuaren 客户端版本兼容仍需设备侧观察；静态 CI 只能验证配置覆盖和规则保留，不能替代真机握手与启动流程测试。
