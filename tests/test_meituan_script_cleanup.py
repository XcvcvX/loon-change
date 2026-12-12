import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "meituan"
PLUGIN = ROOT / "allAdRewrite.plugin"


class MeituanScriptCleanupTests(unittest.TestCase):
    def test_only_splash_runtime_script_remains(self):
        self.assertTrue(SCRIPT_DIR.is_dir(), "the dedicated splash handler must remain")
        self.assertEqual(sorted(path.name for path in SCRIPT_DIR.iterdir()), ["splash.js"])
        source = (SCRIPT_DIR / "splash.js").read_text(encoding="utf-8")
        self.assertIn("startupPicture", source)
        self.assertIn("startupPicArea", source)
        for retired_feature in (
            "cleanTabArea", "cleanFeed", "cleanMine", "cleanDefaultWord",
            "cleanHotRecommend", "cleanAiSkill", "cleanMiniProgram",
            "shoppingCartEntry", "indexTab", "hotrecommend",
        ):
            self.assertNotIn(retired_feature, source)

    def test_checked_in_plugin_keeps_only_splash_rewrites_and_dianping_handlers(self):
        self.assertTrue(PLUGIN.is_file(), str(PLUGIN))
        content = PLUGIN.read_text(encoding="utf-8")
        section = ""
        meituan_rewrites = []
        meituan_scripts = []
        for raw in content.splitlines():
            line = raw.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                continue
            lower = line.lower().replace(chr(92), "")
            if section == "Rewrite" and "meituan." in lower:
                meituan_rewrites.append(line)
            elif section == "Script" and "meituan." in lower and "tag=dianping" not in lower and "tag=dianping-2" not in lower:
                meituan_scripts.append(line)

        self.assertEqual(len(meituan_rewrites), 3, meituan_rewrites)
        joined = "".join(meituan_rewrites).lower().replace(chr(92), "")
        self.assertIn("openscreen", joined)
        self.assertIn("startpicture", joined)
        self.assertIn("getinitiateimage", joined)
        self.assertIn("/homepage/splash", joined)
        self.assertEqual(meituan_scripts, [])
        self.assertIn("tag=dianping", content.lower())


if __name__ == "__main__":
    unittest.main()
