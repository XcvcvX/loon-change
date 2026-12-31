#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Cameron's personal plugin variant from the aggregate plugin.

Subtraction only: removes entries attributable to apps Cameron confirmed he
does not use, plus the pstatp.com MITM wildcard (see mitm_policy.py).
Entries with real device hits are whitelisted and never removed.
Also removes provably redundant entries (2026-12-25 duplicate audit,
decisions confirmed by Cameron the same day): narrow domain rules fully
covered by a same-policy wider rule; later reject rewrites fully covered
by an earlier reject rewrite (different action: drop the later line, keep
current behaviour); rewrites/MITM hosts shadowed by a DOMAIN REJECT rule;
https-only rewrites whose literal host has no MITM coverage (can never
match); confirmed orphan MITM hosts (DROP_HOSTS); one duplicate YouTube
sampling script. Judgement is conservative: anything not provably covered
is kept, and different-policy rule overlaps are never touched.
Bodian Music shares the Kuwo backend host bd-api.kuwo.cn; its popup/advert
entries are protected so cutting the Kuwo app does not take them along
(capture-verified 2026-12-26). The Tencent Music ad hosts tmead*.y.qq.com
are likewise protected from the QQ Music cut, and ad.tencentmusic.com is
injected as an extra REJECT rule (EXTRA_RULES).
Round 3 (2026-12-29): Cameron reverse-excluded the zero-hit groups he
does not use (video/music/reading, travel/life, shopping, banking,
WeChat mini-program, unattributed hosts). Round-3 matching runs
before the PROTECT list (which still guards round 2), with its own
keep list for shared hosts: Taobao's upp gateway branch of the 1688
script line is narrowed instead of cut, WeChat official-account
rewrites, Baidu Map and Taobao arguments survive. The ByteDance
BYTEDANCE-2 script was kept then, but a 2026-12-31 audit showed it
is a mis-tagged Tencent News script on the pangolin SDK trigger
with zero hits, so Cameron confirmed removing it plus the dead
ByteDance material rewrites and their MITM hosts; the pangolin /
-ad-sign REJECT rules (real hits) stay.
Output is a separate file; the aggregate release is untouched.
"""
import argparse, json, re, sys
from collections import Counter

EXCLUDED_APPS = {
    "知乎": ["zhihu"],
    "航旅纵横": ["umetrip", "航旅纵横"],
    "大麦": ["damai", "mtop.film", "大麦"],
    "人人视频": ["rr.tv", "rrtv", "人人视频"],
    "漫画人": ["manhuaren", "kkmh", "漫画人"],
    "读书365": ["dushu365", "读书365"],
    "华住": ["huazhu", "homeinns", "bthhotels", "华住"],
    "亚朵": ["yaduo", "atour", "亚朵"],
    "锦江": ["bestwehotel", "锦江"],
    "希尔顿": ["hilton", "希尔顿"],
    "沃尔玛/山姆": ["walmartmobile", "ghsmpwalmart", "沃尔玛", "山姆"],
    "挖煤姬": ["meruki", "mercari", "挖煤姬"],
    "星巴克": ["starbucks", "星巴克"],
    "海底捞": ["kiwa-tech", "haidilao", "海底捞"],
    "Foodpanda": ["fd-api", "foodpanda"],
    "3HK": ["three.com.hk", "3hk"],
}

# Round 2 (2026-12-25): 95 not-installed + 18 uncertain, confirmed by Cameron.
ROUND2_APPS = {'360': ['360.cn', '360cam'],
 '36氪': ['36kr'],
 '58同城': ['58.com', '58cdn'],
 '91/成人站': ['91porn', '51cg1'],
 'AcFun': ['acfun'],
 'CSDN': ['csdn'],
 'ETC/停车': ['etcp', 'jparking'],
 'IT之家': ['ithome'],
 'JavDB': ['javdb', 'btyjscl'],
 'Keep': ['gotokeep', 'keepcdn'],  # bare 'keep' would hit JD args top_keep_*/keep_wallet
 'LINE': ['line.me', 'line-apps', 'line-scdn', 'linecorp'],
 'QQ音乐': ['y.qq.com', 'music.y.qq'],
 'Reddit': ['reddit'],
 'Soul以外社交': ['maimai', 'blued', 'taou', 'momo'],
 'T3出行': ['t3go'],
 'UC浏览器': ['uc.cn', 'ucweb'],
 'V2EX': ['v2ex'],
 '丁香园': ['dxy'],
 '七牛/云存储': ['qiniu', 'qbox', 'qiniup'],
 '上海农商/其他银行': ['srcb', 'grcbank', 'jlbank', 'aibank', 'bankcomm.com.cn'],
 '上海银行': ['bosc'],
 '东航': ['ceair'],
 '中信银行': ['ecitic'],
 '亚马逊': ['amazon'],
 '便利店': ['lawson', 'familymart', '全家', '罗森', 'yorentown'],
 '其他App脚本': ['duitang', 'usmile', 'qbb', '51cto', 'foliday', 'cloudpnr'],
 '农业银行': ['abchina'],
 '前程无忧/猎聘': ['51job', 'liepin'],
 '北京银行': ['bankofbeijing'],
 '南航': ['csair'],
 '厦航': ['xiamenair'],
 '去哪儿': ['qunar'],
 '叮咚买菜': ['ddxq'],
 '吉祥航空': ['juneyaoair'],
 '同程': ['17u.cn', 'ly.com', 'tongcheng'],
 '咪咕': ['miguvideo', 'migu'],
 '唯品会': ['vipshop', 'appvipshop'],
 '国航': ['airchina'],
 '天气（非彩云）': ['moji', 'weather.com.cn', '2345'],
 '宝宝树': ['babytree'],
 '导购': ['51fanli', 'manmanbuy'],
 '小兔充充/充电': ['xiaotucc'],
 '小宇宙': ['xiaoyuzhou'],
 '小黑盒': ['xiaoheihe'],
 '少数派': ['sspai'],
 '川航': ['sichuanair'],
 '巴哈姆特': ['gamer.com.tw'],
 '平安': ['pingan'],
 '广发银行': ['cgbchina', 'cgbank'],
 '当当': ['dangdang'],
 '快看漫画': ['kuaikanmanhua'],
 '快递100/物流': ['kuaidi100', 'kuaidihelp'],
 '懂球帝': ['dongqiudi'],
 '招商银行': ['cmbchina', 'cmbwinglung', 'cmbcc', 'cmbimg'],
 '挂号医疗': ['guahao', '91160', 'suh.cn'],
 '掌阅/书旗': ['ireader', 'shuqireader', 'zhangyue', 'shuqistat'],
 '斗鱼': ['douyu'],
 '春秋': ['springairlines'],
 '智能洗衣': ['zhinengxiyifang'],
 '曹操出行': ['caocaokeji'],
 '最右': ['izuiyou'],
 '朴朴': ['pupuapi', 'pupumall'],
 '极光推送': ['jpush', 'jiguang'],
 '永辉': ['yonghuivip'],
 '汽车之家/易车': ['autohome', 'yiche', 'autoimg'],
 '浦发银行': ['spdb'],
 '海尔智家': ['haier'],
 '海航': ['hnair'],
 '潮流': [],
 '澎湃/人民日报': ['thepaper', 'peopleapp'],
 '爱回收': ['aihuishou'],
 '猫耳FM': ['missevan'],
 '百词斩/学习': ['chaoge', 'peiyinxiu', '1314zhilv'],
 '百词斩以外教育': ['youdao', 'iciba', '51cto教育', 'chaoxing', 'icourse163'],
 '皮皮虾': ['pipix', 'ppx'],
 '神策': ['sensorsdata'],
 '稿定': ['gaoding'],
 '穷游': ['qyer'],
 '网易云音乐': ['163music', 'music.163'],
 '网易新闻': ['163news', 'c.m.163', 'gw.m.163'],
 '美图秀秀': ['meitu'],
 '腾讯新闻': ['inews.qq', 'txnews'],
 '航班管家/高铁管家': ['umetrip管家', 'flightmanager', 'gaotie', 'huochepiao'],
 '苏宁': ['suning'],
 '茶饮咖啡': ['sexytea',
          'manner',
          'cotti',
          'mstand',
          'guming',
          'chagee',
          '茶颜',
          '一点点',
          'coco',
          '古茗',
          'alittle-tea',
          'mxbc',
          '蜜雪'],
 '萤石': ['ys7', 'ezviz'],
 '薄荷健康': ['boohee'],
 '虎嗅': ['huxiu'],
 '虎扑': ['hupu'],
 '虎牙': ['huya'],
 '西贝': ['xibei'],
 '豆瓣': ['douban'],
 '财新/财经': ['caixin'],
 '货拉拉': ['huolala'],
 '起点读书': ['qidian'],
 '车来了': ['chelaile'],
 '转转': ['zhuanzhuan'],
 '达达': ['imdada'],
 '迅雷': ['xunlei'],
 '酷我': ['kuwo'],
 '酷狗': ['kugou'],
 '醒图/Wuta': ['wuta'],
 '闪送': ['ishansong'],
 '问卷星': ['wjx'],
 '阿里云盘': ['alipan', 'adrive'],
 '青桔': ['qingju', '青桔'],
 '顺丰': ['sf-express'],
 '飞客茶馆': ['flyert'],
 '飞常准': ['variflight'],
 '飞牛/大润发': ['feiniu'],
 '饿了么': ['ele.me', 'elemecdn', 'eleme'],
 '首汽/01专车': ['01zhuanche'],
 '马蜂窝': ['mafengwo']}
# Round 3 (2026-12-29): zero-hit reverse exclusion confirmed by Cameron.
# Keywords audited per section against the personal build: bare
# 'dianping' would hit a JD functionId, so only dotted/tagged forms;
# 'ems'/'ccb'/'sdb' likewise only in dotted or tagged form.
ROUND3_APPS = {
    "爱奇艺": ["iqiyi"],
    "Soul": ["soulapp", "soul_qx", "tag=soul"],
    "微博": ["weibo", "sinaapp"],
    "什么值得买": ["smzdm"],
    "芒果TV": ["mgtv", "xmgtv"],
    "优酷": ["youku"],
    "喜马拉雅": ["ximalaya", "xmly", "xmcdn"],
    "百度贴吧": ["tieba"],
    "哔哩哔哩漫画": ["manga.bilibili", "bilibilimanga"],
    "酷安": ["coolapk"],
    "百度网盘": ["pan.baidu", "baidupcs", "baidupan"],
    "夸克": ["quark"],
    "BYBUTTER": ["bybutter"],
    "盒马": ["freshippo", "shyhhema", "盒马"],
    "大众点评": ["dianping.com", "dianping.js", "tag=dianping",
                 "点评-", "大众点评"],
    "12306": ["12306"],
    "猫眼": ["maoyan", "猫眼", "pipi.cn"],
    "瑞幸": ["lkcoffee", "瑞幸"],
    "肯德基": ["kfc", "肯德基", "yumchina"],
    "得物": ["dewu", "poizon"],
    "企迈点单": ["qmai", "企迈"],
    "扫码取件推荐": ["扫码取件"],
    "台风路径": ["tflj"],
    "上海公共交通卡": ["sptcc"],
    "掌上公交": ["mygolbs"],
    "EMS/中国邮政": ["ems.com.cn", "tag=ems", "中国邮政"],
    "韵达": ["yunda"],
    "1688": ["ali1688_", "1688.com", "1688-onerror", "mtop.(?:1688",
             "1688净化"],
    "阿里巴巴": ["tag=alibaba-2"],
    "小米商城": ["mishop", "api.m.mi.com", "shop-api.retail.mi.com",
                 "shopapi.io.mi.com"],
    "交通银行/买单吧": ["bankcomm", "maidanba", "买单吧"],
    "建行/建行生活": ["ccb.com", "ccbhome", "ccblife", "tag=ccb"],
    "广发信用卡": ["95508"],
    "InMotion": ["cncbinternational", "inmotion"],
    "人保": ["picc"],
    "数字人民币": ["ecny", "pbcdci"],
    "SDB": ["sdb.com", "tag=sdb"],
    "微信": ["weixin110", "security.wechat", "wechat_unblock",
             "tag=wechat,"],
    "微信小程序通用": ["wechatappletgeneral"],
    "MCLOUD": ["cmpassport", "mcloud"],
    "QUDA": ["8quan", "quda"],
    "SQKB": ["17gwx", "sqkb"],
    # Sogou Input (2026-12-30): script executed on every typing
    # burst but records showed 17/17 HTTP 200, zero 404s -- the
    # octet-stream condition no longer matches, so Cameron
    # confirmed removing the whole group incl. its MITM hosts.
    "搜狗输入法": ["sginput", "sogou.com", "tag=sogou"],
    # Baicizhan (2026-12-30): Cameron confirmed removing the group.
    # Its only true entries are the 7n.bczcdn.com launch-ad rewrite
    # and MITM host. The 13 tag=BAICIZHAN* scripts are Bilibili
    # purification (app/api/live.bilibili.com triggers, bilibili
    # script paths) mis-tagged upstream, so keywords must stay in
    # dotted-domain form -- bare 'baicizhan' would cut Bilibili.
    "百词斩": ["bczcdn.com", "baicizhan.com"],
}

# Shared hosts/lines round 3 must not take along: the 1688 script line
# also carries Taobao's upp gateway branch (narrowed in
# adjust_1688_shared), WeChat official-account ad rewrites and DNS
# rejects stay, Baidu Map hosts/arguments stay, Taobao arguments stay.
# 'snssdk'/'bytedance' here only guard the remaining Rule entries
# (bds.snssdk.com REJECT, tnc DIRECT); the dead BYTEDANCE-2 script and
# material rewrites are cut explicitly in app_of before this list.
ROUND3_KEEP = ["scripts/1688/1688.js", "mp.weixin", "dns.weixin",
               # Meituan-Waimai shark ad host; ROUND3 Dianping cut runs
               # before PROTECT, so keep it here explicitly.
               "shark.dianping.com",
               "map.baidu", "bdmap_", "tb_", "snssdk", "bytedance"]


# Round 4 (2026-12-31): rewrite long-tail pruning confirmed by Cameron.
# Explicit: lakala.com, 51credit.com, xueqiu.com, boc.cn. Plus every
# rewrite domain group with zero hit evidence in the merged sampling
# windows whose app is not in Cameron's installed list (2026-12-25
# export). Kept despite zero hits: installed/retained apps, B-class
# low-frequency groups Cameron did not name (zuche/fcbox/10086/95504/
# ysepay/u51/10010), shared ad-SDK/cloud hosts (kakamobi, aliyuncs,
# bcebos, pstatp, enmonster), and generic
# no-domain mtop patterns serving installed apps. Keywords are dotted
# domains audited against the personal build: gaia.ch.com / api.feng.com
# / app-api.niu.com are host-scoped so substring neighbours
# (narwaltech, laifeng, tuniu) are not taken along. Scope is Rewrite
# and MITM only, so Rule/Script entries for these domains stay.
ROUND4_REWRITE_DOMAINS = (
    '00bang.cn', '10099.com.cn', '10101111cdn.com', '10jqka.com.cn',
    '11222.cn', '1234567.com.cn', '133.cn', '139.com',
    '17kjs.com', '17usoft.com', '1qianbao.com', '21ec74.com',
    '21jingji.com', '233.com', '2bulu.com', '2dfire.com',
    '2q10.com', '4gtv.tv', '500px.com.cn', '51credit.com',
    '5idream.net', '95598pay.com', '96225.com', 'ahzs10000.com',
    'aia.com.cn', 'aicarmap.com', 'aiqiangua.com', 'air-matters.com',
    'ajkimg.com', 'alenable.com', 'aomiapp.com', 'api.feng.com',
    'app-api.niu.com', 'appsimg.com', 'awtmt.com', 'badmintoncn.com',
    'bahecloud.com', 'banyuetanapp.com', 'bdatu.com', 'benewtech.cn',
    'benlailife.com', 'bestv.com.cn', 'bitqiu.com', 'black-unique.com',
    'blibee.com', 'bluecardsoft.com', 'boc.cn', 'bodivis.com.cn',
    'bwton.com', 'bydauto.com.cn', 'bytescm.com', 'caijing.com.cn',
    'caijingmobile.com', 'camera360.com', 'carlsberg.asia', 'catchtable.net',
    'cdmcaac.com', 'cdnmama.com', 'cdtft.cn', 'cdzghome.com',
    'cgws.com', 'charmdeer.com', 'chebada.com', 'chengdu.gov.cn',
    'chery.cn', 'chinahxzq.com.cn', 'chinastock.com.cn', 'chuangkit.com',
    'cib.com.cn', 'cibfintech.com', 'cloudbae.cn', 'cls.cn',
    'clubmedmnp.com', 'cmbc.com.cn', 'cmgadx.com', 'cntaiping.com',
    'cp.com.cn', 'crunchyroll.com', 'cyapi.cn', 'd3yuiw4.com',
    'ddpai.com', 'deppon.com', 'dfcfw.com', 'djiits.com',
    'dmall.com', 'doh.pub', 'dongfeng-nissan.com.cn', 'dpm.org.cn',
    'dzh.com.cn', 'e-chinalife.com', 'eastmoney.com', 'edaijia.cn',
    'elong.com', 'etczs.net', 'eudic.net', 'faw-vw.com',
    'feidee.com', 'feidee.net', 'fenbi.com', 'fengshows.cn',
    'fengshows.com', 'fenqile.com', 'fenxianglife.com', 'fitdays.cn',
    'flipchina.cn', 'flydigi.com', 'flymodem.com.cn', 'fosunhanig.com',
    'fotoable.com', 'fqfin.cn', 'frdic.com', 'gacmotor.com',
    'gaia.ch.com', 'gaodun.com', 'gcores.com', 'ghac.cn',
    'github.com', 'gome.com.cn', 'gongkaoleida.com', 'gzyct.com',
    'hafoo.com.hk', 'haixue.com', 'hannto.com', 'haohaozhu.cn',
    'hbooker.com', 'helipay.com', 'hengdianfilm.com', 'hongyibo.com.cn',
    'hoopchina.com.cn', 'hsbcfts.com.cn', 'huachenjie.com', 'hualala.com',
    'huami.com', 'huatu.com', 'hxb.com.cn', 'hydlight.com',
    'hyhuo.com', 'i-xiaoma.com.cn', 'i3zh.com', 'i4.cn',
    'ibuscloud.com', 'icbc.com.cn', 'ifanr.com', 'imedao.com',
    'imlaidian.com', 'indeedpower.com', 'inke.cn', 'inoreader.com',
    'internetofcity.cn', 'intsig.net', 'itc.cn', 'ixiaochuan.cn',
    'iyingdi.cn', 'jampp.com', 'jddebug.com', 'jegotrip.com.cn',
    'jiahui.com', 'jiaoliuqu.com', 'jiediankeji.com', 'jiemian.com',
    'jjwxc.com', 'jslife.com.cn', 'jtexpress.com.cn', 'jxedt.com',
    'koudaibaobao.com', 'ksedt.com', 'kuaiduizuoye.com', 'kuiniuca.com',
    'laichon.com', 'laifeng.com', 'lakala.com', 'lanfanapp.com',
    'lanjiyin.com.cn', 'lbdj.com', 'learnywhere.cn', 'lechange.cn',
    'leisuapi.com', 'lenovo.cn', 'leoao.com', 'leshuazf.com',
    'lf127.net', 'lifeweek.com.cn', 'linkedin.com', 'longfor.com',
    'luckincoffeecdn.com', 'lxjchina.com.cn', 'maiche.com', 'mallcoo.cn',
    'maxxipoint.com', 'mcake.com', 'mgzf.com', 'miaopai.com',
    'midukanshu.com', 'mihoyo.com', 'mixcapp.com', 'mkzcdn.com',
    'msccruises.com.cn', 'mting.info', 'mucang.cn', 'mwee.cn',
    'my.com', 'myfriday.cn', 'mypikpak.com', 'narwaltech.com',
    'naver.com', 'naver.jp', 'nbtv.cn', 'ncarzone.com',
    'ngchina.cn', 'nhsa.gov.cn', 'nilbt.com', 'offerxiansheng.com',
    'okx.com', 'omesoft.com', 'onewo.com', 'online-cmcc.cn',
    'onstar.com.cn', 'openai.com', 'oray.com', 'oray.net',
    'oschina.net', 'pagoda.com.cn', 'pcauto.com.cn', 'pconline.com.cn',
    'perfectlingo.com', 'pin-dao.cn', 'pixiv.net', 'pizzahut.com.cn',
    'pocketuni.net', 'powerlong.com', 'psbc.com', 'psy-1.com',
    'qiaohuapp.com', 'qingcdn.com', 'qinlinad.com', 'quncrm.com',
    'realtech-inc.com', 'rsscc.com', 'saicmobility.com', 'scpgroup.com.cn',
    'sdo.com', 'seewo.com', 'sfacg.com', 'shanghaionstar.com',
    'shenzhentong.com', 'shouqiev.com', 'shunchangzhixing.com', 'simshine.cn',
    'skyscanner.com', 'sljkj.com', 'snailsleep.net', 'socdm.com',
    'sodalife.xyz', 'sogaha.cn', 'sohu.com', 'songguo7.com',
    'sparke.cn', 'sto.cn', 'suzhou.gov.cn', 'szbgcx.cn',
    'tailgdd.com', 'taptapdada.com', 'teamair.cn', 'tenchii.com',
    'tf.cn', 'thaiairways.com', 'tipsoon.com', 'tmuyun.com',
    'touker.com', 'toutiao.com', 'tratao.com', 'trip.cheap',
    'tujia.com', 'tuniu.com', 'txcmapp.com', 'txffp.com',
    'ulife.group', 'upwork.com', 'versa-ai.com', 'vistastory.com',
    'vistopia.com.cn', 'wacaijizhang.com', 'wallstcn.com', 'wallstreetcn.com',
    'wandacm.com.cn', 'wandafilm.com', 'wfdata.club', 'wifi188.com',
    'winbull8.com', 'wmpvp.com', 'wting.info', 'wtzw.com',
    'wufazhuce.com', 'wwldz.com', 'xbxxhz.com', 'xczim.com',
    'xfuse.fun', 'xiachufang.com', 'xiaofubao.com', 'xiaopeng.com',
    'xiaote.net', 'xiaoxiaoyouxuan.com', 'xiaoxiongmeishu.com', 'xiaozujian.com',
    'xinpianchang.com', 'xoyo.com', 'xueqiu.com', 'xycdn.com',
    'xyzq.cn', 'ydstatic.com', 'yh-jiudian.com', 'yhd.com',
    'yikaobang.com.cn', 'yinxiang.com', 'yiruikecorp.com', 'yisouti.com',
    'ykccn.com', 'ylyk.com', 'ymiot.net', 'youhaosoft.com',
    'youonbike.com', 'youzan.com', 'yto.net.cn', 'yuanfudao.com',
    'z-bank.com', 'zbj.com', 'zcool.com.cn', 'zeekstudio.com',
    'zepp.com', 'zhan.com', 'zhengzhou.gov.cn', 'zhidiantianxia.cn',
    'zhipin.com', 'zhoudamozi.com', 'zhuishushenqi.com', 'zhumanggroup.com',
    'ziroom.com', 'zjzwfw.gov.cn', 'zol.com.cn', 'zto.com',
    'zybang.com',
    # Tier-3 follow-up (2026-12-31, Cameron confirmed): unattributed /
    # dead groups guiderank-app, weidian (scripts already lost),
    # allahall/dailmo splash-image hosts, pcauto/pconline mrobot, and
    # Ximalaya wildcard rewrites (app excluded in ROUND3). '.xima' and
    # bare pcauto/pconline audited: only these Rewrite/MITM lines match.
    'guiderank-app.com', 'weidian.com', 'allahall.com', 'dailmo.com',
    'pcauto', 'pconline', '.xima',
)

PROTECT = ['amdc',
 'amap',
 'mp.weixin',
 'pinduoduo',
 'byteimg',
 'swiftgram',
 'snssdk',
 'maoyan',
 'bankcomm',
 'maidanba',
 'ctrip',
 'trip.com',
 'cainiao',
 'tuhu',
 'ccb',
 'boc.cn',
 'mcd.cn',
 'mcdonalds',
 'mi.com',
 'mihome',
 'hellobike',
 'baidupcs',
 'pan.baidu',
 'map.baidu.com',
 'bdmap_',
 # Xingjiu Taobao/1688/Cainiao integration: prefixed arguments and
 # shared Alibaba hosts must survive round-2 cuts (ele.me/ucweb).
 'tb_', 'ali1688_', '1688.com', 'mmstat.com', 'waimai-guide.ele.me',
 'poplayer.template.alibaba.com', 'gds.alibabadns.com',
 'dorangesource.alicdn.com', 'ossgw.alicdn.com', 'hudong.alicdn.com',
 'unet.ucweb.com', 'adtrack.qianwen.com',
 'mssdk.volces.com', 'ef-dongfeng.tanx.com', 'tanx.com',
 '百度地图',
 'quark',
 'kingsoft',
 'wps',
 'ecny',
 'xiaohongshu',
 'weibo',
 'bilibili',
 'hdslb',
 'jd.com',
 'jingdong',
 'meituan',
 # Xingjiu Meituan-Waimai integration: mt_ arguments and HTTPDNS helper
 # hosts without 'meituan' in the line must survive round cuts.
 'mt_hide_', 'sankuai.com', 'shark.dianping.com', 'httpdns.qcloud.com',
 'httpdns.aliyuncs.com', 'httpdns.baidubce.com',
 'dianping',
 'xiaojukeji',
 'diditaxi',
 'taobao',
 'youtube',
 'googlevideo',
 'spotify',
 '12306',
 'fliggy',
 'jin10',
 'kfc',
 'lkcoffee',
 'freshippo',
 'dewu',
 'goofish',
 'smzdm',
 'soulapp',
 'iqiyi',
 'youku',
 'mgtv',
 'xmly',
 'ximalaya',
 'alipay',
 'weidian',
 'weixin',
 'douyin',
 'amemv',
 'caiyun',
 'futu',
 'xueqiu',
 'eastmoney',
 '10jqka',
 'cls.cn',
 'wallstreetcn',
 '1234567',
 '10086',
 '189.cn',
 '10010',
 'sinopec',
 'starcharge',
 'unionpay',
 '95516',
 'bestpay',
 'picc',
 'epicc',
 'sgcc',
 '95598',
 'lianjia',
 'beike',
 'shihuo',
 'coolapk',
 'doubao',
 'xiaomi',
 # Bodian Music (installed) shares Kuwo's bd-api host; cutting the Kuwo
 # app must not remove Bodian's popup/advert entries or its MITM host.
 # Kuwo-app hosts (wapi/vip*/appi.kuwo.cn) stay cut.
 'bd-api.kuwo.cn',
 # Tencent Music ad SDK hosts: aggregate REJECT rules that the QQ Music
 # round-2 keyword 'y.qq.com' would otherwise cut (capture-verified
 # 2026-12-26, splash material fetched on Bodian cold start).
 'tmead.y.qq.com',
 'tmeadcomm.y.qq.com']

# Extra rules injected into the personal variant only. DOMAIN (exact)
# so no business host is hit.
# - ad.tencentmusic.com (confirmed 2026-12-26): Tencent Music ad
#   material host seen on Bodian cold start, absent from aggregate.
# - Meituan telemetry hosts (confirmed 2026-12-27): DNS empty-answer
#   61x in ~3h log window, then wasted FINAL proxy attempts. Exact
#   telemetry subdomains only; Meituan business hosts untouched.
#   al-log added 2026-12-28, same empty-answer pattern in log tail.
EXTRA_RULES = [
    "DOMAIN,ad.tencentmusic.com,REJECT",
    "DOMAIN,metrics-picture.d.meituan.net,REJECT",
    "DOMAIN,maplocatesdksnapshot.d.meituan.net,REJECT",
    "DOMAIN,route-stats.d.meituan.net,REJECT",
    "DOMAIN,al-log.d.meituan.net,REJECT",
]

# Real-hit whitelist (2026-12-25 device sample): never remove matching lines.
HIT_WHITELIST = ["amdc", "amap", "mp.weixin", "pinduoduo",
                 "byteimg", "swiftgram", "snssdk"]


REQUIRED_HOSTS = {"suyun-guest.daojia.com", "s1.api.tv.itc.cn",
                  "api.k.sohu.com", "waimai-guide.ele.me"}

# MITM orphan hosts confirmed for removal 2026-12-25: 14 with no static
# reference (incl. removed-app leftovers) + raw/gist script-download hosts.
# Six doubtful hosts stay: waimai-guide.ele.me, suyun-user.daojia.com,
# cl-gateway.tuhu.cn, mtteve.beacon.qq.com, iyes.youku.com, show.maoyan.com.
DROP_HOSTS = {"c.zhangle.com", "live.inst-service.htsc.com",
              "ccmsupport-sz.tenpay.com", "ap.dongdianqiu.com",
              "img0*.benlailife.com", "www.flyertrip.com",
              "geetest.htsc.com", "gw.xiaocantech.com",
              "*default.ixigua.com", "image.suning.cn",
              "mcs-mimp-web.sf-express.com", "ucmp-static.sf-express.com",
              "api.ahmobile.cn", "sdk.iad-05.braze.com",
              "raw.githubusercontent.com", "gist.githubusercontent.com"}

# Duplicate YouTube googlevideo sampling: same script/trigger as the
# no-body "YouTube 媒体响应日志" line, which is kept. Drop the with-body
# full-capture variant (confirmed 2026-12-25).
# YouTube three-set dedupe (2026-12-31, Cameron confirmed): the R-Store
# tag=YOUTUBE line runs an older Maasea youtube.response.js build on
# youtubei v[2-9] browse/next/player/search/reel/get_watch, duplicating
# the devchristian feed/player response purification (v1, hit-verified
# 2026-12-30) with zero hits of its own. The Maasea youtube.request.init
# line only injects captionLang (default off) into initplayback, which
# the devchristian timedtext subtitle entry covers; initplayback itself
# is already rejected by rewrite. Kept: the full devchristian set
# (feed/player/subtitle/background-playback/onesie) plus the Maasea
# youtube.response guide/account line, whose upload/immersive-button
# hiding is unique and hit-verified.
DROP_SCRIPT_TAGS = ('tag="YouTube 完整媒体开发采样"',
                    'tag=YOUTUBE,',
                    'tag=youtube.request.init')


# Dead ByteDance entries (2026-12-31, Cameron confirmed): the
# BYTEDANCE-2 script is a mis-tagged Tencent News adsense.js on the
# is.snssdk.com pangolin trigger, zero hits in every sample; the 7
# material/API rewrites (pstatp x3, snssdk /api/ad/, byteimg x2,
# musical.ly) have no hit evidence and the pstatp wildcard MITM was
# already dropped, so HTTPS material never matched them. Their MITM
# hosts (is.snssdk.com, api*.musical.ly) serve nothing else. Patterns
# are path-scoped and audited per section: the pangolin and
# -ad-sign.byteimg.com REJECT rules (175 + 8 real hits) and the
# bds.snssdk.com / tnc Rule entries do not match and stay.
BYTEDANCE_DEAD_REWRITES = (
    "pstatp.com/", "snssdk.com/api/ad/",
    "byteimg.com/ad-app-package", "byteimg.com/web.business.image",
    "musical.ly/api/ad/",
)
BYTEDANCE_DEAD_HOSTS = {"is.snssdk.com", "api*.musical.ly"}


def app_of(line, sec=None):
    low = line.lower().replace("\\", "")
    if sec == "Script" and "tag=bytedance-2" in low:
        return "字节错配脚本"
    if sec == "Rewrite" and any(k in low for k in BYTEDANCE_DEAD_REWRITES):
        return "字节无用复写"
    if sec == "MITM" and low.strip() in BYTEDANCE_DEAD_HOSTS:
        return "字节无用MITM"
    # Round-3 explicit cut: the Pinduoduo scan-pickup recommendation
    # script Cameron listed as not needed; the pinduoduo hit whitelist
    # would otherwise protect it. Other Pinduoduo entries stay.
    if "扫码取件" in low or low == "m.pinduoduo.net":
        return "扫码取件推荐"
    if sec in ("Rewrite", "MITM") and any(
            k in low for k in ROUND4_REWRITE_DOMAINS):
        return "ROUND4复写长尾"
    if any(w in low for w in HIT_WHITELIST):
        return None
    for app, kws in EXCLUDED_APPS.items():
        if any(k in low for k in kws):
            return app
    if not any(w in low for w in ROUND3_KEEP):
        for app, kws in ROUND3_APPS.items():
            if any(k in low for k in kws):
                return app
    if any(w in low for w in PROTECT):
        return None
    for app, kws in ROUND2_APPS.items():
        if any(k in low for k in kws):
            return app
    return None


# --- Duplicate / shadowing cleanup (generic, conservative) -----------------
# Rule: a DOMAIN / DOMAIN-SUFFIX / DOMAIN-KEYWORD rule is redundant when a
# same-policy rule's match set fully contains it. If the wider rule comes
# later, deletion is only safe when no intervening different-policy rule can
# match the narrow rule's traffic first; unprovable cases keep the rule.
# Rewrite: a later reject-family rewrite is dead when an earlier reject
# rewrite covers it (scheme set superset and pattern equal or a
# token-boundary prefix). Same canonical action or not, the later line
# never runs; dropping it keeps current behaviour (confirmed 2026-12-25).
# http-only guard patterns (negative lookahead) never cover / are never
# covered except verbatim.
# The i-flag difference is ignored with case-folded comparison, matching
# the 2026-12-25 audit's equivalence criteria.

def _parse_domain_rule(line):
    parts = [p.strip() for p in line.split(",")]
    if len(parts) >= 3 and parts[0] in ("DOMAIN", "DOMAIN-SUFFIX",
                                         "DOMAIN-KEYWORD"):
        return parts[0], parts[1].lower(), parts[2].split()[0].upper()
    return None


def _rule_covers(wide, narrow):
    tw, vw, _ = wide
    tn, vn, _ = narrow
    if tw == "DOMAIN":
        return tn == "DOMAIN" and vw == vn
    if tw == "DOMAIN-SUFFIX":
        return tn in ("DOMAIN", "DOMAIN-SUFFIX") and \
            (vn == vw or vn.endswith("." + vw))
    # DOMAIN-KEYWORD covers any domain/suffix/keyword containing it
    return vw in vn


def _domain_overlap(a, b):
    """True if two domain-type match sets can intersect."""
    if a[0] == "DOMAIN" and b[0] == "DOMAIN":
        return a[1] == b[1]
    if a[0] == "DOMAIN":
        return _rule_covers(b, a)
    if b[0] == "DOMAIN":
        return _rule_covers(a, b)
    if a[0] == "DOMAIN-SUFFIX" and b[0] == "DOMAIN-SUFFIX":
        return a[1] == b[1] or a[1].endswith("." + b[1]) or \
            b[1].endswith("." + a[1])
    return True  # a keyword is involved: a host matching both exists


def _intervening_blocks(entries, parsed, narrow_pos, cover_pos, narrow):
    """entries: [(line_index, line)] in file order; positions into it."""
    for pos in range(narrow_pos + 1, cover_pos):
        line = entries[pos][1]
        other = parsed[pos]
        if other is not None:
            if other[2] != narrow[2] and _domain_overlap(other, narrow):
                return True
            continue
        m = re.search(r",\s*(REJECT|DIRECT)\s*$", line)
        if not m or m.group(1) == narrow[2]:
            continue
        # IP rules with no-resolve never match domain requests.
        if line.startswith(("IP-CIDR", "IP-CIDR6")) and "no-resolve" in line:
            continue
        if line.startswith("AND"):
            subs = re.findall(r"\(DOMAIN(?:-SUFFIX)?,\s*([A-Za-z0-9.\-]+)\)",
                              line)
            if subs and any(not _domain_overlap(
                    ("DOMAIN-SUFFIX", s.lower(), m.group(1)), narrow)
                    for s in subs):
                continue  # AND requires all parts; one disjoint part suffices
            if re.search(r'URL-REGEX,\s*"?\^https?:\\/\\/\[?[0-9]', line):
                continue  # IP-literal URL cannot match a domain rule
            return True
        if line.startswith("URL-REGEX") and \
                re.search(r"\^https?:\\/\\/\[?[0-9]", line):
            continue
        return True
    return False


def _redundant_rule_positions(entries):
    parsed = [_parse_domain_rule(line) for _, line in entries]
    coverings = {}
    for pos, narrow in enumerate(parsed):
        if narrow is None:
            continue
        valid = []
        for cpos, wide in enumerate(parsed):
            if cpos == pos or wide is None or wide[2] != narrow[2]:
                continue
            if not _rule_covers(wide, narrow):
                continue
            if wide == narrow and cpos > pos:
                continue  # exact duplicate: keep the first
            if cpos > pos and _intervening_blocks(
                    entries, parsed, pos, cpos, narrow):
                continue
            valid.append(cpos)
        if valid:
            coverings[pos] = valid
    # A rule may only go if at least one covering rule stays.
    changed = True
    while changed:
        changed = False
        for pos in list(coverings):
            if all(c in coverings for c in coverings[pos]):
                del coverings[pos]
                changed = True
    return set(coverings)


def _parse_rewrite(line):
    m = re.match(r"^(?:request|response) if \$\{url\} ~= /(.+)/([a-z]*)"
                 r" then (.+)$", line)
    if m:
        return m.group(1), m.group(2), m.group(3)
    m = re.match(r"^(\S+) (\S+)$", line)
    if m:
        return m.group(1), "", m.group(2)
    return None


def _canon_action(action):
    action = action.strip().lower().replace("_", "-")
    m = re.match(r"reject\((\d+)\)$", action)
    if m:
        action = "reject-" + m.group(1)
    if action == "reject-dict(200)":
        action = "reject-dict"
    return action


def _scheme_rest(pattern):
    pattern = pattern.replace("\\/", "/")
    for prefix, schemes in (("^https?://", {"http", "https"}),
                            ("^https://", {"https"}),
                            ("^http://", {"http"})):
        if pattern.startswith(prefix):
            return schemes, pattern[len(prefix):]
    return None, pattern


def _rewrite_covers(earlier, later):
    (pat_e, flag_e, _), (pat_l, flag_l, _) = earlier, later
    schemes_e, rest_e = _scheme_rest(pat_e)
    schemes_l, rest_l = _scheme_rest(pat_l)
    if schemes_e is None or schemes_l is None:
        return pat_e == pat_l  # e.g. http-only guard: verbatim only
    if not schemes_e >= schemes_l:
        return False
    if "i" in flag_l and "i" not in flag_e:
        rest_e, rest_l = rest_e.lower(), rest_l.lower()
    if rest_e == rest_l:
        return True
    if rest_l.startswith(rest_e) and rest_e and not rest_e.endswith("$"):
        nxt = rest_l[len(rest_e)]
        if nxt in "*+?{|":
            return False
        last = rest_e[-1]
        if last.isalnum() or last in "/._-)]":
            return True
        if len(rest_e) >= 2 and rest_e[-2] == "\\":
            return True
    return False


def _dead_rewrite_positions(entries):
    parsed = [_parse_rewrite(line) for _, line in entries]
    actions = [_canon_action(p[2]) if p else None for p in parsed]
    dead = {}
    for pos, later in enumerate(parsed):
        if later is None or not actions[pos].startswith("reject"):
            continue
        for cpos in range(pos):
            earlier = parsed[cpos]
            if earlier is None or not actions[cpos].startswith("reject"):
                continue
            if _rewrite_covers(earlier, later):
                dead[pos] = cpos
                break
    # If the covering rewrite is itself dead, its coverer must cover this
    # one too; otherwise keep this entry.
    for pos in list(dead):
        cover = dead[pos]
        while cover in dead:
            cover = dead[cover]
        if cover != dead[pos] and not _rewrite_covers(parsed[cover],
                                                       parsed[pos]):
            del dead[pos]
    # pos -> True when the covering action is identical (pure redundancy),
    # False for a different-action conflict resolved by keeping the first.
    return {pos: actions[cover] == actions[pos]
            for pos, cover in dead.items()}


def _literal_host(pattern):
    """Literal host of a rewrite pattern, or None if not provable.

    Handles plain ^https?://host/ and the http-only guard form
    ^(?!(?i:https://host/...))(?:https?://host/...)."""
    pattern = pattern.replace("\\/", "/").replace("\\.", ".")
    m = re.match(r"\^https\?://([A-Za-z0-9.\-]+)(?::\d+)?/", pattern) or \
        re.match(r"\^https://([A-Za-z0-9.\-]+)(?::\d+)?/", pattern) or \
        re.match(r"\^\(\?!\(\?i:https://([A-Za-z0-9.\-]+)/", pattern)
    if not m:
        return None
    host = m.group(1).replace("\\.", ".").lower()
    return host if re.fullmatch(r"[a-z0-9.\-]+", host) else None


def _mitm_covers(hosts, host):
    for h in hosts:
        h = h.lower()
        if h.startswith("-"):
            continue
        if re.fullmatch(re.escape(h).replace(r"\*", ".*"), host):
            return True
    return False


def dedup_sections(kept, removed):
    """Remove redundant/dead lines from kept; returns the filtered list."""
    drop = set()
    sec = None
    entries = {"Rule": [], "Rewrite": [], "Script": []}
    hostname_idx = None
    for idx, line in enumerate(kept):
        m = re.match(r"\[(\w+)\]", line)
        if m:
            sec = m.group(1)
            continue
        if sec == "MITM" and line.strip().startswith("hostname"):
            hostname_idx = idx
            continue
        if sec in entries and line.strip() and \
                not line.strip().startswith("#"):
            entries[sec].append((idx, line))

    for pos in _redundant_rule_positions(entries["Rule"]):
        drop.add(entries["Rule"][pos][0])
        removed[("Rule", "窄规则冗余")] += 1
    for pos, same_action in _dead_rewrite_positions(
            entries["Rewrite"]).items():
        drop.add(entries["Rewrite"][pos][0])
        removed[("Rewrite", "同动作死条目" if same_action
                 else "异动作死条目删后行")] += 1

    # Hosts rejected at the rule layer: rewrites and MITM entries for them
    # can never take effect (e.g. ssp.soulapp.cn). Keep the strong block.
    reject_hosts = set()
    for _, line in entries["Rule"]:
        p = _parse_domain_rule(line)
        if p and p[0] == "DOMAIN" and p[2] == "REJECT":
            reject_hosts.add(p[1])

    hosts = []
    if hostname_idx is not None:
        hosts = [h.strip() for h in
                 kept[hostname_idx].split("=", 1)[1].split(",") if h.strip()]
    kept_hosts = []
    for h in hosts:
        if h.lower() in DROP_HOSTS:
            removed[("MITM", "孤儿主机")] += 1
            continue
        if h.lower() in reject_hosts and \
                h.lower() not in REQUIRED_HOSTS:
            removed[("MITM", "被REJECT规则遮蔽")] += 1
            continue
        kept_hosts.append(h)

    for idx, line in entries["Rewrite"]:
        if idx in drop:
            continue
        parsed = _parse_rewrite(line)
        if not parsed:
            continue
        host = _literal_host(parsed[0])
        if host is None:
            continue
        if host in reject_hosts:
            drop.add(idx)
            removed[("Rewrite", "被REJECT规则遮蔽")] += 1
            continue
        # https-only rewrite on a host outside MITM can never match
        # (e.g. m.ctrip.com tripAds/queryWeChatHotEvent; confirmed removal
        # instead of widening MITM).
        pattern = parsed[0].replace("\\/", "/")
        if pattern.startswith("^https://") and \
                not _mitm_covers(kept_hosts, host):
            drop.add(idx)
            removed[("Rewrite", "https无MITM覆盖")] += 1

    for idx, line in entries["Script"]:
        if any(tag in line for tag in DROP_SCRIPT_TAGS):
            drop.add(idx)
            removed[("Script", "双脚本去重")] += 1

    out = []
    for idx, line in enumerate(kept):
        if idx in drop:
            continue
        if idx == hostname_idx:
            line = "hostname = " + ", ".join(kept_hosts)
        out.append(line)
    return out


# Pinduoduo homepage hub jq (personal variant only, confirmed 2026-12-27):
# 百亿补贴/多多买菜 are homepage cards, not icon_set entries or bottom
# tabs. Two rounds of icon/bottom restore matching did not bring them
# back; disabling the whole hub rewrite did (screenshot 2026-12-27).
# Segment analysis: del(icon_set) removes the icon row, bottom_tabs
# filtering removes 多多视频/元旦领券, all_top_opts=[] clears top
# channels, banner/hot-query deletion is purification -- all kept.
# The cards are removed by the module_order exclusion of ad_module /
# recommend_fresh_info / timeline (repo-added consolidation; original
# Kelee rules had no module_order filter), so the personal variant
# stops excluding those three modules while irregular banners and
# icon_set stay excluded.
PDD_HUB_MARKER = "api\\.pinduoduo\\.com\\/api\\/alexa\\/homepage\\/hub"
PDD_HUB_DISABLED = False
_PDD_REPLACEMENTS = (
    ('\\"irregular_banner_dy\\", \\"irregular_banner\\", '
     '\\"ad_module\\", \\"icon_set\\", \\"recommend_fresh_info\\", '
     '\\"timeline\\"',
     '\\"irregular_banner_dy\\", \\"irregular_banner\\", '
     '\\"icon_set\\"'),
)


def adjust_pdd_homepage(lines):
    """Keep 百亿补贴/多多买菜 cards in the PDD homepage jq rule.

    While PDD_HUB_DISABLED is on, the whole hub rewrite is dropped from
    the personal variant instead (verification step, 2026-12-27).
    """
    out = []
    for line in lines:
        if PDD_HUB_MARKER in line and "response.json.jq(" in line:
            if PDD_HUB_DISABLED:
                # Still fail closed if upstream jq changed shape, so the
                # precise restore path cannot silently rot while disabled.
                for old, _new in _PDD_REPLACEMENTS:
                    if old not in line:
                        raise ValueError(
                            "Pinduoduo homepage jq changed upstream; "
                            "refusing unreviewed personal adjustment, "
                            "missing: " + old)
                continue
            for old, new in _PDD_REPLACEMENTS:
                if old not in line:
                    raise ValueError(
                        "Pinduoduo homepage jq changed upstream; refusing "
                        "unreviewed personal adjustment, missing: " + old)
                line = line.replace(old, new, 1)
        out.append(line)
    return out



def adjust_1688_shared(lines):
    """Narrow the shared 1688 script line to Taobao's upp branch.

    The integrated 1688 script trigger also matches
    mtop.taobao.upp.service.gateway (policies/globalControlPolicies
    cleanup Taobao relies on) and relationrecommend (already covered
    by the Taobao full-site script). Round 3 cuts 1688, so keep only
    the upp branch, drop the ali1688_* argument clause (those
    arguments are cut) and retag. Lines without the upp branch are
    left untouched (fail closed)."""
    out = []
    for line in lines:
        if "scripts/1688/1688.js" in line and "taobao\\.upp" in line \
                and "script-path=" in line:
            suffix = line.split("script-path=", 1)[1]
            suffix = re.sub(r", argument=\{[^}]*\}", "", suffix)
            suffix = suffix.replace("tag=1688净化", "tag=淘宝UPP网关净化")
            line = ("http-response ^https?:\\/\\/acs\\.m\\.taobao"
                    "\\.com(?:\\.[A-Za-z0-9.-]+)?\\/gw\\/mtop"
                    "\\.taobao\\.upp\\.service\\.gateway\\/2"
                    "\\.0\\/ script-path=" + suffix)
        out.append(line)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="allAdRewrite.plugin")
    ap.add_argument("--out", default="allAdRewrite-personal.plugin")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()

    lines = open(args.inp, encoding="utf-8").read().splitlines()
    removed = Counter()
    kept, sec = [], None
    mitm_hosts = []
    for line in lines:
        m = re.match(r"\[(\w+)\]", line)
        if m:
            sec = m.group(1)
            kept.append(line)
            continue
        if sec == "MITM" and line.strip().startswith("hostname"):
            mitm_hosts = [h.strip() for h in line.split("=", 1)[1].split(",")]
            kept.append(line)  # placeholder, rewritten below
            continue
        if sec in ("Rule", "Rewrite", "Script", "Argument") and line.strip() \
                and not line.strip().startswith("#"):
            app = app_of(line, sec)
            if app:
                removed[(sec, app)] += 1
                continue
        kept.append(line)

    # MITM: drop excluded-app hosts and the pstatp.com wildcard.
    new_hosts = []
    for h in mitm_hosts:
        # Round 4 cuts Sohu rewrites; narrow its wildcard MITM host to
        # the validator-required exact host instead of dropping cover.
        if h.lower() == "*.sohu.com":
            new_hosts.append("api.k.sohu.com")
            continue
        if h.lower() in REQUIRED_HOSTS:
            new_hosts.append(h)
            continue
        if h.lower().lstrip("-").endswith("pstatp.com"):
            removed[("MITM", "pstatp通配")] += 1
            continue
        app = app_of(h, "MITM")
        if app:
            removed[("MITM", app)] += 1
            continue
        new_hosts.append(h)
    kept = ["hostname = " + ", ".join(new_hosts)
            if l.strip().startswith("hostname") else l for l in kept]

    # Inject personal-only extra rules at the top of [Rule] (skipping any
    # the aggregate already carries, so upstream additions never duplicate).
    extra = [r for r in EXTRA_RULES if r not in kept]
    if extra:
        out = []
        for line in kept:
            out.append(line)
            if line.strip() == "[Rule]":
                out.extend(extra)
        kept = out

    # Duplicate / shadowing cleanup: redundant narrow rules and dead
    # same-action rewrites (see dedup_sections). Runs before the orphan
    # Argument check so arguments only referenced by dead lines are freed.
    kept = dedup_sections(kept, removed)

    # Personal-only Pinduoduo entrance restore (百亿补贴/多多买菜).
    kept = adjust_pdd_homepage(kept)
    kept = adjust_1688_shared(kept)

    # Orphan Argument check: drop arguments no longer referenced anywhere.
    body = "\n".join(kept)
    final = []
    sec = None
    for line in kept:
        m = re.match(r"\[(\w+)\]", line)
        if m:
            sec = m.group(1)
        if sec == "Argument" and "=" in line and not line.startswith("#"):
            name = line.split("=")[0].strip()
            refs = len(re.findall(r"\$\{" + re.escape(name) + r"\}", body)) + \
                len(re.findall(r"(?:argument|enable)=\{[^}]*\b" + re.escape(name) + r"\b", body))
            if refs == 0:
                removed[("Argument", "孤儿参数")] += 1
                continue
        final.append(line)

    # Safety net: Loon rejects script lines referencing undefined arguments
    # ("异常脚本配置无法解析"). Restore any argument definition still
    # referenced by a retained line but removed above.
    src_args, s = {}, None
    for line in lines:
        m = re.match(r"\[(\w+)\]", line)
        if m:
            s = m.group(1)
            continue
        if s == "Argument" and "=" in line and not line.startswith("#"):
            src_args[line.split("=")[0].strip()] = line
    defined, s = set(), None
    for line in final:
        m = re.match(r"\[(\w+)\]", line)
        if m:
            s = m.group(1)
            continue
        if s == "Argument" and "=" in line and not line.startswith("#"):
            defined.add(line.split("=")[0].strip())
    body = "\n".join(final)
    referenced = set(re.findall(r"\$\{([A-Za-z_]\w*)\}", body))
    for grp in re.findall(r"(?:argument|enable)=\{([^}]*)\}", body):
        referenced.update(re.findall(r"[A-Za-z_]\w*", grp))
    missing = sorted(r for r in referenced
                     if r in src_args and r not in defined)
    if missing:
        out, s, inserted = [], None, False
        for line in final:
            m = re.match(r"\[(\w+)\]", line)
            if m:
                if s == "Argument" and not inserted:
                    out.extend(src_args[r] for r in missing)
                    inserted = True
                s = m.group(1)
            out.append(line)
        if not inserted:
            out.extend(src_args[r] for r in missing)
        final = out
        for r in missing:
            removed[("Argument", f"恢复被引用参数:{r}")] -= 1

    # Fail closed: after the safety net, any still-undefined argument
    # reference would make Loon reject those script lines at load time.
    # Refuse to write the artifact instead of shipping a broken plugin.
    # "url" is a Loon built-in; "_enable" is a parsing artifact of
    # enable={...} groups, not a real argument name.
    defined_final, s = set(), None
    for line in final:
        m = re.match(r"\[(\w+)\]", line)
        if m:
            s = m.group(1)
            continue
        if s == "Argument" and "=" in line and not line.startswith("#"):
            defined_final.add(line.split("=")[0].strip())
    body = "\n".join(final)
    referenced_final = set(re.findall(r"\$\{([A-Za-z_]\w*)\}", body))
    for grp in re.findall(r"(?:argument|enable)=\{([^}]*)\}", body):
        referenced_final.update(re.findall(r"[A-Za-z_]\w*", grp))
    undefined = sorted(referenced_final - defined_final - {"url", "_enable"})
    if undefined:
        print("error: undefined argument references remain: "
              + ", ".join(undefined), file=sys.stderr)
        return 1

    # Header rename so Loon shows it as the personal variant.
    final = [l.replace("R-Store base × 独立 App 去广告净化合集",
                       "个人版去广告净化合集（Cameron）", 1)
             if l.startswith("#!name=") else l for l in final]

    open(args.out, "w", encoding="utf-8").write("\n".join(final) + "\n")

    def counts(ls):
        c, s = Counter(), None
        for l in ls:
            m = re.match(r"\[(\w+)\]", l)
            if m:
                s = m.group(1)
                continue
            if s and l.strip() and not l.strip().startswith("#"):
                c[s] += 1
        return c

    before, after = counts(lines), counts(final)
    # dedup_sections may have trimmed the hostname list further; recount.
    after["MITM"] = sum(
        len([h for h in l.split("=", 1)[1].split(",") if h.strip()])
        for l in final if l.strip().startswith("hostname"))
    before["MITM"] = len(mitm_hosts)
    report = {"before": dict(before), "after": dict(after),
              "removed": {f"{k[0]}:{k[1]}": v for k, v in sorted(removed.items())}}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    if args.report:
        open(args.report, "w", encoding="utf-8").write(
            json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
