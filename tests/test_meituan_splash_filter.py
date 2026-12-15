import unittest

from meituan_splash_filter import (
    MEITUAN_HTTPDNS_BLOCK_RULES,
    MEITUAN_WAIMAI_MITM_HOSTS,
    MEITUAN_WAIMAI_REWRITE_RULES,
    keep_only_meituan_splash_rules,
)


class MeituanWaimaiPathFilterTests(unittest.TestCase):
    def test_keeps_only_source_backed_waimai_paths_and_dianping_handler(self):
        plugin = """[Rule]
DOMAIN,impdsp.meituan.com,REJECT
DOMAIN,shark-mt.meituan.com,REJECT
DOMAIN,example.com,REJECT
[Rewrite]
request if ${url} ~= /^https?:\\/\\/wmapi\\.meituan\\.com\\/api\\/v1\\/(?:loadInfo|openscreen|startpicture)/ then reject(404)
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
        self.assertIn("DOMAIN,impdsp.meituan.com,REJECT", result)
        self.assertNotIn("shark-mt.meituan.com", result)
        self.assertNotIn("apimobile.meituan.com", result)
        self.assertNotIn("mall.meituan.com", result)
        self.assertNotIn("MEITUAN-IMAGE", result)
        self.assertNotIn("ZenmoFeiShi_MT.js", result)
        self.assertNotIn("MEITUAN-STARTUP", result)
        self.assertIn("tag=DIANPING", result)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        meituan_rewrites = [line for line in rewrite.splitlines() if "meituan." in line.lower().replace(chr(92), "")]
        self.assertEqual(sum(1 for line in meituan_rewrites if line.strip() in MEITUAN_WAIMAI_REWRITE_RULES), len(MEITUAN_WAIMAI_REWRITE_RULES))
        for rule in MEITUAN_WAIMAI_REWRITE_RULES:
            self.assertIn(rule, meituan_rewrites)
        rewrite_rules_only = "\n".join(line for line in rewrite.splitlines() if not line.strip().startswith("#"))
        self.assertNotIn("goodsawardpic", rewrite_rules_only.lower())
        self.assertNotIn("getinitiateimage", rewrite.lower())
        self.assertNotIn("/api/v1/", rewrite.lower())
        self.assertNotIn("dpmobile", rewrite_rules_only.lower())
        mitm = next(line for line in result.split("[MITM]", 1)[1].splitlines() if line.strip().lower().startswith("hostname =")).lower()
        for host in MEITUAN_WAIMAI_MITM_HOSTS:
            self.assertIn(host, mitm)
        mitm_hosts = {host.strip() for host in mitm.split("=", 1)[1].split(",")}
        for host in ("api.meituan.com", "mop.meituan.com", "ddplus.meituan.net"):
            self.assertNotIn(host, mitm_hosts)
        self.assertIn("example.com", mitm)

    def test_preserves_only_exact_cross_app_meituan_ad_rule(self):
        plugin = """[Rule]
DOMAIN,impdsp.meituan.com,REJECT
DOMAIN,api.meituan.com,REJECT
DOMAIN,shark-mt.meituan.com,REJECT
[Rewrite]
[Script]
[MITM]
hostname = img.meituan.net
"""
        result = keep_only_meituan_splash_rules(plugin)
        self.assertEqual(result.splitlines().count("DOMAIN,impdsp.meituan.com,REJECT"), 1)
        self.assertNotIn("DOMAIN,api.meituan.com,REJECT", result)
        self.assertNotIn("DOMAIN,shark-mt.meituan.com,REJECT", result)
        self.assertEqual(keep_only_meituan_splash_rules(result), result)

    def test_filter_is_idempotent_and_deduplicates_rules_and_hosts(self):
        plugin = """[Rule]
DOMAIN,shark-mt.meituan.com,REJECT
[Rewrite]
""" + "\n".join(MEITUAN_WAIMAI_REWRITE_RULES) + "\n" + MEITUAN_WAIMAI_REWRITE_RULES[0] + """
[Script]
[MITM]
hostname = img.meituan.net, s3plus.meituan.net, flowplus.meituan.net, mop.meituan.com
"""
        once = keep_only_meituan_splash_rules(plugin)
        self.assertEqual(sum(1 for line in once.splitlines() if "meituan." in line.lower().replace(chr(92), "") and line.strip().startswith("request if")), len(MEITUAN_WAIMAI_REWRITE_RULES))
        self.assertEqual(keep_only_meituan_splash_rules(once), once)

    def test_no_broad_domain_reject_or_legacy_httpdns_ip_is_injected(self):
        plugin = "[Rule]\nDOMAIN,example.com,REJECT\n[Rewrite]\n[Script]\n[MITM]\nhostname = example.com\n"
        result = keep_only_meituan_splash_rules(plugin)
        self.assertNotIn("REJECT-IMG-NO-DROP", result)
        self.assertNotIn("IP-CIDR,202.90.108.13/32", result)
        self.assertNotIn("IP-CIDR,202.90.110.46/32", result)
        self.assertNotIn("DOMAIN-SUFFIX,s3plus.meituan.net,REJECT", result)
        self.assertNotIn("DOMAIN-SUFFIX,flowplus.meituan.net,REJECT", result)


    def test_removes_all_legacy_httpdns_blocks_from_generated_plugin(self):
        plugin = """[Rule]
