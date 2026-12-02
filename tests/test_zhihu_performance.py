import json, shutil, subprocess, unittest
from pathlib import Path
from optimize_zhihu import LOCAL, REMOTE, MARKER, PRE_PARSE_GUARD_MARKER, NOOP_LENGTH_WRITE_MARKER, add_preparse_route_guard, optimize_zhihu_route_dispatch_cache, optimize_compaction_noop_length_write, optimize_source, rewrite_plugin

ROOT=Path(__file__).resolve().parent
NODE=shutil.which("node")

class ZhihuOptimizerTests(unittest.TestCase):
    def test_source_snapshot_and_all_filters_are_compacted_in_place(self):
        src=(ROOT/"scripts/zhihu/zhihu.js").read_text(encoding="utf-8")
        self.assertIn(MARKER,src)
        self.assertEqual(optimize_source(src),src)
        self.assertEqual(src.count("compactInPlace(")-1,11)
        self.assertNotIn(".filter(",src)
        self.assertNotIn("Object.fromEntries(",src)
        self.assertNotIn('.split("&")',src)
        self.assertNotIn('split(",", 1)',src)
        self.assertNotIn("function fixPos(",src)
        self.assertIn("onKeep",src)
        self.assertNotIn("getUrlParamValue(item.fields.header.url",src)
        self.assertEqual(src.count("fallbackSearch"),3)


    def test_preparse_route_guard_is_idempotent_and_fails_closed_on_route_drift(self):
        source=(ROOT/"scripts/zhihu/zhihu.js").read_text(encoding="utf-8")
        self.assertIn(PRE_PARSE_GUARD_MARKER,source)
        self.assertEqual(add_preparse_route_guard(source),source)
        damaged=source.replace(
            'url.includes("/topstory/recommend")',
            'url.includes("/topstory/recommend-disabled")',
            1,
        )
        with self.assertRaisesRegex(ValueError,"route inventory drift"):
            add_preparse_route_guard(damaged)
        self.assertEqual(optimize_source(source),source)

    def test_cached_route_dispatch_is_idempotent_and_checks_each_path_once(self):
        source=(ROOT/"scripts/zhihu/zhihu.js").read_text(encoding="utf-8")
        self.assertIn("// loon-change: Zhihu cached route dispatch v1",source)
        self.assertEqual(optimize_zhihu_route_dispatch_cache(source),source)
        for route in (
            "/answers/v2/","/articles/v2/","/api/cloud/config/all","/api/v4/answers",
            "/api/v4/articles","/appcloud2.zhihu.com/v3/config","/bazaar/vip_tab/header",
            "/commercial_api/app_float_layer","/feed/render/tab/config","/moments_v3",
            "/next-bff","/next-data","/next-render","/questions/","/root/tab",
            "/topstory/hot-lists/everyone-seeing","/topstory/hot-lists/total","/topstory/recommend"
        ):
            self.assertEqual(source.count('url.includes("'+route+'")'),1,route)
        self.assertIn("if (isZhihuTopstoryRecommend)",source)
        self.assertEqual(optimize_source(source),source)

    @unittest.skipUnless(NODE,"Node.js required for cached route-dispatch runtime tests")
    def test_route_dispatch_evaluates_each_substring_once(self):
        runner=r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync("scripts/zhihu/zhihu.js","utf8");
