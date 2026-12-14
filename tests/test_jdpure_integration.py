"""Focused regression tests for the JDPure-to-allAdRewrite integration."""

import unittest
from pathlib import Path

from apply_local_overrides import (
    JDPURE_ARGUMENTS,
    JDPURE_UPSTREAM_SCRIPT,
    JDPURE_CORE_TRIGGER,
    JDPURE_H5_TRIGGER,
    JDPURE_HEADER_REWRITE,
    JDPURE_INTEGRATED_TRIGGERS,
    JDPURE_MITM_HOSTS,
    JDPURE_SETTINGS_TRIGGER,
    JDPURE_SETTINGS_HEADER_TRIGGER,
    JD_LOCAL_COMBINED_TRIGGER,
    JD_READ_CUSTOM_TRIGGER,
    integrate_jdpure_jingdong,
)


class JDPureIntegrationTests(unittest.TestCase):
    def _legacy_fixture(self):
        return (
            "[Argument]\nfixture_switch = switch,true,false,tag=fixture\n"
            "[Rewrite]\n"
            "[Script]\n" + JD_LOCAL_COMBINED_TRIGGER + "\n"
            "[MITM]\nhostname = api.m.jd.com\n"
        )

    def test_converts_legacy_jd_response_handler_without_overlap(self):
        result, changed = integrate_jdpure_jingdong(self._legacy_fixture().splitlines())
        rendered = "\n".join(result)
        self.assertEqual(changed, 1)
        self.assertNotIn(JD_LOCAL_COMBINED_TRIGGER, rendered)
        for trigger in JDPURE_INTEGRATED_TRIGGERS:
            self.assertEqual(rendered.count(trigger), 1)
        self.assertIn(JDPURE_HEADER_REWRITE, rendered)
        for argument in JDPURE_ARGUMENTS:
            self.assertIn(argument, rendered)
        for host in JDPURE_MITM_HOSTS:
            self.assertIn(host, rendered)

    def test_checked_in_allad_snapshot_is_already_migrated_to_header_and_body_routes(self):
        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        original = plugin.read_text(encoding="utf-8").splitlines()
        result, changed = integrate_jdpure_jingdong(original)
        self.assertEqual(changed, 0)
        self.assertEqual(result, original)
        self.assertIn(JDPURE_CORE_TRIGGER, result)
        self.assertIn(JDPURE_H5_TRIGGER, result)
        self.assertIn(JDPURE_SETTINGS_TRIGGER, result)
        self.assertIn(JDPURE_SETTINGS_HEADER_TRIGGER, result)
        self.assertLess(result.index(JDPURE_SETTINGS_TRIGGER),
                        result.index(JDPURE_SETTINGS_HEADER_TRIGGER))
        self.assertIn(JD_READ_CUSTOM_TRIGGER, result)
        second, changed_again = integrate_jdpure_jingdong(result)
        self.assertEqual(changed_again, 0)
        self.assertEqual(second, result)

    def test_jdpure_uses_typed_object_arguments_and_v18_wallet_fix(self):
        self.assertEqual(JDPURE_UPSTREAM_SCRIPT,
                         "https://raw.githubusercontent.com/Hey-sayiwanna/Surge-Modules/d52745fc8135d07a3dab28f841ac8820047195ca/JD/JDPure.v18.js")
        self.assertEqual([item.split(" =", 1)[0] for item in JDPURE_ARGUMENTS],
                         ["top_keep_tejia", "top_keep_new", "keep_wallet"])
        for trigger in JDPURE_INTEGRATED_TRIGGERS[:-1]:
            self.assertIn("script(\"https://raw.githubusercontent.com/Hey-sayiwanna/Surge-Modules/d52745fc8135d07a3dab28f841ac8820047195ca/JD/JDPure.v18.js\", {${top_keep_tejia}, ${top_keep_new}, ${keep_wallet}})", trigger)
            self.assertNotIn("jd_top_keep_", trigger)
        self.assertIn("select,0,1,type=number,tag=京东首页顶栏保留特价", JDPURE_ARGUMENTS[0])
        self.assertIn("select,1,0,type=number,tag=京东我的页保留钱包", JDPURE_ARGUMENTS[2])

    def test_migrates_legacy_jdpure_argument_names_idempotently(self):
        integrated, _ = integrate_jdpure_jingdong(self._legacy_fixture().splitlines())
        old_lines = {
            JDPURE_ARGUMENTS[0]: "jd_top_keep_tejia = select,1,0,type=number,tag=京东首页顶栏保留特价",
            JDPURE_ARGUMENTS[1]: "jd_top_keep_new = select,0,1,type=number,tag=京东首页顶栏保留新品",
            JDPURE_ARGUMENTS[2]: "jd_keep_wallet = select,0,1,type=number,tag=京东我的页保留钱包",
        }
        legacy = [old_lines.get(line.strip(), line) for line in integrated]
        migrated, changed = integrate_jdpure_jingdong(legacy)
        self.assertEqual(changed, 1)
        self.assertEqual(migrated, integrated)
        repeated, changed_again = integrate_jdpure_jingdong(migrated)
        self.assertEqual(changed_again, 0)
        self.assertEqual(repeated, migrated)

    def test_jdpure_matchers_use_single_regex_escapes(self):
        for trigger in JDPURE_INTEGRATED_TRIGGERS:
            self.assertNotIn(r"\\/", trigger)
            self.assertNotIn(r"\\.", trigger)
        self.assertIn(r"\/", JDPURE_CORE_TRIGGER)
        self.assertIn(r"api\.m\.jd\.com", JDPURE_CORE_TRIGGER)
        self.assertNotIn(r"\\/", JDPURE_HEADER_REWRITE)
        self.assertNotIn(r"\\.", JDPURE_HEADER_REWRITE)

    def test_migrates_pr732_double_escaped_triggers_idempotently(self):
        integrated, _ = integrate_jdpure_jingdong(self._legacy_fixture().splitlines())
        legacy = []
        for line in integrated:
            if any(marker in line for marker in (
                "JDPure 京东响应清理", "JDPure 京东 H5 清理",
                "JDPure 京东本地设置页", "JD-READ-CUSTOM",
            )) or ("request.header.del" in line and "j-e-c" in line):
                line = line.replace("\\", "\\\\")
            legacy.append(line)
        migrated, changed = integrate_jdpure_jingdong(legacy)
        self.assertEqual(changed, 1)
        self.assertEqual(migrated, integrated)
        reapplied, changed_again = integrate_jdpure_jingdong(migrated)
        self.assertEqual(changed_again, 0)
        self.assertEqual(reapplied, migrated)

    def test_product_detail_recommendations_are_kept_but_large_feeds_are_excluded(self):
        self.assertIn("uniformRecommend(?:6|7)?", JDPURE_CORE_TRIGGER)
        self.assertNotIn("uniformRecommend9", JDPURE_CORE_TRIGGER)
        self.assertNotIn("uniformRecommend93", JDPURE_CORE_TRIGGER)

    def test_partial_integrated_inventory_fails_closed(self):
        fixture = (
            "[Argument]\n"
            + "\n".join(JDPURE_ARGUMENTS) + "\n"
            "[Rewrite]\n" + JDPURE_HEADER_REWRITE + "\n"
            "[Script]\n"
            + "\n".join([
                JDPURE_CORE_TRIGGER,
                JDPURE_SETTINGS_TRIGGER,
                JD_READ_CUSTOM_TRIGGER,
            ]) + "\n"
            "[MITM]\nhostname = api.m.jd.com, "
            + ", ".join(JDPURE_MITM_HOSTS) + "\n"
        )
        with self.assertRaisesRegex(ValueError, "partial or duplicated"):
            integrate_jdpure_jingdong(fixture.splitlines())


    def test_readme_points_to_the_integrated_jdpure_guide(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("[京东纯净规则说明](docs/jdpure-loon.md)", readme)
        self.assertIn("JDPure 已整合进 `allAdRewrite.plugin`", readme)
        self.assertNotIn("(JDPure-Loon-Test.plugin)", readme)
        self.assertNotIn("(docs/jdpure-loon-test.md)", readme)


if __name__ == "__main__":
    unittest.main()
