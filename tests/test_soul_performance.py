import json
import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_soul import EXPECTED_TRIGGERS, LOCAL, MARKER, REMOTE, ROUTE_DISPATCH_MARKER, PLANET_HELPER_SCOPE_MARKER, optimize_source, rewrite_plugin, optimize_cached_route_dispatch
from apply_local_overrides import remove_identical_script_response_duplicates

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scripts" / "soul" / "soul.js"
NODE = shutil.which("node")


class SoulOptimizerTests(unittest.TestCase):
    def test_snapshot_is_idempotent_and_unused_framework_is_removed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertEqual(optimize_source(source), source)
        self.assertNotIn("function Env(", source)
        self.assertNotIn("new Env(", source)
        self.assertNotIn(".filter(", source)
        self.assertNotIn(".map(", source)
        self.assertIn("function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)", source)
        self.assertIn("function isSoulGameTitleToRemove(title)", source)
        self.assertIn("compactSoulGameCards(coreCards, true, true)", source)
        self.assertIn("const secondCards = item.secondCards;", source)
        self.assertIn("if (normalizeCoreCardStyle && item.style === 2)", source)
        self.assertNotIn("for (let i = 0; i < data.coreCards.length; i++)", source)
        self.assertIn("if (!coreCardsStylesNormalized && mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards))", source)
        self.assertNotIn("compactInPlace(", source)
        self.assertNotIn("GAME_TITLES_TO_REMOVE.indexOf(", source)
        self.assertIn("if (modified)", source)
        self.assertIn("Soul pre-parse supported-route guard v1", source)
        self.assertIn("if (route === 0)", source)
        self.assertIn(ROUTE_DISPATCH_MARKER, source)
        self.assertEqual(source.count("req_url.includes("), 12)
        self.assertNotIn("const isSupportedRoute =", source)
        self.assertIn(PLANET_HELPER_SCOPE_MARKER, source)
        branch = source.index("if (route === 10 && mod_rsp && mod_rsp.data) {")
        marker = source.index(PLANET_HELPER_SCOPE_MARKER, branch)
        title_helper = source.index("function isSoulGameTitleToRemove(title)", branch)
        compact_helper = source.index("function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)", branch)
        data = source.index("const data = mod_rsp.data;", branch)
        self.assertLess(branch, marker)
        self.assertLess(marker, title_helper)
        self.assertLess(title_helper, compact_helper)
        self.assertLess(compact_helper, data)
        self.assertIn("const isSoulGameTitleToRemove = function isSoulGameTitleToRemove(title)", source)
        self.assertIn("const compactSoulGameCards = function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)", source)

    def test_cached_route_dispatch_fails_closed_when_route_checks_drift(self):
        source = SOURCE.read_text(encoding="utf-8")
        damaged = source.replace('route === 9 &&', 'req_url.includes("/chat/limitInfo") &&', 1)
        with self.assertRaisesRegex(ValueError, "Soul cached route path inventory drift"):
            optimize_cached_route_dispatch(damaged)

    def test_nine_triggers_migrate_and_fail_closed(self):
        fixture = "[Script]\n" + "\n".join(
            "http-response ^https://soul%d.example/api script-path=%s,tag=SOUL-%d,requires-body=true"
            % (index, REMOTE, index)
            for index in range(EXPECTED_TRIGGERS)
        )
        qx = 'response if ${url} ~= /^https:\\/\\/api-chat\\.soulapp\\.cn\\/chat\\/limitInfo/i then script("https://raw.githubusercontent.com/ifflagged/Romeo/abc/ishowshu_soul_qx.js") with tag="soul_qx", requires_body=true'
        snap = qx.replace("\\/chat\\/limitInfo", "\\/snapchat\\/url")
        fixture += "\n" + qx + "\n" + snap
        migrated = rewrite_plugin(fixture)
        self.assertEqual(migrated.count(LOCAL), EXPECTED_TRIGGERS)
        self.assertNotIn(REMOTE, migrated)
        qx_result = [line for line in migrated.splitlines() if "ishowshu_soul_qx.js" in line]
        self.assertEqual(len(qx_result), 1)
        self.assertIn("\\/snapchat\\/url", qx_result[0])
        self.assertNotIn("\\/chat\\/limitInfo", migrated)
        self.assertEqual(rewrite_plugin(migrated), migrated)
        partial = "\n".join(line for line in fixture.splitlines() if "tag=SOUL-8" not in line)
        with self.assertRaisesRegex(ValueError, "expected 9"):
            rewrite_plugin(partial)
        mixed = fixture + "\nhttp-response ^https://soul.local/api script-path=" + LOCAL
        with self.assertRaisesRegex(ValueError, "mixed local and remote"):
            rewrite_plugin(mixed)