IP-CIDR,103.37.155.60/32,REJECT,no-resolve
URL-REGEX, "^http:\/\/103\.37\.155\.60\/fetch", REJECT
DOMAIN,example.com,REJECT
[Rewrite]
request if ${url} ~= /^https?:\/\/103\.37\.155\.60\/fetch/ then reject(404)
request if ${url} ~= /^http:\/\/103\.37\.155\.60\/fetch/i then reject(200)
[Script]
[MITM]
hostname = example.com
"""
        result = keep_only_meituan_splash_rules(plugin)
        result_lines = result.splitlines()
        self.assertFalse(any("103.37.155.60" in line.replace("\\\\", "") for line in result_lines))
        for rule in MEITUAN_HTTPDNS_BLOCK_RULES:
            self.assertNotIn(rule, result_lines)
        self.assertIn("DOMAIN,example.com,REJECT", result_lines)
        self.assertEqual(keep_only_meituan_splash_rules(result), result)

    def test_only_device_verified_waimai_rules_are_retained(self):
        self.assertEqual(len(MEITUAN_WAIMAI_REWRITE_RULES), 2)
        brandcpt_rule = next(rule for rule in MEITUAN_WAIMAI_REWRITE_RULES if "bizad_brandCpt_" in rule)
        wmapi_rule = next(rule for rule in MEITUAN_WAIMAI_REWRITE_RULES if "wmapi" in rule)
        self.assertIn("then reject(404)", brandcpt_rule)
        self.assertIn(r"\\/api\\/v7\\/", wmapi_rule)
        self.assertIn("then reject_dict(200)", wmapi_rule)
        self.assertNotIn("reject_img(200)", "\n".join(MEITUAN_WAIMAI_REWRITE_RULES))
        for obsolete in ("linglong", "adunion", "blk_conf_73", "waimai-alita"):
            self.assertNotIn(obsolete, "\n".join(MEITUAN_WAIMAI_REWRITE_RULES))

    def test_keeps_user_verified_wmapi_v7_startup_material_request_rule(self):
        import re

        expected = r'request if ${url} ~= /^https?:\/\/wmapi\.meituan\.com\/api\/v7\/(loadInfo|openscreen|startpicture)\?/i then reject_dict(200)'
        self.assertIn(expected, MEITUAN_WAIMAI_REWRITE_RULES)
        plugin = "[Rewrite]\n[MITM]\nhostname = example.com\n"
        result = keep_only_meituan_splash_rules(plugin)
        self.assertEqual(result.splitlines().count(expected), 1)
        mitm = next(
            line for line in result.split("[MITM]", 1)[1].splitlines()
            if line.strip().lower().startswith("hostname =")
        ).lower()
        self.assertIn("wmapi.meituan.com", mitm)

        matcher = re.compile(
            r"^https?://wmapi\.meituan\.com/api/v7/(loadInfo|openscreen|startpicture)\?",
            re.IGNORECASE,
        )
        for action in ("loadInfo", "openscreen", "startpicture"):
            with self.subTest(action=action):
                self.assertIsNotNone(matcher.match(
                    f"https://wmapi.meituan.com/api/v7/{action}?app=waimai"
                ))
        for url in (
            "https://wmapi.meituan.com/api/v1/loadInfo?app=waimai",
            "https://wmapi.meituan.com/api/v7/other?app=waimai",
            "https://wmapi.meituan.com/api/v7/startpicture",
            "https://api.meituan.com/api/v7/startpicture?app=waimai",
        ):
            with self.subTest(url=url):
                self.assertIsNone(matcher.match(url))

    def test_normal_img_meituan_wmbanner_asset_is_not_in_splash_matcher(self):
        import re

        normal_url = "https://img.meituan.net/171.0.100/wmbanner/8da9af33a1d35a267fab349d34e82b484639.png.webp"
        ad_matcher = re.compile(
            r"^https?://img\.meituan\.net/bizad/bizad_brandCpt_\d+\.jpg",
            re.IGNORECASE,
        )
        self.assertIsNone(ad_matcher.match(normal_url))
        brandcpt_rule = next(rule for rule in MEITUAN_WAIMAI_REWRITE_RULES if "bizad_brandCpt_" in rule)
        self.assertNotIn("wmbanner", brandcpt_rule)

    def test_observed_brandcpt_webp_splash_images_match_existing_rewrite(self):
        import re

        observed_urls = (
            "https://img.meituan.net/bizad/bizad_brandCpt_1796969717437915.jpg.webp@1284w_1l",
            "https://img.meituan.net/bizad/bizad_brandCpt_1796984768299925.jpg.webp@1284w_1l",
            "https://img.meituan.net/bizad/bizad_brandCpt_1796722778266442.jpg.webp@1284w_1l",
            "https://img.meituan.net/bizad/bizad_brandCpt_1796808131350306.jpg.webp@1284w_1l",
            "https://img.meituan.net/bizad/bizad_brandCpt_1796720174095674.jpg.webp@1284w_1l",
        )
        # The production matcher intentionally stops at ".jpg" (no end anchor),
        # so ".jpg.webp@<transform>" variants are covered as well.
        matcher = re.compile(
            r"^https?://img\.meituan\.net/bizad/bizad_brandCpt_\d+\.jpg",
            re.IGNORECASE,
        )
        brandcpt_rule = next(candidate for candidate in MEITUAN_WAIMAI_REWRITE_RULES if "bizad_brandCpt_" in candidate)
        for candidate in MEITUAN_WAIMAI_REWRITE_RULES:
            self.assertNotRegex(candidate, r"\\\\")
        self.assertIn(r"bizad_brandCpt_\d+\.jpg", brandcpt_rule)
        self.assertNotIn(r"\.jpg$", brandcpt_rule)
        for url in observed_urls:
            with self.subTest(url=url):
                self.assertIsNotNone(matcher.match(url))


if __name__ == "__main__":
    unittest.main()
