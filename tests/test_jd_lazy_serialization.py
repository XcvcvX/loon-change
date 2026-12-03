import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NODE = shutil.which("node")

from optimize_jd import LOCAL, REMOTE, MARKER_PREFIX, optimize_source, rewrite_plugin, ORDER_SERVICE_HELPER_MARKER, PERSONINFO_HELPERS_MARKER, COMPACTION_HELPER_MARKER, optimize_route_scoped_helpers, optimize_route_scoped_compaction_helper, ARRAY_LENGTH_OWNERSHIP_MARKER


@unittest.skipUnless(NODE, "Node.js is required for Jingdong runtime tests")
class JingdongLazySerializationTests(unittest.TestCase):
    def test_route_scoped_helpers_initialize_only_on_their_consuming_routes(self):
        cases = [
            ("start", {"images": [], "showTimesDaily": 0}, 0, 0, 0),
            ("welcomeHome", {"floorList": [], "webViewFloorList": []}, 0, 0, 1),
            ("readCustomSurfaceList", {"result": {"modeMap": {"dark": {}, "normal": {}}}}, 0, 0, 1),
            ("deliverLayer", {"floors": []}, 0, 0, 1),
            ("orderTrackBusiness", {"floors": []}, 0, 0, 1),
            ("getTabHomeInfo", {"result": {}}, 0, 0, 0),
            ("myOrderInfo", {"floors": None}, 0, 0, 1),
            ("myOrderInfo", {"floors": [{"mId": "virtualServiceCenter", "data": {"virtualServiceCenters": [
                {"serviceList": [{"serviceTitle": "普通"}, {"serviceTitle": "精选特惠"}]}
            ]}}]}, 1, 0, 1),
            ("personinfoBusiness", {"floors": [{"mId": "basefloorinfo", "data": {}}], "others": {"floors": []}}, 0, 1, 0),
        ]
        for route, body, expected_order, expected_person, expected_compactor in cases:
            with self.subTest(route=route):
                result = self.run_script(
                    "https://api.m.jd.com/client.action?functionId=" + route,
                    body,
                )
                self.assertEqual(result["helperInitializations"], {
                    "order": expected_order,
                    "personInfo": expected_person,
                    "compactor": expected_compactor,
                })
                self.assertEqual(result["parseCalls"], 1)


    def test_route_scoped_helper_generator_is_idempotent_and_fails_closed(self):
        source = (ROOT / "scripts" / "jingdong" / "jd.js").read_text(encoding="utf-8")
        self.assertEqual(source.count(ORDER_SERVICE_HELPER_MARKER), 1)
        self.assertEqual(source.count(COMPACTION_HELPER_MARKER), 1)
        self.assertEqual(source.count(PERSONINFO_HELPERS_MARKER), 1)
        order_branch = source.index('} else if (mode === "order") {')
        order_marker = source.index(ORDER_SERVICE_HELPER_MARKER)
        length_marker = source.index(ARRAY_LENGTH_OWNERSHIP_MARKER)
        order_call = source.index("compactJdServiceList(serviceList);", order_marker)
        person_branch = source.index('} else if (route === "personinfoBusiness") {')
        person_marker = source.index(PERSONINFO_HELPERS_MARKER)
        person_use = source.index("const personalFloors = obj?.floors;", person_marker)
        self.assertLess(order_branch, order_marker)
        self.assertLess(order_marker, length_marker)
        self.assertLess(length_marker, order_call)
        self.assertLess(person_branch, person_marker)
        self.assertLess(person_marker, person_use)
        self.assertNotRegex(source, r"(?m)^  function compactJdServiceList\(items\)")
        self.assertNotRegex(source, r"(?m)^function (?:cleanFloorData|processFloors)\(")
        self.assertEqual(optimize_route_scoped_helpers(source), source)
        self.assertEqual(optimize_route_scoped_compaction_helper(source), source)
        self.assertEqual(optimize_source(source), source)
        self.assertNotRegex(source, r"(?m)^  function compactJdInPlace\\(")

        damaged_compactor = source.replace(COMPACTION_HELPER_MARKER, "// damaged compactor marker", 1)
        with self.assertRaisesRegex(ValueError, "unmarked partial migration"):
            optimize_route_scoped_compaction_helper(damaged_compactor)

        damaged = source.replace(
            PERSONINFO_HELPERS_MARKER,
            "// damaged personinfo helper location",
            1,
        )
        with self.assertRaisesRegex(ValueError, "markers are incomplete"):
            optimize_route_scoped_helpers(damaged)

    def test_aggregate_plugin_uses_local_jd_response_runtime(self):
        plugin = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        self.assertEqual(plugin.count("script-path=" + LOCAL), 1)
        self.assertNotIn("script-path=" + REMOTE, plugin)

    def run_script(self, url, body, argument=None, track_array_property=False, track_array_length_paths=None):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
