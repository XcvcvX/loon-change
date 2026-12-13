#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the read-only cross-source IP-CIDR audit."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from audit_ip_cidr_overlaps import build_report, render_markdown


class IpCidrOverlapAuditTests(unittest.TestCase):
    def test_exact_network_from_two_sources_is_reported(self):
        provenance = {
            "rule_events": [
                {
                    "normalized_line": "IP-CIDR,198.51.100.7/32,REJECT,no-resolve",
                    "source": "app",
                    "source_file": "plugins/app.lpx",
                    "source_line_number": 12,
                    "source_raw_line": "IP-CIDR, 198.51.100.7/32, REJECT, no-resolve",
                    "status": "included",
                },
                {
                    "normalized_line": "IP-CIDR,198.51.100.7/32,REJECT,no-resolve",
                    "source": "general",
                    "source_file": "Plugin/general.lpx",
                    "source_line_number": 31,
                    "source_raw_line": "IP-CIDR,198.51.100.7/32,REJECT,no-resolve",
                    "status": "duplicate_exact",
                },
            ]
        }
        report = build_report(provenance)
        self.assertEqual(report["parsed_events"], 2)
        self.assertEqual(report["unique_networks"], 1)
        self.assertEqual(report["cross_source_exact_collision_count"], 1)
        collision = report["cross_source_exact_collisions"][0]
        self.assertEqual(collision["network"], "198.51.100.7/32")
        self.assertEqual(collision["included_sources"], ["plugins/app.lpx"])
        self.assertEqual(len(collision["events"]), 2)
        self.assertIn("exact normalized", report["scope"])

    def test_same_source_duplicates_are_not_cross_source_collisions(self):
        provenance = {
            "rule_events": [
                {"normalized_line": "IP-CIDR6,2001:db8::1/128,REJECT,no-resolve", "source_file": "a.lpx", "status": "included"},
                {"normalized_line": "IP-CIDR6,2001:db8::1/128,REJECT,no-resolve", "source_file": "a.lpx", "status": "duplicate_exact"},
                {"normalized_line": "DOMAIN,example.com,REJECT", "source_file": "b.lpx", "status": "included"},
            ]
        }
        report = build_report(provenance)
        self.assertEqual(report["parsed_events"], 2)
        self.assertEqual(report["cross_source_exact_collision_count"], 0)

    def test_containment_and_cross_source_action_conflict_are_reported(self):
        provenance = {
            "rule_events": [
                {
                    "normalized_line": "IP-CIDR,203.0.113.0/24,REJECT,no-resolve",
                    "source_file": "general/httpdns.lpx",
                    "status": "included",
                },
                {
                    "normalized_line": "IP-CIDR,203.0.113.7/32,DIRECT,no-resolve",
                    "source_file": "plugins/app.lpx",
                    "status": "included",
                },
            ]
        }
        report = build_report(provenance)
        self.assertEqual(report["cross_source_range_overlap_count"], 1)
        overlap = report["cross_source_range_overlaps"][0]
        self.assertEqual(overlap["relationship"], "contains")
        self.assertTrue(overlap["action_conflict"])
        self.assertEqual(report["cross_source_range_action_conflict_count"], 1)

    def test_partial_overlap_without_action_conflict_is_reported(self):
        provenance = {
            "rule_events": [
                {"normalized_line": "IP-CIDR,198.51.100.0/25,REJECT,no-resolve", "source_file": "a.lpx", "status": "included"},
                {"normalized_line": "IP-CIDR,198.51.100.64/26,REJECT,no-resolve", "source_file": "b.lpx", "status": "included"},
            ]
        }
        report = build_report(provenance)
        self.assertEqual(report["cross_source_range_overlap_count"], 1)
        self.assertEqual(report["cross_source_range_overlaps"][0]["relationship"], "contains")
        self.assertFalse(report["cross_source_range_overlaps"][0]["action_conflict"])

    def test_markdown_keeps_scope_and_limitations_visible(self):
        report = build_report({"rule_events": []})
        markdown = render_markdown(report)
        self.assertIn("未发现相同规范化网段", markdown)
        self.assertIn("跨来源 CIDR 包含与部分重叠", markdown)


if __name__ == "__main__":
    unittest.main()
