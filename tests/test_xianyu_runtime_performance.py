#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_xianyu import MARKER, COMPACTION_CHANGE_MARKER, optimize_source, validate_optimized_source, optimize_compaction_change_signal

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts" / "xianyu" / "goofish.js"
NODE = shutil.which("node")


class GoofishAllocationOptimizerTests(unittest.TestCase):
    def test_checked_in_runtime_is_optimized_and_idempotent(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertEqual(optimize_source(source), source)
        self.assertEqual(validate_optimized_source(source), source)
        self.assertEqual(source.count("new Set("), 1)
        self.assertNotIn("Object.keys(", source)
        self.assertNotIn("supportedPaths.some(", source)
        self.assertNotIn("const adTemplate =", source)
        self.assertIn("// loon-change: Goofish object-only traversal stack v1", source)
        self.assertNotIn("stack.push(node[i])", source)
        self.assertEqual(source.count('if (child !== null && typeof child === "object") stack.push(child);'), 1)
        self.assertIn('} else if (child !== null && typeof child === "object") {', source)
        self.assertIn("stack.push(child);", source)

    def test_cached_route_dispatch_classifies_each_endpoint_once(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("// loon-change: Goofish cached route dispatch v1", source)
        self.assertEqual(source.count("url.includes("), 9)  # splash fast path + eight-route classifier
        self.assertNotIn("const isSupportedPath =", source)
        for route in ("nextfresh", "localHome", "whaleModule", "userAdapter",
                      "circleList", "nearbyDetail", "search", "flowSection"):
            self.assertIn('if (route === "%s")' % route, source)

    def test_unreviewed_source_drift_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8").replace(
            "const route =", "const brokenRoute =", 1
        )
        with self.assertRaisesRegex(ValueError, "optimized source drift"):
            optimize_source(source)


    def test_compaction_change_signal_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(COMPACTION_CHANGE_MARKER), 1)
        self.assertEqual(optimize_compaction_change_signal(source), source)
        self.assertEqual(optimize_source(source), source)
        self.assertIn("if (write !== length) {", source)
        self.assertIn("if (compactInPlace(items, keep)) modified = true;", source)
        self.assertNotIn("const originalLength = items.length;", source)
        self.assertNotIn("if (items.length !== originalLength) modified = true;", source)
        self.assertEqual(source.count("compactInPlace("), 2)

        damaged = source.replace("if (write !== length) {", "if (write === length) {", 1)
        with self.assertRaisesRegex(ValueError, "compaction change-signal optimized structure drift"):
            optimize_compaction_change_signal(damaged)



@unittest.skipUnless(NODE, "Node.js is required for Goofish runtime tests")
class GoofishAllocationRuntimeTests(unittest.TestCase):
    runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeJSON = JSON;
const nativeKeys = Object.keys.bind(Object);
let doneResult, parseCalls = 0, stringifyCalls = 0, objectKeysCalls = 0;
let urlIncludesCalls = 0;
let traversalPushCalls = 0, primitiveTraversalPushCalls = 0;
const trackedJSON = {
  parse(value) { parseCalls++; return nativeJSON.parse(value); },
  stringify(value) { stringifyCalls++; return nativeJSON.stringify(value); }
};
const trackedObject = {
  prototype: Object.prototype,
  keys(value) { objectKeysCalls++; return nativeKeys(value); }
};
const context = {
  JSON: trackedJSON, Object: trackedObject,
  $request: {url: payload.url},
  $response: {body: nativeJSON.stringify(payload.body)},
  $done(value) { doneResult = value; },
  console: {log() {}},
  __urlIncludesCalls: 0,
  __traversalPushCalls: 0,
  __primitiveTraversalPushCalls: 0
};
vm.createContext(context);
vm.runInContext("const nativeIncludes = String.prototype.includes; String.prototype.includes = function(search, position) { if (String(this) === $request.url) __urlIncludesCalls++; return nativeIncludes.call(this, search, position); };", context);
vm.runInContext("const nativePush = Array.prototype.push; Array.prototype.push = function(value) { __traversalPushCalls++; if (value === null || typeof value !== 'object') __primitiveTraversalPushCalls++; return nativePush.call(this, value); };", context);
vm.runInContext(source, context, {timeout: 5000});
const output = doneResult && typeof doneResult.body === "string"
  ? nativeJSON.parse(doneResult.body)
  : null;