let source = fs.readFileSync(process.argv[1], "utf8");
source = source.replace("// loon-change: Jingdong order-only service-list helper v1", "globalThis.__jdOrderHelperInitializations = (globalThis.__jdOrderHelperInitializations || 0) + 1;");
source = source.replace("// loon-change: Jingdong personinfo route-scoped floor helpers v1", "globalThis.__jdPersonInfoHelperInitializations = (globalThis.__jdPersonInfoHelperInitializations || 0) + 1;");
source = source.replace("// loon-change: Jingdong route-scoped compaction helper v1", "globalThis.__jdCompactionHelperInitializations = (globalThis.__jdCompactionHelperInitializations || 0) + 1;");
let doneResult, parseCalls = 0, stringifyCalls = 0, routeIncludes = 0;
let propertyReads = 0, propertyWrites = 0;
let trackArrayLengthReads = true;
const arrayLengthReads = {};
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) {
    parseCalls++;
    const parsed = nativeJSON.parse(value);
    if (payload.trackArrayProperty) {
      let current = parsed.webViewFloorList;
      Object.defineProperty(parsed, "webViewFloorList", {
        configurable: true,
        get() { propertyReads++; return current; },
        set(value) { propertyWrites++; current = value; }
      });
    }
    for (const path of (payload.trackArrayLengthPaths || [])) {
      const parts = path.split(".");
      const property = parts.pop();
      let parent = parsed;
      for (const part of parts) parent = parent == null ? null : parent[part];
      if (parent && Array.isArray(parent[property])) {
        const current = parent[property];
        parent[property] = new Proxy(current, {
          get(target, key, receiver) {
            if (trackArrayLengthReads && key === "length") {
              arrayLengthReads[path] = (arrayLengthReads[path] || 0) + 1;
            }
            return Reflect.get(target, key, receiver);
          }
        });
      }
    }
    return parsed;
  },
  stringify(value) { trackArrayLengthReads = false; stringifyCalls++; return nativeJSON.stringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: Object.assign(new String(payload.url), { includes(search) { routeIncludes++; return String.prototype.includes.call(this, search); } }) },
  $response: { body: nativeJSON.stringify(payload.body) },
  $argument: payload.argument,
  $done(value) { doneResult = value; }
};
vm.runInNewContext(source, context, { timeout: 5000 });
const output = doneResult && typeof doneResult.body === "string"
  ? nativeJSON.parse(doneResult.body) : null;
