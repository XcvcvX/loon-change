import unittest
from pathlib import Path

from integrate_fliggy import integrate, MANAGED_MARKER

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "sources" / "fliggy" / "Fliggy.plugin").read_text(encoding="utf-8")
SCRIPT_URL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/fliggy/Fliggy.js"
UPSTREAM_COMMIT = "b070bea699bd9e95ee8f6c23fa56fbfc1830a396"

class FliggyIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.base = """#!name=base
#!sources=R-Store-base
[Rule]
DOMAIN-SUFFIX,h-adashx.ut.fliggy.com,REJECT
DOMAIN,wgo.mmstat.com,REJECT
DOMAIN,log.mmstat.com,REJECT
DOMAIN,s-gm.mmstat.com,REJECT
DOMAIN,keep.example.com,REJECT

[Rewrite]
request if ${url} ~= /^https?:\\\\/\\\\/acs\\\\.m\\\\.taobao\\\\.com\\\\/gw\\\\/mtop\\\\.fliggy\\\\.crm\\\\.(?:popresource|screen)/ then reject(404)
request if ${url} ~= /^https?:\\\\/\\\\/acs\\\\.m\\\\.taobao\\\\.com\\\\/gw\\\\/mtop\\\\.trip\\\\.guide\\\\.guess\\\\.what\\\\.you\\\\.like/ then reject(404)
^https?:\\\\/\\\\/outfliggys\\\\.m\\\\.taobao\\\\.com\\\\/app\\\\/trip response-body-replace-regex "showAiAssistant":true, "showAiAssistant":false,
request if ${url} ~= /^https?:\\\\/\\\\/acs\\\\.m\\\\.taobao\\\\.com\\\\/gw\\\\/mtop\\\\.trip\\\\.other\\\\.keep/ then reject(404)

[Script]
http-response ^https?:\\\\/\\\\/acs\\\\.m\\\\.taobao\\\\.com\\\\/gw\\\\/mtop\\\\.fliggy\\\\.ssif\\\\.pattern\\\\.home script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/fliggy.js,tag=FLIGGY,requires-body=true
http-response ^https?:\\\\/\\\\/example.com script-path=https://example.com/test.js,tag=KEEP

[MITM]
hostname = example.com, outfliggys.m.taobao.com
"""

    def test_replaces_legacy_rules_and_imports_full_upstream_sections(self):
        output = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertIn("DOMAIN-SUFFIX,h-adashx.ut.fliggy.com,REJECT", output)
        for shared_telemetry_host in ("wgo.mmstat.com", "log.mmstat.com", "s-gm.mmstat.com"):
            self.assertNotIn(shared_telemetry_host, output)
        self.assertIn("DOMAIN-SUFFIX,h-adashx.ut.fliggy.com,REJECT", output)
        self.assertIn("reject_dict(200)", output)
        self.assertIn(SCRIPT_URL, output)
        self.assertIn("hostname = example.com, acs.m.taobao.com", output)
        self.assertIn("DOMAIN,keep.example.com,REJECT", output)
        self.assertIn("tag=KEEP", output)
        self.assertIn(r"mtop\\.trip\\.other\\.keep", output)
        self.assertNotIn("AntiAd/fliggy.js", output)
        self.assertNotIn("outfliggys.m.taobao.com", output)
        self.assertEqual(output.count(MANAGED_MARKER), 3)

    def test_is_idempotent(self):
        first = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        second = integrate(first, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertEqual(first, second)

    def test_no_upstream_mutable_script_url_remains(self):
        output = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        self.assertNotIn("xingjiu29/Fliggy/refs/heads/main/Fliggy.js", output)
        self.assertEqual(output.count(SCRIPT_URL), 1)


    def test_removes_fully_shadowed_tfsug_home_topbanner_rule(self):
        from integrate_fliggy import (
            SHADOWED_TFSUG_HOME_TOPBANNER_RULE,
            TFSUG_HOME_CATCHALL_RULE,
            remove_shadowed_fliggy_rewrite_rules,
        )
        other = r"request if ${url} ~= /mtop\.trip\.hotel\.recommend/ then reject_dict(200)"
        fixture = [SHADOWED_TFSUG_HOME_TOPBANNER_RULE, TFSUG_HOME_CATCHALL_RULE, other]
        result, removed = remove_shadowed_fliggy_rewrite_rules(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(SHADOWED_TFSUG_HOME_TOPBANNER_RULE, result)
        self.assertIn(TFSUG_HOME_CATCHALL_RULE, result)
        self.assertIn(other, result)
        self.assertEqual(remove_shadowed_fliggy_rewrite_rules(result), (result, 0))

        preserved, count = remove_shadowed_fliggy_rewrite_rules(
            [SHADOWED_TFSUG_HOME_TOPBANNER_RULE, other]
        )
        self.assertEqual(count, 0)
        self.assertIn(SHADOWED_TFSUG_HOME_TOPBANNER_RULE, preserved)

    def test_integrated_source_has_no_fully_shadowed_tfsug_home_topbanner_rule(self):
        output = integrate(self.base, SOURCE, SCRIPT_URL, UPSTREAM_COMMIT)
        normalized = output.replace("\\", "")
        self.assertNotIn("mtop.trip.tfsug.home.topbanner", normalized)
        self.assertIn("mtop.trip.tfsug.home", normalized)
        self.assertIn("mtop.trip.tfsug.sug.list", normalized)

    def test_rejects_unpinned_or_invalid_source(self):
        with self.assertRaises(ValueError):
            integrate(self.base, SOURCE, "https://raw.githubusercontent.com/xingjiu29/Fliggy/main/Fliggy.js", UPSTREAM_COMMIT)
        with self.assertRaises(ValueError):
            integrate(self.base, SOURCE, SCRIPT_URL, "main")

if __name__ == "__main__":
    unittest.main()
