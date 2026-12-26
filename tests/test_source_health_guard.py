#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from source_health_guard import (build_health, provenance_coverage,
                                  REVIEWED_POST_MERGE_RULE_EXCLUSIONS)


def sources():
    return {
        "Amap": {"bytes": 1000, "entries": 40, "upstream_commit": "a" * 40,
                 "assets": {str(i): {"sha256": "b" * 64} for i in range(4)}},
        "thelongdarkorg": {"bytes": 1000, "rule_lines": 100, "commit": "c" * 40},
        "aoomee": {"bytes": 1000, "rule_lines": 100, "commit": "d" * 40},
        "zmjde": {"bytes": 1000, "rule_lines": 100, "commit": "e" * 40},
        "GuaZiVideoAds": {"bytes": 1000, "entries": 10},
        "AlipayAdBlock": {"bytes": 3652, "entries": 30, "upstream_commit": "f" * 40},
        "Fliggy": {"bytes": 7134, "entries": 29, "upstream_commit": "b" * 40},
    }


def provenance(count=100):
    return {
        "summary": {"rewrite_output_entries": count, "script_output_entries": 0,
                    "rule_output_entries": 0},
        "rewrite": [{"sources": [{"source": "base"}], "output_line": "line"} for _ in range(count)],
        "script": [],
        "rule_events": [],
    }


def diff(added=0, removed=0, changed=0):
    return {"summary": {
        "rewrite": {"added": added, "removed": removed, "action_changed": changed},
        "script": {"added": 0, "removed": 0, "action_changed": 0},
        "rule": {"added": 0, "removed": 0, "action_changed": 0},
    }}


def migration_sources():
    current = sources()
    current["source_migrations"] = {
        "aoomee": {
            "status": "planned",
            "from": "https://github.com/ifflagged/Romeo",
            "to": "frozen snapshots + Romeo Jacob blocks + zmjde mirror",
        },
        "zmjde": {
            "status": "planned",
            "from": "https://github.com/ifflagged/Romeo",
            "to": "https://github.com/zmjde/loon-plugins",
        },
    }
    return current


def action_diff(rows):
    return {
        "summary": {
            "rewrite": {"added": 0, "removed": 0, "action_changed": len(rows)},
            "script": {"added": 0, "removed": 0, "action_changed": 0},
            "rule": {"added": 0, "removed": 0, "action_changed": 0},
        },
        "sections": {"rewrite": {"action_changed": rows}},
    }


def action_row(source):
    return {
        "before": {"sources": [source]},
        "after": {"sources": [source]},
    }


