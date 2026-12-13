import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from apply_local_overrides import (
    CNTV_LOCAL_SCRIPT_URL,
    CNTV_REMOTE_SCRIPT_URL,
    migrate_cntv_script_to_local,
)
from optimize_cntv import MARKER, MENUS_MARKER, STATIC_FILTER_MARKER, STATIC_FILTER_PATTERN, STATIC_FILTER_ROUTE_SCOPED_MARKER, YOUKU_HOME_FEED_MARKER, YOUKU_PROFILE_MARKER, YOUKU_COMMENT_MARKER, YOUKU_QUERY_MARKER, YOUKU_HOME_QUERY_BRANCH, YOUKU_HOME_QUERY_CALLBACK_FREE_HELPER_MARKER, YOUKU_HOME_QUERY_CALLBACK_FREE_ROUTE_MARKER, optimize_source, optimize_youku_profile_comment_arrays, optimize_youku_home_query_callback_free, IQIYI_HOME_FEED_CALLBACK_FREE_HELPER_MARKER, IQIYI_HOME_FEED_CALLBACK_FREE_ROUTE_MARKER, optimize_iqiyi_home_feed_callback_free, IQIYI_HOME_LAZY_SERIALIZATION_MARKER, optimize_iqiyi_home_feed_lazy_serialization, rewrite_plugin, IQIYI_PLAYER_DETAIL_SWITCH_MARKER, IQIYI_PLAYER_DETAIL_SWITCH_ROUTE_MARKER, IQIYI_PLAYER_DETAIL_ROUTE_LOCAL_HELPER_MARKER, IQIYI_HOME_FEED_ROUTE_LOCAL_HELPER_MARKER, YOUKU_HOME_QUERY_ROUTE_LOCAL_HELPER_MARKER, optimize_iqiyi_player_detail_switch_compaction, optimize_cntv_route_scoped_helpers, YOUKU_NOOP_ARRAY_WRITES_MARKER, optimize_youku_noop_array_writes, YOUKU_COMMENT_LAZY_SERIALIZATION_MARKER, optimize_youku_comment_lazy_serialization, YOUKU_PLAY_APPINFO_LAZY_SERIALIZATION_MARKER, optimize_youku_play_appinfo_lazy_serialization

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "scripts" / "cntv" / "cntv.js"
NODE = shutil.which("node")


