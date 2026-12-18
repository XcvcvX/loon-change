#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for Pinduoduo order and request matcher optimization."""
import re
import unittest
from pathlib import Path

from optimize_pinduoduo import (
    MARKER, ORDER_RULE, QUERY_MATCHER_MARKER, SHIPPING_RULE,
    QUERY_ENDPOINT_MARKER, QUERY_ENDPOINT_RULE, QUERY_ENDPOINT_LEGACY_RULES,
    MRK_MATCHER_MARKER, MRK_DEDUP_MARKER, MRK_BROAD_RULE, MRK_NARROW_RULE,
    optimize_plugin,
)

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "allAdRewrite.plugin"
PDD_PATHS = (
    "/api/zaire_biz/chat/resource/get_list_data",
    "/api/caterham/v3/query/new_chat_group",
    "/api/alexa/goods/back_up",
    "/api/caterham/v3/query/personal",
    "/api/caterham/v3/query/my_order_group",
    "/api/caterham/v3/query/likes",
)


def request_rules(path):
    escaped = path.replace("/", r"\/")
    broad = "request if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com" + escaped + "/i then reject_dict(200)"
    narrow = broad.replace("/i then", r"\?/i then")
    return broad, narrow


class PinduoduoOrderOptimizationTests(unittest.TestCase):
    def fixture(self):
        rules = []
        for path in PDD_PATHS:
            broad, narrow = request_rules(path)
            rules.extend((broad, narrow))
        rules.append(r"^https?:\\/\\/api\\.pinduoduo\\.com\\/search_hotquery reject-dict")
        return ("[Rewrite]\n" + SHIPPING_RULE + "\n" + ORDER_RULE + "\n"
                + MRK_MATCHER_MARKER + "\n" + MRK_BROAD_RULE + "\n" + MRK_NARROW_RULE + "\n"
                + "\n".join(rules) + "\n[MITM]\nhostname = api.pinduoduo.com\n")

    def test_order_response_cleanup(self):
        result = optimize_plugin(self.fixture())
        self.assertEqual(result.count(MARKER), 1)
        self.assertNotIn(SHIPPING_RULE, result)
        self.assertEqual(result.count(ORDER_RULE), 1)

    def test_shipping_response_matches_one_json_handler(self):
        result = optimize_plugin(self.fixture())
        url = "https://api.pinduoduo.com/order/12345-67890/shipping?source=app"
        handlers = []
        for line in result.splitlines():
            if line.startswith("response if "):
                pattern = line.split("~= /", 1)[1].split("/i then", 1)[0]
                if re.search(pattern, url, re.I):
                    handlers.append(line)
        self.assertEqual(handlers, [ORDER_RULE])

    def test_query_rules_preserve_query_url_coverage(self):
        result = optimize_plugin(self.fixture())
        self.assertEqual(result.count(QUERY_MATCHER_MARKER), 1)
        self.assertEqual(result.count(QUERY_ENDPOINT_MARKER), 1)
        self.assertEqual(result.count(QUERY_ENDPOINT_RULE), 1)
        for broad in QUERY_ENDPOINT_LEGACY_RULES:
            self.assertNotIn(broad, result)
        for path in PDD_PATHS:
            _, narrow = request_rules(path)
            self.assertNotIn(narrow, result)
            for suffix in ("", "?x=1", "/extra"):
                self.assertTrue(
                    re.search(
                        QUERY_ENDPOINT_RULE.split("~= /", 1)[1].split("/i then", 1)[0],
                        "https://api.pinduoduo.com" + path + suffix,
                        re.I,
                    ),
                    path + suffix,
                )

    def test_combined_query_matcher_is_equivalent_to_six_legacy_rules(self):
        combined = QUERY_ENDPOINT_RULE.split("~= /", 1)[1].split("/i then", 1)[0]
        self.assertLessEqual(len(combined), 240)
        old_patterns = [
            re.compile(rule.split("~= /", 1)[1].split("/i then", 1)[0], re.I)
            for rule in QUERY_ENDPOINT_LEGACY_RULES
        ]
        combined_pattern = re.compile(combined, re.I)
        urls = []
        for path in PDD_PATHS:
            urls.extend((
                "https://api.pinduoduo.com" + path,
                "https://api.pinduoduo.com" + path + "?source=app",
                "https://api.pinduoduo.com" + path + "/tail",
            ))
        urls.extend((
            "http://api.pinduoduo.com/search_hotquery?x=1",
            "https://other.example.com/search_hotquery?x=1",
            "https://evil-api.pinduoduo.com/search_hotquery?x=1",
            "https://api.pinduoduo.com/api/caterham/v3/query/not_in_inventory?x=1",
            "https://api.pinduoduo.com/api/zaire_biz/chat/resource/not_listed?x=1",
        ))
        for url in urls:
            legacy_match = any(pattern.search(url) for pattern in old_patterns)
            combined_match = bool(combined_pattern.search(url))
            self.assertEqual(combined_match, legacy_match, url)

    def test_search_hotquery_remains_a_separate_http_https_matcher(self):
        result = optimize_plugin(self.fixture())
        standalone = r"^https?:\\/\\/api\\.pinduoduo\\.com\\/search_hotquery reject-dict"
        self.assertIn(standalone, result)
        combined = re.compile(QUERY_ENDPOINT_RULE.split("~= /", 1)[1].split("/i then", 1)[0], re.I)
        self.assertFalse(combined.search("http://api.pinduoduo.com/search_hotquery?x=1"))
        self.assertFalse(combined.search("https://api.pinduoduo.com/search_hotquery?x=1"))

    def test_mrk_matcher_consolidation_preserves_both_hosts_and_marketing_paths(self):
        result = optimize_plugin(self.fixture())
        self.assertEqual(result.count(MRK_MATCHER_MARKER), 1)
        self.assertEqual(result.count(MRK_DEDUP_MARKER), 1)
        self.assertEqual(result.count(MRK_BROAD_RULE), 1)
        self.assertNotIn(MRK_NARROW_RULE, result)
        pattern = MRK_BROAD_RULE.split("~= /", 1)[1].rsplit("/i then", 1)[0]
        for url in (
            "https://t-dsp.pinduoduo.com/dspcb/i/mrk_event?x=1",
            "https://images.pinduoduo.com/mrk/banner/a.jpg",
            "https://images.pinduoduo.com/marketing_api/a.jpg",
        ):
            self.assertTrue(re.search(pattern, url, re.I), url)
        self.assertEqual(optimize_plugin(result), result)

    def test_pre_cross_app_upstream_inventory_is_left_for_later_consolidation(self):
        lines = self.fixture().splitlines()
        lines = [line for line in lines if line not in (MRK_MATCHER_MARKER, MRK_BROAD_RULE, MRK_NARROW_RULE)]
        rewrite_index = lines.index("[Rewrite]") + 1
        upstream_rules = [
            r'request if ${url} ~= /^https:\/\/t-dsp\.pinduoduo\.com\/dspcb\/i\/mrk_/i then reject(404)',
            r'request if ${url} ~= /^https:\/\/images\.pinduoduo\.com\/mrk\//i then reject(404)',
            r'request if ${url} ~= /^https:\/\/images\.pinduoduo\.com\/marketing_api\//i then reject(404)',
            MRK_NARROW_RULE,
        ]
        lines[rewrite_index:rewrite_index] = upstream_rules
        source = "\n".join(lines) + "\n"
        result = optimize_plugin(source)
        self.assertNotIn(MRK_MATCHER_MARKER, result)
        self.assertNotIn(MRK_DEDUP_MARKER, result)
        self.assertIn(MRK_NARROW_RULE, result)
        for rule in upstream_rules[:3]:
            self.assertIn(rule, result)
    def test_unrelated_app_rules_are_untouched(self):
        unrelated = r"request if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/info_bff\/rankingCard\?/i then reject_dict(200)"
        result = optimize_plugin(self.fixture() + unrelated + "\n")
        self.assertIn(unrelated, result)

    def test_idempotence(self):
        result = optimize_plugin(self.fixture())
        self.assertEqual(optimize_plugin(result), result)

    def test_checked_in_plugin_snapshot(self):
        result = optimize_plugin(PLUGIN.read_text(encoding="utf-8"))
        self.assertEqual(result.count(MARKER), 1)
        self.assertEqual(result.count(QUERY_MATCHER_MARKER), 1)
        self.assertEqual(result.count(QUERY_ENDPOINT_MARKER), 1)
        self.assertEqual(result.count(QUERY_ENDPOINT_RULE), 1)
        for rule in QUERY_ENDPOINT_LEGACY_RULES:
            self.assertNotIn(rule, result)
        self.assertEqual(result.count(MRK_MATCHER_MARKER), 1)
        self.assertEqual(result.count(MRK_DEDUP_MARKER), 1)
        self.assertNotIn(MRK_NARROW_RULE, result)
        self.assertNotIn(SHIPPING_RULE, result)
        self.assertEqual(result.count(ORDER_RULE), 1)
        for path in PDD_PATHS:
            _, narrow = request_rules(path)
            self.assertNotIn(narrow, result)

    def test_unknown_inventory_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "rule inventory changed"):
            optimize_plugin("[Rewrite]\n" + ORDER_RULE + "\n")
        damaged = self.fixture().replace(SHIPPING_RULE, SHIPPING_RULE + "\n" + SHIPPING_RULE)
        with self.assertRaisesRegex(ValueError, "rule inventory changed"):
            optimize_plugin(damaged)
        missing = self.fixture().replace(request_rules(PDD_PATHS[0])[1] + "\n", "")
        with self.assertRaisesRegex(ValueError, "query matcher inventory changed"):
            optimize_plugin(missing)
        mrk_missing = self.fixture().replace(MRK_NARROW_RULE + "\n", "")
        with self.assertRaisesRegex(ValueError, "mrk matcher inventory changed"):
            optimize_plugin(mrk_missing)


if __name__ == "__main__":
    unittest.main()
