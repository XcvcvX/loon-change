import unittest
from pathlib import Path

from apply_local_overrides import (
    apply,
    MCD_SPLASH_RULE,
    TEN_APP_ARGUMENTS,
    TEN_APP_DOMAIN_RULES,
    TEN_APP_REWRITE_RULES,
    TEN_APP_SCRIPT_TRIGGERS,
    XINGJIU_LOCAL_ARGUMENTS,
    REQUIRED_XINGJIU_LOCAL_MITM_HOSTS,

)

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "xingjiu" / "ten-app-response.js").read_text(encoding="utf-8")
BASE = """#!name=test
[Rule]
[Rewrite]
[Script]
[MITM]
hostname = example.com
"""


class XingjiuTenAppGapTests(unittest.TestCase):
    def test_ten_app_response_script_is_bounded_and_local(self):
        self.assertIn("MAX_BODY = 2000000", SCRIPT)
        self.assertIn("$crypto.aes.decrypt", SCRIPT)
        self.assertIn("$crypto.aes.encrypt", SCRIPT)
        self.assertIn("function base64Decode", SCRIPT)
        self.assertIn("function base64Encode", SCRIPT)
        self.assertIn("Foodpanda", SCRIPT)
        self.assertIn("Poizon", SCRIPT)
        self.assertIn("Haidilao", SCRIPT)
        self.assertIn("3HK", SCRIPT)
        self.assertIn("Starbucks", SCRIPT)
        self.assertIn("Atour", SCRIPT)
        self.assertIn("Jin Jiang", SCRIPT)
        self.assertIn("Hilton", SCRIPT)
        self.assertNotIn("xingjiu29/", SCRIPT)

    def test_missing_rules_and_switches_are_registered_once(self):
        result = apply(BASE)
        result = result.replace("[Rewrite]", "[Argument]\n[Rewrite]", 1)
        from apply_local_overrides import ensure_section_entries
        result = ensure_section_entries(result, "Argument", XINGJIU_LOCAL_ARGUMENTS)
        result = ensure_section_entries(result, "Argument", TEN_APP_ARGUMENTS)
        for entry in TEN_APP_ARGUMENTS:
            self.assertEqual(result.count(entry), 1)
        for entry in TEN_APP_DOMAIN_RULES + TEN_APP_REWRITE_RULES + TEN_APP_SCRIPT_TRIGGERS:
            self.assertEqual(result.count(entry), 1)
        from apply_local_overrides import ensure_section_entries
        self.assertEqual(ensure_section_entries(result, "Argument", TEN_APP_ARGUMENTS), result)
        self.assertEqual(ensure_section_entries(result, "Rule", TEN_APP_DOMAIN_RULES), result)
        self.assertEqual(ensure_section_entries(result, "Rewrite", TEN_APP_REWRITE_RULES), result)
        self.assertEqual(ensure_section_entries(result, "Script", TEN_APP_SCRIPT_TRIGGERS), result)

    def test_mitm_hosts_are_exactly_scoped_to_missing_app_hosts(self):
        expected = {
            "*.fd-api.com", "sjapi-app.aihuishou.com", "sjapi-h5.aihuishou.com",
            "superapp.kiwa-tech.com", "superapp-public.kiwa-tech.com",
            "capps.three.com.hk", "bff.starbucks.com.cn",
            "api2.yaduo.com", "user-gateway.yaduo.com",
            "hwy-gapi.bestwehotel.com", "sensors-ma.bestwehotel.com",
            "agents.bestwehotel.com", "digital.hilton.com.cn", "sdk.iad-05.braze.com",
        }
        self.assertTrue(expected.issubset(REQUIRED_XINGJIU_LOCAL_MITM_HOSTS))
        self.assertNotIn("DOMAIN-SUFFIX,bi-log.aihuishou.com,REJECT", TEN_APP_DOMAIN_RULES)

    def test_existing_mcdonalds_and_legacy_starbucks_rules_are_not_reduplicated(self):
        result = apply(BASE)
        self.assertEqual(result.count(MCD_SPLASH_RULE), 1)
        self.assertNotIn("api.mcd.cn", "\n".join(TEN_APP_SCRIPT_TRIGGERS))
        self.assertNotIn("3pp.starbucks.com.cn", "\n".join(TEN_APP_SCRIPT_TRIGGERS))
        self.assertNotIn("proxy/trip-hotel-banner/activity/getActivityInfo", "\n".join(TEN_APP_SCRIPT_TRIGGERS))

    def test_no_pinduoduo_ip_cidr_rules_are_added(self):
        for source in (SCRIPT, "\n".join(TEN_APP_DOMAIN_RULES + TEN_APP_REWRITE_RULES + TEN_APP_SCRIPT_TRIGGERS)):
            self.assertNotIn("IP-CIDR", source)
            self.assertNotIn("IP-CIDR6", source)


if __name__ == "__main__":
    unittest.main()
