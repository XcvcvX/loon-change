import unittest

from meituan_splash_filter import MEITUAN_SPLASH_SCRIPT_TRIGGER, keep_only_meituan_splash_rules


class MeituanSplashOnlyTests(unittest.TestCase):
    def test_keeps_only_splash_rewrites_and_one_splash_script_but_keeps_dianping(self):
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
http-response ^https?:\\/\\/mop\\.meituan\\.com\\/api\\/entryModule\\/startupPicture script-path=https://example.test/startup.js,tag=MEITUAN-STARTUP,requires-body=true
http-response ^https?:\\/\\/img\\.meituan\\.net\\/dpmobile\\/ script-path=https://example.test/dianping.js,tag=DIANPING
[MITM]
hostname = api.meituan.com, mop.meituan.com, img.meituan.net, ddplus.meituan.net, example.com
"""
        result = keep_only_meituan_splash_rules(plugin)
        self.assertNotIn("shark-mt.meituan.com", result)
        self.assertNotIn("loadInfo", result)
        self.assertIn("wmapi", result)
        self.assertIn("openscreen|startpicture", result)
        self.assertIn("peisongapi", result)
        self.assertIn("getInitiateImage", result)
        self.assertIn("mall", result)
        self.assertIn("homepage", result)
        self.assertIn("splash", result)
        self.assertNotIn("apimobile", result)
        self.assertNotIn("MEITUAN-IMAGE", result)
        self.assertNotIn("ZenmoFeiShi_MT.js", result)
        self.assertIn("tag=MEITUAN-SPLASH", result)
        self.assertIn("scripts/meituan/splash.js", result)
        self.assertEqual(result.count("tag=MEITUAN-SPLASH"), 1)
        self.assertIn("tag=DIANPING", result)
        self.assertIn("img.meituan.net", result)
        self.assertIn("ddplus.meituan.net", result)
        self.assertIn("mop.meituan.com", result)
        self.assertIn("example.com", result)

    def test_inserts_splash_script_when_missing_and_is_idempotent(self):
        plugin = """[Rule]
DOMAIN,shark-mt.meituan.com,REJECT
[Rewrite]
^https?:\\/\\/peisongapi\\.meituan\\.com\\/client\\/getInitiateImage reject-200
[Script]
[MITM]
hostname = api.meituan.com, example.com
"""
        once = keep_only_meituan_splash_rules(plugin)
        self.assertIn(MEITUAN_SPLASH_SCRIPT_TRIGGER, once)
        self.assertIn("mop.meituan.com", once)
        self.assertEqual(keep_only_meituan_splash_rules(once), once)


if __name__ == "__main__":
    unittest.main()
