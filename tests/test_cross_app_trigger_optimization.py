#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from optimize_cross_app_triggers import (
    AMAP_CANONICAL_RULE, AMAP_NATIVE_JQ_PATHS, AMAP_YOUTUBE_MARKER,
    MEITUAN_MARKER, PDD_MARKER, PDD_RULE, PDD_DEDUP_MARKER, PDD_LEGACY_NARROW_RULE, optimize, validate_amap_ownership,
)
from apply_local_overrides import MEITUAN_IMAGE_TRIGGER, MEITUAN_CANONICAL_TRIGGER

SCRIPT = "https://raw.githubusercontent.com/ifflagged/Romeo/1a724bb3c7ae08b3852a9ab94210d7f7fcb2e3a7/Modules/JavaScript/ZenmoFeiShi/MT/ZenmoFeiShi_MT.js"
ISHOWSHU = "https://raw.githubusercontent.com/ifflagged/Romeo/1a724bb3c7ae08b3852a9ab94210d7f7fcb2e3a7/Modules/JavaScript/ishowshu/amap/ishowshu_amap.js"
RUCU6 = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/sources/amap/rucu6_amap.js"
AMAP_LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/amap/amap.js"
YOUTUBE_RSTORE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/youtube.js"
YOUTUBE_ENHANCED = "https://raw.githubusercontent.com/devchristian1337/loon-plugins/refs/heads/main/Scripts/YouTube/response.min.js"

def fixture():
    legacy = []
    for i in range(8):
        legacy.append('response if ${url} ~= /^https:\\/\\/api%d\\.meituan\\.com\\/path/i then script("%s") with tag="MT", timeout=60, requires_body=true' % (i, SCRIPT))
    amap_local = [
        r'http-response ^https?:\/\/m\d\.amap\.com\/ws\/aos\/perception\/publicTravel\/beforeNavi\? script-path=' + AMAP_LOCAL,
        r'http-response ^https?:\/\/m\d\.amap\.com\/ws\/bus\/plan\/integrate\? script-path=' + AMAP_LOCAL,
        r'http-response ^https?:\/\/m\d\.amap\.com\/ws\/shield\/search_poi\/homepage script-path=' + AMAP_LOCAL,
        r'http-response ^https?:\/\/m\d\.amap\.com\/ws\/shield\/dsp\/profile\/index\/nodefaasv\d\? script-path=' + AMAP_LOCAL,
        r'http-response ^https?:\/\/m\d\.amap\.com\/ws\/shield\/search\/nearbyrec_smart\? script-path=' + AMAP_LOCAL,
        r'http-response ^https?:\/\/m\d-zb\.amap\.com\/ws\/promotion-web\/resource script-path=' + AMAP_LOCAL,
        r'http-response ^https?:\/\/m\d-zb\.amap\.com\/ws\/sharedtrip\/taxi\/order_detail_car_tips\? script-path=' + AMAP_LOCAL,
    ]
    ishowshu_paths = ["search_bff/hotword", "search_poi/homepage", "nodefaasv3",
                      "boss/(?:car/order/content_info|order_web/friendly_information)",
                      "sharedtrip/taxi/order_detail_car_tips"]
    ishowshu = [
        'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/%s/i then script("%s") with tag="amap", requires_body=true' % (p, ISHOWSHU)
        for p in ishowshu_paths
    ]
    rucu6_paths = [
        "c3frontend/(?:af-hotel|af-launch|af-nearby)",
        "perception/drive/(?:routeInfo|routePlan)",
        "shield/search_poi/(?:mps|search/sp|sug|tips_operation_location)",
        "faas/amap-navigation/(?:card-service-plan-home|main-page)",
        "shield/frogserver/aocs/updatable/1",
        "shield/search/nearbyrec_smart",
        "valueadded/alimama/splash_screen",
        "boss/(?:car/order/content_info|order_web/friendly_information)",
        "promotion-web/resource",
        "shield/search/(?:common/coupon/info|poi/detail)",
    ]
    rucu6 = [
        'response if ${url} ~= /^https:\\/\\/m5(?:-zb)?\\.amap\\.com\\/ws\\/%s/i then script("%s") with tag="rucu6", requires_body=true' % (p, RUCU6)
        for p in rucu6_paths
    ]
    rewrite = [
        r'request if ${url} ~= /^https:\/\/t-dsp\.pinduoduo\.com\/dspcb\/i\/mrk_/i then reject(404)',
        r'request if ${url} ~= /^https:\/\/images\.pinduoduo\.com\/mrk\//i then reject(404)',
        r'request if ${url} ~= /^https:\/\/images\.pinduoduo\.com\/marketing_api\//i then reject(404)',
        PDD_LEGACY_NARROW_RULE,
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/aos\/perception\/publicTravel\/beforeNavi\?/i then response.json.jq("clean")',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/bus\/plan\/integrate\?/i then response.json.jq("clean")',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/shield\/search_poi\/homepage\?/i then response.json.delete("history_tags")',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/shield\/dsp\/profile\/index\/nodefaasv3\?/i then response.json.jq("profile cleanup")',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/shield\/search_bff\/hotword\?/i then response.json.jq("hotword cleanup")',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/shield\/search_business\/process\/marketingOperationStructured\?/i then response.json.delete("data.tipsOperationLocation")',
        r'response if ${url} ~= /^https:\/\/m5-zb\.amap\.com\/ws\/sharedtrip\/taxi\/order_detail_car_tips\?/i then response.json.delete("data.carTips.data.popupInfo")',
    ]
    scripts = legacy + [
        MEITUAN_IMAGE_TRIGGER,
        MEITUAN_CANONICAL_TRIGGER,
    ] + amap_local + ishowshu + rucu6 + [
        r'http-response ^https?:\/\/youtubei\.googleapis\.com\/(youtubei\/v\d\/(browse|next|player|search|reel\/reel_watch_sequence|get_watch))(\?(.*))?$ script-path=' + YOUTUBE_RSTORE + ',tag=YOUTUBE,requires-body=true,binary-body-mode=true',
        r'http-response ^https:\/\/youtubei\.googleapis\.com\/youtubei\/v1\/(browse|next|search)(\?[^#]*)?$ script-path=' + YOUTUBE_ENHANCED,
        r'http-response ^https:\/\/youtubei\.googleapis\.com\/youtubei\/v1\/(player|get_watch)(\?[^#]*)?$ script-path=' + YOUTUBE_ENHANCED,
    ]
    return "[Rewrite]\n" + "\n".join(rewrite) + "\n[Script]\n" + "\n".join(scripts) + "\n"


