import unittest
from pathlib import Path

from integrate_baidumap import integrate, MANAGED_MARKER

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "sources" / "baidumap" / "BaiduMap.plugin").read_text(encoding="utf-8")
SCRIPT_URL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/baidumap/BaiduMap.js"
UPSTREAM_COMMIT = "a127ffee2471352339469977f86c268211685718"


class BaiduMapIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.base = """#!name=base
#!sources=R-Store-base+zirawell-BaiduMap
[Argument]
home_hide_feed = switch,true,false,tag=点评-移除首页信息流

[Rule]
DOMAIN,afd.baidu.com,REJECT
DOMAIN,lc.map.baidu.com,REJECT
IP-CIDR,186.76.76.200/32,REJECT,no-resolve
DOMAIN,afdconf.baidu.com,REJECT
DOMAIN-SUFFIX,mobads.baidu.com,REJECT
DOMAIN,keep.example.com,REJECT

[Rewrite]
^https?:\\/\\/newclient\\.map\\.baidu\\.com\\/feed\\/govui\\/rich_content reject-dict
^https?:\\/\\/api\\.map\\.baidu\\.com\\/\\?qt=verify reject-dict
^https?:\\/\\/keep\\.example\\.com\\/ad reject-200

[Script]
http-response ^https?:\\/\\/newclient\\.map\\.baidu\\.com\\/client\\/phpui2\\/\\?qt=ads script-path=https://example.invalid/legacy.js, tag=legacy
http-response ^https?:\\/\\/example.com script-path=https://example.com/test.js,tag=KEEP

[MITM]
hostname = example.com, newclient.map.baidu.com, dss0.bdstatic.com
"""

    def test_replaces_legacy_and_imports_prefixed_arguments(self):
        output = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertIn("xingjiu29-BaiduMap", output)
        self.assertNotIn("zirawell-BaiduMap", output)
        self.assertIn("DOMAIN,afd.baidu.com,REJECT", output)
        self.assertNotIn("lc.map.baidu.com", output)
        self.assertIn("186.76.76.200", output)
        self.assertNotIn("rich_content reject-dict", output)
        self.assertNotIn("example.invalid/legacy.js", output)
        self.assertNotIn("dss0.bdstatic.com", output)
        # Existing exact / suffix-covered rules are not duplicated.
        self.assertEqual(output.count("afdconf.baidu.com"), 1)
        self.assertEqual(output.count("mobads.baidu.com"), 1)
        self.assertNotIn("mobads-logs.baidu.com", output)
        # Arguments are prefixed; the Dianping collision stays separate.
        self.assertIn("home_hide_feed = switch,true,false,tag=点评-移除首页信息流", output)
        self.assertIn("bdmap_home_hide_feed = switch", output)
        self.assertIn("bdmap_tab_hide_surrounding = switch, true", output)
        self.assertIn("argument={bdmap_tab_hide_ai,bdmap_tab_hide_taxi,bdmap_tab_hide_surrounding,", output)
        self.assertEqual(output.count(SCRIPT_URL), 6)
        self.assertIn("yongche.baidu.com", output)
        self.assertIn("DOMAIN,keep.example.com,REJECT", output)
        self.assertEqual(output.count(MANAGED_MARKER), 4)

    def test_integration_is_idempotent(self):
        once = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        twice = integrate(once, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertEqual(once, twice)

    def test_entries_appended_after_managed_block_survive_reintegration(self):
        once = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        appended = once.replace(
            "[MITM]", "http-response ^https?:\\/\\/appended\\.example\\.com script-path=https://example.com/a.js,tag=APPENDED\n\n[MITM]")
        twice = integrate(appended, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertIn("tag=APPENDED", twice)
        self.assertEqual(twice.count(SCRIPT_URL), 6)

    def test_forked_script_hides_surrounding_tab(self):
        script = (ROOT / "scripts" / "baidumap" / "BaiduMap.js").read_text(encoding="utf-8")
        self.assertIn("bdmap_tab_hide_surrounding:!0", script)
        self.assertIn('mainpage_tab_two', script)
        self.assertIn("bdmap_tab_hide_ai", script)
        self.assertNotIn("tab_hide_ai:!0", script.replace("bdmap_tab_hide_ai:!0", ""))


if __name__ == "__main__":
    unittest.main()
