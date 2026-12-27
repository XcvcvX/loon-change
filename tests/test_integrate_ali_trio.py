import json
import unittest
from pathlib import Path

from integrate_ali_trio import integrate, APPS

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = {
    "taobao": ("sources/taobao/Taobao.plugin",
               "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/taobao/TaobaoXingjiu.js",
               "sources/taobao/upstream.json"),
    "1688": ("sources/1688/1688.plugin",
             "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/1688/1688.js",
             "sources/1688/upstream.json"),
    "cainiao": ("sources/cainiao/Cainiao.plugin",
                "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/cainiao/Cainiao.js",
                "sources/cainiao/upstream.json"),
}


def load_sources():
    sources = {}
    for app, (plugin_path, script_url, meta_path) in LAYOUT.items():
        meta = json.loads((ROOT / meta_path).read_text(encoding="utf-8"))
        sources[app] = ((ROOT / plugin_path).read_text(encoding="utf-8"),
                        script_url, meta["upstream_commit"])
    return sources


class AliTrioIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.base = """#!name=base
#!sources=R-Store-base+xingjiu29-BaiduMap
[Argument]
home_hide_feed = switch,true,false,tag=点评-移除首页信息流

[Rule]
DOMAIN,hudong.alicdn.com,REJECT
DOMAIN,atoken.m.taobao.com,REJECT
DOMAIN,amdc.alipay.com,REJECT
DOMAIN-SUFFIX,mobads.baidu.com,REJECT
DOMAIN,keep.example.com,REJECT

[Rewrite]
^https?:\\/\\/cn-acs\\.m\\.cainiao\\.com\\/gw\\/mtop\\.cainiao\\.adkeyword\\.get reject-dict
^https?:\\/\\/cn-acs\\.m\\.cainiao\\.com\\/gw\\/mtop\\.cainiao\\.cncommunity\\.my\\.station\\.query reject-dict
^https?:\\/\\/keep\\.example\\.com\\/ad reject-200

[Script]
http-response ^https?:\\/\\/guide-acs\\.m\\.taobao\\.com\\/gw\\/mtop\\.taobao\\.wireless\\.home\\.splash\\.awesome\\.get script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/taobao/taobao.js,tag=TAOBAO,requires-body=true
http-response ^https?:\\/\\/cn-acs\\.m\\.cainiao\\.com\\/gw\\/mtop\\.cainiao\\.nbpresentation\\.protocol\\.homepage\\.get script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/cainiao.js,tag=CAINIAO,requires-body=true
http-response ^https?:\\/\\/example.com script-path=https://example.com/test.js,tag=KEEP

[MITM]
hostname = example.com, acs.m.taobao.com
"""
        self.output = integrate(self.base, load_sources())

    def test_sources_and_prefixed_arguments(self):
        for name in ("xingjiu29-Taobao", "xingjiu29-1688", "xingjiu29-Cainiao"):
            self.assertIn(name, self.output)
        # tab_hide_jujia collision resolved by prefixes.
        self.assertIn("tb_tab_hide_jujia = switch", self.output)
        self.assertIn("ali1688_tab_hide_jujia = switch", self.output)
        self.assertNotIn("\ntab_hide_jujia =", self.output)
        self.assertIn("argument={tb_hide_home_icon_bar,", self.output)
        self.assertIn("argument={ali1688_home_hide_zgc,", self.output)

    def test_script_urls_forked(self):
        self.assertEqual(self.output.count("scripts/taobao/TaobaoXingjiu.js"), 5)
        self.assertEqual(self.output.count("scripts/1688/1688.js"), 1)
        self.assertEqual(self.output.count("scripts/cainiao/Cainiao.js"), 5)
        self.assertNotIn("xingjiu29/Taobao/refs", self.output)
        self.assertNotIn("xingjiu29/1688/refs", self.output)
        self.assertNotIn("xingjiu29/Cainiao/refs", self.output)

    def test_dedup_and_conflicts(self):
        # Existing REJECTs win over upstream DIRECT for the same host.
        self.assertIn("DOMAIN,hudong.alicdn.com,REJECT", self.output)
        self.assertNotIn("DOMAIN,hudong.alicdn.com,DIRECT", self.output)
        self.assertNotIn("DOMAIN,atoken.m.taobao.com,DIRECT", self.output)
        # amdc.alipay.com not duplicated in REJECT-NO-DROP flavour.
        self.assertEqual(self.output.count("DOMAIN,amdc.alipay.com,"), 1)
        # Telemetry policy drops.
        self.assertNotIn("adashx.m.taobao.com", self.output)
        # 1688 IP-CIDR superset kept once; Taobao subset dropped.
        self.assertEqual(self.output.count("47.246.0.0/16"), 2)
        self.assertEqual(self.output.count("59.82.0.0/16"), 2)
        # Wide DIRECT suffixes present, after existing REJECTs.
        self.assertLess(self.output.index("DOMAIN,hudong.alicdn.com,REJECT"),
                        self.output.index("DOMAIN-SUFFIX,alicdn.com,DIRECT"))
        self.assertIn("DOMAIN-SUFFIX,cainiao.com,DIRECT", self.output)
        # Alipay gateway MITM/QUIC entries carried (mini-program support).
        self.assertIn("mobilegw.alipay.com", self.output)
        self.assertIn("*.gds.alibabadns.com", self.output)

    def test_legacy_replaced_selectively(self):
        # Superseded zirawell Cainiao reject-dict removed, mock kept.
        self.assertNotIn("adkeyword\\.get reject-dict", self.output)
        self.assertIn("mock-response-body", self.output)
        # Non-superseded legacy entries stay.
        self.assertIn("cncommunity", self.output)
        self.assertIn("tag=CAINIAO", self.output)
        # Legacy Taobao splash script removed.
        self.assertNotIn("tag=TAOBAO", self.output)
        self.assertIn("tag=KEEP", self.output)

    def test_idempotent(self):
        again = integrate(self.output, load_sources())
        self.assertEqual(again, self.output)

    def test_forked_scripts_use_prefixed_arguments(self):
        taobao_js = (ROOT / "scripts/taobao/TaobaoXingjiu.js").read_text(encoding="utf-8")
        ali_js = (ROOT / "scripts/1688/1688.js").read_text(encoding="utf-8")
        self.assertIn("tb_tab_hide_jujia", taobao_js)
        self.assertIn("ali1688_tab_hide_jujia", ali_js)
        self.assertNotIn('"tab_hide_jujia"', taobao_js)
        self.assertNotIn('"tab_hide_jujia"', ali_js)


if __name__ == "__main__":
    unittest.main()
