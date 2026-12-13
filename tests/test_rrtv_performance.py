import json
import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_rrtv import EXPECTED_TRIGGERS, LOCAL, MARKER, REMOTE, HOME_SECTIONS_MARKER, AD_LIST_IN_PLACE_MARKER, PLAYBACK_ROUTE_MARKER, ROUTE_DISPATCH_MARKER, NOOP_ASSIGNMENTS_MARKER, ROUTE_PATHS, optimize_source, rewrite_plugin

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts" / "rrtv" / "rrtv.js"
NODE = shutil.which("node")


class RRTVOptimizerTests(unittest.TestCase):
    def test_snapshot_is_idempotent_and_framework_is_removed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertEqual(optimize_source(source), source)
        self.assertNotIn("function MagicJS(", source)
        self.assertNotIn("$persistentStore", source)
        self.assertNotIn("$httpClient", source)
        self.assertIn("function createLoonRuntime(name)", source)
        self.assertIn(ROUTE_DISPATCH_MARKER, source)
        self.assertIn('const requestUrl = typeof $request !== "undefined" && $request ? ($request.url || "") : "";', source)
        self.assertIn("// loon-change: RRTV pre-runtime supported-route guard v1", source)
        self.assertLess(source.index("if (route === 0)"), source.index("const magicJS = createLoonRuntime(scriptName);"))
        self.assertEqual(source.count("requestUrl.includes("), len(ROUTE_PATHS))
        self.assertNotIn("const isSupportedRoute =", source)
        self.assertNotIn("requestUrl.includes(rrtv_", source)
        self.assertIn("switch (route) {", source)
        self.assertNotIn("switch (true) {", source)
        for route_id, route in ROUTE_PATHS:
            self.assertEqual(source.count('requestUrl.includes("' + route + '")'), 1)
            self.assertEqual(source.count("      case %d:" % route_id), 1)
        self.assertNotIn(".test(magicJS.request.url)", source)
        self.assertIn(HOME_SECTIONS_MARKER, source)
        self.assertIn("function compactRrtvHomeSections(sections)", source)
        home_scope = "if (route === 1) {"
        playback_scope = "if (route === 5 || route === 6) {"
        self.assertLess(source.index(ROUTE_DISPATCH_MARKER), source.index(home_scope))
        self.assertLess(source.index(home_scope), source.index(HOME_SECTIONS_MARKER))
        self.assertLess(source.index(HOME_SECTIONS_MARKER), source.index("compactRrtvHomeSections(obj.data.sections)"))
        self.assertIn(PLAYBACK_ROUTE_MARKER, source)
        self.assertLess(source.index(playback_scope), source.index(PLAYBACK_ROUTE_MARKER))
        self.assertLess(source.index(PLAYBACK_ROUTE_MARKER), source.index("rewritePlaybackFlags(magicJS.response.body)"))
        self.assertEqual(source.count("const playbackFlags = /currentQuality"), 1)
        self.assertNotIn("function compactInPlace(items, keep)", source)
        self.assertNotIn("compactInPlace(obj.data.sections", source)
        self.assertIn(AD_LIST_IN_PLACE_MARKER, source)
        self.assertIn(NOOP_ASSIGNMENTS_MARKER, source)
        self.assertEqual(source.count("if (!sameRrtvJsonValue("), 7)
        self.assertEqual(source.count("if (responseChanged) body = JSON.stringify(obj);"), 1)
        self.assertIn("const adListLength = adList.length;", source)
        self.assertIn("if (Array.isArray(adList)) adList.length = 0;", source)
        self.assertLess(len(source), 18000)

    def test_six_retained_triggers_migrate_and_fail_closed(self):
        fixture = "[Script]\n" + "\n".join(
            "http-response ^https://api.rr.tv/%d script-path=%s" % (i, REMOTE)
            for i in range(EXPECTED_TRIGGERS)
        )
        migrated = rewrite_plugin(fixture)
        self.assertEqual(migrated.count(LOCAL), EXPECTED_TRIGGERS)
        self.assertEqual(rewrite_plugin(migrated), migrated)
        with self.assertRaisesRegex(ValueError, "expected %d" % EXPECTED_TRIGGERS):
            rewrite_plugin(fixture.rsplit("\n", 1)[0])
        mixed = fixture + "\nhttp-response ^https://api.rr.tv/local script-path=" + LOCAL
        with self.assertRaisesRegex(ValueError, "mixed local and remote"):
            rewrite_plugin(mixed)