class CrossAppTriggerTests(unittest.TestCase):
    def assert_meituan_split_handlers(self, result):
        self.assertEqual(result.count(MEITUAN_IMAGE_TRIGGER), 1)
        self.assertEqual(result.count(MEITUAN_CANONICAL_TRIGGER), 1)
        self.assertNotIn("requires-body", MEITUAN_IMAGE_TRIGGER)
        self.assertNotIn("requires_body", MEITUAN_IMAGE_TRIGGER)
        self.assertIn("requires-body=true", MEITUAN_CANONICAL_TRIGGER)
        self.assertLess(result.index(MEITUAN_IMAGE_TRIGGER), result.index(MEITUAN_CANONICAL_TRIGGER))

    def test_meituan_eight_triggers_removed_only_with_two_staged_canonical_handlers(self):
        source = fixture()
        result, _, _ = optimize(source)
        self.assertEqual(result.count(MEITUAN_MARKER), 1)
        self.assertEqual(result.count(SCRIPT), 0)
        self.assert_meituan_split_handlers(result)

    def test_meituan_upstream_removed_legacy_triggers_keeps_two_canonical_handlers(self):
        source = "\n".join(
            line for line in fixture().splitlines()
            if SCRIPT not in line
        ) + "\\n"
        result, _, _ = optimize(source)
        self.assertEqual(result.count(MEITUAN_MARKER), 1)
        self.assert_meituan_split_handlers(result)
        self.assertEqual(result.count(SCRIPT), 0)
        self.assertEqual(optimize(result)[0], result)

    def test_meituan_partial_legacy_inventory_still_fails_closed(self):
        lines = fixture().splitlines()
        legacy = [line for line in lines if SCRIPT in line]
        self.assertEqual(len(legacy), 8)
        source = "\n".join(line for line in lines if line != legacy[0]) + "\n"
        with self.assertRaisesRegex(ValueError, "either 8 legacy Meituan triggers or none"):
            optimize(source)

    def test_meituan_drift_fails_closed(self):
        source = fixture().replace('tag="MT"', 'tag="OTHER"', 1)
        with self.assertRaisesRegex(ValueError, "either 8 legacy Meituan triggers or none"):
            optimize(source)

    def test_missing_canonical_meituan_handler_fails_closed(self):
        source = fixture().replace("tag=MEITUAN-API", "tag=MEITUAN-OTHER")
        with self.assertRaisesRegex(ValueError, "canonical split Meituan"):
            optimize(source)

    def test_meituan_partial_canonical_set_fails_closed(self):
        source = fixture().replace(MEITUAN_IMAGE_TRIGGER + "\n", "")
        with self.assertRaisesRegex(ValueError, "canonical split Meituan"):
            optimize(source)

    def test_pinduoduo_mrk_rules_merge_to_one_matcher(self):
        result, _, _ = optimize(fixture())
        self.assertEqual(result.count(PDD_MARKER), 1)
        self.assertEqual(result.count(PDD_DEDUP_MARKER), 1)
        self.assertEqual(result.count(PDD_RULE), 1)
        self.assertNotIn(PDD_LEGACY_NARROW_RULE, result)
        self.assertNotIn("dspcb", result.split("[Script]", 1)[0].replace(PDD_RULE, ""))

    def test_idempotence(self):
        result, _, _ = optimize(fixture())
        self.assertEqual(optimize(result)[0], result)

    def test_meituan_drift_fails_closed(self):
        source = fixture().replace('tag="MT"', 'tag="OTHER"', 1)
        with self.assertRaisesRegex(ValueError, "either 8 legacy Meituan triggers or none"):
            optimize(source)

    def test_missing_canonical_meituan_api_handler_fails_closed(self):
        source = fixture().replace("tag=MEITUAN-API", "tag=MEITUAN-OTHER")
        with self.assertRaisesRegex(ValueError, "canonical split Meituan"):
            optimize(source)



    def test_amap_three_sources_consolidate_to_one_canonical_handler(self):
        result, _, _ = optimize(fixture())
        self.assertEqual(result.count(AMAP_YOUTUBE_MARKER), 1)
        self.assertEqual(result.count(AMAP_CANONICAL_RULE), 1)
        self.assertNotIn("ishowshu_amap.js", result)
        self.assertNotIn("rucu6_amap.js", result)
        self.assertEqual(result.count("scripts/amap/amap.js"), 1)
        lines = result.splitlines()
        for path in AMAP_NATIVE_JQ_PATHS:
            self.assertFalse(any(line.startswith("response if ") and path in line and "response.json" in line for line in lines))
        self.assertEqual(sum(line.startswith("response if ") and "beforeNavi" in line and "response.json.jq" in line for line in lines), 1)
        self.assertEqual(sum(line.startswith("response if ") and "bus" in line and "plan" in line and "response.json.jq" in line for line in lines), 1)
        self.assertIn("bus", AMAP_CANONICAL_RULE)
        self.assertIn("integrate", AMAP_CANONICAL_RULE)
        self.assertEqual(optimize(result)[0], result)

    def test_amap_source_inventory_drift_fails_closed(self):
        source = fixture().replace("rucu6_amap.js", "changed_amap.js", 1)
        with self.assertRaisesRegex(ValueError, "three-source script inventory changed"):
            optimize(source)

    def test_amap_native_rule_inventory_required(self):
        source = "\n".join(
            line for line in fixture().splitlines()
            if not ("search_poi" in line and "homepage" in line and "response.json" in line)
        ) + "\n"
        with self.assertRaisesRegex(ValueError, "native JSON owner inventory changed"):
            optimize(source)

    def test_youtube_enhanced_owners_required(self):
        source = fixture().replace("Scripts/YouTube/response.min.js", "Scripts/YouTube/other.js", 1)
        with self.assertRaisesRegex(ValueError, "YouTube v1 enhanced"):
            optimize(source)

    def test_amap_canonical_handler_must_be_single_processor(self):
        result, _, _ = optimize(fixture())
        bad = result.replace(AMAP_CANONICAL_RULE, AMAP_CANONICAL_RULE + ' script("https://example.com/second.js")')
        with self.assertRaisesRegex(ValueError, "single canonical processor"):
            validate_amap_ownership(bad)


if __name__ == "__main__":
    unittest.main()
