import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NODE = shutil.which("node")
SCRIPT = ROOT / "scripts" / "meituan" / "meituan.js"


@unittest.skipUnless(NODE, "Node.js is required for Meituan runtime tests")
class MeituanAllocationRuntimeTests(unittest.TestCase):
    runner = r"""
const fs = require("fs");
const vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
const helperNames = ["extractAfterAt","compareDimensions","cleanLinglongImage","isObj","cleanTabArea","cleanFeed","cleanMine","cleanDefaultWord","cleanHotRecommend","cleanAiSkill","clearArea","cleanMiniProgram"];
for (const name of helperNames) {
  const marker = `// loon-change: Meituan lazy helper ${name} v1`;
  const probe = `globalThis.__meituanHelperInitializations = globalThis.__meituanHelperInitializations || {}; globalThis.__meituanHelperInitializations["${name}"] = (globalThis.__meituanHelperInitializations["${name}"] || 0) + 1; ${marker}`;
  if (!source.includes(marker)) throw new Error("missing helper marker: " + marker);
  source = source.replace(marker, probe);
}
const input = JSON.parse(fs.readFileSync(0, "utf8"));
let doneResult, parseCalls = 0, stringifyCalls = 0, segmentLengthReads = 0, urlIncludesCalls = 0;
let areaPropertyReads = 0, aiSkillOwnKeysCalls = 0, aiSkillDescriptorReads = 0, aiSkillDeleteCalls = 0;
let trackSegmentLength = false, trackAreaProperty = false, trackAiSkillTraversal = false;
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) {
    parseCalls++;
    const parsed = nativeJSON.parse(value);
    if (input.trackSegmentLength && parsed?.data?.segmentsV2) {
      const segments = parsed.data.segmentsV2;
      parsed.data.segmentsV2 = new Proxy(segments, {
        get(target, key, receiver) {
          if (trackSegmentLength && key === "length") segmentLengthReads++;
          return Reflect.get(target, key, receiver);
        }
      });
      trackSegmentLength = true;
    }
    if (input.trackAreaProperty && parsed?.data) {
      for (const holder of [parsed.data.resource, parsed.data.resourcesMap]) {
        if (!holder || typeof holder !== "object") continue;
        const proxy = new Proxy(holder, {
          get(target, key, receiver) {
            if (trackAreaProperty && key === input.areaKey) areaPropertyReads++;
            return Reflect.get(target, key, receiver);
          }
        });
        if (holder === parsed.data.resource) parsed.data.resource = proxy;
        else parsed.data.resourcesMap = proxy;
      }
      trackAreaProperty = true;
    }
    if (input.trackAiSkillTraversal && parsed?.skills && typeof parsed.skills === "object" && !Array.isArray(parsed.skills)) {
      const skills = parsed.skills;
      parsed.skills = new Proxy(skills, {
        ownKeys(target) {
          if (trackAiSkillTraversal) aiSkillOwnKeysCalls++;
          return Reflect.ownKeys(target);
        },
        getOwnPropertyDescriptor(target, key) {
          if (trackAiSkillTraversal) aiSkillDescriptorReads++;
          return Reflect.getOwnPropertyDescriptor(target, key);
        },
        deleteProperty(target, key) {
          if (trackAiSkillTraversal) aiSkillDeleteCalls++;
          return Reflect.deleteProperty(target, key);
        }
      });
      trackAiSkillTraversal = true;
    }
    return parsed;
  },
  stringify(value) {
    stringifyCalls++;
    trackSegmentLength = false;
    trackAreaProperty = false;
    trackAiSkillTraversal = false;
    return nativeJSON.stringify(value);
  }
};
const requestUrl = {
  toString() { return input.url; },
  includes(value) { urlIncludesCalls++; return input.url.includes(value); },
  match(value) { return input.url.match(value); },
  endsWith(value) { return input.url.endsWith(value); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: requestUrl, headers: input.headers || {} },
  $response: { body: nativeJSON.stringify(input.body) },
  $done(value) { doneResult = value; }
};
vm.runInNewContext(source, context, { timeout: 5000 });
process.stdout.write(nativeJSON.stringify({
  done: doneResult || null, parseCalls, stringifyCalls, segmentLengthReads, areaPropertyReads, urlIncludesCalls,
  aiSkillOwnKeysCalls, aiSkillDescriptorReads, aiSkillDeleteCalls,
  helperInitializations: context.__meituanHelperInitializations || {}
}));
"""

    def run_script(self, path, body, track_ai_skill_traversal=False, url=None):
        completed = subprocess.run(
            [NODE, "-e", self.runner, str(SCRIPT)],
            input=json.dumps({
                "url": url or ("https://api.meituan.com" + path),
                "body": body,
                "trackAiSkillTraversal": track_ai_skill_traversal
            }),
            capture_output=True, text=True, check=True, timeout=10,
        )
        return json.loads(completed.stdout)

    def test_tab_area_compacts_in_place_and_preserves_allowlist_and_order(self):
        body = {"data": {"resource": {"tabArea": [
            {"tabName": "homepage"}, {"tabName": "video"}, {"tabName": "mine"},
            {"tabName": "xiaotuan"}, {"tabName": "other"}
        ]}}}
        result = self.run_script("/aggroup/indexTab", body)
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertEqual(result["urlIncludesCalls"], 2)
        tabs = json.loads(result["done"]["body"])["data"]["resource"]["tabArea"]
        self.assertEqual([x["tabName"] for x in tabs], ["homepage", "mine", "other"])

    def test_clean_mine_and_miniprogram_keep_exact_existing_items(self):
        mine = {"children": [{"name": "keep"}, {"name": "mine_cross_recommend"}, {"name": "also_keep"}]}
        result = self.run_script("/usercenter/display", mine)
        self.assertEqual(json.loads(result["done"]["body"])["children"], [{"name":"keep"},{"name":"also_keep"}])
        mini = {"data": [{"name":"首页"},{"name":"广告"},{"name":"神券"},{"name":"我的"}]}
        result = self.run_script("/api/miniprogram/tabbar/all/query", mini)
        self.assertEqual(json.loads(result["done"]["body"])["data"], [{"name":"首页"},{"name":"神券"},{"name":"我的"}])

    def test_hot_recommend_compacts_nested_segments_and_clears_bubble(self):
        body = {"data": {"segmentsV2": [
            {"id":"empty", "hotwordSegments":[{"pageName":"EntranceHotwordsV2Hotwords"}]},
            {"id":"kept", "hotwordSegments":[{"pageName":"ordinary"},{"pageName":"EntranceHotwordsV2ContentCard"}]},
        ], "aiSearchBubble":{"bubbleTexts":["ad"]}}}
        result = self.run_script("/searchpage/hotword/city/divide/hotrecommend/city", body)
        self.assertEqual(result["stringifyCalls"], 1)
        data = json.loads(result["done"]["body"])["data"]
        self.assertEqual([x["id"] for x in data["segmentsV2"]], ["kept"])
        self.assertEqual(data["segmentsV2"][0]["hotwordSegments"], [{"pageName":"ordinary"}])
        self.assertEqual(data["aiSearchBubble"]["bubbleTexts"], [])

    def test_hot_recommend_reads_segments_length_once(self):
        body = {"data": {"segmentsV2": [
            {"id": "one", "hotwordSegments": [{"pageName": "EntranceHotwordsV2Hotwords"}]},
            {"id": "two", "hotwordSegments": [{"pageName": "ordinary"}]},
            {"id": "three", "hotwordSegments": [{"pageName": "ordinary"}]}
        ]}}
        completed = subprocess.run(
            [NODE, "-e", self.runner, str(SCRIPT)],
            input=json.dumps({
                "url": "https://api.meituan.com/searchpage/hotword/city/divide/hotrecommend/city",
                "body": body,
                "trackSegmentLength": True
            }),
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["segmentLengthReads"], 1)
        output = json.loads(result["done"]["body"])
        self.assertEqual([item["id"] for item in output["data"]["segmentsV2"]], ["two", "three"])

    def test_default_word_and_area_cleanup_mutate_arrays_without_replacing_them(self):
        body = {"searchIntroduceResponse":{
            "defaultWordRes":{"defaultWordItems":[1]}, "HotWordInfos":[2]
        }}
        result = self.run_script("/searchpage/defaultword", body)
        output = json.loads(result["done"]["body"])
        self.assertEqual(output["searchIntroduceResponse"]["defaultWordRes"]["defaultWordItems"], [])
        self.assertEqual(output["searchIntroduceResponse"]["HotWordInfos"], [])
        area = {"data":{"resource":{"topBannerArea":[1]},"resourcesMap":{"topBannerArea":[2]}}}
        result = self.run_script("/mop/entry/shoppingCartEntry", area)
        output = json.loads(result["done"]["body"])
        self.assertEqual(output["data"]["resource"]["topBannerArea"], [])
        self.assertEqual(output["data"]["resourcesMap"]["topBannerArea"], [])

    def test_area_cleanup_reads_each_dynamic_array_property_once(self):
        key = "topBannerArea"
        body = {
            "data": {
                "resource": {key: [1]},
                "resourcesMap": {key: [2]}
            }
        }
        completed = subprocess.run(
            [NODE, "-e", self.runner, str(SCRIPT)],
            input=json.dumps({
                "url": "https://api.meituan.com/mop/entry/shoppingCartEntry",
                "body": body,
                "trackAreaProperty": True,
                "areaKey": key
            }),
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["areaPropertyReads"], 2)
        output = json.loads(result["done"]["body"])
        self.assertEqual(output["data"]["resource"][key], [])
        self.assertEqual(output["data"]["resourcesMap"][key], [])

    def test_ai_skill_nested_json_is_cleaned_without_object_keys_array(self):
        body = {"data": json.dumps({"skills":{"a":1,"b":2},"other":True})}
        result = self.run_script("/assistant/getAppClientHornConfig", body)
        output = json.loads(result["done"]["body"])
        self.assertEqual(json.loads(output["data"]), {"skills":{},"other":True})

    def test_ai_skill_reset_stops_after_first_own_key_without_per_key_deletes(self):
        skills = {f"skill_{index}": {"payload": index} for index in range(512)}
        body = {"data": json.dumps({"skills": skills, "other": {"keep": True}})}
        result = self.run_script(
            "/assistant/getAppClientHornConfig", body, track_ai_skill_traversal=True
        )
        nested = json.loads(result["done"]["body"] and json.loads(result["done"]["body"])["data"])
        self.assertEqual(nested, {"skills": {}, "other": {"keep": True}})
        self.assertEqual(result["parseCalls"], 2)
        # One nested skills JSON encode plus one outer response-body encode.
        self.assertEqual(result["stringifyCalls"], 2)
        self.assertEqual(result["aiSkillOwnKeysCalls"], 1)
        self.assertLess(result["aiSkillDescriptorReads"], len(skills))
        self.assertEqual(result["aiSkillDeleteCalls"], 0)



    def test_route_scoped_helpers_initialize_only_for_the_selected_handler(self):
        cases = [
            ("miniProgram", "/api/miniprogram/tabbar/all/query", {"data": []}, {"cleanMiniProgram": 1}),
            ("tabArea", "/aggroup/indexTab", {"data": {"resource": {"tabArea": []}}}, {"isObj": 1, "cleanTabArea": 1}),
            ("feed", "/lycoris/scene/gwc_feed1_2265", {"data": []}, {"isObj": 1, "cleanFeed": 1}),
            ("mine", "/usercenter/display", {"children": []}, {"isObj": 1, "cleanMine": 1}),
            ("defaultWord", "/searchpage/defaultword", {"searchIntroduceResponse": {}}, {"isObj": 1, "cleanDefaultWord": 1}),
            ("hotRecommend", "/searchpage/hotword/city/divide/hotrecommend/city", {"data": {"segmentsV2": []}}, {"isObj": 1, "cleanHotRecommend": 1}),
            ("aiSkill", "/assistant/getAppClientHornConfig", {"data": json.dumps({"skills": {}})}, {"isObj": 1, "cleanAiSkill": 1}),
            ("shoppingCart", "/mop/entry/shoppingCartEntry", {"data": {}}, {"isObj": 1, "clearArea": 1}),
            ("startupPicture", "/entryModule/startupPicture", {"data": {}}, {"isObj": 1, "clearArea": 1}),
        ]
        for name, path, body, expected_initializations in cases:
            with self.subTest(route=name):
                result = self.run_script(path, body)
                self.assertEqual(result["helperInitializations"], expected_initializations)

        image = self.run_script("", {}, url="https://p1.meituan.net/linglong/image.jpg")
        self.assertEqual(image["parseCalls"], 0)
        self.assertEqual(image["helperInitializations"], {
            "extractAfterAt": 1,
            "compareDimensions": 1,
            "cleanLinglongImage": 1,
        })

        unmatched = self.run_script("/unrelated", {})
        self.assertEqual(unmatched["parseCalls"], 0)
        self.assertEqual(unmatched["helperInitializations"], {})

    def test_unmatched_routes_skip_response_json_parsing_and_serialization(self):
        result = self.run_script("/unrelated/large/response", {
            "data": [{"payload": "x" * 1000}, {"payload": "y" * 1000}]
        })
        self.assertEqual(result["parseCalls"], 0)
        self.assertEqual(result["stringifyCalls"], 0)
        self.assertEqual(result["done"], {})
        supported = self.run_script("/aggroup/indexTab", {
            "data": {"resource": {"tabArea": [{"tabName": "homepage"}, {"tabName": "video"}, {"tabName": "mine"}]}}
        })
        self.assertEqual(supported["parseCalls"], 1)
        self.assertEqual(supported["stringifyCalls"], 1)

    def test_already_clean_responses_skip_serialization(self):
        cases = [
            ("/usercenter/display", {"children":[{"name":"ordinary"}]}, 1),
            ("/aggroup/indexTab", {"data":{"resource":{"tabArea":[{"tabName":"homepage"},{"tabName":"mine"}]}}}, 1),
            ("/searchpage/defaultword", {"searchIntroduceResponse":{"defaultWordRes":{"defaultWordItems":[]},"HotWordInfos":[]}}, 1),
            # The nested skills field is itself JSON text and must be parsed to
            # distinguish an already-empty skills object from a populated one.
            ("/assistant/getAppClientHornConfig", {"data":json.dumps({"skills":{},"other":1})}, 2),
        ]
        for path, body, expected_parses in cases:
            with self.subTest(path=path):
                result = self.run_script(path, body)
                self.assertEqual(result["parseCalls"], expected_parses)
                self.assertEqual(result["stringifyCalls"], 0)
                self.assertEqual(result["done"], {})


