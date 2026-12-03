import json
import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_amap import ARRAY_MARKER, LOCAL, REMOTE, TRACKING_MARKER, SCALAR_MARKER, DYNAMIC_MATCHER_MARKER, COMPACTION_MARKER, NODEFAAS_MARKER, NODEFAAS_SINGLE_PASS_MARKER, NODEFAAS_PROFILE_ARRAY_MARKER, hoist_static_arrays, optimize_nodefaasv3_profile_cleanup, restore_cached_route_dispatch, optimize_source, rewrite_plugin, SUGGESTION_LIST_CACHE_MARKER, optimize_suggestion_list_reference_cache, ROUTE_LOCAL_ARRAY_MARKER, localize_route_static_filter_arrays, optimize_scalar_membership, AMAP_EMPTY_OBJECT_COMPARE_MARKER, AMAP_EMPTY_OBJECT_COMPARE_CALLS, optimize_empty_object_first_key_comparison, defer_response_helpers, DEFERRED_HELPERS_MARKER

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts" / "amap" / "amap.js"
NODE = shutil.which("node")


class AmapRStoreOptimizerTests(unittest.TestCase):

    def test_route_dispatch_caches_url_substrings_once_and_is_idempotent(self):
        source = SOURCE.read_text(encoding="utf-8")
        marker = "// loon-change: Amap cached route dispatch v1"
        self.assertIn(marker, source)
        start = source.index(marker)
        guard = source.index("// loon-change: Amap R-Store supported-route guard v1", start)
        declarations = source[start:guard]
        self.assertGreaterEqual(declarations.count("url.includes("), 20)
        handler = source[source.index("let obj = JSON.parse($response.body);", guard):]
        self.assertNotIn("url.includes(", handler)
        self.assertEqual(optimize_source(source), source)

    def test_response_helpers_are_deferred_and_optimizer_repairs_legacy_layout(self):
        source = SOURCE.read_text(encoding="utf-8")
        marker = DEFERRED_HELPERS_MARKER
        body_guard = "if (!$response.body) {"
        route_guard = "// loon-change: Amap R-Store supported-route guard v1"
        parse_anchor = "let obj = JSON.parse($response.body);"
        self.assertEqual(source.count(marker), 1)
        self.assertLess(source.index(body_guard), source.index(route_guard))
        self.assertLess(source.index(route_guard), source.index(marker))
        self.assertLess(source.index(marker), source.index(TRACKING_MARKER))
        self.assertLess(source.index(TRACKING_MARKER), source.index(parse_anchor))
        self.assertNotIn(TRACKING_MARKER, source[:source.index(body_guard)])
        self.assertEqual(defer_response_helpers(source), source)
        self.assertEqual(optimize_source(source), source)

        marker_position = source.index(marker)
        parse_position = source.index(parse_anchor)
        helper_block = source[marker_position + len(marker) + 1:parse_position].rstrip()
        legacy = source[:marker_position] + source[parse_position:]
        legacy = legacy.replace("const url = $request.url;",
                                "const url = $request.url;\n" + helper_block, 1)
        self.assertNotEqual(legacy, source)
        self.assertEqual(defer_response_helpers(legacy), source)

        damaged = source.replace(TRACKING_MARKER, "", 1)
        with self.assertRaisesRegex(ValueError, "tracking marker"):
            defer_response_helpers(damaged)

    def test_hoister_captures_complete_inline_and_multiline_array_literals(self):
        source = """const url = $request.url;
function inlineRoute() {
  const items = ["banner", "popup"];
}
function multilineRoute() {
  const items = [
    "alpha",
    "beta"
  ];
}
"""
        optimized = hoist_static_arrays(source)
        self.assertIn('const AMAP_STATIC_ITEMS_01 = ["banner", "popup"];', optimized)
        self.assertIn('const AMAP_STATIC_ITEMS_02 = [\n    "alpha",\n    "beta"\n  ];', optimized)
        self.assertEqual(optimized.count("const AMAP_STATIC_ITEMS_"), 2)
        self.assertEqual(hoist_static_arrays(optimized), optimized)
        if NODE:
            completed = subprocess.run(
                [NODE, "--check", "-"],
                input=optimized,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_hoister_repairs_a_partially_optimized_snapshot(self):
        partial = (
            ARRAY_MARKER + "\n"
            + 'const AMAP_STATIC_ITEMS_01 = ["existing"];\n'
            + '  const items = ["banner", "popup"];\n'
        )
        repaired = hoist_static_arrays(partial)
        self.assertNotIn("const items = [", repaired)
        self.assertIn('const AMAP_STATIC_ITEMS_02 = ["banner", "popup"];', repaired)
        self.assertEqual(repaired.count(ARRAY_MARKER), 1)
        self.assertEqual(hoist_static_arrays(repaired), repaired)

    def test_static_filter_arrays_are_scoped_to_their_consuming_routes(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(ROUTE_LOCAL_ARRAY_MARKER, source)
        self.assertIn('url.includes("/shield/dsp/profile/index/nodefaasv3")', source)
        self.assertIn('url.includes("/shield/frogserver/aocs/updatable/")', source)
        self.assertNotIn(ARRAY_MARKER, source)
        self.assertNotIn("const AMAP_STATIC_ITEMS_", source)
        self.assertEqual(source.count("const items = ["), 7)
        for route_id in ("22", "03", "07", "23", "28", "09", "15"):
            start = source.index("if (isAmapRoute" + route_id + ") {")
            end = source.index("} else if (", start)
            self.assertEqual(source[start:end].count("const items = ["), 1)
        self.assertEqual(localize_route_static_filter_arrays(source), source)
        self.assertEqual(localize_route_static_filter_arrays(optimize_scalar_membership(hoist_static_arrays(source))), source)
        self.assertEqual(optimize_source(source), source)

    def test_route_local_static_array_optimizer_fails_closed_on_route_drift(self):
        source = SOURCE.read_text(encoding="utf-8")
        damaged = source.replace(
            'const items = ["banners", "carouselTips", "integratedBanners", "integratedTips", "skins", "skinAndTips", "tips"];',
            'const unrelated = ["banners", "carouselTips", "integratedBanners", "integratedTips", "skins", "skinAndTips", "tips"];',
            1,
        )
        with self.assertRaisesRegex(ValueError, "route-local static array inventory changed"):
            localize_route_static_filter_arrays(damaged)


    def test_route_info_uses_one_shared_dynamic_ad_matcher_and_optimizer_repairs_it(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(DYNAMIC_MATCHER_MARKER, source)
        self.assertEqual(source.count(r"const AMAP_AD_DYNAMIC_ID = /ads-\d+/;"), 1)
        self.assertEqual(source.count("AMAP_AD_DYNAMIC_ID.test(item?.dynamic_id_s)"), 1)
        self.assertEqual(source.count(', "dynamicAds")'), 4)
        self.assertNotIn(r"/ads-\d+/.test(item?.dynamic_id_s)", source)
        self.assertEqual(optimize_source(source), source)

        declaration = DYNAMIC_MATCHER_MARKER + "\nconst AMAP_AD_DYNAMIC_ID = /ads-\\d+/;\n\n"
        damaged = source.replace(declaration, "", 1).replace(
            "AMAP_AD_DYNAMIC_ID.test(item?.dynamic_id_s)",
            r"/ads-\d+/.test(item?.dynamic_id_s)",
        )
        repaired = optimize_source(damaged)
        self.assertIn(DYNAMIC_MATCHER_MARKER, repaired)
        self.assertEqual(repaired.count("AMAP_AD_DYNAMIC_ID.test(item?.dynamic_id_s)"), 1)
        self.assertEqual(repaired.count(', "dynamicAds")'), 4)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_route_info_caches_nested_response_references_and_optimizer_repairs_upstream_form(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        start = '} else if (url.includes("/perception/drive/routeInfo")) {'
        end = '} else if (url.includes("/perception/drive/routePlan")) {'
        i = source.index(start)
        j = source.index(end, i + len(start))
        block = source[i:j]
        self.assertIn("// loon-change: Amap routeInfo cached nested references v1", block)
        for declaration in (
            "const routeInfoFrontEnd = routeInfoData?.front_end;",
            "const routeInfoEvents = routeInfoData?.tbt?.event;",
            "const routeInfoGuideTips = routeInfoFrontEnd?.guide_tips;",
            "const routeInfoDownloads = routeInfoFrontEnd?.download;",
        ):
            self.assertIn(declaration, block)
        self.assertNotIn("obj?.data?.front_end", block)
        self.assertNotIn("obj?.data?.tbt?.event", block)
        self.assertEqual(optimize_source(source), SOURCE.read_text(encoding="utf-8"))

        damaged = source.replace(
            "  // loon-change: Amap routeInfo cached nested references v1\n"
            "  const routeInfoData = obj?.data;\n"
            "  const routeInfoFrontEnd = routeInfoData?.front_end;\n"
            "  const routeInfoEvents = routeInfoData?.tbt?.event;\n"
            "  const routeInfoGuideTips = routeInfoFrontEnd?.guide_tips;\n"
            "  const routeInfoDownloads = routeInfoFrontEnd?.download;",
            "",
            1,
        )
        self.assertNotEqual(damaged, source)
        repaired = optimize_source(damaged)
        self.assertIn("// loon-change: Amap routeInfo cached nested references v1", repaired)
        self.assertIn("const routeInfoEvents = routeInfoData?.tbt?.event;", repaired)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_route_info_cached_references_preserve_filtering_and_lazy_serialization(self):
        body = {"data": {
            "tbt": {"event": [{"dynamic_id_s": "ads-123"}, {"dynamic_id_s": "road-event"}]},
            "front_end": {
                "assistant": {"skin": "ad"},
                "guide_tips": [{"biz_type": "music"}, {"biz_type": "traffic"}],
                "download": [{"dynamic_id_s": "ads-456"}, {"dynamic_id_s": "normal-voice"}],
            },
        }}
        result = self.run_script(
            "https://m1.amap.com/ws/perception/drive/routeInfo?x=1",
            json.dumps(body),
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["tbt"]["event"], [{"dynamic_id_s": "road-event"}])
        self.assertNotIn("assistant", output["data"]["front_end"])
        self.assertEqual(output["data"]["front_end"]["guide_tips"], [{"biz_type": "traffic"}])
        self.assertEqual(output["data"]["front_end"]["download"], [{"dynamic_id_s": "normal-voice"}])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_route_plan_caches_nested_references_and_optimizer_repairs_upstream_form(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        start = '} else if (url.includes("/perception/drive/routePlan")) {'
        end = '} else if (url.includes("/promotion-web/resource")) {'
        i = source.index(start)
        j = source.index(end, i + len(start))
        block = source[i:j]
        self.assertIn("// loon-change: Amap routePlan cached nested references v1", block)
        for declaration in (
            "const routePlanFrontEnd = routePlanData?.front_end;",
            "const routePlanEvents = routePlanData?.tbt?.event;",
            "const routePlanDownloads = routePlanFrontEnd?.download;",
        ):
            self.assertIn(declaration, block)
        self.assertNotIn("obj?.data?.front_end", block)
        self.assertNotIn("obj?.data?.tbt?.event", block)
        self.assertEqual(optimize_source(source), SOURCE.read_text(encoding="utf-8"))

        damaged = source.replace(
            "  // loon-change: Amap routePlan cached nested references v1\n"
            "  const routePlanData = obj?.data;\n"
            "  const routePlanFrontEnd = routePlanData?.front_end;\n"
            "  const routePlanEvents = routePlanData?.tbt?.event;\n"
            "  const routePlanDownloads = routePlanFrontEnd?.download;",
            "",
            1,
        )
        self.assertNotEqual(damaged, source)
        repaired = optimize_source(damaged)
        self.assertIn("// loon-change: Amap routePlan cached nested references v1", repaired)
        self.assertIn("const routePlanEvents = routePlanData?.tbt?.event;", repaired)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_route_plan_cached_references_preserve_filtering_and_lazy_serialization(self):
        body = {"data": {
            "front_end": {
                "assistant": {"skin": "ad"},
                "global_guide_data": {"promo": True},
                "route_search": {"promo": True},
                "start_button_tips": {"promo": True},
                "download": [{"dynamic_id_s": "ads-789"}, {"dynamic_id_s": "normal-route-voice"}],
            },
            "tbt": {"event": [{"dynamic_id_s": "ads-321"}, {"dynamic_id_s": "normal-route-event"}]},
        }}
        result = self.run_script(
            "https://m1.amap.com/ws/perception/drive/routePlan?x=1",
            json.dumps(body),
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["tbt"]["event"], [{"dynamic_id_s": "normal-route-event"}])
        self.assertEqual(output["data"]["front_end"]["download"], [{"dynamic_id_s": "normal-route-voice"}])
        self.assertNotIn("assistant", output["data"]["front_end"])
        self.assertNotIn("global_guide_data", output["data"]["front_end"])
        self.assertNotIn("route_search", output["data"]["front_end"])
        self.assertNotIn("start_button_tips", output["data"]["front_end"])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_local_script_has_guard_and_in_place_compaction(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("Amap R-Store supported-route guard v1", source)
        self.assertIn(COMPACTION_MARKER, source)
        self.assertIn("function compactInPlace(items, mode)", source)
        self.assertNotIn(".filter(", source)
        self.assertLess(source.index("const shouldProcess ="), source.index("JSON.parse($response.body)"))
        self.assertIn("if (!$response.body) {", source)

    def test_all_fourteen_active_triggers_migrate_and_are_idempotent(self):
        fixture = "[Script]\n" + "\n".join(
            "http-response ^https://m%d.amap.com/api script-path=%s,tag=AMAP-%d,requires-body=true"
            % (index, REMOTE, index)
            for index in range(14)
        ) + "\n[MITM]\nhostname = *.amap.com\n"
        result = rewrite_plugin(fixture)
        self.assertEqual(result.count(LOCAL), 14)
        self.assertNotIn(REMOTE, result)
        self.assertEqual(rewrite_plugin(result), result)
        partial = "\n".join(line for line in fixture.splitlines() if "tag=AMAP-3," not in line)
        with self.assertRaisesRegex(ValueError, "expected 14"):
            rewrite_plugin(partial)

    def test_route_guard_covers_all_fourteen_upstream_endpoint_families(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        expected = [
            "/aos/perception/publicTravel/beforeNavi", "/bus/plan/integrate",
            "/c3frontend/af-hotel/page/main", "/c3frontend/af-launch/page/main",
            "/perception/drive/routeInfo", "/perception/drive/routePlan",
            "/shield/search/common/coupon/info", "/shield/search/poi/detail",
            "/shield/search_business/process/marketingOperationStructured",
            "/shield/search_poi/homepage", "/shield/search_poi/search/sp",
            "/shield/search_poi/mps", "/shield/search_poi/sug",
            "/shield/search_poi/tips_operation_location",
            "/faas/amap-navigation/card-service-plan-home",
            "/faas/amap-navigation/main-page", "/shield/frogserver/aocs/updatable/1",
            "/shield/dsp/profile/index/nodefaasv", "/shield/dsp/profile/index/nodefaasv3",
            "/shield/frogserver/aocs/updatable/", "/shield/search/nearbyrec_smart",
            "/boss/car/order/content_info", "/boss/order_web/friendly_information",
            "/promotion-web/resource", "/sharedtrip/taxi/order_detail_car_tips",
            "/shield/search_bff/hotword", "/valueadded/alimama/splash_screen"
        ]
        for route in expected:
            self.assertIn('url.includes("' + route + '")', source)

    def run_script(self, url, body):
        runner = r"""
const fs = require("fs"), vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace(/const items = \[/g,
  "globalThis.__staticFilterArrayInitCount = (globalThis.__staticFilterArrayInitCount || 0) + 1;\nconst items = [");
source = source.replace("// loon-change: Amap deferred supported-route helpers v1",
  "globalThis.__amapHelperInitCount = (globalThis.__amapHelperInitCount || 0) + 1;\n// loon-change: Amap deferred supported-route helpers v1");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeJSON = JSON;
let parseCount = 0, stringifyCount = 0, doneResult;
const trackedJSON = {
  parse(value) { parseCount++; return nativeJSON.parse(value); },
  stringify(value) { stringifyCount++; return nativeJSON.stringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: {url: payload.url},
  $response: {body: payload.body},
  $done(value) { doneResult = value; },
  __staticFilterArrayInitCount: 0,
  __amapHelperInitCount: 0,
  console: {log(){}, warn(){}, error(){}}
};
vm.runInNewContext("Array.prototype.filter = function(){ throw new Error('Array.filter used'); };", context);
vm.runInNewContext(source, context, {timeout:5000});
process.stdout.write(nativeJSON.stringify({
  doneResult, parseCount, stringifyCount,
  staticFilterArrayInitCount: context.__staticFilterArrayInitCount,
  amapHelperInitCount: context.__amapHelperInitCount
}));
"""
        result = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body}),
            text=True, capture_output=True, check=True, timeout=10
        )
        return json.loads(result.stdout)

    def test_static_filter_arrays_initialize_only_in_their_matching_routes(self):
        cases = [
            (
                "https://m1.amap.com/ws/boss/order_web/friendly_information",
                {"data": {"105": {"banners": True, "keep": True}}},
                lambda output: self.assertEqual(output["data"]["105"], {"keep": True}),
            ),
            (
                "https://m1.amap.com/ws/c3frontend/af-hotel/page/main",
                {"data": {"modules": {"user_filter_card": {"data": {"banner": True, "keep": True}}}}},
                lambda output: self.assertEqual(
                    output["data"]["modules"]["user_filter_card"]["data"], {"keep": True}
                ),
            ),
            (
                "https://m1.amap.com/ws/perception/drive/routePlan",
                {"data": {"front_end": {"assistant": {"ad": True}, "keep": True}}},
                lambda output: self.assertNotIn("assistant", output["data"]["front_end"]),
            ),
            (
                "https://m1.amap.com/ws/promotion-web/resource",
                {"data": {"alpha": {"ad": True}, "keep": True}},
                lambda output: self.assertEqual(output["data"], {"keep": True}),
            ),
            (
                "https://m1.amap.com/ws/shield/frogserver/aocs/updatable/config",
                {"data": {"Naviendpage_Searchwords": {"status": 0}, "keep": True}},
                lambda output: self.assertEqual(
                    output["data"]["Naviendpage_Searchwords"],
                    {"status": 1, "version": "", "value": ""},
                ),
            ),
            (
                "https://m1.amap.com/ws/shield/search/poi/detail",
                {"data": {"modules": {"CouponBanner": {"ad": True}, "keep": True}}},
                lambda output: self.assertEqual(output["data"]["modules"], {"keep": True}),
            ),
            (
                "https://m1.amap.com/ws/shield/search_poi/tips_operation_location",
                {"data": {"modules": {"belt": {"ad": True}, "keep": True}}},
                lambda output: self.assertEqual(output["data"]["modules"], {"keep": True}),
            ),
        ]
        for url, body, assertion in cases:
            with self.subTest(url=url):
                result = self.run_script(url, json.dumps(body))
                output = json.loads(result["doneResult"]["body"])
                assertion(output)
                self.assertEqual(result["staticFilterArrayInitCount"], 1)
                self.assertEqual(result["parseCount"], 1)
                self.assertEqual(result["stringifyCount"], 1)

        unused_list_route = self.run_script(
            "https://m1.amap.com/ws/aos/perception/publicTravel/beforeNavi",
            json.dumps({"data": {"front_end": {"assistant": []}}}),
        )
        self.assertEqual(unused_list_route["staticFilterArrayInitCount"], 0)
        unmatched = self.run_script(
            "https://m1.amap.com/ws/shield/unused/large",
            json.dumps({"payload": 1}),
        )
        self.assertEqual(unmatched["staticFilterArrayInitCount"], 0)
        self.assertEqual(unmatched["parseCount"], 0)

    def test_empty_body_and_unmatched_route_skip_json_parse(self):
        empty = self.run_script("https://m1.amap.com/ws/aos/perception/publicTravel/beforeNavi?", "")
        self.assertEqual(empty["doneResult"], {})
        self.assertEqual(empty["parseCount"], 0)
        self.assertEqual(empty["amapHelperInitCount"], 0)
        unmatched = self.run_script("https://m1.amap.com/ws/shield/unused/large", '{"payload":1}')
        self.assertEqual(unmatched["doneResult"], {})
        self.assertEqual(unmatched["parseCount"], 0)
        self.assertEqual(unmatched["stringifyCount"], 0)
        self.assertEqual(unmatched["amapHelperInitCount"], 0)
        unsupported_search_poi = self.run_script("https://m1.amap.com/ws/shield/search_poi/unused/large", '{"payload":1}')
        self.assertEqual(unsupported_search_poi["doneResult"], {})
        self.assertEqual(unsupported_search_poi["parseCount"], 0)
        self.assertEqual(unsupported_search_poi["stringifyCount"], 0)
        self.assertEqual(unsupported_search_poi["amapHelperInitCount"], 0)

        supported = self.run_script(
            "https://m1.amap.com/ws/aos/perception/publicTravel/beforeNavi",
            '{"data":{"common_data":{}}}',
        )
        self.assertEqual(supported["amapHelperInitCount"], 1)
        self.assertEqual(supported["parseCount"], 1)
        self.assertEqual(supported["stringifyCount"], 0)
        self.assertEqual(supported["doneResult"], {})

    def test_nodefaas_profile_cleanup_is_merged_into_myorder_single_pass(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(NODEFAAS_MARKER, source)
        self.assertIn(NODEFAAS_SINGLE_PASS_MARKER, source)
        self.assertIn(NODEFAAS_PROFILE_ARRAY_MARKER, source)
        self.assertIn("const profileCards = obj?.data?.cardList;", source)
        self.assertIn("if (profileCards != null)", source)
        self.assertIn('deleteIfPresent(obj.data, "wallet");', source)
        self.assertIn('compactInPlace(profileCards, "myOrder");', source)
        self.assertIn('compactInPlace(entranceList1, "myOrderEntrance1");', source)
        self.assertIn('compactInPlace(entranceList2, "myOrderEntrance2");', source)
        self.assertNotIn("for (let i = 0; i < obj.data.cardList.length; i++)", source)
        self.assertEqual(optimize_nodefaasv3_profile_cleanup(source), source)

        helper_new = '''  } else if (mode === "myOrder") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "MyOrderCard" || key === "MineNewFootprintCard" || key === "MineNewBEntranceCardV4") {
        if (key === "MineNewBEntranceCardV4") {
          // loon-change: Amap nodefaasv3 single-pass profile cleanup v1
          // loon-change: Amap nodefaasv3 merged profile cleanup v1
          const content = item.content;
          const entranceList1 = content?.entranceList_1;
          if (Array.isArray(entranceList1)) {
            compactInPlace(entranceList1, "myOrderEntrance1");
          }
          const entranceList2 = content?.entranceList_2;
          if (Array.isArray(entranceList2)) {
            compactInPlace(entranceList2, "myOrderEntrance2");
          }
        }
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance1") {'''
        helper_old = '''  } else if (mode === "myOrder") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "MyOrderCard" || key === "MineNewFootprintCard" || key === "MineNewBEntranceCardV4") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance1") {'''
        route_new = '''  // loon-change: Amap nodefaasv3 profile card-list reference cache v1
  const profileCards = obj?.data?.cardList;
  if (profileCards != null) {
    compactInPlace(profileCards, "myOrder");
  }
  if (obj?.data?.wallet) {
    deleteIfPresent(obj.data, "wallet");
  }'''
        route_old = '''  // loon-change: Amap nodefaasv3 profile card-list reference cache v1
  const profileCards = obj?.data?.cardList;
  if (profileCards != null) {
    compactInPlace(profileCards, "myOrder");
  }'''
        legacy = source.replace(helper_new, helper_old, 1).replace(route_new, route_old, 1)
        legacy = legacy.replace(
            route_old,
            '''  if (obj?.data?.cardList?.length > 0) {
    compactInPlace(obj.data.cardList, "myOrder");
  }
  // loon-change: Amap nodefaasv3 merged profile cleanup v1
  for (let i = 0; i < obj.data.cardList.length; i++) {
    const card = obj.data.cardList[i];
    if (card?.dataKey === "MineNewBEntranceCardV4") {
      const content = card.content;
      if (Array.isArray(content?.entranceList_1)) {
        compactInPlace(content.entranceList_1, "myOrderEntrance1");
      }
      if (Array.isArray(content?.entranceList_2)) {
        compactInPlace(content.entranceList_2, "myOrderEntrance2");
      }
    }
  }
  if (obj?.data?.wallet) {
    deleteIfPresent(obj.data, "wallet");
  }''',
            1,
        )
        self.assertNotIn(NODEFAAS_SINGLE_PASS_MARKER, legacy)
        self.assertEqual(optimize_nodefaasv3_profile_cleanup(legacy), source)

        upstream_route = '''  if (obj?.data?.cardList?.length > 0) {
    compactInPlace(obj.data.cardList, "myOrder");
  }'''
        upstream_form = source.replace(helper_new, helper_old, 1).replace(route_new, upstream_route, 1)
        self.assertEqual(optimize_nodefaasv3_profile_cleanup(upstream_form), source)

        damaged = source.replace(
            'compactInPlace(entranceList1, "myOrderEntrance1");',
            'compactInPlace(entranceList1, "unknownMode");',
            1,
        )
        with self.assertRaisesRegex(ValueError, "single-pass profile cleanup drift"):
            optimize_nodefaasv3_profile_cleanup(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Amap nodefaasv3 runtime tests")
    def test_nodefaas_profile_cleanup_reads_cardlist_once_and_visits_each_card_once(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeJSON = JSON;
let doneResult, tracked = true, stringifyCount = 0;
const metrics = {
  cardLengthReads: 0, cardIndexReads: 0, contentReads: 0,
  entrance1LengthReads: 0, entrance2LengthReads: 0
};
const isIndex = key => /^(0|[1-9][0-9]*)$/.test(String(key));
const trackedJSON = {
  parse(text) {
    const parsed = nativeJSON.parse(text);
    const cards = parsed?.data?.cardList;
    if (Array.isArray(cards)) {
      for (const card of cards) {
        if (card?.dataKey !== "MineNewBEntranceCardV4") continue;
        const content = card.content;
        card.content = new Proxy(content, {
          get(target, key, receiver) {
            if (tracked && key === "entranceList_1") metrics.contentReads++;
            return Reflect.get(target, key, receiver);
          }
        });
        for (const [key, metric] of [
          ["entranceList_1", "entrance1LengthReads"],
          ["entranceList_2", "entrance2LengthReads"]
        ]) {
          const array = content[key];
          content[key] = new Proxy(array, {
            get(target, property, receiver) {
              if (tracked && property === "length") metrics[metric]++;
              return Reflect.get(target, property, receiver);
            }
          });
        }
      }
      parsed.data.cardList = new Proxy(cards, {
        get(target, key, receiver) {
          if (tracked && key === "length") metrics.cardLengthReads++;
          if (tracked && isIndex(key)) metrics.cardIndexReads++;
          return Reflect.get(target, key, receiver);
        }
      });
    }
    return parsed;
  },
  stringify(value) {
    stringifyCount++;
    tracked = false;
    return nativeJSON.stringify(value);
  }
};
const context = {
  JSON: trackedJSON,
  $request: {url: input.url},
  $response: {body: nativeJSON.stringify(input.body)},
  $done(value) { doneResult = value; },
  console: {log(){}, warn(){}, error(){}}
};
vm.runInNewContext(source, context, {timeout:5000});
if (!doneResult || typeof doneResult.body !== "string") throw new Error("profile cleanup did not serialize mutations");
const output = nativeJSON.parse(doneResult.body);
process.stdout.write(nativeJSON.stringify({output, metrics, stringifyCount}));
"""
        body = {"data": {"cardList": [
            {"dataKey": "PromotionCard", "id": "remove-1"},
            {"dataKey": "MyOrderCard", "id": "orders"},
            {"dataKey": "MineNewBEntranceCardV4", "content": {
                "entranceList_1": [{"id": 7}, {"id": 99}, {"id": 8}, {"id": 10}],
                "entranceList_2": [{"id": 1}, {"id": 8}, {"id": 32}, {"id": 9}, {"id": 99}, {"id": 14}]
            }},
            {"dataKey": "PromotionCard", "id": "remove-2"},
            {"dataKey": "MineNewFootprintCard", "id": "footprint"}
        ]}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({
                "url": "https://m1.amap.com/ws/shield/dsp/profile/index/nodefaasv3?x=1",
                "body": body,
            }),
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["metrics"], {
            "cardLengthReads": 1,
            "cardIndexReads": 5,
            "contentReads": 1,
            "entrance1LengthReads": 1,
            "entrance2LengthReads": 1,
        })
        cards = result["output"]["data"]["cardList"]
        self.assertEqual([card["dataKey"] for card in cards], [
            "MyOrderCard", "MineNewBEntranceCardV4", "MineNewFootprintCard"
        ])
        self.assertEqual(
            [item["id"] for item in cards[1]["content"]["entranceList_1"]],
            [7, 8, 10],
        )
        self.assertEqual(
            [item["id"] for item in cards[1]["content"]["entranceList_2"]],
            [1, 32, 9, 14],
        )
        self.assertEqual(result["stringifyCount"], 1)

    def test_scalar_membership_hot_loops_use_direct_comparisons(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        self.assertIn(SCALAR_MARKER, source)
        for stale in (
            "AMAP_STATIC_ITEMS_06", "AMAP_STATIC_ITEMS_09",
            "AMAP_STATIC_ITEMS_10", "AMAP_STATIC_ITEMS_11",
            "AMAP_STATIC_ITEMS_12", "AMAP_STATIC_ITEMS_13",
            ".includes(item?.tip?.", ".includes(i?.item_type)", "items?.includes(i)",
        ):
            self.assertNotIn(stale, source)
        nearby_start = source.index('} else if (url.includes("/shield/search/nearbyrec_smart"))')
        nearby_end = source.index('} else if (url.includes("/shield/search/poi/detail"))', nearby_start)
        nearby = source[nearby_start:nearby_end]
        self.assertIn("Array.isArray(obj?.data?.modules)", nearby)
        self.assertEqual(nearby.count("if (obj?.data?.modules?.length > 0)"), 0)
        self.assertIn('compactInPlace(obj.data.modules, "nearbyModules")', nearby)
        self.assertIn('item === "head" || item === "search_hot_words" || item === "feed_rec"', source)
        self.assertEqual(optimize_source(source), SOURCE.read_text(encoding="utf-8"))

    def test_nearby_module_scalar_filter_preserves_order_and_values(self):
        body = {"data": {"modules": [
            "head", "unused", "search_hot_words", "feed_rec", "banner"
        ]}}
        result = self.run_script(
            "https://m1.amap.com/ws/shield/search/nearbyrec_smart?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["modules"], ["head", "search_hot_words", "feed_rec"])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_mutation_tracking_is_complete_and_optimizer_is_idempotent(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(TRACKING_MARKER, source)
        self.assertIn("function sameValue(", source)
        self.assertIn("function setIfDifferent(", source)
        self.assertIn("function deleteIfPresent(", source)
        self.assertIn("$done(modified ? {body: JSON.stringify(obj)} : {});", source)
        self.assertIn("if (write !== length)", source)
        self.assertIn("items.length = write;", source)
        self.assertIn("modified = true;", source)
        handler = source[source.index("let obj = JSON.parse($response.body);"):source.index("$done(modified ? {body: JSON.stringify(obj)} : {});")]
        self.assertNotRegex(handler, r"^\s*delete\s+", msg="raw response delete remains")
        self.assertEqual(optimize_source(source), source)


    def test_empty_object_comparison_fast_path_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(AMAP_EMPTY_OBJECT_COMPARE_MARKER), 1)
        self.assertEqual(optimize_empty_object_first_key_comparison(source), source)
        self.assertIn("function sameValue(current, next, nextIsEmptyObject = false)", source)
        self.assertIn("if (nextIsEmptyObject) {", source)
        self.assertIn("if (Object.prototype.hasOwnProperty.call(current, key)) return false;", source)
        self.assertIn("function setIfDifferent(target, key, value, nextIsEmptyObject = false)", source)
        self.assertIn("sameValue(target[key], value, nextIsEmptyObject)", source)
        for old, new in AMAP_EMPTY_OBJECT_COMPARE_CALLS:
            self.assertNotIn(old, source)
            self.assertEqual(source.count(new), 1)
        # Non-empty object replacements continue through the original exact-value comparison.
        self.assertIn('setIfDifferent(obj.data, i, {status: 1, version: "", value: ""});', source)

        # Recreate the pre-fast-path helper and four unmarked call sites.
        legacy = source.replace(AMAP_EMPTY_OBJECT_COMPARE_MARKER + "\n", "", 1)
        legacy = legacy.replace(
            "function sameValue(current, next, nextIsEmptyObject = false) {",
            "function sameValue(current, next) {",
            1,
        )
        fast_path = """  if (nextIsEmptyObject) {
    for (const key in current) {
      if (Object.prototype.hasOwnProperty.call(current, key)) return false;
    }
    return true;
  }"""
        self.assertEqual(legacy.count(fast_path), 1)
        legacy = legacy.replace(fast_path + "\n", "", 1)
        legacy = legacy.replace(
            "function setIfDifferent(target, key, value, nextIsEmptyObject = false) {",
            "function setIfDifferent(target, key, value) {",
            1,
        )
        legacy = legacy.replace(
            "if (sameValue(target[key], value, nextIsEmptyObject)) return false;",
            "if (sameValue(target[key], value)) return false;",
            1,
        )
        for old, new in AMAP_EMPTY_OBJECT_COMPARE_CALLS:
            self.assertEqual(legacy.count(new), 1)
            legacy = legacy.replace(new, old, 1)
        self.assertEqual(optimize_empty_object_first_key_comparison(legacy), source)

        damaged = source.replace(
            "if (Object.prototype.hasOwnProperty.call(current, key)) return false;",
            "if (Object.prototype.hasOwnProperty.call(current, key)) return true;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_empty_object_first_key_comparison(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Amap empty-object comparison runtime tests")
    def test_empty_object_replacement_stops_after_first_existing_key(self):
        runner = r"""
const fs=require("fs"),vm=require("vm");
const source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeJSON=JSON;
function run(body){
  let doneResult,parseCount=0,stringifyCount=0,tracked=true;
  const metrics={ownKeys:0,keyDescriptorReads:0};
  const trackedJSON={
    parse(text){
      parseCount++;
      const parsed=nativeJSON.parse(text);
      const current=parsed.data.modules.C1EndNaviEngine.data;
      parsed.data.modules.C1EndNaviEngine.data=new Proxy(current,{
        ownKeys(target){
          if(tracked) metrics.ownKeys++;
          return Reflect.ownKeys(target);
        },
        getOwnPropertyDescriptor(target,key){
          if(tracked && typeof key==="string") metrics.keyDescriptorReads++;
          return Reflect.getOwnPropertyDescriptor(target,key);
        }
      });
      return parsed;
    },
    stringify(value){stringifyCount++;return nativeJSON.stringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url:"https://m1.amap.com/ws/c3frontend/af-launch/page/main?fixture=empty-object-fast-path"},
    $response:{body:nativeJSON.stringify(body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  tracked=false;
  const output=doneResult&&doneResult.body?nativeJSON.parse(doneResult.body):null;
  return {doneResult,parseCount,stringifyCount,metrics,output};
}
process.stdout.write(nativeJSON.stringify({
 dirty:run(payload.dirty),
 alreadyEmpty:run(payload.alreadyEmpty)
}));
""";
        dirty_data = {"key_%03d" % i: i for i in range(250)}
        result = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({
                "dirty": {"data": {"modules": {"C1EndNaviEngine": {"data": dirty_data}}}},
                "alreadyEmpty": {"data": {"modules": {"C1EndNaviEngine": {"data": {}}}}},
            }),
            text=True, capture_output=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        results = json.loads(result.stdout)
        dirty = results["dirty"]
        self.assertEqual(dirty["parseCount"], 1)
        self.assertEqual(dirty["stringifyCount"], 1)
        self.assertLessEqual(dirty["metrics"]["keyDescriptorReads"], 2)
        self.assertEqual(dirty["output"]["data"]["modules"]["C1EndNaviEngine"]["data"], {})
        empty = results["alreadyEmpty"]
        self.assertEqual(empty["parseCount"], 1)
        self.assertEqual(empty["stringifyCount"], 0)
        self.assertEqual(empty["metrics"]["keyDescriptorReads"], 0)
        self.assertEqual(empty["doneResult"], {})

    def test_supported_noop_response_skips_stringify(self):
        body = {"data": {"common_data": {
            "bus_plan_bottom_event": {"data": []},
            "bus_plan_segment_event": {"data": []}
        }, "front_end": {"assistant": []}}}
        result = self.run_script(
            "https://m1.amap.com/ws/aos/perception/publicTravel/beforeNavi?x=1",
            json.dumps(body)
        )
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_noop_in_place_compaction_skips_stringify(self):
        body = {"data": {
            "cardList": [{"dataKey": "ContinueNavigationCard"}],
            "mapBizList": [{"dataKey": "FindCarVirtualCard"}]
        }}
        result = self.run_script(
            "https://m1.amap.com/ws/faas/amap-navigation/main-page?x=1",
            json.dumps(body)
        )
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_real_compaction_serializes_once_and_preserves_kept_items(self):
        body = {"data": {
            "cardList": [
                {"dataKey": "AdvertisementCard"},
                {"dataKey": "ContinueNavigationCard"}
            ],
            "mapBizList": [{"dataKey": "FindCarVirtualCard"}]
        }}
        result = self.run_script(
            "https://m1.amap.com/ws/faas/amap-navigation/main-page?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x["dataKey"] for x in output["data"]["cardList"]], ["ContinueNavigationCard"])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_repeated_splash_values_skip_stringify(self):
        body = {"data": {"ad": [{
            "set": {"setting": {"display_time": 0}},
            "creative": [{"start_time": 3818332800, "end_time": 3818419199}]
        }]}}
        result = self.run_script(
            "https://m1.amap.com/ws/valueadded/alimama/splash_screen?x=1",
            json.dumps(body)
        )
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_delete_missing_promotion_fields_skips_stringify(self):
        result = self.run_script(
            "https://m1.amap.com/ws/promotion-web/resource?x=1",
            json.dumps({"data": {"unrelated": 1}})
        )
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_actual_promotion_delete_serializes_once(self):
        result = self.run_script(
            "https://m1.amap.com/ws/promotion-web/resource?x=1",
            json.dumps({"data": {"alpha": {"id": 1}, "keep": 2}})
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"], {"keep": 2})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_before_navi_keeps_existing_mutation(self):
        body = {"data": {"common_data": {
            "bus_plan_bottom_event": {"data": [{"id": 1}]},
            "bus_plan_segment_event": {"data": [{"id": 2}]}
        }, "front_end": {"assistant": [{"id": "promo"}]}}}
        result = self.run_script(
            "https://m1.amap.com/ws/aos/perception/publicTravel/beforeNavi?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["common_data"]["bus_plan_bottom_event"]["data"], [])
        self.assertEqual(output["data"]["common_data"]["bus_plan_segment_event"]["data"], [])
        self.assertEqual(output["data"]["front_end"]["assistant"], [])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_search_hotword_route_is_reachable_and_clears_header_hotwords(self):
        body = {"data": {"headerHotWord": [{"id": 1}, {"id": 2}]}}
        result = self.run_script(
            "https://m1.amap.com/ws/shield/search_bff/hotword?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["headerHotWord"], [])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_splash_route_is_reachable_and_disables_creative_display(self):
        body = {"data": {"ad": [{
            "set": {"setting": {"display_time": 10}},
            "creative": [{"start_time": 1, "end_time": 2}]
        }]}}
        result = self.run_script(
            "https://m1.amap.com/ws/valueadded/alimama/splash_screen?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        ad = output["data"]["ad"][0]
        self.assertEqual(ad["set"]["setting"]["display_time"], 0)
        self.assertEqual(ad["creative"][0]["start_time"], 3818332800)
        self.assertEqual(ad["creative"][0]["end_time"], 3818419199)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_splash_route_caches_nested_creative_references_and_optimizer_repairs_upstream_form(self):
        source = SOURCE.read_text(encoding="utf-8")
        marker = "// loon-change: Amap splash creative nested reference cache v1"
        self.assertEqual(source.count(marker), 1)
        start = source.index('} else if (isAmapRoute26) {')
        end = source.index("\n}", start) + 2
        block = source[start:end]
        self.assertIn("const splashAds = obj?.data?.ad;", block)
        self.assertIn("const setting = item.set.setting;", block)
        self.assertIn("const creative = item.creative[0];", block)
        self.assertEqual(block.count("item.creative[0]"), 1)
        self.assertIn('setIfDifferent(creative, "start_time", 3818332800);', block)
        self.assertIn('setIfDifferent(creative, "end_time", 3818419199);', block)
        self.assertEqual(optimize_source(source), source)

        upstream = """} else if (isAmapRoute26) {
  // 开屏广告
  if (obj?.data?.ad?.length > 0) {
    for (let item of obj.data.ad) {
      setIfDifferent(item.set.setting, "display_time", 0);
      setIfDifferent(item.creative[0], "start_time", 3818332800); // Unix 时间戳 2090-12-31 00:00:00
      setIfDifferent(item.creative[0], "end_time", 3818419199); // Unix 时间戳 2090-12-31 23:59:59
    }
  }
}"""
        damaged = source.replace(block, upstream, 1)
        self.assertNotEqual(damaged, source)
        repaired = optimize_source(damaged)
        self.assertIn(marker, repaired)
        self.assertIn("const creative = item.creative[0];", repaired)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_optimizer_repairs_missing_supported_routes_after_upstream_refresh(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        damaged = source.replace('  url.includes("/shield/search_bff/hotword") ||\n', "", 1)
        self.assertNotEqual(damaged, source)
        repaired = optimize_source(damaged)
        self.assertIn('url.includes("/shield/search_bff/hotword")', repaired)
        self.assertIn('url.includes("/valueadded/alimama/splash_screen")', repaired)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_specialized_compaction_modes_remove_per_item_callbacks(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(COMPACTION_MARKER), 1)
        self.assertEqual(source.count("compactInPlace("), 16)
        for mode, count in (
            ("withoutSchema", 1), ("homeCards", 1), ("findCar", 1),
            ("dynamicAds", 4), ("nonMusic", 1), ("myOrder", 1),
            ("myOrderEntrance1", 1), ("myOrderEntrance2", 1),
            ("nearbyModules", 1), ("searchContent", 1),
            ("suggestions", 1), ("citySuggestions", 1),
        ):
            self.assertEqual(source.count(', "' + mode + '")'), count)
        self.assertNotRegex(
            source,
            r'compactInPlace\([^,\n]+,\s*(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>',
        )
        self.assertIn("const length = items.length;", source)
        self.assertEqual(optimize_source(source), source)

    def test_homepage_card_modes_keep_only_expected_items_and_order(self):
        body = {"data": {
            "cardList": [
                {"dataKey": "ContinueNavigationCard"},
                {"dataKey": "PromotionCard"},
                {"dataKey": "FrequentLocation"},
                {"dataKey": "LoginCard"},
            ],
            "mapBizList": [
                {"dataKey": "FindCarVirtualCard"},
                {"dataKey": "PromotionCard"},
            ],
        }}
        result = self.run_script(
            "https://m1.amap.com/ws/faas/amap-navigation/main-page?x=1",
            json.dumps(body),
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(
            [item["dataKey"] for item in output["data"]["cardList"]],
            ["ContinueNavigationCard", "FrequentLocation", "LoginCard"],
        )
        self.assertEqual(
            [item["dataKey"] for item in output["data"]["mapBizList"]],
            ["FindCarVirtualCard"],
        )
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_search_card_filter_uses_specialized_direct_loop_and_optimizer_repairs_upstream_form(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        self.assertIn(COMPACTION_MARKER, source)
        self.assertIn('compactInPlace(list.content, "searchContent")', source)
        self.assertIn('const itemType = item?.item_type;', source)
        self.assertNotIn('compactInPlace(list.content, (', source)
        self.assertEqual(optimize_source(source), SOURCE.read_text(encoding="utf-8"))

        damaged = source.replace(
            'compactInPlace(list.content, "searchContent")',
            'compactInPlace(list.content, (item) => item?.item_type !== "brandAdCard" && item?.item_type !== "toplist_al");',
            1,
        )
        self.assertNotEqual(damaged, source)
        repaired = optimize_source(damaged)
        self.assertIn('compactInPlace(list.content, "searchContent")', repaired)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_search_suggestion_modes_cache_tip_reference_in_direct_loops(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        start = 'if (url.includes("/shield/search_poi/sug")) {'
        end = '} else if (url.includes("/shield/search_poi/tips_operation_location")) {'
        i = source.index(start)
        j = source.index(end, i + len(start))
        block = source[i:j]
        self.assertIn('compactInPlace(tipList, "suggestions")', block)
        self.assertIn("const tipList = obj?.tip_list;", block)
        self.assertIn('compactInPlace(cityTips, "citySuggestions")', block)
        self.assertIn("const cityList = obj?.city_list;", block)
        self.assertIn("const cityListLength = cityList.length;", block)
        self.assertEqual(source.count("const tip = item?.tip;"), 2)
        self.assertNotIn("item?.tip?.", source)
        self.assertEqual(source.count("// loon-change: Amap suggestion scalar property cache v1"), 2)
        self.assertEqual(source.count("const datatypeSpec = tip?.datatype_spec;"), 2)
        self.assertEqual(source.count("const resultType = tip?.result_type;"), 2)
        self.assertEqual(source.count("const taskTag = tip?.task_tag;"), 1)
        self.assertNotIn("tip?.result_type !==", source)
        self.assertNotIn("tip?.task_tag !==", source)
        self.assertEqual(optimize_source(source), SOURCE.read_text(encoding="utf-8"))

        upstream_block = """if (url.includes("/shield/search_poi/sug")) {
  if (Array.isArray(obj?.tip_list) && obj.tip_list.length > 0) {
    compactInPlace(obj.tip_list, item =>
      item?.tip?.datatype_spec !== "12" &&
      item?.tip?.result_type !== "ad" &&
      item?.tip?.result_type !== "poi_ad" &&
      item?.tip?.result_type !== "toplist" &&
      item?.tip?.task_tag !== "ad" &&
      item?.tip?.task_tag !== "exct_query_sug_merge_theme" &&
      item?.tip?.task_tag !== "query_sug_merge_theme" &&
      item?.tip?.task_tag !== "sp"
    );
  } else if (Array.isArray(obj?.city_list) && obj.city_list.length > 0) {
    for (const city of obj.city_list) {
      if (Array.isArray(city?.tip_list) && city.tip_list.length > 0) {
        compactInPlace(city.tip_list, item =>
          item?.tip?.datatype_spec !== "12" &&
          item?.tip?.result_type !== "ad" &&
          item?.tip?.result_type !== "poi_ad"
        );
      }
    }
  }
"""
        damaged = source[:i] + upstream_block + source[j:]
        repaired = optimize_source(damaged)
        self.assertIn(COMPACTION_MARKER, repaired)
        self.assertIn('compactInPlace(tipList, "suggestions")', repaired)
        self.assertIn('compactInPlace(cityTips, "citySuggestions")', repaired)
        self.assertEqual(optimize_source(repaired), repaired)

    def test_search_suggestion_filters_use_in_place_compaction(self):
        source = restore_cached_route_dispatch(SOURCE.read_text(encoding="utf-8"))
        start = source.index('if (url.includes("/shield/search_poi/sug")) {')
        end = source.index('} else if (url.includes("/shield/search_poi/tips_operation_location")) {', start)
        block = source[start:end]
        self.assertIn('compactInPlace(tipList, "suggestions")', block)
        self.assertIn("const tipList = obj?.tip_list;", block)
        self.assertIn('compactInPlace(cityTips, "citySuggestions")', block)
        self.assertIn("const cityList = obj?.city_list;", block)
        self.assertIn("const cityListLength = cityList.length;", block)
        self.assertNotIn("newLists", block)
        self.assertNotIn("newTips", block)
        self.assertEqual(optimize_source(source), SOURCE.read_text(encoding="utf-8"))

    def test_city_search_suggestion_filter_preserves_city_and_tip_order(self):
        body = {"city_list": [
            {"city": "A", "tip_list": [
                {"tip": {"datatype_spec": "1", "result_type": "poi"}, "id": 1},
                {"tip": {"datatype_spec": "12", "result_type": "poi"}, "id": 2},
                {"tip": {"datatype_spec": "1", "result_type": "ad"}, "id": 3},
                {"tip": {"datatype_spec": "1", "result_type": "poi"}, "id": 4}
            ]},
            {"city": "B", "tip_list": [
                {"tip": {"datatype_spec": "1", "result_type": "poi"}, "id": 5}
            ]}
        ]}
        result = self.run_script(
            "https://m1.amap.com/ws/shield/search_poi/sug?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([city["city"] for city in output["city_list"]], ["A", "B"])
        self.assertEqual([x["id"] for x in output["city_list"][0]["tip_list"]], [1, 4])
        self.assertEqual([x["id"] for x in output["city_list"][1]["tip_list"]], [5])

    def test_search_suggestion_filter_preserves_kept_item_order(self):
        body = {"tip_list": [
            {"tip": {"datatype_spec": "1", "result_type": "poi", "task_tag": "normal"}, "id": 1},
            {"tip": {"datatype_spec": "12", "result_type": "poi", "task_tag": "normal"}, "id": 2},
            {"tip": {"datatype_spec": "1", "result_type": "ad", "task_tag": "normal"}, "id": 3},
            {"tip": {"datatype_spec": "1", "result_type": "poi", "task_tag": "normal"}, "id": 4}
        ]}
        result = self.run_script(
            "https://m1.amap.com/ws/shield/search_poi/sug?x=1",
            json.dumps(body)
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x["id"] for x in output["tip_list"]], [1, 4])


if __name__ == "__main__":
    unittest.main()


class AmapSuggestionListReferenceCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(SUGGESTION_LIST_CACHE_MARKER, source)
        self.assertEqual(optimize_suggestion_list_reference_cache(source), source)
        damaged = source.replace("const cityListLength = cityList.length;", "const cityListLength = 0;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_suggestion_list_reference_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Amap suggestion reference-cache tests")
    def test_city_list_reference_and_length_are_read_once_and_order_is_preserved(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let done,cityListReads=0,lengthReads=0,track=false;
const body={city_list:[
  {name:"A",tip_list:[
    {tip:{datatype_spec:"1",result_type:"poi"},id:1},
    {tip:{datatype_spec:"12",result_type:"poi"},id:2},
    {tip:{datatype_spec:"1",result_type:"poi"},id:3}
  ]},
  {name:"B",tip_list:[{tip:{datatype_spec:"1",result_type:"poi"},id:4}]}
]};
const context={$request:{url:"https://m1.amap.com/ws/shield/search_poi/sug?city-cache=1"},
  $response:{body:nativeStringify(body)},$done(value){done=value;},
  console:{log(){},warn(){},error(){}}};
context.JSON={
  parse(raw){
    const parsed=nativeParse(raw),list=parsed.city_list;
    const proxy=new Proxy(list,{get(target,key,receiver){
      if(track&&key==="length")lengthReads++;
      return Reflect.get(target,key,receiver);
    }});
    Object.defineProperty(parsed,"city_list",{configurable:true,enumerable:true,
      get(){if(track)cityListReads++;return proxy;}});
    track=true;return parsed;
  },
  stringify(value){track=false;return nativeStringify(value);}
};
vm.runInNewContext(source,context,{timeout:5000});
const output=nativeParse(done.body);
process.stdout.write(nativeStringify({cityListReads,lengthReads,kept:output.city_list.map(c=>c.tip_list.map(x=>x.id))}));
"""
        completed = subprocess.run([NODE, "-e", runner, str(SOURCE)],
            capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["cityListReads"], 1)
        self.assertEqual(result["lengthReads"], 1)
        self.assertEqual(result["kept"], [[1, 3], [4]])