class SourceHealthGuardTests(unittest.TestCase):
    def test_full_source_evidence_passes(self):
        report = build_health(sources(), sources(), provenance(), provenance(), diff())
        self.assertEqual(report["status"], "pass")
        self.assertTrue(report["deployment_allowed"])
        self.assertEqual(report["provenance_coverage"]["coverage_percent"], 100.0)

    def test_missing_source_blocks(self):
        current = sources()
        del current["aoomee"]
        with self.assertRaisesRegex(ValueError, "missing required sources"):
            build_health(sources(), current, provenance(), provenance(), diff())

    def test_missing_alipay_source_blocks(self):
        current = sources()
        del current["AlipayAdBlock"]
        with self.assertRaisesRegex(ValueError, "AlipayAdBlock"):
            build_health(sources(), current, provenance(), provenance(), diff())

    def test_alipay_source_has_revision_and_content_evidence(self):
        report = build_health(sources(), sources(), provenance(), provenance(), diff())
        evidence = report["source_scores"]["AlipayAdBlock"]["evidence"]
        self.assertEqual(evidence["revision_identity"], "present")
        self.assertEqual(evidence["content_volume"], "present_bytes_and_entries")

    def test_cloned_plugin_sources_use_rule_lines_without_bytes(self):
        current = sources()
        for name in ("thelongdarkorg", "aoomee", "zmjde"):
            current[name].pop("bytes")
        report = build_health(sources(), current, provenance(), provenance(), diff())
        self.assertTrue(report["deployment_allowed"])
        self.assertEqual(report["source_scores"]["aoomee"]["evidence"]["content_volume"],
                         "present_rule_lines")

    def test_unattributed_provenance_blocks(self):
        current = provenance()
        current["rewrite"][0]["sources"] = []
        report = build_health(sources(), sources(), provenance(), current, diff())
        self.assertFalse(report["deployment_allowed"])
        self.assertIn("source attribution", " ".join(report["blockers"]))

    def test_large_rule_removal_holds_deployment(self):
        report = build_health(sources(), sources(), provenance(), provenance(60),
                              diff(removed=30))
        self.assertEqual(report["status"], "hold")
        self.assertFalse(report["deployment_allowed"])

    def test_unclassified_post_transform_rule_removal_holds_deployment(self):
        current = provenance()
        current["summary"]["unclassified_removed_rule_entries"] = 1
        current["rule_events"] = [{
            "status": "excluded_post_merge_unclassified",
            "excluded_after_merge_line": "DOMAIN,impdsp.meituan.com,REJECT",
            "source": "aoomee",
            "source_file": "plugins/soul-new.lpx",
            "source_line_number": 18,
        }]
        report = build_health(sources(), sources(), provenance(), current, diff())
        self.assertEqual(report["status"], "hold")
        self.assertFalse(report["deployment_allowed"])
        self.assertEqual(report["unclassified_post_transform_rule_removals"], 1)
        self.assertTrue(any("unclassified post-transform Rule removal" in item
                            for item in report["blockers"]))

    def test_exact_reviewed_httpdns_and_subnet_removals_do_not_block_deployment(self):
        current = provenance()
        current["summary"]["unclassified_removed_rule_entries"] = 4
        current["rule_events"] = [
            {
                "status": "excluded_post_merge_unclassified",
                "excluded_after_merge_line": "DOMAIN-KEYWORD,httpdns,REJECT",
                "source": "zmjde",
            },
            {
                "status": "excluded_post_merge_unclassified",
                "excluded_after_merge_line": "DOMAIN-KEYWORD,httpsdns,REJECT",
                "source": "zmjde",
            },
            {
                "status": "excluded_post_merge_unclassified",
                "excluded_after_merge_line": "IP-CIDR,203.107.1.0/24,REJECT,no-resolve",
                "source": "zmjde",
                "source_file": "Modules/Loon/Kelee/Official/Block_HTTPDNS.lpx",
            },
            {
                "status": "excluded_post_merge_unclassified",
                "excluded_after_merge_line": "IP-CIDR,121.5.84.85/32,REJECT,no-resolve",
                "source": "aoomee",
                "source_file": "plugins/pdd-filter.lpx",
            },
        ]
        report = build_health(sources(), sources(), provenance(), current, diff())
        self.assertTrue(report["deployment_allowed"])
        self.assertEqual(report["reviewed_post_transform_rule_exclusions"], 4)
        self.assertEqual(report["unclassified_post_transform_rule_removals"], 0)

    def test_archived_pdd_ip_reject_inventory_is_exact_and_narrow(self):
        self.assertEqual(len([
            line for line in REVIEWED_POST_MERGE_RULE_EXCLUSIONS
            if line.startswith("IP-CIDR,")
            and line != "IP-CIDR,203.107.1.0/24,REJECT,no-resolve"
        ]), 87)
        self.assertIn("IP-CIDR,121.5.84.85/32,REJECT,no-resolve",
                      REVIEWED_POST_MERGE_RULE_EXCLUSIONS)
        self.assertNotIn("IP-CIDR,121.5.84.85/31,REJECT,no-resolve",
                         REVIEWED_POST_MERGE_RULE_EXCLUSIONS)

    def test_nearby_but_unreviewed_httpdns_subnet_removal_still_blocks(self):
        current = provenance()
        current["summary"]["unclassified_removed_rule_entries"] = 1
        current["rule_events"] = [{
            "status": "excluded_post_merge_unclassified",
            "excluded_after_merge_line": "IP-CIDR,203.107.1.0/23,REJECT,no-resolve",
            "source": "zmjde",
        }]
        report = build_health(sources(), sources(), provenance(), current, diff())
        self.assertFalse(report["deployment_allowed"])
        self.assertEqual(report["reviewed_post_transform_rule_exclusions"], 0)
        self.assertEqual(report["unclassified_post_transform_rule_removals"], 1)

    def test_similar_but_unreviewed_httpdns_rule_removal_still_blocks(self):
        current = provenance()
        current["summary"]["unclassified_removed_rule_entries"] = 1
        current["rule_events"] = [{
            "status": "excluded_post_merge_unclassified",
            "excluded_after_merge_line": "DOMAIN-KEYWORD,httpdns-extra,REJECT",
            "source": "zmjde",
        }]
        report = build_health(sources(), sources(), provenance(), current, diff())
        self.assertFalse(report["deployment_allowed"])
        self.assertEqual(report["reviewed_post_transform_rule_exclusions"], 0)
        self.assertEqual(report["unclassified_post_transform_rule_removals"], 1)

    def test_unclassified_rule_removal_summary_mismatch_holds_deployment(self):
        current = provenance()
        current["summary"]["unclassified_removed_rule_entries"] = 0
        current["rule_events"] = [{
            "status": "excluded_post_merge_unclassified",
            "excluded_after_merge_line": "DOMAIN,old.example,REJECT",
        }]
        report = build_health(sources(), sources(), provenance(), current, diff())
        self.assertFalse(report["deployment_allowed"])
        self.assertTrue(any("summary disagrees" in item for item in report["blockers"]))

    def test_action_change_spike_holds_deployment(self):
        report = build_health(sources(), sources(), provenance(), provenance(),
                              diff(changed=11))
        self.assertFalse(report["deployment_allowed"])

    def test_declared_source_migration_exempts_only_attributed_action_changes(self):
        rows = [action_row("zmjde") for _ in range(11)]
        report = build_health(
            sources(), migration_sources(), provenance(), provenance(), action_diff(rows)
        )
        self.assertTrue(report["deployment_allowed"])
        self.assertEqual(report["declared_source_migrations"], ["aoomee", "zmjde"])
        section = report["section_changes"]["rewrite"]
        self.assertEqual(section["migration_action_changed_exempted"], 11)
        self.assertEqual(section["non_migration_action_changed"], 0)

    def test_unrelated_action_changes_remain_blocked_during_migration(self):
        rows = [action_row("zmjde") for _ in range(11)]
        rows += [action_row("thelongdarkorg") for _ in range(11)]
        report = build_health(
            sources(), migration_sources(), provenance(), provenance(), action_diff(rows)
        )
        self.assertFalse(report["deployment_allowed"])
        section = report["section_changes"]["rewrite"]
        self.assertEqual(section["migration_action_changed_exempted"], 11)
        self.assertEqual(section["non_migration_action_changed"], 11)

    def test_mixed_source_action_changes_are_not_exempted(self):
        row = {
            "before": {"sources": ["zmjde", "thelongdarkorg"]},
            "after": {"sources": ["zmjde", "thelongdarkorg"]},
        }
        report = build_health(
            sources(), migration_sources(), provenance(), provenance(),
            action_diff([row for _ in range(11)]),
        )
        self.assertFalse(report["deployment_allowed"])
        self.assertEqual(report["section_changes"]["rewrite"]["migration_action_changed_exempted"], 0)

    def test_invalid_migration_declaration_does_not_exempt_changes(self):
        current = migration_sources()
        current["source_migrations"]["zmjde"]["from"] = "https://example.invalid/other"
        rows = [action_row("zmjde") for _ in range(11)]
        report = build_health(
            sources(), current, provenance(), provenance(), action_diff(rows)
        )
        self.assertFalse(report["deployment_allowed"])
        self.assertEqual(report["declared_source_migrations"], ["aoomee"])

    def test_addition_spike_is_review_not_automatic_hold(self):
        report = build_health(sources(), sources(), provenance(), provenance(),
                              diff(added=110))
        self.assertEqual(report["status"], "review")
        self.assertTrue(report["deployment_allowed"])

    def test_coverage_counts_included_rule_events_only(self):
        p = provenance()
        p["rule_events"] = [{"status": "included", "source": "filter"},
                            {"status": "duplicate"}]
        self.assertEqual(provenance_coverage(p)["entries"], 101)


if __name__ == "__main__":
    unittest.main()
