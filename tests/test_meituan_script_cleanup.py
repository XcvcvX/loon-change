import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "meituan"
SPLASH_SCRIPT = SCRIPT_DIR / "splash.js"
PLUGIN = ROOT / "allAdRewrite.plugin"


class MeituanScriptCleanupTests(unittest.TestCase):
    def test_unused_response_script_is_absent(self):
        # The legacy splash.js stays removed; the only Meituan runtime
        # script is the forked xingjiu29/Meituan-Waimai integration
        # (2026-12-31, device-verified splash removal).
        self.assertFalse(SPLASH_SCRIPT.exists())
        self.assertEqual([p.name for p in SCRIPT_DIR.glob("*.js")],
                         ["MeituanWaimai.js"])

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
            if line.startswith("#"):
                continue
            lower = line.lower().replace(chr(92), "")
            if section == "Rule" and "meituan." in lower:
                meituan_rules.append(line)
            elif section == "Rewrite" and "meituan." in lower:
                meituan_rewrites.append(line)
            elif section == "Script" and "meituan." in lower and "tag=dianping" not in lower and "tag=dianping-2" not in lower:
                meituan_scripts.append(line)

        # impdsp (Soul cross-app) plus the integrated QUIC/HTTPDNS/shark
        # rejects from xingjiu29/Meituan-Waimai.
        self.assertIn("DOMAIN,impdsp.meituan.com,REJECT", meituan_rules)
        self.assertIn("DOMAIN,httpdns.meituan.com,REJECT", meituan_rules)
        self.assertIn("AND,((DOMAIN-SUFFIX,meituan.com),(PROTOCOL,QUIC)),REJECT",
                      meituan_rules)
        joined = "".join(meituan_rewrites).lower().replace(chr(92), "")
        # bizad splash-image defence kept; legacy wmapi reject_dict removed
        # so the integrated script can purify loadInfo/openscreen itself.
        self.assertIn("bizad_brandcpt", joined)
        self.assertNotIn("reject_dict(200)", joined)
        for obsolete in ("linglong", "adunion", "blk_conf_73", "waimai-alita"):
            self.assertNotIn(obsolete, joined)
        self.assertNotIn("getinitiateimage", joined)
        self.assertNotIn("/homepage/splash", joined)
        # Six integrated script triggers on the forked runtime script.
        self.assertEqual(len(meituan_scripts), 6, meituan_scripts)
        for line in meituan_scripts:
            self.assertIn("scripts/meituan/MeituanWaimai.js", line)
        self.assertIn("tag=dianping", content.lower())
        mitm = next(line for line in content.split("[MITM]", 1)[1].splitlines() if line.strip().lower().startswith("hostname =")).lower()
        self.assertIn("img.meituan.net", mitm)
        self.assertIn("wmapi.meituan.com", mitm)
        self.assertIn("scapi.waimai.meituan.com", mitm)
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
