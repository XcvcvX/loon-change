import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "fliggy" / "Fliggy.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is required for the Fliggy runtime regression tests")
class FliggyResponseSerializationTests(unittest.TestCase):
    def run_script(self, url, body, guard_allocating_methods=False, track_hierarchy_array=False):
        harness = r"""
const fs = require("fs");
const vm = require("vm");
const input = JSON.parse(process.argv[2]);
let output;
let stringifyCalls = 0;
let parsedRoot = null;
let trackedHome = null;
const hierarchyMetrics = {
  numericWrites: 0,
  lengthWrites: 0,
  homePropertyWrites: 0,
  sameReference: null
};
const jsonShim = {
  parse(value) {
    parsedRoot = JSON.parse(value);
    if (input.trackHierarchyArray) {
      const structure = parsedRoot?.data?.hierarchy?.structure;
      const home = structure && structure.home;
      if (Array.isArray(home)) {
        trackedHome = new Proxy(home, {
          set(target, key, next, receiver) {
            if (key === "length") hierarchyMetrics.lengthWrites++;
            else if (/^(0|[1-9][0-9]*)$/.test(String(key))) hierarchyMetrics.numericWrites++;
            return Reflect.set(target, key, next, receiver);
          }
        });
        structure.home = trackedHome;
        parsedRoot.data.hierarchy.structure = new Proxy(structure, {
          set(target, key, next, receiver) {
            if (key === "home") hierarchyMetrics.homePropertyWrites++;
            return Reflect.set(target, key, next, receiver);
          }
        });
      }
    }
    return parsedRoot;
  },
  stringify(value) {
    stringifyCalls++;
    return JSON.stringify(value);
  }
};
const sandbox = {
  $request: { url: input.url },
  $response: { body: input.body },
  $done(value) {
    output = value;
    if (trackedHome) {
      hierarchyMetrics.sameReference =
        parsedRoot.data.hierarchy.structure.home === trackedHome;
    }
  },
  JSON: jsonShim,
  Object,
  Array
};
if (input.guardAllocatingMethods) {
  const nativeKeys = Object.keys;
  const nativeFilter = Array.prototype.filter;
  const nativeForEach = Array.prototype.forEach;
  const nativeSplice = Array.prototype.splice;
  try {
    Object.keys = function () { throw new Error("Object.keys allocation remains"); };
    Array.prototype.filter = function () { throw new Error("Array.filter allocation remains"); };
    Array.prototype.forEach = function () { throw new Error("Array.forEach callback remains"); };
    Array.prototype.splice = function () { throw new Error("Array.splice remains"); };
    vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), sandbox, { timeout: 3000 });
  } finally {
    Object.keys = nativeKeys;
    Array.prototype.filter = nativeFilter;
    Array.prototype.forEach = nativeForEach;
    Array.prototype.splice = nativeSplice;
  }
} else {
  vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), sandbox, { timeout: 3000 });
}
process.stdout.write(JSON.stringify({ output: output || {}, stringifyCalls, hierarchyMetrics }));
"""
        payload = json.dumps({
            "url": url,
            "body": json.dumps(body, ensure_ascii=False, separators=(",", ":")),
            "guardAllocatingMethods": guard_allocating_methods,
            "trackHierarchyArray": track_hierarchy_array
        }, ensure_ascii=False)
        completed = subprocess.run(
            [NODE, "-e", harness, str(SOURCE), payload],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return json.loads(completed.stdout)

    @staticmethod
    def decoded_body(result):
        encoded = result["output"].get("body")
        if not encoded:
            raise AssertionError("expected a rewritten response body")
        return json.loads(base64.b64decode(encoded).decode("utf-8"))

    def test_empty_badge_list_skips_response_serialization(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.badge.query/1.0",
            {"data": {"badgeDTOList": []}},
        )
        self.assertEqual(result["output"], {})
        self.assertEqual(result["stringifyCalls"], 0)

    def test_nonempty_badge_list_is_cleared_and_serialized_once(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.badge.query/1.0",
            {"data": {"badgeDTOList": [{"id": "badge"}]}},
        )
        self.assertEqual(self.decoded_body(result), {"data": {"badgeDTOList": []}})
        self.assertEqual(result["stringifyCalls"], 1)

    def test_empty_hotword_list_skips_response_serialization(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.search.hotword.rax/1.0",
            {"data": []},
        )
        self.assertEqual(result["output"], {})
        self.assertEqual(result["stringifyCalls"], 0)

    def test_hotword_payload_is_still_cleared(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.search.hotword.rax/1.0",
            {"data": [{"word": "热门"}]},
        )
        self.assertEqual(self.decoded_body(result), {"data": []})
        self.assertEqual(result["stringifyCalls"], 1)

    def test_thirdscreen_route_reports_actual_title_removal(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.traveldetail.ultron.detail.thirdscreen.get/1.0",
            {"data": {"modules": [{"title": "看了又看"}, {"title": "酒店信息"}]}},
        )
        self.assertEqual(
            self.decoded_body(result),
            {"data": {"modules": [{"title": "酒店信息"}]}},
        )
        self.assertEqual(result["stringifyCalls"], 1)

    def test_thirdscreen_route_without_target_title_keeps_original_body(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.traveldetail.ultron.detail.thirdscreen.get/1.0",
            {"data": {"modules": [{"title": "酒店信息"}]}},
        )
        self.assertEqual(result["output"], {})
        self.assertEqual(result["stringifyCalls"], 0)

    def test_dsl_noop_skips_final_response_serialization(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.ssif.pattern.home/1.0",
            {"data": {"data": {"normal": {"title": "常规模块"}}}},
        )
        self.assertEqual(result["output"], {})
        # Candidate scanning does not serialize a temporary JSON string.
        self.assertEqual(result["stringifyCalls"], 0)

    def test_dsl_cleanup_still_updates_modules_and_hierarchy(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.ssif.pattern.home/1.0",
            {
                "data": {
                    "data": {
                        "guess_you_like_1": {"id": "g"},
                        "ordinary": {"title": "猜你喜欢"},
                    },
                    "hierarchy": {"structure": {"home": ["guess_you_like_1", "ordinary", "keep"]}},
                    "dataSourceResult": {"source": {"title": "特价酒店"}},
                }
            },
            guard_allocating_methods=True,
        )
        actual = self.decoded_body(result)
        self.assertEqual(actual["data"]["data"], {})
        self.assertEqual(actual["data"]["hierarchy"]["structure"]["home"], ["keep"])
        self.assertEqual(actual["data"]["dataSourceResult"], {})

    def test_dsl_hierarchy_arrays_are_compacted_in_place_without_replacement(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.ssif.pattern.home/1.0",
            {
                "data": {
                    "data": {"guess_you_like_1": {"id": "g"}},
                    "hierarchy": {"structure": {"home": ["guess_you_like_1", "keep_1", "keep_2"]}}
                }
            },
            guard_allocating_methods=True,
            track_hierarchy_array=True,
        )
        actual = self.decoded_body(result)
        self.assertEqual(actual["data"]["hierarchy"]["structure"]["home"], ["keep_1", "keep_2"])
        metrics = result["hierarchyMetrics"]
        self.assertEqual(metrics["numericWrites"], 2)
        self.assertEqual(metrics["lengthWrites"], 1)
        self.assertEqual(metrics["homePropertyWrites"], 0)
        self.assertTrue(metrics["sameReference"])
        self.assertEqual(result["stringifyCalls"], 1)

    def test_dsl_block_word_scan_matches_keys_and_nested_string_values_without_serializing_candidates(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.ssif.pattern.home/1.0",
            {
                "data": {
                    "data": {
                        "ordinary": {"nested_猜你喜欢_key": {"payload": "safe"}},
                        "also_ordinary": {"nested": {"title": "活动_演出·赛事"}},
                        "keep": {"nested": "无广告内容"}
                    }
                }
            },
            guard_allocating_methods=True,
        )
        actual = self.decoded_body(result)
        self.assertNotIn("ordinary", actual["data"]["data"])
        self.assertNotIn("also_ordinary", actual["data"]["data"])
        self.assertIn("keep", actual["data"]["data"])
        # Candidate subtrees are scanned directly; only the changed outer response is encoded.
        self.assertEqual(result["stringifyCalls"], 1)

    def test_thirdscreen_title_cleanup_is_iterative_and_stably_compacts_nested_arrays(self):
        body = {"data": {"modules": [
            {"title": "看了又看"},
            {"title": "酒店信息", "children": [
                {"title": "看了又看"},
                {"title": "保留子节点"}
            ]},
            [{"title": "看了又看"}, {"title": "保留嵌套数组"}],
            {"title": "酒店设施"}
        ]}}
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.traveldetail.ultron.detail.thirdscreen.get/1.0",
            body,
            guard_allocating_methods=True,
        )
        self.assertEqual(
            self.decoded_body(result),
            {"data": {"modules": [
                {"title": "酒店信息", "children": [{"title": "保留子节点"}]},
                [{"title": "保留嵌套数组"}],
                {"title": "酒店设施"}
            ]}},
        )
        self.assertEqual(result["stringifyCalls"], 1)

    def test_runtime_uses_iterative_scanning_and_allocation_light_compaction(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count("// loon-change: Fliggy iterative block-word scan v1"), 1)
        self.assertEqual(source.count("// loon-change: Fliggy DSL callback-free in-place pruning v1"), 1)
        self.assertEqual(source.count("// loon-change: Fliggy iterative title walk and stable array compaction v1"), 1)
        self.assertIn("var BLOCK_SCAN_STACK = [];", source)
        self.assertIn("var removedKeys = Object.create(null);", source)
        self.assertIn("var pending = [root];", source)
        self.assertNotIn("var s = JSON.stringify(o);", source)
        self.assertNotIn("Object.keys(map).forEach", source)
        self.assertNotIn("Object.keys(st).forEach", source)
        self.assertNotIn("st[k] = st[k].filter", source)
        self.assertNotIn("Object.keys(data.dataSourceResult).forEach", source)
        self.assertNotIn("o.splice(i, 1);", source)
        self.assertNotIn("Object.keys(o).forEach", source)

    def test_splash_strategy_payload_remains_rewritten(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.crm.screen.availablesplashstrategies/1.0",
            {"data": {"ctx": {"strategyMessages": [{"id": "ad"}]}}, "ret": []},
        )
        self.assertEqual(
            self.decoded_body(result),
            {"data": {"ctx": {"strategyMessages": []}}, "ret": ["SUCCESS::调用成功"]},
        )
        self.assertEqual(result["stringifyCalls"], 1)


if __name__ == "__main__":
    unittest.main()
