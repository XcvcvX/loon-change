import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from optimize_weibo_rstore import SEARCHALL_GROUP_MBLOG_CACHE_MARKER, SEARCHALL_GROUP_MBLOG_CACHE_OLD, SEARCHALL_GROUP_MBLOG_CACHE_NEW, optimize_searchall_group_mblog_cache

from optimize_weibo_rstore import WEIBO_ROUTE_SCOPED_COMPACTION_MARKER, optimize_route_scoped_compaction_helper, LOCAL, REMOTE, MARKER, LAZY_MARKER, GUARD_DECLARATION, HELPER, LEGACY_HELPER, optimize_source, HOT_LOOP_SUBSTRING_MARKER, optimize_hot_loop_substring_checks, rewrite_plugin, optimize_page_filter_cached_itemid, TOPIC_GROUP_MARKER, optimize_topic_group_in_place, COMMENT_DATA_CACHE_MARKER, COMMENT_DATA_CACHE_OLD, COMMENT_DATA_CACHE_NEW, optimize_comment_data_reference_cache, REMOVE_AVATAR_USER_CACHE_MARKER, COMMENT_USER_CACHE_MARKER, COMMENT_USER_CACHE_OLD, COMMENT_USER_CACHE_NEW, optimize_comment_user_reference_cache, TOPIC_GROUP_NESTED_DATA_MARKER, optimize_topic_group_nested_data_cache, ROOT_COMMENT_USER_CACHE_MARKER, optimize_root_comment_user_cache, REMOVE_AVATAR_PROPERTY_CACHE_MARKER, REMOVE_AVATAR_HELPER_NEW, optimize_remove_avatar_property_cache, COMMENT_DECORATION_SINGLE_READ_MARKER, ROOT_COMMENT_DECORATION_SINGLE_READ_MARKER, REPLY_DECORATION_SINGLE_READ_MARKER, ROOT_COMMENT_BUBBLE_SINGLE_READ_MARKER, optimize_comment_decoration_single_read, COMMENT_ARRAY_REFERENCE_CACHE_MARKER, optimize_comment_array_reference_cache, FOLLOWING_TIMELINE_DATA_CACHE_MARKER, optimize_following_timeline_data_cache, HOT_TIMELINE_DATA_CACHE_MARKER, optimize_hot_timeline_data_cache, FLOWLIST_ASYN_REFERENCE_CACHE_MARKER, optimize_flowlist_asyn_nested_reference_cache, SEARCH_TIMELINE_REFERENCE_CACHE_MARKER, optimize_search_timeline_nested_reference_cache, SEARCH_TIMELINE_CATEGORY_CACHE_MARKER, optimize_search_timeline_category_cache, PROFILE_TIMELINE_PROPERTY_CACHE_MARKER, optimize_profile_timeline_property_cache, IS_AD_PROPERTY_CACHE_MARKER, optimize_is_ad_property_cache, REMOVE_FEED_AD_CACHE_MARKER, optimize_shared_feed_cleanup_cache, VOTE_INFO_NESTED_REFERENCE_CACHE_MARKER, optimize_vote_info_nested_reference_cache, CARDLIST_ARRAY_CACHE_MARKER, optimize_cardlist_array_reference_length_cache, CARDLIST_MBLOG_REFERENCE_CACHE_MARKER, optimize_cardlist_mblog_reference_cache, PAGE_ROUTE_ARRAY_CACHE_MARKER, optimize_page_route_array_reference_cache, STATUS_EXTEND_MENU_COMPACTION_MARKER, optimize_status_extend_menu_compaction, SEARCHALL_CARD_MBLOG_CACHE_MARKER, optimize_searchall_card_mblog_cache, TOPIC_FEED_ITEM_CACHE_MARKER, optimize_topic_feed_item_cache, CHECKIN_LAZY_MARKER, optimize_checkin_lazy_serialization

from optimize_weibo_rstore import optimize_detail_routes_lazy_serialization
from optimize_weibo_rstore import WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER, optimize_topic_feed_lazy_serialization
from optimize_weibo_rstore import WEIBO_PUSH_ACTIVE_LAZY_MARKER, PUSH_ACTIVE_OLD, PUSH_ACTIVE_NEW, optimize_push_active_lazy_serialization

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT.parent / "scripts/weibo/weibo-rstore.js"
NODE = shutil.which("node")


