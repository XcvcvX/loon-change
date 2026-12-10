import json, shutil, subprocess, unittest
from pathlib import Path
from optimize_zhihu import LOCAL, REMOTE, MARKER, PRE_PARSE_GUARD_MARKER, NOOP_LENGTH_WRITE_MARKER, LAZY_SERIALIZATION_MARKER, add_preparse_route_guard, optimize_zhihu_route_dispatch_cache, optimize_compaction_noop_length_write, optimize_lazy_noop_response_serialization, optimize_source, rewrite_plugin

ROOT=Path(__file__).resolve().parent
NODE=shutil.which("node")

class ZhihuOptimizerTests(unittest.TestCase):
    def test_source_snapshot_and_all_filters_are_compacted_in_place(self):
        src=(ROOT/"scripts/zhihu/zhihu.js").read_text(encoding="utf-8")
        self.assertIn(MARKER,src)
        self.assertLess(src.index("let modified = false;"), src.index("function compactInPlace("))
        self.assertIn(LAZY_SERIALIZATION_MARKER,src)
        self.assertIn('if (modified) $done({body: JSON.stringify(obj)});', src)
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
            "const length = items.length;",
            "const arrayLength = items.length;",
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
  let lengthWrites = 0, indexWrites = 0, stringifyCount = 0, done;
  const originalBody = NativeJSON.stringify({ selected_sections: items });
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
    stringify(value) { stringifyCount++; return NativeJSON.stringify(value); }
  };
  const context = {
    JSON: trackedJSON,
    $request: { url: "https://api.zhihu.com/feed/render/tab/config?fixture=1" },
    $response: { body: originalBody },
    $done(value) { done = value; },
    console: { log() {}, warn() {}, error() {} }
  };
  vm.runInNewContext(source, context, { timeout: 5000 });
  if (!done) throw new Error("Zhihu response did not call $done");
  const hasBody = typeof done.body === "string";
  const output = hasBody ? NativeJSON.parse(done.body) : NativeJSON.parse(originalBody);
  return { output, lengthWrites, indexWrites, stringifyCount, hasBody };
}
const clean = run([{tab_type:"recommend"}, {tab_type:"following"}]);
if (clean.lengthWrites !== 0 || clean.indexWrites !== 0 || clean.stringifyCount !== 0 || clean.hasBody) {
  throw new Error("unchanged array performed writes: " + JSON.stringify(clean));
}
if (clean.output.selected_sections.length !== 2) throw new Error("clean array output changed");
const filtered = run([{tab_type:"activity"}, {tab_type:"recommend"}]);
if (filtered.lengthWrites !== 1 || filtered.indexWrites !== 1 || filtered.stringifyCount !== 1 || !filtered.hasBody) {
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




class ZhihuLazySerializationRuntimeTests(unittest.TestCase):
    @unittest.skipUnless(NODE, "Node.js required for Zhihu lazy-serialization runtime tests")
    def test_all_supported_route_families_skip_noop_serialization_and_dirty_routes_serialize_once(self):
        thread_sync = {
            "LocalDNSSetHostWhiteList": [],
            "isOpenLocalDNS": "0",
            "ZHBackUpIP_Switch_Open": "0",
            "dns_ip_detector_operation_lock": "1",
            "ZHHTTPSessionManager_setupZHHTTPHeaderField": "1",
        }
        clean_config_value = {"start_time": "3818332800", "end_time": "3818419199"}
        clean_app_config = {
            "config": {
                "homepage_feed_tab": {
                    "tab_infos": [{
                        "tab_type": "activity_tab",
                        "start_time": "3818332800",
                        "end_time": "3818419199",
                    }]
                },
                "zombie_conf": {"zombieEnable": False},
                "gray_modeenable": False,
                "gray_mode": {"start_time": "3818332800", "end_time": "3818419199"},
                "zhcnh_thread_sync": thread_sync,
                "zvideo_max_number": 1,
                "is_show_followguide_alert": False,
            }
        }
        clean_cases = [
            ("https://api.zhihu.com/answers/v2/123", {"third_business": {"related_queries": {"queries": []}}}),
            ("https://api.zhihu.com/articles/v2/123", {"third_business": {"related_queries": {"queries": []}}}),
            ("https://api.zhihu.com/api/cloud/config/all", {"data": {"configs": [
                {"configKey": "feed_gray_theme", "configValue": clean_config_value, "status": False},
                {"configKey": "feed_top_res", "configValue": clean_config_value, "status": False},
            ]}}),
            ("https://api.zhihu.com/api/v4/answers/123", {"ok": True}),
            ("https://api.zhihu.com/api/v4/articles/123", {"ok": True}),
            ("https://appcloud2.zhihu.com/v3/config", clean_app_config),
            ("https://api.zhihu.com/bazaar/vip_tab/header", {"ok": True}),
            ("https://api.zhihu.com/commercial_api/app_float_layer", {"feed_egg": True}),
            ("https://api.zhihu.com/feed/render/tab/config", {"selected_sections": [{"tab_type": "recommend"}]}),
            ("https://api.zhihu.com/moments_v3", {"data": [{"title": "普通动态"}]}),
            ("https://api.zhihu.com/next-bff", {"data": [{"origin_data": {"type": "post", "resource_type": "post"}}]}),
            ("https://api.zhihu.com/next-data", {"data": {"data": [{"type": "answer", "data": {"answer_type": "NORMAL"}}]}}),
            ("https://api.zhihu.com/next-render", {"data": [{"type": "normal_card"}]}),
            ("https://api.zhihu.com/questions/123", {"data": [{"target": {"answer_type": "normal"}}]}),
            ("https://api.zhihu.com/root/tab", {"tab_list": [{"tab_name": "推荐"}]}),
            ("https://api.zhihu.com/topstory/hot-lists/everyone-seeing", {"data": {"data": [{"target": {"metrics_area": {"text": "普通内容"}}}]}}),
            ("https://api.zhihu.com/topstory/hot-lists/total", {"data": [{"id": 1}]}),
            ("https://api.zhihu.com/topstory/recommend", {"data": [{"type": "normal_card", "offset": 1}]}),
        ]
        dirty_cases = [
            ("https://api.zhihu.com/answers/v2/123", {"third_business": {"related_queries": {"queries": [1]}}}),
            ("https://api.zhihu.com/api/cloud/config/all", {"data": {"configs": [
                {"configKey": "feed_gray_theme", "configValue": {"start_time": "0", "end_time": "1"}, "status": True}
            ]}}),
            ("https://api.zhihu.com/api/v4/articles/123", {"paging": {"next": "page-2"}}),
            ("https://appcloud2.zhihu.com/v3/config", {"config": {"zombie_conf": {"zombieEnable": True}}}),
            ("https://api.zhihu.com/feed/render/tab/config", {"selected_sections": [
                {"tab_type": "activity"}, {"tab_type": "recommend"}
            ]}),
            ("https://api.zhihu.com/topstory/recommend", {"data": [{"type": "normal_card", "offset": 0}]}),
        ]
        cases = [
            {"url": url, "body": body, "changed": False}
            for url, body in clean_cases
        ] + [
            {"url": url, "body": body, "changed": True}
            for url, body in dirty_cases
        ]
        runner = r"""
const fs=require("fs"),vm=require("vm"),NativeJSON=JSON;
const source=fs.readFileSync("scripts/zhihu/zhihu.js","utf8");
const cases=NativeJSON.parse(fs.readFileSync(0,"utf8"));
const results=cases.map(testCase=>{
  let done,parseCount=0,stringifyCount=0;
  const trackedJSON={
    parse(value){parseCount++;return NativeJSON.parse(value);},
    stringify(value){stringifyCount++;return NativeJSON.stringify(value);}
  };
  const originalBody=NativeJSON.stringify(testCase.body);
  const context={
    JSON:trackedJSON,
    $request:{url:testCase.url},
    $response:{body:originalBody},
    $done(value){done=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  if(!done) throw new Error("missing $done for "+testCase.url);
  const hasBody=typeof done.body==="string";
  return {
    hasBody,parseCount,stringifyCount,
    output:hasBody?NativeJSON.parse(done.body):NativeJSON.parse(originalBody)
  };
});
process.stdout.write(NativeJSON.stringify(results));
"""
        run = subprocess.run(
            [NODE, "-e", runner],
            input=json.dumps(cases, ensure_ascii=False),
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        results = json.loads(run.stdout)
        self.assertEqual(len(results), len(cases))
        for index, (case, result) in enumerate(zip(cases, results)):
            with self.subTest(url=case["url"], index=index):
                self.assertEqual(result["parseCount"], 1)
                self.assertEqual(result["stringifyCount"], 1 if case["changed"] else 0)
                self.assertEqual(result["hasBody"], case["changed"])
        self.assertEqual(results[0]["output"]["third_business"]["related_queries"]["queries"], [])
        self.assertEqual(results[1]["output"]["third_business"]["related_queries"]["queries"], [])
        self.assertEqual(results[len(clean_cases)]["output"]["third_business"]["related_queries"]["queries"], [])
        self.assertEqual(results[len(clean_cases)+2]["output"], {})
        self.assertFalse(results[len(clean_cases)+3]["output"]["config"]["zombie_conf"]["zombieEnable"])
        self.assertEqual(
            results[len(clean_cases)+4]["output"]["selected_sections"],
            [{"tab_type": "recommend"}],
        )
        self.assertEqual(results[len(clean_cases)+5]["output"]["data"][0]["offset"], 1)

    def test_lazy_serialization_optimizer_is_idempotent_and_rejects_partial_application(self):
        source = (ROOT / "scripts/zhihu/zhihu.js").read_text(encoding="utf-8")
        self.assertIn(LAZY_SERIALIZATION_MARKER, source)
        self.assertEqual(optimize_lazy_noop_response_serialization(source), source)
        damaged = source.replace(
            'if (modified) $done({body: JSON.stringify(obj)});',
            '$done({body: JSON.stringify(obj)});',
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_lazy_noop_response_serialization(damaged)