process.stdout.write(nativeJSON.stringify({
  done: doneResult || null, body: output, parseCalls, stringifyCalls, routeIncludes,
  propertyReads, propertyWrites, arrayLengthReads,
  helperInitializations: {
    order: context.__jdOrderHelperInitializations || 0,
    personInfo: context.__jdPersonInfoHelperInitializations || 0,
    compactor: context.__jdCompactionHelperInitializations || 0
  }
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/jingdong/jd.js")],
            input=json.dumps({"url": url, "body": body, "argument": argument, "trackArrayProperty": track_array_property, "trackArrayLengthPaths": track_array_length_paths or []}),
            capture_output=True, text=True, check=True, timeout=10,
        )
        return json.loads(completed.stdout)

    def test_clear_array_helper_reads_dynamic_property_once(self):
        result = self.run_script(
            "https://api.m.jd.com/client.action?functionId=welcomeHome",
            {"webViewFloorList": [1, 2]},
            track_array_property=True,
        )
        self.assertEqual(result["propertyReads"], 2)  # helper once + JSON.stringify once
        self.assertEqual(result["propertyWrites"], 1)
        self.assertEqual(result["body"]["webViewFloorList"], [])

    def test_route_classification_scans_url_once_and_dispatch_reuses_cached_route(self):
        cases = [
            "start", "welcomeHome", "readCustomSurfaceList", "deliverLayer",
            "orderTrackBusiness", "getTabHomeInfo", "myOrderInfo", "personinfoBusiness",
        ]
        for index, route in enumerate(cases):
            with self.subTest(route=route):
                result = self.run_script("https://api.m.jd.com/client.action?functionId=" + route, {})
                self.assertEqual(result["routeIncludes"], index + 1)
                self.assertEqual(result["parseCalls"], 1)
                self.assertEqual(result["stringifyCalls"], 0)

    def test_already_clean_responses_skip_serialization_for_every_route(self):
        cases = [
            ("functionId=start", {"images": [], "showTimesDaily": 0, "keep": 1}),
            ("functionId=welcomeHome", {"floorList": [{"type": "topTab"}], "webViewFloorList": [], "keep": 1}),
            ("functionId=readCustomSurfaceList", {"result": {"modeMap": {
                "dark": {"navigationAll": [{"functionId": "index"}]},
                "normal": {"navigationAll": [{"functionId": "home"}]}
            }}}),
            ("functionId=readCustomSurfaceList", {"result": {"modeMap": {"dark": {}, "normal": {}}}}),
            ("functionId=deliverLayer", {"floors": [{"mId": "normal"}]}),
            ("functionId=getTabHomeInfo", {"result": {"keep": 1}}),
            ("functionId=myOrderInfo", {"floors": [{"mId": "normal"}]}),
            ("functionId=personinfoBusiness", {"floors": [{"mId": "normal"}], "others": {"floors": [{"mId": "normal"}]}}),
        ]
        for marker, body in cases:
            with self.subTest(route=marker):
                result = self.run_script("https://api.m.jd.com/client.action?" + marker, body)
                self.assertEqual(result["done"], {})
                self.assertIsNone(result["body"])
                self.assertEqual(result["parseCalls"], 1)
                self.assertEqual(result["stringifyCalls"], 0)

    def test_all_existing_cleanup_branches_still_mutate_and_serialize_once(self):
        cases = [
            ("functionId=start", {"images": ["splash"], "showTimesDaily": 3}, lambda b: b["images"] == [] and b["showTimesDaily"] == 0),
            ("functionId=welcomeHome", {"floorList": [{"type": "ad"}, {"type": "topTab"}], "webViewFloorList": [1], "promotionTabs": [1]}, lambda b: [x["type"] for x in b["floorList"]] == ["topTab"] and b["webViewFloorList"] == [] and "promotionTabs" not in b),
            ("functionId=readCustomSurfaceList", {"result": {"modeMap": {"dark": {"navigationAll": [{"functionId": "ad"}, {"functionId": "index"}]}}}}, lambda b: [x["functionId"] for x in b["result"]["modeMap"]["dark"]["navigationAll"]] == ["index"]),
            ("functionId=deliverLayer", {"bannerInfo": {"ad": 1}, "floors": [{"mId": "banner"}, {"mId": "normal"}]}, lambda b: "bannerInfo" not in b and [x["mId"] for x in b["floors"]] == ["normal"]),
            ("functionId=getTabHomeInfo", {"result": {"iconInfo": {}, "roofTop": {}, "keep": 1}}, lambda b: "iconInfo" not in b["result"] and "roofTop" not in b["result"]),
            ("functionId=myOrderInfo", {"floors": [{"mId": "bannerFloor"}, {"mId": "virtualServiceCenter", "data": {"virtualServiceCenters": [{"serviceList": [{"serviceTitle": "精选特惠"}, {"serviceTitle": "普通"}]}]}}, {"mId": "customerServiceFloor", "data": {"moreText": "更多", "moreIcon": "x"}}]}, lambda b: len(b["floors"]) == 2 and len(b["floors"][0]["data"]["virtualServiceCenters"][0]["serviceList"]) == 1 and b["floors"][1]["data"]["moreText"] == " "),
            ("functionId=personinfoBusiness", {"floors": [{"mId": "bigSaleFloor"}, {"mId": "basefloorinfo", "data": {"commonPopup": {}, "commonTips": [1]}}], "others": {"floors": [{"mId": "userinfo", "data": {"newPlusBlackCard": {}}}]}}, lambda b: len(b["floors"]) == 1 and "commonPopup" not in b["floors"][0]["data"] and b["floors"][0]["data"]["commonTips"] == [] and "newPlusBlackCard" not in b["others"]["floors"][0]["data"]),
        ]
        for marker, body, verify in cases:
            with self.subTest(route=marker):
                result = self.run_script("https://api.m.jd.com/client.action?" + marker, body)
                self.assertEqual(result["parseCalls"], 1)
                self.assertEqual(result["stringifyCalls"], 1)
                self.assertIsNotNone(result["body"])
                self.assertTrue(verify(result["body"]))


    def test_array_helpers_own_the_single_length_read_for_each_target_array(self):
        cases = [
            (
                "functionId=welcomeHome",
                {"floorList": [{"type": "notAllowed"}, {"type": "topTab"}]},
                ["floorList"],
            ),
            (
                "functionId=readCustomSurfaceList",
                {"result": {"modeMap": {
                    "dark": {"navigationAll": [{"functionId": "ad"}, {"functionId": "index"}]},
                    "normal": {"navigationAll": [{"functionId": "ad"}, {"functionId": "cart"}]},
                }}},
                ["result.modeMap.dark.navigationAll", "result.modeMap.normal.navigationAll"],
            ),
            (
                "functionId=deliverLayer",
                {"floors": [{"mId": "banner"}, {"mId": "normal"}]},
                ["floors"],
            ),
            (
                "functionId=myOrderInfo",
                {"floors": [
                    {"mId": "bannerFloor"},
                    {"mId": "virtualServiceCenter", "data": {"virtualServiceCenters": [
                        {"serviceList": [{"serviceTitle": "精选特惠"}, {"serviceTitle": "普通"}]}
                    ]}},
                ]},
                ["floors", "floors.1.data.virtualServiceCenters.0.serviceList"],
            ),
            (
                "functionId=personinfoBusiness",
                {
                    "floors": [{"mId": "bigSaleFloor"}, {"mId": "basefloorinfo", "data": {}}],
                    "others": {"floors": [{"mId": "newsFloor"}, {"mId": "userinfo", "data": {}}]},
                },
                ["floors", "others.floors"],
            ),
        ]
        for marker, body, paths in cases:
            with self.subTest(route=marker, paths=paths):
                result = self.run_script(
                    "https://api.m.jd.com/client.action?" + marker,
                    body,
                    track_array_length_paths=paths,
                )
                self.assertEqual(result["parseCalls"], 1)
                self.assertEqual(result["stringifyCalls"], 1)
                self.assertEqual(result["arrayLengthReads"], {path: 1 for path in paths})

    def test_optional_welcome_exclusions_remain_gated(self):
        body = {"floorList": [{"type": "topTab"}, {"type": "float"}]}
        result = self.run_script("https://api.m.jd.com/client.action?functionId=welcomeHome", body, {"jkds_enable": True})
        self.assertEqual(result["stringifyCalls"], 1)
        self.assertEqual([x["type"] for x in result["body"]["floorList"]], ["topTab"])


    @unittest.skipUnless(NODE, "Node.js is required for Jingdong lazy floor.data tests")
    def test_clean_floor_data_reads_only_matching_floor_payloads(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),native=JSON;
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const source=fs.readFileSync(process.argv[1],"utf8");
let tracking=true,done;
const reads={};
const trackedJSON={
 parse(raw){
   const parsed=native.parse(raw);
   const groups=[parsed.floors,parsed.others&&parsed.others.floors];
   for(const floors of groups){
     if(!Array.isArray(floors)) continue;
     for(const floor of floors){
       let current=floor.data;
       Object.defineProperty(floor,"data",{enumerable:true,configurable:true,
         get(){if(tracking) reads[floor.mId]=(reads[floor.mId]||0)+1;return current;},
         set(value){current=value;}
       });
     }
   }
   return parsed;
 },
 stringify(value){tracking=false;return native.stringify(value);}
};
vm.runInNewContext(source,{
 JSON:trackedJSON,
 $request:{url:"https://api.m.jd.com/client.action?functionId=personinfoBusiness"},
 $response:{body:native.stringify(payload)},
 $done(value){done=value;}
},{timeout:5000});
process.stdout.write(native.stringify({reads,done:done||null}));
""";
        body = {
            "floors": [{"mId": "normal", "data": {"keep": i}} for i in range(32)] + [
                {"mId": "basefloorinfo", "data": {"commonPopup": {"ad": 1}}},
                {"mId": "orderIdFloor", "data": {"commentRemindInfo": {"infos": [1]}}},
            ],
            "others": {"floors": [
                {"mId": "normal", "data": {"keep": 1}},
                {"mId": "userinfo", "data": {"newPlusBlackCard": {"ad": 1}}},
            ]},
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/jingdong/jd.js")],
            input=json.dumps(body), capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], {
            "basefloorinfo": 1,
            "orderIdFloor": 1,
            "userinfo": 1,
        })



class JingdongStartSplashPropertyCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_jd import START_SPLASH_PROPERTY_CACHE_MARKER, optimize_start_splash_property_reads
        source = (ROOT / "scripts/jingdong/jd.js").read_text(encoding="utf-8")
        self.assertEqual(source.count(START_SPLASH_PROPERTY_CACHE_MARKER), 1)
        self.assertEqual(optimize_start_splash_property_reads(source), source)
        damaged = source.replace("const splashImages = obj?.images;", "const splashImages = obj?.other;", 1)
        with self.assertRaisesRegex(ValueError, "property-cache marker/structure drift"):
            optimize_start_splash_property_reads(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Jingdong start splash property-cache tests")
    def test_start_splash_reads_images_and_daily_count_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm");
const source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let done,tracking=true;
const reads={images:0,showTimesDaily:0};
const native=JSON;
const trackedJSON={
 parse(raw){
   const obj=native.parse(raw);
   for(const key of Object.keys(reads)){
     let current=obj[key];
     Object.defineProperty(obj,key,{enumerable:true,configurable:true,
       get(){if(tracking)reads[key]++;return current;},
       set(value){current=value;}
     });
   }
   return obj;
 },
 stringify(value){tracking=false;return native.stringify(value);}
};
vm.runInNewContext(source,{
 JSON:trackedJSON,
 $request:{url:"https://api.m.jd.com/client.action?functionId=start"},
 $response:{body:native.stringify(payload)},
 $done(value){done=value;}
},{timeout:5000});
const output=done&&done.body?native.parse(done.body):payload;
process.stdout.write(native.stringify({reads,done:done||null,output}));
""";
        body = {"images": ["splash.png"], "showTimesDaily": 3, "keep": 1}
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/jingdong/jd.js")],
            input=json.dumps(body), capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], {"images": 1, "showTimesDaily": 1})
        self.assertEqual(result["output"], {"images": [], "showTimesDaily": 0, "keep": 1})


    def test_lazy_floor_data_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_jd import FLOOR_DATA_LAZY_READ_MARKER, optimize_lazy_floor_data_access
        source = (ROOT / "scripts/jingdong/jd.js").read_text(encoding="utf-8")
        self.assertEqual(source.count(FLOOR_DATA_LAZY_READ_MARKER), 1)
        self.assertEqual(optimize_lazy_floor_data_access(source), source)
        clean_start = source.index("const cleanFloorData = function cleanFloorData(floor, id)")
        process_start = source.index("const processFloors = function processFloors(floors)", clean_start)
        clean_helper = source[clean_start:process_start]
        self.assertEqual(clean_helper.count("const data = floor.data;"), 2)
        damaged_helper = clean_helper.replace("const data = floor.data;", "const data = floor.other;", 1)
        damaged = source[:clean_start] + damaged_helper + source[process_start:]
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_lazy_floor_data_access(damaged)