const checked=[];
const url={includes(value){checked.push(value);return value==="/topstory/recommend";}};
let done;
const ctx={$request:{url},$response:{body:JSON.stringify({data:[]})},$done:value=>done=value,
console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,ctx,{timeout:5000});
process.stdout.write(JSON.stringify({checked,done}));
"""
        run=subprocess.run([NODE,"-e",runner],cwd=ROOT,capture_output=True,text=True,check=True,timeout=10)
        result=json.loads(run.stdout)
        self.assertEqual(len(result["checked"]),18)
        self.assertEqual(len(set(result["checked"])),18)
        self.assertIn("/topstory/recommend",result["checked"])

    @unittest.skipUnless(NODE,"Node.js required for pre-parse route-guard tests")
    def test_unmatched_routes_skip_json_parse_and_stringify(self):
        runner=r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync("scripts/zhihu/zhihu.js","utf8");
const native=JSON;let parseCalls=0,stringifyCalls=0,done;
const tracked={parse(v){parseCalls++;return native.parse(v);},stringify(v){stringifyCalls++;return native.stringify(v);}};
const ctx={JSON:tracked,$request:{url:"https://api.zhihu.com/unrelated/large"},$response:{body:native.stringify({data:[{payload:"x".repeat(2000)}]})},$done:v=>done=v,console:{log(){}}};
vm.runInNewContext(source,ctx,{timeout:5000});
process.stdout.write(native.stringify({done,parseCalls,stringifyCalls}));
"""
        run=subprocess.run([NODE,"-e",runner],cwd=ROOT,capture_output=True,text=True,check=True,timeout=10)
        result=json.loads(run.stdout)
        self.assertEqual(result,{"done":{},"parseCalls":0,"stringifyCalls":0})

    def test_exact_eight_plugin_triggers_are_rewritten(self):
        dollar=chr(36)
        fixture="[Script]\n"+"\n".join(
            f'response if {dollar}{{url}} ~= /^https:\\/\\/zhihu{i}/ then script("{REMOTE}")'
            for i in range(8)
        )+"\n[MITM]\nhostname = api.zhihu.com\n"
        out=rewrite_plugin(fixture)
        self.assertEqual(out.count(LOCAL),8)
        self.assertNotIn(REMOTE,out)
        self.assertEqual(rewrite_plugin(out),out)

    def test_trigger_inventory_drift_fails_closed(self):
        fixture=f'[Script]\nresponse if {chr(36)}{{url}} ~= /^https:\\/\\/zhihu/ then script("{REMOTE}")\n'
        with self.assertRaisesRegex(ValueError,"trigger inventory changed"):rewrite_plugin(fixture)

    @unittest.skipUnless(NODE,"Node.js required for response runtime tests")
    def test_topstory_feed_compacts_once_and_preserves_video_ids(self):
        runner=r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync("scripts/zhihu/zhihu.js","utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));let done;
const ctx={$request:{url:payload.url},$response:{body:JSON.stringify(payload.body)},$done:v=>done=v,
console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,ctx,{timeout:5000});
process.stdout.write(JSON.stringify(done));
"""
        body={"data":[
          {"type":"market_card","fields":{"header":{"url":"https://www.zhihu.com/video?videoID=market-1"},"body":{"video":{"id":"old-market"}}}},
          {"type":"common_card","extra":{"type":"drama"}},
          {"type":"common_card","common_card":{"feed_content":{"video":{"id":"old-fallback"}}}},
          {"type":"common_card","extra":{"type":"zvideo"},"common_card":{"feed_content":{"video":{"customized_page_url":"https://www.zhihu.com/video?x=1&videoID=old&videoID=custom-2#fragment","id":"old-custom"}}}},
          {"type":"common_card","common_card":{"footline":{"elements":[{"text":{"panel_text":"广告推广"}}]}}},
          {"type":"common_card","common_card":{"feed_content":{"source_line":{"elements":[{},{"text":{"panel_text":"盐选专栏"}}]}}}},
          {"type":"common_card","promotion_extra":{}},
          {"type":"aggregation_card"},
          {"type":"feed_advert"},
          {"type":"normal_card"}
        ]}
        run=subprocess.run([NODE,"-e",runner],input=json.dumps({"url":"https://api.zhihu.com/topstory/recommend?fixture=1","body":body}),
          cwd=ROOT,capture_output=True,text=True,check=True,timeout=10)
        out=json.loads(json.loads(run.stdout)["body"])
        ids=[item["type"] for item in out["data"]]
        self.assertEqual(ids,["market_card","common_card","common_card","normal_card"])
        self.assertEqual(out["data"][0]["fields"]["body"]["video"]["id"],"market-1")
        self.assertEqual(out["data"][1]["common_card"]["feed_content"]["video"]["id"],'"old-fallback"')
        self.assertEqual(out["data"][2]["common_card"]["feed_content"]["video"]["id"],"custom-2")
        self.assertEqual([item["offset"] for item in out["data"]],[1,2,3,4])

    @unittest.skipUnless(NODE,"Node.js required for response runtime tests")
    def test_empty_body_ends_without_attempting_json_parse(self):
        runner=r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync("scripts/zhihu/zhihu.js","utf8");
let calls=[];const ctx={$request:{url:"https://api.zhihu.com/topstory/recommend"},$response:{body:""},
$done:v=>calls.push(v),console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,ctx,{timeout:5000});process.stdout.write(JSON.stringify(calls));
"""
        run=subprocess.run([NODE,"-e",runner],cwd=ROOT,capture_output=True,text=True,check=True,timeout=10)
        self.assertEqual(json.loads(run.stdout),[{}])

class ZhihuCompactionNoopLengthWriteTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = (ROOT / "scripts/zhihu/zhihu.js").read_text(encoding="utf-8")
        self.assertIn(NOOP_LENGTH_WRITE_MARKER, source)
        self.assertEqual(optimize_compaction_noop_length_write(source), source)
        damaged = source.replace(
            "if (write !== length) items.length = write;",
            "items.length = write;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_compaction_noop_length_write(damaged)

    @unittest.skipUnless(NODE, "Node.js required for Zhihu compaction write-count tests")
    def test_unchanged_arrays_avoid_length_write_and_filtered_arrays_truncate_once(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync("scripts/zhihu/zhihu.js", "utf8");
const NativeJSON = JSON;
function run(items) {
  let lengthWrites = 0, indexWrites = 0, done;
  const trackedJSON = {
    parse(text) {
      const value = NativeJSON.parse(text);
      value.selected_sections = new Proxy(value.selected_sections, {
        set(target, key, next, receiver) {
          if (key === "length") lengthWrites++;
          else if (/^(0|[1-9][0-9]*)$/.test(String(key))) indexWrites++;
          return Reflect.set(target, key, next, receiver);
        }
      });
      return value;
    },
    stringify(value) { return NativeJSON.stringify(value); }
  };
  const context = {
    JSON: trackedJSON,
    $request: { url: "https://api.zhihu.com/feed/render/tab/config?fixture=1" },
    $response: { body: NativeJSON.stringify({ selected_sections: items }) },
    $done(value) { done = value; },
    console: { log() {}, warn() {}, error() {} }
  };
  vm.runInNewContext(source, context, { timeout: 5000 });
  if (!done || typeof done.body !== "string") throw new Error("Zhihu response was not serialized");
  return { output: NativeJSON.parse(done.body), lengthWrites, indexWrites };
}
const clean = run([{tab_type:"recommend"}, {tab_type:"following"}]);
if (clean.lengthWrites !== 0 || clean.indexWrites !== 0) {
  throw new Error("unchanged array performed writes: " + JSON.stringify(clean));
}
if (clean.output.selected_sections.length !== 2) throw new Error("clean array output changed");
const filtered = run([{tab_type:"activity"}, {tab_type:"recommend"}]);
if (filtered.lengthWrites !== 1 || filtered.indexWrites !== 1) {
  throw new Error("filtered array write counts mismatch: " + JSON.stringify(filtered));
}
if (filtered.output.selected_sections.length !== 1 ||
    filtered.output.selected_sections[0].tab_type !== "recommend") {
  throw new Error("filtered array output changed");
}
""";
        run = subprocess.run(
            [NODE, "-e", runner],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        self.assertEqual(run.stdout, "")


