import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_cnftp import FILTER_MARKER, LOCAL_URL, REMOTE_URL, SOURCE_MARKER, YOUKU_HOME_QUERY_HELPER_MARKER, YOUKU_HOME_QUERY_BRANCH_MARKER, YOUKU_HOME_FEED_HELPER_MARKER, YOUKU_HOME_FEED_BRANCH_MARKER, YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER, YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER, HOME_QUERY_BRANCH, IQIYI_HOME_CARDS_UPSTREAM_OLD, IQIYI_HOME_CALLBACK_FREE_MARKER, ensure_iqiyi_mango_compaction, IQIYI_HOME_ROUTE_LOCAL_MARKER, ensure_iqiyi_home_callback_free, ensure_youku_home_query_callback_free, ensure_youku_home_feed_callback_free, optimize_source, rewrite_plugin

ROOT = Path(__file__).parent
SOURCE_PATH = ROOT / "scripts" / "cnftp" / "cnftp.js"


class CnftpPerformanceTests(unittest.TestCase):
    def test_optimized_source_is_idempotent_and_uses_stable_compaction(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn(SOURCE_MARKER, source)
        self.assertEqual(optimize_source(source), source)
        start = source.index('  } else if (url.includes("columbus.home.query/")) {')
        end = source.index('  } else if (url.includes("columbus.uc.query/")) {', start)
        branch = source[start:end]
        self.assertIn(YOUKU_HOME_QUERY_BRANCH_MARKER, branch)
        self.assertIn('compactYoukuHomeQuery(rootNodes, "root", rootNodesLength);', branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)
        self.assertIn(YOUKU_HOME_QUERY_HELPER_MARKER, source)
        self.assertNotIn("newNodes1", branch)
        self.assertNotIn("newNode2", branch)
        self.assertNotIn("newNode3", branch)
        self.assertNotIn("newNode4", branch)
        self.assertNotIn('console.log("移除首页的轮播广告")', branch)

        feed_start = source.index('  } else if (url.includes("columbus.home.feed/")) {')
        feed_end = source.index('  } else if (url.includes("columbus.home.query/")) {', feed_start)
        feed = source[feed_start:feed_end]
        self.assertIn(YOUKU_HOME_FEED_BRANCH_MARKER, feed)
        self.assertIn('compactYoukuHomeFeed(rootNodes, rootNodesLength);', feed)
        self.assertNotIn("compactInPlace(", feed)
        self.assertNotIn("=>", feed)
        self.assertIn(YOUKU_HOME_FEED_HELPER_MARKER, source)

    def test_terminal_empty_body_guard_is_added_idempotently(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn("CNFTP terminal empty-body guard v1", source)
        self.assertIn("if (!$response.body) {\n  $done({});\n} else {", source)
        self.assertEqual(optimize_source(source), source)

    def test_node_runtime_empty_body_skips_json_parse(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let parseCalls = 0, doneCalls = 0, doneResult;
const trackedJSON = {
  parse(value) { parseCalls++; return JSON.parse(value); },
  stringify(value) { return JSON.stringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://acs.youku.com/gw/mtop.youku.columbus.home.feed/" },
  $response: { body: "" },
  $done(value) { doneCalls++; doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(source, context, { timeout: 5000 });
if (parseCalls !== 0) throw new Error("empty response unexpectedly parsed JSON: " + parseCalls);
if (doneCalls !== 1 || !doneResult || Object.keys(doneResult).length !== 0) {
  throw new Error("empty response must complete once with pass-through");
}
'''
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_all_response_filter_assignments_use_in_place_compaction(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn(FILTER_MARKER, source)
        self.assertNotRegex(source, r"\.filter\s*\(")
        self.assertEqual(optimize_source(source), source)

    def test_node_runtime_comment_filter_preserves_order_without_array_filter(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const body = { cards: [
  { alias_name: "comment_resource_card", id: "ad-1" },
  { alias_name: "normal_comment", id: "keep-1" },
  { id: "missing-alias" },
  { alias_name: "comment_resource_convention_card", id: "ad-2" },
  { alias_name: "normal_comment", id: "keep-2" }
]};
let parseCalls = 0, stringifyCalls = 0, doneResult;
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) { parseCalls++; return nativeJSON.parse(value); },
  stringify(value) { stringifyCalls++; return nativeJSON.stringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://iface2.iqiyi.com/views_comment/" },
  $response: { body: nativeJSON.stringify(body) },
  $done(value) { doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(source, context, { timeout: 5000 });
if (parseCalls !== 1 || stringifyCalls !== 1) throw new Error("unexpected JSON round trips");
if (!doneResult || typeof doneResult.body !== "string") throw new Error("missing rewritten body");
const output = nativeJSON.parse(doneResult.body);
if (output.cards.length !== 2 || output.cards[0].id !== "keep-1" || output.cards[1].id !== "keep-2") {
  throw new Error("comment card compaction changed filtering or order");
}
'''
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_upstream_home_feed_branch_is_migrated_fail_closed(self):
        fixture = """const url = $request.url;
if (isYK) {
  } else if (url.includes("columbus.home.feed/")) {
  let newNodes1 = [];
  for (let node1 of objData.nodes) {
    if (node1?.typeName === "PHONE_FEED_CARD_GROUP") {
      let newNode2 = [];
      for (let node2 of node1.nodes) {
        if (node2?.typeName === "PHONE_FEED_CARD_S_AD") continue;
        else if (node2?.typeName === "PHONE_H_UC_AD") continue;
        else newNode2.push(node2);
      }
      node1.nodes = newNode2;
      newNodes1.push(node1);
    } else newNodes1.push(node1);
  }
  objData.nodes = newNodes1;
  } else if (url.includes("columbus.home.query/")) {
  let newNodes1 = []; let newNode2 = []; let newNode3 = []; let newNode4 = [];
  if (node3.id === 272768) {}
  } else if (url.includes("columbus.uc.query/")) {}
"""
        optimized = optimize_source(fixture, "a" * 40)
        self.assertIn(YOUKU_HOME_FEED_BRANCH_MARKER, optimized)
        self.assertIn('compactYoukuHomeFeed(rootNodes, rootNodesLength);', optimized)
        self.assertNotIn("compactInPlace(objData.nodes", optimized)
        self.assertNotIn("let newNodes1 = [];", optimized)
        self.assertIn(YOUKU_HOME_FEED_HELPER_MARKER, optimized)
        self.assertEqual(optimize_source(optimized), optimized)

    def test_node_runtime_compacts_youku_home_feed_without_filter_allocations(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const body = { data: { "2019061000": { data: { nodes: [
  { typeName: "PHONE_FEED_CARD_GROUP", nodes: [
    { typeName: "PHONE_FEED_CARD_S_AD", id: "small-ad" },
    { typeName: "NORMAL", id: "keep-1" },
    { typeName: "PHONE_H_UC_AD", id: "wide-ad" },
    { typeName: "NORMAL", id: "keep-2" }
  ]},
  { typeName: "NORMAL", id: "outside-group" }
]}}}};
let parseCalls = 0, stringifyCalls = 0, doneResult;
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) { parseCalls++; return nativeJSON.parse(value); },
  stringify(value) { stringifyCalls++; return nativeJSON.stringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://acs.youku.com/gw/mtop.youku.columbus.home.feed/" },
  $response: { body: nativeJSON.stringify(body) },
  $done(value) { doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
const nativeFilter = Array.prototype.filter; Array.prototype.filter = function() { throw new Error("Array.filter allocation remains"); };
vm.runInContext(source, context, { timeout: 5000 });
Array.prototype.filter = nativeFilter;
if (parseCalls !== 1 || stringifyCalls !== 1) throw new Error("unexpected JSON round trips");
if (!doneResult || typeof doneResult.body !== "string") throw new Error("missing rewritten body");
const output = nativeJSON.parse(doneResult.body);
const nodes = output.data["2019061000"].data.nodes;
if (nodes.length !== 2 || nodes[1].id !== "outside-group") throw new Error("outer node order changed");
const children = nodes[0].nodes;
if (children.length !== 2 || children[0].id !== "keep-1" || children[1].id !== "keep-2") throw new Error("home feed ad compaction mismatch");
'''
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_rewrites_exact_cnftp_trigger_inventory_and_is_idempotent(self):
        fixture = "[Script]\n" + "\n".join(
            'response if ${url} ~= /^https:\\/\\/example\\.com\\/%d/ then script("%s") with requires_body=true' % (i, REMOTE_URL)
            for i in range(10)
        ) + "\n[MITM]\nhostname = example.com\n"
        result = rewrite_plugin(fixture)
        self.assertEqual(result.count(LOCAL_URL), 10)
        self.assertNotIn(REMOTE_URL, result)
        self.assertEqual(rewrite_plugin(result), result)

    def test_preserves_base_only_plugin_when_cnftp_handler_is_absent(self):
        fixture = "[Script]\nhttp-response ^https?:\\\\/\\\\/example\\\\.com script-path=https://example.invalid/keep.js\n[MITM]\nhostname = example.com\n"
        self.assertEqual(rewrite_plugin(fixture), fixture)

    def test_fails_closed_when_cnftp_trigger_count_drifts(self):
        fixture = "[Script]\n" + 'response if ${url} ~= /^https:\\/\\/example/ then script("%s")' % REMOTE_URL + "\n[MITM]\n"
        with self.assertRaisesRegex(ValueError, "trigger inventory changed"):
            rewrite_plugin(fixture)


    def test_iqiyi_home_walker_is_callback_free_route_local_and_fails_closed(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        start = source.index('  } else if (url.includes("/views_home/")) {')
        end = source.index('  } else if (url.includes("/views_plt/")) {', start)
        branch = source[start:end]

        self.assertEqual(source.count(IQIYI_HOME_CALLBACK_FREE_MARKER), 1)
        self.assertEqual(source.count(IQIYI_HOME_ROUTE_LOCAL_MARKER), 1)
        self.assertIn(IQIYI_HOME_ROUTE_LOCAL_MARKER, branch)
        self.assertIn(IQIYI_HOME_CALLBACK_FREE_MARKER, branch)
        self.assertIn("function compactIqiyiHomeCards(cards, knownLength)", branch)
        self.assertIn("const cardsLength = cards?.length || 0;", branch)
        self.assertIn("const blocksLength = blocks?.length || 0;", branch)
        self.assertIn("const buttons = block?.buttons;", branch)
        self.assertIn("compactIqiyiHomeCards(cards, cardsLength);", branch)
        self.assertIn("cards.length = write;", branch)
        self.assertNotIn('setIfDifferent(cards, "length", write);', branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)
        self.assertNotIn("for (let item of", branch)
        self.assertNotIn(".forEach(", branch)
        self.assertEqual(optimize_source(source), source)

        marker_start = source.index(IQIYI_HOME_ROUTE_LOCAL_MARKER)
        marker_start = source.rfind("\n", 0, marker_start) + 1
        branch_end = source.index('  } else if (url.includes("/views_plt/")) {', marker_start)
        legacy_source = source[:marker_start] + """    if (obj?.cards?.length > 0) {
      // loon-change: iQIYI home cards allocation-free traversal v1
      compactInPlace(obj.cards, (card) => {
        // ad_mobile_flow信息流广告 ad_trueview信息流广告 focus顶部横版广告 qy_home_vip_opr_banner会员营销banner
        if ((card?.alias_name === "ad_mobile_flow" || card?.alias_name === "ad_trueview" || card?.alias_name === "focus" || card?.alias_name === "qy_home_vip_opr_banner")) return false;
        if (card?.top_banner?.l_blocks?.length > 0) {
          // 模块右边文字按钮
          for (let item of card.top_banner.l_blocks) {
            if (item?.buttons?.length > 0) {
              // 移除按钮 娱乐资源
              deleteIfPresent(item, "buttons");
            }
          }
        }
        return true;
      });
    }""" + "\n" + source[branch_end:]
        migrated = ensure_iqiyi_home_callback_free(legacy_source)
        self.assertIn(IQIYI_HOME_CALLBACK_FREE_MARKER, migrated)
        self.assertEqual(ensure_iqiyi_home_callback_free(migrated), migrated)

        # The daily upstream source still has the original outer cards-length guard.
        # The full-block migration must replace that guard together with the old arrays.
        upstream_source = source[:marker_start] + IQIYI_HOME_CARDS_UPSTREAM_OLD + "\n" + source[branch_end:]
        upstream_migrated = ensure_iqiyi_home_callback_free(upstream_source)
        upstream_start = upstream_migrated.index('  } else if (url.includes("/views_home/")) {')
        upstream_end = upstream_migrated.index('  } else if (url.includes("/views_plt/")) {', upstream_start)
        upstream_branch = upstream_migrated[upstream_start:upstream_end]
        self.assertIn(IQIYI_HOME_CALLBACK_FREE_MARKER, upstream_branch)
        self.assertNotIn("if (obj?.cards?.length > 0)", upstream_branch)
        self.assertIn("cards.length = write;", upstream_branch)
        self.assertEqual(upstream_branch.count("const cardsLength = cards?.length || 0;"), 1)

        damaged = source.replace(
            "const blocks = topBanner?.l_blocks;",
            "const blocks = topBanner?.items;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "iQIYI home callback-free marker/structure drift"):
            ensure_iqiyi_home_callback_free(damaged)


    def test_youku_walkers_are_initialized_only_in_their_target_route(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        feed_start = source.index('  } else if (url.includes("columbus.home.feed/")) {')
        feed_end = source.index('  } else if (url.includes("columbus.home.query/")) {', feed_start)
        query_end = source.index('  } else if (url.includes("columbus.uc.query/")) {', feed_end)
        feed = source[feed_start:feed_end]
        query = source[feed_end:query_end]

        self.assertEqual(source.count(YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER), 1)
        self.assertEqual(source.count(YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER), 1)
        self.assertIn(YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER, feed)
        self.assertIn(YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER, query)
        self.assertNotIn("\\nfunction compactYoukuHomeFeed(", source)
        self.assertNotIn("\\nfunction compactYoukuHomeQuery(", source)
        self.assertIn("function compactYoukuHomeFeed(", feed)
        self.assertIn("function compactYoukuHomeQuery(", query)
        self.assertEqual(optimize_source(source), source)


    def test_youku_home_feed_callback_free_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertEqual(source.count(YOUKU_HOME_FEED_HELPER_MARKER), 1)
        self.assertEqual(source.count(YOUKU_HOME_FEED_BRANCH_MARKER), 1)
        self.assertEqual(optimize_source(source), source)

        feed_start = source.index('  } else if (url.includes("columbus.home.feed/")) {')
        feed_end = source.index('  } else if (url.includes("columbus.home.query/")) {', feed_start)
        feed = source[feed_start:feed_end]
        self.assertIn("compactYoukuHomeFeed(rootNodes, rootNodesLength);", feed)
        self.assertIn(YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER, feed)
        self.assertIn(YOUKU_HOME_FEED_HELPER_MARKER, feed)
        self.assertNotIn("compactInPlace(", feed)
        self.assertNotIn("=>", feed)
        self.assertIn("const rootNodesLength = rootNodes?.length || 0;", feed)

        helper_start = feed.index(YOUKU_HOME_FEED_HELPER_MARKER)
        helper_end = feed.index(YOUKU_HOME_FEED_BRANCH_MARKER, helper_start)
        helper = feed[helper_start:helper_end]
        self.assertNotIn("=>", helper)
        self.assertNotIn("compactInPlace(", helper)
        self.assertNotIn(".forEach(", helper)
        self.assertIn("const groupNodesLength = groupNodes?.length || 0;", helper)
        self.assertIn("if (write !== groupNodesLength)", helper)

        legacy = """  } else if (url.includes("columbus.home.feed/")) {
    if (obj?.data?.["2019061000"]?.data) {
      const objData = obj.data["2019061000"].data;
      compactInPlace(objData.nodes, (node1) => {
        if (node1?.typeName === "PHONE_FEED_CARD_GROUP" && node1?.nodes?.length > 0) {
          compactInPlace(node1.nodes, (node2) =>
            node2?.typeName !== "PHONE_FEED_CARD_S_AD" &&
            node2?.typeName !== "PHONE_H_UC_AD"
          );
        }
        return true;
      });
    }
"""
        legacy_source = source[:feed_start] + legacy + source[feed_end:]
        migrated = ensure_youku_home_feed_callback_free(legacy_source)
        self.assertIn(YOUKU_HOME_FEED_BRANCH_MARKER, migrated)
        self.assertNotIn("compactInPlace(objData.nodes", migrated)
        self.assertEqual(ensure_youku_home_feed_callback_free(migrated), migrated)

        damaged = source.replace(
            "compactYoukuHomeFeed(rootNodes, rootNodesLength);",
            "compactInPlace(rootNodes, node => true);",
            1,
        )
        with self.assertRaisesRegex(ValueError, "callback-free route marker/structure drift"):
            optimize_source(damaged)

    def test_node_runtime_youku_home_feed_walks_arrays_once_without_callbacks(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const body = { data: { "2019061000": { data: { nodes: [
  { typeName: "PHONE_FEED_CARD_GROUP", id: "group-a", nodes: [
    { typeName: "PHONE_FEED_CARD_S_AD", id: "small-ad" },
    { typeName: "NORMAL", id: "keep-1" },
    { typeName: "PHONE_H_UC_AD", id: "wide-ad" },
    { typeName: "NORMAL", id: "keep-2" }
  ]},
  { typeName: "NORMAL", id: "outside-group", nodes: [
    { typeName: "PHONE_FEED_CARD_S_AD", id: "must-remain-untouched" }
  ]},
  { typeName: "PHONE_FEED_CARD_GROUP", id: "group-b", nodes: [
    { typeName: "NORMAL", id: "keep-3" },
    { typeName: "NORMAL", id: "keep-4" }
  ]}
]}}}};
let parseCalls = 0, stringifyCalls = 0, doneResult, tracking = false;
const reads = { root: 0, first: 0, normal: 0, second: 0 };
const numericWrites = { root: 0, first: 0, normal: 0, second: 0 };
const lengthWrites = { root: 0, first: 0, normal: 0, second: 0 };
const nativeJSON = JSON;
function trackedArray(array, name) {
  return new Proxy(array, {
    get(target, key, receiver) {
      if (tracking && key === "length") reads[name]++;
      return Reflect.get(target, key, receiver);
    },
    set(target, key, value, receiver) {
      if (tracking && /^(0|[1-9][0-9]*)$/.test(String(key))) numericWrites[name]++;
      if (tracking && key === "length") lengthWrites[name]++;
      return Reflect.set(target, key, value, receiver);
    }
  });
}
const trackedJSON = {
  parse(raw) {
    parseCalls++;
    const parsed = nativeJSON.parse(raw);
    const data = parsed.data["2019061000"].data;
    data.nodes[0].nodes = trackedArray(data.nodes[0].nodes, "first");
    data.nodes[1].nodes = trackedArray(data.nodes[1].nodes, "normal");
    data.nodes[2].nodes = trackedArray(data.nodes[2].nodes, "second");
    data.nodes = trackedArray(data.nodes, "root");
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
  $request: { url: "https://acs.youku.com/gw/mtop.youku.columbus.home.feed/" },
  $response: { body: nativeJSON.stringify(body) },
  $done(value) { doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(
  'Array.prototype.filter = Array.prototype.map = Array.prototype.forEach = function() { throw new Error("array callback method invoked"); };',
  context
);
vm.runInContext(source, context, { timeout: 5000 });
if (parseCalls !== 1 || stringifyCalls !== 1) throw new Error("unexpected JSON round trips");
if (!doneResult || typeof doneResult.body !== "string") throw new Error("missing rewritten body");
if (reads.root !== 1 || reads.first !== 1 || reads.second !== 1 || reads.normal !== 0) {
  throw new Error("unexpected array length reads: " + JSON.stringify(reads));
}
if (numericWrites.root !== 0 || lengthWrites.root !== 0) {
  throw new Error("home.feed rewrote the unchanged root list");
}
if (numericWrites.first !== 2 || lengthWrites.first !== 1) {
  throw new Error("filtered group should shift two retained entries and shrink once");
}
if (numericWrites.second !== 0 || lengthWrites.second !== 0 ||
    numericWrites.normal !== 0 || lengthWrites.normal !== 0) {
  throw new Error("unchanged or non-group child arrays were rewritten");
}
const output = nativeJSON.parse(doneResult.body);
const nodes = output.data["2019061000"].data.nodes;
if (nodes.length !== 3 || nodes[1].nodes[0].id !== "must-remain-untouched") {
  throw new Error("root order or non-group children changed");
}
const first = nodes[0].nodes;
const second = nodes[2].nodes;
if (first.length !== 2 || first[0].id !== "keep-1" || first[1].id !== "keep-2") {
  throw new Error("home.feed ad filtering/order mismatch");
}
if (second.length !== 2 || second[0].id !== "keep-3" || second[1].id !== "keep-4") {
  throw new Error("unchanged group order mismatch");
}
"""
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_node_runtime_preserves_nested_youku_home_query_results(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const data = {
  data: {
    "2019061000": {
      data: {
        data: { indexPositionResult: [{id: 1}] },
        nodes: [
          { data: { nodeKey: "CHILD" }, nodes: [{id: 999}] },
          {
            data: { nodeKey: "KEEP", indexPositionResult: [{id: 2}], refreshImg: "bg" },
            nodes: [
              { typeName: "UC广告抽屉", data: { crmSale: true } },
              {
                id: 31476,
                typeName: "NORMAL",
                data: { crmSale: true, keywords: ["hot"] },
                nodes: [
                  { typeName: "PHONE_FEED_CARD_B_AD", id: 1, nodes: [] },
                  {
                    typeName: "KEEP",
                    id: 2,
                    nodes: [
                      { typeName: "PHONE_FEED_CARD_S_AD", data: {} },
                      { typeName: "KEEP", data: {} },
                      { typeName: "KEEP", data: { ad: true } }
                    ]
                  },
                  { typeName: "KEEP", id: 272768, nodes: [] }
                ]
              },
              { id: 35505, data: {} },
              { id: 37335, data: {} },
              { id: 50000, nodes: [{id: 272768}, {id: 3, data: {}}] }
            ]
          }
        ]
      }
    }
  }
};
let parseCalls = 0, stringifyCalls = 0, doneResult;
const trackedJSON = {
  parse(...args) { parseCalls++; return JSON.parse(...args); },
  stringify(...args) { stringifyCalls++; return JSON.stringify(...args); }
};
vm.runInNewContext(source, {
  JSON: trackedJSON,
  $request: { url: "https://acs.youku.com/gw/mtop.youku.columbus.home.query/" },
  $response: { body: JSON.stringify(data) },
  $done(value) { doneResult = value; },
  console: { log() { throw new Error("home.query should not emit logs"); } }
});
if (parseCalls !== 1 || stringifyCalls !== 1) throw new Error("JSON parse/stringify count changed: " + parseCalls + "/" + stringifyCalls);
if (!doneResult || typeof doneResult.body !== "string") throw new Error("response body missing");
const output = JSON.parse(doneResult.body);
const root = output.data["2019061000"].data;
if (root.nodes.length !== 1 || root.nodes[0].data.nodeKey !== "KEEP") throw new Error("root nodes not filtered in stable order");
if (root.data.indexPositionResult.length !== 0) throw new Error("home indexPositionResult not cleared");
const node1 = root.nodes[0];
if (node1.data.indexPositionResult.length !== 0 || "refreshImg" in node1.data) throw new Error("node1 fields not cleaned");
if (node1.nodes.length !== 2 || node1.nodes[0].id !== 31476 || node1.nodes[1].id !== 50000) throw new Error("node2 compaction/order mismatch");
const node2 = node1.nodes[0];
if ("crmSale" in node2.data || "keywords" in node2.data) throw new Error("node2 promo fields not removed");
if (node2.nodes.length !== 1 || node2.nodes[0].id !== 2) throw new Error("node3 compaction/order mismatch");
if (node2.nodes[0].nodes.length !== 1 || node2.nodes[0].nodes[0].data.ad) throw new Error("node4 compaction mismatch");
if (node1.nodes[1].nodes.length !== 1 || node1.nodes[1].nodes[0].id !== 3) throw new Error("node3 id filter mismatch");
'''
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


    def test_iqiyi_waterfall_and_mango_lists_use_in_place_compaction(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn("iQIYI waterfall nested stable in-place compaction v1", source)
        self.assertIn("Mango vrsList stable in-place compaction v1", source)
        self.assertIn("Mango odin channel stable in-place compaction v1", source)
        vrs = source[source.index('url.includes("/dynamic/v1/channel/vrsList/")'):source.index('url.includes("/mobile/config?")')]
        self.assertNotIn("obj.data = newItems;", vrs)
        self.assertEqual(optimize_source(source), source)

    def test_node_runtime_compaction_preserves_iqiyi_and_mango_order(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function run(url, body) {
  let doneResult, parseCalls = 0, stringifyCalls = 0;
  const nativeJSON = JSON;
  const trackedJSON = {
    parse(value) { parseCalls++; return nativeJSON.parse(value); },
    stringify(value) { stringifyCalls++; return nativeJSON.stringify(value); }
  };
  const context = {
    JSON: trackedJSON, $request: {url}, $response: {body: nativeJSON.stringify(body)},
    $done(value) { doneResult = value; }, console: {log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source, context, {timeout:5000});
  if (parseCalls !== 1 || stringifyCalls !== 1) throw new Error("unexpected JSON roundtrip");
  return nativeJSON.parse(doneResult.body);
}
const iq = run("https://iface2.iqiyi.com/waterfall/", {cards:[
  {id:"ad",block_class:"ad",blocks:[]},
  {id:"keep1",blocks:[{id:"a",block_class:"ad"},{id:"b"},{id:"c"}]},
  {id:"keep2",blocks:[{id:"d"}]}
]});
if (iq.cards.length!==2 || iq.cards[0].id!=="keep1" || iq.cards[1].id!=="keep2") throw new Error("iQIYI outer order/filter changed");
if (iq.cards[0].blocks.length!==2 || iq.cards[0].blocks[0].id!=="b") throw new Error("iQIYI nested filter changed");
const mg1 = run("https://api.mgtv.com/dynamic/v1/channel/vrsList/", {data:[
  {vclassId:100043,id:"remove"},{vclassId:100160,id:"keep1"},{vclassId:100033,id:"keep2"}
]});
if (mg1.data.length!==2 || mg1.data[0].id!=="keep1" || mg1.data[1].id!=="keep2") throw new Error("Mango vrsList semantics changed");
const mg2 = run("https://api.mgtv.com/odin/c1/channel/index?", {data:[
  {moduleType:"childslideicon"},{moduleType:"normal",id:1},{moduleType:"normal",id:2}
]});
if (mg2.data.length!==2 || mg2.data[0].id!==1 || mg2.data[1].id!==2) throw new Error("Mango odin semantics changed");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


    def test_iqiyi_mango_hot_array_markers_and_optimizer_idempotence(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        for marker in (
            "iQIYI category nested stable in-place compaction v1",
            "iQIYI search nested stable in-place compaction v1",
            "Mango dynamic channel nested stable in-place compaction v1",
        ):
            self.assertIn(marker, source)
        self.assertEqual(optimize_source(source), source)

    def test_youku_mango_personal_compaction_markers_and_idempotence(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        for marker in (
            "Youku personal center nested stable in-place compaction v1",
            "Youku comment nested stable in-place compaction v1",
            "Mango personal center nested stable in-place compaction v1",
        ):
            self.assertIn(marker, source)
        self.assertEqual(optimize_source(source), source)

    def test_node_runtime_youku_personal_comment_and_mango_personal(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
function run(url,body){let result,pc=0,sc=0;const J=JSON;const c={JSON:{parse(v){pc++;return J.parse(v)},stringify(v){sc++;return J.stringify(v)}},$request:{url},$response:{body:J.stringify(body)},$done(v){result=v},console:{log(){},warn(){},error(){}}};vm.runInNewContext(source,c,{timeout:5000});if(pc!==1||sc!==1)throw Error("JSON roundtrip "+pc+"/"+sc);return J.parse(result.body);}
const personal={data:{}};personal.data["2019061000"]={data:{nodes:[{nodes:[
{id:32133},{id:28912,nodes:[{id:110429},{id:5}]},{id:36015,nodes:[{nodes:[{id:683367},{id:683364},{id:683372}]}]},{id:50000}
]}]}};
const youku=run("https://acs.youku.com/gw/mtop.youku.columbus.uc.query/",personal);
const yn=youku.data["2019061000"].data.nodes[0].nodes;
if(yn.length!==3||yn[0].nodes[0].id!==5||yn[1].nodes[0].nodes[0].id!==683367||yn[1].nodes[0].nodes.length!==2)throw Error("Youku personal filtering/order");
const commentBody={data:{}};commentBody.data["2019061000"]={data:{nodes:[{nodes:[
{id:23242,nodes:[{typeName:"COMPONENT_YCP_NOTICE"},{id:1},{id:113941}]},{id:23243,nodes:[{id:-1000},{id:2}]},{id:3}
]}]}};
const comment=run("https://acs.youku.com/gw/mtop.youku.columbus.ycp.query/",commentBody);
const cn=comment.data["2019061000"].data.nodes[0].nodes;
if(cn.length!==3||cn[0].nodes.length!==1||cn[0].nodes[0].id!==1||cn[1].nodes.length!==1||cn[1].nodes[0].id!==2)throw Error("Youku comment filtering");
const mango=run("https://api.mgtv.com/v3/module/list?",{data:{list:[
{moduleType:3},{moduleType:2,title:"用户信息模块",data:[{title:"领取芒果卡权益"},{title:"保留"}]},
{moduleType:7,title:"我的服务",data:[{title:"我的音乐"},{title:"客服"}]},{moduleType:1}
]}});
const ml=mango.data.list;
if(ml.length!==3||ml[0].data.length!==1||ml[1].data.length!==1||ml[1].data[0].title!=="客服")throw Error("Mango personal filtering/order");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


    def test_iqiyi_personal_home_and_mango_player_compaction_markers(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        for marker in (
            "iQIYI personal menus nested stable in-place compaction v1",
            "iQIYI home cards callback-free compaction v1",
            "Mango player modules stable in-place compaction v1",
        ):
            self.assertIn(marker, source)
        self.assertNotIn("let newMenus = []", source)
        self.assertNotIn("let newLists = []", source)
        self.assertNotIn("let newCards = []", source)
        self.assertNotIn("let newMods = []", source)
        self.assertEqual(optimize_source(source), source)

    def test_node_runtime_iqiyi_personal_home_and_mango_player(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8"),J=JSON;
function run(url,body){let result,pc=0,sc=0;const c={JSON:{parse(v){pc++;return J.parse(v)},stringify(v){sc++;return J.stringify(v)}},$request:{url},$response:{body:J.stringify(body)},$done(v){result=v},console:{log(){},warn(){},error(){}}};vm.runInNewContext(source,c,{timeout:5000});if(pc!==1||sc!==1)throw Error("JSON roundtrip "+pc+"/"+sc);return J.parse(result.body);}
const my=run("https://iface2.iqiyi.com/getMyMenus?",{data:[
 {statistic:{block:"wd_liebiao_2"},menuList:[{menuType:1}]},
 {statistic:{block:"keep"},menuList:[{menuType:121},{menuType:1,id:"menu-keep"}]},
 {statistic:{block:"keep-2"},menuList:[]}
]});
if(my.data.length!==2||my.data[0].menuList.length!==1||my.data[0].menuList[0].id!=="menu-keep"||my.data[1].statistic.block!=="keep-2")throw Error("iQIYI personal menu semantics/order");
const home=run("https://iface2.iqiyi.com/views_home/",{cards:[
 {alias_name:"ad_mobile_flow"},
 {alias_name:"normal",top_banner:{l_blocks:[{buttons:[1]},{buttons:[]},{text:"keep"}]}},
 {alias_name:"normal-2"}
]});
if(home.cards.length!==2||home.cards[0].alias_name!=="normal"||home.cards[1].alias_name!=="normal-2")throw Error("iQIYI home card filtering/order");
if("buttons" in home.cards[0].top_banner.l_blocks[0]||home.cards[0].top_banner.l_blocks[2].text!=="keep")throw Error("iQIYI home banner cleanup");
const mango=run("https://api.mgtv.com/v1/vod/info?",{data:{template:{modules:[
 {dataType:202,id:"remove"},{dataType:101,id:"keep-1",clipInfo:{rcInfo:"remove"}},
 {dataType:201,id:"keep-2",clipInfo:{other:"keep"}},{dataType:702,id:"remove-2"}
]}}});
const mods=mango.data.template.modules;
if(mods.length!==2||mods[0].id!=="keep-1"||mods[1].id!=="keep-2")throw Error("Mango module filtering/order");
if("rcInfo" in mods[0].clipInfo||mods[1].clipInfo.other!=="keep")throw Error("Mango recommendation cleanup");
'''
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_optimizer_fails_closed_for_changed_iqiyi_personal_menu_block(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        changed = source.replace(
            "iQIYI personal menus nested stable in-place compaction v1",
            "iQIYI personal menus nested stable in-place compaction v2",
        )
        changed = changed.replace(
            'url.includes("/getMyMenus?")',
            'url.includes("/getMyMenus?")',
            1,
        )
        with self.assertRaisesRegex(ValueError, "iQIYI personal menus upstream structure changed"):
            optimize_source(changed)


    def test_supported_route_guard_is_present_and_optimizer_is_idempotent(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn("CNFTP pre-parse supported-route guard v1", source)
        self.assertEqual(optimize_source(source), source)
        self.assertEqual(source.count("let obj = JSON.parse($response.body);"), 1)
        self.assertLess(source.index("const shouldProcess ="), source.index("let obj = JSON.parse($response.body);"))

    def test_node_runtime_unsupported_routes_skip_json_parse_and_stringify(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8"),nativeJSON=JSON;
let parseCalls=0,stringifyCalls=0,doneCalls=0,result;
const trackedJSON={parse(v){parseCalls++;return nativeJSON.parse(v)},stringify(v){stringifyCalls++;return nativeJSON.stringify(v)}};
const context={JSON:trackedJSON,$request:{url:"https://iface2.iqiyi.com/unhandled/large/response"},$response:{body:'{"large":[1,2,3]}'},$done(v){doneCalls++;result=v},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
if(parseCalls!==0||stringifyCalls!==0)throw Error("unsupported route parsed or serialized response");
if(doneCalls!==1||!result||Object.keys(result).length!==0)throw Error("unsupported route must pass through once");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_node_runtime_supported_route_still_applies_filter(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8"),J=JSON;
let parseCalls=0,stringifyCalls=0,result;
const trackedJSON={parse(v){parseCalls++;return J.parse(v)},stringify(v){stringifyCalls++;return J.stringify(v)}};
const context={JSON:trackedJSON,$request:{url:"https://iface2.iqiyi.com/views_comment/"},$response:{body:J.stringify({cards:[{id:"ad"},{id:"keep",alias_name:"normal"}]})},$done(v){result=v},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
if(parseCalls!==1||stringifyCalls!==1)throw Error("supported route must parse and serialize once");
const out=J.parse(result.body);
if(out.cards.length!==1||out.cards[0].id!=="keep")throw Error("supported route filtering changed");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_optimizer_fails_closed_when_supported_route_guard_is_damaged(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        damaged = source.replace("CNFTP pre-parse supported-route guard v1", "CNFTP pre-parse supported-route guard v2", 1)
        with self.assertRaisesRegex(ValueError, "CNFTP supported-route guard marker/structure drift"):
            optimize_source(damaged)


    def test_cnftp_lazy_serialization_marker_and_optimizer_idempotence(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn("CNFTP lazy response serialization v1", source)
        self.assertIn("$done(modified ? {body: JSON.stringify(obj)} : {});", source)
        self.assertIn("function setIfDifferent(", source)
        self.assertIn("function deleteIfPresent(", source)
        self.assertEqual(optimize_source(source), source)

    def test_node_runtime_supported_noop_skips_stringify(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8"),J=JSON;
let parseCalls=0,stringifyCalls=0,doneCalls=0,result;
const trackedJSON={parse(v){parseCalls++;return J.parse(v)},stringify(v){stringifyCalls++;return J.stringify(v)}};
const body={cards:[{alias_name:"normal",id:"keep-1"},{alias_name:"normal",id:"keep-2"}]};
const context={JSON:trackedJSON,$request:{url:"https://iface2.iqiyi.com/views_comment/"},$response:{body:J.stringify(body)},$done(v){doneCalls++;result=v},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
if(parseCalls!==1||stringifyCalls!==0)throw Error("no-op supported response must parse once and skip stringify: "+parseCalls+"/"+stringifyCalls);
if(doneCalls!==1||!result||Object.keys(result).length!==0)throw Error("no-op supported response must pass through once");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_node_runtime_actual_mutation_serializes_once_and_preserves_output(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8"),J=JSON;
let parseCalls=0,stringifyCalls=0,doneCalls=0,result;
const trackedJSON={parse(v){parseCalls++;return J.parse(v)},stringify(v){stringifyCalls++;return J.stringify(v)}};
const body={cards:[{id:"ad"},{id:"keep",alias_name:"normal"}]};
const context={JSON:trackedJSON,$request:{url:"https://iface2.iqiyi.com/views_comment/"},$response:{body:J.stringify(body)},$done(v){doneCalls++;result=v},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
if(parseCalls!==1||stringifyCalls!==1)throw Error("mutated response must stringify once");
if(doneCalls!==1||!result||typeof result.body!=="string")throw Error("mutated response body missing");
const out=J.parse(result.body);
if(out.cards.length!==1||out.cards[0].id!=="keep")throw Error("comment filtering changed");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


    def test_node_runtime_mango_search_noop_skips_structurally_equal_replacements(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8"),J=JSON;
let parseCalls=0,stringifyCalls=0,result;
const trackedJSON={parse(v){parseCalls++;return J.parse(v)},stringify(v){stringifyCalls++;return J.stringify(v)}};
const body={data:{default:{0:["搜索内容"]},recommend:[],interval:1000}};
const context={JSON:trackedJSON,$request:{url:"https://api.mgtv.com/mobile/recommend/v2?"},$response:{body:J.stringify(body)},$done(v){result=v},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
if(parseCalls!==1||stringifyCalls!==0)throw Error("structurally unchanged Mango response must skip stringify");
if(!result||Object.keys(result).length!==0)throw Error("Mango no-op response must pass through");
'''
        result = subprocess.run([node, "-e", harness, str(SOURCE_PATH)], capture_output=True, text=True, check=False, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_optimizer_fails_closed_when_lazy_serialization_marker_is_removed(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        damaged = source.replace("CNFTP lazy response serialization v1", "CNFTP lazy response serialization v2", 1)
        with self.assertRaisesRegex(ValueError, "CNFTP lazy serialization marker/structure drift"):
            optimize_source(damaged)


    def test_literal_array_membership_is_rewritten_to_scalar_comparisons(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        marker = "// loon-change: CNFTP literal membership scalar comparisons v1"
        self.assertEqual(source.count(marker), 1)
        self.assertNotIn(marker + "\\n", source)
        self.assertIn(marker + "\n", source)
        self.assertIn('(i?._id === "29" || i?._id === "31" || i?._id === "34")', source)
        self.assertIn('(item?.moduleType === 3 || item?.moduleType === 5 || item?.moduleType === 6 || item?.moduleType === 8)', source)
        self.assertNotRegex(source, r"\[[^\]\n]+\]\?\.includes\(")
        self.assertEqual(optimize_source(source), source)





    def test_youku_home_query_optimizer_is_callback_free_idempotent_and_fails_closed(self):
        source = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertEqual(source.count(YOUKU_HOME_QUERY_HELPER_MARKER), 1)
        self.assertEqual(source.count(YOUKU_HOME_QUERY_BRANCH_MARKER), 1)
        self.assertEqual(optimize_source(source), source)

        start = source.index('  } else if (url.includes("columbus.home.query/")) {')
        end = source.index('  } else if (url.includes("columbus.uc.query/")) {', start)
        branch = source[start:end]
        self.assertIn("compactYoukuHomeQuery(rootNodes, \"root\", rootNodesLength);", branch)
        self.assertIn(YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER, branch)
        self.assertIn(YOUKU_HOME_QUERY_HELPER_MARKER, branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)

        legacy = source[:start] + HOME_QUERY_BRANCH + source[end:]
        migrated = ensure_youku_home_query_callback_free(legacy)
        self.assertIn(YOUKU_HOME_QUERY_BRANCH_MARKER, migrated)
        self.assertNotIn("compactInPlace(", migrated[start:migrated.index('  } else if (url.includes("columbus.uc.query/"))', start)])
        self.assertEqual(ensure_youku_home_query_callback_free(migrated), migrated)

        damaged = source.replace(
            'compactYoukuHomeQuery(rootNodes, "root", rootNodesLength);',
            'compactYoukuHomeQuery(rootNodes, "unknown", rootNodesLength);',
            1,
        )
        with self.assertRaisesRegex(ValueError, "callback-free route marker/structure drift"):
            optimize_source(damaged)

    def test_node_runtime_youku_home_query_walks_deep_arrays_without_item_callbacks(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const body={data:{"2019061000":{data:{
  data:{indexPositionResult:[{id:1}]},
  nodes:[
    {data:{nodeKey:"CHILD"},nodes:[{id:999}]},
    {data:{nodeKey:"KEEP",indexPositionResult:[{id:2}],refreshImg:"bg"},nodes:[
      {typeName:"UC广告抽屉",data:{crmSale:true}},
      {id:31476,typeName:"NORMAL",data:{crmSale:true,keywords:["hot"]},nodes:[
        {typeName:"PHONE_FEED_CARD_B_AD",id:1,nodes:[]},
        {typeName:"KEEP",id:2,nodes:[
          {typeName:"PHONE_FEED_CARD_S_AD",data:{}},
          {typeName:"KEEP",data:{}},
          {typeName:"KEEP",data:{ad:true}}
        ]},
        {typeName:"KEEP",id:272768,nodes:[]}
      ]},
      {id:35505,data:{}},{id:37335,data:{}},
      {id:50000,nodes:[{id:272768},{id:3,data:{}}]}
    ]}
  ]
}}}};
let tracking=false,parseCalls=0,stringifyCalls=0,doneResult;
const lengthReads={};
function wrap(value,path){
  if(Array.isArray(value)){
    const items=[];
    for(let i=0;i<value.length;i++) items.push(wrap(value[i],path+"["+i+"]"));
    return new Proxy(items,{get(target,key,receiver){
      if(tracking&&key==="length") lengthReads[path]=(lengthReads[path]||0)+1;
      return Reflect.get(target,key,receiver);
    }});
  }
  if(value&&typeof value==="object"){
    for(const key of Object.keys(value)) value[key]=wrap(value[key],path+"."+key);
  }
  return value;
}
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(raw){parseCalls++;const parsed=wrap(nativeParse(raw),"root");tracking=true;return parsed;},
  stringify(value){tracking=false;stringifyCalls++;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:"https://acs.youku.com/gw/mtop.youku.columbus.home.query/"},
  $response:{body:nativeStringify(body)},$done(value){doneResult=value;},
  console:{log(){throw new Error("home.query should not emit logs");},warn(){},error(){}}};
const blockedMethods=["filter","map","forEach"];
const originals=blockedMethods.map(name=>Array.prototype[name]);
try{
  for(const name of blockedMethods) Array.prototype[name]=function(){throw new Error("per-item array callback method used: "+name);};
  vm.runInNewContext(source,context,{timeout:5000});
}finally{
  for(let i=0;i<blockedMethods.length;i++) Array.prototype[blockedMethods[i]]=originals[i];
}
if(parseCalls!==1||stringifyCalls!==1) throw new Error("unexpected JSON roundtrip "+parseCalls+"/"+stringifyCalls);
if(!doneResult||typeof doneResult.body!=="string") throw new Error("response body missing");
const output=nativeParse(doneResult.body),root=output.data["2019061000"].data;
if(root.nodes.length!==1||root.nodes[0].data.nodeKey!=="KEEP") throw new Error("root filtering/order changed");
if(root.data.indexPositionResult.length!==0) throw new Error("home index position card not cleared");
const node1=root.nodes[0];
if(node1.data.indexPositionResult.length!==0||"refreshImg" in node1.data) throw new Error("root node data cleanup changed");
if(node1.nodes.length!==2||node1.nodes[0].id!==31476||node1.nodes[1].id!==50000) throw new Error("level2 filtering/order changed");
const node2=node1.nodes[0];
if("crmSale" in node2.data||"keywords" in node2.data) throw new Error("level2 promo cleanup changed");
if(node2.nodes.length!==1||node2.nodes[0].id!==2) throw new Error("level3 filtering/order changed");
if(node2.nodes[0].nodes.length!==1||node2.nodes[0].nodes[0].data.ad) throw new Error("level4 filtering changed");
if(node1.nodes[1].nodes.length!==1||node1.nodes[1].nodes[0].id!==3) throw new Error("nested level3 id filter changed");
const nodeArrayReads=Object.entries(lengthReads).filter(([path])=>path.endsWith(".nodes"));
if(nodeArrayReads.length<4||nodeArrayReads.some(([,count])=>count!==1)) throw new Error("nested node-array lengths were not snapshotted once: "+nativeStringify(lengthReads));
'''
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_node_runtime_iqiyi_home_walker_uses_indexed_single_pass_and_lazy_serialization(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for CNFTP runtime tests")
        harness = r"""
const fs = require("fs"), vm = require("vm"), source = fs.readFileSync(process.argv[1], "utf8");
const J = JSON;
const cases = [
  {
    name: "clean",
    body: { cards: [{ id: "keep", alias_name: "normal", top_banner: {
      l_blocks: [{ id: "empty", buttons: [] }, { id: "plain" }]
    }}]}
  },
  {
    name: "dirty",
    body: { cards: [
      { id: "ad-a", alias_name: "ad_mobile_flow" },
      { id: "keep-a", alias_name: "normal", top_banner: { l_blocks: [
        { id: "remove-buttons", buttons: [1, 2] },
        { id: "keep-empty", buttons: [] },
        { id: "keep-null", buttons: null }
      ]}},
      { id: "ad-b", alias_name: "focus" },
      { id: "keep-b", alias_name: "normal" }
    ]}
  }
];
const results = [];
for (const item of cases) {
  let tracking = false, doneCalls = 0, doneResult;
  const counts = { parse: 0, stringify: 0 };
  const lengthReads = {};
  function wrap(value, path) {
    if (Array.isArray(value)) {
      const entries = [];
      for (let i = 0; i < value.length; i++) entries.push(wrap(value[i], path + "[" + i + "]"));
      return new Proxy(entries, {
        get(target, key, receiver) {
          if (tracking && key === "length") lengthReads[path] = (lengthReads[path] || 0) + 1;
          return Reflect.get(target, key, receiver);
        }
      });
    }
    if (value && typeof value === "object") {
      for (const key of Object.keys(value)) value[key] = wrap(value[key], path + "." + key);
    }
    return value;
  }
  const rawBody = J.stringify(item.body);
  const trackedJSON = {
    parse(raw) { counts.parse++; const value = wrap(J.parse(raw), "root"); tracking = true; return value; },
    stringify(value) { tracking = false; counts.stringify++; return J.stringify(value); }
  };
  const context = {
    JSON: trackedJSON,
    $request: { url: "https://iface2.iqiyi.com/views_home/" },
    $response: { body: rawBody },
    $done(value) { doneCalls++; doneResult = value; },
    console: { log() {}, warn() {}, error() {} }
  };
  vm.runInNewContext(
    "Array.prototype.filter = Array.prototype.map = Array.prototype.forEach = function() { throw new Error('callback array method used'); };",
    context
  );
  vm.runInNewContext(source, context, { timeout: 5000 });
  if (doneCalls !== 1 || counts.parse !== 1) throw new Error(item.name + ": response must complete and parse exactly once");
  if (lengthReads["root.cards"] !== 1) throw new Error(item.name + ": cards length must be read once: " + J.stringify(lengthReads));
  if (item.name === "clean") {
    if (counts.stringify !== 0 || !doneResult || Object.keys(doneResult).length !== 0) {
      throw new Error("clean response must pass through without serialization");
    }
    if (lengthReads["root.cards[0].top_banner.l_blocks"] !== 1 ||
        lengthReads["root.cards[0].top_banner.l_blocks[0].buttons"] !== 1) {
      throw new Error("clean nested arrays must have one length read: " + J.stringify(lengthReads));
    }
  } else {
    if (counts.stringify !== 1 || !doneResult || typeof doneResult.body !== "string") {
      throw new Error("changed response must serialize exactly once");
    }
    const output = J.parse(doneResult.body);
    if (output.cards.length !== 2 || output.cards[0].id !== "keep-a" || output.cards[1].id !== "keep-b") {
      throw new Error("home card filtering/order changed");
    }
    const blocks = output.cards[0].top_banner.l_blocks;
    if (Object.prototype.hasOwnProperty.call(blocks[0], "buttons")) throw new Error("non-empty action buttons were not removed");
    if (!Array.isArray(blocks[1].buttons) || blocks[1].buttons.length !== 0) throw new Error("empty button arrays must be preserved");
    if (blocks[2].buttons !== null) throw new Error("null button property must be preserved");
    if (lengthReads["root.cards[1].top_banner.l_blocks"] !== 1 ||
        lengthReads["root.cards[1].top_banner.l_blocks[0].buttons"] !== 1 ||
        lengthReads["root.cards[1].top_banner.l_blocks[1].buttons"] !== 1) {
      throw new Error("dirty nested property lengths must be cached: " + J.stringify(lengthReads));
    }
  }
  results.push({ name: item.name, counts, doneCalls, lengthReads });
}
process.stdout.write(J.stringify(results));
"""
        result = subprocess.run(
            [node, "-e", harness, str(SOURCE_PATH)],
            capture_output=True, text=True, check=False, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == "__main__":
    unittest.main()
