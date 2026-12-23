import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UMETRIP = (ROOT / "scripts" / "xingjiu" / "umetrip-response.js").read_text(encoding="utf-8")
DIANPING = (ROOT / "scripts" / "xingjiu" / "dianping-response.js").read_text(encoding="utf-8")
OVERRIDES = (ROOT / "tools" / "apply_local_overrides.py").read_text(encoding="utf-8")
APP_RESPONSE = (ROOT / "scripts" / "xingjiu" / "app-response.js").read_text(encoding="utf-8")


class XingjiuRemainingAppsTests(unittest.TestCase):
    def test_umetrip_parser_is_bounded_and_fails_open(self):
        self.assertIn("MAX_BYTES = 300000", UMETRIP)
        self.assertIn("parseFields(bytes)", UMETRIP)
        self.assertIn("HOME_KEEP", UMETRIP)
        self.assertIn("EMPTY_RPIDS", UMETRIP)
        self.assertIn("done({});", UMETRIP)
        self.assertNotIn("xingjiu29/", UMETRIP)

    def test_dianping_uses_native_apis_available_in_current_loon_build(self):
        self.assertIn("$crypto.aes.decrypt", DIANPING)
        self.assertIn("$crypto.aes.encrypt", DIANPING)
        self.assertIn("$utils.ungzip", DIANPING)
        self.assertIn("$utils.gzip", DIANPING)
        self.assertIn("2500000", DIANPING)
        self.assertIn("done({});", DIANPING)
        self.assertNotIn("xingjiu29/", DIANPING)

    def test_local_override_registers_all_remaining_app_switches_and_triggers(self):
        for marker in (
            "mine_hide_member_card", "mine_hide_toolbar", "mine_hide_saving_card",
            "home_hide_feed", "hide_tab_city", "hide_tab_hottopic",
            "hide_tab_nearby", "hide_tab_follow", "my_hide_wallet_row",
            "homePromoCards", "homeRecommend", "homeMallFeed",
            "aiLuckyFloat", "mineLittleLuck", "mineGiftCard", "mineCalendar",
            "umetrip-response.js", "dianping-response.js", "mode: \"ecb\"", "decodeLuckinEncryptedBody",
            "acs-m\\\\.freshippo\\\\.com", "capisk\\\\.lkcoffee\\\\.com",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, OVERRIDES)

    def test_luckin_ecb_payloads_are_decoded_before_transform(self):
        self.assertIn("decodeLuckinEncryptedBody", APP_RESPONSE)
        self.assertIn('mode: "ecb"', APP_RESPONSE)
        self.assertIn("LUCKIN_GATEKEEPER_CONFIG", APP_RESPONSE)

    def test_upstream_duplicates_are_replaced_or_narrowed(self):
        self.assertIn('if section == "Script" and "umetrip.ads.js" in line:', OVERRIDES)
        self.assertIn('if section == "Script" and "FRESHIPPO" in line and "freshippo.js" in line', OVERRIDES)
        self.assertIn('binary-body-mode=true', OVERRIDES)
        self.assertIn("gatekeeper\\/batchmodulecontrol", OVERRIDES)
        self.assertIn("mytabfeedpromote(?:v2)?\\.bin", OVERRIDES)

    def test_no_pinduoduo_ip_cidr_rules_are_introduced_by_new_handlers(self):
        for source in (UMETRIP, DIANPING):
            self.assertNotIn("IP-CIDR", source)
            self.assertNotIn("IP-CIDR6", source)


if __name__ == "__main__":
    unittest.main()
