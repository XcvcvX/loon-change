import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "meituan"
SPLASH_SCRIPT = SCRIPT_DIR / "splash.js"
PLUGIN = ROOT / "allAdRewrite.plugin"


class MeituanScriptCleanupTests(unittest.TestCase):
    def test_unused_response_script_is_absent(self):
        self.assertFalse(SPLASH_SCRIPT.exists())
        self.assertEqual(list(SCRIPT_DIR.glob("*.js")), [])

    def test_checked_in_plugin_keeps_verified_waimai_rewrites_and_dianping_script(self):
        self.assertTrue(PLUGIN.is_file(), str(PLUGIN))
        content = PLUGIN.read_text(encoding="utf-8")
        section = ""
        meituan_rewrites = []
        meituan_rules = []
        meituan_scripts = []
        for raw in content.splitlines():
            line = raw.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
                continue
            lower = line.lower().replace(chr(92), "")
            if section == "Rule" and "meituan." in lower:
                meituan_rules.append(line)
            elif section == "Rewrite" and "meituan." in lower:
                meituan_rewrites.append(line)
            elif section == "Script" and "meituan." in lower and "tag=dianping" not in lower and "tag=dianping-2" not in lower:
                meituan_scripts.append(line)

        self.assertEqual(meituan_rules, ["DOMAIN,impdsp.meituan.com,REJECT"])
        self.assertEqual(len(meituan_rewrites), 2, meituan_rewrites)
        joined = "".join(meituan_rewrites).lower().replace(chr(92), "")
        self.assertIn("bizad_brandcpt", joined)
        self.assertIn("wmapi.meituan.com/api/v7/", joined)
        self.assertIn("reject_dict(200)", joined)
        for obsolete in ("linglong", "adunion", "blk_conf_73", "waimai-alita", "/api/v1/"):
            self.assertNotIn(obsolete, joined)
        self.assertNotIn("getinitiateimage", joined)
        self.assertNotIn("/homepage/splash", joined)
        self.assertEqual(meituan_scripts, [])
        self.assertIn("tag=dianping", content.lower())
        mitm = next(line for line in content.split("[MITM]", 1)[1].splitlines() if line.strip().lower().startswith("hostname =")).lower()
        self.assertIn("img.meituan.net", mitm)
        self.assertIn("wmapi.meituan.com", mitm)
        for host in ("s3plus.meituan.net", "flowplus.meituan.net"):
            self.assertNotIn(host, mitm)
        mitm_hosts = {host.strip() for host in mitm.split("=", 1)[1].split(",")}
        for host in ("mop.meituan.com", "peisongapi.meituan.com", "mall.meituan.com", "ddplus.meituan.net"):
            self.assertNotIn(host, mitm_hosts)
        self.assertNotIn("*.dianping.com", mitm)

    def test_local_override_no_longer_generates_meituan_response_scripts(self):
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
        self.assertNotIn("MEITUAN_SPLASH_SCRIPT_TRIGGER", filter_source)
        self.assertNotIn("scripts/meituan/splash.js", filter_source)


if __name__ == "__main__":
    unittest.main()