class CNTVOptimizerTests(unittest.TestCase):
    def test_checked_in_snapshot_is_idempotent_and_all_filters_are_in_place(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertEqual(optimize_source(source), source)
        self.assertEqual(source.count("compactInPlace(") - 1, 27)
        self.assertNotIn(".filter(", source)
        self.assertIn("if (!$response.body) {", source)
        self.assertTrue(source.rstrip().endswith("}"))
        self.assertIn(MENUS_MARKER, source)
        menus_branch = source.split('url.includes("/getMyMenus?")', 1)[1].split('url.includes("/home_top_menu?")', 1)[0]
        self.assertNotIn("newMenus", menus_branch)
        self.assertNotIn("newLists", menus_branch)

    def test_static_membership_lists_are_hoisted_out_of_per_item_predicates(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(STATIC_FILTER_MARKER, source)
        self.assertGreater(len(re.findall(r"^\s*const CNTV_STATIC_FILTER_\d+ =", source, re.M)), 0)
        self.assertIsNone(STATIC_FILTER_PATTERN.search(source))
        self.assertEqual(optimize_source(source), source)


    def test_static_membership_lists_are_initialized_only_in_their_consuming_route(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(STATIC_FILTER_ROUTE_SCOPED_MARKER, source)
        guard = source.index("if (!shouldProcess)")
        pre_guard = source[:guard]
        self.assertIsNone(re.search(r"^\s*const CNTV_STATIC_FILTER_\d+ =", pre_guard, re.M))
        self.assertEqual(len(re.findall(r"^\s*const CNTV_STATIC_FILTER_\d+ =", source, re.M)), 18)

        route_groups = (
            (("CNTV_STATIC_FILTER_01",), '  if (url.includes("/bottom_theme?")) {', '  } else if (url.includes("/common_switch?")) {'),
            (("CNTV_STATIC_FILTER_02",), '  } else if (url.includes("/getMyMenus?")) {', '  } else if (url.includes("/home_top_menu?")) {'),
            (("CNTV_STATIC_FILTER_03",), '  } else if (url.includes("/home_top_menu?")) {', '  } else if (url.includes("/mixer?")) {'),
            (("CNTV_STATIC_FILTER_04",), '  } else if (url.includes("/views_category/")) {', '  } else if (url.includes("/views_comment/")) {'),
            (("CNTV_STATIC_FILTER_05",), '  } else if (url.includes("/views_comment/")) {', '  } else if (url.includes("/views_home/")) {'),
            (("CNTV_STATIC_FILTER_07", "CNTV_STATIC_FILTER_08"), '  } else if (url.includes("/views_search/")) {', '  } else if (url.includes("/waterfall/")) {'),
            (("CNTV_STATIC_FILTER_09", "CNTV_STATIC_FILTER_10"), '  if (url.includes("/dynamic/v") && url.includes("/channel/index/")) {', '  } else if (url.includes("/channel/vrsList/")) {'),
            (("CNTV_STATIC_FILTER_11", "CNTV_STATIC_FILTER_12"), '  } else if (url.includes("/vod/info?")) {', '  } else if (url.includes("/module/list?")) {'),
            (("CNTV_STATIC_FILTER_13", "CNTV_STATIC_FILTER_14", "CNTV_STATIC_FILTER_15"), '  } else if (url.includes("/module/list?")) {', '  } else if (url.includes("/video/info?")) {'),
            (("CNTV_STATIC_FILTER_16",), '  } else if (url.includes("/video/info?")) {', '\n} else if (isYK) {'),
            (("CNTV_STATIC_FILTER_17",), '  } else if (url.includes("columbus.gateway.new.execute")) {', '  } else if (url.includes("columbus.home.feed/")) {'),
            (("CNTV_STATIC_FILTER_18",), '  } else if (url.includes("columbus.uc.query/")) {', '  } else if (url.includes("columbus.ycp.query/")) {'),
            (("CNTV_STATIC_FILTER_19",), '  } else if (url.includes("haidai.lantern.appconfig.get/")) {', '  } else if (url.includes("huluwa.dispatcher.youthmode.config2/")) {'),
        )
        for names, start, end in route_groups:
            begin = source.index(start)
            finish = source.index(end, begin + len(start))
            for name in names:
                declaration = source.index("const " + name + " =", begin)
                self.assertLess(declaration, finish, name)
                self.assertGreater(declaration, guard, name)


    def test_route_scoped_static_filter_optimizer_runs_after_array_removal_passes(self):
        optimizer_source = (ROOT.parent / "tools" / "optimize_cntv.py").read_text(encoding="utf-8")
        pipeline = optimizer_source.split("def apply_optimizers(result):", 1)[1].split("if MARKER in source:", 1)[0]
        route_scope = pipeline.index("optimize_static_filter_arrays_route_scoped,")
        self.assertGreater(route_scope, pipeline.index("optimize_iqiyi_home_feed_callback_free,"))
        self.assertGreater(route_scope, pipeline.index("optimize_iqiyi_player_detail_switch_compaction,"))


    def test_iqiyi_feed_branches_use_in_place_compaction_without_temporary_arrays(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("// loon-change: CNTV iQIYI feed array compaction v1", source)
        branches = [
            ('  } else if (url.includes("/views_category/")) {', '  } else if (url.includes("/views_comment/")) {'),
            ('  } else if (url.includes("/views_home/")) {', '  } else if (url.includes("/views_plt/")) {'),
            ('  } else if (url.includes("/views_search/")) {', '  } else if (url.includes("/waterfall/")) {'),
            ('  } else if (url.includes("/waterfall/")) {', '} else if (isMG) {'),
        ]
        for start, end in branches:
            block = source.split(start, 1)[1].split(end, 1)[0]
            if "/views_home/" in start:
                self.assertIn("compactCntvIqiyiHomeCards(homeCards, homeCardsLength);", block)
                self.assertNotIn("compactInPlace(", block)
            else:
                self.assertIn("compactInPlace(", block)
            for allocation in ("newCards", "newItems", "newBlocks"):
                self.assertNotIn(allocation, block)
        self.assertEqual(optimize_source(source), source)


    def test_iqiyi_player_detail_switch_optimizer_is_idempotent_and_callback_free(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(IQIYI_PLAYER_DETAIL_SWITCH_MARKER), 1)
        self.assertEqual(source.count(IQIYI_PLAYER_DETAIL_SWITCH_ROUTE_MARKER), 1)
        self.assertEqual(optimize_iqiyi_player_detail_switch_compaction(source), source)
        branch = source.split('  } else if (url.includes("/views_plt/")) {', 1)[1].split(
            '  } else if (url.includes("/views_search/")) {', 1
        )[0]
        self.assertIn("compactCntvIqiyiPlayerCards(playerCards, playerCardsLength);", branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)
        self.assertNotIn("const items = [", branch)
        self.assertIn('case "funny_short_video":', source)

    def test_iqiyi_home_feed_callback_free_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(IQIYI_HOME_FEED_CALLBACK_FREE_HELPER_MARKER), 1)
        self.assertEqual(source.count(IQIYI_HOME_FEED_CALLBACK_FREE_ROUTE_MARKER), 1)
        self.assertEqual(optimize_iqiyi_home_feed_callback_free(source), source)
        branch = source.split('  } else if (url.includes("/views_home/")) {', 1)[1].split(
            '  } else if (url.includes("/views_plt/")) {', 1
        )[0]
        self.assertIn("compactCntvIqiyiHomeCards(homeCards, homeCardsLength);", branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)
        self.assertNotIn("CNTV_STATIC_FILTER_06.includes", branch)

        helper_start = branch.index(IQIYI_HOME_FEED_CALLBACK_FREE_HELPER_MARKER)
        helper_end = branch.index("\n    }", helper_start)
        helper = branch[helper_start:helper_end + len("\n    }")]
        self.assertNotIn("=>", helper)
        self.assertNotIn(".includes(", helper)
        self.assertIn("const blocksLength = blocks?.length || 0;", helper)
        self.assertIn("if (write !== length) {", helper)
        self.assertIn("cards.length = write;", helper)

        damaged = source.replace(
            "compactCntvIqiyiHomeCards(homeCards, homeCardsLength);",
            "compactCntvIqiyiHomeCards(homeCards, 0);",
            1,
        )
        with self.assertRaisesRegex(ValueError, "callback-free marker/structure drift"):
            optimize_iqiyi_home_feed_callback_free(damaged)


    def test_iqiyi_home_lazy_serialization_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(IQIYI_HOME_LAZY_SERIALIZATION_MARKER), 1)
        self.assertEqual(optimize_iqiyi_home_feed_lazy_serialization(source), source)
        branch = source.split('  } else if (url.includes("/views_home/")) {', 1)[1].split(
            '  } else if (url.includes("/views_plt/")) {', 1
        )[0]
        self.assertEqual(branch.count("modified = true;"), 3)
        self.assertLess(branch.index("modified = false;"), branch.index("if (obj?.base?.statistics?.ad_str)"))
        self.assertIn("cards.length = write;", branch)
        damaged = source.replace("cards.length = write;", "cards.length = 0;", 1)
        with self.assertRaisesRegex(ValueError, "lazy-serialization marker/structure drift"):
            optimize_iqiyi_home_feed_lazy_serialization(damaged)


    def test_route_only_walkers_are_initialized_only_inside_their_consumer_branches(self):
        source = SOURCE.read_text(encoding="utf-8")
        cases = (
            (
                '  } else if (url.includes("columbus.home.query/")) {',
                '  } else if (url.includes("columbus.uc.query/")) {',
                "compactCntvYoukuHomeQuery",
                YOUKU_HOME_QUERY_CALLBACK_FREE_HELPER_MARKER,
                YOUKU_HOME_QUERY_ROUTE_LOCAL_HELPER_MARKER,
                'compactCntvYoukuHomeQuery(rootNodes, "root", rootNodesLength);',
            ),
            (
                '  } else if (url.includes("/views_home/")) {',
                '  } else if (url.includes("/views_plt/")) {',
                "compactCntvIqiyiHomeCards",
                IQIYI_HOME_FEED_CALLBACK_FREE_HELPER_MARKER,
                IQIYI_HOME_FEED_ROUTE_LOCAL_HELPER_MARKER,
                "compactCntvIqiyiHomeCards(homeCards, homeCardsLength);",
            ),
            (
                '  } else if (url.includes("/views_plt/")) {',
                '  } else if (url.includes("/views_search/")) {',
                "compactCntvIqiyiPlayerCards",
                IQIYI_PLAYER_DETAIL_SWITCH_MARKER,
                IQIYI_PLAYER_DETAIL_ROUTE_LOCAL_HELPER_MARKER,
                "compactCntvIqiyiPlayerCards(playerCards, playerCardsLength);",
            ),
        )
        self.assertEqual(optimize_cntv_route_scoped_helpers(source), source)
        for start, end, function_name, helper_marker, route_marker, call in cases:
            begin = source.index(start)
            finish = source.index(end, begin + len(start))
            branch = source[begin:finish]
            self.assertEqual(source.count(helper_marker), 1, function_name)
            self.assertEqual(source.count(route_marker), 1, function_name)
            self.assertIn(route_marker, branch)
            self.assertIn(helper_marker, branch)
            self.assertIn("function " + function_name + "(", branch)
            helper_end = branch.index("\n    }", branch.index(helper_marker)) + len("\n    }")
            self.assertIn(call, branch[helper_end:])
            self.assertNotIn("\nfunction " + function_name + "(", source)

        damaged = source.replace(YOUKU_HOME_QUERY_ROUTE_LOCAL_HELPER_MARKER, "route marker damaged", 1)
        with self.assertRaisesRegex(ValueError, "route-local marker/branch mismatch"):
            optimize_cntv_route_scoped_helpers(damaged)

    def test_route_local_walker_optimizer_migrates_global_helpers_and_is_idempotent(self):
        source = SOURCE.read_text(encoding="utf-8")
        # Reconstruct the pre-route-local layout from the marked declarations.
        for helper_marker, route_marker in (
            (YOUKU_HOME_QUERY_CALLBACK_FREE_HELPER_MARKER, YOUKU_HOME_QUERY_ROUTE_LOCAL_HELPER_MARKER),
            (IQIYI_HOME_FEED_CALLBACK_FREE_HELPER_MARKER, IQIYI_HOME_FEED_ROUTE_LOCAL_HELPER_MARKER),
            (IQIYI_PLAYER_DETAIL_SWITCH_MARKER, IQIYI_PLAYER_DETAIL_ROUTE_LOCAL_HELPER_MARKER),
        ):
            marker_at = source.index(helper_marker)
            line_start = source.rfind("\n", 0, marker_at) + 1
            indent = source[line_start:marker_at]
            self.assertEqual(indent, "    ")
            function_name = source[marker_at:source.find("\n", marker_at)].split()
            name = function_name[-1]
            signature = source.index("function ", marker_at)
            close = source.index("\n    }", signature)
            end = close + len("\n    }")
            helper = source[line_start:end]
            source = source[:line_start] + source[end:]
            source = source.replace("    " + route_marker + "\n", "", 1)
            global_helper = "\n".join(line[4:] if line.startswith("    ") else line for line in helper.splitlines())
            anchor = 'const isIQY = url.includes("iqiyi.com/");'
            self.assertEqual(source.count(anchor), 1)
            source = source.replace(anchor, global_helper + "\n\n" + anchor, 1)

        restored = optimize_cntv_route_scoped_helpers(source)
        checked_in = SOURCE.read_text(encoding="utf-8")
        for route_start, route_end in (
            ('  } else if (url.includes("columbus.home.query/")) {', '  } else if (url.includes("columbus.uc.query/")) {'),
            ('  } else if (url.includes("/views_home/")) {', '  } else if (url.includes("/views_plt/")) {'),
            ('  } else if (url.includes("/views_plt/")) {', '  } else if (url.includes("/views_search/")) {'),
        ):
            restored_begin = restored.index(route_start)
            restored_finish = restored.index(route_end, restored_begin + len(route_start))
            checked_begin = checked_in.index(route_start)
            checked_finish = checked_in.index(route_end, checked_begin + len(route_start))
            self.assertEqual(
                re.sub(r"\n{3,}", "\n\n", restored[restored_begin:restored_finish]),
                re.sub(r"\n{3,}", "\n\n", checked_in[checked_begin:checked_finish]),
            )
        self.assertEqual(optimize_cntv_route_scoped_helpers(restored), restored)


    def test_all_26_response_triggers_are_migrated_and_idempotent(self):
        fixture = "[Script]\n" + "\n".join(
            "http-response ^https://cntv%d.example/api script-path=%s,tag=CNTV-%d,requires-body=true"
            % (index, CNTV_REMOTE_SCRIPT_URL, index)
            for index in range(26)
        ) + "\n[MITM]\nhostname = cntv.example\n"
        migrated = rewrite_plugin(fixture)
        self.assertEqual(migrated.count(CNTV_LOCAL_SCRIPT_URL), 26)
        self.assertNotIn(CNTV_REMOTE_SCRIPT_URL, migrated)
        self.assertEqual(rewrite_plugin(migrated), migrated)

        lines, changed = migrate_cntv_script_to_local(fixture.splitlines())
        self.assertEqual(changed, 26)
        self.assertEqual(sum(CNTV_LOCAL_SCRIPT_URL in line for line in lines), 26)
        lines_again, changed_again = migrate_cntv_script_to_local(lines)
        self.assertEqual(changed_again, 0)
        self.assertEqual(lines_again, lines)

    def test_partial_local_inventory_fails_closed(self):
        fixture = "[Script]\n" + "\n".join(
            "http-response ^https://cntv%d.example/api script-path=%s,tag=CNTV-%d,requires-body=true"
            % (index, CNTV_LOCAL_SCRIPT_URL, index)
            for index in range(2)
        )
        with self.assertRaisesRegex(ValueError, "expected 26"):
            rewrite_plugin(fixture)

    def test_standalone_cntv_inventory_is_not_removed_as_cnftp_duplicate(self):
        from apply_local_overrides import (
            CNFTP_DUPLICATE_REMOVE_TRIGGERS,
            remove_duplicate_cnftp_scripts,
        )
        fixture = ["[Script]", *CNFTP_DUPLICATE_REMOVE_TRIGGERS, "[MITM]"]
        self.assertEqual(remove_duplicate_cnftp_scripts(fixture), (fixture, 0))

    def test_legacy_response_syntax_is_migrated_without_requiring_http_response_form(self):
        fixture = [
            "[Script]",
            'response if ${url} ~= /^https?:\\/\\/me\\.bz\\.mgtv\\.com\\/v3\\/module\\/list\\?/ then script("' + CNTV_REMOTE_SCRIPT_URL + '") with enable=mhgotv_enable, tag="芒果TV我的页面", timeout=60, requires_body=true',
            "[MITM]",
            "hostname = me.bz.mgtv.com",
        ]
        lines, changed = migrate_cntv_script_to_local(fixture)
        self.assertEqual(changed, 1)
        self.assertIn(CNTV_LOCAL_SCRIPT_URL, "\n".join(lines))
        self.assertNotIn(CNTV_REMOTE_SCRIPT_URL, "\n".join(lines))

    def test_partial_trigger_inventory_fails_closed(self):
        fixture = ["[Script]"] + [
            "http-response ^https://cntv.example/api script-path=%s,tag=CNTV,requires-body=true"
            % CNTV_REMOTE_SCRIPT_URL
        ] + ["[MITM]", "hostname = cntv.example"]
        with self.assertRaisesRegex(ValueError, "expected 26"):
            rewrite_plugin("\n".join(fixture))


@unittest.skipUnless(NODE, "Node.js is required for CNTV response runtime tests")
class CNTVRuntimeTests(unittest.TestCase):
    def run_script(self, url, body, disable_push=False, disable_callbacks=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
let doneResult;
const context = {
  $request: { url: payload.url },
  $response: { body: payload.body === null ? "" : JSON.stringify(payload.body) },
  $done(value) { doneResult = value; },
  __parseCount: 0,
  console: { log() {}, warn() {}, error() {} }
};
vm.createContext(context);
vm.runInContext(
  "const nativeParse = JSON.parse.bind(JSON); JSON.parse = function(value) { __parseCount++; return nativeParse(value); }; Array.prototype.filter = function() { throw new Error('allocating Array.filter remains'); };",
  context
);
if (payload.disablePush) vm.runInContext("Array.prototype.push = function() { throw new Error('temporary push allocation remains'); };", context);
if (payload.disableCallbacks) vm.runInContext(
  "Array.prototype.map = function() { throw new Error('Array.map callback remains'); }; Array.prototype.forEach = function() { throw new Error('Array.forEach callback remains'); }; Array.prototype.sort = function() { throw new Error('Array.sort callback remains'); };",
  context
);
vm.runInContext(source, context, { timeout: 5000 });
if (context.__parseCount > 1) throw new Error("response parsed more than once");
if (payload.body === null) {
  if (!doneResult || Object.keys(doneResult).length !== 0) throw new Error("empty response did not finish cleanly");
  process.stdout.write(JSON.stringify({ parseCount: context.__parseCount, empty: true }));
} else {
  if (!doneResult || typeof doneResult.body !== "string") throw new Error("missing rewritten response");
  process.stdout.write(JSON.stringify({ parseCount: context.__parseCount, output: JSON.parse(doneResult.body) }));
}
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body, "disablePush": disable_push, "disableCallbacks": disable_callbacks}),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return json.loads(completed.stdout)

    def test_iqiyi_bottom_theme_compacts_in_place_and_repairs_order(self):
        body = {"cards": [{"items": [
            {"_id": "29"}, {"_id": "35"}, {"_id": "31"}, {"_id": "184"}, {"_id": "34"}
        ]}]}
        result = self.run_script("https://iface2.iqiyi.com/views/3.0/bottom_theme?version=1", body)
        items = result["output"]["cards"][0]["items"]
        self.assertEqual([item["_id"] for item in items], ["29", "31", "34"])
        self.assertEqual([item["show_order"] for item in items], [1, 2, 3])
        self.assertEqual(result["parseCount"], 1)

    def test_mgtv_video_info_compacts_category_list_without_reordering(self):
        body = {"data": {"categoryList": [
            {"dataType": 1}, {"dataType": 2}, {"dataType": 3}, {"dataType": 8}, {"dataType": 20}
        ]}}
        result = self.run_script("https://mobile.api.mgtv.com/video/info?foo=1", body)
        self.assertEqual(
            [item["dataType"] for item in result["output"]["data"]["categoryList"]],
            [1, 3, 20],
        )
        self.assertEqual(result["parseCount"], 1)

    def test_youku_bottom_tabs_compact_and_keep_menu_indexes(self):
        body = {"data": {"model": {"configInfo": {"bottomNavigate": {"data": {
            "bottomTabList": [
                {"type": "HOME"}, {"type": "SEARCH"}, {"type": "NEW_UCENTER"},
                {"type": "DONGTAI"}, {"type": "VIP_MEMBER"}
            ]
        }}}}}}
        result = self.run_script(
            "https://acs.youku.com/gw/mtop.youku.haidai.lantern.appconfig.get/",
            body,
        )
        items = result["output"]["data"]["model"]["configInfo"]["bottomNavigate"]["data"]["bottomTabList"]
        self.assertEqual([item["type"] for item in items], ["HOME", "NEW_UCENTER", "VIP_MEMBER"])
        self.assertEqual([item["menuIndex"] for item in items], [1, 2, 3])
        self.assertEqual(result["parseCount"], 1)

    def test_iqiyi_comment_cards_keep_only_non_ad_resource_entries(self):
        body = {"cards": [
            {"alias_name": "normal_comment"},
            {"alias_name": "comment_resource_card"},
            {"alias_name": "comment_resource_convention_card"},
            {"title": "missing alias"}
        ]}
        result = self.run_script(
            "https://comment-card.iqiyi.com/views_comment/3.0/long_video_comments?foo=1",
            body,
        )
        self.assertEqual(
            [item["alias_name"] for item in result["output"]["cards"]],
            ["normal_comment"],
        )

    def test_iqiyi_my_menus_compacts_outer_and_inner_arrays_in_place(self):
        body = {"data": [
            {"statistic": {"block": "wd_liebiao_2"}, "menuList": [{"menuType": 1}]},
            {"statistic": {"block": "normal"}, "menuList": [
                {"menuType": 1, "id": "keep-1"},
                {"menuType": 121, "id": "survey"},
                {"menuType": 2, "id": "keep-2"}
            ]},
            {"statistic": {"block": "normal"}, "menuList": []},
            {"statistic": {"block": "wd_liebiao_4"}}
        ]}
        result = self.run_script(
            "https://iface2.iqiyi.com/aggregate/3.0/getMyMenus?foo=1",
            body,
            disable_push=True,
        )
        data = result["output"]["data"]
        self.assertEqual(len(data), 2)
        self.assertEqual([item["id"] for item in data[0]["menuList"]], ["keep-1", "keep-2"])
        self.assertEqual(data[1]["menuList"], [])
        self.assertEqual(result["parseCount"], 1)

    def test_iqiyi_feed_and_search_paths_compact_nested_arrays_in_place(self):
        category = {"base": {"statistics": {"ad_str": "ad"}}, "cards": [
            {"blocks": [{"block_name": "block_321"}, {"block_name": "normal"}, {"buttons": [{"id": "ad"}]}, {"block_name": "keep"}]},
            {"title": "card without blocks"}
        ]}
        result = self.run_script("https://iface2.iqiyi.com/views/3.0/views_category/list", category, disable_push=True)
        self.assertEqual(len(result["output"]["cards"]), 2)
        self.assertEqual(len(result["output"]["cards"][0]["blocks"]), 2)
        self.assertNotIn("ad_str", result["output"]["base"]["statistics"])

        home = {"cards": [
            {"alias_name": "ad_mobile_flow"},
            {"alias_name": "normal", "top_banner": {"l_blocks": [{"buttons": [{"id": "x"}]}, {"title": "keep"}]}}
        ]}
        result = self.run_script("https://iface2.iqiyi.com/views/3.0/views_home/list", home, disable_push=True)
        self.assertEqual(len(result["output"]["cards"]), 1)
        self.assertNotIn("buttons", result["output"]["cards"][0]["top_banner"]["l_blocks"][0])

        search = {"cards": [
            {"strategy_com_id": "search_vip_banner"},
            {"strategy_com_id": "normal", "blocks": [
                {"block_name": "keep"}, {"block_type": 959}, {"block_type": 10}, {"title": "drop"}
            ]}
        ]}
        result = self.run_script("https://iface2.iqiyi.com/views/3.0/views_search/list", search, disable_push=True)
        blocks = result["output"]["cards"][0]["blocks"]
        self.assertEqual(len(result["output"]["cards"]), 1)
        self.assertEqual([item.get("block_type") for item in blocks], [None, 10])

        waterfall = {"cards": [
            {"block_class": "ad"},
            {"blocks": [{"block_class": "ad"}, {"id": "keep"}]},
            {"id": "keep-card"}
        ]}
        result = self.run_script("https://iface2.iqiyi.com/views/3.0/waterfall/list", waterfall, disable_push=True)
        self.assertEqual(len(result["output"]["cards"]), 2)
        self.assertEqual(result["output"]["cards"][0]["blocks"], [{"id": "keep"}])

    def test_iqiyi_home_feed_uses_callback_free_stable_compaction_and_caches_nested_arrays(self):
        body = {"cards": [
            {"alias_name": "ad_mobile_flow", "id": "ad-1"},
            {"alias_name": "normal", "id": "keep-1", "top_banner": {"l_blocks": [
                {"buttons": [{"id": "remove"}], "label": "clean"},
                {"buttons": [], "label": "empty"},
                None
            ]}},
            {"alias_name": "focus", "id": "ad-2"},
            None,
            {"alias_name": "normal", "id": "keep-2", "top_banner": {"l_blocks": []}},
        ]}
        result = self.run_script(
            "https://iface2.iqiyi.com/views/3.0/views_home/list",
            body,
            disable_push=True,
            disable_callbacks=True,
        )
        cards = result["output"]["cards"]
        self.assertEqual([item.get("id") if item else None for item in cards],
                         ["keep-1", None, "keep-2"])
        blocks = cards[0]["top_banner"]["l_blocks"]
        self.assertNotIn("buttons", blocks[0])
        self.assertEqual(blocks[1]["buttons"], [])
        self.assertIsNone(blocks[2])
        self.assertEqual(result["parseCount"], 1)


    def test_iqiyi_player_detail_preserves_active_removal_inventory_without_callbacks(self):
        removed = [
            "bi_playlist", "cloud_cinema_play_privilege", "cloud_cinema_playlist",
            "cloud_cinema_playlist_1", "cloud_cinema_playlist_2", "cloud_cinema_privilege_icon",
            "cloud_cinema_star_activities", "play_ad_no_vip", "play_around", "play_custom_card",
            "play_splendid_collection", "play_type_topical_card_3", "play_type_topical_card_4",
            "play_variety_custom_2", "play_vertical", "play_vip_promotion", "play_water_fall_like",
            "play_water_fall_like_title", "plt_cloud_cinema_photo", "plt_cloud_cinema_short2",
            "plt_playlist", "plt_playlist_1", "plt_playlist_2", "funny_short_video"
        ]
        body = {"kv_pair": {"activity_tab": 1, "cloud_cinema": 2, "vip_fixed_card": 3, "keep": 4},
                "cards": [{"alias_name": name} for name in removed] +
                         [{"alias_name": "cloud_cinema_detail_character"}, {"alias_name": "plt_cloud_cinema_short1"},
                          {"alias_name": "normal"}, {"title": "missing alias"}, None]}
        result = self.run_script(
            "https://iface2.iqiyi.com/views/3.0/views_plt/detail",
            body, disable_callbacks=True
        )
        output = result["output"]
        self.assertEqual(output["cards"], [
            {"alias_name": "cloud_cinema_detail_character"},
            {"alias_name": "plt_cloud_cinema_short1"},
            {"alias_name": "normal"}, {"title": "missing alias"}, None
        ])
        self.assertEqual(output["kv_pair"], {"keep": 4})
        self.assertEqual(result["parseCount"], 1)

    def test_empty_body_does_not_attempt_json_parse(self):
        result = self.run_script("https://iface2.iqiyi.com/views/3.0/bottom_theme?version=1", None)
        self.assertTrue(result["empty"])
        self.assertEqual(result["parseCount"], 0)



class CNTVPreParseRouteGuardTests(unittest.TestCase):
    def test_route_guard_is_idempotent_and_precedes_json_parse(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("// loon-change: CNTV pre-parse supported-route guard v1", source)
        self.assertEqual(source.count("const shouldProcess ="), 1)
        self.assertLess(source.index("const shouldProcess ="), source.index("let obj = JSON.parse"))
        self.assertEqual(optimize_source(source), source)


    def test_supported_route_inventory_is_explicit(self):
        source = SOURCE.read_text(encoding="utf-8")
        expected = [
            "/bottom_theme?", "/common_switch?", "/control/", "/getMyMenus?",
            "/home_top_menu?", "/mixer?", "/search.video.iqiyi.com/",
            "/views_category/", "/views_comment/", "/views_home/", "/views_plt/",
            "/views_search/", "/waterfall/", "/channel/vrsList/", "/mobile/config?",
            "/mobile/recommend/v", "/vod/info?", "/module/list?", "/video/info?",
            "columbus.gateway.new.execute", "columbus.home.feed/",
            "columbus.home.query/", "columbus.uc.query/", "columbus.ycp.query/",
            "haidai.lantern.appconfig.get/", "huluwa.dispatcher.youthmode.config2/",
            "play.ups.appinfo.get/", "soku.yksearch/"
        ]
        for route in expected:
            self.assertIn('url.includes("' + route + '")', source)
        self.assertIn('(url.includes("/dynamic/v") && url.includes("/channel/index/"))', source)
        self.assertIn('(url.includes("/channel/index?") && url.includes("/odin/c"))', source)


@unittest.skipUnless(NODE, "Node.js is required for CNTV route-guard runtime tests")
class CNTVPreParseRouteGuardRuntimeTests(unittest.TestCase):
    def run_script(self, url, body, disable_push=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeJSON = JSON;
let parseCount = 0, stringifyCount = 0;
const trackedJSON = {
  parse(value) { parseCount++; return nativeJSON.parse(value); },
  stringify(value) { stringifyCount++; return nativeJSON.stringify(value); }
};
let doneResult;
const context = {
  JSON: trackedJSON,
  $request: { url: payload.url },
  $response: { body: nativeJSON.stringify(payload.body) },
  $done(value) { doneResult = value; },
  console: { log() {}, warn() {}, error() {} }
};
if (payload.disablePush) {
  vm.runInNewContext("Array.prototype.push = function() { throw new Error('temporary push allocation remains'); }; Array.prototype.filter = function() { throw new Error('allocating Array.filter remains'); };", context);
}
vm.runInNewContext(source, context, { timeout: 5000 });
process.stdout.write(nativeJSON.stringify({
  doneResult,
  parseCount,
  stringifyCount
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({"url": url, "body": body, "disablePush": disable_push}),
            capture_output=True, text=True, check=True, timeout=10
        )
        return json.loads(completed.stdout)

    def test_iqiyi_home_noop_response_skips_json_stringify(self):
        body = {"cards": [{"alias_name": "normal", "top_banner": {"l_blocks": [{"buttons": []}]}}]}
        result = self.run_script("https://iface2.iqiyi.com/3f1/cards.iqiyi.com/views_home/3.0/qy_home?x=1", body)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["doneResult"], {})

    def test_iqiyi_home_mutation_still_serializes_exactly_once(self):
        body = {
            "base": {"statistics": {"ad_str": "ad"}},
            "cards": [
                {"alias_name": "ad_mobile_flow", "id": "remove"},
                {"alias_name": "normal", "id": "keep", "top_banner": {"l_blocks": [{"buttons": [{"id": "ad"}]}]}},
            ],
        }
        result = self.run_script("https://iface2.iqiyi.com/3f1/cards.iqiyi.com/views_home/3.0/qy_home?x=1", body)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        self.assertIsInstance(result["doneResult"].get("body"), str)
        output = json.loads(result["doneResult"]["body"])
        self.assertNotIn("ad_str", output["base"]["statistics"])
        self.assertEqual([card["id"] for card in output["cards"]], ["keep"])
        self.assertNotIn("buttons", output["cards"][0]["top_banner"]["l_blocks"][0])

    def test_unknown_routes_on_all_three_apps_skip_parse_and_stringify(self):
        urls = [
            "https://iface2.iqiyi.com/unrelated/large-feed",
            "https://mobile.api.mgtv.com/unrelated/large-feed",
            "https://acs.youku.com/unrelated/large-feed",
            "https://unrelated.example/views_home/large-feed"
        ]
        body = {"data": [{"payload": "x" * 50000}]}
        for url in urls:
            with self.subTest(url=url):
                result = self.run_script(url, body)
                self.assertEqual(result["doneResult"], {})
                self.assertEqual(result["parseCount"], 0)
                self.assertEqual(result["stringifyCount"], 0)

    def test_supported_routes_keep_existing_processing(self):
        cases = [
            ("https://iface2.iqiyi.com/views/3.0/bottom_theme?version=1", {"cards": [{"items": [{"_id": "29"}, {"_id": "35"}]}]}),
            ("https://mobile.api.mgtv.com/vod/info?foo=1", {"data": {"tabs": [{"type": "1"}, {"type": "3"}]}}),
            ("https://acs.youku.com/gw/mtop.youku.haidai.lantern.appconfig.get/", {"data": {"model": {"configInfo": {"bottomNavigate": {"data": {"bottomTabList": [{"type": "HOME"}, {"type": "SEARCH"}, {"type": "NEW_UCENTER"}]}}}}}})
        ]
        for url, body in cases:
            with self.subTest(url=url):
                result = self.run_script(url, body)
                self.assertEqual(result["parseCount"], 1)
                self.assertEqual(result["stringifyCount"], 1)
                self.assertIsInstance(result["doneResult"].get("body"), str)


    def test_youku_home_feed_compacts_nested_cards_in_place_without_temporary_arrays(self):
        source = SOURCE.read_text(encoding="utf-8")
        branch = source.split('  } else if (url.includes("columbus.home.feed/")) {', 1)[1].split('  } else if (url.includes("columbus.home.query/")) {', 1)[0]
        self.assertIn(YOUKU_HOME_FEED_MARKER, source)
        self.assertNotIn("newNodes", branch)
        self.assertNotIn("newItems", branch)
        self.assertNotIn(".push(", branch)
        body = {"data": {"2019061000": {"data": {"nodes": [
            {"typeName": "NORMAL", "id": "keep-before"},
            {"typeName": "PHONE_FEED_CARD_GROUP", "nodes": [
                {"typeName": "PHONE_FEED_CARD_S_AD", "id": "small-ad"},
                {"typeName": "NORMAL", "id": "keep-1"},
                {"typeName": "PHONE_H_UC_AD", "id": "wide-ad"},
                {"typeName": "NORMAL", "id": "keep-2"}
            ]},
            {"typeName": "PHONE_FEED_CARD_GROUP", "nodes": []},
            {"typeName": "NORMAL", "id": "keep-after"}
        ]}}}}
        result = self.run_script(
            "https://acs.youku.com/gw/mtop.youku.columbus.home.feed/",
            body,
            disable_push=True,
        )
        output = json.loads(result["doneResult"]["body"])
        nodes = output["data"]["2019061000"]["data"]["nodes"]
        self.assertEqual([item.get("id") for item in nodes if item.get("id")], ["keep-before", "keep-after"])
        self.assertEqual([item["id"] for item in nodes[1]["nodes"]], ["keep-1", "keep-2"])
        self.assertEqual(nodes[2]["nodes"], [])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(optimize_source(source), source)

    def test_youku_home_query_is_callback_free_idempotent_and_migrates_fail_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(YOUKU_HOME_QUERY_CALLBACK_FREE_HELPER_MARKER), 1)
        self.assertEqual(source.count(YOUKU_HOME_QUERY_CALLBACK_FREE_ROUTE_MARKER), 1)
        self.assertEqual(optimize_source(source), source)
        self.assertIn('url.includes("columbus.gateway.new.execute")', source)
        self.assertEqual(source.count('  } else if (url.includes("columbus.home.query/")) {'), 1)

        start = '  } else if (url.includes("columbus.home.query/")) {'
        end = '  } else if (url.includes("columbus.uc.query/")) {'
        begin, finish = source.index(start), source.index(end, source.index(start))
        branch = source[begin:finish]
        self.assertIn(YOUKU_QUERY_MARKER, branch)
        self.assertIn('compactCntvYoukuHomeQuery(rootNodes, "root", rootNodesLength);', branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)

        helper_start = branch.index(YOUKU_HOME_QUERY_CALLBACK_FREE_HELPER_MARKER)
        helper_end = branch.index("\n    }", helper_start)
        helper = branch[helper_start:helper_end + len("\n    }")]
        for token in (
            'if (mode === "root")', 'if (mode === "level2")',
            'if (mode === "level3")', 'if (mode === "level4")',
            'compactCntvYoukuHomeQuery(childNodes, "level2", childLength);',
            'compactCntvYoukuHomeQuery(childNodes, "level3", childLength);',
            'compactCntvYoukuHomeQuery(childNodes, "level4", childLength);',
            "if (write !== length) items.length = write;",
        ):
            self.assertIn(token, helper)
        self.assertNotIn("=>", helper)
        self.assertNotIn("compactInPlace(", helper)
        self.assertNotIn(".filter(", helper)
        self.assertNotIn(".map(", helper)
        self.assertNotIn(".forEach(", helper)

        legacy = source[:begin] + YOUKU_HOME_QUERY_BRANCH + "  " + YOUKU_QUERY_MARKER + "\n" + source[finish:]
        migrated = optimize_youku_home_query_callback_free(legacy)
        self.assertIn(YOUKU_HOME_QUERY_CALLBACK_FREE_HELPER_MARKER, migrated)
        self.assertIn(YOUKU_HOME_QUERY_CALLBACK_FREE_ROUTE_MARKER, migrated)
        migrated_start = migrated.index(start)
        migrated_end = migrated.index(end, migrated_start)
        self.assertNotIn("compactInPlace(", migrated[migrated_start:migrated_end])
        self.assertEqual(optimize_youku_home_query_callback_free(migrated), migrated)

        damaged = source.replace(
            'compactCntvYoukuHomeQuery(rootNodes, "root", rootNodesLength);',
            'compactCntvYoukuHomeQuery(rootNodes, "unknown", rootNodesLength);',
            1,
        )
        with self.assertRaisesRegex(ValueError, "callback-free route structure drift"):
            optimize_youku_home_query_callback_free(damaged)

    def test_youku_home_query_compacts_nested_arrays_without_reordering(self):
        source = SOURCE.read_text(encoding="utf-8")
        branch = source.split('  } else if (url.includes("columbus.home.query/")) {', 1)[1].split('  } else if (url.includes("columbus.uc.query/")) {', 1)[0]
        self.assertIn("CNTV Youku home.query nested in-place compaction v1", branch)
        for temporary in ("let newNodes = []", "let newItems = []", "let newII = []", "let newIII = []"):
            self.assertNotIn(temporary, branch)
        body = {"data": {"2019061000": {"data": {"nodes": [
            {"data": {"nodeKey": "CHILD"}, "nodes": []},
            {"data": {"nodeKey": "NORMAL"}, "nodes": [
                {"id": 31476, "data": {"keywords": ["remove"]}},
                {"id": 35505, "data": {}},
                {"id": 7, "typeName": "UC广告抽屉", "data": {}},
                {"id": 8, "data": {"crmSale": {}}, "nodes": [
                    {"typeName": "NORMAL", "nodes": [
                        {"typeName": "KEEP", "data": {"title": "ok"}},
                        {"typeName": "PHONE_FEED_CARD_S_AD", "data": {}},
                        {"typeName": "KEEP_AD", "data": {"ad": {}}}
                    ]}
                ]}
            ]}
        ]}}}}
        result = self.run_script("https://acs.youku.com/gw/mtop.youku.columbus.home.query/", body)
        output = json.loads(result["doneResult"]["body"])
        nodes = output["data"]["2019061000"]["data"]["nodes"]
        self.assertEqual(len(nodes), 1)
        level2 = nodes[0]["nodes"]
        self.assertEqual([item["id"] for item in level2], [31476, 8])
        self.assertNotIn("keywords", level2[0]["data"])
        self.assertNotIn("crmSale", level2[1]["data"])
        level3 = level2[1]["nodes"]
        self.assertEqual(len(level3), 1)
        self.assertEqual(level3[0]["nodes"], [{"typeName": "KEEP", "data": {"title": "ok"}}])
        self.assertEqual(result["parseCount"], 1)



    def test_youku_home_query_callback_free_snapshots_nested_lengths_and_skips_noop_writes(self):
        source = SOURCE.read_text(encoding="utf-8")
        branch = source.split('  } else if (url.includes("columbus.home.query/")) {', 1)[1].split('  } else if (url.includes("columbus.uc.query/")) {', 1)[0]
        self.assertIn(YOUKU_HOME_QUERY_CALLBACK_FREE_ROUTE_MARKER, branch)
        self.assertNotIn("compactInPlace(", branch)
        self.assertNotIn("=>", branch)

        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeJSON = JSON;
let parseCount = 0, stringifyCount = 0, tracking = false, doneResult;
const stats = {
  root: { lengthReads: 0, lengthWrites: 0, indexWrites: 0 },
  level2: { lengthReads: 0, lengthWrites: 0, indexWrites: 0 },
  level3: { lengthReads: 0, lengthWrites: 0, indexWrites: 0 },
  level4: { lengthReads: 0, lengthWrites: 0, indexWrites: 0 },
  stable4: { lengthReads: 0, lengthWrites: 0, indexWrites: 0 }
};
function tracked(array, name) {
  return new Proxy(array, {
    get(target, key, receiver) {
      if (tracking && key === "length") stats[name].lengthReads++;
      return Reflect.get(target, key, receiver);
    },
    set(target, key, value, receiver) {
      if (tracking && key === "length") stats[name].lengthWrites++;
      if (tracking && /^(0|[1-9][0-9]*)$/.test(String(key))) stats[name].indexWrites++;
      return Reflect.set(target, key, value, receiver);
    }
  });
}
const trackedJSON = {
  parse(raw) {
    parseCount++;
    const parsed = nativeJSON.parse(raw);
    const data = parsed.data["2019061000"].data;
    const level4 = tracked([
      { typeName: "KEEP", data: { title: "before" } },
      { typeName: "PHONE_FEED_CARD_S_AD", data: {} },
      { typeName: "KEEP_AD", data: { ad: {} } },
      { typeName: "KEEP", data: { title: "after" } }
    ], "level4");
    const stable4 = tracked([{ typeName: "KEEP", id: "stable" }], "stable4");
    const level3 = tracked([
      { typeName: "PHONE_FEED_CARD_B_AD", id: "level3-ad" },
      { typeName: "NORMAL", nodes: level4 },
      { typeName: "NORMAL", nodes: stable4 }
    ], "level3");
    const level2 = tracked([
      { typeName: "UC广告抽屉", data: {} },
      { id: 31476, data: { crmSale: "remove", keywords: ["remove"] },
        nodes: [{ typeName: "PHONE_FEED_CARD_B_AD", id: "must-not-be-walked" }] },
      { id: 35505, data: {} },
      { id: 8, data: { crmSale: "remove" }, nodes: level3 }
    ], "level2");
    data.nodes = tracked([
      { data: { nodeKey: "CHILD" }, nodes: [] },
      { data: { nodeKey: "NORMAL", indexPositionResult: [{ id: 1 }], refreshImg: "remove" },
        nodes: level2 }
    ], "root");
    tracking = true;
    return parsed;
  },
  stringify(value) {
    tracking = false;
    stringifyCount++;
    return nativeJSON.stringify(value);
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
const original = {
  filter: Array.prototype.filter,
  map: Array.prototype.map,
  forEach: Array.prototype.forEach
};
try {
  Array.prototype.filter = Array.prototype.map = Array.prototype.forEach = function() {
    throw new Error("per-item array callback method invoked");
  };
  vm.runInContext(source, context, { timeout: 5000 });
} finally {
  Array.prototype.filter = original.filter;
  Array.prototype.map = original.map;
  Array.prototype.forEach = original.forEach;
}
if (parseCount !== 1 || stringifyCount !== 1) throw new Error("unexpected JSON round trips");
if (!doneResult || typeof doneResult.body !== "string") throw new Error("response body missing");
const output = nativeJSON.parse(doneResult.body);
const root = output.data["2019061000"].data;
const nodes = root.nodes;
if (nodes.length !== 1 || nodes[0].data.refreshImg !== undefined ||
    nodes[0].data.indexPositionResult.length !== 0) throw new Error("root cleanup/filter mismatch");
const level2out = nodes[0].nodes;
if (level2out.length !== 2 || level2out[0].id !== 31476 || level2out[1].id !== 8) throw new Error("level2 order/filter mismatch");
if (level2out[0].data.keywords !== undefined || level2out[0].data.crmSale !== undefined ||
    level2out[0].nodes[0].id !== "must-not-be-walked") throw new Error("31476 special handling changed");
if (level2out[1].data.crmSale !== undefined) throw new Error("crmSale cleanup changed");
const level3out = level2out[1].nodes;
if (level3out.length !== 2 || level3out[0].typeName !== "NORMAL") throw new Error("level3 filter mismatch");
if (level3out[0].nodes.length !== 2 || level3out[0].nodes[0].data.title !== "before" ||
    level3out[0].nodes[1].data.title !== "after") throw new Error("level4 filter/order mismatch");
if (level3out[1].nodes.length !== 1 || level3out[1].nodes[0].id !== "stable") throw new Error("stable nested list changed");
const expectedReads = { root: 1, level2: 1, level3: 1, level4: 1, stable4: 1 };
const expectedLengthWrites = { root: 1, level2: 1, level3: 1, level4: 1, stable4: 0 };
for (const name of Object.keys(expectedReads)) {
  if (stats[name].lengthReads !== expectedReads[name]) throw new Error(name + " length read count " + stats[name].lengthReads);
  if (stats[name].lengthWrites !== expectedLengthWrites[name]) throw new Error(name + " length write count " + stats[name].lengthWrites);
}
if (stats.root.indexWrites !== 1 || stats.level2.indexWrites !== 2 ||
    stats.level3.indexWrites !== 2 || stats.level4.indexWrites !== 1 ||
    stats.stable4.indexWrites !== 0) throw new Error("unnecessary or missing array index writes: " + nativeJSON.stringify(stats));
process.stdout.write(nativeJSON.stringify({ stats, output }));
"""
        result = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({
                "url": "https://acs.youku.com/gw/mtop.youku.columbus.home.query/",
                "body": {"data": {"2019061000": {"data": {"nodes": []}}}},
            }),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)




class CNTVYoukuProfileCommentArrayCompactionTests(unittest.TestCase):
    def test_profile_and_comment_branches_are_idempotent_and_allocation_free(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(YOUKU_PROFILE_MARKER, source)
        self.assertIn(YOUKU_COMMENT_MARKER, source)
        self.assertEqual(optimize_youku_profile_comment_arrays(source), source)
        self.assertEqual(optimize_source(source), source)

        branches = (
            (
                '  } else if (url.includes("columbus.uc.query/")) {',
                '  } else if (url.includes("columbus.ycp.query/")) {',
                YOUKU_PROFILE_MARKER,
            ),
            (
                '  } else if (url.includes("columbus.ycp.query/")) {',
                '  } else if (url.includes("haidai.lantern.appconfig.get/")) {',
                YOUKU_COMMENT_MARKER,
            ),
        )
        for start, end, marker in branches:
            branch = source.split(start, 1)[1].split(end, 1)[0]
            self.assertIn(marker, branch)
            for temporary in ("newNodes", "newItems", "newII", ".push("):
                self.assertNotIn(temporary, branch)

        damaged = source.replace(
            "const settingNodes = firstNode?.nodes;",
            "const settingNodes = null;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "branch structure drift"):
            optimize_youku_profile_comment_arrays(damaged)

    def run_youku(self, route, body):
        return CNTVPreParseRouteGuardRuntimeTests().run_script(
            "https://acs.youku.com/gw/mtop.youku.%s/" % route,
            body,
            disable_push=True,
        )

    def test_user_center_compacts_outer_and_nested_lists_in_place(self):
        body = {"data": {"2019061000": {"data": {"nodes": [{
            "nodes": [
                {"id": 32133, "name": "banner"},
                {"id": 11, "name": "keep-before"},
                {"id": 28912, "nodes": [
                    {"id": 1}, {"id": 110429}, {"id": 2}
                ]},
                {"id": 32775, "name": "second-floor"},
                {"id": 36015, "nodes": [{
                    "nodes": [
                        {"id": 683367}, {"id": 683366}, {"id": 683372}
                    ]
                }]},
                {"id": 22570, "name": "carousel"},
                {"id": 35942, "name": "personal-recommend"},
                {"id": 36014, "name": "business-area"},
                {"id": 38466, "name": "banner-ad"},
                {"id": 12, "name": "keep-after"},
            ]
        }]}}}}
        result = self.run_youku("columbus.uc.query", body)
        output = json.loads(result["doneResult"]["body"])
        nodes = output["data"]["2019061000"]["data"]["nodes"][0]["nodes"]
        self.assertEqual([item["id"] for item in nodes], [11, 28912, 36015, 12])
        self.assertEqual([item["id"] for item in nodes[1]["nodes"]], [1, 2])
        setting_nodes = nodes[2]["nodes"][0]["nodes"]
        self.assertEqual([item["id"] for item in setting_nodes], [683367, 683372])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)

    def test_comment_lists_compact_parent_and_child_arrays_in_place(self):
        body = {"data": {"2019061000": {"data": {"nodes": [{
            "nodes": [
                {"id": 23242, "nodes": [
                    {"typeName": "COMPONENT_YCP_NOTICE", "id": 1},
                    {"id": 113941, "name": "celebrity-entry"},
                    {"id": 2, "name": "keep-top"},
                ]},
                {"id": 23243, "nodes": [
                    {"id": -1000, "name": "comment-ad"},
                    {"id": 3, "name": "keep-comment"},
                ]},
                {"id": 99, "name": "unmodified-section"},
            ]
        }]}}}}
        result = self.run_youku("columbus.ycp.query", body)
        output = json.loads(result["doneResult"]["body"])
        nodes = output["data"]["2019061000"]["data"]["nodes"][0]["nodes"]
        self.assertEqual([item["id"] for item in nodes], [23242, 23243, 99])
        self.assertEqual([item["id"] for item in nodes[0]["nodes"]], [2])
        self.assertEqual([item["id"] for item in nodes[1]["nodes"]], [3])
        self.assertEqual(nodes[2]["name"], "unmodified-section")
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)


    def test_youku_noop_array_write_optimizer_is_idempotent_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(YOUKU_NOOP_ARRAY_WRITES_MARKER), 1)
        self.assertEqual(optimize_youku_noop_array_writes(source), source)
        self.assertEqual(optimize_source(source), source)
        helper_start = source.index("function compactInPlace(items, keep)")
        helper_end = source.index("\n}", helper_start)
        helper = source[helper_start:helper_end]
        self.assertIn("const length = items.length;", helper)
        self.assertIn("if (write !== length) items.length = write;", helper)
        home_start = '  } else if (url.includes("columbus.home.feed/")) {'
        home_end = '  } else if (url.includes("columbus.home.query/")) {'
        home = source.rsplit(home_start, 1)[1].split(home_end, 1)[0]
        self.assertIn("const itemLength = items.length;", home)
        self.assertIn("if (write !== itemLength) items.length = write;", home)
        profile_start = '  } else if (url.includes("columbus.uc.query/")) {'
        profile_end = '  } else if (url.includes("columbus.ycp.query/")) {'
        profile = source.rsplit(profile_start, 1)[1].split(profile_end, 1)[0]
        self.assertIn("if (downloadWrite !== downloadLength)", profile)
        self.assertIn("if (settingWrite !== settingLength)", profile)
        self.assertIn("if (userCenterWrite !== userCenterLength)", profile)
        comments_start = '  } else if (url.includes("columbus.ycp.query/")) {'
        comments_end = '  } else if (url.includes("haidai.lantern.appconfig.get/")) {'
        comments = source.rsplit(comments_start, 1)[1].split(comments_end, 1)[0]
        self.assertIn("for (let commentRead = 0; commentRead < commentLength; commentRead++)", comments)
        self.assertIn("if (childWrite !== childLength) {", comments)
        self.assertIn("                modified = true;", comments)
        self.assertNotIn("commentWrite", comments)
        self.assertNotIn("commentNodes.length =", comments)

        damaged_helper = helper.replace(
            "if (write !== length) items.length = write;",
            "items.length = write;",
            1,
        )
        damaged = source[:helper_start] + damaged_helper + source[helper_end:]
        with self.assertRaisesRegex(ValueError, "optimized structure drift"):
            optimize_youku_noop_array_writes(damaged)


    @unittest.skipUnless(NODE, "Node.js is required for CNTV runtime tests")
    def test_youku_comment_parent_array_is_read_only_and_children_only_truncate_when_changed(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeJSON = JSON;
let tracking = false, doneResult, parseCount = 0, stringifyCount = 0;
const counts = {
  parent: { lengthWrites: 0, indexWrites: 0 },
  top: { lengthWrites: 0, indexWrites: 0 },
  replies: { lengthWrites: 0, indexWrites: 0 }
};
function tracked(array, name) {
  return new Proxy(array, {
    set(target, key, value, receiver) {
      if (tracking) {
        if (key === "length") counts[name].lengthWrites++;
        else if (/^(0|[1-9][0-9]*)$/.test(String(key))) counts[name].indexWrites++;
      }
      return Reflect.set(target, key, value, receiver);
    }
  });
}
const trackedJSON = {
  parse(raw) {
    parseCount++;
    const parsed = nativeJSON.parse(raw);
    const parent = parsed.data["2019061000"].data.nodes[0].nodes;
    parent[0].nodes = tracked(parent[0].nodes, "top");
    parent[1].nodes = tracked(parent[1].nodes, "replies");
    parsed.data["2019061000"].data.nodes[0].nodes = tracked(parent, "parent");
    tracking = true;
    return parsed;
  },
  stringify(value) {
    tracking = false;
    stringifyCount++;
    return nativeJSON.stringify(value);
  }
};
const context = {
  JSON: trackedJSON,
  $request: { url: input.url },
  $response: { body: nativeJSON.stringify(input.body) },
  $done(value) { doneResult = value; }
};
vm.runInNewContext(source, context, { timeout: 5000 });
const output = nativeJSON.parse(doneResult.body);
const nodes = output.data["2019061000"].data.nodes[0].nodes;
process.stdout.write(nativeJSON.stringify({
  counts, parseCount, stringifyCount,
  parentIds: nodes.map(item => item.id),
  top: nodes[0].nodes,
  replies: nodes[1].nodes
}));
"""
        body = {"data": {"2019061000": {"data": {"nodes": [{
            "nodes": [
                {"id": 23242, "nodes": [
                    {"typeName": "COMPONENT_YCP_NOTICE", "id": 1},
                    {"id": 113941, "name": "celebrity-entry"},
                    {"id": 2, "name": "keep-top"}
                ]},
                {"id": 23243, "nodes": [
                    {"id": -1000, "name": "comment-ad"},
                    {"id": 3, "name": "keep-comment"}
                ]},
                {"id": 99, "name": "unmodified-section"}
            ]
        }]}}}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({
                "url": "https://acs.youku.com/gw/mtop.youku.columbus.ycp.query/",
                "body": body
            }),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        result = json.loads(completed.stdout)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        self.assertEqual(result["counts"]["parent"], {"lengthWrites": 0, "indexWrites": 0})
        self.assertEqual(result["counts"]["top"], {"lengthWrites": 1, "indexWrites": 1})
        self.assertEqual(result["counts"]["replies"], {"lengthWrites": 1, "indexWrites": 1})
        self.assertEqual(result["parentIds"], [23242, 23243, 99])
        self.assertEqual(result["top"], [{"id": 2, "name": "keep-top"}])
        self.assertEqual(result["replies"], [{"id": 3, "name": "keep-comment"}])

    @unittest.skipUnless(NODE, "Node.js is required for CNTV runtime tests")
    def test_youku_generic_compaction_skips_all_noop_array_writes(self):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const nativeJSON = JSON;
let tracking = false, doneResult, indexWrites = 0, lengthWrites = 0;
const trackedJSON = {
  parse(raw) {
    const parsed = nativeJSON.parse(raw);
    const array = parsed.data.nodes;
    parsed.data.nodes = new Proxy(array, {
      set(target, key, value, receiver) {
        if (tracking) {
          if (key === "length") lengthWrites++;
          else if (/^(0|[1-9][0-9]*)$/.test(String(key))) indexWrites++;
        }
        return Reflect.set(target, key, value, receiver);
      }
    });
    tracking = true;
    return parsed;
  },
  stringify(value) {
    tracking = false;
    return nativeJSON.stringify(value);
  }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://acs.youku.com/gw/mtop.youku.soku.yksearch/" },
  $response: { body: nativeJSON.stringify({data:{nodes:[{data:{id:1}},{data:{id:2}}]}}) },
  $done(value) { doneResult = value; }
};
vm.runInNewContext(source, context, { timeout: 5000 });
process.stdout.write(nativeJSON.stringify({
  indexWrites, lengthWrites, output: nativeJSON.parse(doneResult.body)
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        result = json.loads(completed.stdout)
        self.assertEqual(result["indexWrites"], 0)
        self.assertEqual(result["lengthWrites"], 0)
        self.assertEqual(result["output"]["data"]["nodes"], [{"data": {"id": 1}}, {"data": {"id": 2}}])


class CNTVMangoTVArrayCompactionTests(unittest.TestCase):
    def test_mgtv_optimizer_is_idempotent_and_removes_rebuilds(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("// loon-change: CNTV MangoTV response array compaction v1", source)
        ranges = [
            ('  if (url.includes("/dynamic/v") && url.includes("/channel/index/")) {', '  } else if (url.includes("/channel/vrsList/")) {'),
            ('  } else if (url.includes("/channel/vrsList/")) {', '  } else if (url.includes("/mobile/config?")) {'),
            ('  } else if (url.includes("/channel/index?") && url.includes("/odin/c")) {', '  } else if (url.includes("/vod/info?")) {'),
            ('  } else if (url.includes("/vod/info?")) {', '  } else if (url.includes("/module/list?")) {'),
            ('  } else if (url.includes("/module/list?")) {', '  } else if (url.includes("/video/info?")) {'),
        ]
        for start, end in ranges:
            branch = source.split(start, 1)[1].split(end, 1)[0]
            for token in ("newItems", "newLists", "newII", "newMods", "newList", ".push("):
                self.assertNotIn(token, branch)
        self.assertEqual(optimize_source(source), source)

    def run_mgtv(self, url, body):
        return CNTVPreParseRouteGuardRuntimeTests().run_script(url, body, disable_push=True)

    def test_mgtv_home_feed_compacts_three_nested_levels_in_place(self):
        body = {"data": [
            {"moduleEntityId": "842", "id": "drop-module"},
            {"moduleEntityId": "91", "DSLList": [
                {"data": {"items": [
                    {"id": 0, "title": "drop-id"},
                    {"id": 1, "cornerTitle": "热门"},
                    {"id": 2, "cornerTitle": "推荐"},
                    {"id": 3, "title": "keep"}
                ]}},
                {"data": {"items": [{"id": 4, "title": "keep-2"}]}}
            ]},
            {"moduleEntityId": "normal", "id": "keep-module"}
        ], "moduleIDS": [
            {"moduleEntityId": "842"}, {"moduleEntityId": "normal"}
        ]}
        result = self.run_mgtv("https://mobile.api.mgtv.com/dynamic/v1/channel/index/home", body)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x.get("id") for x in output["data"] if x.get("id")], ["keep-module"])
        items = output["data"][0]["DSLList"][0]["data"]["items"]
        self.assertEqual([x["id"] for x in items], [3])
        self.assertEqual(len(output["moduleIDS"]), 1)
        self.assertEqual(result["parseCount"], 1)

    def test_mgtv_tabs_and_channel_index_compact_in_place(self):
        tabs = {"data": [
            {"vclassId": 100033}, {"vclassId": 100043},
            {"vclassId": 100160}, {"vclassId": 100000}, {"id": "missing-class"}
        ]}
        result = self.run_mgtv("https://mobile.api.mgtv.com/channel/vrsList/list", tabs)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x.get("vclassId") for x in output["data"]], [100033, 100160, 100000, None])

        index = {"data": [
            {"moduleType": "childslideicon"}, {"moduleType": "normal", "id": 1},
            {"moduleType": "normal", "id": 2}
        ]}
        result = self.run_mgtv("https://mobile.api.mgtv.com/channel/index?foo=1/odin/c", index)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x.get("id") for x in output["data"]], [1, 2])

    def test_mgtv_vod_modules_and_my_page_nested_arrays_compact_in_place(self):
        vod = {"data": {"template": {"modules": [
            {"dataType": 202}, {"dataType": 101, "clipInfo": {"rcInfo": "remove"}},
            {"dataType": 201}
        ]}}}
        result = self.run_mgtv("https://mobile.api.mgtv.com/vod/info?foo=1", vod)
        output = json.loads(result["doneResult"]["body"])
        modules = output["data"]["template"]["modules"]
        self.assertEqual([x["dataType"] for x in modules], [101, 201])
        self.assertNotIn("rcInfo", modules[0]["clipInfo"])

        page = {"data": {"list": [
            {"moduleType": 3, "id": "drop-promo"},
            {"moduleType": 2, "title": "用户信息模块", "data": [
                {"title": "领取芒果卡权益"}, {"title": "keep-user"}, {"title": "签到赢积分"}
            ]},
            {"moduleType": 7, "title": "我的服务", "data": [
                {"title": "功能实验室"}, {"title": "keep-service"}, {"title": "我的音乐"}
            ]},
            {"moduleType": 1, "id": "keep"}
        ]}}
        result = self.run_mgtv("https://mobile.api.mgtv.com/module/list?foo=1", page)
        output = json.loads(result["doneResult"]["body"])
        items = output["data"]["list"]
        self.assertEqual([x.get("id") for x in items if x.get("id")], ["keep"])
        self.assertEqual([x["title"] for x in items[0]["data"]], ["keep-user"])
        self.assertEqual([x["title"] for x in items[1]["data"]], ["keep-service"])
        self.assertEqual(result["parseCount"], 1)

if __name__ == "__main__":
    unittest.main()


class CNTVYoukuCommentLazySerializationOptimizerTests(unittest.TestCase):
    def test_optimizer_is_idempotent_migrates_previous_snapshot_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(YOUKU_COMMENT_LAZY_SERIALIZATION_MARKER), 1)
        self.assertEqual(optimize_youku_comment_lazy_serialization(source), source)
        self.assertEqual(optimize_source(source), source)

        legacy = source.replace("    " + YOUKU_COMMENT_LAZY_SERIALIZATION_MARKER + "\n", "", 1)
        legacy = legacy.replace("let modified = true;\n", "", 1)
        legacy = legacy.replace("    modified = false;\n", "", 1)
        legacy = legacy.replace(
            "              if (childWrite !== childLength) {\n"
            "                childNodes.length = childWrite;\n"
            "                modified = true;\n"
            "              }",
            "              if (childWrite !== childLength) childNodes.length = childWrite;",
            1,
        )
        legacy = legacy.replace(
            "$done(modified ? {body: JSON.stringify(obj)} : {});",
            "$done({body: JSON.stringify(obj)});",
            1,
        )
        self.assertEqual(optimize_youku_comment_lazy_serialization(legacy), source)

        damaged = source.replace("                modified = true;", "                childNodes.length = childWrite;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_youku_comment_lazy_serialization(damaged)

        partial = source.replace(YOUKU_COMMENT_LAZY_SERIALIZATION_MARKER + "\n", "", 1)
        with self.assertRaisesRegex(ValueError, "partial state"):
            optimize_youku_comment_lazy_serialization(partial)


class CNTVYoukuCommentLazySerializationRuntimeTests(unittest.TestCase):
    def test_clean_comment_response_skips_stringify_and_keeps_parent_array_read_only(self):
        body = {"data": {"2019061000": {"data": {"nodes": [{
            "nodes": [
                {"id": 23242, "nodes": [
                    {"id": 1, "typeName": "NORMAL"},
                    {"id": 2, "typeName": "KEEP"},
                ]},
                {"id": 23243, "nodes": [
                    {"id": 3, "name": "normal-comment"},
                ]},
                {"id": 99, "name": "untouched"},
            ]
        }]}}}}
        result = CNTVYoukuProfileCommentArrayCompactionTests().run_youku(
            "columbus.ycp.query", body
        )
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["doneResult"], {})

    def test_dirty_comment_response_still_removes_ads_and_serializes_once(self):
        body = {"data": {"2019061000": {"data": {"nodes": [{
            "nodes": [
                {"id": 23242, "nodes": [
                    {"id": 113941, "name": "celebrity-entry"},
                    {"id": 5, "name": "keep-top"},
                ]},
                {"id": 23243, "nodes": [
                    {"id": -1000, "name": "comment-ad"},
                    {"id": 6, "name": "keep-comment"},
                ]},
            ]
        }]}}}}
        result = CNTVYoukuProfileCommentArrayCompactionTests().run_youku(
            "columbus.ycp.query", body
        )
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([item["id"] for item in output["data"]["2019061000"]["data"]["nodes"][0]["nodes"][0]["nodes"]], [5])
        self.assertEqual([item["id"] for item in output["data"]["2019061000"]["data"]["nodes"][0]["nodes"][1]["nodes"]], [6])




class CNTVYoukuPlayAppInfoLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_migrates_old_branch_and_fails_closed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertEqual(source.count(YOUKU_PLAY_APPINFO_LAZY_SERIALIZATION_MARKER), 1)
        self.assertEqual(optimize_youku_play_appinfo_lazy_serialization(source), source)
        self.assertEqual(optimize_source(source), source)

        start = '  } else if (url.includes("play.ups.appinfo.get/")) {'
        end = '  } else if (url.includes("soku.yksearch/")) {'
        begin, finish = source.index(start), source.index(end, source.index(start))
        branch = source[begin:finish]
        optimized = '''  } else if (url.includes("play.ups.appinfo.get/")) {
    // loon-change: CNTV Youku play appinfo lazy serialization v1
    modified = false;
    // 优酷 播放信息中的广告字段：仅实际删除时重建响应。
    const appInfo = obj?.data?.data;
    if (appInfo) {
      const items = ["ad", "watermark", "ykad"];
      for (let i = 0; i < items.length; i++) {
        const key = items[i];
        if (Object.prototype.hasOwnProperty.call(appInfo, key)) {
          delete appInfo[key];
          modified = true;
        }
      }
    }
'''
        legacy = source[:begin] + '''  } else if (url.includes("play.ups.appinfo.get/")) {
    // 优酷 开屏广告 播放广告
    if (obj?.data?.data) {
      const items = ["ad", "watermark", "ykad"];
      for (let i of items) {
        delete obj.data.data[i];
      }
    }
''' + source[finish:]
        self.assertEqual(optimize_youku_play_appinfo_lazy_serialization(legacy), source)
        damaged_branch = branch.replace(
            "          modified = true;",
            "          // mutation flag missing",
            1,
        )
        damaged = source[:begin] + damaged_branch + source[finish:]
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_youku_play_appinfo_lazy_serialization(damaged)

    def test_clean_playback_response_skips_stringify(self):
        body = {"data": {"data": {"videoId": "v1", "title": "keep"}}}
        result = CNTVYoukuProfileCommentArrayCompactionTests().run_youku(
            "play.ups.appinfo.get", body
        )
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["doneResult"], {})

    def test_playback_ad_fields_are_removed_and_dirty_response_serializes_once(self):
        body = {"data": {"data": {
            "videoId": "v2",
            "ad": {"slot": "pre-roll"},
            "watermark": {"text": "promo"},
            "ykad": [1, 2],
            "other": "keep"
        }}}
        result = CNTVYoukuProfileCommentArrayCompactionTests().run_youku(
            "play.ups.appinfo.get", body
        )
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["data"], {"videoId": "v2", "other": "keep"})
