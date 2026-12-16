# 非广告遥测类全局域名拦截清理（2026-12-16）

## 审计范围与结论

本次对 `allAdRewrite.plugin` 的整个 `[Rule]` 段进行审计，重点检查整域名/域名后缀/域名关键字 REJECT，而不是只凭 `stat/log/track` 字符串机械删除。

- 共移除 **86 条**明确属于统计、事件/日志上报、崩溃与性能诊断、安装归因/深链或通用 SDK 服务的全局拦截。
- 删除只作用于 `[Rule]`；不会删除同一域名下的路径级广告过滤，也不会修改 `[Rewrite]`、`[Script]` 或 `[MITM]`。
- 自动更新时由 `tools/apply_local_overrides.py` 再次执行精确清理；`optimization_output_invariants.json` 将这批规则列为禁止回流项。
- 保留实际广告投放/素材域名及已验证的开屏接口，包括 `pglstatp-toutiao.com`、`pangle.io`、`dsp.ads.umeng.com`、`df.tanx.com`、`adsmind.gdtimg.com`、`business.msstatic.com`、`h-adashx.ut.fliggy.com`、`impdsp.meituan.com`，以及美团外卖已验证的 `img.meituan.net` / `wmapi.meituan.com` 路径规则。

## 移除的精确规则清单

### App 性能、崩溃、日志与事件统计

- `DOMAIN,apm.pinduoduo.com,REJECT`
- `DOMAIN,apm-a.pinduoduo.com,REJECT`
- `DOMAIN,atrace.chelaile.net.cn,REJECT`
- `DOMAIN,logs.chelaile.net.cn,REJECT`
- `DOMAIN,apmplus.volces.com,REJECT`
- `DOMAIN,ali-stats.jpush.cn,REJECT`
- `DOMAIN,gd-stats.jpush.cn,REJECT`
- `DOMAIN,analytics.oceanengine.com,REJECT`
- `DOMAIN,mobads-logs.baidu.com,REJECT`
- `DOMAIN,extlog.snssdk.com,REJECT`
- `DOMAIN,mcs.snssdk.com,REJECT`
- `DOMAIN,click-bes.baidu.com,REJECT`
- `DOMAIN,eclick.baidu.com,REJECT`
- `DOMAIN,hm.baidu.com,REJECT`
- `DOMAIN,ios.bugly.qq.com,REJECT`
- `DOMAIN,pro.bugly.qq.com,REJECT`
- `DOMAIN,otheve.beacon.qq.com,REJECT`
- `DOMAIN,rmonitor.qq.com,REJECT`
- `DOMAIN,tpstelemetry.tencent.com,REJECT`
- `DOMAIN,stat.y.qq.com,REJECT`
- `DOMAIN,stat6.y.qq.com,REJECT`
- `DOMAIN,oth.str.mdt.qq.com,REJECT`
- `DOMAIN,h.trace.qq.com,REJECT`
- `DOMAIN-KEYWORD,trace.qq.com,REJECT`
- `DOMAIN-KEYWORD,trace.video.qq.com,REJECT`
- `DOMAIN,beacon-api.aliyuncs.com,REJECT`
- `DOMAIN,applog.uc.cn,REJECT`
- `DOMAIN,sdk-log.partner.sm.cn,REJECT`
- `DOMAIN,logrcv.aiclk.com,REJECT`
- `DOMAIN,retcode.alicdn.com,REJECT`
- `DOMAIN,arms-retcode.aliyuncs.com,REJECT`
- `DOMAIN,xlog.jd.com,REJECT`

### 阿里系与广告 SDK 的通用埋点/归因

- `DOMAIN,adtrack.xiaojukeji.com,REJECT`
- `DOMAIN,adashx.m.taobao.com,REJECT`
- `DOMAIN,h-adashx.ut.taobao.com,REJECT`
- `DOMAIN,ut.taobao.com,REJECT`
- `DOMAIN,adtrack.e.kuaishou.com,REJECT`
- `DOMAIN,adash.man.aliyuncs.com,REJECT`
- `DOMAIN-SUFFIX,adjust.com,REJECT`
- `DOMAIN-SUFFIX,adjust.io,REJECT`
- `DOMAIN-SUFFIX,adjust.net.in,REJECT`
- `DOMAIN,app-analytics-services.com,REJECT`
- `DOMAIN,firebaselogging-pa.googleapis.com,REJECT`
- `DOMAIN,firebaseinappmessaging.googleapis.com,REJECT`
- `DOMAIN-SUFFIX,appsflyersdk.com,REJECT`
- `DOMAIN-SUFFIX,amplitude.com,REJECT`
- `DOMAIN,data.mistat.xiaomi.com,REJECT`
- `DOMAIN,tracking.intl.miui.com,REJECT`
- `DOMAIN,statis.miwuad.com,REJECT`
- `AND, ((DOMAIN-KEYWORD, adash), (DOMAIN-SUFFIX, ut.taobao.com)), REJECT`

