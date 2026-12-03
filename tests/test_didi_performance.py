import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from optimize_didi import (
    EXPECTED_FILTERS,
    DIDI_MODE_MARKER,
    DIDI_WALLET_PROPERTY_CACHE_MARKER,
    DIDI_HOMEPAGE_CORE_CACHE_MARKER,
    optimize_homepage_core_cached_references,
    optimize_wallet_nested_property_cache,
    DIDI_ROUTE_ARRAY_REFERENCE_CACHE_MARKER,
    optimize_route_array_reference_cache,
    DIDI_ROUTE_SCOPED_HELPER_MARKER,
    DIDI_CONSUMER_ROUTE_HELPER_MARKER,
    optimize_route_scoped_compaction_helper,
    LOCAL,
    MARKER,
    REMOTE,
    optimize_source,
    rewrite_plugin,
)

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts" / "didi" / "didi.js"
NODE = shutil.which("node")


class DidiOptimizerTests(unittest.TestCase):
    def fixture_source(self):
        lines = [
            "const url = $request.url;",
            "if (!$response.body) $done({});",
            "let obj = JSON.parse($response.body);",
        ]
        lines.extend([
            'obj.data.scene_list = obj.data.scene_list.filter(item => item.text !== "优惠商城");',
            'block.scene_ids = block.scene_ids.filter(id => id !== "scene_coupon_mall");',
            "    const keepNavIds = ['dache_anycar', 'driverservice', 'bike'];",
            "obj.data.order_cards.nav_list_card.data = obj.data.order_cards.nav_list_card.data.filter(item => keepNavIds.includes(item.nav_id));",
            "    const keepBottomNavIds = ['v6x_home', 'user_center'];",
            "obj.data.disorder_cards.bottom_nav_list.data = obj.data.disorder_cards.bottom_nav_list.data.filter(item => keepBottomNavIds.includes(item.id));",
            "  const excludedTitles = ['天天领福利', '金融服务', '更多服务', '企业服务', '安全中心'];",
            "",
        ])
        lines.extend([
            "if (obj.data && obj.data.cards) {",
            "    obj.data.cards = obj.data.cards.filter(card => !excludedTitles.includes(card.title));",
            "",
            "    obj.data.cards.forEach(card => {",
            "      if (card.tag === \"wallet\") {",
            "        if (card.items) {",
            "          card.items = card.items.filter(item => item.title === \"优惠券\");",
            "        }",
            "        if (card.card_type === 4 && card.bottom_items) {",
            "          card.bottom_items = card.bottom_items.filter(item =>",
            "              item.title === \"省钱套餐\" || item.title === \"天天神券\"",
            "          );",
            "        }",
            "      }",
            "    });",
            "}",
        ])
        lines.append("$done({body: JSON.stringify(obj)});")
        return "\n".join(lines) + "\n"

    def test_optimizer_converts_all_seven_filters_and_is_idempotent(self):
        original = self.fixture_source()
        result = optimize_source(original, "0123456789abcdef0123456789abcdef01234567")
        self.assertIn(MARKER, result)
        self.assertEqual(result.count("compactDidiByField(") - 1, EXPECTED_FILTERS)
        self.assertIn("function compactDidiByField(items, mode)", result)
        self.assertNotIn("item[field]", result)
        self.assertIsNone(re.search(r"\.filter\s*\(", result))
        self.assertNotIn("new Set(", result)
        self.assertNotIn("keepNavIds", result)
        self.assertNotIn("keepBottomNavIds", result)
        self.assertNotIn("excludedTitles", result)
        self.assertIn("if (!$response.body) {", result)
        self.assertIn("$done(modified ? {body: JSON.stringify(obj)} : {});", result)
        self.assertIn("if (write !== length) {", result)
        self.assertIn("modified = true;", result)
        self.assertIn("Didi pre-parse supported-route guard v1", result)
        self.assertLess(result.index("const shouldProcess"), result.index("JSON.parse($response.body)"))
        self.assertTrue(result.rstrip().endswith("}"))
        self.assertEqual(optimize_source(result), result)
        self.assertIn(DIDI_MODE_MARKER, result)
        self.assertEqual(result.count("for (let read = 0; read < length; read++)"), 7)
        self.assertIn(DIDI_WALLET_PROPERTY_CACHE_MARKER, result)
        self.assertIn("const walletItems = item.items;", result)
        self.assertIn("const walletBottomItems = item.bottom_items;", result)
        self.assertNotIn("Array.isArray(item.items)", result)
        self.assertNotIn("Array.isArray(item.bottom_items)", result)

    def test_homepage_core_optimizer_caches_nested_references_and_is_idempotent(self):
        source = '''if (isHomepageCore) {
  // 保留打车、代驾、青桔骑行
  if (responseData && responseData.order_cards && responseData.order_cards.nav_list_card && responseData.order_cards.nav_list_card.data) {
    compactDidiByField(responseData.order_cards.nav_list_card.data, "nav");
  }
  // 保留底部tap首页、我的
  if (responseData && responseData.disorder_cards && responseData.disorder_cards.bottom_nav_list && responseData.disorder_cards.bottom_nav_list.data) {
    compactDidiByField(responseData.disorder_cards.bottom_nav_list.data, "bottomNav");
  }
}'''
        result = optimize_homepage_core_cached_references(source)
        self.assertIn(DIDI_HOMEPAGE_CORE_CACHE_MARKER, result)
        self.assertIn("const navListData = navListCard?.data;", result)
        self.assertIn("const bottomNavData = bottomNavList?.data;", result)
        self.assertEqual(optimize_homepage_core_cached_references(result), result)
        damaged = result.replace("const navListData = navListCard?.data;", "const navListData = navListCard?.other;", 1)
        with self.assertRaisesRegex(ValueError, "reference cache structure is incomplete"):
            optimize_homepage_core_cached_references(damaged)

    def test_optimizer_fails_closed_when_upstream_filter_inventory_drifts(self):
        source = self.fixture_source().replace(
            'block.scene_ids = block.scene_ids.filter(id => id !== "scene_coupon_mall");',
            "block.scene_ids = block.scene_ids;",
        )
        with self.assertRaisesRegex(ValueError, "expected 7, got 6"):
            optimize_source(source)

    def test_wallet_property_cache_fails_closed_when_cached_reference_drifts(self):
        result = optimize_source(self.fixture_source(), "0123456789abcdef0123456789abcdef01234567")
        broken = result.replace("const walletItems = item.items;", "const walletItems = item.other_items;", 1)
        with self.assertRaisesRegex(ValueError, "wallet property-cache structure is incomplete"):
            optimize_source(broken)

    def test_plugin_migration_accepts_the_reviewed_two_or_four_trigger_inventory(self):
        for count in (2, 4):
            fixture = "[Script]\n" + "\n".join(
                "http-response ^https://didi%d.example/api script-path=%s,tag=DIDI-%d,requires-body=true"
                % (index, REMOTE, index)
                for index in range(count)
            ) + "\n[MITM]\nhostname = didi.example\n"
            migrated = rewrite_plugin(fixture)
            self.assertEqual(migrated.count(LOCAL), count)
            self.assertNotIn(REMOTE, migrated)
            self.assertEqual(rewrite_plugin(migrated), migrated)

    def test_plugin_migration_rejects_unreviewed_trigger_counts(self):
        fixture = "[Script]\n" + "\n".join(
            "http-response ^https://didi%d.example/api script-path=%s,tag=DIDI-%d,requires-body=true"
            % (index, REMOTE, index)
            for index in range(3)
        )
        with self.assertRaisesRegex(ValueError, "expected 2 retained or 4 full triggers"):
            rewrite_plugin(fixture)


