#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Cameron's personal plugin variant from the aggregate plugin.

Subtraction only: removes entries attributable to apps Cameron confirmed he
does not use, plus the pstatp.com MITM wildcard (see mitm_policy.py).
Entries with real device hits are whitelisted and never removed.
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
PROTECT = ['amdc',
 'sginput',
 'sogou',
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
 'xiaomi']

# Real-hit whitelist (2026-12-25 device sample): never remove matching lines.
HIT_WHITELIST = ["amdc", "sginput", "sogou", "amap", "mp.weixin", "pinduoduo",
                 "byteimg", "swiftgram", "snssdk"]


REQUIRED_HOSTS = {"mcs-mimp-web.sf-express.com", "ucmp-static.sf-express.com",
                  "suyun-guest.daojia.com", "image.suning.cn", "s1.api.tv.itc.cn",
                  "api.k.sohu.com", "waimai-guide.ele.me"}


def app_of(line):
    low = line.lower().replace("\\", "")
    if any(w in low for w in HIT_WHITELIST):
        return None
    for app, kws in EXCLUDED_APPS.items():
        if any(k in low for k in kws):
            return app
    if any(w in low for w in PROTECT):
        return None
    for app, kws in ROUND2_APPS.items():
        if any(k in low for k in kws):
            return app
    return None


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
            app = app_of(line)
            if app:
                removed[(sec, app)] += 1
                continue
        kept.append(line)

    # MITM: drop excluded-app hosts and the pstatp.com wildcard.
    new_hosts = []
    for h in mitm_hosts:
        if h.lower() in REQUIRED_HOSTS:
            new_hosts.append(h)
            continue
        if h.lower().lstrip("-").endswith("pstatp.com"):
            removed[("MITM", "pstatp通配")] += 1
            continue
        app = app_of(h)
        if app:
            removed[("MITM", app)] += 1
            continue
        new_hosts.append(h)
    kept = ["hostname = " + ", ".join(new_hosts)
            if l.strip().startswith("hostname") else l for l in kept]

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
    after["MITM"] = len(new_hosts)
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
