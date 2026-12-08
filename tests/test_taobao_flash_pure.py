import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "TaobaoFlashPure.plugin"
SCRIPT = ROOT / "scripts" / "taobao_flash_pure" / "taobao_flash_pure.js"
ALL_AD = ROOT / "allAdRewrite.plugin"


class TaobaoFlashPureLoonTests(unittest.TestCase):
    def test_plugin_is_separate_from_generated_all_ad_plugin(self):
        self.assertTrue(PLUGIN.is_file())
        self.assertTrue(SCRIPT.is_file())
        self.assertTrue(ALL_AD.is_file())
        self.assertNotIn("TaobaoFlashPure", ALL_AD.read_text(encoding="utf-8"))

    def test_plugin_has_flash_business_routes_and_local_settings(self):
        plugin = PLUGIN.read_text(encoding="utf-8")
        self.assertIn("shopping\\.ele\\.me\\/tbpure\\/", plugin)
        self.assertIn("homepagev\\d+(?:\\.static)?", plugin)
        self.assertIn("TaobaoFlashPure-Settings", plugin)
        self.assertIn("TaobaoFlashPure-Core", plugin)
        self.assertIn("[MITM]", plugin)
        self.assertIn("shopping.ele.me", plugin)

    def test_script_preserves_v7_settings_and_static_fallback_logic(self):
        script = SCRIPT.read_text(encoding="utf-8")
        for token in (
            "TaobaoFlashPure_settings",
            "homepagev",
            "homepagev",
            "homepagev",
            "红包助手",
            "settingsPage()",
            "$persistentStore",
            "kk_mode",
        ):
            self.assertIn(token, script)
        self.assertIn("function settingsPage()", script)
        self.assertIn("function getBuiltinKk()", script)


if __name__ == "__main__":
    unittest.main()
