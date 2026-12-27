import json
import shutil
import subprocess
import unittest
from pathlib import Path

NODE = shutil.which("node")
SCRIPT = Path(__file__).resolve().parent / "scripts" / "taobao" / "taobao.js"
from optimize_taobao import KELEE_PATH, LOCAL, CLEAR_ARRAY_PROPERTY_MARKER, SPLASH_HOME_OBJECT_MARKER, optimize_clear_array_property_access, optimize_splash_home_object, optimize_runtime_source, rewrite_plugin, UNUSED_SETTER_HELPER_MARKER, optimize_unused_setter_helper

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "allAdRewrite.plugin"


def fixture(guide=True, poplayer=True, extra=False):
    lines = [
        "[Script]",
        "http-response guide-acs cloudvideo splash script-path=" + LOCAL + ",tag=TAOBAO,requires-body=true",
        "http-response poplayer script-path=" + LOCAL + ",tag=TAOBAO-2,requires-body=true",
    ]
    base = "https://raw.githubusercontent.com/ifflagged/Romeo/abc123" + KELEE_PATH
    if guide:
        lines.append(f'response if ${{url}} ~= /^guide-acs.*cloudvideo.*splash/ then script("{base}") with tag="Taobao", requires_body=true')
    if poplayer:
        lines.append(f'response if ${{url}} ~= /^poplayer/ then script("{base}") with tag="Taobao", requires_body=true')
    if extra:
        lines.append(f'response if ${{url}} ~= /^unexpected/ then script("{base}") with tag="Other", requires_body=true')
    lines.extend([
        'response if ${url} ~= /mdkd/ then script("https://example.invalid/pdd.js") with tag="PDD", requires_body=true',
        "[MITM]",
        "hostname = guide-acs.m.taobao.com,poplayer.template.alibaba.com",
    ])
    return "\n".join(lines) + "\n"


class TaobaoDeduplicationTests(unittest.TestCase):
    def test_exact_duplicate_handlers_are_removed_and_local_triggers_remain(self):
        result = rewrite_plugin(fixture())
        self.assertEqual(result.count(LOCAL), 2)
        self.assertNotIn(KELEE_PATH, result)
        self.assertIn("mdkd", result)
        self.assertIn("[MITM]", result)
        self.assertEqual(rewrite_plugin(result), result)

    def test_repository_snapshot_contains_only_local_optimized_handlers_after_cleanup(self):
        result = rewrite_plugin(PLUGIN.read_text(encoding="utf-8"))
        self.assertNotIn(KELEE_PATH, result)
        # Legacy local triggers superseded by xingjiu29 Taobao integration.
        self.assertEqual(result.count(LOCAL), 0)
        self.assertIn("scripts/taobao/TaobaoXingjiu.js", result)
        self.assertEqual(rewrite_plugin(result), result)

    def test_missing_local_coverage_fails_closed(self):
        broken = fixture().replace(LOCAL, "https://example.invalid/taobao.js", 1)
        with self.assertRaisesRegex(ValueError, "Local optimized Taobao trigger inventory changed"):
            rewrite_plugin(broken)

    def test_partial_or_unknown_kelee_inventory_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "trigger inventory changed"):
            rewrite_plugin(fixture(poplayer=False))
        with self.assertRaisesRegex(ValueError, "Unrecognized Taobao Kelee URL matcher"):
            rewrite_plugin(fixture(extra=True))

    def test_no_duplicate_handlers_is_a_noop(self):
        original = fixture(guide=False, poplayer=False)
        self.assertEqual(rewrite_plugin(original), original)


@unittest.skipUnless(NODE, "Node.js is required for Taobao response runtime tests")
class TaobaoLazySerializationTests(unittest.TestCase):
    def run_script(self, url, body):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync(process.argv[1], "utf8");