class JingdongOptimizerTests(unittest.TestCase):
    def test_upstream_source_is_rebuilt_as_in_place_lazy_runtime(self):
        upstream = (ROOT / "fixtures/jd-upstream.js").read_text(encoding="utf-8")
        optimized = optimize_source(upstream, "0123456789abcdef0123456789abcdef01234567")
        self.assertIn(MARKER_PREFIX + "0123456789abcdef0123456789abcdef01234567", optimized)
        self.assertIn("function compactJdInPlace(items, mode, welcomeExtraEnabled)", optimized)
        self.assertIn("function compactJdServiceList(items)", optimized)
        self.assertIn("function processFloors(floors)", optimized)
        self.assertIn(ORDER_SERVICE_HELPER_MARKER, optimized)
        self.assertIn(PERSONINFO_HELPERS_MARKER, optimized)
        self.assertIn("const compactJdServiceList = function compactJdServiceList(items)", optimized)
        self.assertIn("const cleanFloorData = function cleanFloorData(floor, id)", optimized)
        order_branch = optimized.index('} else if (mode === "order") {')
        self.assertLess(order_branch, optimized.index(ORDER_SERVICE_HELPER_MARKER))
        person_branch = optimized.index('} else if (route === "personinfoBusiness") {')
        self.assertLess(person_branch, optimized.index(PERSONINFO_HELPERS_MARKER))
        self.assertNotRegex(optimized, r"(?m)^  function compactJdServiceList\(items\)")
        self.assertNotRegex(optimized, r"(?m)^function (?:cleanFloorData|processFloors)\(")
        self.assertIn("// loon-change: Jingdong array helper owns length checks v1", optimized)
        self.assertIn("if (length === 0) return floors;", optimized)
        self.assertIn("const personalFloors = obj?.floors;", optimized)
        self.assertIn("const othersFloors = others?.floors;", optimized)
        self.assertNotIn("serviceList.length > 0", optimized)
        self.assertNotIn("if (obj?.floorList?.length > 0)", optimized)
        self.assertNotIn("if (Array.isArray(obj.floors) && obj.floors.length > 0)", optimized)
        self.assertIn("function cleanFloorData(floor, id)", optimized)
        self.assertIn("cleanFloorData(floor, id);", optimized)
        clean_helper = optimized.split("function cleanFloorData(floor, id)", 1)[1].split("function processFloors(floors)", 1)[0]
        self.assertNotIn("floor.mId", clean_helper)
        self.assertIn("const darkNavigation = modeMap && modeMap.dark && modeMap.dark.navigationAll;", optimized)
        self.assertIn('compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);', optimized)
        self.assertIn('compactJdInPlace(darkNavigation, "custom");', optimized)
        self.assertIn('compactJdInPlace(normalNavigation, "custom");', optimized)
        self.assertIn('compactJdInPlace(obj.floors, "delivery");', optimized)
        self.assertIn('compactJdInPlace(obj.floors, "order");', optimized)
        self.assertIn("compactJdServiceList(serviceList);", optimized)
        self.assertNotIn("compactInPlace(", optimized)
        self.assertIn("const shouldProcess =", optimized)
        self.assertIn('$done(modified ? { body: JSON.stringify(obj) } : {});', optimized)
        self.assertNotIn("obj?.webViewFloorList?.length", optimized)
        self.assertNotIn(".filter(", optimized)
        self.assertNotIn(".map(", optimized)
        self.assertNotIn(".forEach(", optimized)
        self.assertNotIn("newFloors = []", optimized)
        self.assertNotIn("newItems = []", optimized)
        self.assertNotIn("newCards = []", optimized)
        self.assertEqual(optimize_source(optimized), optimized)

    def test_upstream_inventory_drift_fails_closed(self):
        upstream = (ROOT / "fixtures/jd-upstream.js").read_text(encoding="utf-8")
        broken = upstream.replace(
            'obj.floorList = obj.floorList.filter((i) => WELCOME_HOME_TYPE_INCLUDE.includes(i?.type));',
            'obj.floorList = obj.floorList;',
            1,
        )
        with self.assertRaisesRegex(ValueError, "four reviewed filters"):
            optimize_source(broken)

    def test_generated_runtime_passes_node_syntax_check(self):
        if not NODE:
            self.skipTest("Node.js is required for Jingdong optimizer syntax validation")
        upstream = (ROOT / "fixtures/jd-upstream.js").read_text(encoding="utf-8")
        optimized = optimize_source(upstream, "fixture")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jd.js"
            path.write_text(optimized, encoding="utf-8")
            completed = subprocess.run(
                [NODE, "--check", str(path)],
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_plugin_rewrite_routes_only_the_jd_handler_to_local_runtime(self):
        fixture = (
            "[Script]\n"
            "http-response ^https://api.m.jd.com/client.action?functionId=start "
            "script-path=" + REMOTE + ",tag=JD,requires-body=true\n"
            "[MITM]\nhostname = api.m.jd.com\n"
        )
        rewritten = rewrite_plugin(fixture)
        self.assertEqual(rewritten.count(LOCAL), 1)
        self.assertNotIn(REMOTE, rewritten)
        self.assertIn("[MITM]", rewritten)
        self.assertEqual(rewrite_plugin(rewritten), rewritten)

    def test_plugin_rewrite_keeps_reviewed_core_and_optional_welcome_pair(self):
        from apply_local_overrides import JD_CANONICAL_TRIGGER, JD_OPTIONAL_WELCOME_TRIGGER
        fixture = "[Script]\n" + JD_CANONICAL_TRIGGER + "\n" + JD_OPTIONAL_WELCOME_TRIGGER + "\n[MITM]\nhostname = api.m.jd.com\n"
        self.assertEqual(rewrite_plugin(fixture), fixture)

    def test_plugin_rewrite_keeps_reviewed_full_local_trigger(self):
        from apply_local_overrides import JD_LOCAL_COMBINED_TRIGGER
        fixture = "[Script]\n" + JD_LOCAL_COMBINED_TRIGGER + "\n[MITM]\nhostname = api.m.jd.com\n"
        self.assertEqual(rewrite_plugin(fixture), fixture)

    def test_plugin_rewrite_fails_closed_when_remote_jd_trigger_is_missing(self):
        fixture = "[Script]\nhttp-response ^https://example.com script-path=https://example.com/x.js\n"
        with self.assertRaisesRegex(ValueError, "trigger not found"):
            rewrite_plugin(fixture)




class JingdongOrderCommentRemindReferenceCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_jd import ORDER_COMMENT_INFO_CACHE_MARKER, optimize_order_comment_info_reference
        source = (ROOT / "scripts/jingdong/jd.js").read_text(encoding="utf-8")
        self.assertEqual(source.count(ORDER_COMMENT_INFO_CACHE_MARKER), 1)
        self.assertEqual(optimize_order_comment_info_reference(source), source)
        damaged = source.replace("const commentRemindInfo = data && data.commentRemindInfo;", "const commentRemindInfo = data && data.other;", 1)
        with self.assertRaisesRegex(ValueError, "reference-cache marker/structure drift"):
            optimize_order_comment_info_reference(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Jingdong nested property-cache tests")
    def test_order_comment_remind_parent_reference_is_read_once(self):
        runner = r'''
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8")),native=JSON;
let done,tracking=true,reads=0,current;
const trackedJSON={
  parse(raw){
    const obj=native.parse(raw),data=obj.floors[0].data;
    current=data.commentRemindInfo;
    Object.defineProperty(data,"commentRemindInfo",{enumerable:true,configurable:true,
      get(){if(tracking)reads++;return current;},set(value){current=value;}});
    return obj;
  },
  stringify(value){tracking=false;return native.stringify(value);}
};
vm.runInNewContext(source,{
  JSON:trackedJSON,
  $request:{url:"https://api.m.jd.com/client.action?functionId=personinfoBusiness"},
  $response:{body:native.stringify(payload)},
  $done(value){done=value;}
},{timeout:5000});
const output=done&&done.body?native.parse(done.body):payload;
process.stdout.write(native.stringify({reads,output}));
'''
        body = {"floors": [{"mId": "orderIdFloor", "data": {"commentRemindInfo": {"infos": ["ad"], "keep": 1}}}]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/jingdong/jd.js")],
            input=json.dumps(body), capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], 1)
        self.assertEqual(result["output"]["floors"][0]["data"]["commentRemindInfo"], {"infos": [], "keep": 1})

if __name__ == "__main__":
    unittest.main()