process.stdout.write(nativeJSON.stringify({
  done: doneResult || null, body: output, parseCalls, stringifyCalls, objectKeysCalls,
  traversalPushCalls: context.__traversalPushCalls,
  primitiveTraversalPushCalls: context.__primitiveTraversalPushCalls,
  urlIncludesCalls: context.__urlIncludesCalls
}));
"""

    def run_script(self, url, body):
        completed = subprocess.run(
            [NODE, "-e", self.runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body}),
            capture_output=True, text=True, check=False, timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        return json.loads(completed.stdout)

    def test_empty_splash_fast_path_skips_parse_and_traversal(self):
        result = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.taobao.idlecommerce.splash.ads/1.0/",
            {"data": {"ordinary": {"nested": [{"value": 1}]}}},
        )
        self.assertEqual(result["done"], {})
        self.assertEqual(result["parseCalls"], 0)
        self.assertEqual(result["stringifyCalls"], 0)
        self.assertEqual(result["objectKeysCalls"], 0)

    def test_splash_nested_cleanup_avoids_object_keys_allocations(self):
        body = {"data": {"keep": {"nested": [{"deeper": {"realTimeAd": {"id": 1}, "keep": 2}}]}}}
        result = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.taobao.idlecommerce.splash.ads/1.0/", body
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertEqual(result["objectKeysCalls"], 0)
        self.assertNotIn("realTimeAd", result["body"]["data"]["keep"]["nested"][0]["deeper"])
        self.assertEqual(result["body"]["data"]["keep"]["nested"][0]["deeper"]["keep"], 2)

    def test_splash_traversal_stack_enqueues_only_objects(self):
        body = {
            "data": {
                "enabled": True,
                "count": 12,
                "label": "ordinary",
                "nested": [
                    {"keep": 2, "realTimeAd": {"id": 1}},
                    ["leaf", 3, {"deep": False}],
                    None,
                ],
            }
        }
        result = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.taobao.idlecommerce.splash.ads/1.0/",
            body,
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertGreater(result["traversalPushCalls"], 0)
        self.assertEqual(result["primitiveTraversalPushCalls"], 0)
        self.assertNotIn(
            "realTimeAd",
            result["body"]["data"]["nested"][0],
        )
        self.assertEqual(result["body"]["data"]["count"], 12)
        self.assertEqual(result["body"]["data"]["label"], "ordinary")

    def test_route_guard_and_nextfresh_filters_keep_existing_semantics(self):
        body = {"data": {
            "sections": [
                {"template": {"name": "fish_home_yunying_card_d3"}, "data": {"cardTypeValue": "Item"}},
                {"template": {"name": "fish_home_advertise_card_d3"}, "data": {"cardTypeValue": "Item"}},
                {"data": {"cardType": "mamaAD", "cardTypeValue": "Item"}},
                {"data": {"cardType": "homeMultiBanner", "cardTypeValue": "Item"}},
                {"data": {"cardTypeValue": "Item", "id": "organic"}}
            ],
            "homeTopList": [{"id": "removed"}]
        }}
        result = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.taobao.idlehome.home.nextfresh/1.0/", body
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertEqual([x["data"]["id"] for x in result["body"]["data"]["sections"]], ["organic"])
        self.assertEqual(result["body"]["data"]["homeTopList"], [])

    def test_profile_and_search_filters_keep_the_same_whitelists(self):
        profile = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.idle.user.page.my.adapter/1.0/",
            {"data": {"container": {"sections": [{"index": 0}, {"index": 2}, {"index": 3}]},
                      "ability": [1]}},
        )
        self.assertEqual([x["index"] for x in profile["body"]["data"]["container"]["sections"]], [0, 3])
        self.assertEqual(profile["body"]["data"]["ability"], [])

        search = self.run_script(
            "https://g-acs.m.goofish.com/gw/mtop.taobao.idlemtopsearch.search/1.0/",
            {"data": {"resultList": [
                {"data": {"template": {"name": "idlefish_search_card_category_select"}}},
                {"data": {"template": {"name": "organic"}, "id": "keep"}}
            ]}},
        )
        self.assertEqual([x["data"]["id"] for x in search["body"]["data"]["resultList"]], ["keep"])


    def test_compaction_skips_all_noop_array_writes_and_reports_real_changes(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const nativeJSON = JSON;
function run(url, body) {
  let doneResult, parseCalls = 0, stringifyCalls = 0, tracking = false;
  const writes = { index: 0, length: 0 };
  const trackedJSON = {
    parse(raw) {
      parseCalls++;
      const parsed = nativeJSON.parse(raw);
      const sections = parsed.data.sections;
      parsed.data.sections = new Proxy(sections, {
        set(target, key, value, receiver) {
          if (tracking) {
            if (key === "length") writes.length++;
            else if (/^(0|[1-9][0-9]*)$/.test(String(key))) writes.index++;
          }
          return Reflect.set(target, key, value, receiver);
        }
      });
      tracking = true;
      return parsed;
    },
    stringify(value) {
      tracking = false;
      stringifyCalls++;
      return nativeJSON.stringify(value);
    }
  };
  const context = {
    JSON: trackedJSON,
    $request: { url },
    $response: { body: nativeJSON.stringify(body) },
    $done(value) { doneResult = value; },
    console: { log() {} }
  };
  vm.runInNewContext(source, context, { timeout: 5000 });
  return {
    done: doneResult,
    body: doneResult && typeof doneResult.body === "string"
      ? nativeJSON.parse(doneResult.body) : null,
    parseCalls, stringifyCalls, writes
  };
}
const clean = run(
  "https://acs.m.goofish.com/gw/mtop.taobao.idle.local.home/1.0/",
  {data:{sections:[
    {template:{name:"organic"},data:{bizType:"FEED",cardTypeValue:"Item",id:"keep-1"}},
    {template:{name:"organic"},data:{bizType:"FEED",cardTypeValue:"Item",id:"keep-2"}}
  ]}}
);
const filtered = run(
  "https://acs.m.goofish.com/gw/mtop.taobao.idlehome.home.nextfresh/1.0/",
  {data:{homeTopList:[],sections:[
    {template:{name:"organic"},data:{bizType:"AD",cardTypeValue:"Item",id:"drop"}},
    {template:{name:"organic"},data:{bizType:"FEED",cardTypeValue:"Item",id:"keep"}}
  ]}}
);
process.stdout.write(nativeJSON.stringify({clean,filtered}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        result = json.loads(completed.stdout)
        clean = result["clean"]
        self.assertEqual(clean["parseCalls"], 1)
        self.assertEqual(clean["stringifyCalls"], 0)
        self.assertEqual(clean["writes"], {"index": 0, "length": 0})
        self.assertEqual(clean["done"], {})

        filtered = result["filtered"]
        self.assertEqual(filtered["parseCalls"], 1)
        self.assertEqual(filtered["stringifyCalls"], 1)
        self.assertEqual(filtered["writes"], {"index": 1, "length": 1})
        self.assertEqual(
            [item["data"]["id"] for item in filtered["body"]["data"]["sections"]],
            ["keep"],
        )

    def test_supported_route_is_classified_once_before_dispatch(self):
        result = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.taobao.idle.local.flow.plat.section/1.0/",
            {"data": {"data": {"components": [{"key": "keep"}]}}},
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertLessEqual(result["urlIncludesCalls"], 9)
        self.assertEqual(result["stringifyCalls"], 0)

    def test_unsupported_route_exits_without_parse_or_stringify(self):
        result = self.run_script(
            "https://acs.m.goofish.com/gw/mtop.taobao.idle.unhandled.endpoint/1.0/",
            {"data": {"large": [1, 2, 3]}},
        )
        self.assertEqual(result["done"], {})
        self.assertEqual(result["parseCalls"], 0)
        self.assertEqual(result["stringifyCalls"], 0)
        self.assertEqual(result["objectKeysCalls"], 0)


if __name__ == "__main__":
    unittest.main()