let doneResult;
const context = {
  $request: { url: payload.url },
  $response: { body: JSON.stringify(payload.body) },
  $done(value) { doneResult = value; },
  __stringifyCount: 0,
  __parseCount: 0
};
vm.createContext(context);
vm.runInContext(
  "const native = JSON.stringify.bind(JSON); JSON.stringify = function(value) { __stringifyCount++; return native(value); }; const nativeParse = JSON.parse.bind(JSON); JSON.parse = function(value) { __parseCount++; return nativeParse(value); };",
  context
);
vm.runInContext(source, context, { timeout: 5000 });
const result = { parseCount: context.__parseCount, stringifyCount: context.__stringifyCount, passThrough: !doneResult || typeof doneResult.body !== "string" };
if (!result.passThrough) result.output = JSON.parse(doneResult.body);
process.stdout.write(JSON.stringify(result));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": url, "body": body}),
            capture_output=True, text=True, check=True, timeout=10,
        )
        return json.loads(completed.stdout)

    def test_already_normalized_splash_skips_serialization(self):
        item = {
            "waitTime": "0", "times": "0", "hotStart": "false", "haveVoice": "false",
            "hideTBLogo": "false", "enable4G": "false", "coldStart": "false",
            "startTime": "3818332800000", "endTime": "3818419199000",
            "gmtStart": "2090-12-31 00:00:00", "gmtEnd": "2090-12-31 23:59:59",
            "gmtStartMs": "3818332800000", "gmtEndMs": "3818419199000",
            "imgUrl": "", "videoUrl": "",
        }
        body = {"data": {"containers": {"splash_home_base": {
            "base": {"sections": [{"bizData": {"taobao-splash": {"data": [item]}}}]}
        }}}}
        result = self.run_script("https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get", body)
        self.assertTrue(result["passThrough"])
        self.assertEqual(result["stringifyCount"], 0)

    def test_poplayer_main_images_are_cleared_and_serialized_once(self):
        body = {"res": {"images": []}, "mainRes": {"images": ["ad.png"]}, "enable": True}
        result = self.run_script("https://poplayer.template.alibaba.com/mtop", body)
        self.assertFalse(result["passThrough"])
        self.assertEqual(result["stringifyCount"], 1)
        self.assertEqual(result["output"]["mainRes"]["images"], [])
        self.assertFalse(result["output"]["enable"])

    def test_poplayer_enable_value_is_read_once_before_direct_update(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8")),nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let doneResult,readCount=0,tracking=true,enableValue=payload.body.enable;
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    Object.defineProperty(parsed,"enable",{enumerable:true,configurable:true,
      get(){if(tracking)readCount++;return enableValue;},set(value){enableValue=value;}});
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}
};
vm.createContext(context);
vm.runInContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,readCount,enableValue}));
""";
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({
                "url": "https://poplayer.template.alibaba.com/mtop",
                "body": {"res": {"images": []}, "mainRes": {"images": []}, "enable": True}
            }),
            capture_output=True, text=True, check=True, timeout=10
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["readCount"], 1)
        self.assertFalse(result["enableValue"])
        self.assertEqual(json.loads(result["doneResult"]["body"])["enable"], False)

    def test_already_clean_poplayer_skips_serialization(self):
        body = {"res": {"images": [], "videos": []}, "mainRes": {"images": []}, "enable": False}
        result = self.run_script("https://poplayer.template.alibaba.com/mtop", body)
        self.assertTrue(result["passThrough"])
        self.assertEqual(result["stringifyCount"], 0)


    def test_unrelated_response_skips_json_parse(self):
        result = self.run_script("https://acs.m.taobao.com/gw/mtop.taobao.detail.getdetail", {"large": [1, 2, 3]})
        self.assertTrue(result["passThrough"])
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["stringifyCount"], 0)

    def test_splash_traversal_uses_cached_references_and_indexed_loops(self):
        from optimize_taobao import SPLASH_LOOP_MARKER, optimize_runtime_source
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SPLASH_LOOP_MARKER, source)
        from optimize_taobao import SPLASH_ARRAY_LENGTH_MARKER
        self.assertIn(SPLASH_ARRAY_LENGTH_MARKER, source)
        self.assertIn("const sectionCount = Array.isArray(sections) ? sections.length : 0;", source)
        self.assertIn("const bizData = sections[sectionIndex]?.bizData;", source)
        self.assertIn('const splashItems = bizData?.["taobao-splash"]?.data;', source)
        self.assertIn("const itemCount = Array.isArray(splashItems) ? splashItems.length : 0;", source)
        self.assertIn("if (itemCount === 0) continue;", source)
        self.assertIn("for (let sectionIndex = 0; sectionIndex < sectionCount; sectionIndex++)", source)
        self.assertIn("for (let itemIndex = 0; itemIndex < itemCount; itemIndex++)", source)
        self.assertNotIn("for (let items of splash.base.sections)", source)
        self.assertNotIn('for (let item of items.bizData["taobao-splash"].data)', source)
        self.assertEqual(optimize_runtime_source(source), source)

    def test_splash_optimizer_fails_closed_on_unknown_upstream_shape(self):
        from optimize_taobao import optimize_splash_loop
        source = SCRIPT.read_text(encoding="utf-8")
        damaged = source.replace("// loon-change: Taobao indexed splash traversal v1", "", 1)
        damaged = damaged.replace("const sections = obj.data.containers.splash_home_base.base?.sections;", "const sections = obj.data.other;", 1)
        with self.assertRaisesRegex(ValueError, "splash traversal anchor"):
            optimize_splash_loop(damaged)

    def test_supported_routes_are_guarded_before_parse_and_guard_is_idempotent(self):
        from optimize_taobao import RUNTIME_MARKER, optimize_runtime_source
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(RUNTIME_MARKER, source)
        self.assertLess(source.index("const shouldProcess ="), source.index("JSON.parse($response.body)"))
        self.assertEqual(optimize_runtime_source(source), source)

    def test_route_classification_is_cached_once_and_reused(self):
        from optimize_taobao import ROUTE_CLASSIFICATION_MARKER, optimize_runtime_source
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(ROUTE_CLASSIFICATION_MARKER, source)
        self.assertEqual(source.count('url.includes("guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query")'), 1)
        self.assertEqual(source.count('url.includes("guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get")'), 1)
        self.assertEqual(source.count('url.includes("poplayer.template.alibaba.com/")'), 1)
        self.assertIn("if (isCloudVideo) {", source)
        self.assertIn("} else if (isSplash) {", source)
        self.assertIn("} else if (isPoplayer) {", source)
        self.assertEqual(optimize_runtime_source(source), source)

    def test_route_optimizer_repairs_original_upstream_form(self):
        from optimize_taobao import OLD_ROUTE_GUARD, optimize_route_classification
        source = SCRIPT.read_text(encoding="utf-8")
        current_guard = source[source.index("  // loon-change: Taobao pre-parse supported-route guard v1"):source.index("  const obj = JSON.parse($response.body);")]
        source = source.replace(current_guard, OLD_ROUTE_GUARD + "\\n", 1)
        source = source.replace("if (isCloudVideo) {", 'if (url.includes("mtop.taobao.cloudvideo.video.query")) {', 1)
        source = source.replace("} else if (isSplash) {", '} else if (url.includes("mtop.taobao.wireless.home.splash.awesome.get")) {', 1)
        source = source.replace("} else if (isPoplayer) {", '} else if (url.includes("poplayer.template.alibaba.com")) {', 1)
        repaired = optimize_route_classification(source)
        self.assertIn("const isCloudVideo = url.includes(", repaired)
        self.assertIn("if (isCloudVideo) {", repaired)
        self.assertEqual(optimize_route_classification(repaired), repaired)


class TaobaoSplashMediaSingleReadTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_taobao import SPLASH_MEDIA_SINGLE_READ_MARKER, optimize_splash_media_property_reads
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_splash_media_property_reads(source), source)
        self.assertEqual(source.count(SPLASH_MEDIA_SINGLE_READ_MARKER), 1)
        self.assertIn("const imgUrl = item?.imgUrl;", source)
        self.assertIn("const videoUrl = item?.videoUrl;", source)
        damaged = source.replace("const imgUrl = item?.imgUrl;", "const imgUrl = item.imgUrl;", 1)
        with self.assertRaisesRegex(ValueError, "single-read cache drifted"):
            optimize_splash_media_property_reads(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao splash media property tests")
    def test_nonempty_media_properties_are_read_once_and_cleared(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace(
  "const obj = JSON.parse($response.body);",
  "const obj = JSON.parse($response.body); globalThis.__reads = {imgUrl:0, videoUrl:0}; globalThis.__values = {}; const item = obj.data.containers.splash_home_base.base.sections[0].bizData['taobao-splash'].data[0]; for (const key of ['imgUrl','videoUrl']) { __values[key] = item[key]; Object.defineProperty(item,key,{configurable:true,enumerable:true,get(){if(globalThis.__trackReads)globalThis.__reads[key]++;return __values[key];},set(value){__values[key]=value;}}); } const nativeStringify=JSON.stringify.bind(JSON); JSON.stringify=function(value){globalThis.__trackReads=false;return nativeStringify(value);};"
);
let done;
const context = {
  __trackReads: true,
  $request:{url:"https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get"},
  $response:{body:JSON.stringify({data:{containers:{splash_home_base:{base:{sections:[{bizData:{"taobao-splash":{data:[{imgUrl:"ad.png",videoUrl:"ad.mp4"}]}}}]}}}}})},
  $done(value){done=value;},console
};
vm.createContext(context);
vm.runInContext(source,context,{timeout:5000});
const output=JSON.parse(done.body);
const item=output.data.containers.splash_home_base.base.sections[0].bizData["taobao-splash"].data[0];
process.stdout.write(JSON.stringify({reads:context.__reads,imgUrl:item.imgUrl,videoUrl:item.videoUrl}));
""";
        completed = subprocess.run([NODE, "-e", runner, str(SCRIPT)], capture_output=True, text=True, check=True, timeout=10)
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], {"imgUrl": 1, "videoUrl": 1})
        self.assertEqual(result["imgUrl"], "")
        self.assertEqual(result["videoUrl"], "")


