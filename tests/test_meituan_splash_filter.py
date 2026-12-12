import unittest

from meituan_splash_filter import keep_only_meituan_splash_rules


class MeituanSplashOnlyTests(unittest.TestCase):
    def test_keeps_splash_rewrites_without_meituan_script_and_keeps_dianping(self):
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
        self.assertNotIn("MEITUAN-STARTUP", result)
        self.assertNotIn("startup.js", result)
        self.assertNotIn("mop.meituan.com", result.split("[MITM]",1)[1])
        self.assertIn("tag=DIANPING", result)
        mitm = result.split("[MITM]", 1)[1].lower()
        self.assertNotIn("meituan.", mitm)
        mitm = result.split("[MITM]",1)[1]
        for host in ("wmapi.meituan.com", "peisongapi.meituan.com", "mall.meituan.com"):
            self.assertNotIn(host, mitm)
        self.assertIn("example.com", result)


    def test_local_override_removes_all_meituan_hosts_including_shared_cdns(self):
        from apply_local_overrides import narrow_meituan_mitm_hosts

        lines = [
            "[MITM]",
            "hostname = api.example.com, wmapi.meituan.com, img.meituan.net, ddplus.meituan.net, *.dianping.com",
        ]
        result, removed = narrow_meituan_mitm_hosts(lines)
        hostname_line = result[1].lower()
        self.assertNotIn("meituan.", hostname_line)
        self.assertIn("api.example.com", hostname_line)
        self.assertIn("catdot.dianping.com", hostname_line)
        self.assertEqual(removed, 3)

    def test_filter_is_idempotent_and_does_not_inject_script(self):
        plugin = """[Rule]
DOMAIN,shark-mt.meituan.com,REJECT
[Rewrite]
^https?:\\/\\/peisongapi\\.meituan\\.com\\/client\\/getInitiateImage reject-200
[Script]
[MITM]
hostname = api.meituan.com, mop.meituan.com, example.com
"""
        once = keep_only_meituan_splash_rules(plugin)
        self.assertNotIn("MEITUAN-SPLASH", once)
        self.assertNotIn("scripts/meituan/splash.js", once)
        self.assertNotIn("mop.meituan.com", once)
        mitm = once.split("[MITM]",1)[1]
        self.assertNotIn("peisongapi.meituan.com", mitm)
        self.assertEqual(keep_only_meituan_splash_rules(once), once)


if __name__ == "__main__":
    unittest.main()