class MeituanSourceInvariantTests(unittest.TestCase):
    def test_hot_paths_avoid_replacement_arrays_and_callback_array_methods(self):
        source = SCRIPT.read_text(encoding="utf-8")
        route_start = source.index("const route =")
        dispatch_start = source.index("let changed = false;", route_start)
        self.assertNotIn(".test(url)", source[dispatch_start:])
        self.assertIn("// loon-change: Meituan cached route dispatch v1", source)
        self.assertIn("// loon-change: Meituan allocation-light response cleanup v1", source)
        for name in ["extractAfterAt","compareDimensions","cleanLinglongImage","isObj","cleanTabArea","cleanFeed","cleanMine","cleanDefaultWord","cleanHotRecommend","cleanAiSkill","clearArea","cleanMiniProgram"]:
            self.assertIn(f"// loon-change: Meituan lazy helper {name} v1", source)
            self.assertNotRegex(source, rf"(?m)^  function {name}\\(")
        self.assertIn("const clearArea = function clearArea(root, key)", source)
        self.assertNotIn(".filter(", source)
        self.assertNotIn(".map(", source)
        self.assertNotIn(".forEach(", source)
        self.assertNotIn("Object.keys(data.skills)", source)
        self.assertIn("// loon-change: Meituan AI-skill single-hit reset v1", source)
        self.assertIn("const skills = data.skills;", source)
        self.assertIn("data.skills = {};", source)
        self.assertNotIn("delete data.skills[key]", source)
        self.assertNotIn("for (const key in data.skills)", source)
        self.assertNotIn("const kept = []", source)
        self.assertIn("tabs.length = write;", source)
        self.assertIn("hotwords.length = hotwordWrite;", source)
        self.assertIn("// loon-change: Meituan hot-recommend segment length cache v1", source)
        self.assertIn("const segmentLength = segments.length;", source)
        self.assertIn("segmentRead < segmentLength", source)
        self.assertIn("segmentWrite !== segmentLength", source)
        self.assertNotIn("segmentRead < segments.length", source)
        self.assertNotIn("segmentWrite !== segments.length", source)
