import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "tools" / "build_personal_plugin.py"


def build(source_text):
    tmp = tempfile.mkdtemp()
    src = Path(tmp) / "in.plugin"
    out = Path(tmp) / "out.plugin"
    src.write_text(source_text, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(BUILDER), "--in", str(src), "--out", str(out)],
        capture_output=True, text=True)
    return proc, out


class BuildPersonalPluginTests(unittest.TestCase):
    def test_checked_in_aggregate_builds_clean_personal(self):
        aggregate = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        proc, out = build(aggregate)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        personal = out.read_text(encoding="utf-8")
        self.assertIn("个人版去广告净化合集（Cameron）", personal)
        # 京东 JDPure 参数曾被 Keep 裸词误裁，必须保留
        for name in ("top_keep_tejia", "top_keep_new", "keep_wallet"):
            self.assertIn(name, personal)
        # 已排除 App 与 pstatp 通配不得残留
        self.assertNotIn("gotokeep", personal.lower())
        self.assertNotIn("pstatp.com", personal.lower())

    def test_undefined_argument_reference_fails_closed(self):
        source = (
            "#!name=R-Store base × 独立 App 去广告净化合集\n"
            "[Argument]\n"
            "known = switch, true, tag=已知\n"
            "[Script]\n"
            "http-response ^https://example.com/ script-path=https://example.com/a.js, "
            "argument={missing_arg}\n"
            "[MITM]\n"
            "hostname = example.com\n"
        )
        proc, out = build(source)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing_arg", proc.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