@unittest.skipUnless(NODE, "Node.js is required for RRTV runtime tests")
class RRTVRuntimeTests(unittest.TestCase):
    def run_script(self, url, body):
        runner = r"""
const fs = require("fs"), vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace("// loon-change: RRTV homepage callback-free section compaction v1", "globalThis.__rrtvHomeHelperInitCount = (globalThis.__rrtvHomeHelperInitCount || 0) + 1;");
source = source.replace("// loon-change: RRTV playback rewrite helper route-local init v1", "globalThis.__rrtvPlaybackHelperInitCount = (globalThis.__rrtvPlaybackHelperInitCount || 0) + 1;");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const parse = JSON.parse.bind(JSON), stringify = JSON.stringify.bind(JSON);
const replace = String.prototype.replace;
const includes = String.prototype.includes;
let doneValue, doneCount = 0;
const logs = [];
const c = {
  $request: {url: input.url},
  $response: {body: input.body === null ? "" : input.body},
  $done(v) {doneValue = v === undefined ? null : v; doneCount++;},
  parseCount: 0, stringifyCount: 0, replaceCount: 0, routeIncludesCount: 0,
  parse, stringify, replace, includes,
  console: {log(...args) { logs.push(args.map(String).join(' ')); }, warn(...args) { logs.push(args.map(String).join(' ')); }, error(...args) { logs.push(args.map(String).join(' ')); }}
};
vm.createContext(c);
vm.runInContext(
  "JSON.parse=function(v){parseCount++;return parse(v)};" +
  "JSON.stringify=function(v){stringifyCount++;return stringify(v)};" +
  "String.prototype.replace=function(...a){replaceCount++;return replace.apply(this,a)};" +
  "String.prototype.includes=function(...a){if(String(this)===$request.url)routeIncludesCount++;return includes.apply(this,a)};",
  c
);
vm.runInContext(source, c, {timeout:5000});
if (doneCount !== 1) throw new Error("expected one $done, got " + doneCount);
const output = doneValue && typeof doneValue.body === "string" ? parse(doneValue.body) : null;
process.stdout.write(stringify({
  done:doneValue,output,parseCount:c.parseCount,stringifyCount:c.stringifyCount,replaceCount:c.replaceCount,routeIncludesCount:c.routeIncludesCount,
  homeHelperInitCount:c.__rrtvHomeHelperInitCount||0,
  playbackHelperInitCount:c.__rrtvPlaybackHelperInitCount||0,
  logs
}));
"""
        result = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body}, ensure_ascii=False),
            capture_output=True, text=True, check=True, timeout=10,
        )
        return json.loads(result.stdout)

    def test_single_pass_route_dispatch_stops_at_first_exact_route_match(self):
        urls = (
            "https://api.rr.tv/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX",
            "https://api.rr.tv/app/config/h5NativeBar",
            "https://api.rr.tv/v3plus/index/channel?pageNum=1&position=CHANNEL_MY",
            "https://api.rr.tv/ad/getAll",
            "https://api.rr.tv/drama/detail?id=1",
            "https://api.rr.tv/watch/v4?id=1",
            "https://api.rr.tv/user/personal",
            "https://api.rr.tv/level/info",
        )
        bodies = (
            json.dumps({"data":{"sections":[]}}),
            json.dumps({"data":{"homeBarPage":[]}}),
            json.dumps({"data":{"sections":[]}}),
            json.dumps({"data":{"adList":[]}}),
            '{"currentQuality":"AI_OD","canPlay":true,"canShowVip":false,"externalAds":false}',
            '{"currentQuality":"AI_OD","canPlay":true,"canShowVip":false,"externalAds":false}',
            json.dumps({"data":{"user":{}}}),
            json.dumps({"data":{"level":"0","valid":False}}),
        )
        for route_id, (url, body) in enumerate(zip(urls, bodies), 1):
            with self.subTest(route_id=route_id):
                result = self.run_script(url, body)
                self.assertEqual(result["routeIncludesCount"], route_id)
        unmatched = self.run_script("https://api.rr.tv/unmatched", '{"ok":true}')
        self.assertEqual(unmatched["routeIncludesCount"], len(ROUTE_PATHS))

    def test_route_inventory_drift_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        damaged = source.replace(
            'requestUrl.includes("/level/info")',
            'requestUrl.includes("/unsupported/path")',
            1,
        )
        with self.assertRaisesRegex(ValueError, "RRTV cached route path inventory drift"):
            optimize_source(damaged)

    def test_route_specific_helpers_initialize_only_for_consuming_routes(self):
        home_url = "https://api.rr.tv/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX"
        home = self.run_script(home_url, json.dumps({"data":{"sections":[]}}))
        self.assertEqual(home["homeHelperInitCount"], 1)
        self.assertEqual(home["playbackHelperInitCount"], 0)

        playback = self.run_script(
            "https://api.rr.tv/watch/v4?id=1",
            '{"currentQuality":"AI_OD","canPlay":true,"canShowVip":false,"externalAds":false}',
        )
        self.assertEqual(playback["homeHelperInitCount"], 0)
        self.assertEqual(playback["playbackHelperInitCount"], 1)

        non_consuming = self.run_script(
            "https://api.rr.tv/level/info",
            json.dumps({"data":{"level":"0","valid":False}}),
        )
        self.assertEqual(non_consuming["homeHelperInitCount"], 0)
        self.assertEqual(non_consuming["playbackHelperInitCount"], 0)

        unmatched = self.run_script("https://api.rr.tv/unmatched", '{"ok":true}')
        self.assertEqual(unmatched["homeHelperInitCount"], 0)
        self.assertEqual(unmatched["playbackHelperInitCount"], 0)

    def test_empty_body_stops_before_json_parse(self):
        r = self.run_script("https://api.rr.tv/level/info", None)
        self.assertEqual(r["done"], {})
        self.assertEqual(r["parseCount"], 0)
        self.assertEqual(r["stringifyCount"], 0)

    def test_homepage_ads_are_compacted_and_clean_homepage_skips_stringify(self):
        payload = {"data":{"sections":[
            {"sectionType":"NORMAL","id":1},{"sectionType":"AD","id":2},
            {"sectionType":"SINGLE_IMAGE","id":3},{"sectionType":"SHORT_VIDEO","id":4},
            {"sectionType":"NORMAL","id":5}]}}
        url = "https://api.rr.tv/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX"
        changed = self.run_script(url, json.dumps(payload))
        self.assertEqual([x["id"] for x in changed["output"]["data"]["sections"]], [1,5])
        self.assertEqual(changed["stringifyCount"], 1)
        clean = self.run_script(url, json.dumps({"data":{"sections":[{"sectionType":"NORMAL"}]}}))
        self.assertIsNone(clean["done"])
        self.assertEqual(clean["stringifyCount"], 0)

    def test_homepage_compaction_uses_specialized_loop_and_reads_each_type_once(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeParse = JSON.parse.bind(JSON), nativeStringify = JSON.stringify.bind(JSON);
let parseCount = 0, stringifyCount = 0, sectionLengthReads = 0;
let sectionTypeReads = 0, lengthReadsBeforeStringify = 0, typesReadBeforeStringify = 0;
let trackedSections, sameArray = false, doneValue;
const trackedJSON = {
  parse(raw) {
    parseCount++;
    const obj = nativeParse(raw);
    const sections = obj.data.sections;
    for (let i = 0; i < sections.length; i++) {
      sections[i] = new Proxy(sections[i], {
        get(target, key, receiver) {
          if (key === "sectionType") sectionTypeReads++;
          return Reflect.get(target, key, receiver);
        }
      });
    }
    trackedSections = new Proxy(sections, {
      get(target, key, receiver) {
        if (key === "length") sectionLengthReads++;
        return Reflect.get(target, key, receiver);
      }
    });
    obj.data.sections = trackedSections;
    return obj;
  },
  stringify(value) {
    stringifyCount++;
    sameArray = value.data.sections === trackedSections;
    lengthReadsBeforeStringify = sectionLengthReads;
    typesReadBeforeStringify = sectionTypeReads;
    return nativeStringify(value);
  }
};
const c = {
  $request: {url: input.url},
  $response: {body: input.body},
  $done(value) { doneValue = value === undefined ? null : value; },
  JSON: trackedJSON,
  console: {log() {}, warn() {}, error() {}}
};
vm.createContext(c);
vm.runInContext(source, c, {timeout: 5000});
const output = doneValue && doneValue.body ? nativeParse(doneValue.body) : null;
process.stdout.write(nativeStringify({
  done: doneValue, output, parseCount, stringifyCount, sameArray,
  lengthReadsBeforeStringify, typesReadBeforeStringify
}));
"""
        payload = {"data":{"sections":[
            {"sectionType":"NORMAL","id":1},
            {"sectionType":"AD","id":2},
            {"sectionType":"SINGLE_IMAGE","id":3},
            {"sectionType":"SHORT_VIDEO","id":4},
            {"sectionType":"NORMAL","id":5},
        ]}}
        url = "https://api.rr.tv/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX"
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": json.dumps(payload)}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual([x["id"] for x in result["output"]["data"]["sections"]], [1, 5])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        self.assertTrue(result["sameArray"])
        self.assertEqual(result["lengthReadsBeforeStringify"], 1)
        self.assertEqual(result["typesReadBeforeStringify"], 5)
        self.assertNotIn("compactInPlace(obj.data.sections, section =>", SOURCE.read_text(encoding="utf-8"))
    def test_ad_getall_skips_already_empty_ad_list(self):
        changed = self.run_script("https://api.rr.tv/ad/getAll", json.dumps({"data":{"adList":[1]}}))
        self.assertEqual(changed["output"]["data"]["adList"], [])
        clean = self.run_script("https://api.rr.tv/ad/getAll", json.dumps({"data":{"adList":[]}}))
        self.assertIsNone(clean["done"])
        self.assertEqual(clean["stringifyCount"], 0)

    def test_ad_getall_clears_array_in_place_and_reads_length_once(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeParse = JSON.parse.bind(JSON), nativeStringify = JSON.stringify.bind(JSON);
let parseCount = 0, stringifyCount = 0, lengthReads = 0, lengthWrites = 0;
let readsBeforeStringify = 0, trackedAdList, sameArray = false, doneValue;
const trackedJSON = {
  parse(raw) {
    parseCount++;
    const obj = nativeParse(raw);
    trackedAdList = new Proxy(obj.data.adList, {
      get(target, key, receiver) {
        if (key === "length") lengthReads++;
        return Reflect.get(target, key, receiver);
      },
      set(target, key, value, receiver) {
        if (key === "length") lengthWrites++;
        return Reflect.set(target, key, value, receiver);
      }
    });
    obj.data.adList = trackedAdList;
    return obj;
  },
  stringify(value) {
    stringifyCount++;
    sameArray = value.data.adList === trackedAdList;
    readsBeforeStringify = lengthReads;
    return nativeStringify(value);
  }
};
const c = {
  $request: {url: input.url},
  $response: {body: input.body},
  $done(value) { doneValue = value === undefined ? null : value; },
  JSON: trackedJSON,
  console: {log() {}, warn() {}, error() {}}
};
vm.createContext(c);
vm.runInContext(source, c, {timeout: 5000});
const output = doneValue && doneValue.body ? nativeParse(doneValue.body) : null;
process.stdout.write(nativeStringify({
  done: doneValue, output, parseCount, stringifyCount, lengthReads,
  lengthWrites, readsBeforeStringify, sameArray
}));
"""
        url = "https://api.rr.tv/ad/getAll"
        body = json.dumps({"data":{"adList":[1, 2, 3]}})
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["output"]["data"]["adList"], [])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        self.assertTrue(result["sameArray"])
        self.assertEqual(result["readsBeforeStringify"], 1)
        self.assertEqual(result["lengthWrites"], 1)
        fallback = self.run_script(url, json.dumps({"data":{"adList":"legacy-shape"}}))
        self.assertEqual(fallback["output"]["data"]["adList"], [])
    def test_video_flags_are_rewritten_with_one_string_scan(self):
        body = '{"currentQuality":"SD","canPlay":false,"canShowVip":true,"externalAds":true}'
        r = self.run_script("https://api.rr.tv/drama/detail?id=1", body)
        self.assertIn('"currentQuality":"AI_OD"', r["done"]["body"])
        self.assertIn('"canPlay":true', r["done"]["body"])
        self.assertIn('"canShowVip":false', r["done"]["body"])
        self.assertIn('"externalAds":false', r["done"]["body"])
        self.assertEqual(r["replaceCount"], 1)
        self.assertEqual(r["parseCount"], 0)
        self.assertEqual(r["stringifyCount"], 0)

    def test_clean_video_response_returns_without_new_body(self):
        body = '{"currentQuality":"AI_OD","canPlay":true,"canShowVip":false,"externalAds":false}'
        r = self.run_script("https://api.rr.tv/watch/v4?id=1", body)
        self.assertIsNone(r["done"])
        self.assertEqual(r["replaceCount"], 1)

    def test_config_and_level_routes_preserve_expected_fields(self):
        cfg = self.run_script("https://api.rr.tv/app/config/h5NativeBar", json.dumps({"data":{"homeBarPage":[]}}))
        self.assertEqual([x["name"] for x in cfg["output"]["data"]["homeBarPage"]], ["首页","快看","VIP","我的"])
        level = self.run_script("https://api.rr.tv/level/info", json.dumps({"data":{"level":"0","valid":False}}))
        self.assertEqual(level["output"]["data"], {"level":"1","expiredTime":4000000000000,"valid":True})


    def test_static_routes_skip_serialization_when_fixed_fields_are_unchanged(self):
        def reverse_keys(value):
            if isinstance(value, dict):
                return {key: reverse_keys(value[key]) for key in reversed(list(value))}
            if isinstance(value, list):
                return [reverse_keys(item) for item in value]
            return value

        cases = (
            ("https://api.rr.tv/app/config/h5NativeBar", {"data": {"homeBarPage": []}}, "homeBarPage"),
            ("https://api.rr.tv/v3plus/index/channel?pageNum=1&position=CHANNEL_MY", {"data": {"sections": []}}, "sections"),
            ("https://api.rr.tv/user/personal", {"data": {"user": {}}}, "user"),
            ("https://api.rr.tv/level/info", {"data": {"level": "0", "valid": False}}, "level"),
        )
        for url, payload, route_name in cases:
            with self.subTest(route=route_name):
                first = self.run_script(url, json.dumps(payload))
                self.assertIsNotNone(first["done"], repr(first["logs"]))
                self.assertEqual(first["stringifyCount"], 1)

                reordered = reverse_keys(first["output"])
                clean = self.run_script(url, json.dumps(reordered, ensure_ascii=False))
                self.assertIsNone(clean["done"])
                self.assertEqual(clean["parseCount"], 1)
                self.assertEqual(clean["stringifyCount"], 0)

                changed = json.loads(json.dumps(first["output"], ensure_ascii=False))
                if route_name == "homeBarPage":
                    changed["data"]["homeBarPage"][0]["name"] = "wrong"
                elif route_name == "sections":
                    changed["data"]["sections"][0]["name"] = "wrong"
                elif route_name == "user":
                    changed["data"]["user"]["vipInfo"]["level"] = "0"
                else:
                    changed["data"]["level"] = "0"
                dirty = self.run_script(url, json.dumps(changed, ensure_ascii=False))
                self.assertIsNotNone(dirty["done"])
                self.assertEqual(dirty["stringifyCount"], 1)
                self.assertEqual(dirty["output"], first["output"])

    def test_user_personal_and_unmatched_routes_keep_prior_behavior(self):
        user = self.run_script("https://api.rr.tv/user/personal", json.dumps({"data":{"user":{}}}))
        self.assertEqual(user["output"]["data"]["user"]["vipInfo"]["level"], "1")
        self.assertEqual(len(user["output"]["data"]["user"]["privilegeList"]), 10)
        unmatched = self.run_script("https://api.rr.tv/unmatched", '{"ok":true}')
        self.assertEqual(unmatched["done"], {})
        self.assertEqual(unmatched["parseCount"], 0)
        self.assertEqual(unmatched["stringifyCount"], 0)


if __name__ == "__main__":
    unittest.main()
