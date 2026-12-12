import unittest

from meituan_splash_filter import keep_only_meituan_splash_rules


class MeituanSplashOnlyTests(unittest.TestCase):
    def test_removes_non_splash_rules_and_app_scripts_but_keeps_dianping(self):
        plugin = """[Rule]
DOMAIN,shark-mt.meituan.com,REJECT
DOMAIN,example.com,REJECT
[Rewrite]
request if ${url} ~= /^https?:\\/\\/wmapi\\.meituan\\.com\\/api\\/v1\\/(?:loadInfo|openscreen|startpicture)/ then reject(404)
^https?:\\/\\/peisongapi\\.meituan\\.com\\/client\\/getInitiateImage reject-200
^https?:\\/\\/mall\\.meituan\\.com\\/api\\/c\\/homepage\\/splash reject-dict
request if ${url} ~= /^https?:\\/\\/apimobile\\.meituan\\.com\\/group\\/v1\\/recommend/ then reject(404)
[Script]
http-response ^https?:\\/\\/p\\d\\.meituan\\.net\\/linglong\\/ script-path=https://example.test/meituan.js,tag=MEITUAN-IMAGE
response if ${url} ~= /^https?:\\/\\/apimobile\\.meituan\\.com\\/aggroup\\/indexTab/ then script("https://example.test/ZenmoFeiShi_MT.js") with tag="MT", requires_body=true
http-response ^https?:\\/\\/img\\.meituan\\.net\\/dpmobile\\/ script-path=https://example.test/dianping.js,tag=DIANPING
[MITM]
hostname = api.meituan.com, img.meituan.net, ddplus.meituan.net, example.com
"""
        result = keep_only_meituan_splash_rules(plugin)
        self.assertNotIn("shark-mt.meituan.com", result)
        self.assertNotIn("loadInfo", result)
        self.assertIn("wmapi.meituan.com", result.replace("\\\\", ""))
        self.assertIn("peisongapi.meituan.com", result.replace("\\\\", ""))
        self.assertIn("mall.meituan.com", result.replace("\\\\", ""))
        self.assertNotIn("apimobile.meituan.com", result.replace("\\\\", ""))
        self.assertNotIn("MEITUAN-IMAGE", result)
        self.assertNotIn("ZenmoFeiShi_MT.js", result)
        self.assertIn("tag=DIANPING", result)
        self.assertNotIn("api.meituan.com", result.replace("\\\\", ""))
        self.assertIn("img.meituan.net", result)
        self.assertIn("ddplus.meituan.net", result)
        self.assertIn("example.com", result)

    def test_is_idempotent(self):
        plugin = """[Rule]
DOMAIN,shark-mt.meituan.com,REJECT
[Rewrite]
^https?:\\/\\/peisongapi\\.meituan\\.com\\/client\\/getInitiateImage reject-200
[Script]
[MITM]
hostname = api.meituan.com, example.com
"""
        once = keep_only_meituan_splash_rules(plugin)
        self.assertEqual(keep_only_meituan_splash_rules(once), once)


if __name__ == "__main__":
    unittest.main()
