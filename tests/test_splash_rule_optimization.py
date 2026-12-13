#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for endpoint-scoped splash rule consolidation."""
import unittest

from optimize_splash_rules import (
    PDD_CANONICAL, PDD_LEGACY, PDD_MARKER,
    QUNAR_CANONICAL, QUNAR_LEGACY, QUNAR_MARKER,
    optimize_plugin,
)


class SplashRuleOptimizationTests(unittest.TestCase):
    def fixture(self):
        return (
            "[Rule]\nDOMAIN,example.com,REJECT\n"
            "[Rewrite]\n"
            + "\n".join(PDD_LEGACY) + "\n"
            + "\n".join(QUNAR_LEGACY) + "\n"
            + r"^https?:\\/\\/cdke\\.youdao\\.com\\/course\\d\\/recommend\\/dict\\/startup reject-dict" + "\n"
            + "[MITM]\nhostname = example.com\n"
        )

    def test_pinduoduo_splash_keeps_single_broad_endpoint_block(self):
        result = optimize_plugin(self.fixture())
        self.assertEqual(result.count(PDD_MARKER), 1)
        self.assertEqual(result.count(PDD_CANONICAL), 1)
        for legacy in PDD_LEGACY:
            self.assertNotIn(legacy, result)
        self.assertIn("reject(404)", PDD_CANONICAL)
        self.assertIn("pinduoduo|yangkeduo", PDD_CANONICAL)

    def test_qunar_splash_keeps_request_stage_block_and_removes_unreachable_handlers(self):
        result = optimize_plugin(self.fixture())
        self.assertEqual(result.count(QUNAR_MARKER), 1)
        self.assertEqual(result.count(QUNAR_CANONICAL), 1)
        for legacy in QUNAR_LEGACY:
            self.assertNotIn(legacy, result)
        self.assertNotIn("response.body.mock", result)
        self.assertIn("reject-dict", QUNAR_CANONICAL)

    def test_unrelated_startup_rule_and_business_rules_are_preserved(self):
        fixture = self.fixture()
        result = optimize_plugin(fixture)
        self.assertIn("course\\\\d", result)
        self.assertIn("DOMAIN,example.com,REJECT", result)
        self.assertIn("[MITM]", result)

    def test_idempotence(self):
        once = optimize_plugin(self.fixture())
        self.assertEqual(optimize_plugin(once), once)

    def test_unknown_inventory_fails_closed(self):
        broken = self.fixture().replace(PDD_LEGACY[0] + "\n", "")
        with self.assertRaisesRegex(ValueError, "Pinduoduo splash rule inventory changed"):
            optimize_plugin(broken)

    def test_duplicate_or_modified_canonical_marker_fails_closed(self):
        once = optimize_plugin(self.fixture())
        broken = once.replace(PDD_CANONICAL, PDD_CANONICAL + "\n" + PDD_CANONICAL)
        with self.assertRaisesRegex(ValueError, "Pinduoduo splash canonical marker"):
            optimize_plugin(broken)


if __name__ == "__main__":
    unittest.main()