@unittest.skipUnless(NODE, "Node.js is required for Didi response runtime tests")
class DidiRuntimeTests(unittest.TestCase):
    def run_script(self, url, body, disable_for_each=False, track_wallet_properties=False, track_response_data=False, track_homepage_properties=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace("// loon-change: Didi consumer-route compaction helper v1", "globalThis.__didiCompactorInitializations = (globalThis.__didiCompactorInitializations || 0) + 1;");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
let doneResult;
const context = {
  $request: { url: payload.url },
  $response: { body: payload.body === null ? "" : JSON.stringify(payload.body) },
  $done(value) { doneResult = value; },
  __parseCount: 0,
  __stringifyCount: 0,
  __didiCompactorInitializations: 0,
  __walletPropertyReads: { tag: 0, items: 0, card_type: 0, bottom_items: 0 },
  __responseDataReads: 0,
  __homepagePropertyReads: { order_cards: 0, nav_list_card: 0, nav_data: 0, disorder_cards: 0, bottom_nav_list: 0, bottom_nav_data: 0 },
  __trackHomepagePropertyReads: true,
  __captureHomepagePropertyReads: payload.trackHomepageProperties,
  __trackResponseDataReads: true,
  __trackWalletPropertyReads: true,
  __captureWalletPropertyReads: payload.trackWalletProperties,
  __captureResponseDataReads: payload.trackResponseData,
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(
  "const nativeParse = JSON.parse.bind(JSON); JSON.parse = function(value) { __parseCount++; const parsed = nativeParse(value); if (__captureResponseDataReads && parsed && Object.prototype.hasOwnProperty.call(parsed, 'data')) { let currentData = parsed.data; Object.defineProperty(parsed, 'data', { enumerable: true, configurable: true, get() { if (__trackResponseDataReads) __responseDataReads++; return currentData; }, set(value) { currentData = value; } }); } if (__captureHomepagePropertyReads && parsed?.data) { const data = parsed.data; for (const key of ['order_cards', 'disorder_cards']) { let current = data[key]; Object.defineProperty(data, key, { enumerable: true, configurable: true, get() { if (__trackHomepagePropertyReads) __homepagePropertyReads[key]++; return current; }, set(value) { current = value; } }); } const orderCards = data.order_cards; if (orderCards) { let current = orderCards.nav_list_card; Object.defineProperty(orderCards, 'nav_list_card', { enumerable: true, configurable: true, get() { if (__trackHomepagePropertyReads) __homepagePropertyReads.nav_list_card++; return current; }, set(value) { current = value; } }); if (current) { let nested = current.data; Object.defineProperty(current, 'data', { enumerable: true, configurable: true, get() { if (__trackHomepagePropertyReads) __homepagePropertyReads.nav_data++; return nested; }, set(value) { nested = value; } }); } } const disorderCards = data.disorder_cards; if (disorderCards) { let current = disorderCards.bottom_nav_list; Object.defineProperty(disorderCards, 'bottom_nav_list', { enumerable: true, configurable: true, get() { if (__trackHomepagePropertyReads) __homepagePropertyReads.bottom_nav_list++; return current; }, set(value) { current = value; } }); if (current) { let nested = current.data; Object.defineProperty(current, 'data', { enumerable: true, configurable: true, get() { if (__trackHomepagePropertyReads) __homepagePropertyReads.bottom_nav_data++; return nested; }, set(value) { nested = value; } }); } } } __homepagePropertyReads.order_cards = 0; __homepagePropertyReads.disorder_cards = 0; if (__captureWalletPropertyReads) { const wallet = parsed?.data?.cards?.[0]; if (wallet && wallet.tag === 'wallet') { for (const key of ['tag', 'items', 'card_type', 'bottom_items']) { let current = wallet[key]; Object.defineProperty(wallet, key, { enumerable: true, configurable: true, get() { if (__trackWalletPropertyReads) __walletPropertyReads[key]++; return current; }, set(value) { current = value; } }); } } } __responseDataReads = 0; __homepagePropertyReads.order_cards = 0; __homepagePropertyReads.disorder_cards = 0; return parsed; }; const nativeStringify = JSON.stringify.bind(JSON); JSON.stringify = function(value) { __stringifyCount++; const tracking = __trackWalletPropertyReads; const dataTracking = __trackResponseDataReads; __trackWalletPropertyReads = false; __trackResponseDataReads = false; __trackHomepagePropertyReads = false; try { return nativeStringify(value); } finally { __trackWalletPropertyReads = tracking; __trackResponseDataReads = dataTracking; __trackHomepagePropertyReads = true; } }; Array.prototype.filter = function() { throw new Error('allocating Array.filter remains'); };",
  context
);
if (payload.disableForEach) {
  vm.runInContext("Array.prototype.forEach = function() { throw new Error('second user-center traversal remains'); };", context);
}
vm.runInContext(source, context, { timeout: 5000 });
if (payload.body === null) {
  if (!doneResult || Object.keys(doneResult).length !== 0) throw new Error("empty body did not complete cleanly");
  process.stdout.write(JSON.stringify({ parseCount: context.__parseCount, stringifyCount: context.__stringifyCount, responseDataReads: context.__responseDataReads, helperInitializations: context.__didiCompactorInitializations, empty: true }));
} else if (!doneResult || typeof doneResult.body !== "string") {
  process.stdout.write(JSON.stringify({ parseCount: context.__parseCount, stringifyCount: context.__stringifyCount, responseDataReads: context.__responseDataReads, helperInitializations: context.__didiCompactorInitializations, passThrough: true }));
} else {
  process.stdout.write(JSON.stringify({ parseCount: context.__parseCount, stringifyCount: context.__stringifyCount, responseDataReads: context.__responseDataReads, helperInitializations: context.__didiCompactorInitializations, walletPropertyReads: context.__walletPropertyReads, homepagePropertyReads: context.__homepagePropertyReads, output: JSON.parse(doneResult.body) }));
}
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body, "trackWalletProperties": track_wallet_properties, "trackResponseData": track_response_data, "trackHomepageProperties": track_homepage_properties}),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return json.loads(completed.stdout)

    def test_usercenter_wallet_fields_are_compacted_during_the_card_pass(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertNotIn("obj.data.cards.forEach", source)
        self.assertIn("const userCenterCards = responseData?.cards;", source)
        self.assertIn('compactDidiByField(userCenterCards, "card");', source)
        self.assertIn('compactDidiByField(walletItems, "walletItem")', source)
        self.assertIn('compactDidiByField(walletBottomItems, "walletBottom")', source)
        self.assertNotIn('compactDidiByField(item.items, "walletItem")', source)
        self.assertNotIn('compactDidiByField(item.bottom_items, "walletBottom")', source)
        self.assertNotIn("new Set(", source)
        self.assertNotIn("=>", source)
        self.assertNotIn("excludedTitles", source)

    def test_mode_dispatch_is_hoisted_outside_each_compaction_loop(self):
        source = SOURCE.read_text(encoding="utf-8")
        start = source.index(DIDI_MODE_MARKER)
        end = source.index("let obj = JSON.parse($response.body);", start)
        helper = source[start:end].rstrip()
        modes = ("scene", "sceneId", "nav", "bottomNav", "walletItem", "walletBottom", "card")
        self.assertEqual(helper.count('mode === "'), len(modes))
        self.assertEqual(helper.count("for (let read = 0; read < length; read++)"), len(modes))
        for index, mode in enumerate(modes):
            selector = ('if (mode === "' if index == 0 else 'else if (mode === "') + mode + '") {'
            branch_start = helper.index(selector)
            next_candidates = [
                helper.find('  } else if (mode === "', branch_start + len(selector)),
                helper.find("  } else {", branch_start + len(selector)),
            ]
            next_candidates = [value for value in next_candidates if value >= 0]
            branch_end = min(next_candidates) if next_candidates else len(helper)
            branch = helper[branch_start:branch_end]
            loop_start = branch.index("for (let read = 0; read < length; read++)")
            self.assertNotIn("mode ===", branch[loop_start:])
        self.assertNotIn(".filter(", helper)
        self.assertNotIn(".forEach(", helper)



    def test_optimizer_cli_loads_all_postprocessing_transforms(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "didi.js"
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT.parent / "tools" / "optimize_didi.py"),
                    "--source",
                    str(SOURCE),
                    "--output",
                    str(output),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(output.read_text(encoding="utf-8"), SOURCE.read_text(encoding="utf-8"))

    def test_compaction_helper_is_scoped_only_to_consumer_routes(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(DIDI_ROUTE_SCOPED_HELPER_MARKER, source)
        self.assertIn(DIDI_CONSUMER_ROUTE_HELPER_MARKER, source)
        empty_guard = source.index("if (!$response.body)")
        route_guard = source.index("if (!shouldProcess)")
        route_marker = source.index(DIDI_ROUTE_SCOPED_HELPER_MARKER)
        binding = source.index("let compactDidiByField;")
        condition = source.index("if (isSceneList || isHomepageCore || isUserCenter) {")
        consumer_marker = source.index(DIDI_CONSUMER_ROUTE_HELPER_MARKER)
        helper = source.index(DIDI_MODE_MARKER)
        assignment = source.index("compactDidiByField = function compactDidiByField(items, mode)")
        parse = source.index("let obj = JSON.parse($response.body);")
        route_else = source.index("} else {", route_guard)
        self.assertLess(empty_guard, route_guard)
        self.assertLess(route_guard, route_else)
        self.assertLess(route_else, route_marker)
        self.assertLess(route_marker, binding)
        self.assertLess(binding, condition)
        self.assertLess(condition, consumer_marker)
        self.assertLess(consumer_marker, helper)
        self.assertLess(helper, assignment)
        self.assertLess(assignment, parse)
        self.assertNotRegex(source, r"(?m)^\s*function compactDidiByField\(items, mode\)")
        self.assertNotIn("isInfoList", source[condition:consumer_marker])
        self.assertEqual(optimize_route_scoped_compaction_helper(source), source)
        missing_marker = source.replace(DIDI_CONSUMER_ROUTE_HELPER_MARKER, "// removed consumer-scope marker", 1)
        with self.assertRaisesRegex(ValueError, "consumer-route helper marker is missing"):
            optimize_route_scoped_compaction_helper(missing_marker)

        # Recreate the previous supported-route-scoped declaration layout.
        helper_line_start = source.rfind("\n", 0, helper) + 1
        helper_block = source[helper_line_start:parse].rstrip().rsplit("\n", 1)[0]
        legacy_lines = []
        for line in helper_block.splitlines():
            legacy_lines.append(line[2:] if line.startswith("    ") else line)
        legacy_block = "\n".join(legacy_lines)
        legacy_block = legacy_block.replace(
            "compactDidiByField = function compactDidiByField(items, mode) {",
            "function compactDidiByField(items, mode) {",
            1,
        )
        if not legacy_block.endswith("  };"):
            self.fail("scoped helper expression closing anchor changed")
        legacy_block = legacy_block[:-4] + "  }"
        binding_line_start = source.rfind("\n", 0, binding) + 1
        parse_line_start = source.rfind("\n", 0, parse) + 1
        old_scoped = source[:binding_line_start] + legacy_block + "\n" + source[parse_line_start:]
        migrated_scoped = optimize_route_scoped_compaction_helper(old_scoped)
        normalize_lines = lambda value: [line.rstrip() for line in value.splitlines()]
        self.assertEqual(normalize_lines(migrated_scoped), normalize_lines(source))
        self.assertEqual(optimize_route_scoped_compaction_helper(migrated_scoped), migrated_scoped)

        # Also migrate the historical top-level function-declaration layout.
        old_marker = old_scoped.index(DIDI_ROUTE_SCOPED_HELPER_MARKER)
        old_marker_line_start = old_scoped.rfind("\n", 0, old_marker) + 1
        old_mode = old_scoped.index(DIDI_MODE_MARKER)
        old_mode_line_start = old_scoped.rfind("\n", 0, old_mode) + 1
        old_parse = old_scoped.index("let obj = JSON.parse($response.body);", old_mode)
        old_parse_line_start = old_scoped.rfind("\n", 0, old_parse) + 1
        global_block = old_scoped[old_mode_line_start:old_parse_line_start].rstrip()
        global_block = "\n".join(
            line[2:] if line.startswith("  ") else line
            for line in global_block.splitlines()
        )
        without_helper = old_scoped[:old_marker_line_start] + old_scoped[old_parse_line_start:]
        empty_guard = without_helper.index("if (!$response.body)")
        legacy = without_helper[:empty_guard] + global_block + "\n\n" + without_helper[empty_guard:]
        migrated_legacy = optimize_route_scoped_compaction_helper(legacy)
        self.assertEqual(normalize_lines(migrated_legacy), normalize_lines(source))
        self.assertEqual(optimize_route_scoped_compaction_helper(migrated_legacy), migrated_legacy)

        broken = source.replace(
            "compactDidiByField = function compactDidiByField(items, mode)",
            "compactDidiByField = function compactDidiByField(items, selector)",
            1,
        )
        with self.assertRaisesRegex(ValueError, "helper inventory changed"):
            optimize_route_scoped_compaction_helper(broken)

    def test_compactor_is_not_initialized_for_info_list_route(self):
        info_url = "https://api.udache.com/ota/na/yuantu/infoList"
        info_body = {"data": {"disorder_cards": {"top_banner_card": {"data": [
            {"T": "yuentu_top_banner"}, {"T": "keep"}
        ]}}}}
        result = self.run_script(info_url, info_body)
        self.assertEqual(result["helperInitializations"], 0)
        self.assertEqual(
            result["output"]["data"]["disorder_cards"]["top_banner_card"]["data"],
            [{"T": "keep"}],
        )
        consumer_routes = [
            ("https://api.udache.com/gulfstream/pre-sale/v1/other/pGetSceneList", {"data": {"scene_list": []}}),
            ("https://api.udache.com/homepage/v6/core", {"data": {}}),
            ("https://api.udache.com/usercenter/me", {"data": {"cards": []}}),
        ]
        for url, body in consumer_routes:
            with self.subTest(url=url):
                consumed = self.run_script(url, body)
                self.assertEqual(consumed["helperInitializations"], 1)
                self.assertEqual(consumed["parseCount"], 1)

        unrelated = self.run_script("https://api.udache.com/other/endpoint", {})
        self.assertEqual(unrelated["helperInitializations"], 0)
        empty = self.run_script(info_url, None)
        self.assertEqual(empty["helperInitializations"], 0)

    def test_generated_snapshot_has_no_allocating_filter_and_seven_compaction_calls(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertIn(DIDI_MODE_MARKER, source)
        self.assertEqual(source.count("for (let read = 0; read < length; read++)"), 7)
        self.assertEqual(source.count("compactDidiByField(") - 1, EXPECTED_FILTERS)
        self.assertIsNone(re.search(r"\.filter\s*\(", source))
        self.assertNotIn("new Set(", source)
        self.assertNotIn("=>", source)

    def test_presale_scene_lists_compact_in_place_and_preserve_order(self):
        body = {
            "data": {
                "scene_list": [
                    {"text": "优惠商城"}, {"text": "打车"}, {"text": "公交"}
                ],
                "show_data": [
                    {"scene_ids": ["scene_coupon_mall", "ride", "bus"]},
                    {"scene_ids": ["taxi", "scene_coupon_mall", "bike"]},
                ],
            }
        }
        result = self.run_script(
            "https://api.udache.com/gulfstream/pre-sale/v1/other/pGetSceneList",
            body,
        )
        self.assertEqual(result["parseCount"], 1)
        output = result["output"]["data"]
        self.assertEqual([item["text"] for item in output["scene_list"]], ["打车", "公交"])
        self.assertEqual(output["show_data"][0]["scene_ids"], ["ride", "bus"])
        self.assertEqual(output["show_data"][1]["scene_ids"], ["taxi", "bike"])

    def test_homepage_core_and_usercenter_keep_the_existing_allowlists(self):
        core = {
            "data": {
                "order_cards": {"nav_list_card": {"data": [
                    {"nav_id": "dache_anycar"}, {"nav_id": "promo"},
                    {"nav_id": "driverservice"}, {"nav_id": "bike"},
                ]}},
                "disorder_cards": {"bottom_nav_list": {"data": [
                    {"id": "v6x_home"}, {"id": "promo"}, {"id": "user_center"},
                ]}},
            }
        }
        result = self.run_script("https://conf.diditaxi.com.cn/homepage/v1/core", core)
        self.assertEqual(
            [item["nav_id"] for item in result["output"]["data"]["order_cards"]["nav_list_card"]["data"]],
            ["dache_anycar", "driverservice", "bike"],
        )
        self.assertEqual(
            [item["id"] for item in result["output"]["data"]["disorder_cards"]["bottom_nav_list"]["data"]],
            ["v6x_home", "user_center"],
        )

        profile = {"data": {"cards": [
            {"title": "金融服务"},
            {"title": "普通卡片", "tag": "normal"},
            {"title": "钱包", "tag": "wallet", "items": [
                {"title": "优惠券"}, {"title": "余额"}
            ], "card_type": 4, "bottom_items": [
                {"title": "省钱套餐"}, {"title": "其他"}, {"title": "天天神券"}
            ]},
        ]}}
        result = self.run_script("https://common.diditaxi.com.cn/common/v1/usercenter/me", profile, disable_for_each=True)
        cards = result["output"]["data"]["cards"]
        self.assertEqual([item["title"] for item in cards], ["普通卡片", "钱包"])
        self.assertEqual([item["title"] for item in cards[1]["items"]], ["优惠券"])
        self.assertEqual(
            [item["title"] for item in cards[1]["bottom_items"]],
            ["省钱套餐", "天天神券"],
        )

    def test_homepage_core_nested_references_are_read_once(self):
        body = {"data": {
            "order_cards": {"nav_list_card": {"data": [
                {"nav_id": "promo"}, {"nav_id": "dache_anycar"}
            ]}},
            "disorder_cards": {"bottom_nav_list": {"data": [
                {"id": "promo"}, {"id": "user_center"}
            ]}},
        }}
        result = self.run_script(
            "https://conf.diditaxi.com.cn/homepage/v1/core",
            body,
            track_response_data=True,
            track_homepage_properties=True,
        )
        self.assertEqual(result["responseDataReads"], 1)
        self.assertEqual(result["homepagePropertyReads"], {
            "order_cards": 1,
            "nav_list_card": 1,
            "nav_data": 1,
            "disorder_cards": 1,
            "bottom_nav_list": 1,
            "bottom_nav_data": 1,
        })
        self.assertEqual(
            [item["nav_id"] for item in result["output"]["data"]["order_cards"]["nav_list_card"]["data"]],
            ["dache_anycar"],
        )
        self.assertEqual(
            [item["id"] for item in result["output"]["data"]["disorder_cards"]["bottom_nav_list"]["data"]],
            ["user_center"],
        )

    def test_wallet_nested_array_properties_are_read_once_per_wallet_card(self):
        body = {"data": {"cards": [
            {"title": "钱包", "tag": "wallet", "items": [
                {"title": "余额"}, {"title": "优惠券"}
            ], "card_type": 4, "bottom_items": [
                {"title": "其他"}, {"title": "天天神券"}
            ]},
            {"title": "普通卡片", "tag": "normal"}
        ]}}
        result = self.run_script(
            "https://common.diditaxi.com.cn/common/v1/usercenter/me",
            body,
            track_wallet_properties=True,
        )
        self.assertEqual(result["walletPropertyReads"], {
            "tag": 1, "items": 1, "card_type": 1, "bottom_items": 1,
        })
        wallet = result["output"]["data"]["cards"][0]
        self.assertEqual([item["title"] for item in wallet["items"]], ["优惠券"])
        self.assertEqual([item["title"] for item in wallet["bottom_items"]], ["天天神券"])

    def test_wallet_nested_non_array_fields_are_left_untouched(self):
        body = {"data": {"cards": [
            {"title": "钱包", "tag": "wallet", "items": "unexpected",
             "card_type": 4, "bottom_items": {"unexpected": True}},
            {"title": "金融服务", "tag": "remove"},
            {"title": "普通卡片", "tag": "normal"}
        ]}}
        result = self.run_script("https://common.diditaxi.com.cn/common/v1/usercenter/me", body)
        cards = result["output"]["data"]["cards"]
        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[0]["items"], "unexpected")
        self.assertEqual(cards[0]["bottom_items"], {"unexpected": True})
        self.assertEqual(result["stringifyCount"], 1)


    def test_scene_and_usercenter_route_arrays_are_cached_once(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(DIDI_ROUTE_ARRAY_REFERENCE_CACHE_MARKER, source)
        self.assertEqual(optimize_route_array_reference_cache(source), source)
        self.assertIn("const sceneList = responseData?.scene_list;", source)
        self.assertIn("const showData = responseData?.show_data;", source)
        self.assertIn("const userCenterCards = responseData?.cards;", source)
        self.assertNotIn("responseData.scene_list", source)
        self.assertNotIn("responseData.show_data", source)
        self.assertNotIn("responseData.cards", source)
        damaged = source.replace("const sceneList = responseData?.scene_list;", "const sceneList = null;", 1)
        with self.assertRaisesRegex(ValueError, "structure is incomplete"):
            optimize_route_array_reference_cache(damaged)
        body = {"data": {
            "scene_list": [{"text": "优惠商城"}, {"text": "打车"}],
            "show_data": [{"scene_ids": ["scene_coupon_mall", "ride"]}],
        }}
        result = self.run_script(
            "https://api.udache.com/gulfstream/pre-sale/v1/other/pGetSceneList",
            body,
        )
        self.assertEqual([item["text"] for item in result["output"]["data"]["scene_list"]], ["打车"])
        self.assertEqual(result["output"]["data"]["show_data"][0]["scene_ids"], ["ride"])

    def test_root_response_data_reference_is_read_once_per_response(self):
        from optimize_didi import optimize_response_data_reference_cache
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("Didi response data reference cache v1", source)
        self.assertEqual(optimize_response_data_reference_cache(source), source)
        self.assertEqual(source.count("obj.data"), 1)
        body = {"data": {
            "order_cards": {"nav_list_card": {"data": [
                {"nav_id": "dache_anycar"}, {"nav_id": "unrelated"}
            ]}},
            "disorder_cards": {"bottom_nav_list": {"data": [
                {"id": "v6x_home"}, {"id": "unrelated"}
            ]}}
        }}
        result = self.run_script(
            "https://api.didialift.com/homepage/v1/core?fixture=1",
            body,
            track_response_data=True,
        )
        self.assertEqual(result["responseDataReads"], 1)
        output = result["output"]
        self.assertEqual([x["nav_id"] for x in output["data"]["order_cards"]["nav_list_card"]["data"]], ["dache_anycar"])
        self.assertEqual([x["id"] for x in output["data"]["disorder_cards"]["bottom_nav_list"]["data"]], ["v6x_home"])

    def test_info_list_caches_nested_top_banner_references(self):
        source = SOURCE.read_text(encoding="utf-8")
        marker = "loon-change: Didi info-list cached nested references v1"
        self.assertIn(marker, source)
        start = source.index("if (isInfoList) {")
        end = source.index("\n}\n", start)
        branch = source[start:end]
        self.assertIn("const topBannerData = responseData?.disorder_cards?.top_banner_card?.data;", branch)
        self.assertIn("const firstTopBanner = topBannerData?.[0];", branch)
        self.assertIn('if (firstTopBanner?.T === "yuentu_top_banner")', branch)
        self.assertIn("topBannerData.splice(0, 1);", branch)
        self.assertNotIn("obj.data.disorder_cards.top_banner_card.data", branch)

    def test_ota_top_banner_removal_is_unchanged(self):
        body = {"data": {"disorder_cards": {"top_banner_card": {"data": [
            {"T": "yuentu_top_banner"}, {"T": "keep"}
        ]}}}}
        result = self.run_script(
            "https://conf.diditaxi.com.cn/ota/na/yuantu/infoList",
            body,
        )
        self.assertEqual(result["output"]["data"]["disorder_cards"]["top_banner_card"]["data"],
                         [{"T": "keep"}])

    def test_unchanged_homepage_skips_json_serialization(self):
        body = {
            "data": {
                "order_cards": {"nav_list_card": {"data": [
                    {"nav_id": "dache_anycar"}, {"nav_id": "driverservice"}, {"nav_id": "bike"}
                ]}},
                "disorder_cards": {"bottom_nav_list": {"data": [
                    {"id": "v6x_home"}, {"id": "user_center"}
                ]}},
            }
        }
        result = self.run_script("https://conf.diditaxi.com.cn/homepage/v1/core", body)
        self.assertTrue(result["passThrough"])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_unrelated_response_skips_json_parse_before_body_decode(self):
        result = self.run_script("https://api.diditaxi.com.cn/unrelated/large-response", {"large": [1, 2, 3]})
        self.assertTrue(result["passThrough"])
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["stringifyCount"], 0)
    def test_empty_body_skips_json_parse(self):
        result = self.run_script(
            "https://api.udache.com/gulfstream/pre-sale/v1/other/pGetSceneList",
            None,
        )
        self.assertTrue(result["empty"])
        self.assertEqual(result["parseCount"], 0)


    def test_sync_workflow_tracks_the_generated_local_didi_runtime(self):
        workflow = (ROOT / ".github" / "workflows" / "sync.yml").read_text(encoding="utf-8")
        diff_line = next(
            line for line in workflow.splitlines()
            if "git diff --quiet -- allAdRewrite.plugin" in line
        )
        add_line = next(
            line for line in workflow.splitlines()
            if line.strip().startswith("git add -A -- allAdRewrite.plugin")
        )
        self.assertIn("scripts/", diff_line)
        self.assertIn("scripts/", add_line)



class DidiWalletArrayLengthReadTests(unittest.TestCase):
    def test_wallet_cache_v2_migrates_v1_and_is_idempotent(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(DIDI_WALLET_PROPERTY_CACHE_MARKER, source)
        self.assertNotIn("walletItems.length", source)
        self.assertNotIn("walletBottomItems.length", source)
        self.assertEqual(optimize_wallet_nested_property_cache(source), source)
        legacy = source.replace(
            "// loon-change: Didi wallet nested property cache v2",
            "// loon-change: Didi wallet nested property cache v1",
            1,
        ).replace(
            "if (Array.isArray(walletItems)) {",
            "if (Array.isArray(walletItems) && walletItems.length > 0) {",
            1,
        ).replace(
            "if (Array.isArray(walletBottomItems)) {",
            "if (Array.isArray(walletBottomItems) && walletBottomItems.length > 0) {",
            1,
        )
        migrated = optimize_wallet_nested_property_cache(legacy)
        self.assertIn(DIDI_WALLET_PROPERTY_CACHE_MARKER, migrated)
        self.assertNotIn("walletItems.length", migrated)
        self.assertNotIn("walletBottomItems.length", migrated)
        self.assertEqual(optimize_wallet_nested_property_cache(migrated), migrated)

    @unittest.skipUnless(NODE, "Node.js is required for Didi wallet array-length tests")
    def test_each_wallet_array_length_is_read_once_including_empty_arrays(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let done;
const context = {
  $request: {url:"https://common.diditaxi.com.cn/common/v1/usercenter/me"},
  $response: {body:JSON.stringify({data:{cards:[
    {title:"钱包",tag:"wallet",items:[{title:"余额"},{title:"优惠券"}],
     card_type:4,bottom_items:[]},
    {title:"普通卡片",tag:"normal"}
  ]}})},
  $done(value){done=value;},
  __track:true,
  __lengthReads:{items:0,bottom_items:0},
  console:{log(){},warn(){},error(){}}
};
vm.createContext(context);
vm.runInContext(
  "const nativeParse=JSON.parse.bind(JSON); JSON.parse=function(text){const parsed=nativeParse(text);const card=parsed.data.cards[0];for(const key of ['items','bottom_items']){const array=card[key];card[key]=new Proxy(array,{get(target,property,receiver){if(property==='length'&&__track)__lengthReads[key]++;return Reflect.get(target,property,receiver);}});}return parsed;};const nativeStringify=JSON.stringify.bind(JSON);JSON.stringify=function(value){__track=false;return nativeStringify(value);};",
  context
);
vm.runInContext(source,context,{timeout:5000});
const output=JSON.parse(done.body);
process.stdout.write(JSON.stringify({reads:context.__lengthReads,items:output.data.cards[0].items,bottom:output.data.cards[0].bottom_items}));
""";
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], {"items": 1, "bottom_items": 1})
        self.assertEqual([item["title"] for item in result["items"]], ["优惠券"])
        self.assertEqual(result["bottom"], [])


if __name__ == "__main__":
    unittest.main()


class DidiSpecializedPropertyLoopTests(unittest.TestCase):
    def test_active_runtime_uses_fixed_property_access_per_mode(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("Didi hot-loop specialized property loops v2", source)
        self.assertIn("function compactDidiByField(items, mode)", source)
        self.assertNotIn("item[field]", source)
        self.assertNotIn("compactDidiByField(items, field, mode)", source)
        self.assertEqual(source.count("compactDidiByField("), 8)


class DidiSpecializedPropertyLoopMigrationTests(unittest.TestCase):
    def test_optimizer_keeps_v2_runtime_idempotent(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(optimize_source(source), source)