### 统计、安装归因、渠道与推送 SDK 的宽泛后缀封锁

- `DOMAIN,ali-stats.jpush.cn,REJECT`
- `DOMAIN,gd-stats.jpush.cn,REJECT`
- `DOMAIN-SUFFIX,staevent.work,REJECT`
- `DOMAIN-SUFFIX,statchannel.store,REJECT`
- `DOMAIN-SUFFIX,openinstall.online,REJECT`
- `DOMAIN-SUFFIX,oplinking.com,REJECT`
- `DOMAIN-SUFFIX,deepinstall.com,REJECT`
- `DOMAIN-SUFFIX,openinstall.com,REJECT`
- `DOMAIN-SUFFIX,installtongji.top,REJECT`
- `DOMAIN-SUFFIX,openlink.cc,REJECT`
- `DOMAIN-SUFFIX,opstatistics.com,REJECT`
- `DOMAIN-SUFFIX,installtongji.online,REJECT`
- `DOMAIN-SUFFIX,statschannel.xyz,REJECT`
- `DOMAIN-SUFFIX,staevent.xyz,REJECT`
- `DOMAIN-SUFFIX,opstatistics.cn,REJECT`
- `DOMAIN-SUFFIX,openinstall.top,REJECT`
- `DOMAIN-SUFFIX,openinstall.io,REJECT`
- `DOMAIN-SUFFIX,statsinstall.xyz,REJECT`
- `DOMAIN-SUFFIX,statchannel.top,REJECT`
- `DOMAIN-SUFFIX,getui.com,REJECT`
- `DOMAIN-SUFFIX,getui.net,REJECT`
- `DOMAIN-SUFFIX,igexin.com,REJECT`
- `DOMAIN-SUFFIX,jiguang.cn,REJECT`
- `DOMAIN-SUFFIX,jpush.cn,REJECT`
- `DOMAIN-SUFFIX,jpush.io,REJECT`
- `DOMAIN-SUFFIX,mob.com,REJECT`
- `DOMAIN-SUFFIX,umtrack.com,REJECT`
- `DOMAIN-SUFFIX,umeng.com,REJECT`
- `DOMAIN-SUFFIX,umsns.com,REJECT`
- `DOMAIN-SUFFIX,umtrack1.com,REJECT`
- `DOMAIN-SUFFIX,umtrack0.com,REJECT`
- `DOMAIN-SUFFIX,umtrack2.com,REJECT`
- `DOMAIN-SUFFIX,umengcloud.com,REJECT`
- `DOMAIN-SUFFIX,statisticslinks.com,REJECT`

### 其他已确认的遥测端点

- `DOMAIN-SUFFIX,um0.cn,REJECT`
- `DOMAIN-SUFFIX,umv0.com,REJECT`
- `DOMAIN-SUFFIX,umv5.com,REJECT`
- `DOMAIN-SUFFIX,um1.cn,REJECT`

## 处理边界与影响

- JPush、极光、个推、MobTech、友盟等整域后缀拦截已移除。它们可能承担推送、分享、设备归因或行为分析等多种功能；恢复访问后，这些非广告 SDK 功能不再被本插件全域阻断。
- Adjust、AppsFlyer、OpenInstall、Amplitude、Firebase 等归因/分析/消息服务的全域拦截已移除。应用可能恢复相关归因、深链、消息或分析请求。
- 只移除了可明确识别的遥测/诊断/归因类规则。对名称含 `log`、`event`、`track` 但可能承载广告投放、广告配置或业务接口的混合用途域名，没有仅凭名称删除。
- `amdc.alipay.com` 等 HTTPDNS/网络调度基础设施不属于本次遥测清单，未作修改。
- `DOMAIN,atoken.m.taobao.com,REJECT` 等非遥测业务端点不在本次范围，未作修改。

## 验证要求

- 回归测试确认精确清理只发生在 `[Rule]`，不会碰同名 Rewrite 行。
- 回归测试确认上述广告投放/素材规则仍然存在。
- 最终产物门禁禁止这批全局遥测拦截重新进入插件。
- CI 通过后再合并；本报告不声称这些 SDK 流量完全无价值，只说明它们不是去除开屏广告所必需的全域封锁。
