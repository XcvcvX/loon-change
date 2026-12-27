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
        # Soul：保规则强拦截，删复写 + MITM
        self.assertIn("DOMAIN,ssp.soulapp.cn,REJECT", personal)
        self.assertNotIn("ssp\\.soulapp\\.cn\\/api\\/q", personal)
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
        self.assertIn("show.maoyan.com", hostname)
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
        self.assertNotIn("DOMAIN,music.y.qq.com,REJECT", personal)

    def test_pdd_homepage_keeps_baiyi_and_maicai_only(self):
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
        # 百亿补贴图标保留（标题含百亿或 link 含 billion/subsidy/bybt）、
        # 其余图标仍删；多多买菜底部标签放行（标题含买菜或 link 含
        # grocery/maicai/duoduo，不再精确匹配标题）
        self.assertIn('test(\\"百亿|billion|subsidy|bybt\\"; \\"i\\")',
                      personal)
        self.assertNotIn("del(.result.dy_module.irregular_banner_dy, "
                         ".result.icon_set,", personal)
        self.assertEqual(personal.count('contains(\\"买菜\\")'), 2)
        self.assertEqual(
            personal.count('test(\\"grocery|maicai|duoduo\\"; \\"i\\")'), 2)
        # 顶部频道清空、横幅/热词删除保留；module_order 不再排除 icon_set
        self.assertIn(".result.all_top_opts? |= (if type == "
                      '\\"array\\" then []', personal)
        self.assertIn("del(.result.dy_module.irregular_banner_dy, "
                      ".result.search_bar_hot_query)", personal)
        self.assertNotIn('\\"ad_module\\", \\"icon_set\\"', personal)

    @unittest.skipUnless(shutil.which("jq"), "jq not available")
    def test_pdd_homepage_jq_widened_matching_on_sample(self):
        # 用真实产物中的 hub jq 跑样例：图标无字面标题、靠 link 关键词；
        # 底部标签标题为「买菜」或靠 link 关键词，均应放行
        aggregate = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        proc, out = build(aggregate)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        hub = [l for l in out.read_text(encoding="utf-8").splitlines()
               if "alexa" in l and "homepage" in l
               and "response.json.jq(" in l][0]
        expr = hub.split('response.json.jq("', 1)[1].rsplit('")', 1)[0]
        expr = expr.replace('\\"', '"')
        sample = {"result": {
            "dy_module": {"irregular_banner_dy": {"x": 1}},
            "search_bar_hot_query": ["热词"],
            "icon_set": [
                {"title": "", "link": "https://x/billion_subsidy?id=1"},
                {"title": "百亿补贴", "link": "https://x/a"},
                {"title": "限时秒杀", "link": "https://x/seckill"},
            ],
            "bottom_tabs": [
                {"title": "首页", "link": "index.html"},
                {"title": "买菜", "link": "grocery.html"},
                {"title": "", "link": "duoduo_maicai.html"},
                {"title": "聊天", "link": "chat_list.html"},
                {"title": "个人中心", "link": "personal.html"},
                {"title": "视频", "link": "video.html"},
            ],
            "buffer_bottom_tabs": [
                {"title": "首页", "link": "index.html"},
                {"title": "多多买菜", "link": "mc.html"},
                {"title": "直播", "link": "live.html"},
            ],
            "all_top_opts": [{"title": "推荐"}],
            "module_order": [{"module_name": "icon_set"},
                             {"module_name": "ad_module"}],
        }}
        run = subprocess.run(["jq", "-c", expr], input=json.dumps(sample),
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)["result"]
        self.assertEqual(len(result["icon_set"]), 2)
        self.assertEqual(
            [t["title"] for t in result["bottom_tabs"]],
            ["首页", "买菜", "", "聊天", "个人中心"])
        self.assertEqual(
            [t["title"] for t in result["buffer_bottom_tabs"]],
            ["首页", "多多买菜"])
        self.assertEqual(result["all_top_opts"], [])
        self.assertNotIn("search_bar_hot_query", result)
        self.assertEqual(
            [m["module_name"] for m in result["module_order"]],
            ["icon_set"])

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
