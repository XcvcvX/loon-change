import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from tools.optimize_bilibili import PGC_MODULE_CACHE_MARKER, PROFILE_COMPACTION_MARKER, PROFILE_VIP_NOOP_WRITES_MARKER, ROUTE_DISPATCH_MARKER, STORY_FEED_LENGTH_MARKER, SPLASH_NOOP_WRITES_MARKER, optimize_pgc_module_cache, optimize_profile_compaction, optimize_profile_vip_noop_writes, optimize_story_feed_single_length, optimize_splash_fixed_field_noop_writes, optimize_source
NODE = shutil.which("node")
SOURCE = ROOT / "scripts" / "bilibili" / "bilibili-json.js"


@unittest.skipUnless(NODE, "Node.js is required for Bilibili response runtime tests")
class BilibiliResponseCompactionTests(unittest.TestCase):
    def run_body(self, url, body, guard_object_keys=False, guard_array_callbacks=False, track_profile_array_lengths=False, track_story_array_lengths=False, track_pgc_properties=False, track_splash_item_writes=False, track_vip_writes=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const NativeJSON = JSON;
let numericWrites = 0, parseCalls = 0, stringifyCalls = 0;
const splashPropertyMetrics = { duration: 0, enable_pre_download: 0, begin_time: 0, end_time: 0 };
const vipPropertyMetrics = { vip_type: 0, type: 0, status: 0, due_date: 0, label: 0, nickname_color: 0, role: 0 };
const profileLengthMetrics = {
  sections: { reads: 0, writes: 0 },
  items: { reads: 0, writes: 0 }
};
const storyFeedLengthMetrics = { reads: 0, writes: 0 };
const pgcPropertyMetrics = { modulesLengthReads: 0, moduleStyleReads: 0, moduleIdReads: 0, moduleItemsReads: 0, itemArrayLengthReads: [] };
let trackPgcProperties = true;
let trackProfileLengths = true;
let trackStoryFeedLengths = true;
const instrumentedJSON = {
  parse(text) {
    parseCalls++;
    const value = NativeJSON.parse(text);
    const splashList = value && value.data && value.data.list;
    if (payload.trackSplashItemWrites && Array.isArray(splashList)) {
      for (let index = 0; index < splashList.length; index++) {
        splashList[index] = new Proxy(splashList[index], {
          set(target, key, next, receiver) {
            if (Object.prototype.hasOwnProperty.call(splashPropertyMetrics, key)) {
              splashPropertyMetrics[key]++;
            }
            return Reflect.set(target, key, next, receiver);
          }
        });
      }
    }
    const list = value && value.data && value.data.items;
    if (Array.isArray(list)) {
      value.data.items = new Proxy(list, {
        get(target, key, receiver) {
          if (payload.trackStoryArrayLengths && trackStoryFeedLengths && key === "length") storyFeedLengthMetrics.reads++;
          return Reflect.get(target, key, receiver);
        },
        set(target, key, next, receiver) {
          if (/^(0|[1-9][0-9]*)$/.test(String(key))) numericWrites++;
          if (payload.trackStoryArrayLengths && trackStoryFeedLengths && key === "length") storyFeedLengthMetrics.writes++;
          return Reflect.set(target, key, next, receiver);
        }
      });
    }
    if (payload.trackPgcProperties) {
      const modules = value?.result?.modules;
      if (Array.isArray(modules)) {
        for (let index = 0; index < modules.length; index++) {
          const module = modules[index];
          const moduleItems = module?.items;
          if (Array.isArray(moduleItems)) {
            const itemIndex = pgcPropertyMetrics.itemArrayLengthReads.length;
            pgcPropertyMetrics.itemArrayLengthReads.push(0);
            module.items = new Proxy(moduleItems, {
              get(target, key, receiver) {
                if (trackPgcProperties && key === "length") pgcPropertyMetrics.itemArrayLengthReads[itemIndex]++;
                return Reflect.get(target, key, receiver);
              }
            });
          }
          modules[index] = new Proxy(module, {
            get(target, key, receiver) {
              if (trackPgcProperties && key === "style") pgcPropertyMetrics.moduleStyleReads++;
              if (trackPgcProperties && key === "module_id") pgcPropertyMetrics.moduleIdReads++;
              if (trackPgcProperties && key === "items") pgcPropertyMetrics.moduleItemsReads++;
              return Reflect.get(target, key, receiver);
            }
          });
        }
        value.result.modules = new Proxy(modules, {
          get(target, key, receiver) {
            if (trackPgcProperties && key === "length") pgcPropertyMetrics.modulesLengthReads++;
            return Reflect.get(target, key, receiver);
          }
        });
      }
    }
    if (payload.trackProfileArrayLengths) {
      const sections = value?.data?.sections_v2;
      if (Array.isArray(sections)) {
        for (let index = 0; index < sections.length; index++) {
          const section = sections[index];
          const items = section?.items;
          if (Array.isArray(items)) {
            section.items = new Proxy(items, {
              get(target, key, receiver) {
                if (trackProfileLengths && key === "length") profileLengthMetrics.items.reads++;
                return Reflect.get(target, key, receiver);
              },
              set(target, key, next, receiver) {
                if (trackProfileLengths && key === "length") profileLengthMetrics.items.writes++;
                return Reflect.set(target, key, next, receiver);
              }
            });
          }
        }
        value.data.sections_v2 = new Proxy(sections, {
          get(target, key, receiver) {
            if (trackProfileLengths && key === "length") profileLengthMetrics.sections.reads++;
            return Reflect.get(target, key, receiver);
          },
          set(target, key, next, receiver) {
            if (trackProfileLengths && key === "length") profileLengthMetrics.sections.writes++;
            return Reflect.set(target, key, next, receiver);
          }
        });
      }
    }
    if (payload.trackVipWrites && value?.data && typeof value.data === "object") {
      const data = value.data;
      const vip = data.vip;
      if (vip && typeof vip === "object" && !Array.isArray(vip)) {
        data.vip = new Proxy(vip, {
          set(target, key, next, receiver) {
            if (Object.prototype.hasOwnProperty.call(vipPropertyMetrics, key) && key !== "vip_type") {
              vipPropertyMetrics[key]++;
            }
            return Reflect.set(target, key, next, receiver);
          }
        });
      }
      value.data = new Proxy(data, {
        set(target, key, next, receiver) {
          if (key === "vip_type") vipPropertyMetrics.vip_type++;
          return Reflect.set(target, key, next, receiver);
        }
      });
    }
    return value;
  },
  stringify(value) {
    stringifyCalls++;
    trackProfileLengths = false;
    trackStoryFeedLengths = false;
    trackPgcProperties = false;
    return NativeJSON.stringify(value);
  }
};
let doneResult;
const context = {
  JSON: instrumentedJSON,
  $request: { url: payload.url },
  __requestUrl: payload.url,
  urlIncludesCount: 0,
  $response: { body: NativeJSON.stringify(payload.body) },
  $done(value) { doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext("const nativeStringIncludes = String.prototype.includes; String.prototype.includes = function(search, position) { if (String(this) === __requestUrl) urlIncludesCount++; return nativeStringIncludes.call(this, search, position); };", context);
if (payload.guardArrayCallbacks) {
  vm.runInContext("Array.prototype.filter = function() { throw new Error('Array.filter callback path remains'); }; Array.prototype.forEach = function() { throw new Error('Array.forEach callback path remains'); }; Array.prototype.sort = function() { throw new Error('Array.sort callback path remains'); };", context);
}
if (payload.guardObjectKeys) {
  vm.runInContext("Object.keys = function() { throw new Error('Object.keys temporary allocation remains'); };", context);
}
vm.runInContext(source, context, { timeout: 5000 });
if (!doneResult) throw new Error("script did not call $done");
const hasBody = typeof doneResult.body === "string";
const output = hasBody ? NativeJSON.parse(doneResult.body) : payload.body;
process.stdout.write(NativeJSON.stringify({
  output, numericWrites, parseCalls, stringifyCalls, hasBody, profileLengthMetrics, storyFeedLengthMetrics, pgcPropertyMetrics, splashPropertyMetrics, vipPropertyMetrics,
  urlIncludesCount: context.urlIncludesCount
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body, "guardObjectKeys": guard_object_keys,
                              "guardArrayCallbacks": guard_array_callbacks,
                              "trackProfileArrayLengths": track_profile_array_lengths,
                              "trackStoryArrayLengths": track_story_array_lengths,
                              "trackPgcProperties": track_pgc_properties,
                              "trackSplashItemWrites": track_splash_item_writes, "trackVipWrites": track_vip_writes}),
            capture_output=True, text=True, check=True, timeout=10,
        )
        return json.loads(completed.stdout)

    def run_script(self, url, items, guard_array_callbacks=False):
        return self.run_body(url, {"data": {"items": items}}, guard_array_callbacks=guard_array_callbacks)

    def test_unsupported_routes_skip_response_json_parsing(self):
        result = self.run_body(
            "https://app.bilibili.com/x/v2/unsupported/large_response",
            {"data": {"items": [{"id": index} for index in range(1000)]}},
        )
        self.assertEqual(result["parseCalls"], 0)
        self.assertEqual(result["stringifyCalls"], 0)
        self.assertEqual(result["urlIncludesCount"], 10)
        self.assertFalse(result["hasBody"])

    def test_supported_route_guard_preserves_all_existing_route_families(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(optimize_source(source), source)
        guard = source.split(ROUTE_DISPATCH_MARKER, 1)[1].split("if (route === 0", 1)[0]
        routes = (
            "/x/resource/show/tab/", "/account/mine?", "/account/mine/ipad",
            "/account/myinfo", "/feed/index?", "/feed/index/story", "/search/square",
            "/splash", "/pgc/page/", "/index/getInfoByRoom",
        )
        for index, route in enumerate(routes, 1):
            self.assertIn(f'url.includes("{route}")', guard)
            self.assertIn(f"route = {index};", guard)
            self.assertEqual(source.count(f'url.includes("{route}")'), 1)
        self.assertLess(source.index("if (route === 0 || !$response.body)"), source.index("JSON.parse($response.body)"))
        self.assertIn("switch (route) {", source)
        dispatch = source.split("// loon-change: Bilibili hot-loop scalar membership v1", 1)[1]
        self.assertNotIn("url.includes(", dispatch)

    def test_supported_routes_are_classified_once_without_post_parse_rescans(self):
        routes = (
            ("/x/resource/show/tab/", {"data": {}}),
            ("/account/mine?x=1", {"data": {}}),
            ("/account/mine/ipad", {"data": {}}),
            ("/account/myinfo", {"data": {}}),
            ("/feed/index?pull=1", {"data": {}}),
            ("/feed/index/story?pull=1", {"data": {}}),
            ("/search/square", {"data": {}}),
            ("/splash/list", {"data": {}}),
            ("/pgc/page/bangumi", {"result": {"modules": []}}),
            ("/index/getInfoByRoom", {"data": {}}),
        )
        for expected_checks, (path, body) in enumerate(routes, 1):
            with self.subTest(path=path):
                result = self.run_body("https://api.bilibili.com" + path, body)
                self.assertEqual(result["urlIncludesCount"], expected_checks)
                self.assertEqual(result["parseCalls"], 1)

    def test_feed_kept_items_are_not_written_back_to_the_same_indices(self):
        items = [{"id": "a", "card_goto": "av"}, {"id": "b", "card_goto": "av"}]
        result = self.run_script("https://app.bilibili.com/x/v2/feed/index?pull=1", items)
        self.assertEqual([item["id"] for item in result["output"]["data"]["items"]], ["a", "b"])
        self.assertEqual(result["numericWrites"], 0)
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 0)
        self.assertFalse(result["hasBody"])

    def test_feed_compaction_writes_only_when_items_shift(self):
        items = [
            {"id": "ad", "card_goto": "banner"},
            {"id": "a", "card_goto": "av"},
            {"id": "b", "card_goto": "av"},
        ]
        result = self.run_script("https://app.bilibili.com/x/v2/feed/index?pull=1", items)
        self.assertEqual([item["id"] for item in result["output"]["data"]["items"]], ["a", "b"])
        self.assertEqual(result["numericWrites"], 2)
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertTrue(result["hasBody"])

    def test_story_feed_reads_array_length_once_and_skips_noop_length_write(self):
        url = "https://app.bilibili.com/x/v2/feed/index/story?pull=1"
        unchanged = self.run_body(
            url,
            {"data": {"items": [
                {"id": "a", "card_goto": "vertical_av"},
                {"id": "b", "card_goto": "vertical_av"},
            ]}},
            track_story_array_lengths=True,
        )
        self.assertEqual(unchanged["storyFeedLengthMetrics"], {"reads": 1, "writes": 0})
        self.assertEqual([item["id"] for item in unchanged["output"]["data"]["items"]], ["a", "b"])
        self.assertEqual(unchanged["stringifyCalls"], 0)
        self.assertFalse(unchanged["hasBody"])

        compacted = self.run_body(
            url,
            {"data": {"items": [
                {"id": "ad", "card_goto": "vertical_ad_av"},
                {"id": "a", "card_goto": "vertical_av"},
                {"id": "live", "card_goto": "vertical_live"},
                {"id": "b", "card_goto": "vertical_av"},
            ]}},
            track_story_array_lengths=True,
        )
        self.assertEqual(compacted["storyFeedLengthMetrics"], {"reads": 1, "writes": 1})
        self.assertEqual([item["id"] for item in compacted["output"]["data"]["items"]], ["a", "b"])
        self.assertEqual(compacted["stringifyCalls"], 1)
        self.assertTrue(compacted["hasBody"])
    def test_story_feed_preserves_kept_items_without_redundant_array_writes(self):
        items = [{"id": "a", "card_goto": "vertical_av"}, {"id": "b", "card_goto": "vertical_av"}]
        result = self.run_script("https://app.bilibili.com/x/v2/feed/index/story?pull=1", items)
        self.assertEqual([item["id"] for item in result["output"]["data"]["items"]], ["a", "b"])
        self.assertEqual(result["numericWrites"], 0)
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 0)
        self.assertFalse(result["hasBody"])

    def test_story_and_pgc_hot_loops_use_scalar_membership(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("// loon-change: Bilibili hot-loop scalar membership v1", source)
        dispatch = source.split("// loon-change: Bilibili hot-loop scalar membership v1", 1)[1]
        story = dispatch.split("case 6: {", 1)[1].split("case 7: {", 1)[0]
        self.assertIn('cardGoto === "vertical_ad_av"', story)
        self.assertIn('cardGoto === "vertical_live"', story)
        self.assertIn('cardGoto === "vertical_pgc"', story)
        self.assertNotIn('["vertical_ad_av", "vertical_live", "vertical_pgc"]', story)
        pgc = dispatch.split("case 9: {", 1)[1].split("case 10: {", 1)[0]
        for module_id in (241, 1283, 1284, 1441):
            self.assertIn((f"(moduleId = i?.module_id) === {module_id}" if module_id == 241 else f"moduleId === {module_id}"), pgc)
        self.assertNotIn("[241, 1283, 1284, 1441]", pgc)

    def test_story_feed_scalar_membership_preserves_exact_filter_behavior(self):
        items = [
            {"id": "ad", "ad_info": {}},
            {"id": "vertical-av", "card_goto": "vertical_ad_av"},
            {"id": "live", "card_goto": "vertical_live"},
            {"id": "pgc", "card_goto": "vertical_pgc"},
            {"id": "kept-ad-live", "card_goto": "vertical_ad_live"},
            {"id": "kept-picture", "card_goto": "vertical_ad_picture"},
            {"id": "kept-normal", "card_goto": "av"},
        ]
        result = self.run_script("https://app.bilibili.com/x/v2/feed/index/story?pull=1", items)
        self.assertEqual(
            [item["id"] for item in result["output"]["data"]["items"]],
            ["kept-ad-live", "kept-picture", "kept-normal"],
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)

    def test_pgc_module_reference_and_length_cache_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(PGC_MODULE_CACHE_MARKER, source)
        self.assertEqual(optimize_pgc_module_cache(source), source)
        for token in (
            "const modules = obj.result?.modules;",
            "const modulesLength = modules?.length || 0;",
            "const moduleStyle = i?.style;",
            "let moduleId;",
            "else if ((moduleId = i?.module_id) === 241 || moduleId === 1283 ||",
            "const moduleItemsLength = moduleItems?.length || 0;",
            'compactBilibiliList(moduleItems, "pgcBanner", moduleItemsLength);',
            'compactBilibiliList(moduleItems, "pgcFunction", moduleItemsLength);',
        ):
            self.assertIn(token, source)

        legacy_block = '''  case 9: {
  // 观影页
  if (obj.result?.modules?.length > 0) {
    const modules = obj.result.modules;
    const modulesLength = modules.length;
    for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {
      const i = modules[moduleRead];
      if (i?.style?.startsWith("banner")) {
        if (i?.items?.length > 0) {
          compactBilibiliList(i.items, "pgcBanner");
        }
      } else if (i?.style?.startsWith("function")) {
        if (i?.items?.length > 0) {
          compactBilibiliList(i.items, "pgcFunction");
        }
      } else if (i?.module_id === 241 || i?.module_id === 1283 ||
                 i?.module_id === 1284 || i?.module_id === 1441) {
        if (i?.items?.length > 0) {
          i.items = [];
          modified = true;
        }
      } else if (i?.style?.startsWith("tip")) {
        if (i?.items?.length > 0) {
          i.items = [];
          modified = true;
        }
      }
    }
  }
    break;
  }'''
        current_block = source[source.index("  case 9: {"):
                               source.index("  case 10: {")]
        legacy = source.replace(current_block, legacy_block + "\n", 1)
        legacy = legacy.replace(
            "function compactBilibiliList(items, mode, knownLength) {\n    const length = knownLength === undefined ? items.length : knownLength;",
            "function compactBilibiliList(items, mode) {\n    const length = items.length;",
            1,
        )
        self.assertNotIn(PGC_MODULE_CACHE_MARKER, legacy)
        self.assertEqual(optimize_pgc_module_cache(legacy), source)

        damaged = source.replace(
            "const modulesLength = modules?.length || 0;",
            "const modulesLength = 0;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "PGC module cache marker/structure drift"):
            optimize_pgc_module_cache(damaged)

    def test_pgc_module_arrays_and_nested_properties_are_read_once(self):
        modules = [
            {"style": "banner", "items": [
                {"link": "https://example.com"},
                {"link": "bilibili://play/1"},
            ]},
            {"style": "function", "items": [
                {"blink": "other://home"},
                {"blink": "bilibili://home"},
            ]},
            {"module_id": 241, "items": [{"id": 1}]},
            {"style": "tip", "items": [{"id": 2}]},
            {"module_id": 100, "items": [{"id": 3}]},
        ]
        result = self.run_body(
            "https://api.bilibili.com/pgc/page/bangumi?build=1",
            {"result": {"modules": modules}},
            guard_array_callbacks=True,
            track_pgc_properties=True,
        )
        metrics = result["pgcPropertyMetrics"]
        self.assertEqual(metrics["modulesLengthReads"], 1)
        self.assertEqual(metrics["moduleStyleReads"], 5)
        self.assertEqual(metrics["moduleIdReads"], 3)
        self.assertEqual(metrics["moduleItemsReads"], 4)
        self.assertEqual(metrics["itemArrayLengthReads"], [1, 1, 1, 1, 0])
        output = result["output"]["result"]["modules"]
        self.assertEqual(output[0]["items"], [{"link": "bilibili://play/1"}])
        self.assertEqual(output[1]["items"], [{"blink": "bilibili://home"}])
        self.assertEqual(output[2]["items"], [])
        self.assertEqual(output[3]["items"], [])
        self.assertEqual(output[4]["items"], [{"id": 3}])
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)

    def test_pgc_module_scalar_membership_preserves_filter_behavior(self):
        modules = [{"module_id": value, "items": [{"id": value}]} for value in (241, 1283, 1284, 1441, 100)]
        result = self.run_body(
            "https://api.bilibili.com/pgc/page/bangumi?build=1",
            {"result": {"modules": modules}},
            guard_array_callbacks=True,
        )
        remaining = result["output"]["result"]["modules"]
        self.assertEqual([item["module_id"] for item in remaining], [241, 1283, 1284, 1441, 100])
        self.assertTrue(all(item["items"] == [] for item in remaining[:4]))
        self.assertEqual(remaining[4]["items"], [{"id": 100}])
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)

    def test_unchanged_tab_profile_splash_and_page_responses_skip_stringify(self):
        cases = [
            (
                "https://app.bilibili.com/x/resource/show/tab/v1?build=1",
                {"data": {
                    "bottom": [{"name": "首页"}, {"name": "动态"}, {"name": "关注"}, {"name": "我的"}],
                    "tab": [{"name": "推荐"}, {"name": "热门"}, {"name": "影视"}, {"name": "动画"}],
                    "top": [{"name": "消息", "pos": 1}]
                }},
            ),
            (
                "https://app.bilibili.com/x/v2/account/mine/ipad?build=1",
                {"data": {
                    "ipad_recommend_sections": [{"id": 789}, {"id": 790}],
                    "ipad_more_sections": [{"id": 797}, {"id": 798}]
                }},
            ),
            (
                "https://app.bilibili.com/x/v2/account/mine?build=1",
                {"data": {
                    "sections_v2": [{"style": 1, "title": "常规服务"}],
                    "vip": {"status": 1}
                }},
            ),
            (
                "https://app.bilibili.com/x/v2/account/myinfo?build=1",
                {"data": {"vip": {"status": 1}}},
            ),
            (
                "https://app.bilibili.com/x/v2/splash/list?build=1",
                {"data": {
                    "max_time": 0,
                    "min_interval": 31536000,
                    "pull_interval": 31536000,
                    "list": [{
                        "duration": 0, "enable_pre_download": False,
                        "begin_time": 3818332800, "end_time": 3818419199
                    }]
                }},
            ),
            (
                "https://app.bilibili.com/x/v2/search/square?build=1",
                {"data": {"type": "history", "title": "搜索历史", "search_hotword_revision": 2}},
            ),
            (
                "https://api.bilibili.com/pgc/page/bangumi?build=1",
                {"result": {"modules": [
                    {"style": "banner", "items": [{"link": "bilibili://play/1"}]},
                    {"style": "function", "items": [{"blink": "bilibili://home"}]},
                    {"module_id": 100, "items": [{"id": 1}]}
                ]}},
            ),
            (
                "https://api.live.bilibili.com/xlive/app-room/v1/index/getInfoByRoom?build=1",
                {"data": {
                    "shopping_info": {"is_show": 0},
                    "new_tab_info": {"outer_list": [{"biz_id": 1}]}
                }},
            ),
        ]
        for url, body in cases:
            with self.subTest(url=url):
                result = self.run_body(url, body)
                self.assertEqual(result["parseCalls"], 1)
                self.assertEqual(result["stringifyCalls"], 0)
                self.assertFalse(result["hasBody"])


    def test_splash_fixed_fields_skip_same_value_property_writes(self):
        url = "https://app.bilibili.com/x/v2/splash/list?build=1"
        clean = self.run_body(
            url,
            {"data": {"list": [{
                "duration": 0,
                "enable_pre_download": False,
                "begin_time": 3818332800,
                "end_time": 3818419199,
            }]}},
            track_splash_item_writes=True,
        )
        self.assertEqual(
            clean["splashPropertyMetrics"],
            {"duration": 0, "enable_pre_download": 0, "begin_time": 0, "end_time": 0},
        )
        self.assertEqual(clean["parseCalls"], 1)
        self.assertEqual(clean["stringifyCalls"], 0)
        self.assertFalse(clean["hasBody"])

        partially_dirty = self.run_body(
            url,
            {"data": {"list": [{
                "duration": 1,
                "enable_pre_download": False,
                "begin_time": 0,
                "end_time": 3818419199,
            }]}},
            track_splash_item_writes=True,
        )
        self.assertEqual(
            partially_dirty["splashPropertyMetrics"],
            {"duration": 1, "enable_pre_download": 0, "begin_time": 1, "end_time": 0},
        )
        self.assertEqual(partially_dirty["parseCalls"], 1)
        self.assertEqual(partially_dirty["stringifyCalls"], 1)
        self.assertTrue(partially_dirty["hasBody"])
        item = partially_dirty["output"]["data"]["list"][0]
        self.assertEqual(item, {
            "duration": 0,
            "enable_pre_download": False,
            "begin_time": 3818332800,
            "end_time": 3818419199,
        })

    def test_tab_filter_and_sort_mutations_still_serialize_once(self):
        result = self.run_body(
            "https://app.bilibili.com/x/resource/show/tab/v1?build=1",
            {"data": {
                "bottom": [{"name": "我的"}, {"name": "广告"}, {"name": "首页"}],
                "tab": [{"name": "热门"}, {"name": "推荐"}],
                "top": [{"name": "活动"}, {"name": "消息", "pos": 5}]
            }},
            guard_array_callbacks=True,
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertTrue(result["hasBody"])
        self.assertEqual([x["name"] for x in result["output"]["data"]["bottom"]], ["首页", "我的"])
        self.assertEqual([x["name"] for x in result["output"]["data"]["tab"]], ["推荐", "热门"])
        self.assertEqual(result["output"]["data"]["top"], [{"name": "消息", "pos": 1}])

    def test_profile_vip_mutations_still_apply_once(self):
        result = self.run_body(
            "https://app.bilibili.com/x/v2/account/mine?build=1",
            {"data": {
                "rework_v1": {"ad": 1},
                "sections_v2": [
                    {"style": 1, "title": "更多服务", "button": {"text": "open"},
                     "items": [
                         {"uri": "user_center/setting"},
                         {"uri": "user_center/feedback"},
                         {"uri": "user_center/other"}
                     ]},
                    {"style": 4, "title": "隐藏区"}
                ],
                "vip": {"status": 0}
            }},
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertTrue(result["hasBody"])
        data = result["output"]["data"]
        self.assertNotIn("rework_v1", data)
        self.assertEqual(len(data["sections_v2"]), 1)
        self.assertNotIn("button", data["sections_v2"][0])
        self.assertNotIn("title", data["sections_v2"][0])
        self.assertEqual([x["uri"] for x in data["sections_v2"][0]["items"]],
                         ["user_center/setting", "user_center/feedback"])
        self.assertEqual(data["vip"]["status"], 1)

    def test_profile_vip_scalar_fields_skip_same_value_writes_but_status_still_transitions(self):
        profile_url = "https://app.bilibili.com/x/v2/account/mine?build=1"
        expected_label = {
            "path": "",
            "text": "年度大会员",
            "label_theme": "annual_vip",
            "text_color": "#FFFFFF",
            "bg_style": 1,
            "bg_color": "#FB7299",
            "border_color": "",
            "image": "https://i0.hdslb.com/bfs/vip/8d4f8bfc713826a5412a0a27eaaac4d6b9ede1d9.png",
        }
        profile = self.run_body(
            profile_url,
            {"data": {"vip_type": 2, "vip": {
                "status": 0, "type": 2, "due_date": 3818419199,
                "label": expected_label, "nickname_color": "#FB7299", "role": 3,
            }}},
            track_vip_writes=True,
        )
        self.assertEqual(profile["vipPropertyMetrics"], {
            "vip_type": 0, "type": 0, "status": 1, "due_date": 0,
            "label": 1, "nickname_color": 0, "role": 0,
        })
        self.assertEqual(profile["parseCalls"], 1)
        self.assertEqual(profile["stringifyCalls"], 1)
        self.assertTrue(profile["hasBody"])
        profile_vip = profile["output"]["data"]["vip"]
        self.assertEqual(profile["output"]["data"]["vip_type"], 2)
        self.assertEqual(profile_vip, {
            "status": 1, "type": 2, "due_date": 3818419199,
            "label": expected_label, "nickname_color": "#FB7299", "role": 3,
        })

        myinfo = self.run_body(
            "https://app.bilibili.com/x/v2/account/myinfo?build=1",
            {"data": {"vip": {"status": 0, "type": 2, "due_date": 3818419199, "role": 3}}},
            track_vip_writes=True,
        )
        self.assertEqual(myinfo["vipPropertyMetrics"], {
            "vip_type": 0, "type": 0, "status": 1, "due_date": 0,
            "label": 0, "nickname_color": 0, "role": 0,
        })
        self.assertEqual(myinfo["output"]["data"]["vip"], {
            "status": 1, "type": 2, "due_date": 3818419199, "role": 3,
        })
        self.assertEqual(myinfo["parseCalls"], 1)
        self.assertEqual(myinfo["stringifyCalls"], 1)
        self.assertTrue(myinfo["hasBody"])

    def test_profile_vip_scalar_fields_still_normalize_each_mismatched_value(self):
        result = self.run_body(
            "https://app.bilibili.com/x/v2/account/mine?build=1",
            {"data": {"vip_type": 0, "vip": {
                "status": 0, "type": 0, "due_date": 0, "label": {},
                "nickname_color": "#000000", "role": 0,
            }}},
            track_vip_writes=True,
        )
        self.assertEqual(result["vipPropertyMetrics"], {
            "vip_type": 1, "type": 1, "status": 1, "due_date": 1,
            "label": 1, "nickname_color": 1, "role": 1,
        })
        self.assertEqual(result["output"]["data"]["vip_type"], 2)
        vip = result["output"]["data"]["vip"]
        self.assertEqual(vip["status"], 1)
        self.assertEqual(vip["type"], 2)
        self.assertEqual(vip["due_date"], 3818419199)
        self.assertEqual(vip["nickname_color"], "#FB7299")
        self.assertEqual(vip["role"], 3)
        self.assertEqual(vip["label"]["text"], "年度大会员")
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)

    def test_profile_compaction_reads_lengths_once_and_only_writes_when_shrinking(self):
        url = "https://app.bilibili.com/x/v2/account/mine?build=1"
        unchanged_lengths = self.run_body(
            url,
            {"data": {"sections_v2": [
                {"style": 1, "title": "更多服务", "items": [
                    {"uri": "user_center/feedback"},
                    {"uri": "user_center/setting"},
                ]},
                {"style": 1, "title": "其他服务"},
            ]}},
            track_profile_array_lengths=True,
        )
        metrics = unchanged_lengths["profileLengthMetrics"]
        self.assertEqual(metrics["sections"], {"reads": 1, "writes": 0})
        self.assertEqual(metrics["items"], {"reads": 1, "writes": 0})
        self.assertEqual(
            [item["uri"] for item in unchanged_lengths["output"]["data"]["sections_v2"][0]["items"]],
            ["user_center/feedback", "user_center/setting"],
        )
        self.assertEqual(unchanged_lengths["stringifyCalls"], 1)

        compacted = self.run_body(
            url,
            {"data": {"sections_v2": [
                {"style": 1, "title": "更多服务", "items": [
                    {"uri": "user_center/setting"},
                    {"uri": "user_center/other"},
                    {"uri": "user_center/feedback"},
                ]},
                {"style": 4, "title": "隐藏区"},
            ]}},
            track_profile_array_lengths=True,
        )
        metrics = compacted["profileLengthMetrics"]
        self.assertEqual(metrics["sections"], {"reads": 1, "writes": 1})
        self.assertEqual(metrics["items"], {"reads": 1, "writes": 1})
        data = compacted["output"]["data"]
        self.assertEqual(len(data["sections_v2"]), 1)
        self.assertEqual(
            [item["uri"] for item in data["sections_v2"][0]["items"]],
            ["user_center/setting", "user_center/feedback"],
        )
        self.assertEqual(compacted["stringifyCalls"], 1)

    def test_search_square_and_live_room_key_checks_do_not_allocate_object_keys(self):
        search = self.run_body(
            "https://app.bilibili.com/x/v2/search/square?build=1",
            {"data": {"type": "history", "title": "搜索历史", "search_hotword_revision": 2}},
            guard_object_keys=True,
        )
        self.assertEqual(search["stringifyCalls"], 0)
        self.assertFalse(search["hasBody"])

        live = self.run_body(
            "https://api.live.bilibili.com/xlive/app-room/v1/index/getInfoByRoom?build=1",
            {"data": {"shopping_info": {"is_show": 0}}},
            guard_object_keys=True,
        )
        self.assertEqual(live["stringifyCalls"], 0)
        self.assertFalse(live["hasBody"])

    def test_live_room_cleanup_marks_only_real_changes(self):
        result = self.run_body(
            "https://api.live.bilibili.com/xlive/app-room/v1/index/getInfoByRoom?build=1",
            {"data": {
                "activity_banner_info": {"ad": 1},
                "shopping_info": {"is_show": 1, "extra": "remove"},
                "new_tab_info": {"outer_list": [{"biz_id": 33}, {"biz_id": 1}]}
            }},
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        data = result["output"]["data"]
        self.assertNotIn("activity_banner_info", data)
        self.assertEqual(data["shopping_info"], {"is_show": 0})
        self.assertEqual(data["new_tab_info"]["outer_list"], [{"biz_id": 1}])

    def test_compaction_loops_cache_array_lengths_and_guard_same_index_writes(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("if (write !== read) items[write] = item;", source)
        self.assertIn("function compactBilibiliList(items, mode, knownLength)", source)
        self.assertIn("const length = knownLength === undefined ? items.length : knownLength;", source)
        self.assertIn("for (let read = 0; read < length; read++)", source)
        self.assertNotIn("items[write++]", source)
        self.assertNotIn("sections[sectionWrite++]", source)
        self.assertNotIn("items[itemWrite++]", source)
        self.assertNotIn("Object.keys(", source)
        self.assertIn("function countOwnEnumerableKeys(target, limit)", source)



    def test_callback_free_list_modes_and_routes(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("// loon-change: Bilibili callback-free response list compaction v1", source)
        self.assertIn("function compactBilibiliList(items, mode, knownLength)", source)
        self.assertNotIn("function filterInPlace(", source)
        self.assertNotIn("filterTracked(", source)
        self.assertNotIn("filterAndSortAllowed(", source)
        self.assertNotIn(".forEach(", source)
        self.assertNotIn(".sort(", source)

        ipad = self.run_body(
            "https://app.bilibili.com/x/v2/account/mine/ipad?build=1",
            {"data": {
                "ipad_recommend_sections": [{"id": 789}, {"id": 791}, {"id": 790}],
                "ipad_more_sections": [{"id": 799}, {"id": 797}, {"id": 798}],
            }},
            guard_array_callbacks=True,
        )
        self.assertEqual([item["id"] for item in ipad["output"]["data"]["ipad_recommend_sections"]], [789, 790])
        self.assertEqual([item["id"] for item in ipad["output"]["data"]["ipad_more_sections"]], [797, 798])

        feed = self.run_body(
            "https://app.bilibili.com/x/v2/feed/index?build=1",
            {"data": {"items": [
                {"id": "ad", "card_goto": "banner"},
                {"id": "keep", "card_goto": "av"},
            ]}},
            guard_array_callbacks=True,
        )
        self.assertEqual([item["id"] for item in feed["output"]["data"]["items"]], ["keep"])

        live = self.run_body(
            "https://api.live.bilibili.com/xlive/app-room/v1/index/getInfoByRoom?build=1",
            {"data": {"new_tab_info": {"outer_list": [{"biz_id": 33}, {"biz_id": 1}]}}},
            guard_array_callbacks=True,
        )
        self.assertEqual(live["output"]["data"]["new_tab_info"]["outer_list"], [{"biz_id": 1}])

        splash = self.run_body(
            "https://app.bilibili.com/x/v2/splash/list?build=1",
            {"data": {"list": [
                {"duration": 2, "enable_pre_download": True, "begin_time": 1, "end_time": 2}
            ]}},
            guard_array_callbacks=True,
        )
        self.assertEqual(splash["output"]["data"]["list"][0]["duration"], 0)

        pgc = self.run_body(
            "https://api.bilibili.com/pgc/page/bangumi?build=1",
            {"result": {"modules": [
                {"style": "banner", "items": [{"link": "https://example.com"}, {"link": "bilibili://play/1"}]},
                {"style": "function", "items": [{"blink": "other://home"}, {"blink": "bilibili://home"}]},
                {"style": "tip", "items": [{"id": 1}]},
            ]}},
            guard_array_callbacks=True,
        )
        modules = pgc["output"]["result"]["modules"]
        self.assertEqual(modules[0]["items"], [{"link": "bilibili://play/1"}])
        self.assertEqual(modules[1]["items"], [{"blink": "bilibili://home"}])
        self.assertEqual(modules[2]["items"], [])


    def test_optimizer_is_idempotent_and_fails_closed_on_route_drift(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(optimize_source(source), source)
        damaged = source.replace(
            'compactBilibiliList(obj.data.bottom, "bottomTab");',
            'compactBilibiliList(obj.data.bottom, "unknownMode");',
            1,
        )
        with self.assertRaises(ValueError):
            optimize_source(damaged)

    def test_profile_compaction_optimizer_is_idempotent_and_regenerates_legacy_form(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(PROFILE_COMPACTION_MARKER, source)
        self.assertEqual(optimize_profile_compaction(source), source)

        legacy = source.replace(
            "  // loon-change: Bilibili profile compaction array length snapshot v1\n"
            "  const sections = obj?.data?.sections_v2;\n"
            "  const originalSectionLength = sections?.length || 0;\n"
            "  if (originalSectionLength > 0) {",
            "  if (obj?.data?.sections_v2?.length > 0) {\n"
            "    const sections = obj.data.sections_v2;\n"
            "    const originalSectionLength = sections.length;",
            1,
        )
        legacy = legacy.replace(
            "    for (let sectionRead = 0; sectionRead < originalSectionLength; sectionRead++) {",
            "    for (let sectionRead = 0, sectionLength = sections.length; sectionRead < sectionLength; sectionRead++) {",
            1,
        )
        legacy = legacy.replace(
            "              const items = item?.items;\n"
            "              const originalItemsLength = items?.length || 0;\n"
            "              if (originalItemsLength > 0) {",
            "              if (item?.items?.length > 0) {\n"
            "                const items = item.items;\n"
            "                const originalItemsLength = items.length;",
            1,
        )
        legacy = legacy.replace(
            "                if (itemWrite !== originalItemsLength) {\n"
            "                  items.length = itemWrite;\n"
            "                  modified = true;\n"
            "                }",
            "                items.length = itemWrite;\n"
            "                if (itemWrite !== originalItemsLength) modified = true;",
            1,
        )
        legacy = legacy.replace(
            "    if (sectionWrite !== originalSectionLength) {\n"
            "      sections.length = sectionWrite;\n"
            "      modified = true;\n"
            "    }",
            "    sections.length = sectionWrite;\n"
            "    if (sectionWrite !== originalSectionLength) modified = true;",
            1,
        )
        self.assertNotIn(PROFILE_COMPACTION_MARKER, legacy)
        self.assertEqual(optimize_profile_compaction(legacy), source)

        damaged = source.replace(
            "if (sectionWrite !== originalSectionLength) {",
            "if (sectionWrite > originalSectionLength) {",
            1,
        )
        with self.assertRaisesRegex(ValueError, "profile compaction length guard drift"):
            optimize_profile_compaction(damaged)

    def test_story_feed_length_optimizer_is_idempotent_migrates_legacy_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(STORY_FEED_LENGTH_MARKER, source)
        self.assertEqual(optimize_story_feed_single_length(source), source)

        legacy = source.replace(
            "  // loon-change: Bilibili story-feed array length single-read v1\n"
            "  const items = obj?.data?.items;\n"
            "  const originalItemLength = items?.length || 0;\n"
            "  if (originalItemLength > 0) {\n"
            "    // vertical_live 直播内容\n"
            "    // vertical_pgc 大会员专享",
            "  if (obj?.data?.items?.length > 0) {\n"
            "    // vertical_live 直播内容\n"
            "    // vertical_pgc 大会员专享\n"
            "    const items = obj.data.items;\n"
            "    const originalItemLength = items.length;",
            1,
        )
        legacy = legacy.replace(
            "for (let itemRead = 0; itemRead < originalItemLength; itemRead++) {",
            "for (let itemRead = 0, itemLength = items.length; itemRead < itemLength; itemRead++) {",
            1,
        )
        legacy = legacy.replace(
            "    if (itemWrite !== originalItemLength) {\n"
            "      items.length = itemWrite;\n"
            "      modified = true;\n"
            "    }",
            "    items.length = itemWrite;\n"
            "    if (itemWrite !== originalItemLength) modified = true;",
            1,
        )
        self.assertNotIn(STORY_FEED_LENGTH_MARKER, legacy)
        self.assertEqual(optimize_story_feed_single_length(legacy), source)

        damaged = source.replace(
            "for (let itemRead = 0; itemRead < originalItemLength; itemRead++)",
            "for (let itemRead = 0; itemRead < items.length; itemRead++)",
            1,
        )
        with self.assertRaisesRegex(ValueError, "story-feed length-cache marker/structure drift"):
            optimize_story_feed_single_length(damaged)


class BilibiliProfileVipWriteOptimizerTests(unittest.TestCase):
    def test_profile_vip_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(PROFILE_VIP_NOOP_WRITES_MARKER, source)
        self.assertEqual(optimize_profile_vip_noop_writes(source), source)
        damaged = source.replace(
            'setTrackedValue(obj.data.vip, "role", 3);',
            'obj.data.vip.role = 3;',
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_profile_vip_noop_writes(damaged)


class BilibiliSplashWriteOptimizerTests(unittest.TestCase):
    def test_splash_field_write_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(SPLASH_NOOP_WRITES_MARKER, source)
        self.assertEqual(optimize_splash_fixed_field_noop_writes(source), source)
        damaged = source.replace(
            "if (i.duration !== 0) {",
            "if (i.duration < 0) {",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_splash_fixed_field_noop_writes(damaged)


if __name__ == "__main__":
    unittest.main()