@unittest.skipUnless(NODE, "Node.js is required for Soul runtime tests")
class SoulRuntimeTests(unittest.TestCase):
    def run_script(self, url, body):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const parse = JSON.parse.bind(JSON), stringify = JSON.stringify.bind(JSON);
let doneValue, doneCount = 0;
const c = {
  $request: {url: input.url},
  $response: {body: input.body},
  $done(value) { doneValue = value; doneCount++; },
  parseCount: 0, stringifyCount: 0, parse, stringify,
  console: {log() {}, warn() {}, error() {}}
};
vm.createContext(c);
vm.runInContext(
  "JSON.parse=function(v){parseCount++;return parse(v)};" +
  "JSON.stringify=function(v){stringifyCount++;return stringify(v)};" +
  "Array.prototype.filter=function(){throw new Error('Array.filter must not be used')};" +
  "Array.prototype.map=function(){throw new Error('Array.map must not be used')};" +
  "Array.prototype.indexOf=function(){throw new Error('Array.indexOf must not be used')};",
  c
);
vm.runInContext(source, c, {timeout:5000});
if (doneCount !== 1) throw new Error("expected one $done call, got " + doneCount);
const output = doneValue && typeof doneValue.body === "string" ? parse(doneValue.body) : null;
process.stdout.write(stringify({
  done: doneValue, output, parseCount: c.parseCount,
  stringifyCount: c.stringifyCount, doneCount,
  globalHelperFunctions: typeof c.isSoulGameTitleToRemove !== "undefined" || typeof c.compactSoulGameCards !== "undefined"
}));
"""
        result = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body}, ensure_ascii=False),
            capture_output=True, text=True, check=True, timeout=10,
        )
        result = json.loads(result.stdout)
        self.assertFalse(result["globalHelperFunctions"])
        return result

    def test_unrelated_routes_skip_json_parse_and_serialization(self):
        result = self.run_script(
            "https://api-a.soulapp.cn/v9/feed/recommend",
            json.dumps({"data": {"items": [{"payload": "x" * 2000}]}}),
        )
        self.assertEqual(result["done"], {})
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["stringifyCount"], 0)

    def test_empty_and_invalid_bodies_pass_through_without_serialization(self):
        empty = self.run_script("https://api-a.soulapp.cn/v1/post/gift/list", "")
        self.assertEqual(empty["done"], {})
        self.assertEqual(empty["parseCount"], 0)
        self.assertEqual(empty["stringifyCount"], 0)

        invalid = self.run_script("https://api-a.soulapp.cn/v1/post/gift/list", "{bad json")
        self.assertEqual(invalid["done"], {})
        self.assertEqual(invalid["parseCount"], 1)
        self.assertEqual(invalid["stringifyCount"], 0)

    def test_delete_data_only_when_target_route_has_data(self):
        changed = self.run_script(
            "https://api-a.soulapp.cn/v1/post/gift/list",
            json.dumps({"data": {"items": [1, 2]}, "meta": {"ok": True}}),
        )
        self.assertEqual(changed["output"], {"meta": {"ok": True}})
        self.assertEqual(changed["stringifyCount"], 1)

        clean = self.run_script(
            "https://api-a.soulapp.cn/v1/post/gift/list",
            json.dumps({"meta": {"ok": True}}),
        )
        self.assertEqual(clean["done"], {})
        self.assertEqual(clean["stringifyCount"], 0)

    def test_chat_limit_is_changed_only_when_needed(self):
        changed = self.run_script(
            "https://api-chat.soulapp.cn/chat/limitInfo",
            json.dumps({"data": {"limit": True, "other": 1, "subMsg":"x", "extMsg":"x", "abValue":1, "freeEquityStatus":1, "msg":"x", "remainFreeCount":3, "type":2}}),
        )
        self.assertEqual(changed["output"]["data"], {"limit": False, "other": 1})
        self.assertEqual(changed["stringifyCount"], 1)

        clean = self.run_script(
            "https://api-chat.soulapp.cn/chat/limitInfo",
            json.dumps({"data": {"limit": False, "other": 1}}),
        )
        self.assertEqual(clean["done"], {})
        self.assertEqual(clean["stringifyCount"], 0)

    def test_planet_game_lists_are_compacted_in_place_and_card_style_is_preserved(self):
        body = {
            "data": {
                "gameInfo": {"gameCards": [
                    {"title": "异世界回响"}, {"title": "ordinary"},
                    {"title": "梦想海岛王"}, {"title": "幻想星球"}
                ]},
                "coreCards": [
                    {"title": "狼人魅影", "style": 2},
                    {"title": "ordinary", "style": 2, "secondCards": [
                        {"title": "群聊派对"}, {"title": "keep"},
                        {"title": "爆弹喵"}, {"title": "星球实验室"}
                    ]},
                    {"title": "兴趣群组"}, {"title": "梦想海岛王"}
                ],
            }
        }
        result = self.run_script("https://api-a.soulapp.cn/v6/planet/config", json.dumps(body, ensure_ascii=False))
        data = result["output"]["data"]
        self.assertEqual([x["title"] for x in data["gameInfo"]["gameCards"]], ["ordinary"])
        self.assertEqual([x["title"] for x in data["coreCards"]], ["ordinary"])
        self.assertEqual(data["coreCards"][0]["style"], 1)
        self.assertEqual([x["title"] for x in data["coreCards"][0]["secondCards"]], ["keep"])
        self.assertEqual(result["stringifyCount"], 1)

    def test_planet_core_cards_filter_nested_cards_and_normalize_style_in_one_root_pass(self):
        source = SOURCE.read_text(encoding="utf-8")
        start = source.index("function compactSoulGameCards(")
        end = source.index("\n}", start) + 2
        helper = source[start:end]
        self.assertIn("const length = items.length;", helper)
        self.assertIn("const secondCards = item.secondCards;", helper)
        self.assertIn("compactSoulGameCards(secondCards) || modified", helper)
        self.assertIn("item.style = 1;", helper)
        self.assertIn("compactSoulGameCards(coreCards, true, true)", source)
        self.assertNotIn("for (let i = 0; i < data.coreCards.length; i++)", source)
        self.assertIn("if (!coreCardsStylesNormalized && mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards))", source)

    def test_core_card_style_cleanup_remains_active_on_other_triggered_routes(self):
        result = self.run_script(
            "https://api-pay.soulapp.cn/privilege/supervip/status",
            json.dumps({"data": {"coreCards": [{"style": 2}, {"style": 1}]}}),
        )
        self.assertEqual([x["style"] for x in result["output"]["data"]["coreCards"]], [1, 1])
        self.assertEqual(result["stringifyCount"], 1)

    def test_unmodified_triggered_payload_is_returned_untouched(self):
        result = self.run_script(
            "https://api-pay.soulapp.cn/vip/meet/userInfo",
            json.dumps({"data": {"user": {"id": 1}}}),
        )
        self.assertEqual(result["done"], {})
        self.assertEqual(result["stringifyCount"], 0)


class SoulOverrideCompatibilityTests(unittest.TestCase):
    def test_checked_in_local_rrtv_handlers_are_preserved_without_partial_consolidation(self):
        plugin = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        lines = plugin.splitlines()
        result, removed = remove_identical_script_response_duplicates(lines)
        self.assertEqual(result, lines)
        self.assertEqual(removed, 0)

    def test_localized_handler_duplicates_and_unknown_matchers_fail_closed(self):
        known = next(line for line in (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8").splitlines()
                     if "scripts/rrtv/rrtv.js" in line)
        duplicate = ["[Script]", known, known, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate localized"):
            remove_identical_script_response_duplicates(duplicate)

        unknown = known.replace("tag=RRTV,", "tag=RRTV-UNKNOWN,")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_identical_script_response_duplicates(["[Script]", unknown, "[MITM]"])


if __name__ == "__main__":
    unittest.main()
