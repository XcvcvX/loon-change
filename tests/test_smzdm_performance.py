import json
import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_smzdm import (
    ACTIVE_TRIGGERS,
    EXPECTED_TRIGGERS,
    LOCAL,
    MARKER,
    SMZDM_MODE_MARKER,
    ROUTE_DISPATCH_MARKER,
    add_cached_route_dispatch,
    REMOTE,
    optimize_source,
    rewrite_plugin,
)

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts" / "smzdm" / "smzdm.js"
NODE = shutil.which("node")


class SMZDMOptimizerTests(unittest.TestCase):
    def test_checked_in_script_is_idempotent_and_has_no_allocating_array_filters(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertEqual(optimize_source(source), source)
        self.assertNotIn(".filter(", source)
        self.assertNotIn(".map(", source)
        self.assertIn(SMZDM_MODE_MARKER, source)
        self.assertIn("function compactSmzdmByMode(items, mode)", source)
        self.assertNotIn("function compactInPlace(items, keep)", source)
        self.assertNotIn("compactInPlace(", source)
        self.assertNotIn("fixPos(", source)
        self.assertIn("function deleteIfPresent(target, key)", source)
        self.assertIn("const length = data.length;", source)
        self.assertIn("if (write !== length) {", source)
        self.assertNotIn("compactInPlace(data, item => Boolean(recursivelyFilterByCellType(item)))", source)
        self.assertIn("if (!$response.body) {", source)
        self.assertIn("// loon-change: SMZDM pre-parse supported-route gate v1", source)
        self.assertLess(source.index("// loon-change: SMZDM pre-parse supported-route gate v1"), source.index("let obj = JSON.parse(body);"))
        self.assertIn(ROUTE_DISPATCH_MARKER, source)
        self.assertIn("const route =", source)
        self.assertIn('if (route === "" && !isHomepageApi)', source)
        self.assertIn("if (modified) {", source)

    def test_recursive_homepage_filter_elides_noop_property_writes_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        marker = "// loon-change: SMZDM homepage recursive no-op property-write elision v1"
        self.assertEqual(source.count(marker), 1)
        self.assertIn("if (filteredChild !== child || !Object.prototype.hasOwnProperty.call(data, key)) data[key] = filteredChild;", source)
        self.assertIn("if (filteredHomepageData !== homepageData || !hasHomepageData)", source)
        self.assertNotIn("data[key] = recursivelyFilterByCellType(data[key]);", source)
        damaged = source.replace(
            "if (filteredChild !== child || !Object.prototype.hasOwnProperty.call(data, key)) data[key] = filteredChild;",
            "data[key] = filteredChild;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "recursive no-op property-write"):
            optimize_source(damaged)

    def test_single_pass_route_dispatch_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(ROUTE_DISPATCH_MARKER, source)
        self.assertEqual(add_cached_route_dispatch(source), source)
        damaged = source.replace(
            'const isHomepageApi = url.includes("/home") && url.includes("homepage-api");',
            "const isHomepageApi = false;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            add_cached_route_dispatch(damaged)

    def test_specialized_modes_remove_per_item_callbacks_and_fuse_position_reindexing(self):
        source = SOURCE.read_text(encoding="utf-8")
        start = source.index(SMZDM_MODE_MARKER)
        end = source.index("function deleteIfPresent", start)
        helper = source[start:end]
        self.assertEqual(helper.count('mode === "'), 7)
        self.assertEqual(helper.count("for (let read = 0; read < length; read++)"), 7)
        self.assertNotIn("=>", helper)
        self.assertNotIn(".includes(", helper)
        self.assertNotIn("keep(", helper)
        self.assertNotIn("fixPos(", source)
        for call in (
            'compactSmzdmByMode(obj.data.component, "component");',
            'compactSmzdmByMode(obj.data.functions, "functions");',
            'compactSmzdmByMode(obj.data, "appHome");',
            'compactSmzdmByMode(obj.data.rows, "rankingRows");',
            'compactSmzdmByMode(obj.data.search_hot.home, "hotTags");',
            'compactSmzdmByMode(obj.data.services, "services");',
            'compactSmzdmByMode(obj.data.rows, "adRows");',
        ):
            self.assertIn(call, source)
        self.assertNotIn('["ad_campaign_id_", "ad_campaign_name", "abs_position"]?.includes', source)

    def test_shadowed_footer_trigger_is_removed_and_remaining_triggers_are_migrated(self):
        rewrite_line = 'response if ${url} ~= /ajax_get_footer_list/ then response.json.delete(["data.tuiguang_ad", "data.activity_banner"])'
        script_lines = [
            "http-response ^https://smzdm%d.example/api script-path=%s,tag=SMZDM-%d,requires-body=true"
            % (index, REMOTE, index)
            for index in range(EXPECTED_TRIGGERS - 1)
        ]
        script_lines.append(
            "http-response ^https://post.m.smzdm.com/ajax_app/ajax_get_footer_list script-path=%s,tag=SMZDM-9,requires-body=true" % REMOTE
        )
        fixture = "[Rewrite]\n" + rewrite_line + "\n[Script]\n" + "\n".join(script_lines) + "\n[MITM]\nhostname = smzdm.example\n"
        migrated = rewrite_plugin(fixture)
        self.assertEqual(migrated.count(LOCAL), ACTIVE_TRIGGERS)
        self.assertNotIn(REMOTE, migrated)
        self.assertIn('response.json.delete(["data.tuiguang_ad", "data.activity_banner"])', migrated)
        script_section = migrated.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertNotIn("ajax_get_footer_list", script_section)
        self.assertEqual(rewrite_plugin(migrated), migrated)
    def test_partial_and_mixed_script_url_inventories_fail_closed(self):
        partial = "[Script]\n" + "\n".join(
            "http-response ^https://smzdm.example/%d script-path=%s" % (index, REMOTE)
            for index in range(EXPECTED_TRIGGERS - 1)
        )
        with self.assertRaisesRegex(ValueError, "expected 9"):
            rewrite_plugin(partial)
        mixed = partial + "\nhttp-response ^https://smzdm.example/local script-path=" + LOCAL
        with self.assertRaisesRegex(ValueError, "mixed local and remote"):
            rewrite_plugin(mixed)


@unittest.skipUnless(NODE, "Node.js is required for SMZDM response runtime tests")
class SMZDMRuntimeTests(unittest.TestCase):
    def run_script(self, url, body, track_property_writes=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
let urlIncludesCalls = 0;
const trackedUrl = {
  includes(value) { urlIncludesCalls++; return payload.url.includes(value); },
  toString() { return payload.url; }
};
const nativeParse = JSON.parse.bind(JSON);
const nativeStringify = JSON.stringify.bind(JSON);
let doneResult;
let doneCount = 0;
const context = {
  $request: { url: trackedUrl },
  $response: { body: payload.body === null ? "" : nativeStringify(payload.body) },
  $done(value) { doneResult = value; doneCount++; },
  parseCount: 0,
  stringifyCount: 0,
  propertySetStats: { count: 0 },
  trackPropertyWrites: Boolean(payload.trackPropertyWrites),
  nativeParse,
  nativeStringify,
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(`
  function instrumentPropertyWrites(value, seen) {
    if (!value || typeof value !== "object" || seen.has(value)) return value;
    seen.add(value);
    for (const key of Object.keys(value)) value[key] = instrumentPropertyWrites(value[key], seen);
    return new Proxy(value, {
      set(target, key, next, receiver) {
        propertySetStats.count++;
        return Reflect.set(target, key, next, receiver);
      }
    });
  }
  JSON.parse = function(value) {
    parseCount++;
    const parsed = nativeParse(value);
    return trackPropertyWrites
      ? instrumentPropertyWrites(parsed, new WeakSet())
      : parsed;
  };
  JSON.stringify = function(value) { stringifyCount++; return nativeStringify(value); };
  Array.prototype.filter = function() { throw new Error("allocating Array.filter remains"); };
  Array.prototype.map = function() { throw new Error("allocating Array.map remains"); };
`, context);
vm.runInContext(source, context, { timeout: 5000 });
if (doneCount !== 1) throw new Error("script must call $done exactly once; got " + doneCount);
const output = doneResult && typeof doneResult.body === "string" ? nativeParse(doneResult.body) : null;
process.stdout.write(nativeStringify({
  done: doneResult,
  output,
  parseCount: context.parseCount,
  stringifyCount: context.stringifyCount,
  propertySetCount: context.propertySetStats.count,
  doneCount,
  urlIncludesCalls
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body, "trackPropertyWrites": track_property_writes}, ensure_ascii=False),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return json.loads(completed.stdout)

    def test_empty_body_exits_before_json_parse(self):
        result = self.run_script("https://homepage-api.smzdm.com/v1/home", None)
        self.assertEqual(result["done"], {})
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["doneCount"], 1)

    def test_unsupported_route_skips_json_parse_and_supported_route_parses_once(self):
        unsupported = self.run_script("https://api.smzdm.com/v1/unrelated", {"data": {}})
        self.assertEqual(unsupported["done"], {})
        self.assertEqual(unsupported["parseCount"], 0)
        self.assertEqual(unsupported["stringifyCount"], 0)
        self.assertEqual(unsupported["doneCount"], 1)

        supported = self.run_script("https://api.smzdm.com/v1/vip", {"data": {}})
        self.assertEqual(supported["done"], {})
        self.assertEqual(supported["parseCount"], 1)
        self.assertEqual(supported["stringifyCount"], 0)
        self.assertEqual(supported["doneCount"], 1)

    def test_preparse_route_gate_covers_every_top_level_handler(self):
        source = SOURCE.read_text(encoding="utf-8")
        marker_index = source.index("// loon-change: SMZDM pre-parse supported-route gate v1")
        parse_index = source.index("let obj = JSON.parse(body);", marker_index)
        gate = source[marker_index:parse_index]
        for token in (
            'url.includes("/vip") ? "vip" :',
            'url.includes("/util/update") ? "utilUpdate" :',
            'url.includes("/util/loading") ? "utilLoading" :',
            'url.includes("/home/list") ? "homeList" :',
            'isHomepageApi ? "homepageApi" :',
            'url.includes("/publish/get_bubble") ? "publishBubble" :',
            'url.includes("/app/home") ? "appHome" :',
            'url.includes("/detail_modul/user_related_modul") ? "detailRelated" :',
            '(url.includes("/ranking_list/articles") || url.includes("/sou/list_v")) ? "ranking" :',
            'url.includes("/sou/filter/tags/hot_tags") ? "hotTags" :',
            'if (route === "" && !isHomepageApi)',
        ):
            self.assertIn(token, gate)
        self.assertNotIn("isSupportedRoute", gate)

    def test_cached_route_dispatch_avoids_rechecking_routes_after_json_parse(self):
        cases = [
            ("https://api.smzdm.com/v1/util/loading", {"data": {"operation_float": {"id": 1}}}, 4, {}),
            ("https://homepage-api.smzdm.com/v1/home", {"data": {"component": [{"zz_type": "circular_banner", "pos": 8}]}}, 6, {"data": {"component": [{"zz_type": "circular_banner", "pos": 1}]}}),
            ("https://haojia-api.smzdm.com/vip/creator_user_center", {"data": {"big_banner": {"id": 1}, "profile": "ok"}}, 3, {"data": {}}),
        ]
        for url, body, expected_includes, expected_output in cases:
            with self.subTest(url=url):
                result = self.run_script(url, body)
                self.assertEqual(result["parseCount"], 1)
                self.assertEqual(result["urlIncludesCalls"], expected_includes)
                self.assertEqual(result["doneCount"], 1)
                self.assertEqual(result["stringifyCount"], 1)
                self.assertEqual(result["output"], expected_output)

    def test_homepage_api_and_home_list_overlap_preserves_both_cleanup_paths(self):
        body = {"data": {
            "banner_v2": [{"id": "banner"}],
            "nested": [{"cell_type": "23008", "id": "ad"}],
        }}
        result = self.run_script(
            "https://homepage-api.smzdm.com/home/list?source=homepage-api",
            body,
        )
        self.assertEqual(result["urlIncludesCalls"], 6)
        self.assertEqual(result["output"], {"data": {"nested": []}})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_homepage_compacts_nested_and_target_arrays_in_place(self):
        body = {
            "data": {
                "component": [
                    {"zz_type": "circular_banner", "pos": 8},
                    {"zz_type": "ad", "pos": 9},
                    {"zz_type": "list", "pos": 10},
                ],
                "functions": [{"type": "message", "pos": 8}, {"type": "ad", "pos": 9}],
                "services": [
                    {"type": "articel_manage", "pos": 8},
                    {"type": "advertisement", "pos": 9},
                    {"type": "199794", "pos": 10},
                ],
                "rows": [
                    {"id": "keep"},
                    {"id": "banner", "ad_banner_id": "ad-1"},
                    {"id": "campaign-name", "ad": "ad_campaign_name"},
                    {"id": "campaign-id", "ad": "ad_campaign_id_"},
                    {"id": "absolute-position", "ad": "abs_position"},
                ],
                "direct_ad": {"cell_type": "23024", "id": "drop-object"},
                "nested": [
                    {"cell_type": "23008", "id": "drop-a"},
                    {"cell_type": "normal", "children": [
                        {"cell_type": "23005", "id": "drop-b"},
                        {"id": "keep-child"},
                    ]},
                    {"cell_type": "23024", "id": "drop-c"},
                    0,
                    False,
                    "",
                    None,
                ],
                "widget": {"ad": True},
                "operation_float_screen": {"ad": True},
            }
        }
        result = self.run_script("https://homepage-api.smzdm.com/v1/home", body)
        output = result["output"]
        data = output["data"]
        self.assertEqual([item["zz_type"] for item in data["component"]], ["circular_banner", "list"])
        self.assertEqual([item["pos"] for item in data["component"]], [1, 2])
        self.assertEqual([item["type"] for item in data["functions"]], ["message"])
        self.assertEqual([item["pos"] for item in data["functions"]], [1])
        self.assertEqual([item["type"] for item in data["services"]], ["articel_manage", "199794"])
        self.assertEqual([item["pos"] for item in data["services"]], [1, 2])
        self.assertEqual([item["id"] for item in data["rows"]], ["keep"])
        self.assertEqual(data["nested"], [{"cell_type": "normal", "children": [{"id": "keep-child"}]}])
        self.assertIsNone(data["direct_ad"])
        self.assertNotIn("widget", data)
        self.assertNotIn("operation_float_screen", data)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_clean_homepage_tree_performs_zero_unchanged_property_assignments(self):
        body = {
            "data": {
                "component": [{"zz_type": "list", "pos": 1, "meta": {"title": "clean", "flags": [1, 2]}}],
                "functions": [{"type": "message", "pos": 1, "metadata": {"enabled": True}}],
                "services": [{"type": "199794", "pos": 1, "payload": {"label": "normal"}}],
                "rows": [{"id": "ordinary", "metadata": {"source": "feed"}}],
                "nested": [{
                    "cell_type": "normal",
                    "children": [{"cell_type": "normal", "metadata": {"name": "child"}}],
                    "metadata": {"owner": {"name": "author"}, "flags": [True, 1, "kept"]},
                }],
            }
        }
        result = self.run_script(
            "https://homepage-api.smzdm.com/v1/home",
            body,
            track_property_writes=True,
        )
        self.assertEqual(result["done"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["propertySetCount"], 0)

    def test_already_clean_homepage_skips_response_serialization(self):
        body = {
            "data": {
                "component": [{"zz_type": "list", "pos": 1}],
                "functions": [{"type": "message", "pos": 1}],
                "services": [{"type": "199794", "pos": 1}],
                "rows": [{"id": "normal"}],
                "nested": [{"cell_type": "normal", "children": [{"id": "ok"}]}],
            }
        }
        result = self.run_script("https://homepage-api.smzdm.com/v1/home", body)
        self.assertEqual(result["done"], {})
        self.assertEqual(result["output"], None)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_app_home_preserves_allowlist_and_repairs_position(self):
        body = {"data": [
            {"id": "40", "pos": 3}, {"id": "other", "pos": 4}, {"id": "20", "pos": 5}
        ]}
        result = self.run_script("https://qianbao.smzdm.com/v1/app/home", body)
        self.assertEqual([item["id"] for item in result["output"]["data"]], ["40", "20"])
        self.assertEqual([item["pos"] for item in result["output"]["data"]], [1, 2])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_vip_route_deletes_ad_fields_but_clean_payload_passes_through(self):
        clean = self.run_script("https://haojia-api.smzdm.com/vip/creator_user_center", {"data": {}})
        self.assertEqual(clean["done"], {})
        self.assertEqual(clean["stringifyCount"], 0)

        changed = self.run_script(
            "https://haojia-api.smzdm.com/vip/info",
            {"data": {"big_banner": {"id": 1}, "top_banner": {"id": 2}, "profile": "ok"}},
        )
        self.assertEqual(changed["output"], {"data": {"profile": "ok"}})
        self.assertEqual(changed["stringifyCount"], 1)

    def test_util_loading_delete_only_when_present(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertNotIn("/ajax_app/ajax_get_footer_list", source)
        clean = self.run_script("https://api.smzdm.com/util/loading", {"meta": {"ok": True}})
        self.assertEqual(clean["done"], {})
        self.assertEqual(clean["stringifyCount"], 0)

if __name__ == "__main__":
    unittest.main()
