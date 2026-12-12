import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "meituan"
SPLASH_SCRIPT = SCRIPT_DIR / "splash.js"
PLUGIN = ROOT / "allAdRewrite.plugin"


class MeituanScriptCleanupTests(unittest.TestCase):
    def test_only_the_startup_splash_script_remains(self):
        self.assertTrue(SPLASH_SCRIPT.is_file(), str(SPLASH_SCRIPT))
        self.assertEqual(sorted(path.name for path in SCRIPT_DIR.glob("*.js")), ["splash.js"])
        source = SPLASH_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("mop" + chr(92) + ".meituan" + chr(92) + ".com", source)
        self.assertIn("startupPicture", source)
        self.assertIn("startupPicArea", source)
        for marker in ("cleanFeed", "cleanMine", "cleanHotRecommend", "cleanAiSkill", "oneCentBuy", "tabArea"):
            self.assertNotIn(marker, source)

    def test_checked_in_plugin_keeps_only_splash_rewrites_and_one_splash_script(self):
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
        self.assertEqual(len(meituan_scripts), 1, meituan_scripts)
        self.assertIn("tag=meituan-splash", meituan_scripts[0].lower())
        self.assertIn("scripts/meituan/splash.js", meituan_scripts[0].lower())
        self.assertIn("tag=dianping", content.lower())
        self.assertIn("mop.meituan.com", content.split("[MITM]", 1)[1].lower())

    def test_local_override_no_longer_generates_non_splash_meituan_scripts(self):
        source = (ROOT / "tools" / "apply_local_overrides.py").read_text(encoding="utf-8")
        for marker in (
            "consolidate_meituan_scripts",
            "MEITUAN_LEGACY_TRIGGERS",
            "MEITUAN_IMAGE_TRIGGER",
            "MEITUAN_CANONICAL_TRIGGER",
            "scripts/meituan/meituan.js",
        ):
            self.assertNotIn(marker, source)
        filter_source = (ROOT / "tools" / "meituan_splash_filter.py").read_text(encoding="utf-8")
        self.assertIn("MEITUAN_SPLASH_SCRIPT_TRIGGER", filter_source)
        self.assertIn("scripts/meituan/splash.js", filter_source)


if __name__ == "__main__":
    unittest.main()
