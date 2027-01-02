import json
import shutil
import subprocess
import unittest
from pathlib import Path

from integrate_meituan import integrate, MANAGED_MARKER

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "sources" / "meituan-waimai" / "MeituanWaimai.plugin").read_text(encoding="utf-8")
SCRIPT_URL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/meituan/MeituanWaimai.js"
UPSTREAM_COMMIT = "dae3fe683d17b4a48f96ac5df0a06784f5458d18"
LEGACY_WMAPI = (
    r"request if ${url} ~= /^https?:\/\/wmapi\.meituan\.com\/api\/v7\/"
    r"(loadInfo|openscreen|startpicture)\?/i then reject_dict(200)"
)
BIZAD = (
    r"request if ${url} ~= /^https?:\/\/img\.meituan\.net\/bizad\/"
    r"bizad_brandCpt_\d+\.jpg/i then reject(404)"
)


class MeituanIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.base = """#!name=base
#!sources=R-Store-base
[Argument]
keep_switch = switch,true,false,tag=keep

[Rule]
DOMAIN,impdsp.meituan.com,REJECT
DOMAIN,shark-wm.sankuai.com,REJECT
DOMAIN,httpdns.meituan.com,REJECT-NO-DROP
DOMAIN,shark-dp.meituan.com,REJECT-NO-DROP
IP-CIDR,103.63.160.60/32,REJECT-NO-DROP,no-resolve
URL-REGEX,^http:[/][/]103.37.155.60(?::[0-9]+)?(?:/|$),REJECT-NO-DROP
DOMAIN,keep.example.com,REJECT

[Rewrite]
""" + BIZAD + "\n" + LEGACY_WMAPI + """
^https?:\\/\\/keep\\.example\\.com\\/ad reject-200

[Script]
http-response ^https?:\\/\\/img\\.meituan\\.net\\/(?:dpmobile|goodsawardpic)\\/ script-path=https://example.invalid/dianping.js,tag=DIANPING,requires-body=true
http-response ^https?:\\/\\/example.com script-path=https://example.com/test.js,tag=KEEP

[MITM]
hostname = example.com, img.meituan.net, wmapi.meituan.com
"""

    def test_integrates_and_removes_legacy_wmapi_rewrite(self):
        output = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertIn("xingjiu29-MeituanWaimai", output)
        # Legacy wmapi reject_dict gone; bizad image defence kept.
        self.assertNotIn(LEGACY_WMAPI, output)
        self.assertIn(BIZAD, output)
        # Kept entries untouched.
        self.assertIn("DOMAIN,impdsp.meituan.com,REJECT", output)
        self.assertIn("tag=DIANPING", output)
        self.assertIn("DOMAIN,keep.example.com,REJECT", output)
        # shark-wm.sankuai.com deduped to one copy.
        self.assertEqual(output.count("DOMAIN,shark-wm.sankuai.com,REJECT"), 1)
        # Arguments prefixed in definitions and script argument list.
        self.assertIn("mt_hide_tab_shenquan = switch", output)
        self.assertIn("argument={mt_hide_tab_shenquan,mt_hide_mine_assets,", output)
        self.assertNotIn("{hide_tab_shenquan}", output)
        self.assertEqual(output.count(SCRIPT_URL), 6)
        self.assertEqual(output.count(MANAGED_MARKER), 4)
        # MITM hosts added, existing kept.
        for host in ("scapi.waimai.meituan.com", "sqt.meituan.com",
                     "img.meituan.net"):
            self.assertIn(host, output)
        # HTTPDNS domain REJECTs kept (2027-01-02): alternate
        # endpoints, few rejects per cold start. The 31 server
        # IP-CIDR/IP-CIDR6 REJECTs are dropped: device records showed
        # ~86 REJECTs/min on the two busiest IPs, REJECTs at 47% of
        # connections; IP-form blocking drives continuous retries.
        self.assertIn("DOMAIN,httpdns.meituan.com,REJECT", output)
        self.assertIn("DOMAIN,httpdnsvip.meituan.com,REJECT", output)
        self.assertIn(
            "DOMAIN,dnspod.meituan.httpdns.qcloud.com,REJECT", output)
        self.assertNotIn("IP-CIDR,103.63.160.60/32,REJECT,no-resolve", output)
        self.assertNotIn("202.90.108.60", output)
        self.assertNotIn("103.37.155.60", output)
        self.assertNotIn("2405:1480:3000:303b::303b", output)
        # Rewrites shadowed by the domain REJECTs and httpdns MITM
        # hosts are dropped; provider rewrites stay.
        self.assertNotIn(r"(?:httpdns|httpdnsvip|httpdnsmultiapi", output)
        self.assertNotIn(r"103\.37\.155\.60\/fetch", output)
        self.assertIn(r"httpdns\.baidubce\.com", output)
        self.assertNotIn("httpdns.meituan.com, httpdnsvip", output)
        self.assertIn("AND,((DOMAIN-SUFFIX,meituan.com),(PROTOCOL,QUIC)),REJECT", output)
        self.assertIn("DOMAIN,mads.meituan.com,REJECT", output)
        # Jacob Meituan REJECT-NO-DROP copies of the same matches are
        # dropped; Jacob-only matches stay.
        self.assertNotIn("DOMAIN,httpdns.meituan.com,REJECT-NO-DROP", output)
        self.assertNotIn(
            "IP-CIDR,103.63.160.60/32,REJECT-NO-DROP,no-resolve", output)
        self.assertIn("DOMAIN,shark-dp.meituan.com,REJECT-NO-DROP", output)

    def test_integration_is_idempotent(self):
        once = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        twice = integrate(once, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertEqual(once, twice)

    def test_legacy_wmapi_readded_by_filter_is_stripped_again(self):
        once = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        readded = once.replace("[Script]", LEGACY_WMAPI + "\n\n[Script]", 1)
        twice = integrate(readded, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertNotIn(LEGACY_WMAPI, twice)

    def test_forked_script_uses_prefixed_arguments(self):
        script = (ROOT / "scripts" / "meituan" / "MeituanWaimai.js").read_text(encoding="utf-8")
        for name in ("mt_hide_tab_shenquan", "mt_hide_mine_assets",
                     "mt_hide_mine_wallet", "mt_hide_mine_recommend",
                     "mt_hide_mine_favorite", "mt_hide_mine_functions",
                     "mt_hide_mine_services"):
            self.assertIn('"%s"' % name, script)
        self.assertNotIn('"hide_tab_shenquan"', script)

    @unittest.skipUnless(shutil.which("node"), "node required")
    def test_home_feed_keeps_all_modules_splash_still_cleared(self):
        # 2026-12-31 device: home feed truncated to 3-6 cards, normal
        # only on first open after a Loon restart (cached/unpurified
        # data), truncated again on the next cold start. The fork no
        # longer deletes modules for ad_attr, platinum templates, or
        # ad_type/ad_mark fields (normal shop cards carry all of
        # these). Cameron then decided only splash blocking matters
        # and home ads are acceptable, so home-feed module filtering
        # is disabled entirely: every module is kept, splash
        # purification is unchanged.
        harness = """
const fs = require('fs');
function run(url, body) {
  let out = null;
  global.$request = {url};
  global.$response = {body: JSON.stringify(body)};
  global.$loon = {};
  global.$argument = {};
  global.$script = {startTime: Date.now()};
  global.$done = (r) => { out = r; };
  eval(fs.readFileSync(process.argv[1], 'utf8'));
  return out && out.body ? JSON.parse(out.body) : body;
}
const mods = [
  {module_id: 'wm_home_poi_list',
   template_id: 'wm_home_list_platinum_rocks_mach',
   string_data: JSON.stringify({ad_attr: 'promo', poi: 'shop1'})},
  {module_id: 'product_card',
   template_id: 'waimai_kingkong_platinum_native',
   json_data: {ad_attr: 'x'}},
  {module_id: 'marketing_banner_module'},
  {module_id: 'creative_ad_card_1'},
  {module_id: 'offsite_window'},
  {module_id: 'shop_card_ad_type',
   string_data: JSON.stringify({ad_type: 2, ad_mark: true, poi: 'shop3'})},
  {module_id: 'shop_card_admark', json_data: {adType: 1, adMark: true}},
  {module_id: 'normal_shop', string_data: JSON.stringify({poi: 'shop2'})},
];
const feed = run('https://wmapi.meituan.com/api/v6/home/feeds/mainlist',
                 {data: {module_list: mods}});
const board = run('https://wmapi.meituan.com/api/v6/home/feeds/rcmdboard',
                  {data: {module_list: mods}});
const splash = run('https://wmapi.meituan.com/api/v7/openscreen',
                   {data: {start_picture: 'ad', ad: [1]}});
console.log(JSON.stringify({
  kept: feed.data.module_list.map((m) => m.module_id),
  board: board.data.module_list.map((m) => m.module_id),
  splash: splash.data,
}));
"""
        script = ROOT / "scripts" / "meituan" / "MeituanWaimai.js"
        proc = subprocess.run(
            ["node", "-e", harness, str(script)],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(
            result["kept"],
            ["wm_home_poi_list", "product_card", "marketing_banner_module",
             "creative_ad_card_1", "offsite_window", "shop_card_ad_type",
             "shop_card_admark", "normal_shop"])
        self.assertEqual(result["board"], result["kept"])
        self.assertEqual(result["splash"], {"start_picture": "", "ad": []})


if __name__ == "__main__":
    unittest.main()
