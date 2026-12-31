import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "tools" / "build_personal_plugin.py"


def build(source_text):
    tmp = tempfile.mkdtemp()
    src = Path(tmp) / "in.plugin"
    out = Path(tmp) / "out.plugin"
    src.write_text(source_text, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(BUILDER), "--in", str(src), "--out", str(out)],
        capture_output=True, text=True)
    return proc, out


class BuildPersonalPluginTests(unittest.TestCase):
    def test_checked_in_aggregate_builds_clean_personal(self):
        aggregate = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        proc, out = build(aggregate)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        self.assertIn("个人版去广告净化合集（Cameron）", personal)
        # 京东 JDPure 参数曾被 Keep 裸词误裁，必须保留
        for name in ("top_keep_tejia", "top_keep_new", "keep_wallet"):
            self.assertIn(name, personal)
        # 已排除 App 与 pstatp 通配不得残留
        self.assertNotIn("gotokeep", personal.lower())
        self.assertNotIn("pstatp.com", personal.lower())

    def test_dedup_removes_covered_narrow_rule_and_dead_rewrite(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rule]\n"
            "DOMAIN,win.gdt.qq.com,REJECT\n"
            "DOMAIN-SUFFIX,gdt.qq.com,REJECT\n"
            "DOMAIN,keep.example.com,REJECT\n"
            "DOMAIN-SUFFIX,example.com,DIRECT\n"
            "[Rewrite]\n"
            "^https?:\\/\\/oss\\.amap\\.com\\/ws\\/banner\\/lists\\/\\? reject-dict\n"
            "request if ${url} ~= /^https:\\/\\/oss\\.amap\\.com\\/ws\\/banner\\/lists\\/\\?/i "
            "then reject_dict(200)\n"
            "^https?:\\/\\/mime\\.baidu\\.com\\/v\\d\\/start_screen_ads/list reject-404\n"
            "^https?:\\/\\/mime\\.baidu\\.com\\/v\\d\\/start_screen_ads/list reject-dict\n"
            "[MITM]\n"
            "hostname = example.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        # 窄规则被同策略宽规则覆盖 -> 删；异策略覆盖 -> 保留
        self.assertNotIn("win.gdt.qq.com", personal)
        self.assertIn("DOMAIN-SUFFIX,gdt.qq.com,REJECT", personal)
        self.assertIn("DOMAIN,keep.example.com,REJECT", personal)
        # 同动作死条目 -> 删；异动作冲突 -> 删后行保前行现状（已确认）
        self.assertEqual(personal.count("oss\\.amap\\.com"), 1)
        self.assertIn("start_screen_ads/list reject-404", personal)
        self.assertNotIn("start_screen_ads/list reject-dict", personal)

    def test_dedup_keeps_narrow_rule_when_intervening_direct_overlaps(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rule]\n"
            "DOMAIN,ads.example.com,REJECT\n"
            "DOMAIN-SUFFIX,example.com,DIRECT\n"
            "DOMAIN-KEYWORD,ads,REJECT\n"
            "[MITM]\n"
            "hostname = example.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        # 删窄规则会让流量先命中中间的 DIRECT，行为会变 -> 保留
        self.assertIn("DOMAIN,ads.example.com,REJECT", personal)

    def test_confirmed_decision_cleanups(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rule]\n"
            "DOMAIN,ssp.soulapp.cn,REJECT\n"
            "[Rewrite]\n"
            "^(?!(?i:https:\\/\\/ssp\\.soulapp\\.cn\\/api))"
            "(?:https?:\\/\\/ssp\\.soulapp\\.cn\\/api\\/q) reject-dict\n"
            "request if ${url} ~= /^https:\\/\\/m\\.ctrip\\.com\\/restapi"
            "\\/soa2\\/13916\\/tripAds/i then reject_dict(200)\n"
            "request if ${url} ~= /^https:\\/\\/ma-adx\\.ctrip\\.com\\/_ma"
            "\\.gif/i then reject_dict(200)\n"
            "[Script]\n"
            "response if ${url} ~= /^https:\\/\\/[\\w-]+\\.googlevideo"
            "\\.com\\/videoplayback$/i then script(\"https://example.com"
            "/response.min.js\", {}) with requires_body=true, "
            "tag=\"YouTube 完整媒体开发采样\"\n"
            "http-response ^https:\\/\\/[\\w-]+\\.googlevideo\\.com"
            "\\/videoplayback$ script-path=https://example.com"
            "/response.min.js,requires-body=false,tag=YouTube 媒体响应日志\n"
            "[MITM]\n"
            "hostname = ssp.soulapp.cn, ma-adx.ctrip.com, "
            "raw.githubusercontent.com, show.maoyan.com, "
            "mcs-mimp-web.sf-express.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        # Soul：2026-12-29 第三轮反向排除，规则/复写/MITM 全裁
        self.assertNotIn("ssp.soulapp.cn", personal)
        # 携程 https 复写无 MITM -> 删；有 MITM 的保留
        self.assertNotIn("tripAds", personal)
        self.assertIn("ma-adx", personal)
        # YouTube 双脚本：删带 body 的完整采样，保留无 body 日志版
        self.assertNotIn("完整媒体开发采样", personal)
        self.assertIn("媒体响应日志", personal)
        # MITM 孤儿删，存疑保留
        hostname = [l for l in personal.splitlines()
                    if l.startswith("hostname")][0]
        self.assertNotIn("ssp.soulapp.cn", hostname)
        self.assertNotIn("raw.githubusercontent.com", hostname)
        self.assertNotIn("sf-express", hostname)
        # 猫眼同属第三轮排除，存疑孤儿主机一并裁
        self.assertNotIn("show.maoyan.com", hostname)
        self.assertIn("ma-adx.ctrip.com", hostname)

    def test_bodian_bd_api_and_tencent_ad_hosts_survive_kuwo_qq_cuts(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rule]\n"
            "DOMAIN,tmead.y.qq.com,REJECT\n"
            "DOMAIN,tmeadcomm.y.qq.com,REJECT\n"
            "DOMAIN,music.y.qq.com,REJECT\n"
            "[Rewrite]\n"
            "^https?:\\/\\/bd-api\\.kuwo\\.cn\\/api\\/.*popup reject-dict\n"
            "^https?:\\/\\/bd-api\\.kuwo\\.cn\\/api\\/(\\w+\\/)?advert "
            "reject-dict\n"
            "^https?:\\/\\/wapi\\.kuwo\\.cn\\/api\\/advert reject-dict\n"
            "[MITM]\n"
            "hostname = bd-api.kuwo.cn, wapi.kuwo.cn, vip1.kuwo.cn\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        # 波点共用 bd-api 条目与 MITM 保留，酷我本体条目仍裁
        self.assertIn("bd-api\\.kuwo\\.cn\\/api\\/.*popup", personal)
        self.assertIn("bd-api\\.kuwo\\.cn\\/api\\/(\\w+\\/)?advert", personal)
        self.assertNotIn("wapi", personal)
        hostname = [l for l in personal.splitlines()
                    if l.startswith("hostname")][0]
        self.assertIn("bd-api.kuwo.cn", hostname)
        self.assertNotIn("vip1.kuwo.cn", hostname)
        # 腾讯广告域名保留/注入，QQ音乐本体仍裁
        self.assertIn("DOMAIN,tmead.y.qq.com,REJECT", personal)
        self.assertIn("DOMAIN,tmeadcomm.y.qq.com,REJECT", personal)
        self.assertEqual(
            personal.count("DOMAIN,ad.tencentmusic.com,REJECT"), 1)
        # 美团遥测子域注入 REJECT（精确域名，不碰业务域）
        for host in ("metrics-picture.d.meituan.net",
                     "maplocatesdksnapshot.d.meituan.net",
                     "route-stats.d.meituan.net",
                     "al-log.d.meituan.net"):
            self.assertEqual(
                personal.count(f"DOMAIN,{host},REJECT"), 1)
        self.assertNotIn("DOMAIN,music.y.qq.com,REJECT", personal)

    def test_pdd_homepage_keeps_cards_blocks_icon_row_and_tabs(self):
        hub = (
            'response if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com'
            '\\/api\\/alexa\\/homepage\\/hub\\?/i then response.json.jq('
            '"if (.result | type) == \\"object\\" then '
            'del(.result.dy_module.irregular_banner_dy, .result.icon_set, '
            '.result.search_bar_hot_query) | '
            '.result.bottom_tabs? |= (if type == \\"array\\" then '
            'map(select(. != null and (.title | IN(\\"首页\\", \\"聊天\\", '
            '\\"个人中心\\")) and ((.link // \\"\\") | tostring | '
            'IN(\\"index.html\\", \\"chat_list.html\\", '
            '\\"personal.html\\")))) else . end) | '
            '.result.buffer_bottom_tabs? |= (if type == \\"array\\" then '
            'map(select(. != null and ((.link // \\"\\") | tostring | '
            'IN(\\"index.html\\", \\"chat_list.html\\", '
            '\\"personal.html\\")))) else . end) | '
            '.result.all_top_opts? |= (if type == \\"array\\" then [] '
            'else . end) | '
            '.result.module_order? |= (if type == \\"array\\" then '
            'map(select(. != null and . != false and . != 0 and '
            '. != \\"\\" and ((.module_name // \\"\\") | '
            'IN(\\"irregular_banner_dy\\", \\"irregular_banner\\", '
            '\\"ad_module\\", \\"icon_set\\", \\"recommend_fresh_info\\", '
            '\\"timeline\\") | not))) else . end) else . end")'
        )
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rewrite]\n" + hub + "\n"
            "[MITM]\n"
            "hostname = api.pinduoduo.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        # hub 净化恢复：图标行/底部/顶部/横幅过滤保留，
        # module_order 不再排除卡片模块（百亿补贴/多多买菜卡片）
        self.assertIn("alexa\\/homepage\\/hub", personal)
        self.assertIn("del(.result.dy_module.irregular_banner_dy, "
                      ".result.icon_set", personal)
        self.assertIn('IN(\\"irregular_banner_dy\\", '
                      '\\"irregular_banner\\", \\"icon_set\\")', personal)
        self.assertNotIn("recommend_fresh_info", personal)
        self.assertNotIn("ad_module", personal)
        self.assertNotIn("timeline", personal)
        # 样例 JSON 实测 jq 语义
        import json
        import shutil
        import subprocess
        if shutil.which("jq"):
            hub_line = [l for l in personal.splitlines()
                        if "alexa" in l and "homepage" in l][0]
            expr = hub_line.split('response.json.jq("', 1)[1].rsplit('")', 1)[0]
            expr = expr.replace(chr(92) + '"', '"')
            sample = {"result": {
                "dy_module": {"irregular_banner_dy": {}, "keep": True},
                "icon_set": [{"title": "限时秒杀"}],
                "search_bar_hot_query": ["热词"],
                "bottom_tabs": [
                    {"title": "首页", "link": "index.html"},
                    {"title": "多多视频", "link": "video.html"},
                    {"title": "元旦", "link": "yuandan.html"},
                    {"title": "聊天", "link": "chat_list.html"},
                    {"title": "个人中心", "link": "personal.html"},
                ],
                "buffer_bottom_tabs": [
                    {"link": "index.html"}, {"link": "video.html"},
                    {"link": "personal.html"},
                ],
                "all_top_opts": [{"title": "推荐"}],
                "module_order": [
                    {"module_name": "icon_set"},
                    {"module_name": "irregular_banner"},
                    {"module_name": "ad_module"},
                    {"module_name": "recommend_fresh_info"},
                    {"module_name": "timeline"},
                    {"module_name": "goods"},
                ],
            }}
            result = subprocess.run(
                ["jq", expr], input=json.dumps(sample, ensure_ascii=False),
                capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)["result"]
            self.assertNotIn("icon_set", data)
            self.assertNotIn("search_bar_hot_query", data)
            self.assertEqual([x["title"] for x in data["bottom_tabs"]],
                             ["首页", "聊天", "个人中心"])
            self.assertEqual(data["all_top_opts"], [])
            self.assertEqual(
                [x["module_name"] for x in data["module_order"]],
                ["ad_module", "recommend_fresh_info", "timeline", "goods"])

    def test_pdd_hub_rewrite_present_in_real_build(self):
        aggregate = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        self.assertIn("alexa", aggregate)
        proc, out = build(aggregate)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        hub_lines = [l for l in personal.splitlines()
                     if "alexa" in l and "homepage" in l
                     and "response.json.jq(" in l]
        self.assertEqual(len(hub_lines), 1)
        self.assertNotIn("recommend_fresh_info", hub_lines[0])

    def test_round3_reverse_exclusion_keeps_shared_hosts(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Argument]\n"
            "ali1688_home_hide_zgc = switch, true, tag=1688开关\n"
            "tb_tab_hide_jujia = switch, true, tag=淘宝居家\n"
            "home_hide_feed = switch, true, tag=点评-移除首页信息流\n"
            "bdmap_home_hide_feed = switch, true, tag=地图信息流\n"
            "[Rule]\n"
            "DOMAIN,dns.weixin.qq.com,REJECT\n"
            "DOMAIN,dj.1688.com,REJECT\n"
            "[Rewrite]\n"
            "^https?:\\/\\/mp\\.weixin\\.qq\\.com\\/mp\\/ad_ "
            "reject-dict\n"
            "^https?:\\/\\/mapi\\.dianping\\.com\\/mapi\\/ad "
            "reject-dict\n"
            "^https?:\\/\\/manga\\.bilibili\\.com\\/twirp\\/ad "
            "reject-dict\n"
            "^https?:\\/\\/api\\.bilibili\\.com\\/x\\/ad "
            "reject-dict\n"
            "^https?:\\/\\/7n\\.bczcdn\\.com\\/launchad\\/ "
            "reject-200\n"
            "[Script]\n"
            "http-response ^https?:\\/\\/app\\.bilibili\\.com\\/x\\/"
            "v\\d\\/splash\\/list\\? script-path=https://example.com/"
            "bilibili-json.js,tag=BAICIZHAN-11,requires-body=true\n"
            "http-response ^https?:\\/\\/acs\\.m\\.taobao\\.com"
            "(?:\\.[A-Za-z0-9.-]+)?\\/gw\\/mtop\\.(?:taobao\\.upp"
            "\\.service\\.gateway\\/2\\.0|alibaba\\.cbu\\.app"
            "\\.homepage\\.protocol|relationrecommend\\.wireless"
            "recommend\\.recommend\\/(?:1|2)\\.0)\\/ "
            "script-path=https://raw.githubusercontent.com/XcvcvX/"
            "loon-change/main/scripts/1688/1688.js, requires-body=true, "
            "argument={ali1688_home_hide_zgc}, tag=1688净化\n"
            "http-response ^https?:\\/\\/is.snssdk.com/api/ad/union/sdk "
            "script-path=https://example.com/adsense.js,tag=BYTEDANCE-2\n"
            "http-response ^https?:\\/\\/acs\\.m\\.taobao\\.com"
            "\\/gw\\/mtop\\.taobao\\.home script-path=https://"
            "example.com/tb.js, argument={tb_tab_hide_jujia,"
            "bdmap_home_hide_feed}, tag=淘宝首页精简\n"
            "http-response ^https?:\\/\\/api\\.iqiyi\\.com\\/ad "
            "script-path=https://example.com/iqiyi.js,tag=IQIYI\n"
            "http-response ^https?:\\/\\/sec\\.sginput\\.qq\\.com"
            "\\/q script-path=https://example.com/sougou.js,tag=SOGOU\n"
            "response if ${url} ~= /^https:\\/\\/m\\.pinduoduo\\.net"
            "\\/mdkd\\/package\\?from_app_scan/i then "
            "script(\"https://example.com/pdd.js\") with "
            "tag=\"移除扫码取件页面商品推荐及弹窗\", requires_body=true\n"
            "[MITM]\n"
            "hostname = mp.weixin.qq.com, mapi.dianping.com, "
            "manga.bilibili.com, api.bilibili.com, acs.m.taobao.com, "
            "m.pinduoduo.net, sec.sginput.qq.com, ios.sogou.com, "
            "7n.bczcdn.com, app.bilibili.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        # 第三轮目标全裁：1688 参数/规则、点评、漫画、爱奇艺、扫码取件
        self.assertNotIn("ali1688_", personal)
        self.assertNotIn("dj.1688.com", personal)
        self.assertNotIn("dianping", personal)
        self.assertNotIn("manga.bilibili", personal)
        self.assertNotIn("iqiyi", personal)
        self.assertNotIn("扫码取件", personal)
        self.assertNotIn("m.pinduoduo.net", personal)
        self.assertNotIn("sginput", personal)
        self.assertNotIn("sogou", personal)
        self.assertNotIn("bczcdn", personal)
        # tag=BAICIZHAN* 实为B站净化脚本，删百词斩不得误伤
        self.assertIn("tag=BAICIZHAN-11", personal)
        self.assertIn("app.bilibili.com", personal)
        # 共用保留：淘宝参数/upp 分支、微信公众号、B站本体、地图参数；
        # BYTEDANCE-2 曾保留，2026-12-31 查明错配零命中后删除
        self.assertIn("tb_tab_hide_jujia", personal)
        self.assertIn("bdmap_home_hide_feed", personal)
        self.assertIn("mp\\.weixin", personal)
        self.assertIn("dns.weixin.qq.com", personal)
        self.assertNotIn("BYTEDANCE-2", personal)
        self.assertIn("api\\.bilibili", personal)
        upp = [l for l in personal.splitlines() if "1688/1688.js" in l]
        self.assertEqual(len(upp), 1)
        self.assertIn("taobao\\.upp\\.service\\.gateway", upp[0])
        self.assertNotIn("alibaba", upp[0])
        self.assertNotIn("relationrecommend", upp[0])
        self.assertIn("tag=淘宝UPP网关净化", upp[0])


    def test_round4_rewrite_long_tail_keeps_installed_and_shared(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rule]\n"
            "DOMAIN,iisp.mbs.boc.cn,REJECT\n"
            "[Rewrite]\n"
            "^https?:\\/\\/api\\.xueqiu\\.com\\/ad reject-dict\n"
            "^https?:\\/\\/lamb\\.lakala\\.com\\/adv reject-dict\n"
            "^https?:\\/\\/api\\.51credit\\.com\\/popup reject-dict\n"
            "^https?:\\/\\/mbs\\.boc\\.cn\\/images\\/theme reject-200\n"
            "^https?:\\/\\/api\\.k\\.sohu\\.com\\/adsense reject-200\n"
            "^https?:\\/\\/gaia\\.ch\\.com\\/popup reject-dict\n"
            "^https?:\\/\\/cn-app\\.narwaltech\\.com\\/splash reject-dict\n"
            "^https?:\\/\\/bd-api\\.kuwo\\.cn\\/popup reject-dict\n"
            "^https?:\\/\\/apiproxy\\.zuche\\.com\\/ad reject-dict\n"
            "^https?:\\/\\/zone\\.guiderank-app\\.com\\/ad reject-dict\n"
            "^https?:\\/\\/thor\\.weidian\\.com\\/ares reject_dict(200)\n"
            "request if ${url} ~= /^https?:\\/\\/.*\\.xima.*\\.com\\/ting/ then reject(404)\n"
            "^https?:\\/\\/mrobot\\.(?:pcauto|pconline)\\.com\\.cn\\/v\\d\\/ad reject-200\n"
            "[MITM]\n"
            "hostname = api.xueqiu.com, mbs.boc.cn, bd-api.kuwo.cn, "
            "apiproxy.zuche.com, zone.guiderank-app.com, thor.weidian.com, "
            "*.xima*.*.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        for gone in ("xueqiu", "lakala", "51credit", "mbs\\.boc",
                     "sohu\\.com\\/adsense", "gaia\\.ch", "guiderank",
                     "weidian", "xima", "pcauto"):
            self.assertNotIn(gone, personal)
        # Rule 区不在 ROUND4 范围；波点共用主机、B 类未点名组保留；
        # 第3档 guiderank/微店/喜马拉雅/pcauto 已删；narwaltech 在删除名单
        self.assertIn("DOMAIN,iisp.mbs.boc.cn,REJECT", personal)
        self.assertIn("bd-api", personal)
        self.assertIn("zuche", personal)
        self.assertNotIn("narwaltech", personal)


    def test_bytedance_dead_script_and_rewrites_cut_rejects_kept(self):
        # 2026-12-31: BYTEDANCE-2 是错配的腾讯新闻脚本、零命中，7 条字节
        # 素材复写无命中证据，连带 MITM 主机删除；穿山甲/-ad-sign
        # REJECT 有真命中必须保留。
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Rule]\n"
            "DOMAIN-KEYWORD,pangolin,REJECT\n"
            "DOMAIN-KEYWORD,-ad-sign.byteimg.com,REJECT\n"
            "DOMAIN-SUFFIX,bds.snssdk.com,REJECT\n"
            "[Rewrite]\n"
            "request if ${url} ~= /^https?:\\/\\/.+\\.pstatp\\.com\\/(obj|img)\\/ad/ then reject(404)\n"
            "request if ${url} ~= /^https?:\\/\\/.+\\.snssdk.com\\/api\\/ad\\/.+/ then reject(404)\n"
            "request if ${url} ~= /^https?:\\/\\/.+\\.byteimg\\.com\\/ad-app-package/ then reject(404)\n"
            "request if ${url} ~= /^https?:\\/\\/.+\\.byteimg\\.com\\/web\\.business\\.image/ then reject(404)\n"
            "^https?:\\/\\/api\\d?\\.musical\\.ly\\/api\\/ad\\/ reject-img\n"
            "[Script]\n"
            "http-response ^https?:\\/\\/is.snssdk.com/api/ad/union/sdk "
            "script-path=https://example.com/adsense.js,tag=BYTEDANCE-2,requires-body=true\n"
            "[MITM]\n"
            "hostname = is.snssdk.com, api*.musical.ly, bd-api.kuwo.cn\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        for gone in ("BYTEDANCE-2", "pstatp", "musical", "is.snssdk.com",
                     "ad-app-package", "web\\.business\\.image"):
            self.assertNotIn(gone, personal)
        for kept in ("DOMAIN-KEYWORD,pangolin,REJECT",
                     "DOMAIN-KEYWORD,-ad-sign.byteimg.com,REJECT",
                     "DOMAIN-SUFFIX,bds.snssdk.com,REJECT",
                     "bd-api.kuwo.cn"):
            self.assertIn(kept, personal)


    def test_youtube_three_set_dedupe_keeps_dev_and_guide(self):
        # 2026-12-31: YouTube 三套去重。R-Store tag=YOUTUBE 是 Maasea
        # response 旧构建，与 devchristian 信息流/播放净化重叠且零命中；
        # Maasea youtube.request.init 只注入默认关闭的 captionLang，
        # devchristian 字幕条目已覆盖。保留 devchristian 全套与
        # Maasea youtube.response（guide 上传/选段按钮隐藏独有）。
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Argument]\n"
            "captionLang=input,off,tag=字幕翻译语言\n"
            "blockUpload=switch,true,false,tag=屏蔽上传按钮\n"
            "[Script]\n"
            "http-response ^https?:\\/\\/youtubei\\.googleapis\\.com\\/"
            "(youtubei\\/v[2-9]\\/(browse|player)) script-path="
            "https://example.com/youtube.js,tag=YOUTUBE,requires-body=true\n"
            "http-request ^https?:\\/[\\w-]+\\.googlevideo\\.com\\/"
            "initplayback.+&ack.* script-path=https://example.com/"
            "youtube.request.js,tag=youtube.request.init,"
            "argument={captionLang}\n"
            "http-response ^https?:\\/\\/youtubei\\.googleapis\\.com\\/"
            "(youtubei\\/v1\\/(guide|account\\/get_setting)) script-path="
            "https://example.com/youtube.response.js,tag=youtube.response,"
            "argument={captionLang,blockUpload}\n"
            "http-response ^https:\\/\\/youtubei\\.googleapis\\.com\\/"
            "youtubei\\/v1\\/(browse|next|search) script-path="
            "https://example.com/response.min.js,"
            "tag=YouTube 信息流广告与首页 Shorts 处理\n"
            "http-request ^https:\\/\\/(?:www\\.)?youtube\\.com\\/api\\/"
            "timedtext script-path=https://example.com/request.min.js,"
            "tag=YouTube 字幕目标语言\n"
            "[MITM]\n"
            "hostname = youtubei.googleapis.com, rr*.googlevideo.com\n"
        )
        proc, out = build(source)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        for gone in ("tag=YOUTUBE,", "youtube.request.init"):
            self.assertNotIn(gone, personal)
        for kept in ("tag=youtube.response",
                     "YouTube 信息流广告与首页 Shorts 处理",
                     "YouTube 字幕目标语言",
                     "captionLang", "blockUpload",
                     "youtubei.googleapis.com"):
            self.assertIn(kept, personal)


    def test_undefined_argument_reference_fails_closed(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Argument]\n"
            "known = switch, true, tag=已知\n"
            "[Script]\n"
            "http-response ^https://example.com/ script-path=https://example.com/a.js, "
            "argument={missing_arg}\n"
            "[MITM]\n"
            "hostname = example.com\n"
        )
        proc, out = build(source)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing_arg", proc.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
