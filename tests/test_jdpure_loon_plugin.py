#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Contract tests for the standalone Loon JDPure trial plugin."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "JDPure-Loon-Test.plugin"
DOC = ROOT / "docs" / "jdpure-loon-test.md"
ALL_AD = ROOT / "allAdRewrite.plugin"
UPSTREAM_COMMIT = "1a56c85e6fc86a675a7a81361c3498eb2d2c9a71"
UPSTREAM_SCRIPT = (
    "https://raw.githubusercontent.com/Hey-sayiwanna/Surge-Modules/"
    + UPSTREAM_COMMIT
    + "/JDPure.v17.js"
)


def section(text, name):
    """Return one named plugin section, stopping at the next section."""
    match = re.search(
        rf"(?ims)^\[{re.escape(name)}\]\s*\n(.*?)(?=^\[[^\]]+\]\s*$|\Z)",
        text,
    )
    return match.group(1) if match else ""


class JDPureLoonTrialPluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plugin = PLUGIN.read_text(encoding="utf-8")
        cls.doc = DOC.read_text(encoding="utf-8")
        cls.all_ad = ALL_AD.read_text(encoding="utf-8")

    def test_dedicated_script_v2_workflow_checks_the_trial_plugin(self):
        workflow = (ROOT / ".github" / "workflows" / "script-v2-guard.yml").read_text(encoding="utf-8")
        self.assertEqual(workflow.count("      - 'JDPure-Loon-Test.plugin'"), 2)
        self.assertIn("python3 tools/check_script_v2.py JDPure-Loon-Test.plugin", workflow)

    def test_plugin_uses_loom_script_v2_and_declares_minimum_version(self):
        self.assertIn("#!loon_version = 3.5.1(983)", self.plugin)
        self.assertIn("[Script]", self.plugin)
        self.assertIn("response if ${url}", self.plugin)
        self.assertIn("request if ${url}", self.plugin)
        self.assertNotIn("http-response ", self.plugin)
        self.assertNotIn("http-request ", self.plugin)

    def test_upstream_script_is_pinned_and_not_mirrored(self):
        self.assertEqual(self.plugin.count(UPSTREAM_SCRIPT), 3)
        self.assertIn(UPSTREAM_COMMIT, self.doc)
        self.assertIn(UPSTREAM_SCRIPT, self.doc)
        self.assertNotIn("https://raw.githubusercontent.com/Hey-sayiwanna/Surge-Modules/main/", self.plugin)
        self.assertFalse((ROOT / "JDPure.v17.js").exists())

    def test_arguments_are_numbers_and_passed_as_source_compatible_string(self):
        arguments = section(self.plugin, "Argument")
        for name in ("top_keep_tejia", "top_keep_new", "keep_wallet"):
            self.assertRegex(arguments, rf"(?m)^{name} = select,")
            self.assertIn("type=number", arguments)
        self.assertIn(
            '"顶栏保留特价=${top_keep_tejia}&顶栏保留新品=${top_keep_new}&我的保留钱包=${keep_wallet}"',
            section(self.plugin, "Script"),
        )

    def test_large_uniform_recommend_feeds_are_excluded_and_timeout_matches_upstream(self):
        scripts = section(self.plugin, "Script")
        self.assertIn("uniformRecommend(?:6|7)?", scripts)
        self.assertNotIn("uniformRecommend\\w*", scripts)
        self.assertIn("uniformRecommend7", scripts)
        self.assertNotIn("uniformRecommend9", scripts)
        self.assertNotIn("uniformRecommend93", scripts)
        self.assertEqual(scripts.count("timeout=8"), 2)
        self.assertIn("max-size=2097152", self.doc)
        self.assertIn("没有等价的 Body 大小上限", self.doc)

    def test_core_and_h5_response_scripts_require_complete_body(self):
        scripts = section(self.plugin, "Script")
        self.assertEqual(scripts.count("with requires_body=true"), 3)
        self.assertIn("functionId=", scripts)
        self.assertIn("JDPure Loon Core", scripts)
        self.assertIn("JDPure Loon H5", scripts)
        self.assertIn("JDPure Loon Settings", scripts)

    def test_compression_negotiation_is_removed_before_request_is_sent(self):
        rewrite = section(self.plugin, "Rewrite")
        self.assertIn("request if ${url}", rewrite)
        self.assertIn("request.header.del", rewrite)
        for header in ('"j-e-c"', '"j-e-h"', '"available-dictionary"'):
            self.assertIn(header, rewrite)
        self.assertNotIn("response.header.del", rewrite)

    def test_trial_plugin_uses_only_the_minimum_mitm_hosts(self):
        mitm = section(self.plugin, "MITM")
        expected = {
            "api.m.jd.com",
            "beta-api.m.jd.com",
            "api-ai.jd.com",
            "color.jddj.com",
            "pro.m.jd.com",
            "h5static.m.jd.com",
        }
        host_line = next(line for line in mitm.splitlines() if line.strip().startswith("hostname"))
        actual = {host.strip() for host in host_line.split("=", 1)[1].split(",")}
        self.assertEqual(actual, expected)

    def test_surge_network_rules_and_broad_host_rewrites_are_not_imported(self):
        self.assertEqual(section(self.plugin, "Rule"), "")
        self.assertEqual(section(self.plugin, "Host"), "")
        self.assertNotIn("DOMAIN-SUFFIX", self.plugin)
        self.assertNotIn("IP-CIDR", self.plugin)
        self.assertNotIn("PROTOCOL,QUIC", self.plugin)
        self.assertNotIn("DIRECT", self.plugin)

    def test_known_response_script_overlap_is_documented_and_trial_stays_separate(self):
        expected = {
            "start",
            "welcomeHome",
            "deliverLayer",
            "orderTrackBusiness",
            "getTabHomeInfo",
            "myOrderInfo",
            "personinfoBusiness",
            "readCustomSurfaceList",
        }
        for route in expected:
            self.assertIn(f"`{route}`", self.doc)
        self.assertIn("scripts/jingdong/jd.js", self.doc)
        self.assertIn("放在 `allAdRewrite.plugin` 之前", self.doc)
        self.assertIn("Response Script", self.doc)
        self.assertNotIn("JDPure-Loon-Test.plugin", self.all_ad)

    def test_allad_keeps_product_detail_api_and_retains_ad_endpoint_blocks(self):
        for route in ("searchBoxWord", "lite_advertising"):
            self.assertIn(f"`{route}`", self.doc)
        self.assertIn("已在本地覆盖流水线中移除", self.doc)
        self.assertIn("`uniformRecommend7`", self.doc)


if __name__ == "__main__":
    unittest.main()