if __name__ == "__main__":
    unittest.main()


class TaobaoClearArrayPropertyAccessTests(unittest.TestCase):
    def test_clear_array_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_clear_array_property_access(source), source)
        self.assertEqual(source.count(CLEAR_ARRAY_PROPERTY_MARKER), 1)
        damaged = source.replace("const current = target[key];", "const current = target.payload;", 1)
        self.assertNotEqual(damaged, source)
        with self.assertRaisesRegex(ValueError, "cached property access drifted"):
            optimize_clear_array_property_access(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao property access runtime tests")
    def test_poplayer_clear_array_reads_each_target_property_once(self):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync(process.argv[1], "utf8");
let doneResult, trackReads = true;
const reads = Object.create(null);
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) {
    const parsed = nativeJSON.parse(value);
    const wrap = (name, target) => new Proxy(target, {
      get(object, key, receiver) {
        if (trackReads && (key === "images" || key === "videos")) {
          const index = name + "." + String(key);
          reads[index] = (reads[index] || 0) + 1;
        }
        return Reflect.get(object, key, receiver);
      }
    });
    if (parsed.res) parsed.res = wrap("res", parsed.res);
    if (parsed.mainRes) parsed.mainRes = wrap("mainRes", parsed.mainRes);
    return parsed;
  },
  stringify(value) {
    trackReads = false;
    try { return nativeJSON.stringify(value); }
    finally { trackReads = true; }
  }
};
const context = {
  JSON: trackedJSON,
  $request: { url: payload.url },
  $response: { body: nativeJSON.stringify(payload.body) },
  $done(value) { doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(source, context, { timeout: 5000 });
const output = doneResult && typeof doneResult.body === "string" ? nativeJSON.parse(doneResult.body) : null;
process.stdout.write(nativeJSON.stringify({ output, reads }));
"""
        body = {
            "res": {"images": ["ad.png"], "videos": ["ad.mp4"]},
            "mainRes": {"images": ["main-ad.png"]},
            "enable": True,
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({
                "url": "https://poplayer.template.alibaba.com/mtop",
                "body": body,
            }),
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], {
            "res.images": 1,
            "res.videos": 1,
            "mainRes.images": 1,
        })
        self.assertEqual(result["output"]["res"]["images"], [])
        self.assertEqual(result["output"]["res"]["videos"], [])
        self.assertEqual(result["output"]["mainRes"]["images"], [])
        self.assertFalse(result["output"]["enable"])

    def test_runtime_optimizer_generates_cached_clear_array_helper(self):
        source = SCRIPT.read_text(encoding="utf-8")
        generated = optimize_runtime_source(source)
        self.assertIn(CLEAR_ARRAY_PROPERTY_MARKER, generated)
        self.assertEqual(optimize_runtime_source(generated), generated)


class TaobaoCachedResponseObjectTests(unittest.TestCase):
    def test_video_and_poplayer_reuse_route_objects(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("// loon-change: Taobao cached video response object v1", source)
        self.assertIn("// loon-change: Taobao cached Poplayer response objects v1", source)
        self.assertIn("const videoData = obj?.data;", source)
        self.assertIn("const poplayerRes = obj?.res;", source)
        self.assertIn("const mainRes = obj?.mainRes;", source)
        self.assertIn("const poplayerEnabled = obj?.enable;", source)
        self.assertIn("// loon-change: Taobao Poplayer enable direct update v1", source)
        self.assertIn("obj.enable = false;", source)
        self.assertIn(UNUSED_SETTER_HELPER_MARKER, source)
        self.assertNotIn("function setIfDifferent(", source)
        self.assertNotIn("setIfDifferent(", source)
        self.assertNotIn("clearArray(obj?.res || {},", source)
        self.assertNotIn("clearArray(obj?.mainRes || {},", source)
        self.assertEqual(source.count("JSON.parse("), 1)
        self.assertEqual(source.count("JSON.stringify("), 1)

    def test_poplayer_direct_enable_update_removes_unused_generic_setter(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_unused_setter_helper(source), source)
        self.assertEqual(source.count(UNUSED_SETTER_HELPER_MARKER), 1)
        self.assertNotIn("function setIfDifferent(", source)
        self.assertNotIn("setIfDifferent(", source)
        damaged = source.replace("obj.enable = false;", "obj.enable = true;", 1)
        with self.assertRaisesRegex(ValueError, "direct update postcondition missing"):
            optimize_unused_setter_helper(damaged)

    def test_object_cache_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_taobao import OBJECT_CACHE_MARKER, optimize_route_object_access
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_route_object_access(source), source)
        self.assertEqual(source.count(OBJECT_CACHE_MARKER), 1)
        damaged = source.replace("const videoData = obj?.data;", "const videoData = obj?.payload;", 1)
        with self.assertRaisesRegex(ValueError, "cached response object access drifted"):
            optimize_route_object_access(damaged)


class TaobaoRouteScopedHelperInitializationTests(unittest.TestCase):
    def test_helpers_are_initialized_only_in_their_consuming_route_scopes(self):
        from optimize_taobao import (
            ROUTE_SCOPED_HELPER_MARKER,
            optimize_route_scoped_helpers,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_route_scoped_helpers(source), source)
        self.assertEqual(source.count(ROUTE_SCOPED_HELPER_MARKER), 1)
        parse_pos = source.index("const obj = JSON.parse($response.body);")
        clear_pos = source.index("const clearArray = (isCloudVideo || (isPoplayer && !isSplash))")
        splash_branch_pos = source.index("} else if (isSplash) {")
        normalize_pos = source.index("const normalizeSplashItem = function normalizeSplashItem(item) {")
        splash_home_pos = source.index("const splashHome = obj?.data?.containers?.splash_home_base;")
        self.assertGreater(clear_pos, parse_pos)
        self.assertLess(clear_pos, source.index("if (isCloudVideo) {", parse_pos))
        self.assertLess(normalize_pos, splash_home_pos)
        self.assertGreater(normalize_pos, splash_branch_pos)
        self.assertIn("(isPoplayer && !isSplash)", source)
        self.assertNotIn("  function clearArray(target, key) {", source)
        self.assertNotIn(
            "  // loon-change: Taobao splash item specialized updates v1\n  function normalizeSplashItem(item) {",
            source,
        )
        self.assertEqual(optimize_route_scoped_helpers(source), source)

    def test_route_scoped_helper_optimizer_fails_closed_on_scope_drift(self):
        from optimize_taobao import optimize_route_scoped_helpers
        source = SCRIPT.read_text(encoding="utf-8")
        damaged = source.replace(
            "const clearArray = (isCloudVideo || (isPoplayer && !isSplash))",
            "const clearArray = true",
            1,
        )
        with self.assertRaisesRegex(ValueError, "route-scoped helper marker/structure drift"):
            optimize_route_scoped_helpers(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao route-priority tests")
    def test_overlapping_route_signatures_keep_original_cloudvideo_priority(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const url = "https://guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query/" +
  "guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get/" +
  "poplayer.template.alibaba.com/mtop";
let done;
const body = {
  data: {duration:"12",resources:["video-ad"],caches:["video-cache"]},
  enable:true
};
const context = {
  $request:{url}, $response:{body:JSON.stringify(body)},
  $done(value){done=value;}
};
vm.createContext(context);
vm.runInContext(source, context, {timeout:5000});
if (!done || typeof done.body !== "string") throw new Error("CloudVideo priority did not process response");
const output=JSON.parse(done.body);
if (output.data.duration !== "0" || output.data.resources.length !== 0 || output.data.caches.length !== 0) {
  throw new Error("CloudVideo cleanup changed");
}
if (output.enable !== true) throw new Error("Lower-priority Poplayer branch unexpectedly ran");
process.stdout.write("ok");
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertEqual(completed.stdout, "ok")


class TaobaoSplashHotLoopOptimizationTests(unittest.TestCase):
    def test_specialized_splash_item_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_taobao import SPLASH_ITEM_UPDATE_MARKER, optimize_splash_item_updates
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_splash_item_updates(source), source)
        self.assertEqual(source.count(SPLASH_ITEM_UPDATE_MARKER), 1)
        damaged = source.replace('if (item.waitTime !== "0")', 'if (item.waitTime != "0")', 1)
        with self.assertRaisesRegex(ValueError, "specialized splash item update drifted"):
            optimize_splash_item_updates(damaged)

    def test_splash_loop_calls_one_specialized_updater_per_item(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("// loon-change: Taobao splash item specialized updates v1", source)
        start = source.index("for (let itemIndex = 0; itemIndex < itemCount; itemIndex++)")
        end = source.index("normalizeSplashItem(item);", start) + len("normalizeSplashItem(item);")
        loop = source[start:end]
        self.assertEqual(loop.count("normalizeSplashItem(item);"), 1)
        self.assertNotIn("setIfDifferent(item,", loop)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao splash hot-loop runtime tests")
    def test_specialized_updater_reads_each_target_property_once(self):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const source = fs.readFileSync(process.argv[1], "utf8");
let doneResult, track = true;
const reads = Object.create(null), writes = Object.create(null);
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) {
    const parsed = nativeJSON.parse(value);
    const items = parsed.data.containers.splash_home_base.base.sections[0].bizData["taobao-splash"].data;
    items[0] = new Proxy(items[0], {
      get(target, key, receiver) {
        if (track && typeof key === "string") reads[key] = (reads[key] || 0) + 1;
        return Reflect.get(target, key, receiver);
      },
      set(target, key, value, receiver) {
        if (track && typeof key === "string") writes[key] = (writes[key] || 0) + 1;
        return Reflect.set(target, key, value, receiver);
      }
    });
    return parsed;
  },
  stringify(value) {
    track = false;
    try { return nativeJSON.stringify(value); }
    finally { track = true; }
  }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get" },
  $response: { body: nativeJSON.stringify(payload) },
  $done(value) { doneResult = value; }
};
vm.createContext(context);
vm.runInContext(source, context, { timeout: 5000 });
const output = nativeJSON.parse(doneResult.body);
process.stdout.write(nativeJSON.stringify({ reads, writes, item: output.data.containers.splash_home_base.base.sections[0].bizData["taobao-splash"].data[0] }));
""";
        item = {
            "waitTime": "5", "times": "5", "hotStart": "true", "haveVoice": "true",
            "hideTBLogo": "true", "enable4G": "true", "coldStart": "true",
            "startTime": "1", "endTime": "2", "gmtStart": "old", "gmtEnd": "old",
            "gmtStartMs": "1", "gmtEndMs": "2", "imgUrl": "ad.png", "videoUrl": "ad.mp4",
        }
        body = {"data": {"containers": {"splash_home_base": {"base": {"sections": [
            {"bizData": {"taobao-splash": {"data": [item]}}}
        ]}}}}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(body), capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        expected = set(item)
        self.assertEqual(set(result["reads"]), expected)
        self.assertTrue(all(count == 1 for count in result["reads"].values()))
        self.assertEqual(sum(result["writes"].values()), len(expected))
        self.assertEqual(result["item"]["waitTime"], "0")
        self.assertEqual(result["item"]["imgUrl"], "")
        self.assertEqual(result["item"]["videoUrl"], "")
        self.assertEqual(result["item"]["gmtEndMs"], "3818419199000")




    def test_splash_array_length_cache_is_idempotent_and_fails_closed(self):
        from optimize_taobao import (
            SPLASH_ARRAY_LENGTH_MARKER,
            optimize_splash_array_length_reads,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SPLASH_ARRAY_LENGTH_MARKER, source)
        self.assertEqual(optimize_splash_array_length_reads(source), source)
        self.assertIn("const sectionCount = Array.isArray(sections) ? sections.length : 0;", source)
        self.assertIn("const itemCount = Array.isArray(splashItems) ? splashItems.length : 0;", source)
        damaged = source.replace(
            "const itemCount = Array.isArray(splashItems) ? splashItems.length : 0;",
            "const itemCount = 0;", 1
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_splash_array_length_reads(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao splash array-length tests")
    def test_splash_section_and_item_array_lengths_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const source=fs.readFileSync(process.argv[1],"utf8");
let doneResult,tracking=false;
const counts={sections:0,items:0};
const nativeJSON=JSON;
const trackedJSON={
  parse(value){
    const parsed=nativeJSON.parse(value);
    const base=parsed.data.containers.splash_home_base.base;
    const sections=base.sections;
    const wrap=(array,key)=>new Proxy(array,{get(target,property,receiver){
      if(tracking&&property==="length")counts[key]++;
      return Reflect.get(target,property,receiver);
    }});
    base.sections=wrap(sections,"sections");
    for(const section of sections){
      const items=section.bizData["taobao-splash"].data;
      section.bizData["taobao-splash"].data=wrap(items,"items");
    }
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeJSON.stringify(value);}
};
const context={JSON:trackedJSON,$request:{url:"https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get"},
  $response:{body:nativeJSON.stringify(payload)},$done(value){doneResult=value;}};
vm.createContext(context);
vm.runInContext(source,context,{timeout:5000});
process.stdout.write(nativeJSON.stringify({counts,hasBody:!!doneResult.body}));
""";
        item = {
            "waitTime": "5", "times": "5", "hotStart": "true", "haveVoice": "true",
            "hideTBLogo": "true", "enable4G": "true", "coldStart": "true",
            "startTime": "1", "endTime": "2", "gmtStart": "old", "gmtEnd": "old",
            "gmtStartMs": "1", "gmtEndMs": "2", "imgUrl": "ad.png", "videoUrl": "ad.mp4",
        }
        body = {"data": {"containers": {"splash_home_base": {"base": {"sections": [
            {"bizData": {"taobao-splash": {"data": [item, dict(item)]}}},
            {"bizData": {"taobao-splash": {"data": []}}}
        ]}}}}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(body).encode("utf-8"), capture_output=True, text=False, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8", "replace"))
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {"sections": 1, "items": 2})
        self.assertTrue(result["hasBody"])


class TaobaoNullTargetClearArrayTests(unittest.TestCase):
    def test_null_target_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_taobao import CLEAR_ARRAY_NULL_TARGET_MARKER, optimize_clear_array_null_targets
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_clear_array_null_targets(source), source)
        self.assertEqual(source.count(CLEAR_ARRAY_NULL_TARGET_MARKER), 1)
        self.assertIn("if (target == null) return;", source)
        for token in (
            'clearArray(videoData, "resources");',
            'clearArray(videoData, "caches");',
            'clearArray(poplayerRes, "images");',
            'clearArray(poplayerRes, "videos");',
            'clearArray(mainRes, "images");',
        ):
            self.assertIn(token, source)
        self.assertNotIn(" || {},", source)
        damaged = source.replace("if (target == null) return;", "if (!target) return;", 1)
        with self.assertRaisesRegex(ValueError, "null-target clearArray fast path drifted"):
            optimize_clear_array_null_targets(damaged)

    def test_missing_video_and_poplayer_objects_are_noop_without_serialization(self):
        from pathlib import Path
        runner = r""" 
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
for (const url of [
  "https://guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query",
  "https://poplayer.template.alibaba.com/mtop"
]) {
  let done;
  const context = {
    $request: {url},
    $response: {body: "{}"},
    $done(value) { done = value; },
    console
  };
  vm.createContext(context);
  vm.runInContext(source, context, {timeout: 5000});
  if (!done || Object.prototype.hasOwnProperty.call(done, "body")) {
    throw new Error("missing target object must remain a no-op: " + url);
  }
}
process.stdout.write("ok");
"""
        if not NODE:
            self.skipTest("Node.js is required for Taobao null-target runtime tests")
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertEqual(completed.stdout, "ok")



class TaobaoCloudVideoSinglePropertyReadTests(unittest.TestCase):
    def test_cloud_video_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_taobao import CLOUD_VIDEO_SINGLE_READ_MARKER, optimize_cloud_video_single_property_reads
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_cloud_video_single_property_reads(source), source)
        self.assertEqual(source.count(CLOUD_VIDEO_SINGLE_READ_MARKER), 1)
        damaged = source.replace("const duration = videoData?.duration;", "const duration = videoData.duration;", 1)
        with self.assertRaisesRegex(ValueError, "single property read optimization drifted"):
            optimize_cloud_video_single_property_reads(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao cloud-video property read tests")
    def test_cloud_video_duration_and_response_time_are_read_once(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace(
  "const obj = JSON.parse($response.body);",
  "const obj = JSON.parse($response.body); " +
  "globalThis.__reads = { duration: 0, respTimeInMs: 0 }; " +
  "globalThis.__values = { duration: obj.data.duration, respTimeInMs: obj.data.respTimeInMs }; " +
  "for (const key of ['duration', 'respTimeInMs']) Object.defineProperty(obj.data, key, { configurable: true, " +
  "get() { if (globalThis.__trackReads) globalThis.__reads[key]++; return globalThis.__values[key]; }, " +
  "set(value) { globalThis.__values[key] = value; } }); " +
  "const nativeStringify = JSON.stringify.bind(JSON); JSON.stringify = function(value) { globalThis.__trackReads = false; return nativeStringify(value); };"
);
let done;
const context = {
  __trackReads: true,
  $request: {url: "https://guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query"},
  $response: {body: JSON.stringify({data:{duration:"12",respTimeInMs:"12345",resources:[],caches:[]}})},
  $done(value) { done = value; },
  console
};
vm.createContext(context);
vm.runInContext(source, context, {timeout: 5000});
const output = JSON.parse(done.body);
process.stdout.write(JSON.stringify({reads:context.__reads, duration:output.data.duration, respTimeInMs:output.data.respTimeInMs}));
""";
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], {"duration": 1, "respTimeInMs": 1})
        self.assertEqual(result["duration"], "0")
        self.assertEqual(result["respTimeInMs"], "3818332800000")

    @unittest.skipUnless(NODE, "Node.js is required for Taobao cloud-video property read tests")
    def test_cloud_video_falsy_values_keep_existing_behavior(self):
        result = TaobaoLazySerializationTests().run_script(
            "https://guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query",
            {"data": {"duration": 0, "respTimeInMs": "", "resources": [], "caches": []}},
        )
        self.assertTrue(result["passThrough"])
        self.assertEqual(result["stringifyCount"], 0)


class TaobaoSplashHomeObjectCacheTests(unittest.TestCase):
    def test_splash_home_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_splash_home_object(source), source)
        self.assertEqual(source.count(SPLASH_HOME_OBJECT_MARKER), 1)
        self.assertIn("const splashHome = obj?.data?.containers?.splash_home_base;", source)
        self.assertIn("const sections = splashHome.base?.sections;", source)
        self.assertNotIn("const sections = obj.data.containers.splash_home_base.base?.sections;", source)
        damaged = source.replace("const sections = splashHome.base?.sections;", "const sections = obj.data.containers.splash_home_base.base?.sections;", 1)
        with self.assertRaisesRegex(ValueError, "cached splash home object drifted"):
            optimize_splash_home_object(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Taobao splash object cache tests")
    def test_splash_home_container_is_read_once(self):
        runner = r""" 
const fs = require("fs"), vm = require("vm");
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace(
  "const obj = JSON.parse($response.body);",
  "const obj = JSON.parse($response.body); globalThis.__splashHomeReads = 0; const splashHomeValue = obj.data.containers.splash_home_base; Object.defineProperty(obj.data.containers, 'splash_home_base', { configurable: true, get() { globalThis.__splashHomeReads++; return splashHomeValue; } });"
);
let done;
const context = {
  $request: {url: "https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get"},
  $response: {body: JSON.stringify({data:{containers:{splash_home_base:{base:{sections:[]}}}}})},
  $done(value) { done = value; },
  console
};
vm.createContext(context);
vm.runInContext(source, context, {timeout: 5000});
if (!done || Object.prototype.hasOwnProperty.call(done, "body")) throw new Error("empty splash response must pass through");
process.stdout.write(String(context.__splashHomeReads));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertEqual(completed.stdout, "1")
