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
        # HTTPDNS block group dropped (2026-12-31 order-submission A/B);
        # QUIC downgrade + shark/mads kept.
        self.assertNotIn("httpdns.meituan.com", output)
        self.assertNotIn("IP-CIDR,103.63.160.60/32", output)
        self.assertIn("AND,((DOMAIN-SUFFIX,meituan.com),(PROTOCOL,QUIC)),REJECT", output)
        self.assertIn("DOMAIN,mads.meituan.com,REJECT", output)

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


if __name__ == "__main__":
    unittest.main()
