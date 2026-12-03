#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for the centralized GitHub Actions test-suite manifest."""

import unittest
from pathlib import Path

from run_ci_tests import load_manifest, validate_manifest

ROOT = Path(__file__).resolve().parents[1]


class CiTestSuiteManifestTests(unittest.TestCase):
    def test_manifest_is_valid_and_all_referenced_modules_exist(self):
        manifest = load_manifest()
        self.assertEqual(validate_manifest(manifest), [])

    def test_every_repository_test_module_has_a_ci_owner(self):
        manifest = load_manifest()
        configured = {
            module
            for suite in manifest["suites"].values()
            for module in suite["modules"]
        }
        discovered = {
            f"tests.{path.stem}"
            for path in (ROOT / "tests").glob("test_*.py")
        }
        # Script v2 has its own dedicated workflow and is intentionally not
        # duplicated in the large multi-source sync workflow.
        dedicated = {"tests.test_check_script_v2"}
        self.assertEqual(discovered - dedicated, configured)

    def test_historical_snapshot_exclusions_are_explicit_and_valid(self):
        manifest = load_manifest()
        plugin_suite = manifest["suites"]["plugin-overrides"]
        self.assertEqual(
            plugin_suite["exclude_test_methods"],
            [
                "test_generated_plugin_has_no_legacy_amap_scripts_and_keeps_native_handlers",
                "test_checked_in_plugin_snapshot_has_only_the_selected_handlers",
                "test_checked_in_plugin_applies_non_ad_pruning_without_losing_ad_handlers",
                "test_checked_in_plugin_snapshot_has_only_the_canonical_handlers",
                "test_generated_plugin_does_not_reject_didi_homepage_before_field_cleaning",
                "test_generated_plugin_keeps_only_gated_baidumap_ad_trigger",
                "test_generated_plugin_keeps_only_live_didi_scripts_and_native_homepage_cleaners",
                "test_generated_plugin_uses_only_switch_gated_dianping_triggers",
                "test_checked_in_plugin_snapshot_has_only_the_canonical_entries",
                "test_checked_in_snapshot_matches_optimized_weibo_trigger_inventory",
                "test_checked_in_plugin_apply_keeps_single_onboard_handler",
                "test_checked_in_plugin_snapshot_allows_core_services_and_keeps_ad_rules",
                "test_checked_in_plugin_has_no_vip_paywall_or_teen_mode_bypass",
                "test_checked_in_plugin_snapshot_keeps_ad_paths_without_content_cdn_overblocks",
                "test_checked_in_plugin_applies_all_header_only_body_read_cleanups",
                "test_checked_in_plugin_uses_local_pupu_handlers_and_has_no_romeo_duplicate",
                "test_checked_in_plugin_uses_only_local_exact_pupu_triggers",
                "test_checked_in_plugin_snapshot_applies_to_native_ad_only_rules",
                "test_checked_in_plugin_removes_only_shadowed_amdc_entry",
                "test_checked_in_plugin_snapshot_has_only_the_three_canonical_triggers",
                "test_checked_in_plugin_applies_usmile_body_read_cleanup",
            ],
        )
        self.assertEqual(validate_manifest(manifest), [])


if __name__ == "__main__":
    unittest.main()