class RStoreWeiboOptimizerTests(unittest.TestCase):

    def test_hot_loop_literal_substring_checks_are_allocation_free_and_idempotent(self):
        source = "\\n".join([
            '/infeed_may_interest_in/.test(itemId)',
            '        if (itemId?.includes("infeed_may_interest_in"))',
            '/_selfrecomm/.test(flowId)',
            '/_chaohua/.test(flowId)',
            '/_img_search_stick/.test(i?.data?.pic)',
            '/reward_/.test(item?.identifier)',
            '/reward_/.test(item?.identifier)',
        ])
        optimized = optimize_hot_loop_substring_checks(source)
        self.assertEqual(optimized.count(HOT_LOOP_SUBSTRING_MARKER), 1)
        self.assertIn('itemId?.includes("infeed_may_interest_in")', optimized)
        self.assertIn('flowId?.includes("_selfrecomm")', optimized)
        self.assertIn('flowId?.includes("_chaohua")', optimized)
        self.assertIn('i?.data?.pic?.includes("_img_search_stick")', optimized)
        self.assertEqual(optimized.count('item?.identifier?.includes("reward_")'), 2)
        self.assertEqual(optimize_hot_loop_substring_checks(optimized), optimized)
        with self.assertRaises(ValueError):
            optimize_hot_loop_substring_checks('/reward_/.test(item?.identifier)')


    def test_vote_info_nested_reference_cache_is_idempotent_and_fails_closed(self):
        source = """function removeVoteInfo(item) {
  if (item?.page_info?.media_info?.vote_info) {
    modified = true;
    delete item.page_info.media_info.vote_info;
  }
}"""
        optimized = optimize_vote_info_nested_reference_cache(source)
        self.assertIn(VOTE_INFO_NESTED_REFERENCE_CACHE_MARKER, optimized)
        self.assertIn("const pageInfo = hasCachedPageInfo ? cachedPageInfo : item?.page_info;", optimized)
        self.assertIn("const mediaInfo = pageInfo?.media_info;", optimized)
        self.assertIn("const voteInfo = mediaInfo?.vote_info;", optimized)
        self.assertIn("delete mediaInfo.vote_info;", optimized)
        self.assertEqual(optimize_vote_info_nested_reference_cache(optimized), optimized)
        with self.assertRaises(ValueError):
            optimize_vote_info_nested_reference_cache("function removeVoteInfo(item) {}")

    def test_fresh_source_transform_order_caches_user_before_avatar_fields(self):
        optimizer = Path(__file__).with_name("optimize_weibo_rstore.py").read_text(encoding="utf-8")
        lines = [line.strip() for line in optimizer.splitlines()
                 if "optimized = optimize_comment_status_page_info_cache(" in line]
        self.assertEqual(len(lines), 2)
        for line in lines:
            comment_data = line.index("optimize_comment_data_reference_cache(")
            comment_user = line.index("optimize_comment_user_reference_cache(")
            avatar_fields = line.index("optimize_remove_avatar_property_cache(")
            # The wrappers are written outer-to-inner; runtime evaluation applies
            # the nested transforms in reverse (comment data -> user -> avatar fields).
            self.assertLess(avatar_fields, comment_user)
            self.assertLess(comment_user, comment_data)

    def test_generated_script_is_marked_and_idempotent(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        self.assertIn(LAZY_MARKER, source)
        self.assertIn('let modified = !url.includes("/2/cardlist") && !url.includes("/2/comments/build_comments");', source)
        self.assertIn('$done(modified ? {body: JSON.stringify(obj)} : {});', source)
        self.assertEqual(optimize_source(source), source)
        self.assertEqual(len(re.findall(r"const __loonSource\d+ =", source)), 31)
        self.assertEqual(len(re.findall(r"(?m)^\s*const __loonLength\d+ = __loonSource\d+\.length;$", source)), 15)
        for cached_length in ("timelineItemsLength", "hotItemsLength", "hotStatusesLength", "asynItemsLength", "flowItemsLength", "searchItemsLength", "groupItemsLength"):
            self.assertIn(cached_length, source)
        self.assertNotRegex(source, r"for \(let __loonRead\d+ = 0, __loonLength\d+")
        self.assertNotRegex(source, r"\[[^\]\n]+\]\??\.includes\(")
        remaining = re.findall(r"\b(new[A-Za-z0-9_]*)\s*=\s*\[\s*\]", source)
        self.assertEqual(sorted(remaining), [])
        self.assertEqual(source.count(STATUS_EXTEND_MENU_COMPACTION_MARKER), 1)
        self.assertIn(VOTE_INFO_NESTED_REFERENCE_CACHE_MARKER, source)
        self.assertIn("const pageInfo = hasCachedPageInfo ? cachedPageInfo : item?.page_info;", source)
        self.assertIn("const mediaInfo = pageInfo?.media_info;", source)
        self.assertIn("const voteInfo = mediaInfo?.vote_info;", source)
        self.assertNotIn("item?.page_info?.media_info?.vote_info", source)
        self.assertIn('compactWeiboInPlace(obj.elements, "publisher")', source)
        self.assertIn('compactWeiboInPlace(obj.user_list, "directMessages")', source)
        self.assertIn('compactWeiboInPlace(pageCards, "pageCards", pageCardsLength)', source)
        self.assertNotIn("obj.elements = obj.elements.filter(", source)
        self.assertNotIn("obj.user_list = obj.user_list.filter(", source)
        self.assertNotIn("obj.channelInfo.channel_list = obj.channelInfo.channel_list.filter(", source)

    def test_status_extend_menu_config_is_allocated_only_on_its_route(self):
        source = SCRIPT.read_text(encoding="utf-8")
        marker = "// loon-change: Weibo lazy status-extend menu config v1"
        self.assertEqual(source.count(marker), 1)
        start = '  } else if (url.includes("/2/statuses/extend")) {'
        end = '  } else if (url.includes("/2/statuses/show")) {'
        block = source[source.index(start):source.index(end, source.index(start) + len(start))]
        self.assertIn("const itemMenusConfig = {", block)
        self.assertIn("const add = itemMenusConfig[type];", block)
        self.assertEqual(source.count("const itemMenusConfig = {"), 1)
        self.assertEqual(optimize_source(source), source)
        damaged = source.replace(marker, "// removed lazy menu config marker", 1)
        with self.assertRaisesRegex(ValueError, "lazy menu-config marker/structure drift"):
            from optimize_weibo_rstore import optimize_lazy_menu_config
            optimize_lazy_menu_config(damaged)

    def test_status_extend_menu_compaction_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(STATUS_EXTEND_MENU_COMPACTION_MARKER), 1)
        self.assertEqual(optimize_status_extend_menu_compaction(source), source)
        for token in (
            'if (Object.prototype.hasOwnProperty.call(obj, "bubble_guide_data")) {',
            'if (Object.prototype.hasOwnProperty.call(obj, "source_tag_struct")) {',
            "const customActions = obj?.custom_action_list;",
            "const customActionsLength = customActions?.length || 0;",
            "const action = customActions[actionRead];",
            "priorityActions.push(action);",
            "if (actionWrite !== actionRead) customActions[actionWrite] = action;",
            "else if (actionWrite !== customActionsLength) {",
            "customActions.length = actionWrite;",
            "if (combinedLength !== customActionsLength) customActions.length = combinedLength;",
            "priorityActions[priorityLength - priorityIndex - 1]",
        ):
            self.assertIn(token, source)
        self.assertNotIn("customActions[actionWrite++] = action;", source)
        self.assertNotIn("item.forEach((i) => {", source)
        self.assertNotIn("let newActions = [];", source)
        self.assertNotIn("obj.custom_action_list = newActions;", source)
        damaged = source.replace("customActions.length = actionWrite;", "customActions.length = 0;", 1)
        with self.assertRaisesRegex(ValueError, "menu-compaction structure drift"):
            optimize_status_extend_menu_compaction(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo runtime regression tests")
    def test_status_extend_deletions_and_menu_order_are_preserved_in_place(self):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const startText = '  } else if (url.includes("/2/statuses/extend")) {';
const endText = '  } else if (url.includes("/2/statuses/show")) {';
const start = source.indexOf(startText);
const end = source.indexOf(endText, start);
if (start < 0 || end < 0) throw new Error("cannot extract /2/statuses/extend route");
const route = source.slice(start + startText.length, end);
const originalActions = payload.body.custom_action_list;
const expected = [];
for (const action of originalActions) {
  const type = action.type;
  const add = payload.config[type];
  if (type === "mblog_menus_copy_url") expected.unshift(action);
  else if (add) expected.push(action);
}
const context = {
  obj: payload.body,
  modified: true,
  itemMenusConfig: payload.config
};
vm.runInNewContext("if (true) {\n" + route + "\n}", context, { timeout: 5000 });
const removedKeys = payload.keys.filter(key => Object.prototype.hasOwnProperty.call(context.obj, key));
process.stdout.write(JSON.stringify({
  body: context.obj,
  expected,
  sameArray: context.obj.custom_action_list === originalActions,
  removedKeys,
  modified: context.modified
}));
"""
        keys = [
            "bubble_guide_data", "button_extra_info", "display_info", "extend_info",
            "floating_button", "follow_data", "head_cards", "highlight",
            "interaction_extra_info", "page_alerts", "reward_info", "source_tag_struct",
        ]
        config = {
            "mblog_menus_copy_url": True,
            "mblog_menus_follow": True,
            "mblog_menus_delete": True,
        }
        body = {key: True for key in keys}
        body.update({
            "trend": {"titles": {"title": "专区"}},
            "custom_action_list": [
                {"type": "mblog_menus_copy_url", "id": "copy-first"},
                {"type": "mblog_menus_follow", "id": "follow"},
                {"type": "unknown", "id": "drop"},
                {"type": "mblog_menus_copy_url", "id": "copy-second"},
                {"type": "mblog_menus_delete", "id": "delete"},
            ],
            "has_common_struct": True,
            "enable_comment_guide": True,
        })
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"body": body, "keys": keys, "config": config}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["body"]["custom_action_list"], result["expected"])
        self.assertEqual(
            [item["id"] for item in result["body"]["custom_action_list"]],
            ["copy-second", "copy-first", "follow", "delete"],
        )
        self.assertTrue(result["sameArray"])
        self.assertEqual(result["removedKeys"], [])
        self.assertNotIn("trend", result["body"])
        self.assertFalse(result["body"]["has_common_struct"])
        self.assertFalse(result["body"]["enable_comment_guide"])
        self.assertTrue(result["modified"])

    def test_hot_loop_membership_uses_scalar_comparisons(self):
        source = SCRIPT.read_text(encoding="utf-8")
        marker = "// loon-change: Weibo hot-loop scalar membership v1"
        self.assertEqual(source.count(marker), 1)
        self.assertEqual(optimize_source(source), source)
        self.assertNotRegex(source, r"\[[^\]\n]+\]\??\.includes\(")
        self.assertIn("cardType === 120 || cardType === 145 || cardType === 192", source)
        self.assertIn("item?.data?.card_type === 19 || item?.data?.card_type === 118", source)
        self.assertIn("if (!(cardType === 4 || cardType === 197 || cardType === 1012))", source)



    def test_page_route_array_references_and_lengths_are_cached_once(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(PAGE_ROUTE_ARRAY_CACHE_MARKER), 1)
        self.assertEqual(optimize_page_route_array_reference_cache(source), source)
        for token in (
            "function compactWeiboInPlace(items, mode, knownLength)",
            "const length = knownLength === undefined ? items.length : knownLength;",
            "const pageCards = obj?.cards;",
            "const pageCardsLength = pageCards?.length || 0;",
            "const firstPageCard = pageCards[0];",
            "const pageCardGroup = firstPageCard?.card_group;",
            "const pageCardGroupLength = pageCardGroup?.length || 0;",
            'compactWeiboInPlace(pageCardGroup, "pageCardGroup", pageCardGroupLength);',
            'compactWeiboInPlace(pageCards, "pageCards", pageCardsLength);',
            "const topicCardGroup = obj?.card_group;",
            "const topicCardGroupLength = topicCardGroup?.length || 0;",
            'compactWeiboInPlace(topicCardGroup, "topicCardGroup", topicCardGroupLength);',
        ):
            self.assertIn(token, source)
        # The length transform must accept and preserve a helper nested in the
        # route-scoped JSON branch, not only the former top-level declaration.
        nested_legacy = source.replace(
            "  function compactWeiboInPlace(items, mode, knownLength) {\n    const length = knownLength === undefined ? items.length : knownLength;",
            "  function compactWeiboInPlace(items, mode) {\n    const length = items.length;",
            1,
        )
        self.assertNotEqual(nested_legacy, source)
        migrated = optimize_page_route_array_reference_cache(nested_legacy)
        self.assertIn(
            "  function compactWeiboInPlace(items, mode, knownLength) {\n    const length = knownLength === undefined ? items.length : knownLength;",
            migrated,
        )
        self.assertEqual(optimize_page_route_array_reference_cache(migrated), migrated)

        damaged = source.replace("const pageCardsLength = pageCards?.length || 0;", "const pageCardsLength = 0;", 1)
        with self.assertRaisesRegex(ValueError, "array-cache marker/structure drift"):
            optimize_page_route_array_reference_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo runtime regression tests")
    def test_page_route_array_reference_and_length_getters_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const helperStart=source.indexOf("function compactWeiboInPlace(");
const helperEnd=source.indexOf("\n  let obj = JSON.parse(body);",helperStart);
const routeStartText='  } else if (url.includes("/2/page")) {';
const routeEndText='  } else if (url.includes("/2/profile/container_timeline")) {';
const routeStart=source.indexOf(routeStartText),routeEnd=source.indexOf(routeEndText,routeStart);
if(helperStart<0||helperEnd<0||routeStart<0||routeEnd<0)throw new Error("cannot extract /2/page helper/route");
const helper=source.slice(helperStart,helperEnd);
const route=source.slice(routeStart+routeStartText.length,routeEnd);
let tracking=false;
const counts={"cards.ref":0,"cards.length":0,"group.ref":0,"group.length":0};
const rawCards=payload.body.cards,first=rawCards[0],rawGroup=first.card_group;
const cards=new Proxy(rawCards,{get(target,key,receiver){
  if(tracking&&key==="length"){counts["cards.length"]++;}
  return Reflect.get(target,key,receiver);
}});
const group=new Proxy(rawGroup,{get(target,key,receiver){
  if(tracking&&key==="length"){counts["group.length"]++;}
  return Reflect.get(target,key,receiver);
}});
const obj=payload.body;
Object.defineProperty(obj,"cards",{enumerable:true,configurable:true,get(){
  if(tracking){counts["cards.ref"]++;}
  return cards;
}});
Object.defineProperty(first,"card_group",{enumerable:true,configurable:true,get(){
  if(tracking){counts["group.ref"]++;}
  return group;
}});
const program=helper+"\nvar modified=true; var url=payload.url; var obj=payload.body; if(url.includes('/2/page')) {"+route+"\n}";
const context={payload};
tracking=true;
vm.runInNewContext(program,context,{timeout:5000});
tracking=false;
process.stdout.write(JSON.stringify({counts,modified:context.modified,body:context.obj}));
"""
        body = {"cards": [{"card_group": [{"itemid": "keep-group"}], "itemid": "keep-card"}]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/page?fixture=array-reads", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {
            "cards.ref": 1, "cards.length": 1,
            "group.ref": 1, "group.length": 1,
        })
        self.assertEqual(result["body"]["cards"][0]["itemid"], "keep-card")
        self.assertEqual(result["body"]["cards"][0]["card_group"][0]["itemid"], "keep-group")

    def test_page_filter_caches_repeated_itemid_property_reads(self):
        source = SCRIPT.read_text(encoding="utf-8")
        marker = "// loon-change: Weibo /2/page cached itemid reads v1"
        self.assertEqual(source.count(marker), 1)
        self.assertEqual(optimize_page_filter_cached_itemid(source), source)
        self.assertIn("const itemId = item?.itemid;", source)
        self.assertIn("const itemId = item.itemid;", source)
        self.assertEqual(source.count("i.itemid?.includes("), 0)
        self.assertEqual(source.count("c?.itemid?.includes("), 0)
        damaged = source.replace("const itemId = item.itemid;", "const cachedItemId = item.itemid;", 1)
        with self.assertRaisesRegex(ValueError, "transformed block missing"):
            optimize_page_filter_cached_itemid(damaged)

    def test_topic_group_compaction_is_in_place_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_topic_group_in_place(source), source)
        self.assertEqual(source.count(TOPIC_GROUP_MARKER), 1)
        self.assertIn("const groupItems = nestedItems;", source)
        self.assertIn("const groupLength = groupItems.length;", source)
        self.assertIn("groupItems.length = groupWrite;", source)
        self.assertNotIn("let newII = [];", source)
        self.assertNotIn("item.items = newII;", source)
        damaged = source.replace("const groupItems = nestedItems;", "const groupItems = undefined;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_topic_group_in_place(damaged)


    def test_nested_topic_group_data_references_are_cached(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_topic_group_nested_data_cache(source), source)
        self.assertEqual(source.count(TOPIC_GROUP_NESTED_DATA_MARKER), 1)
        start = '} else if (url.includes("/2/statuses/container_timeline_topic")) {'
        end = '} else if (url.includes("/2/statuses/extend")) {'
        block = source[source.index(start):source.index(end, source.index(start) + len(start))]
        self.assertIn("const nestedItems = item?.items;", block)
        self.assertIn("const nestedLength = nestedItems.length;", block)
        self.assertIn("const iiData = ii?.data;", block)
        self.assertIn("const commonStruct = iiData.common_struct;", block)
        self.assertNotIn("for (let ii of item.items)", block)
        self.assertNotIn("removeAvatar(ii?.data)", block)
        damaged_block = block.replace("const iiData = ii?.data;", "const iiData = undefined;", 1)
        damaged = source[:source.index(start)] + damaged_block + source[source.index(end, source.index(start) + len(start)):]
        with self.assertRaisesRegex(ValueError, "data-cache structure drift"):
            optimize_topic_group_nested_data_cache(damaged)

        # Other Weibo response routes may legitimately retain the same source pattern.
        unrelated = source + "\nfor (let ii of item.items) { removeAvatar(ii?.data); }\n"
        self.assertEqual(optimize_topic_group_nested_data_cache(unrelated), unrelated)


    def test_root_comment_user_reference_is_cached_once(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_root_comment_user_cache(source), source)
        self.assertEqual(source.count(ROOT_COMMENT_USER_CACHE_MARKER), 1)
        self.assertIn("const commentUser = item.user;", source)
        self.assertIn("removeAvatar(item, commentUser);", source)
        self.assertIn("const commentUserName = commentUser.name;", source)
        self.assertNotIn('item?.user?.name === "超话社区"', source)
        damaged = source.replace("const commentUser = item.user;", "const commentUser = null;", 1)
        with self.assertRaisesRegex(ValueError, "user-cache structure drift"):
            optimize_root_comment_user_cache(damaged)


    def test_search_timeline_nested_reference_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SEARCH_TIMELINE_REFERENCE_CACHE_MARKER, source)
        self.assertEqual(optimize_search_timeline_nested_reference_cache(source), source)
        for token in (
            "const searchItems = obj?.items;",
            "const searchItemsLength = searchItems?.length || 0;",
            "const itemData = item?.data;",
            "const cardData = item?.data;",
            "const cardType = cardData?.card_type;",
            "const groupItems = item?.items;",
            "const groupItemsLength = groupItems?.length || 0;",
            "const innerData = ii?.data;",
            "const innerCardType = innerData?.card_type;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const cardType = cardData?.card_type;", "const cardType = null;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_search_timeline_nested_reference_cache(damaged)

    def test_flowlist_asyn_nested_reference_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(FLOWLIST_ASYN_REFERENCE_CACHE_MARKER, source)
        self.assertEqual(optimize_flowlist_asyn_nested_reference_cache(source), source)
        for token in (
            "const asynItems = obj?.items;",
            "const asynItemsLength = asynItems?.length || 0;",
            "const itemData = item?.data;",
            "const itemId = item?.itemId;",
            "const nestedData = nestedItem?.data;",
            "const flowItems = obj?.items;",
            "const channelInfo = obj?.channelInfo;",
            "const flowChannels = channelInfo?.channels;",
            "const flowId = tab?.flowId;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const flowId = tab?.flowId;", "const flowId = null;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_flowlist_asyn_nested_reference_cache(damaged)

    def test_hot_feed_cache_markers_are_inserted_before_postconditions(self):
        optimizer = Path(__file__).with_name("optimize_weibo_rstore.py").read_text(encoding="utf-8")
        specs = (
            ("optimize_following_timeline_data_cache",
             'block = block.replace(start, start + "\\n    " + FOLLOWING_TIMELINE_DATA_CACHE_MARKER, 1)',
             "if any(token not in block for token in required):"),
            ("optimize_hot_timeline_data_cache",
             'block = block.replace(start, start + "\\n    " + HOT_TIMELINE_DATA_CACHE_MARKER, 1)',
             "if any(token not in block for token in required):"),
            ("optimize_flowlist_asyn_nested_reference_cache",
             'asyn = asyn.replace(asyn_start, asyn_start + "\\n    // loon-change: Weibo container/asyn nested reference cache v1", 1)',
             "if any(x not in asyn for x in required_asyn)"),
            ("optimize_flowlist_asyn_nested_reference_cache",
             'flow = flow.replace(flow_start, flow_start + "\\n    // loon-change: Weibo flowlist nested reference cache v1", 1)',
             "or any(x not in flow for x in required_flow)"),
            ("optimize_search_timeline_nested_reference_cache",
             'block = block.replace(start, start + "\\n      " + SEARCH_TIMELINE_REFERENCE_CACHE_MARKER, 1)',
             "if any(token not in block for token in required):"),
        )
        for function_name, marker_insertion, postcondition in specs:
            start = optimizer.index("def " + function_name + "(")
            next_def = optimizer.find("\n" + "def ", start + 1)
            block = optimizer[start: next_def if next_def >= 0 else len(optimizer)]
            insertion_index = block.index(marker_insertion)
            self.assertLess(insertion_index, block.index(postcondition, insertion_index), function_name)


    def test_hot_timeline_caches_arrays_and_item_data(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(HOT_TIMELINE_DATA_CACHE_MARKER, source)
        self.assertEqual(optimize_hot_timeline_data_cache(source), source)
        for token in (
            "const hotItemsLength = hotItems?.length || 0;",
            "const __loonLength4 = hotItemsLength;",
            "const itemData = item?.data;",
            "const hotStatusesLength = hotStatuses?.length || 0;",
            "const __loonLength3 = hotStatusesLength;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const __loonSource4 = hotItems;", "const __loonSource4 = obj.items;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_hot_timeline_data_cache(damaged)

    def test_following_timeline_caches_nested_data_references(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(FOLLOWING_TIMELINE_DATA_CACHE_MARKER, source)
        self.assertEqual(optimize_following_timeline_data_cache(source), source)
        for token in (
            "const timelineItemsLength = timelineItems?.length || 0;",
            "const __loonLength2 = timelineItemsLength;",
            "const itemData = item?.data;",
            "const itemTitle = itemData?.title;",
            "const screenNameSuffixNew = itemData?.screen_name_suffix_new;",
            "const itemUser = itemData?.user;",
            "const tagStruct = itemData?.tag_struct;",
        ):
            self.assertIn(token, source)
        start = source.index('} else if (url.includes("/2/statuses/container_timeline?") || url.includes("/2/statuses/container_timeline_unread")) {')
        end = source.index('} else if (url.includes("/2/statuses/container_timeline_topic")) {', start)
        block = source[start:end].replace("const itemData = item?.data;", "const cachedData = item?.data;", 1)
        damaged = source[:start] + block + source[end:]
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_following_timeline_data_cache(damaged)

    def test_comment_array_reference_cache_is_branch_lazy_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(COMMENT_ARRAY_REFERENCE_CACHE_MARKER, source)
        self.assertEqual(optimize_comment_array_reference_cache(source), source)
        self.assertIn("const commentDatas = obj?.datas;", source)
        self.assertIn("(rootComments = obj?.root_comments) && (rootCommentsLength = rootComments.length) > 0", source)
        self.assertIn("(replyComments = obj?.comments) && (replyCommentsLength = replyComments.length) > 0", source)
        self.assertNotIn("if (obj?.datas?.length > 0)", source)
        self.assertNotIn("else if (obj?.root_comments?.length > 0)", source)
        self.assertNotIn("else if (obj?.comments?.length > 0)", source)
        damaged = source.replace("const __loonSource30 = commentDatas;", "const __loonSource30 = obj.datas;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_comment_array_reference_cache(damaged)

    def test_comment_decoration_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_comment_decoration_single_read(source), source)
        for marker in (
            COMMENT_DECORATION_SINGLE_READ_MARKER,
            ROOT_COMMENT_DECORATION_SINGLE_READ_MARKER,
            REPLY_DECORATION_SINGLE_READ_MARKER,
            ROOT_COMMENT_BUBBLE_SINGLE_READ_MARKER,
        ):
            self.assertEqual(source.count(marker), 1)
        for token in (
            "const commentBubble = commentData?.comment_bubble;",
            "const commentBulletMessage = commentData?.comment_bullet_screens_message;",
            "const commentHotIcon = commentData?.hot_icon;",
            "const commentVipButton = commentData?.vip_button;",
            "const rootCommentBubble = item?.comment_bubble;",
            "const replyUser = item?.user;",
            "const replyComment = item?.reply_comment;",
            "const rootComment = obj?.rootComment;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const commentBubble = commentData?.comment_bubble;", "const commentBubble = null;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_comment_decoration_single_read(damaged)

    def test_remove_avatar_optimizer_ignores_following_comment_punctuation(self):
        source = REMOVE_AVATAR_HELPER_NEW + "\n\n// 移除信息流关注按钮,推广,热评\nfunction removeFeedAd(item) {}"
        optimized = optimize_remove_avatar_property_cache(source)
        self.assertIn(REMOVE_AVATAR_PROPERTY_CACHE_MARKER, optimized)
        self.assertIn("const blockCardBg = data?.block_card_bg;", optimized)
        self.assertIn("const avatarGjId = user?.avatargj_id;", optimized)
        self.assertIn("// 移除信息流关注按钮,推广,热评", optimized)
        self.assertEqual(optimize_remove_avatar_property_cache(optimized), optimized)

    def test_remove_avatar_properties_are_read_once_before_deletion(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(REMOVE_AVATAR_PROPERTY_CACHE_MARKER, source)
        self.assertEqual(optimize_remove_avatar_property_cache(source), source)
        for token in (
            "const blockCardBg = data?.block_card_bg;",
            "const buttons = data?.buttons;",
            "const cardId = data?.cardid;",
            "const icons = data?.icons;",
            "const mblogButtons = data?.mblog_buttons;",
            "const picBgNew = data?.pic_bg_new;",
            "const avatarGjId = user?.avatargj_id;",
            "const avatarExtendInfo = user?.avatar_extend_info;",
            "const userCardId = user?.cardid;",
            "const userIcons = user?.icons;",
            "const memberType = user?.mbtype;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const buttons = data?.buttons;", "const buttons = null;", 1)
        with self.assertRaisesRegex(ValueError, "single-read cache structure drift"):
            optimize_remove_avatar_property_cache(damaged)

    def test_profile_timeline_caches_nested_data_references_once(self):
        from optimize_weibo_rstore import PROFILE_TIMELINE_DATA_CACHE_MARKER, optimize_profile_timeline_data_cache
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(PROFILE_TIMELINE_DATA_CACHE_MARKER, source)
        self.assertEqual(optimize_profile_timeline_data_cache(source), source)
        start = source.index('} else if (url.includes("/2/profile/container_timeline")) {')
        end = source.index('} else if (url.includes("/2/profile/dealatt")', start)
        block = source[start:end]
        self.assertIn("const itemData = item?.data;", block)
        self.assertIn("const iiData = ii?.data;", block)
        self.assertNotIn("item?.data", block.replace("const itemData = item?.data;", ""))
        self.assertNotIn("ii?.data", block.replace("const iiData = ii?.data;", ""))
        self.assertNotIn("ii.data", block.replace("const iiData = ii?.data;", ""))
        damaged_block = block.replace("const itemData = item?.data;", "const cachedItemData = item?.data;", 1)
        damaged = source[:start] + damaged_block + source[end:]
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_profile_timeline_data_cache(damaged)

    def test_comment_loop_caches_data_reference_once_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(COMMENT_DATA_CACHE_MARKER), 1)
        self.assertEqual(optimize_comment_data_reference_cache(source), source)
        self.assertIn("const commentData = item?.data;", source)
        self.assertIn("if (!isAd(commentData))", source)
        self.assertIn("removeAvatar(commentData, commentUser);", source)
        self.assertNotIn(COMMENT_DATA_CACHE_OLD, source)
        damaged = source.replace("const commentData = item?.data;", "const cachedCommentData = item?.data;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_comment_data_reference_cache(damaged)

    def test_comment_user_reference_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_comment_user_reference_cache(source), source)
        self.assertIn(REMOVE_AVATAR_USER_CACHE_MARKER, source)
        self.assertIn(COMMENT_USER_CACHE_MARKER, source)
        self.assertIn("function removeAvatar(data, user = data?.user)", source)
        self.assertIn("removeAvatar(commentData, commentUser);", source)
        self.assertIn("const commentUserName = commentUser.name;", source)

        damaged_helper = source.replace("const avatarGjId = user?.avatargj_id;", "const avatarGjId = data?.user?.avatargj_id;", 1)
        with self.assertRaisesRegex(ValueError, "removeAvatar user-cache avatar field cache drift"):
            optimize_comment_user_reference_cache(damaged_helper)

        user_marker_index = source.index(COMMENT_USER_CACHE_MARKER)
        damaged_comment = (
            source[:user_marker_index]
            + source[user_marker_index:].replace(
                "const commentUserName = commentUser.name;",
                "const commentUserName = commentUser.username;",
                1
            )
        )
        with self.assertRaisesRegex(ValueError, "comment user-cache marker/structure drift"):
            optimize_comment_user_reference_cache(damaged_comment)

    def test_comment_cache_transform_applies_to_unoptimized_source(self):
        source = SCRIPT.read_text(encoding="utf-8")
        legacy = source.replace(COMMENT_USER_CACHE_NEW, COMMENT_USER_CACHE_OLD, 1)
        legacy = legacy.replace(COMMENT_DATA_CACHE_NEW, COMMENT_DATA_CACHE_OLD, 1)
        self.assertNotEqual(legacy, source)
        rebuilt = optimize_comment_user_reference_cache(optimize_comment_data_reference_cache(legacy))
        self.assertEqual(rebuilt, source)

    def test_old_optimized_snapshot_regains_lazy_serialization_guard(self):
        source = SCRIPT.read_text(encoding="utf-8")
        legacy = source.replace(LAZY_MARKER + "\n", "", 1)
        legacy = legacy.replace(GUARD_DECLARATION + "\n", "", 1)
        legacy = legacy.replace(HELPER, LEGACY_HELPER, 1)
        legacy = legacy.replace(
            "    " + WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER + "\n    modified = false;\n",
            "",
            1,
        )
        legacy = legacy.replace(
            "              if (groupWrite !== groupLength) {\n                groupItems.length = groupWrite;\n                modified = true;\n              }",
            "              groupItems.length = groupWrite;",
            1,
        )
        legacy = legacy.replace(
            '                    if (itemData?.hotwords) {\n                      // 删除热搜词\n                      modified = true;\n                      itemData.hotwords = [{word: "搜索超话"}];\n                    }',
            '                    if (itemData?.hotwords) {\n                      // 删除热搜词\n                      itemData.hotwords = [{word: "搜索超话"}];\n                    }',
            1,
        )
        legacy = legacy.replace(
            "      if (__loonWrite1 !== __loonLength1) {\n        __loonSource1.length = __loonWrite1;\n        modified = true;\n      }",
            "      __loonSource1.length = __loonWrite1;\n      if (__loonWrite1 !== __loonLength1) modified = true;",
            1,
        )
        legacy = re.sub(r"(?m)^([ \t]*)if \(__loonWrite\d+ !== __loonLength\d+\) modified = true;\n", "", legacy)
        legacy = re.sub(r"(?m)^([ \t]*)modified = true;\n([ \t]*delete .+;)$", r"\2", legacy)
        legacy = legacy.replace("$done(modified ? {body: JSON.stringify(obj)} : {});", "$done({body: JSON.stringify(obj)});", 1)
        rebuilt = optimize_source(legacy)
        self.assertIn(LAZY_MARKER, rebuilt)
        self.assertIn(COMMENT_DATA_CACHE_MARKER, rebuilt)
        self.assertIn(GUARD_DECLARATION, rebuilt)
        self.assertIn("delete commentData.comment_bubble;", rebuilt)
        self.assertEqual(optimize_source(rebuilt), rebuilt)

    def test_exactly_ten_live_rstore_triggers_are_routed_to_local_script(self):
        plugin = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        self.assertEqual(plugin.count(REMOTE), 0)
        self.assertEqual(plugin.count(LOCAL), 10)
        routed = rewrite_plugin(plugin)
        self.assertEqual(routed.count(LOCAL), 10)
        self.assertNotIn(REMOTE, routed)
        self.assertEqual(rewrite_plugin(routed), routed)

    def test_trigger_count_drift_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "expected 10"):
            rewrite_plugin("[Script]\nhttp-response ^https://example.invalid script-path=" + REMOTE + "\n")



class WeiboProfileMeArrayCacheOptimizerTests(unittest.TestCase):

    def test_profile_statuses_tab_array_cache_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER,
            optimize_profile_statuses_tab_array_cache,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER, source)
        self.assertEqual(optimize_profile_statuses_tab_array_cache(source), source)
        for token in (
            "const profileStatusCards = obj?.cards;",
            "const profileStatusCardsLength = profileStatusCards?.length || 0;",
            "const cardGroup = card?.card_group;",
            "const cardGroupLength = cardGroup?.length || 0;",
            "const groupMblog = group?.mblog;",
            "const cardMblog = card?.mblog;",
            "removeAvatar(groupMblog);",
            "removeVoteInfo(cardMblog);",
        ):
            self.assertIn(token, source)
        start = '} else if (url.includes("/2/profile/statuses/tab")) {'
        end = '} else if (url.includes("/2/profile/userinfo")) {'
        left = source.index(start)
        right = source.index(end, left + len(start))
        block = source[left:right]
        self.assertEqual(block.count("const cardGroupLength = cardGroup?.length || 0;"), 1)
        damaged_block = block.replace(
            "const cardGroupLength = cardGroup?.length || 0;",
            "const cardGroupLength = 0;", 1
        )
        damaged = source[:left] + damaged_block + source[right:]
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_profile_statuses_tab_array_cache(damaged)


    def test_profile_me_array_cache_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            PROFILE_ME_ARRAY_CACHE_MARKER,
            optimize_profile_me_array_cache,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(PROFILE_ME_ARRAY_CACHE_MARKER, source)
        self.assertEqual(optimize_profile_me_array_cache(source), source)
        for token in (
            "const profileMeItems = obj?.items;",
            "const profileMeItemsLength = profileMeItems?.length || 0;",
            "const mineItems = item?.items;",
            "const mineItemsLength = mineItems?.length || 0;",
            "const topItems = item?.items;",
            "const topItemsLength = topItems?.length || 0;",
            "topItems.length = topItemsWrite;",
        ):
            self.assertIn(token, source)
        damaged = source.replace(
            "const mineItemsLength = mineItems?.length || 0;",
            "const mineItemsLength = 0;", 1
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_profile_me_array_cache(damaged)


    def test_cardlist_array_reference_length_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(CARDLIST_ARRAY_CACHE_MARKER), 1)
        self.assertEqual(optimize_cardlist_array_reference_length_cache(source), source)
        self.assertEqual(optimize_source(source), source)
        for token in (
            "const cardlistCards = obj?.cards;",
            "const cardlistCardsLength = cardlistCards?.length || 0;",
            "const __loonSource32 = cardlistCards;",
            "const __loonLength32 = cardlistCardsLength;",
            "const cardGroup = card?.card_group;",
            "const cardGroupLength = cardGroup?.length || 0;",
            "const __loonSource31 = cardGroup;",
            "const __loonLength31 = cardGroupLength;",
            "if (__loonWrite31 !== __loonLength31) {",
            "if (__loonWrite32 !== __loonLength32) {",
            "modified = true;",
        ):
            self.assertIn(token, source)
        self.assertEqual(source.count("__loonSource31.length = __loonWrite31;"), 1)
        self.assertEqual(source.count("__loonSource32.length = __loonWrite32;"), 1)
        damaged = source.replace(
            "const cardlistCardsLength = cardlistCards?.length || 0;",
            "const cardlistCardsLength = 0;", 1
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_cardlist_array_reference_length_cache(damaged)




@unittest.skipUnless(NODE, "Node.js is required for Weibo runtime regression tests")
class RStoreWeiboRuntimeTests(unittest.TestCase):
    def run_script(self, url, body):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
let doneResult;
let parseCount = 0, stringifyCount = 0;
const nativeParse = JSON.parse.bind(JSON);
const nativeStringify = JSON.stringify.bind(JSON);
const trackedJSON = {
  parse(value) { parseCount++; return nativeParse(value); },
  stringify(value) { stringifyCount++; return nativeStringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: {url: payload.url},
  $response: {body: JSON.stringify(payload.body)},
  $done(value) { doneResult = value; },
  console: {log() {}, warn() {}, error() {}}
};
vm.runInNewContext(source, context, {timeout: 5000});
process.stdout.write(JSON.stringify({doneResult, parseCount, stringifyCount}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": url, "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        if completed.returncode:
            raise AssertionError(
                "Node VM failed (exit %s):\\n%s\\nstdout:\\n%s"
                % (completed.returncode, completed.stderr, completed.stdout)
            )
        return json.loads(completed.stdout)


    def test_cardlist_array_references_and_lengths_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const counts={"cards.ref":0,"cards.length":0,"card_group.ref":0,"card_group.length":0};
function trackedArray(array,label){
  return new Proxy(array,{get(target,key,receiver){
    if(tracking&&key==="length")counts[label+".length"]++;
    return Reflect.get(target,key,receiver);
  }});
}
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const cards=parsed.cards;
    const firstCard=cards[0];
    const groups=firstCard.card_group;
    const cardsProxy=trackedArray(cards,"cards");
    const groupsProxy=trackedArray(groups,"card_group");
    Object.defineProperty(parsed,"cards",{configurable:true,get(){
      if(tracking)counts["cards.ref"]++;
      return cardsProxy;
    }});
    Object.defineProperty(firstCard,"card_group",{configurable:true,get(){
      if(tracking)counts["card_group.ref"]++;
      return groupsProxy;
    }});
    tracking=true;
    return parsed;
  },
  stringify(value){return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,
  $request:{url:payload.url},
  $response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        body = {"cards": [{"card_group": [{"card_type": 1}]}]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/cardlist?fixture=array-reads", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        if completed.returncode:
            raise AssertionError(completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {
            "cards.ref": 1, "cards.length": 1,
            "card_group.ref": 1, "card_group.length": 1,
        })
        self.assertEqual(result["doneResult"], {})


    def test_search_timeline_caches_data_and_group_references_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const wrap=(target,key,label)=>{
  let current=target[key];counts[label]=0;
  Object.defineProperty(target,key,{enumerable:true,configurable:true,
    get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
};
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const items=parsed.items;
    const itemsProxy=new Proxy(items,{get(target,key,receiver){
      if(tracking&&key==="length")counts["items.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    parsed.items=itemsProxy;counts["items.length"]=0;
    const feed=itemsProxy[0],card=itemsProxy[1],group=itemsProxy[2],cell=itemsProxy[3];
    wrap(parsed,"items","response.items");
    wrap(feed,"category","feed.category");
    wrap(card,"category","card.category");
    wrap(group,"category","group.category");
    wrap(cell,"category","cell.category");
    wrap(feed,"data","feed.data");
    wrap(card,"data","card.data");
    wrap(group,"items","group.items");
    const groupItems=group.items;
    const groupProxy=new Proxy(groupItems,{get(target,key,receiver){
      if(tracking&&key==="length")counts["group.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    group.items=groupProxy;counts["group.length"]=0;
    wrap(groupItems[0],"data","inner0.data");
    wrap(groupItems[1],"data","inner1.data");
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
""";
        body = {"items": [
            {"category": "feed", "data": {"id": "feed-kept", "mblogtypename": "普通微博"}},
            {"category": "card", "data": {"id": "card-kept", "card_type": 55, "cate_id": "misc"}},
            {"category": "group", "items": [
                {"data": {"card_type": 118, "id": "drop-inner"}},
                {"data": {"card_type": 1, "id": "keep-inner"}}
            ]},
            {"category": "cell", "data": {"id": "divider"}}
        ]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/search/container_timeline?fixture=ref-cache", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {
            "items.length": 1, "response.items": 1, "feed.category": 1, "card.category": 1,
            "group.category": 1, "cell.category": 1, "feed.data": 1, "card.data": 1,
            "group.items": 1, "group.length": 1, "inner0.data": 1, "inner1.data": 1
        })
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(
            [x["data"]["id"] for x in output["items"] if x["category"] in ("feed", "card")],
            ["feed-kept", "card-kept"]
        )
        self.assertEqual([x["data"]["id"] for x in output["items"][2]["items"]], ["keep-inner"])

    def test_flowlist_and_container_asyn_cache_nested_array_and_data_references(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const wrap=(target,key,label)=>{
  let current=target[key];counts[label]=0;
  Object.defineProperty(target,key,{enumerable:true,configurable:true,
    get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
};
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    if(payload.case==="asyn"){
      const items=parsed.items;
      const itemsProxy=new Proxy(items,{get(target,key,receiver){
        if(tracking&&key==="length")counts["items.length"]++;
        return Reflect.get(target,key,receiver);
      }});
      parsed.items=itemsProxy;counts["items.length"]=0;
      const card=itemsProxy[0],nested=card.items;
      counts["nested.length"]=0;
      const nestedProxy=new Proxy(nested,{get(target,key,receiver){
        if(tracking&&key==="length")counts["nested.length"]++;
        return Reflect.get(target,key,receiver);
      }});
      wrap(parsed,"items","response.items");
      wrap(card,"itemId","item.itemId");
      wrap(card,"items","item.items");
      card.items=nestedProxy;
      wrap(nested[0],"data","nested.data");
    } else {
      const items=parsed.items;
      const itemsProxy=new Proxy(items,{get(target,key,receiver){
        if(tracking&&key==="length")counts["items.length"]++;
        return Reflect.get(target,key,receiver);
      }});
      parsed.items=itemsProxy;counts["items.length"]=0;
      const card=itemsProxy[0],nested=card.items;
      counts["nested.length"]=0;
      const nestedProxy=new Proxy(nested,{get(target,key,receiver){
        if(tracking&&key==="length")counts["nested.length"]++;
        return Reflect.get(target,key,receiver);
      }});
      wrap(parsed,"items","response.items");
      wrap(card,"items","item.items");
      card.items=nestedProxy;
      wrap(nested[0],"data","nested.data");
      const channelInfo=parsed.channelInfo,channels=channelInfo.channels;
      const channelsProxy=new Proxy(channels,{get(target,key,receiver){
        if(tracking&&key==="length")counts["channels.length"]++;
        return Reflect.get(target,key,receiver);
      }});
      wrap(parsed,"channelInfo","response.channelInfo");
      wrap(channelInfo,"channels","channelInfo.channels");
      channelInfo.channels=channelsProxy;
      for(let index=0;index<channels.length;index++)wrap(channels[index],"flowId","tab"+index+".flowId");
      counts["channels.length"]=0;
    }
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
""";
        cases = [
            ("asyn", "https://api.weibo.cn/2/container/asyn?fixture=cache",
             {"items": [{"itemId": "normal-card", "data": {}, "items": [{"data": {
                 "buttons": [{"type": "follow"}], "page_info": {"media_info": {"vote_info": {"id": 1}}}
             }}]}, {"itemId": "infeed_may_interest_in_1", "items": []}]},
             {"response.items": 1, "items.length": 1, "item.itemId": 1, "item.items": 1, "nested.length": 1, "nested.data": 1}),
            ("flow", "https://api.weibo.cn/2/flowlist?fixture=cache",
             {"items": [{"items": [{"data": {
                 "buttons": [{"type": "follow"}], "page_info": {"media_info": {"vote_info": {"id": 1}}}
             }}]}],
              "channelInfo": {"channels": [
                  {"flowId": "normal"}, {"flowId": "x_selfrecomm"}, {"flowId": "x_chaohua"}
              ]}},
             {"response.items": 1, "items.length": 1, "item.items": 1, "nested.length": 1, "nested.data": 1,
              "response.channelInfo": 1, "channelInfo.channels": 1, "channels.length": 1,
              "tab0.flowId": 1, "tab1.flowId": 1, "tab2.flowId": 1}),
        ]
        for case_name, url, body, expected in cases:
            completed = subprocess.run(
                [NODE, "-e", runner, str(SCRIPT)],
                input=json.dumps({"case": case_name, "url": url, "body": body}),
                capture_output=True, text=True, check=False, timeout=10
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(completed.stdout)
            self.assertEqual(result["counts"], expected)
            output = json.loads(result["doneResult"]["body"])
            self.assertNotIn("buttons", output["items"][0]["items"][0]["data"])
            self.assertNotIn("vote_info", output["items"][0]["items"][0]["data"]["page_info"]["media_info"])
            if case_name == "flow":
                self.assertEqual([x["flowId"] for x in output["channelInfo"]["channels"]], ["normal"])

    def test_cardlist_mblog_references_are_cached_once_and_optimizer_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(CARDLIST_MBLOG_REFERENCE_CACHE_MARKER), 1)
        self.assertEqual(optimize_cardlist_mblog_reference_cache(source), source)
        self.assertEqual(optimize_source(source), source)
        start = source.index('  if (url.includes("/2/cardlist")) {')
        end = source.index('  } else if (url.includes("/2/checkin/show")) {', start)
        block = source[start:end]
        for token in (
            "const groupMblog = group?.mblog;",
            "removeAvatar(groupMblog);",
            "const cardMblog = card?.mblog;",
            "removeAvatar(cardMblog);",
        ):
            self.assertIn(token, block)
        for token in ("if (group?.mblog)", "removeAvatar(group?.mblog)", "if (card?.mblog)", "removeAvatar(card?.mblog)"):
            self.assertNotIn(token, block)
        damaged = source.replace("const groupMblog = group?.mblog;", "const groupMblog = null;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_cardlist_mblog_reference_cache(damaged)

    def test_cardlist_nested_arrays_compact_in_place_without_changing_order(self):
        body = {"cards": [
            {"card_group": [
                {"card_type": 120},
                {"card_type": 1, "mblog": {"buttons": [{"type": "follow"}]}}
            ]},
            {"card_type": 17},
            {"card_type": 2, "mblog": {"buttons": [{"type": "follow"}]}}
        ]}
        result = self.run_script("https://api.weibo.cn/2/cardlist?containerid=fixture", body)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(len(output["cards"]), 2)
        self.assertEqual([g["card_type"] for g in output["cards"][0]["card_group"]], [1])
        self.assertNotIn("buttons", output["cards"][0]["card_group"][0]["mblog"])
        self.assertNotIn("buttons", output["cards"][1]["mblog"])
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)


    def test_search_page_filters_preserve_order_and_ads_semantics(self):
        body = {"cards": [
            {"itemid": "keep-group", "card_group": [
                {"itemid": "normal"},
                {"itemid": "t:51:banner"},
                {"actionlog": {"ext": "ads_word"}, "itemid": "normal-2"},
                {"itemid": "ads_word"}
            ]},
            {"itemid": "feed_-_invite:1"},
            {"itemid": "infeed_friends_recommend:1"},
            {"itemid": "infeed_may_interest_in:1"},
            {"itemid": "infeed_pagemanual3:1"},
            {"itemid": "infeed_weibo_mall:1"},
            {"itemid": "normal-card", "mblog": {"mblogtypename": "广告"}},
            {"itemid": "keep-1"},
            {"itemid": "keep-2"}
        ]}
        result = self.run_script("https://api.weibo.cn/2/page?containerid=fixture", body)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([item["itemid"] for item in output["cards"]], ["keep-group", "keep-1", "keep-2"])
        self.assertEqual([item["itemid"] for item in output["cards"][0]["card_group"]], ["normal"])

    def test_comment_decoration_properties_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const counts=Object.create(null);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const wrap=(target,key,label)=>{
      if(!target)return;
      let current=target[key];
      Object.defineProperty(target,key,{enumerable:true,configurable:true,
        get(){if(tracking)counts[label]=(counts[label]||0)+1;return current;},set(value){current=value;}});
    };
    for(const key of ["datas","root_comments","comments"])wrap(parsed,key,"top."+key);
    if(parsed.datas)for(const entry of parsed.datas)if(entry?.data){
      for(const key of ["comment_bubble","comment_bullet_screens_message","hot_icon","vip_button"])wrap(entry.data,key,"datas."+key);
    }
    if(parsed.root_comments)for(const item of parsed.root_comments)if(item){
      for(const key of ["comment_bubble","comment_bullet_screens_message","hot_icon","vip_button"])wrap(item,key,"root."+key);
    }
    if(parsed.comments)for(const item of parsed.comments)if(item){
      if(item.user)wrap(item.user,"icons","reply.user.icons");
      if(item.reply_comment)wrap(item.reply_comment,"comment_badge","reply.comment_badge");
    }
    if(parsed.rootComment)wrap(parsed.rootComment,"comment_bubble","rootComment.comment_bubble");
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
""";
        cases = [
            ("https://api.weibo.cn/2/comments/build_comments?fixture=read-count", {"datas": [
                {"type": 1, "data": {"user": {"name": "ordinary"},
                    "comment_bubble": {"x": 1}, "comment_bullet_screens_message": {"x": 1},
                    "hot_icon": {"x": 1}, "vip_button": {"x": 1}}}
            ]}, {"top.datas", "datas.comment_bubble", "datas.comment_bullet_screens_message", "datas.hot_icon", "datas.vip_button"}),
            ("https://api.weibo.cn/2/comments/build_comments?fixture=root-read-count", {"root_comments": [
                {"user": {"name": "ordinary"}, "comment_bubble": {"x": 1},
                 "comment_bullet_screens_message": {"x": 1}, "hot_icon": {"x": 1}, "vip_button": {"x": 1}}
            ]}, {"top.datas", "top.root_comments", "root.comment_bubble", "root.comment_bullet_screens_message", "root.hot_icon", "root.vip_button"}),
            ("https://api.weibo.cn/2/comments/build_comments?fixture=reply-read-count", {"comments": [
                {"user": {"icons": [{"x": 1}]}, "reply_comment": {"comment_badge": {"x": 1}}}
            ]}, {"top.datas", "top.root_comments", "top.comments", "reply.user.icons", "reply.comment_badge"}),
            ("https://api.weibo.cn/2/comments/build_comments?fixture=root-comment-read-count", {"rootComment": {"comment_bubble": {"x": 1}}}, {"top.datas", "top.root_comments", "top.comments", "rootComment.comment_bubble"}),
        ]
        for url, body, expected_keys in cases:
            completed = subprocess.run(
                [NODE, "-e", runner, str(SCRIPT)],
                input=json.dumps({"url": url, "body": body}),
                capture_output=True, text=True, check=False, timeout=10
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(completed.stdout)
            self.assertEqual(set(result["counts"]), expected_keys)
            self.assertEqual(set(result["counts"].values()), {1})
            self.assertIn("doneResult", result)

    def test_comments_cleanup_keeps_only_allowed_items(self):
        body = {"datas": [
            {"data": {"mblogtypename": "广告"}},
            {"type": 1, "data": {
                "user": {"name": "普通用户", "icons": [{"type": "vip"}]},
                "comment_bubble": {"text": "x"},
                "comment_bullet_screens_message": {"text": "x"},
                "hot_icon": {"type": "hot"},
                "vip_button": {"text": "x"}
            }},
            {"type": 1, "data": {"user": {"name": "超话社区"}}},
            {"type": 6, "data": {"user": {"name": "普通用户"}}}
        ]}
        result = self.run_script("https://api.weibo.cn/2/comments/build_comments?flow=fixture", body)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(len(output["datas"]), 1)
        kept = output["datas"][0]["data"]
        self.assertNotIn("icons", kept["user"])
        for key in ("comment_bubble", "comment_bullet_screens_message", "hot_icon", "vip_button"):
            self.assertNotIn(key, kept)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)


    def test_remove_avatar_reads_each_decoration_property_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm");
const source=fs.readFileSync(process.argv[1],"utf8"),payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const dataKeys=["block_card_bg","buttons","cardid","icons","mblog_buttons","pic_bg_new"];
const userKeys=["avatargj_id","avatar_extend_info","cardid","icons","mbtype"];
const dataReads=Object.create(null),userReads=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    for(const entry of parsed.datas||[]){
      const data=entry?.data;
      if(!data)continue;
      const user=data.user;
      for(const key of dataKeys){
        let current=data[key];
        dataReads[key]=0;
        Object.defineProperty(data,key,{enumerable:true,configurable:true,get(){if(tracking)dataReads[key]++;return current;},set(value){current=value;}});
      }
      if(user){
        for(const key of userKeys){
          let current=user[key];
          userReads[key]=0;
          Object.defineProperty(user,key,{enumerable:true,configurable:true,get(){if(tracking)userReads[key]++;return current;},set(value){current=value;}});
        }
      }
    }
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},$done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,dataReads,userReads}));
""";
        constBody = {"datas": [{"type": 1, "data": {
            "user": {"name": "ordinary", "avatargj_id": "x", "avatar_extend_info": "x",
                     "cardid": "u", "icons": [{"type": "vip"}], "mbtype": 2},
            "block_card_bg": "x", "buttons": [{"type": "follow"}], "cardid": "d",
            "icons": [{"type": "x"}], "mblog_buttons": [{"type": "forward"}], "pic_bg_new": "x",
            "comment_bubble": {"text": "remove"}
        }}]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/comments/build_comments?fixture=remove-avatar-reads", "body": constBody}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(len(output["datas"]), 1)
        self.assertEqual(set(result["dataReads"].values()), {1})
        self.assertEqual(set(result["userReads"].values()), {1})
        for key in ("block_card_bg", "buttons", "cardid", "icons", "mblog_buttons", "pic_bg_new"):
            self.assertNotIn(key, output["datas"][0]["data"])
        for key in ("avatargj_id", "avatar_extend_info", "cardid", "icons", "mbtype"):
            self.assertNotIn(key, output["datas"][0]["data"]["user"])

    def test_comment_user_and_name_accessors_are_read_once_per_comment(self):
        runner = r"""
const fs=require("fs"),vm=require("vm");
const source=fs.readFileSync(process.argv[1],"utf8"),payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,trackReads=false,userReads=0,nameReads=0;
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    for(const entry of parsed.datas||[]){
      const data=entry?.data;
      if(!data||!data.user)continue;
      let user=data.user;
      Object.defineProperty(data,"user",{enumerable:true,configurable:true,get(){if(trackReads)userReads++;return user;},set(value){user=value;}});
      let name=user.name;
      Object.defineProperty(user,"name",{enumerable:true,configurable:true,get(){if(trackReads)nameReads++;return name;},set(value){name=value;}});
    }
    userReads=0;nameReads=0;trackReads=true;
    return parsed;
  },
  stringify(value){trackReads=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},$done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,userReads,nameReads}));
"""
        body = {"datas": [
            {"type": 1, "data": {"user": {
                "name": "普通用户", "avatargj_id": "x", "avatar_extend_info": "x",
                "cardid": "x", "icons": [{"type": "vip"}], "mbtype": 2
            }, "comment_bubble": {"text": "remove"}}},
            {"type": 1, "data": {"user": {
                "name": "超话社区", "avatargj_id": "y", "icons": [{"type": "vip"}]
            }, "text": "filtered"}}
        ]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/comments/build_comments?fixture=reads", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(len(output["datas"]), 1)
        user = output["datas"][0]["data"]["user"]
        for key in ("avatargj_id", "avatar_extend_info", "cardid", "icons", "mbtype"):
            self.assertNotIn(key, user)
        self.assertNotIn("comment_bubble", output["datas"][0]["data"])
        self.assertEqual(result["userReads"], 2)
        self.assertEqual(result["nameReads"], 2)

    def test_clean_cardlist_and_comments_skip_response_serialization(self):
        cardlist = {"cards": [
            {"card_group": [{"card_type": 1, "mblog": {"id": "keep-1"}}]},
            {"card_type": 2, "mblog": {"id": "keep-2"}}
        ]}
        result = self.run_script("https://api.weibo.cn/2/cardlist?containerid=clean", cardlist)
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

        comments = {"datas": [
            {"type": 1, "data": {"user": {"name": "普通用户"}, "text": "keep"}}
        ]}
        result = self.run_script("https://api.weibo.cn/2/comments/build_comments?flow=clean", comments)
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)

    def test_clean_checkin_skips_response_serialization(self):
        result = self.run_script("https://api.weibo.cn/2/checkin/show", {})
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["doneResult"], {})

    def test_hot_timeline_reads_top_level_arrays_and_item_data_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const wrap=(target,key,label)=>{
      let current=target[key];counts[label]=0;
      Object.defineProperty(target,key,{enumerable:true,configurable:true,
        get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
    };
    parsed.items=new Proxy(parsed.items,{get(target,key,receiver){
      if(tracking&&key==="length")counts["items.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    parsed.statuses=new Proxy(parsed.statuses,{get(target,key,receiver){
      if(tracking&&key==="length")counts["statuses.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    counts["items.length"]=0;counts["statuses.length"]=0;
    const card=parsed.items[0];
    wrap(parsed,"items","top.items");
    wrap(parsed,"statuses","top.statuses");
    wrap(card,"data","item.data");
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
""";
        body = {
            "items": [{"category": "feed", "data": {
                "mblogtypename": "普通微博",
                "common_struct": {"type": "shop"},
                "comment_summary": {"text": "summary"},
                "semantic_brand_params": {"brand": "brand"},
                "page_info": {"media_info": {"vote_info": {"id": 1}}}
            }}],
            "statuses": [{"id": "status-1", "mblogtypename": "普通微博"}]
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/statuses/container_timeline_hot?fixture=ref-cache", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(
            set(result["counts"]),
            {"top.items", "items.length", "item.data", "top.statuses", "statuses.length"}
        )
        self.assertEqual(set(result["counts"].values()), {1})
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([item["id"] for item in output["statuses"]], ["status-1"])
        data = output["items"][0]["data"]
        self.assertNotIn("common_struct", data)
        self.assertNotIn("comment_summary", data)
        self.assertNotIn("semantic_brand_params", data)
        self.assertNotIn("vote_info", data["page_info"]["media_info"])

    def test_following_timeline_reads_each_nested_hot_reference_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const wrap=(target,key,label)=>{
      let current=target[key];counts[label]=0;
      Object.defineProperty(target,key,{enumerable:true,configurable:true,
        get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
    };
    parsed.items=new Proxy(parsed.items,{get(target,key,receiver){
      if(tracking&&key==="length")counts["items.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    counts["items.length"]=0;
    const card=parsed.items[0],data=card.data;
    wrap(parsed,"items","top.items");
    wrap(card,"data","item.data");
    wrap(data,"title","data.title");
    wrap(data,"screen_name_suffix_new","data.screen_name_suffix_new");
    wrap(data,"user","data.user");
    wrap(data,"tag_struct","data.tag_struct");
    counts["suffix.length"]=0;
    counts["suffix[3]"]=0;
    data.screen_name_suffix_new=new Proxy(data.screen_name_suffix_new,{get(target,key,receiver){
      if(tracking&&key==="length")counts["suffix.length"]++;
      if(tracking&&key==="3")counts["suffix[3]"]++;
      return Reflect.get(target,key,receiver);
    }});
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
""";
        body = {"items": [{
            "category": "feed",
            "data": {
                "mblogtypename": "普通微博",
                "title": {"text": "普通内容", "structs": None},
                "action_button_icon_dic": {"follow": 1},
                "screen_name_suffix_new": [{}, {}, {}, {"content": "普通文案"}],
                "user": {"following": True, "unfollowing_recom_switch": 1},
                "tag_struct": [{"type": "creator"}],
                "common_struct": {"type": "shop"},
                "comment_summary": {"text": "summary"},
                "semantic_brand_params": {"brand": "brand"},
                "page_info": {"media_info": {"vote_info": {"id": 1}}}
            }
        }]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/statuses/container_timeline?fixture=ref-cache", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        expected = {
            "top.items", "items.length", "item.data", "data.title",
            "data.screen_name_suffix_new", "data.user", "data.tag_struct",
            "suffix.length", "suffix[3]"
        }
        self.assertEqual(set(result["counts"]), expected)
        self.assertEqual(result["counts"]["data.user"], 2)
        self.assertEqual(
            {count for label, count in result["counts"].items() if label != "data.user"},
            {1}
        )
        output = json.loads(result["doneResult"]["body"])
        data = output["items"][0]["data"]
        self.assertNotIn("action_button_icon_dic", data)
        self.assertEqual(data["user"]["unfollowing_recom_switch"], 0)
        self.assertEqual(data["tag_struct"], [])
        self.assertNotIn("common_struct", data)
        self.assertNotIn("comment_summary", data)
        self.assertNotIn("semantic_brand_params", data)
        self.assertNotIn("vote_info", data["page_info"]["media_info"])

    def test_hot_timeline_compaction_preserves_feed_order(self):
        body = {
            "items": [
                {"category": "feed", "data": {"id": "keep-1"}},
                {"category": "feed", "data": {"mblogtypename": "广告"}},
                {"category": "card", "data": {"id": "drop-card"}},
                {"category": "feed", "data": {"id": "keep-2"}}
            ],
            "statuses": [
                {"id": "drop-ad", "mblogtypename": "广告"},
                {"id": "keep-status"}
            ],
            "ad": {"x": 1},
            "trends": [{"x": 1}]
        }
        result = self.run_script("https://api.weibo.cn/2/statuses/container_timeline_hot?refresh=1", body)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x["data"].get("id") for x in output["items"]], ["keep-1", "keep-2"])
        self.assertEqual([x["id"] for x in output["statuses"]], ["keep-status"])
        self.assertNotIn("ad", output)
        self.assertNotIn("trends", output)

    def test_topic_group_top_items_compact_in_place_preserving_order_and_hotwords(self):
        body = {"items": [{
            "category": "group",
            "itemId": None,
            "items": [
                {"data": {"itemid": "mine_topics_1", "buttons": [{"type": "follow"}]}},
                {"data": {"itemid": "tab_search_input", "hotwords": [{"word": "old"}], "icons": [{"type": "x"}]}},
                {"data": {"itemid": "poiRankList"}},
                {"data": {"itemid": "unwanted_recommend"}},
                {"data": {"title": "no itemid", "buttons": [{"type": "follow"}]}},
                {"title": "missing data"}
            ]
        }]}
        result = self.run_script("https://api.weibo.cn/2/statuses/container_timeline_topic?fixture=1", body)
        output = json.loads(result["doneResult"]["body"])
        kept = output["items"][0]["items"]
        self.assertEqual(len(kept), 5)
        self.assertEqual([x.get("data", {}).get("itemid") for x in kept[:3]],
                         ["mine_topics_1", "tab_search_input", "poiRankList"])
        self.assertEqual(kept[1]["data"]["hotwords"], [{"word": "搜索超话"}])
        self.assertNotIn("buttons", kept[0]["data"])
        self.assertNotIn("icons", kept[1]["data"])
        self.assertEqual(kept[3]["data"]["title"], "no itemid")
        self.assertEqual(kept[4]["title"], "missing data")

    def test_search_page_filters_ads_in_place(self):
        body = {"cards": [
            {"itemid": "normal", "card_group": [
                {"itemid": "normal-group"},
                {"itemid": "t:51-sponsored"},
                {"actionlog": {"ext": "ads_word"}}
            ]},
            {"itemid": "infeed_friends_recommend"},
            {"itemid": "feed_-_invite"},
            {"itemid": "keep-2"}
        ]}
        result = self.run_script("https://api.weibo.cn/2/page?containerid=fixture", body)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([x["itemid"] for x in output["cards"]], ["normal", "keep-2"])
        self.assertEqual([x["itemid"] for x in output["cards"][0]["card_group"]], ["normal-group"])

    def test_profile_hot_property_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(PROFILE_TIMELINE_PROPERTY_CACHE_MARKER, source)
        self.assertEqual(optimize_profile_timeline_property_cache(source), source)
        for token in (
            "const profileItems = obj?.items;",
            "const profileItemsLength = profileItems?.length || 0;",
            "const itemCategory = item?.category;",
            "const groupItems = item?.items;",
            "const groupItemsLength = groupItems?.length || 0;",
            "const iiCategory = ii?.category;",
            "const iiCardType = iiData?.card_type;",
            "const itemHeaderData = itemHeader?.data;",
            "const itemTitle = itemData?.title;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const groupItemsLength = groupItems?.length || 0;",
                                "const groupItemsLength = 0;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_profile_timeline_property_cache(damaged)

    def test_profile_hot_property_getters_and_array_lengths_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const wrap=(target,key,label)=>{
      let current=target[key];counts[label]=0;
      Object.defineProperty(target,key,{enumerable:true,configurable:true,
        get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
    };
    const proxyArray=(array,label)=>{
      return new Proxy(array,{get(target,key,receiver){
        if(tracking&&key==="length")counts[label+".length"]=(counts[label+".length"]||0)+1;
        return Reflect.get(target,key,receiver);
      }});
    };
    const group=parsed.items[0],header=group.header,headerData=header.data;
    const feed=group.items[0],card=group.items[1],feedData=feed.data,cardData=card.data;
    wrap(parsed,"items","profile.items");
    const profileItems=proxyArray(parsed.items,"profile.items");counts["profile.items.ref"]=0;
    Object.defineProperty(parsed,"items",{enumerable:true,configurable:true,get(){if(tracking)counts["profile.items.ref"]++;return profileItems;}});
    wrap(group,"data","group.data");wrap(group,"category","group.category");
    wrap(group,"header","group.header");wrap(header,"data","group.header.data");wrap(headerData,"icon","group.header.icon");
    wrap(group,"itemId","group.itemId");wrap(group,"profile_type_id","group.profile_type_id");
    wrap(group,"items","group.items");
    const groupItems=proxyArray(group.items,"group.items");counts["group.items.ref"]=0;
    Object.defineProperty(group,"items",{enumerable:true,configurable:true,get(){if(tracking)counts["group.items.ref"]++;return groupItems;}});
    for(const [item,label,data] of [[feed,"feed",feedData],[card,"card",cardData]]){
      wrap(item,"category",label+".category");wrap(item,"data",label+".data");
    }
    wrap(feedData,"enable_comment_guide","feed.enable_comment_guide");
    wrap(feedData,"block_card_bg","feed.block_card_bg");
    wrap(feedData,"retweeted_status","feed.retweeted_status");
    wrap(cardData,"card_type","card.card_type");wrap(cardData,"rightImage","card.rightImage");
    wrap(cardData,"backgroundImage","card.backgroundImage");
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        body = {"items": [{
            "category": "group", "data": {}, "header": {"data": {"icon": "remove"}},
            "itemId": "ordinary", "profile_type_id": "regular",
            "items": [
                {"category": "feed", "data": {"enable_comment_guide": True, "block_card_bg": "x", "retweeted_status": {"user": {}}, "source": "normal",
                                                 "title": {"text": "热门", "structs": []}}},
                {"category": "card", "data": {"card_type": 1, "rightImage": "x", "backgroundImage": "y"}}
            ]
        }]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/profile/container_timeline?fixture=cache",
                              "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        output = json.loads(result["doneResult"]["body"])
        counts = result["counts"]
        for key in ("profile.items.ref", "profile.items.length", "group.category", "group.data",
                    "group.header", "group.header.data", "group.header.icon", "group.itemId",
                    "group.profile_type_id", "group.items.ref", "group.items.length",
                    "feed.category", "feed.data", "card.category", "card.data",
                    "feed.enable_comment_guide", "feed.block_card_bg", "feed.retweeted_status",
                    "card.card_type", "card.rightImage", "card.backgroundImage"):
            self.assertEqual(counts.get(key), 1, key)
        self.assertEqual(len(output["items"][0]["items"]), 2)
        self.assertNotIn("icon", output["items"][0]["header"]["data"])
        self.assertNotIn("rightImage", output["items"][0]["items"][1]["data"])
        self.assertNotIn("backgroundImage", output["items"][0]["items"][1]["data"])
        self.assertFalse(output["items"][0]["items"][0]["data"]["enable_comment_guide"])



    def test_profile_statuses_tab_arrays_and_mblog_references_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const proxyArray=(array,label)=>{
  counts[label+".ref"]=0;counts[label+".length"]=0;
  return new Proxy(array,{get(target,key,receiver){
    if(tracking&&key==="length")counts[label+".length"]++;
    return Reflect.get(target,key,receiver);
  }});
};
const trackValue=(target,key,label,value)=>{
  counts[label]=0;
  Object.defineProperty(target,key,{enumerable:true,configurable:true,
    get(){if(tracking)counts[label]++;return value;},
    set(next){value=next;}
  });
};
const trackedJSON={
  parse(raw){
    const parsed=nativeParse(raw);
    const cardsProxy=proxyArray(parsed.cards,"cards");
    trackValue(parsed,"cards","cards.ref",cardsProxy);
    const first=parsed.cards[0],second=parsed.cards[1],third=parsed.cards[2];
    const firstGroups=proxyArray(first.card_group,"first.card_group");
    trackValue(first,"card_group","first.card_group.ref",firstGroups);
    trackValue(second,"card_group","second.card_group.ref",undefined);
    const emptyGroups=proxyArray(third.card_group,"third.card_group");
    trackValue(third,"card_group","third.card_group.ref",emptyGroups);
    for(const [group,label] of [[firstGroups[0],"removedGroup"],[firstGroups[1],"keptGroup"]]){
      trackValue(group,"mblog",label+".mblog.ref",group.mblog);
    }
    trackValue(second,"mblog","second.mblog.ref",second.mblog);
    trackValue(third,"mblog","third.mblog.ref",third.mblog);
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        cleaned_mblog = {
            "block_card_bg": "remove",
            "user": {"avatargj_id": "remove"},
            "page_info": {"media_info": {"vote_info": {"id": 1}}},
        }
        body = {
            "cards": [
                {"card_group": [
                    {"card_type": 22, "mblog": {"block_card_bg": "not visited"}},
                    {"card_type": 1, "mblog": dict(cleaned_mblog)},
                ]},
                {"mblog": dict(cleaned_mblog)},
                {"card_group": [], "mblog": dict(cleaned_mblog)},
            ],
            "cardlistInfo": {"page_type": "07"},
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/profile/statuses/tab?fixture=array-cache",
                              "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        output = json.loads(result["doneResult"]["body"])
        counts = result["counts"]
        for key in (
            "cards.ref", "cards.length",
            "first.card_group.ref", "first.card_group.length",
            "second.card_group.ref", "third.card_group.ref", "third.card_group.length",
            "keptGroup.mblog.ref", "second.mblog.ref", "third.mblog.ref",
        ):
            self.assertEqual(counts.get(key), 1, key)
        self.assertEqual(len(output["cards"]), 3)
        self.assertEqual([g["card_type"] for g in output["cards"][0]["card_group"]], [1])
        self.assertNotIn("block_card_bg", output["cards"][0]["card_group"][0]["mblog"])
        self.assertNotIn("avatargj_id", output["cards"][0]["card_group"][0]["mblog"]["user"])
        self.assertNotIn("vote_info", output["cards"][0]["card_group"][0]["mblog"]["page_info"]["media_info"])
        for card in output["cards"][1:]:
            self.assertNotIn("block_card_bg", card["mblog"])
            self.assertNotIn("avatargj_id", card["mblog"]["user"])
            self.assertNotIn("vote_info", card["mblog"]["page_info"]["media_info"])


    def test_profile_me_array_references_and_lengths_are_read_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const wrap=(target,key,label)=>{
  let current=target[key];counts[label]=0;
  Object.defineProperty(target,key,{enumerable:true,configurable:true,
    get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
};
const proxyArray=(array,label)=>{
  counts[label+".ref"]=0;
  return new Proxy(array,{get(target,key,receiver){
    if(tracking&&key==="length")counts[label+".length"]=(counts[label+".length"]||0)+1;
    return Reflect.get(target,key,receiver);
  }});
};
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value),mine=parsed.items[0],top=parsed.items[1];
    wrap(parsed,"items","profile.items");
    const profileItems=proxyArray(parsed.items,"profile.items");
    Object.defineProperty(parsed,"items",{enumerable:true,configurable:true,
      get(){if(tracking)counts["profile.items.ref"]++;return profileItems;}});
    for(const [item,label] of [[mine,"mine"],[top,"top8"]]){
      wrap(item,"items",label+".items");
      const nested=proxyArray(item.items,label+".items");
      Object.defineProperty(item,"items",{enumerable:true,configurable:true,
        get(){if(tracking)counts[label+".items.ref"]++;return nested;}});
    }
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        body = {
            "items": [
                {
                    "itemId": "profileme_mine",
                    "header": {},
                    "items": [
                        {"itemId": "ordinary"},
                        {"itemId": "mainnums_friends", "click": {"modules": [
                            {"scheme": "sinaweibo://page?containerid=231093_-_selfrecomm"}
                        ]}},
                    ],
                },
                {
                    "itemId": "100505_-_top8",
                    "items": [
                        {"itemId": "keep"},
                        {"itemId": "100505_-_album"},
                        {"itemId": "keep-too"},
                    ],
                },
                {"itemId": "100505_-_chaohua"},
                {"itemId": "remove-me"},
            ]
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/profile/me?fixture=array-cache",
                              "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        output = json.loads(result["doneResult"]["body"])
        counts = result["counts"]
        for key in ("profile.items.ref", "profile.items.length",
                    "mine.items.ref", "mine.items.length",
                    "top8.items.ref", "top8.items.length"):
            self.assertEqual(counts.get(key), 1, key)
        self.assertEqual([item["itemId"] for item in output["items"]],
                         ["profileme_mine", "100505_-_top8", "100505_-_chaohua"])
        self.assertEqual([item["itemId"] for item in output["items"][1]["items"]], ["100505_-_album"])
        self.assertIn("231093_-_selffollowed",
                      output["items"][0]["items"][1]["click"]["modules"][0]["scheme"])


    def test_shared_is_ad_cache_is_idempotent_and_preserves_all_predicates(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(IS_AD_PROPERTY_CACHE_MARKER, source)
        self.assertEqual(optimize_is_ad_property_cache(source), source)
        for data in (
            {"mblogtypename": "广告"},
            {"mblogtypename": "热推"},
            {"promotion": {"type": "native_ad"}},
            {"content_auth_info": {"content_auth_title": "广告"}},
            {"ads_material_info": {"is_ads": True}},
        ):
            result = self.run_script("https://api.weibo.cn/2/comments/build_comments?fixture=is-ad",
                                     {"datas": [{"data": data}]})
            output = json.loads(result["doneResult"]["body"])
            self.assertEqual(output["datas"], [])

    def test_shared_is_ad_nested_properties_are_read_once_on_deep_comments(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value),data=parsed.datas[0].data;
    for(const key of ["mblogtypename","promotion","content_auth_info","ads_material_info"]){
      let current=data[key];counts[key]=0;
      Object.defineProperty(data,key,{enumerable:true,configurable:true,
        get(){if(tracking)counts[key]++;return current;},set(value){current=value;}});
    }
    tracking=true;return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        body = {"datas": [{"type": 1, "data": {
            "mblogtypename": "普通内容", "promotion": {"type": "normal"},
            "content_auth_info": {"content_auth_title": ""},
            "ads_material_info": {"is_ads": False}, "user": {"name": "普通用户"}
        }}]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/comments/build_comments?fixture=is-ad-reads",
                              "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["doneResult"], {})
        for key in ("mblogtypename", "promotion", "content_auth_info", "ads_material_info"):
            self.assertEqual(result["counts"].get(key), 1, key)



    def test_profile_group_feed_does_not_call_avatar_cleanup_twice(self):
        source = SCRIPT.read_text(encoding="utf-8")
        start = source.index('} else if (url.includes("/2/profile/container_timeline")) {')
        end = source.index('} else if (url.includes("/2/profile/dealatt")', start)
        block = source[start:end]
        self.assertNotIn("removeAvatar(iiData);", block)
        self.assertEqual(block.count("removeFeedAd(iiData);"), 1)

    def test_shared_feed_cleanup_cache_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(REMOVE_FEED_AD_CACHE_MARKER, source)
        self.assertEqual(optimize_shared_feed_cleanup_cache(source), source)
        self.assertIn("const retweetedStatus = item?.retweeted_status;", source)
        self.assertNotIn("removeAvatar(item?.retweeted_status);", source)
        damaged = source.replace("const retweetedStatus = item?.retweeted_status;",
                                 "const retweetedStatus = null;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_shared_feed_cleanup_cache(damaged)

    def test_comment_status_page_info_cache_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            COMMENT_STATUS_PAGE_INFO_CACHE_MARKER,
            optimize_comment_status_page_info_cache,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(COMMENT_STATUS_PAGE_INFO_CACHE_MARKER, source)
        self.assertEqual(optimize_comment_status_page_info_cache(source), source)
        self.assertIn("const commentStatus = obj?.status;", source)
        self.assertIn("const commentStatusPageInfo = commentStatus?.page_info;", source)
        self.assertIn("removeVoteInfo(commentStatus, commentStatusPageInfo, true);", source)
        damaged = source.replace("const commentStatusPageInfo = commentStatus?.page_info;",
                                 "const commentStatusPageInfo = null;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_comment_status_page_info_cache(damaged)

    def test_comment_status_and_page_info_are_read_once_on_comment_response(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts={status:0,page_info:0};
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value),status=parsed.status;
    let currentStatus=status;
    Object.defineProperty(parsed,"status",{enumerable:true,configurable:true,
      get(){if(tracking)counts.status++;return currentStatus;},set(value){currentStatus=value;}});
    let currentPageInfo=status.page_info;
    Object.defineProperty(status,"page_info",{enumerable:true,configurable:true,
      get(){if(tracking)counts.page_info++;return currentPageInfo;},set(value){currentPageInfo=value;}});
    tracking=true;return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        body = {"status": {"page_info": {"media_info": {"vote_info": {"id": 1}}}}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/comments/build_comments?fixture=status-cache",
                              "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {"status": 1, "page_info": 1})
        output = json.loads(result["doneResult"]["body"])
        self.assertNotIn("vote_info", output["status"]["page_info"]["media_info"])


    def test_comment_adtype_single_read_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            COMMENT_ADTYPE_SINGLE_READ_MARKER,
            optimize_comment_adtype_single_read,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(COMMENT_ADTYPE_SINGLE_READ_MARKER, source)
        self.assertEqual(optimize_comment_adtype_single_read(source), source)
        self.assertIn("const commentAdType = item?.adType;", source)
        self.assertIn('commentAdType === "相关内容" || commentAdType === "相关评论" || commentAdType === "推荐"', source)
        damaged = source.replace("const commentAdType = item?.adType;", "const commentAdType = null;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_comment_adtype_single_read(damaged)

    def test_deep_comment_adtype_is_read_once_and_filtering_is_unchanged(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult,tracking=false;
const counts=[];
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    parsed.datas.forEach((entry,index)=>{
      let current=entry.adType;counts[index]=0;
      Object.defineProperty(entry,"adType",{enumerable:true,configurable:true,
        get(){if(tracking)counts[index]++;return current;},set(value){current=value;}});
    });
    tracking=true;return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={JSON:trackedJSON,$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts}));
"""
        body = {"datas": [
            {"adType": "相关内容", "data": {"user": {"name": "普通用户"}}},
            {"adType": "相关评论", "data": {"user": {"name": "普通用户"}}},
            {"adType": "推荐", "data": {"user": {"name": "普通用户"}}},
            {"adType": "普通评论", "data": {"user": {"name": "普通用户"}, "text": "保留"}}
        ]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://api.weibo.cn/2/comments/build_comments?fixture=adtype-cache",
                              "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], [1, 1, 1, 1])
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(len(output["datas"]), 1)
        self.assertEqual(output["datas"][0]["data"]["text"], "保留")



class WeiboTopicFeedItemCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_topic_feed_item_cache(source), source)
        self.assertIn(TOPIC_FEED_ITEM_CACHE_MARKER, source)
        with self.assertRaises(ValueError):
            optimize_topic_feed_item_cache(source.replace("const cardType = itemData?.card_type;", "const cardType = item?.data?.card_type;"))

    def test_topic_feed_item_semantics_are_preserved(self):
        body = {"items": [
            {"category": "feed", "data": {"id": "keep", "title": {"text": "普通内容"}}},
            {"category": "feed", "data": {"id": "drop", "mblogtypename": "广告"}},
            {"category": "card", "data": {"card_type": 4, "id": "drop-card"}},
            {"category": "card", "data": {"card_type": 1, "id": "keep-card"}},
            {"category": "group", "itemId": "keep-group", "items": [{"data": {"buttons": [{"type": "follow"}]}}]},
        ]}
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let doneResult;
const context={JSON,$request:{url:payload.url},$response:{body:JSON.stringify(payload.body)},$done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(JSON.stringify({doneResult}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url":"https://api.weibo.cn/2/statuses/container_timeline_topic?fixture=cache","body":body}),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([item.get("data", {}).get("id") for item in output["items"][:2]], ["keep", "keep-card"])
        self.assertNotIn("buttons", output["items"][2]["items"][0]["data"])

    def test_hot_item_category_data_and_card_type_getters_are_single_read(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let tracking=false,doneResult;
const counts={category:0,feedData:0,cardData:0,cardType:0};
const feedData={mblogtypename:"normal"};
const cardData={};
Object.defineProperty(cardData,"card_type",{get(){if(tracking)counts.cardType++;return 1;}});
const feed=new Proxy({},{get(target,key,receiver){if(tracking&&key==="category")counts.category++;if(tracking&&key==="data")counts.feedData++;return key==="category"?"feed":key==="data"?feedData:Reflect.get(target,key,receiver);}});
const card=new Proxy({},{get(target,key,receiver){if(tracking&&key==="category")counts.category++;if(tracking&&key==="data")counts.cardData++;return key==="category"?"card":key==="data"?cardData:Reflect.get(target,key,receiver);}});
const response={items:[feed,card]};
const trackedJSON={parse(value){if(value==="__topic_fixture__"){tracking=true;return response;}return nativeParse(value);},stringify(value){return nativeStringify(value);}};
const context={JSON:trackedJSON,$request:{url:"https://api.weibo.cn/2/statuses/container_timeline_topic?fixture=proxy"},$response:{body:"__topic_fixture__"},$done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(JSON.stringify({counts,doneResult}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({}),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {"category": 2, "feedData": 1, "cardData": 1, "cardType": 1})

class WeiboPreloadArrayReferenceCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            WEIBO_PRELOAD_ARRAY_CACHE_MARKER,
            optimize_preload_array_reference_cache,
            optimize_source,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(WEIBO_PRELOAD_ARRAY_CACHE_MARKER, source)
        self.assertEqual(optimize_preload_array_reference_cache(source), source)
        self.assertEqual(optimize_source(source), source)
        damaged = source.replace(
            "const appIconItemsLength = Array.isArray(appIconItems) ? appIconItems.length : 0;",
            "const appIconItemsLength = 0;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_preload_array_reference_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo preload-array cache tests")
    def test_preload_routes_read_each_array_length_once_and_preserve_mutations(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
function run(kind,url,body){
  let doneResult,tracking=false,extraCreatives=null;
  const counts={list:0,ads:0,creatives:0,cachedAds:0,iterator:0};
  const trackedArray=(array,name)=>new Proxy(array,{
    get(target,key,receiver){
      if(tracking&&key==="length")counts[name]++;
      if(key===Symbol.iterator){counts.iterator++;throw new Error("array iterator used on preload hot path");}
      return Reflect.get(target,key,receiver);
    }
  });
  const trackedJSON={
    parse(raw){
      const parsed=nativeParse(raw);
      if(kind==="appIcon") parsed.data.list=trackedArray(parsed.data.list,"list");
      if(kind==="preload"){
        const ads=trackedArray(parsed.ads,"ads");
        extraCreatives=trackedArray([{start_time:1,end_time:2,daily_display_cnt:0,display_duration:3}],"creatives");
        ads.creatives=extraCreatives;
        parsed.ads=ads;
      }
      if(kind==="cached") parsed.cached_ad.ads=trackedArray(parsed.cached_ad.ads,"cachedAds");
      tracking=true;
      return parsed;
    },
    stringify(value){tracking=false;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url},
    $response:{body:nativeStringify(body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.createContext(context);
  vm.runInContext(source,context,{timeout:5000});
  const output=doneResult&&typeof doneResult.body==="string"?nativeParse(doneResult.body):body;
  const creativeState=extraCreatives?{
    start_time:extraCreatives[0].start_time,
    end_time:extraCreatives[0].end_time,
    daily_display_cnt:extraCreatives[0].daily_display_cnt,
    display_duration:extraCreatives[0].display_duration
  }:null;
  return {counts,doneResult,output,creativeState};
}
process.stdout.write(nativeStringify({
  appIcon:run("appIcon","https://api.weibo.cn/aj/appicon/list",{data:{list:[{cardType:1},{cardType:0},{cardType:7}]}}),
  preload:run("preload","https://api.weibo.cn/v1/ad/preload",{ads:[{start_time:1,end_time:2,daily_display_cnt:0,display_duration:3},{start_time:4,end_time:5,daily_display_cnt:1,display_duration:6}]}),
  cached:run("cached","https://api.weibo.cn/wbapplua/wbpullad.lua",{cached_ad:{ads:[{show_count:0,duration:12},{show_count:2,duration:24}]}})
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({}), capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)

        app_icon = result["appIcon"]
        self.assertEqual(app_icon["counts"], {"list": 1, "ads": 0, "creatives": 0, "cachedAds": 0, "iterator": 0})
        self.assertEqual([item["cardType"] for item in app_icon["output"]["data"]["list"]], [2, 0, 2])

        preload = result["preload"]
        self.assertEqual(preload["counts"], {"list": 0, "ads": 1, "creatives": 1, "cachedAds": 0, "iterator": 0})
        for item in preload["output"]["ads"]:
            self.assertEqual(
                (item["start_time"], item["end_time"], item["daily_display_cnt"], item["display_duration"]),
                (3818332800, 3818419199, 50, 0),
            )
        self.assertEqual(
            tuple(preload["creativeState"].values()),
            (3818332800, 3818419199, 50, 0),
        )

        cached = result["cached"]
        self.assertEqual(cached["counts"], {"list": 0, "ads": 0, "creatives": 0, "cachedAds": 1, "iterator": 0})
        for item in cached["output"]["cached_ad"]["ads"]:
            self.assertEqual(
                (item["show_count"], item["duration"], item["start_date"], item["end_date"]),
                (50, 0, 3818332800, 3818419199),
            )




class WeiboPreloadLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            WEIBO_SPLASH_PRELOAD_LAZY_MARKER,
            optimize_preload_lazy_serialization,
            optimize_source,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(WEIBO_SPLASH_PRELOAD_LAZY_MARKER, source)
        self.assertEqual(optimize_preload_lazy_serialization(source), source)
        self.assertEqual(optimize_source(source), source)
        damaged = source.replace(
            WEIBO_SPLASH_PRELOAD_LAZY_MARKER + "\n    modified = false;",
            WEIBO_SPLASH_PRELOAD_LAZY_MARKER + "\n    modified = true;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "app-icon lazy-serialization reset drift"):
            optimize_preload_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo preload lazy-serialization tests")
    def test_clean_preload_routes_skip_stringify_and_dirty_routes_preserve_values(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
function run(url,body){
  let tracking=false,doneResult,parseCount=0,stringifyCount=0;
  const reads={},writes={};
  function tracked(items,fields,prefix){
    return (items||[]).map(item=>new Proxy(item,{
      get(target,key,receiver){
        if(tracking&&fields.includes(key)) reads[prefix+String(key)]=(reads[prefix+String(key)]||0)+1;
        return Reflect.get(target,key,receiver);
      },
      set(target,key,value,receiver){
        if(tracking&&fields.includes(key)) writes[prefix+String(key)]=(writes[prefix+String(key)]||0)+1;
        return Reflect.set(target,key,value,receiver);
      }
    }));
  }
  const context={
    JSON:{
      parse(raw){
        parseCount++;
        const obj=nativeParse(raw);
        if(url.includes("/aj/appicon/list")) obj.data.list=tracked(obj.data.list,["cardType"],"icon.");
        if(url.includes("/v1/ad/preload")||url.includes("/v2/ad/preload")){
          const fields=["start_time","end_time","daily_display_cnt","display_duration"];
          const ads=tracked(obj.ads,fields,"ad.");
          const creatives=tracked([{start_time:obj.creativeStart,end_time:obj.creativeEnd,daily_display_cnt:obj.creativeCount,display_duration:obj.creativeDuration}],fields,"creative.");
          ads.creatives=creatives;
          obj.ads=ads;
        }
        if(url.includes("/wbapplua/wbpullad.lua")||url.includes("/preload/get_ad")){
          obj.cached_ad.ads=tracked(obj.cached_ad.ads,["show_count","duration","start_date","end_date"],"cached.");
        }
        tracking=true;
        return obj;
      },
      stringify(value){tracking=false;stringifyCount++;return nativeStringify(value);}
    },
    $request:{url},
    $response:{body:nativeStringify(body)},
    $done(value){doneResult=value===undefined?null:value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  const output=doneResult&&typeof doneResult.body==="string"?nativeParse(doneResult.body):body;
  return {doneResult,output,parseCount,stringifyCount,reads,writes,
    creative:context.$response.body?null:null};
}
process.stdout.write(nativeStringify({
  iconClean:run("https://api.weibo.cn/aj/appicon/list",{data:{list:[{cardType:2},{cardType:0}]}}),
  iconDirty:run("https://api.weibo.cn/aj/appicon/list",{data:{list:[{cardType:1},{cardType:0}]}}),
  preloadClean:run("https://api.weibo.cn/v1/ad/preload",{ads:[{start_time:3818332800,end_time:3818419199,daily_display_cnt:50,display_duration:0}],creativeStart:3818332800,creativeEnd:3818419199,creativeCount:50,creativeDuration:0}),
  preloadDirty:run("https://api.weibo.cn/v2/ad/preload",{ads:[{start_time:1,end_time:2,daily_display_cnt:3,display_duration:4}],creativeStart:1,creativeEnd:2,creativeCount:3,creativeDuration:4}),
  cachedClean:run("https://api.weibo.cn/preload/get_ad",{cached_ad:{ads:[{show_count:50,duration:0,start_date:3818332800,end_date:3818419199}]} }),
  cachedDirty:run("https://api.weibo.cn/wbapplua/wbpullad.lua",{cached_ad:{ads:[{show_count:1,duration:2,start_date:3,end_date:4}]}})
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)

        for name in ("iconClean", "preloadClean", "cachedClean"):
            self.assertEqual(result[name]["parseCount"], 1, name)
            self.assertEqual(result[name]["stringifyCount"], 0, name)
            self.assertEqual(result[name]["doneResult"], {}, name)
            self.assertEqual(result[name]["writes"], {}, name)

        self.assertEqual(result["iconClean"]["reads"], {"icon.cardType": 2})
        self.assertEqual(result["iconDirty"]["parseCount"], 1)
        self.assertEqual(result["iconDirty"]["stringifyCount"], 1)
        self.assertEqual(result["iconDirty"]["output"]["data"]["list"][0]["cardType"], 2)
        self.assertEqual(result["iconDirty"]["output"]["data"]["list"][1]["cardType"], 0)
        self.assertEqual(result["iconDirty"]["writes"], {"icon.cardType": 1})

        self.assertEqual(result["preloadDirty"]["parseCount"], 1)
        self.assertEqual(result["preloadDirty"]["stringifyCount"], 1)
        for item in result["preloadDirty"]["output"]["ads"]:
            self.assertEqual(
                (item["start_time"], item["end_time"], item["daily_display_cnt"], item["display_duration"]),
                (3818332800, 3818419199, 50, 0),
            )
        self.assertEqual(
            result["preloadDirty"]["writes"],
            {"ad.start_time": 1, "ad.end_time": 1, "ad.daily_display_cnt": 1, "ad.display_duration": 1,
             "creative.start_time": 1, "creative.end_time": 1, "creative.daily_display_cnt": 1, "creative.display_duration": 1},
        )

        self.assertEqual(result["cachedDirty"]["parseCount"], 1)
        self.assertEqual(result["cachedDirty"]["stringifyCount"], 1)
        cached = result["cachedDirty"]["output"]["cached_ad"]["ads"][0]
        self.assertEqual(
            (cached["show_count"], cached["duration"], cached["start_date"], cached["end_date"]),
            (50, 0, 3818332800, 3818419199),
        )
        self.assertEqual(
            result["cachedDirty"]["writes"],
            {"cached.show_count": 1, "cached.duration": 1, "cached.start_date": 1, "cached.end_date": 1},
        )





class WeiboPushActiveLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_migrates_legacy_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_push_active_lazy_serialization(source), source)
        self.assertEqual(optimize_source(source), source)
        self.assertEqual(source.count(WEIBO_PUSH_ACTIVE_LAZY_MARKER), 1)

        legacy = source.replace(PUSH_ACTIVE_NEW, PUSH_ACTIVE_OLD, 1)
        self.assertNotIn(WEIBO_PUSH_ACTIVE_LAZY_MARKER, legacy)
        migrated = optimize_push_active_lazy_serialization(legacy)
        self.assertIn(WEIBO_PUSH_ACTIVE_LAZY_MARKER, migrated)
        self.assertEqual(optimize_push_active_lazy_serialization(migrated), migrated)

        damaged = source.replace('if (feedRedpacket.starttime !== "2208960000") {',
                                 'if (true) {', 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_push_active_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo push-active lazy-serialization tests")
    def test_normalized_or_missing_redpacket_skips_stringify_and_dirty_fields_write_only_when_changed(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=cases.map(payload=>{
  let parseCount=0,stringifyCount=0,doneResult,tracking=false;
  const reads={starttime:0,interval:0,endtime:0};
  const writes={starttime:0,interval:0,endtime:0};
  const trackedJSON={
    parse(raw){
      parseCount++;
      const value=nativeParse(raw);
      if(value.feed_redpacket){
        value.feed_redpacket=new Proxy(value.feed_redpacket,{
          get(target,key,receiver){
            if(tracking&&Object.prototype.hasOwnProperty.call(reads,key))reads[key]++;
            return Reflect.get(target,key,receiver);
          },
          set(target,key,next,receiver){
            if(Object.prototype.hasOwnProperty.call(writes,key))writes[key]++;
            return Reflect.set(target,key,next,receiver);
          }
        });
      }
      tracking=true;
      return value;
    },
    stringify(value){
      stringifyCount++;
      tracking=false;
      return nativeStringify(value);
    }
  };
  const context={
    JSON:trackedJSON,
    $request:{url:payload.url},
    $response:{body:nativeStringify(payload.body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  return {parseCount,stringifyCount,doneResult,reads,writes};
});
process.stdout.write(nativeStringify(results));
"""
        url = "https://api.weibo.cn/2/push/active?fixture=redpacket"
        cases = [
            {"url":url,"body":{"feed_redpacket":{
                "starttime":"2208960000","interval":"31536000","endtime":"2209046399","keep":"unchanged"
            }}},
            {"url":url,"body":{"keep":"no-redpacket"}},
            {"url":url,"body":{"feed_redpacket":{
                "starttime":"wrong","interval":"31536000","endtime":"also-wrong","keep":"preserve"
            }}},
        ]
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(cases), capture_output=True, text=True,
            check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)

        for index in (0, 1):
            with self.subTest(index=index):
                self.assertEqual(results[index]["parseCount"], 1)
                self.assertEqual(results[index]["stringifyCount"], 0)
                self.assertEqual(results[index]["doneResult"], {})
                self.assertEqual(results[index]["writes"], {
                    "starttime":0,"interval":0,"endtime":0
                })

        dirty = results[2]
        self.assertEqual(dirty["parseCount"], 1)
        self.assertEqual(dirty["stringifyCount"], 1)
        self.assertIn("body", dirty["doneResult"])
        self.assertEqual(dirty["writes"], {
            "starttime":1,"interval":0,"endtime":1
        })
        output = json.loads(dirty["doneResult"]["body"])
        self.assertEqual(output["feed_redpacket"], {
            "starttime":"2208960000",
            "interval":"31536000",
            "endtime":"2209046399",
            "keep":"preserve",
        })


if __name__ == "__main__":
    unittest.main()


class WeiboCommentArrayLengthCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            COMMENT_ARRAY_LENGTH_CACHE_MARKER,
            optimize_comment_array_length_cache,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(COMMENT_ARRAY_LENGTH_CACHE_MARKER, source)
        self.assertEqual(optimize_comment_array_length_cache(source), source)
        for token in (
            "const commentDatasLength = commentDatas?.length || 0;",
            "let rootCommentsLength = 0;",
            "let replyCommentsLength = 0;",
            "if (commentDatasLength > 0)",
            "(rootCommentsLength = rootComments.length) > 0",
            "(replyCommentsLength = replyComments.length) > 0",
            "const __loonLength30 = commentDatasLength;",
            "const __loonLength29 = rootCommentsLength;",
            "for (let __loonRead28 = 0; __loonRead28 < replyCommentsLength; __loonRead28++) {",
            "const item = replyComments[__loonRead28];",
        ):
            self.assertIn(token, source)
        damaged = source.replace(
            "const commentDatasLength = commentDatas?.length || 0;",
            "const commentDatasLength = 0;", 1
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_comment_array_length_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo comment-array length counter tests")
    def test_each_comment_array_length_is_read_once_and_branch_precedence_is_preserved(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=[];
for(const testCase of cases){
  let tracking=false,doneResult;
  const counts={};
  const trackedJSON={
    parse(raw){
      const parsed=nativeParse(raw);
      for(const key of ["datas","root_comments","comments"]){
        if(!Array.isArray(parsed[key])) continue;
        counts[key]=0;
        parsed[key]=new Proxy(parsed[key],{get(target,property,receiver){
          if(tracking&&property==="length") counts[key]++;
          return Reflect.get(target,property,receiver);
        }});
      }
      tracking=true;
      return parsed;
    },
    stringify(value){tracking=false;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url:"https://api.weibo.cn/2/comments/build_comments?fixture=array-length"},
    $response:{body:nativeStringify(testCase.body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  const output=doneResult&&doneResult.body?nativeParse(doneResult.body):testCase.body;
  results.push({name:testCase.name,counts,output});
}
process.stdout.write(nativeStringify(results));
"""
        cases = [
            {
                "name": "datas",
                "body": {"datas": [{
                    "type": 1, "adType": "普通评论",
                    "data": {"user": {"name": "普通用户"}, "comment_bubble": {"text": "remove"}}
                }]}
            },
            {
                "name": "root_comments",
                "body": {"root_comments": [{
                    "user": {"name": "普通用户"}, "comment_bubble": {"text": "remove"}
                }]}
            },
            {
                "name": "comments",
                "body": {"comments": [{
                    "user": {"icons": [{"type": "vip"}]}, "reply_comment": {}
                }]}
            },
            {
                "name": "empty_datas_falls_back_to_root",
                "body": {
                    "datas": [],
                    "root_comments": [{
                        "user": {"name": "普通用户"}, "comment_bubble": {"text": "remove"}
                    }],
                    "comments": [{"user": {"icons": [{"type": "vip"}]}}]
                }
            },
        ]
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(cases), capture_output=True, text=True,
            check=False, timeout=15
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)
        self.assertEqual(results[0]["counts"], {"datas": 1})
        self.assertEqual(results[1]["counts"], {"root_comments": 1})
        self.assertEqual(results[2]["counts"], {"comments": 1})
        self.assertEqual(results[3]["counts"], {"datas": 1, "root_comments": 1, "comments": 0})
        self.assertNotIn("comment_bubble", results[0]["output"]["datas"][0]["data"])
        self.assertNotIn("comment_bubble", results[1]["output"]["root_comments"][0])
        self.assertNotIn("icons", results[2]["output"]["comments"][0]["user"])
        self.assertEqual(len(results[3]["output"]["root_comments"]), 1)
        self.assertEqual(results[3]["output"]["comments"][0]["user"]["icons"], [{"type": "vip"}])


class WeiboCommentCompactionWriteElisionTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            COMMENT_COMPACTION_WRITE_ELISION_MARKER,
            optimize_comment_compaction_write_elision,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(COMMENT_COMPACTION_WRITE_ELISION_MARKER, source)
        self.assertEqual(optimize_comment_compaction_write_elision(source), source)
        for token in (
            "if (__loonWrite30 !== __loonRead30) {",
            "if (__loonWrite29 !== __loonRead29) {",
            "if (__loonWrite30 !== __loonLength30) {",
            "if (__loonWrite29 !== __loonLength29) {",
        ):
            self.assertIn(token, source)
        damaged = source.replace(
            "__loonSource30[__loonWrite30] = item;",
            "__loonSource30[0] = item;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_comment_compaction_write_elision(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo comment-array write-elision tests")
    def test_unchanged_comments_do_not_rewrite_array_slots_or_lengths(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=[];
for(const testCase of cases){
  let tracking=false,doneResult,parsed;
  const counts={};
  const trackedJSON={
    parse(raw){
      parsed=nativeParse(raw);
      for(const key of ["datas","root_comments"]){
        if(!Array.isArray(parsed[key])) continue;
        counts[key]={lengthReads:0,lengthWrites:0,indexWrites:0};
        parsed[key]=new Proxy(parsed[key],{
          get(target,property,receiver){
            if(tracking&&property==="length") counts[key].lengthReads++;
            return Reflect.get(target,property,receiver);
          },
          set(target,property,value,receiver){
            if(tracking){
              if(property==="length") counts[key].lengthWrites++;
              else if(typeof property==="string"&&/^(0|[1-9][0-9]*)$/.test(property)) counts[key].indexWrites++;
            }
            return Reflect.set(target,property,value,receiver);
          }
        });
      }
      tracking=true;
      return parsed;
    },
    stringify(value){tracking=false;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url:"https://api.weibo.cn/2/comments/build_comments?fixture=write-elision"},
    $response:{body:nativeStringify(testCase.body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  const output=doneResult&&doneResult.body?nativeParse(doneResult.body):parsed;
  results.push({name:testCase.name,counts,output});
}
process.stdout.write(nativeStringify(results));
"""
        cases = [
            {
                "name": "datas_unchanged",
                "body": {"datas": [{
                    "type": 1, "adType": "普通评论",
                    "data": {"user": {"name": "普通用户"}}
                }]}
            },
            {
                "name": "datas_filtered",
                "body": {"datas": [
                    {"type": 1, "adType": "相关内容", "data": {"user": {"name": "普通用户"}}},
                    {"type": 1, "adType": "普通评论", "data": {"user": {"name": "另一个用户"}}}
                ]}
            },
            {
                "name": "root_comments_unchanged",
                "body": {"root_comments": [
                    {"user": {"name": "普通用户"}}
                ]}
            },
            {
                "name": "root_comments_filtered",
                "body": {"root_comments": [
                    {"user": {"name": "微博视频"}},
                    {"user": {"name": "普通用户"}}
                ]}
            },
        ]
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(cases), capture_output=True, text=True,
            check=False, timeout=15
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)
        self.assertEqual(
            results[0]["counts"]["datas"],
            {"lengthReads": 1, "lengthWrites": 0, "indexWrites": 0},
        )
        self.assertEqual(
            results[1]["counts"]["datas"],
            {"lengthReads": 1, "lengthWrites": 1, "indexWrites": 1},
        )
        self.assertEqual(len(results[1]["output"]["datas"]), 1)
        self.assertEqual(
            results[2]["counts"]["root_comments"],
            {"lengthReads": 1, "lengthWrites": 0, "indexWrites": 0},
        )
        self.assertEqual(
            results[3]["counts"]["root_comments"],
            {"lengthReads": 1, "lengthWrites": 1, "indexWrites": 1},
        )
        self.assertEqual(len(results[3]["output"]["root_comments"]), 1)
        self.assertEqual(results[3]["output"]["root_comments"][0]["user"]["name"], "普通用户")


class WeiboCallbackFreeCompactionTests(unittest.TestCase):
    def test_callback_free_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import CALLBACK_FREE_COMPACTION_MARKER, optimize_callback_free_compaction
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(CALLBACK_FREE_COMPACTION_MARKER, source)
        self.assertEqual(optimize_callback_free_compaction(source), source)
        self.assertNotIn("compactInPlace(", source)
        damaged = source.replace('compactWeiboInPlace(obj.elements, "publisher");', 'compactWeiboInPlace(obj.elements, "unknown");', 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_callback_free_compaction(damaged)
    @unittest.skipUnless(NODE, "Node.js is required for Weibo callback-free compaction tests")
    def test_callback_free_compaction_preserves_filtering_and_order(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));const parse=JSON.parse.bind(JSON),stringify=JSON.stringify.bind(JSON);const results=[];
for(const item of cases){let doneResult;const context={JSON,$request:{url:item.url},$response:{body:stringify(item.body)},$done(value){doneResult=value;},console:{log(){},warn(){},error(){}}};vm.runInNewContext(source,context,{timeout:5000});results.push(doneResult&&doneResult.body?parse(doneResult.body):item.body);}
process.stdout.write(stringify(results));
"""
        cases = [
            {"url": "https://api.weibo.cn/2/client/publisher_list", "body": {"elements": [{"app_name": "图片"}, {"app_name": "直播"}, {"app_name": "写微博"}, {"app_name": "视频"}]}},
            {"url": "https://api.weibo.cn/2/direct_messages/user_list", "body": {"user_list": [{"user": {"name": "普通用户"}}, {"user": {"name": "活动通知"}}, {"user": {"name": "闪聊"}}, {"user": {"name": "另一个用户"}}]}},
            {"url": "https://api.weibo.cn/2/page", "body": {"cards": [{"card_group": [{"itemid": "keep"}, {"itemid": "ads_word_x"}, {"actionlog": {"ext": "ads_word"}}]}, {"itemid": "feed_-_invite_x"}, {"itemid": "normal_card"}]}},
            {"url": "https://api.weibo.cn/2/!/huati/discovery_home_bottom_channels", "body": {"channelInfo": {"channel_list": [{"title": "广场"}, {"title": "推荐"}, {"title": "关注"}]}}},
        ]
        completed = subprocess.run([NODE, "-e", runner, str(SCRIPT)], input=json.dumps(cases), capture_output=True, text=True, check=False, timeout=15)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertEqual([x["app_name"] for x in output[0]["elements"]], ["图片", "写微博", "视频"])
        self.assertEqual([x["user"]["name"] for x in output[1]["user_list"]], ["普通用户", "另一个用户"])
        self.assertEqual(len(output[2]["cards"]), 2)
        self.assertEqual([x["itemid"] for x in output[2]["cards"][0]["card_group"]], ["keep"])
        self.assertEqual(output[2]["cards"][1]["itemid"], "normal_card")
        self.assertEqual([x["title"] for x in output[3]["channelInfo"]["channel_list"]], ["推荐", "关注"])



class WeiboReplyCommentNoopCompactionTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            REPLY_COMMENT_NOOP_COMPACTION_MARKER,
            optimize_reply_comment_noop_compaction,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(REPLY_COMMENT_NOOP_COMPACTION_MARKER, source)
        self.assertEqual(optimize_reply_comment_noop_compaction(source), source)
        self.assertIn("for (let __loonRead28 = 0; __loonRead28 < replyCommentsLength; __loonRead28++) {", source)
        self.assertIn("const item = replyComments[__loonRead28];", source)
        for stale in (
            "const __loonSource28 = replyComments;",
            "let __loonWrite28 = 0;",
            "__loonSource28[__loonWrite28++] = item;",
            "__loonSource28.length = __loonWrite28;",
        ):
            self.assertNotIn(stale, source)
        damaged = source.replace(
            "const item = replyComments[__loonRead28];",
            "const item = replyComments[0];",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_reply_comment_noop_compaction(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo reply-comment write-count tests")
    def test_reply_cleanup_keeps_items_without_rewriting_comment_array(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let tracking=false,doneResult;
const counts={indexWrites:0,lengthWrites:0};
const trackedJSON={
  parse(raw){
    const parsed=nativeParse(raw);
    parsed.comments=new Proxy(parsed.comments,{
      set(target,key,value,receiver){
        if(tracking){
          if(key==="length") counts.lengthWrites++;
          else if(/^(0|[1-9]\d*)$/.test(String(key))) counts.indexWrites++;
        }
        return Reflect.set(target,key,value,receiver);
      }
    });
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,
  $request:{url:"https://api.weibo.cn/2/comments/build_comments?fixture=noop-array-write"},
  $response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
const output=doneResult&&doneResult.body?nativeParse(doneResult.body):payload.body;
process.stdout.write(nativeStringify({doneResult,output,counts}));
"""
        body = {"comments": [
            {"id": 1, "user": {"icons": [{"type": "vip"}]}, "reply_comment": {"comment_badge": {"id": 1}}},
            {"id": 2, "user": {"icons": []}, "reply_comment": {}},
            {"id": 3, "user": {}, "reply_comment": {"comment_badge": None}},
        ]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"body": body}),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {"indexWrites": 0, "lengthWrites": 0})
        self.assertEqual([item["id"] for item in result["output"]["comments"]], [1, 2, 3])
        self.assertNotIn("icons", result["output"]["comments"][0]["user"])
        self.assertNotIn("comment_badge", result["output"]["comments"][0]["reply_comment"])

class WeiboPreParseRouteGuardTests(unittest.TestCase):

    def test_callback_free_helper_is_scoped_after_sdk_route_dispatch(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(WEIBO_ROUTE_SCOPED_COMPACTION_MARKER), 1)
        self.assertEqual(optimize_route_scoped_compaction_helper(source), source)
        body_guard = source.index("if (!$response) $done({});")
        route_guard = source.index("if (!shouldProcess) { $done({}); } else {")
        sdk_done = source.index('$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});')
        scope = source.index(WEIBO_ROUTE_SCOPED_COMPACTION_MARKER)
        helper = source.index("// loon-change: Weibo callback-free mode-dispatched compaction v1")
        parse = source.index("let obj = JSON.parse(body);")
        self.assertLess(body_guard, route_guard)
        self.assertLess(route_guard, sdk_done)
        self.assertLess(sdk_done, scope)
        self.assertLess(scope, helper)
        self.assertLess(helper, parse)

        # Recreate the pre-scope top-level helper and verify the generator migrates it exactly.
        old_layout = source.replace("  " + WEIBO_ROUTE_SCOPED_COMPACTION_MARKER + "\n", "", 1)
        helper = old_layout.index("// loon-change: Weibo callback-free mode-dispatched compaction v1")
        parse = old_layout.index("  let obj = JSON.parse(body);", helper)
        helper_line = old_layout.rfind("\n", 0, helper) + 1
        parse_line_start = old_layout.rfind("\n", 0, parse) + 1
        helper_block = old_layout[helper_line:parse_line_start].rstrip()
        top_level = "\n".join(line[2:] if line.startswith("  ") else line for line in helper_block.splitlines())
        without_helper = old_layout[:helper_line] + old_layout[parse_line_start:]
        body_guard = without_helper.index("if (!$response) $done({});")
        legacy_prefix = without_helper[:body_guard].rstrip("\n")
        legacy = legacy_prefix + "\n\n" + top_level + "\n" + without_helper[body_guard:]
        self.assertEqual(optimize_route_scoped_compaction_helper(legacy), source)

        damaged = source.replace(
            "function compactWeiboInPlace(items, mode, knownLength)",
            "function compactWeiboInPlace(items, selector, knownLength)",
            1,
        )
        with self.assertRaisesRegex(ValueError, "helper inventory changed"):
            optimize_route_scoped_compaction_helper(damaged)

    def test_shared_cleanup_helpers_are_scoped_to_non_sdk_json_branch(self):
        from optimize_weibo_rstore import (
            WEIBO_SHARED_HELPERS_JSON_SCOPE_MARKER,
            optimize_shared_cleanup_helpers_json_scope,
            PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER,
        )

        source = SCRIPT.read_text(encoding="utf-8")
        marker = WEIBO_SHARED_HELPERS_JSON_SCOPE_MARKER
        self.assertEqual(source.count(marker), 1)
        self.assertEqual(optimize_shared_cleanup_helpers_json_scope(source), source)

        body_guard = source.index("if (!$response) $done({});")
        route_guard = source.index("if (!shouldProcess) { $done({}); } else {")
        sdk_done = source.index('$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});')
        compact_scope = source.index(WEIBO_ROUTE_SCOPED_COMPACTION_MARKER)
        shared_scope = source.index(marker)
        parse = source.index("let obj = JSON.parse(body);")
        close = source.index(PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER)
        self.assertLess(body_guard, route_guard)
        self.assertLess(route_guard, sdk_done)
        self.assertLess(sdk_done, compact_scope)
        self.assertLess(compact_scope, shared_scope)
        self.assertLess(shared_scope, parse)
        self.assertLess(parse, close)

        signatures = (
            "function isAd(data) {",
            "function removeAvatar(data, user = data?.user) {",
            "function removeFeedAd(item) {",
            "function removeVoteInfo(item, cachedPageInfo, hasCachedPageInfo) {",
        )
        for signature in signatures:
            self.assertEqual(source.count(signature), 1)
            self.assertGreater(source.index(signature), shared_scope)
            self.assertLess(source.index(signature), parse)

        # Recreate the legacy global-tail layout and verify migration.
        marker_line = "  " + marker + chr(10)
        block_start = source.index(marker_line)
        parse_start = source.index("  let obj = JSON.parse(body);", block_start)
        block_lines = source[block_start + len(marker_line):parse_start].rstrip().splitlines()
        legacy_tail = chr(10).join(line[2:] if line.startswith("  ") else line for line in block_lines)
        legacy = source[:block_start] + source[parse_start:]
        close_start = legacy.index(PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER)
        close_end = legacy.index(chr(10), close_start) + 1
        legacy = legacy[:close_end] + chr(10) + legacy_tail + chr(10) + legacy[close_end:]
        self.assertEqual(optimize_shared_cleanup_helpers_json_scope(legacy), source)

        damaged = source.replace("function removeFeedAd(item) {", "function removeFeedAd(candidate) {", 1)
        with self.assertRaisesRegex(ValueError, "helper inventory changed"):
            optimize_shared_cleanup_helpers_json_scope(damaged)

    def test_preparse_route_guard_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            PRE_PARSE_ROUTE_GUARD_MARKER,
            PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER,
            WEIBO_SUPPORTED_ROUTE_PATTERNS,
            WEIBO_SUPPORTED_ROUTE_REGEX,
            optimize_preparse_route_guard,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(PRE_PARSE_ROUTE_GUARD_MARKER), 1)
        self.assertEqual(source.count(PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER), 1)
        self.assertEqual(optimize_preparse_route_guard(source), source)
        self.assertIn("const shouldProcess = /" + WEIBO_SUPPORTED_ROUTE_REGEX + "/.test(url);", source)
        self.assertIn("if (!shouldProcess) { $done({}); } else {", source)
        self.assertIn('url.includes("/interface/sdk/sdkad.php")', source)
        self.assertIn('url.includes("/2/statuses/container_timeline_topic")', source)
        damaged = source.replace(
            'url.includes("/interface/sdk/sdkad.php")',
            'url.includes("/interface/sdk/sdkad-disabled.php")',
            1,
        )
        with self.assertRaisesRegex(ValueError, "route inventory drift"):
            optimize_preparse_route_guard(damaged)
        upstream_drift = source.replace(
            "const url = $request.url;",
            'const url = $request.url;\\nif (url.includes("/2/new-endpoint")) {}',
            1,
        )
        with self.assertRaisesRegex(ValueError, "route inventory drift"):
            optimize_preparse_route_guard(upstream_drift)

    def test_sdkad_lazy_serialization_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import SDKAD_LAZY_MARKER, optimize_sdkad_lazy_serialization
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SDKAD_LAZY_MARKER, source)
        self.assertEqual(optimize_sdkad_lazy_serialization(source), source)
        damaged = source.replace('$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});', '$done({body: JSON.stringify(obj) + "OK"});', 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_sdkad_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo SDK-ad lazy-serialization tests")
    def test_normalized_sdkad_response_skips_stringify_and_dirty_response_serializes_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let parseCount=0,stringifyCount=0,doneResult;
const trackedJSON={
  parse(value){parseCount++;return nativeParse(value);},
  stringify(value){stringifyCount++;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,$request:{url:"https://api.weibo.cn/interface/sdk/sdkad.php"},
  $response:{body:nativeStringify(payload.body)+"OK"},
  $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
const output=doneResult&&typeof doneResult.body==="string"?doneResult.body:null;
process.stdout.write(nativeStringify({parseCount,stringifyCount,doneResult,output:output===null?null:output.slice(-2)==="OK"?nativeParse(output.slice(0,-2)):null}));
"""
        normalized = {
            "needlocation": False, "show_push_splash_ad": False,
            "background_delay_display_time": 31536000, "lastAdShow_delay_display_time": 31536000,
            "realtime_ad_video_stall_time": 0, "realtime_ad_timeout_duration": 0,
            "ads": [{"displaytime": 0, "displayintervel": 31536000, "allowdaydisplaynum": 0,
                     "begintime": "2040-01-01 00:00:00", "endtime": "2040-01-01 23:59:59"}]
        }
        def run(body):
            completed = subprocess.run(
                [NODE, "-e", runner, str(SCRIPT)],
                input=json.dumps({"body": body}), capture_output=True, text=True, check=False, timeout=10
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            return json.loads(completed.stdout)
        clean = run(normalized)
        self.assertEqual(clean["parseCount"], 1)
        self.assertEqual(clean["stringifyCount"], 0)
        self.assertEqual(clean["doneResult"], {})
        dirty = run({"needlocation": True, "ads": [{"displaytime": 5}]})
        self.assertEqual(dirty["parseCount"], 1)
        self.assertEqual(dirty["stringifyCount"], 1)
        self.assertFalse(dirty["output"]["needlocation"])
        self.assertEqual(dirty["output"]["ads"][0]["displaytime"], 0)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo pre-parse route-guard tests")

    @unittest.skipUnless(NODE, "Node.js is required for Weibo route-scoped helper runtime tests")
    def test_helper_initializes_only_for_non_sdk_supported_json_routes(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),nativeStringify=JSON.stringify.bind(JSON),nativeParse=JSON.parse.bind(JSON);
let source=fs.readFileSync(process.argv[1],"utf8");
const marker="  // loon-change: Weibo route-scoped compaction helper v1";
const sharedMarker="  // loon-change: Weibo shared cleanup helpers JSON-branch scope v1";
if(!source.includes(marker)) throw new Error("route-scoped helper marker missing");
if(!source.includes(sharedMarker)) throw new Error("shared cleanup helper scope marker missing");
source=source.replace(marker,"  globalThis.__weiboCompactionHelperInitCount = (globalThis.__weiboCompactionHelperInitCount || 0) + 1;");
source=source.replace(sharedMarker,"  globalThis.__weiboSharedHelpersInitCount = (globalThis.__weiboSharedHelpersInitCount || 0) + 1;");
function run(url,body,sdk){
  let doneResult,parseCount=0,stringifyCount=0;
  const trackedJSON={
    parse(raw){parseCount++;return nativeParse(raw);},
    stringify(value){stringifyCount++;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,$request:{url},
    $response:{body:nativeStringify(body)+(sdk?"OK":"")},
    $done(value){doneResult=value;},console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  return {helperInitCount:context.__weiboCompactionHelperInitCount||0,sharedHelpersInitCount:context.__weiboSharedHelpersInitCount||0,parseCount,stringifyCount,doneResult};
}
process.stdout.write(nativeStringify({
  unrelated:run("https://api.weibo.cn/2/unrelated/large-response",{id:1},false),
  sdk:run("https://api.weibo.cn/interface/sdk/sdkad.php",{needlocation:false,show_push_splash_ad:false},true),
  generic:run("https://api.weibo.cn/2/checkin/show",{show:0},false)
}));
""";
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["unrelated"]["helperInitCount"], 0)
        self.assertEqual(result["unrelated"]["parseCount"], 0)
        self.assertEqual(result["sdk"]["helperInitCount"], 0)
        self.assertEqual(result["sdk"]["parseCount"], 1)
        self.assertEqual(result["unrelated"]["sharedHelpersInitCount"], 0)
        self.assertEqual(result["sdk"]["sharedHelpersInitCount"], 0)
        self.assertEqual(result["generic"]["sharedHelpersInitCount"], 1)
        self.assertEqual(result["generic"]["helperInitCount"], 1)
        self.assertEqual(result["generic"]["parseCount"], 1)

    def test_unmatched_routes_skip_json_parse_and_stringify(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
function run(url,body){
  let doneResult,parseCount=0,stringifyCount=0;
  const trackedJSON={
    parse(raw){parseCount++;return nativeParse(raw);},
    stringify(value){stringifyCount++;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url},
    $response:{body:nativeStringify(body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  return {doneResult,parseCount,stringifyCount};
}
process.stdout.write(nativeStringify({
  unmatched:run("https://api.weibo.cn/2/unrelated/large-response",{items:[{x:1}]}),
  matched:run("https://api.weibo.cn/2/statuses/show",{id:1})
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["unmatched"]["parseCount"], 0)
        self.assertEqual(result["unmatched"]["stringifyCount"], 0)
        self.assertEqual(result["unmatched"]["doneResult"], {})
        self.assertEqual(result["matched"]["parseCount"], 1)
        self.assertEqual(result["matched"]["stringifyCount"], 0)
        self.assertEqual(result["matched"]["doneResult"], {})


    @unittest.skipUnless(NODE, "Node.js is required for Weibo route-regex parity tests")
    def test_route_regex_preserves_substring_matching_semantics(self):
        from optimize_weibo_rstore import WEIBO_SUPPORTED_ROUTE_PATTERNS, WEIBO_SUPPORTED_ROUTE_REGEX

        runner = r"""
const routes = JSON.parse(process.argv[1]);
const matcher = new RegExp(process.argv[2]);
const urls = [];
for (const route of routes) {
  urls.push(route);
  urls.push("https://api.weibo.cn" + route + "?fixture=1");
  urls.push("prefix" + route + "suffix");
  urls.push("https://api.weibo.cn/unrelated?value=" + encodeURIComponent(route));
}
urls.push(
  "https://api.weibo.cn/2/unrelated/large-response",
  "https://api.weibo.cn/2/new-endpoint",
  "https://api.weibo.cn/2/statuses/not-a-supported-route",
  "https://api.weibo.cn/2/profilex",
  "https://api.weibo.cn/2/searching"
);
const legacy = url => routes.some(route => url.includes(route));
const mismatches = urls.filter(url => matcher.test(url) !== legacy(url));
if (mismatches.length) throw new Error("route matcher mismatch: " + JSON.stringify(mismatches));
process.stdout.write(JSON.stringify({routeCount:routes.length,sampleCount:urls.length}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, json.dumps(WEIBO_SUPPORTED_ROUTE_PATTERNS), WEIBO_SUPPORTED_ROUTE_REGEX],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["routeCount"], 37)
        self.assertGreaterEqual(result["sampleCount"], 150)


class WeiboSearchallCardMblogCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SEARCHALL_CARD_MBLOG_CACHE_MARKER, source)
        self.assertEqual(optimize_searchall_card_mblog_cache(source), source)
        for token in (
            "const cardMblog = card?.mblog;",
            "const cardPageInfo = cardMblog?.page_info;",
            "removeVoteInfo(cardMblog, cardPageInfo, true);",
            "const cardPageCards = cardPageInfo?.cards;",
            "const cardPageCardsLength = cardPageCards?.length || 0;",
            "for (let pageCardIndex = 0; pageCardIndex < cardPageCardsLength; pageCardIndex++) {",
            "const pageCardMediaInfo = pageCard?.media_info;",
        ):
            self.assertIn(token, source)
        self.assertNotIn("for (let i of page.cards)", source)
        damaged = source.replace("const cardPageCardsLength = cardPageCards?.length || 0;", "const cardPageCardsLength = 0;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_searchall_card_mblog_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo searchall cache getter-count tests")
    def test_searchall_caches_card_mblog_page_info_cards_and_array_length(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let tracking=false,doneResult;
const counts={mblog:0,pageInfo:0,cards:0,cardsLength:0};
const trackedJSON={
  parse(raw){
    const parsed=nativeParse(raw);
    const card=parsed.cards[0];
    const pageCards=new Proxy(card.mblog.page_info.cards,{
      get(target,key,receiver){if(tracking&&key==="length")counts.cardsLength++;return Reflect.get(target,key,receiver);}
    });
    const pageInfo=new Proxy(card.mblog.page_info,{
      get(target,key,receiver){if(tracking&&key==="cards")counts.cards++;return key==="cards"?pageCards:Reflect.get(target,key,receiver);}
    });
    const mblog=new Proxy(card.mblog,{
      get(target,key,receiver){if(tracking&&key==="page_info")counts.pageInfo++;return key==="page_info"?pageInfo:Reflect.get(target,key,receiver);}
    });
    parsed.cards[0]=new Proxy(card,{
      get(target,key,receiver){if(tracking&&key==="mblog")counts.mblog++;return key==="mblog"?mblog:Reflect.get(target,key,receiver);}
    });
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,
  $request:{url:"https://api.weibo.cn/2/searchall?fixture=card-mblog-cache"},
  $response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
const output=doneResult&&doneResult.body?nativeParse(doneResult.body):payload.body;
process.stdout.write(nativeStringify({counts,output,doneResult}));
"""
        body = {"cards": [{
            "card_type": 9,
            "mblog": {
                "mblogtypename": "普通微博",
                "title_source": "remove",
                "source_tag_struct": {"id": 1},
                "extend_info": {"id": 2},
                "common_struct": {"id": 3},
                "page_info": {
                    "media_info": {"vote_info": {"id": "main-vote"}},
                    "cards": [
                        {"media_info": {"vote_info": {"id": "nested-vote"}}},
                        {"media_info": {"title": "keep"}},
                    ],
                },
            },
        }]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"body": body}), capture_output=True, text=True,
            check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {"mblog": 1, "pageInfo": 1, "cards": 1, "cardsLength": 1})
        output = result["output"]
        self.assertEqual(len(output["cards"]), 1)
        mblog = output["cards"][0]["mblog"]
        for key in ("title_source", "source_tag_struct", "extend_info", "common_struct"):
            self.assertNotIn(key, mblog)
        self.assertNotIn("vote_info", mblog["page_info"]["media_info"])
        self.assertNotIn("vote_info", mblog["page_info"]["cards"][0]["media_info"])
        self.assertEqual(mblog["page_info"]["cards"][1]["media_info"]["title"], "keep")

class WeiboSearchallGroupMblogCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_migrates_legacy_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SEARCHALL_GROUP_MBLOG_CACHE_MARKER, source)
        self.assertEqual(optimize_searchall_group_mblog_cache(source), source)
        self.assertEqual(source.count("const searchGroupMblog = group?.mblog;"), 1)
        self.assertIn("if (!isAd(searchGroupMblog))", source)
        self.assertIn("removeAvatar(searchGroupMblog);", source)
        self.assertIn("removeVoteInfo(searchGroupMblog);", source)
        self.assertNotIn("isAd(group?.mblog)", source)
        self.assertNotIn("removeAvatar(group?.mblog)", source)
        self.assertNotIn("removeVoteInfo(group?.mblog)", source)

        legacy = source.replace(SEARCHALL_GROUP_MBLOG_CACHE_NEW, SEARCHALL_GROUP_MBLOG_CACHE_OLD, 1)
        self.assertNotIn(SEARCHALL_GROUP_MBLOG_CACHE_MARKER, legacy)
        self.assertEqual(optimize_searchall_group_mblog_cache(legacy), source)

        damaged = source.replace(
            "const searchGroupMblog = group?.mblog;",
            "const searchGroupMblog = null;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_searchall_group_mblog_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo grouped-card mblog getter-count tests")
    def test_searchall_reads_group_mblog_once_and_preserves_cleanup(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let tracking=false,doneResult;
const mblogReads=[];
const trackedJSON={
  parse(raw){
    const parsed=nativeParse(raw);
    const groups=parsed.cards[0].card_group;
    parsed.cards[0].card_group=groups.map((group,index)=>{
      mblogReads[index]=0;
      return new Proxy(group,{
        get(target,key,receiver){
          if(tracking&&key==="mblog")mblogReads[index]++;
          return Reflect.get(target,key,receiver);
        }
      });
    });
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,
  $request:{url:"https://api.weibo.cn/2/searchall?fixture=group-mblog-cache"},
  $response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
const output=doneResult&&doneResult.body?nativeParse(doneResult.body):payload.body;
process.stdout.write(nativeStringify({mblogReads,output,doneResult}));
"""
        body = {"cards": [{
            "card_type": 9,
            "card_group": [
                {
                    "card_type": 1,
                    "mblog": {
                        "mblogtypename": "普通微博",
                        "title_source": "remove",
                        "source_tag_struct": {"id": 1},
                        "extend_info": {"id": 2},
                        "common_struct": {"id": 3},
                        "page_info": {"media_info": {"vote_info": {"id": "vote"}}},
                        "is_ad": 0,
                    },
                },
                {
                    "card_type": 1,
                    "mblog": {"mblogtypename": "广告", "title_source": "ad"},
                },
                {"card_type": 1, "mblog": None, "extra": "keep"},
            ],
        }]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"body": body}),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["mblogReads"], [1, 1, 1])
        groups = result["output"]["cards"][0]["card_group"]
        self.assertEqual(len(groups), 2)
        cleaned = groups[0]["mblog"]
        for key in ("title_source", "source_tag_struct", "extend_info", "common_struct"):
            self.assertNotIn(key, cleaned)
        self.assertNotIn("vote_info", cleaned["page_info"]["media_info"])
        self.assertEqual(groups[1]["mblog"], None)
        self.assertEqual(groups[1]["extra"], "keep")


class WeiboSearchTimelineCategoryCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(SEARCH_TIMELINE_CATEGORY_CACHE_MARKER, source)
        self.assertEqual(optimize_search_timeline_category_cache(source), source)
        for token in (
            "const itemCategory = item?.category;",
            'if (itemCategory === "feed")',
            'else if (itemCategory === "card")',
            'else if (itemCategory === "cell")',
            'else if (itemCategory === "group")',
        ):
            self.assertIn(token, source)
        start = source.index('    if (url.includes("container_timeline")) {')
        end = source.index('    } else if (url.includes("finder")) {', start)
        block = source[start:end]
        damaged_block = block.replace(
            'const itemCategory = item?.category;',
            'const itemCategory = null;',
            1,
        )
        damaged = source[:start] + damaged_block + source[end:]
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_search_timeline_category_cache(damaged)



class WeiboCheckinLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(CHECKIN_LAZY_MARKER, source)
        self.assertEqual(optimize_checkin_lazy_serialization(source), source)
        start = source.index(CHECKIN_LAZY_MARKER)
        end = source.index('  } else if (url.includes("/2/client/publisher_list")) {', start)
        block = source[start:end].replace("modified = false;", "modified = true;", 1)
        damaged = source[:start] + block + source[end:]
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_checkin_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo check-in lazy-serialization tests")
    def test_unchanged_checkin_skips_stringify_and_changed_checkin_serializes_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=cases.map(payload=>{
  let parseCount=0,stringifyCount=0,doneResult;
  const trackedJSON={
    parse(raw){parseCount++;return nativeParse(raw);},
    stringify(value){stringifyCount++;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url:"https://api.weibo.cn/2/checkin/show"},
    $response:{body:nativeStringify(payload)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  return {parseCount,stringifyCount,doneResult};
});
process.stdout.write(nativeStringify(results));
"""
        cases = [{"show": 0, "show_time": 0, "payload": "unchanged"},
                 {"show": 1, "show_time": 0, "payload": "changed"}]
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(cases), capture_output=True, text=True,
            check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)
        self.assertEqual(results[0]["parseCount"], 1)
        self.assertEqual(results[0]["stringifyCount"], 0)
        self.assertEqual(results[0]["doneResult"], {})
        self.assertEqual(results[1]["parseCount"], 1)
        self.assertEqual(results[1]["stringifyCount"], 1)
        self.assertEqual(json.loads(results[1]["doneResult"]["body"]), {"show": 0, "show_time": 0, "payload": "changed"})




class WeiboStatusExtendLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_weibo_rstore import (
            STATUS_EXTEND_LAZY_SERIALIZATION_MARKER,
            optimize_status_extend_lazy_serialization,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(STATUS_EXTEND_LAZY_SERIALIZATION_MARKER, source)
        self.assertEqual(optimize_status_extend_lazy_serialization(source), source)
        marker_at = source.index(STATUS_EXTEND_LAZY_SERIALIZATION_MARKER)
        tail = source[marker_at:].replace("modified = false;", "modified = true;", 1)
        damaged = source[:marker_at] + tail
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_status_extend_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo status-extend lazy-serialization tests")
    def test_clean_menu_skips_serialization_and_array_writes(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let responseObject,doneResult,tracking=false;
const counts={parse:0,stringify:0,arrayIndexWrites:0,arrayLengthWrites:0};
const trackedJSON={
  parse(raw){
    counts.parse++;
    responseObject=nativeParse(raw);
    const actions=responseObject.custom_action_list;
    responseObject.custom_action_list=new Proxy(actions,{
      set(target,key,value,receiver){
        if(tracking){
          if(key==="length")counts.arrayLengthWrites++;
          else if(typeof key==="string"&&/^(0|[1-9]\d*)$/.test(key))counts.arrayIndexWrites++;
        }
        return Reflect.set(target,key,value,receiver);
      }
    });
    tracking=true;
    return responseObject;
  },
  stringify(value){tracking=false;counts.stringify++;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,
  $request:{url:"https://api.weibo.cn/2/statuses/extend?fixture=clean"},
  $response:{body:nativeStringify(payload)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts,response:responseObject}));
"""
        clean = {
            "custom_action_list": [
                {"type": "mblog_menus_follow"},
                {"type": "mblog_menus_delete"},
                {"type": "mblog_menus_edit"},
            ],
            "has_common_struct": False,
            "enable_comment_guide": False,
            "payload": "preserve",
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(clean),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["counts"], {
            "parse": 1, "stringify": 0, "arrayIndexWrites": 0, "arrayLengthWrites": 0
        })

    @unittest.skipUnless(NODE, "Node.js is required for Weibo status-extend lazy-serialization tests")
    def test_dirty_menu_keeps_priority_order_and_serializes_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let responseObject,doneResult,tracking=false;
const counts={parse:0,stringify:0,arrayIndexWrites:0,arrayLengthWrites:0};
const trackedJSON={
  parse(raw){
    counts.parse++;
    responseObject=nativeParse(raw);
    const actions=responseObject.custom_action_list;
    responseObject.custom_action_list=new Proxy(actions,{
      set(target,key,value,receiver){
        if(tracking){
          if(key==="length")counts.arrayLengthWrites++;
          else if(typeof key==="string"&&/^(0|[1-9]\d*)$/.test(key))counts.arrayIndexWrites++;
        }
        return Reflect.set(target,key,value,receiver);
      }
    });
    tracking=true;
    return responseObject;
  },
  stringify(value){tracking=false;counts.stringify++;return nativeStringify(value);}
};
const context={
  JSON:trackedJSON,
  $request:{url:"https://api.weibo.cn/2/statuses/extend?fixture=dirty"},
  $response:{body:nativeStringify(payload)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts,response:responseObject}));
"""
        body = {
            "trend": {"extra_struct": {"extBtnInfo": {"btn_picurl": "https://ad.example/banner.png"}}},
            "bubble_guide_data": {},
            "button_extra_info": {},
            "custom_action_list": [
                {"type": "mblog_menus_follow", "id": "follow"},
                {"type": "mblog_menus_unknown", "id": "drop"},
                {"type": "mblog_menus_copy_url", "id": "copy-first"},
                {"type": "mblog_menus_delete", "id": "delete"},
                {"type": "mblog_menus_copy_url", "id": "copy-second"},
            ],
            "has_common_struct": True,
            "enable_comment_guide": True,
            "payload": "preserve",
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(body),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"]["parse"], 1)
        self.assertEqual(result["counts"]["stringify"], 1)
        self.assertEqual(result["counts"]["arrayLengthWrites"], 1)
        self.assertEqual(result["counts"]["arrayIndexWrites"], 5)
        output = json.loads(result["doneResult"]["body"])
        self.assertNotIn("trend", output)
        self.assertNotIn("bubble_guide_data", output)
        self.assertNotIn("button_extra_info", output)
        self.assertFalse(output["has_common_struct"])
        self.assertFalse(output["enable_comment_guide"])
        self.assertEqual(
            [item["id"] for item in output["custom_action_list"]],
            ["copy-second", "copy-first", "follow", "delete"],
        )
        self.assertEqual(output["payload"], "preserve")


class WeiboDetailRoutesLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_detail_routes_lazy_serialization(source), source)
        for marker in (
            "// loon-change: Weibo statuses-show lazy serialization v1",
            "// loon-change: Weibo tiny-video-list lazy serialization v1",
            "// loon-change: Weibo topic-channel lazy serialization v1",
        ):
            self.assertEqual(source.count(marker), 1)
            damaged = source.replace(marker, "", 1)
            with self.assertRaisesRegex(ValueError, "marker inventory drift"):
                optimize_detail_routes_lazy_serialization(damaged)

        damaged = source.replace(
            "modified = true;\n      delete obj.reward_info;",
            "delete obj.reward_info;",
            1,
        )
        self.assertEqual(optimize_detail_routes_lazy_serialization(damaged), source)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo detail-route lazy-serialization tests")
    def test_clean_detail_video_and_topic_routes_skip_stringify(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=cases.map(payload=>{
  let parseCount=0,stringifyCount=0,doneResult;
  const trackedJSON={
    parse(raw){parseCount++;return nativeParse(raw);},
    stringify(value){stringifyCount++;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url:payload.url},
    $response:{body:nativeStringify(payload.body)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  return {parseCount,stringifyCount,doneResult};
});
process.stdout.write(nativeStringify(results));
"""
        cases = [
            {"url": "https://api.weibo.cn/2/statuses/show", "body": {"id": 1, "payload": "keep"}},
            {"url": "https://api.weibo.cn/2/statuses/show", "body": {
                "common_struct": {"ad": 1},
                "comment_summary": {"ad": 1},
                "semantic_brand_params": {"ad": 1},
                "reward_info": {"ad": 1},
                "text": {"common_struct": {"ad": 2}},
                "keep": "preserve",
            }},
            {"url": "https://api.weibo.cn/2/video/tiny_stream_video_list", "body": {
                "statuses": [], "tab_list": [], "keep": True,
            }},
            {"url": "https://api.weibo.cn/2/video/tiny_stream_video_list", "body": {
                "statuses": [{"id": 1}], "tab_list": [{"id": 2}], "keep": True,
            }},
            {"url": "https://api.weibo.cn/2/!/huati/discovery_home_bottom_channels", "body": {
                "channelInfo": {"channel_list": [{"title": "推荐"}]}, "keep": True,
            }},
            {"url": "https://api.weibo.cn/2/!/huati/discovery_home_bottom_channels", "body": {
                "button_configs": [{"id": 1}],
                "channelInfo": {"channel_list": [{"title": "广场"}, {"title": "推荐"}]},
                "keep": True,
            }},
        ]
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(cases), capture_output=True, text=True,
            check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)
        for index in (0, 2, 4):
            self.assertEqual(results[index]["parseCount"], 1)
            self.assertEqual(results[index]["stringifyCount"], 0)
            self.assertEqual(results[index]["doneResult"], {})
        for index in (1, 3, 5):
            self.assertEqual(results[index]["parseCount"], 1)
            self.assertEqual(results[index]["stringifyCount"], 1)
            self.assertIn("body", results[index]["doneResult"])

        detail = json.loads(results[1]["doneResult"]["body"])
        for key in ("common_struct", "comment_summary", "semantic_brand_params", "reward_info"):
            self.assertNotIn(key, detail)
        self.assertNotIn("common_struct", detail["text"])
        self.assertEqual(detail["keep"], "preserve")

        video = json.loads(results[3]["doneResult"]["body"])
        self.assertEqual(video["statuses"], [])
        self.assertEqual(video["tab_list"], [])
        self.assertTrue(video["keep"])

        topic = json.loads(results[5]["doneResult"]["body"])
        self.assertNotIn("button_configs", topic)
        self.assertEqual([item["title"] for item in topic["channelInfo"]["channel_list"]], ["推荐"])
        self.assertTrue(topic["keep"])



class WeiboTopicFeedLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_topic_feed_lazy_serialization(source), source)
        self.assertEqual(source.count(WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER), 1)
        damaged = source.replace(WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER, "", 1)
        with self.assertRaisesRegex(ValueError, "partial lazy-serialization state"):
            optimize_topic_feed_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Weibo topic-feed lazy-serialization tests")
    def test_clean_topic_feed_skips_stringify_and_dirty_topic_feed_serializes_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=cases.map(payload=>{
  let parseCount=0,stringifyCount=0,doneResult;
  const trackedJSON={
    parse(raw){parseCount++;return nativeParse(raw);},
    stringify(value){stringifyCount++;return nativeStringify(value);}
  };
  const context={
    JSON:trackedJSON,
    $request:{url:"https://api.weibo.cn/2/statuses/container_timeline_topic?fixture=1"},
    $response:{body:nativeStringify(payload)},
    $done(value){doneResult=value;},
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  return {parseCount,stringifyCount,doneResult};
});
process.stdout.write(nativeStringify(results));
"""
        clean = {
            "items": [{"category": "feed", "data": {"title": {"text": "普通内容"}}}],
            "keep": "unchanged",
        }
        dirty = {
            "header": {"data": {"follow_guide_info": {"show": True}}},
            "items": [
                {"category": "feed", "data": {"title": {"text": "新人导师活动"}}},
                {
                    "category": "group", "itemId": None,
                    "items": [
                        {"data": {"itemid": "tab_search_input", "hotwords": [{"word": "旧热词"}]}},
                        {"data": {"itemid": "remove_me"}},
                    ],
                    "style": {"topHover": "https://example.invalid/bg.png"},
                },
                {
                    "category": "group", "itemId": "regular",
                    "items": [{"data": {"common_struct": {"ad": True}, "keep": 1}}],
                },
                {"category": "other", "data": {"keep": True}},
            ],
            "keep": "preserved",
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps([clean, dirty]),
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)
        self.assertEqual(results[0]["parseCount"], 1)
        self.assertEqual(results[0]["stringifyCount"], 0)
        self.assertEqual(results[0]["doneResult"], {})
        self.assertEqual(results[1]["parseCount"], 1)
        self.assertEqual(results[1]["stringifyCount"], 1)
        output = json.loads(results[1]["doneResult"]["body"])
        self.assertNotIn("follow_guide_info", output["header"]["data"])
        self.assertNotIn("title", output["items"][0]["data"])
        group = output["items"][1]
        self.assertEqual(len(group["items"]), 1)
        self.assertEqual(group["items"][0]["data"]["hotwords"], [{"word": "搜索超话"}])
        self.assertNotIn("topHover", group["style"])
        self.assertNotIn("common_struct", output["items"][2]["items"][0]["data"])
        self.assertEqual(len(output["items"]), 3)
        self.assertEqual(output["keep"], "preserved")
