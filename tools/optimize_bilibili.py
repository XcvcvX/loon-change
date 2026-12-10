#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apply callback-free, scenario-specific compaction to the local Bilibili response script."""
import argparse
import re
from pathlib import Path

MARKER = "// loon-change: Bilibili callback-free response list compaction v1"
PROFILE_REGEX_MARKER = "// loon-change: Bilibili profile URI regex cache v1"
ROUTE_GUARD_MARKER = "// loon-change: Bilibili pre-parse supported-route guard v1"
ROUTE_DISPATCH_MARKER = "// loon-change: Bilibili single-pass route dispatch v1"
SPLASH_NOOP_WRITES_MARKER = "// loon-change: Bilibili splash fixed-field no-op property write elision v1"
PROFILE_VIP_NOOP_WRITES_MARKER = "// loon-change: Bilibili profile VIP scalar no-op property writes v1"
ROUTE_PATHS = (
    "/x/resource/show/tab/",
    "/account/mine?",
    "/account/mine/ipad",
    "/account/myinfo",
    "/feed/index?",
    "/feed/index/story",
    "/search/square",
    "/splash",
    "/pgc/page/",
    "/index/getInfoByRoom",
)
ROUTE_GUARD = """const url = $request.url;
// loon-change: Bilibili pre-parse supported-route guard v1
const isSupportedRoute =
  url.includes("/x/resource/show/tab/") ||
  url.includes("/account/mine?") ||
  url.includes("/account/mine/ipad") ||
  url.includes("/account/myinfo") ||
  url.includes("/feed/index?") ||
  url.includes("/feed/index/story") ||
  url.includes("/search/square") ||
  url.includes("/splash") ||
  url.includes("/pgc/page/") ||
  url.includes("/index/getInfoByRoom");
if (!isSupportedRoute || !$response.body) {
  $done({});
} else {
  let obj = JSON.parse($response.body);"""

HELPER = "  // loon-change: Bilibili callback-free response list compaction v1\n  function bilibiliTabRank(name, mode) {\n    if (mode === \"bottomTab\") {\n      if (name === \"首页\") return 0;\n      if (name === \"动态\") return 1;\n      if (name === \"关注\") return 2;\n      if (name === \"我的\") return 3;\n    } else {\n      if (name === \"推荐\") return 0;\n      if (name === \"热门\") return 1;\n      if (name === \"影视\") return 2;\n      if (name === \"动画\") return 3;\n    }\n    return -1;\n  }\n\n  function compactBilibiliList(items, mode) {\n    const length = items.length;\n    let write = 0;\n\n    if (mode === \"bottomTab\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        const name = item?.name;\n        if (name === \"首页\" || name === \"动态\" || name === \"关注\" || name === \"我的\") {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"homeTab\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        const name = item?.name;\n        if (name === \"推荐\" || name === \"热门\" || name === \"影视\" || name === \"动画\") {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"topMessage\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        if (item?.name === \"消息\") {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"ipadRecommend\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        const id = item.id;\n        if (id === 789 || id === 790) {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"ipadMore\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        const id = item.id;\n        if (id === 797 || id === 798) {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"feedAv\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        if (item?.card_goto === \"av\") {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"pgcBanner\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        if (item?.link?.includes(\"play\")) {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"pgcFunction\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        if (item?.blink?.startsWith(\"bilibili\")) {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else if (mode === \"liveOuterList\") {\n      for (let read = 0; read < length; read++) {\n        const item = items[read];\n        if (item?.biz_id !== 33) {\n          if (write !== read) items[write] = item;\n          write++;\n        }\n      }\n    } else {\n      return items;\n    }\n\n    if (write !== length) {\n      items.length = write;\n      modified = true;\n    }\n\n    if (mode === \"bottomTab\" || mode === \"homeTab\") {\n      let needsSort = false;\n      for (let read = 1; read < write; read++) {\n        if (bilibiliTabRank(items[read - 1]?.name, mode) >\n            bilibiliTabRank(items[read]?.name, mode)) {\n          needsSort = true;\n          break;\n        }\n      }\n      if (needsSort) {\n        modified = true;\n        for (let read = 1; read < write; read++) {\n          const item = items[read];\n          const rank = bilibiliTabRank(item?.name, mode);\n          let insert = read - 1;\n          while (insert >= 0 && bilibiliTabRank(items[insert]?.name, mode) > rank) {\n            items[insert + 1] = items[insert];\n            insert--;\n          }\n          if (insert + 1 !== read) items[insert + 1] = item;\n        }\n      }\n    }\n    return items;\n  }\n\n"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"Bilibili {label} anchor drift: expected 1, found {count}")
    return source.replace(old, new, 1)



def optimize_splash_fixed_field_noop_writes(source: str) -> str:
    """Avoid same-value assignments to every field in an already-clean splash item."""
    required = (
        SPLASH_NOOP_WRITES_MARKER,
        "if (i.duration !== 0) {",
        "if (i.enable_pre_download !== false) {",
        "if (i.begin_time !== 3818332800) {",
        "if (i.end_time !== 3818419199) {",
        "i.duration = 0;",
        "i.enable_pre_download = false;",
        "i.begin_time = 3818332800;",
        "i.end_time = 3818419199;",
    )
    legacy = (
        "if (i.duration !== 0 || i.enable_pre_download !== false ||\n"
        "            i.begin_time !== 3818332800 || i.end_time !== 3818419199) modified = true;\n"
        "        i.duration = 0;"
    )
    if SPLASH_NOOP_WRITES_MARKER in source:
        if (source.count(SPLASH_NOOP_WRITES_MARKER) != 1
                or any(token not in source for token in required)
                or legacy in source):
            raise ValueError("Bilibili splash fixed-field no-op write marker/structure drift")
        return source
    old = (
        "        if (i.duration !== 0 || i.enable_pre_download !== false ||\n"
        "            i.begin_time !== 3818332800 || i.end_time !== 3818419199) modified = true;\n"
        "        i.duration = 0;\n"
        "        i.enable_pre_download = false;\n"
        "        i.begin_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00\n"
        "        i.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59"
    )
    new = (
        "        " + SPLASH_NOOP_WRITES_MARKER + "\n"
        "        if (i.duration !== 0) {\n"
        "          i.duration = 0;\n"
        "          modified = true;\n"
        "        }\n"
        "        if (i.enable_pre_download !== false) {\n"
        "          i.enable_pre_download = false;\n"
        "          modified = true;\n"
        "        }\n"
        "        if (i.begin_time !== 3818332800) {\n"
        "          i.begin_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00\n"
        "          modified = true;\n"
        "        }\n"
        "        if (i.end_time !== 3818419199) {\n"
        "          i.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59\n"
        "          modified = true;\n"
        "        }"
    )
    return replace_once(source, old, new, "splash fixed-field no-op property writes")


def optimize_profile_vip_noop_writes(source: str) -> str:
    """Skip same-value scalar writes in the profile and myinfo VIP branches."""
    required = (
        PROFILE_VIP_NOOP_WRITES_MARKER,
        "function setTrackedValue(target, key, value)",
        'setTrackedValue(obj.data, "vip_type", 2);',
        'setTrackedValue(obj.data.vip, "type", 2);',
        'setTrackedValue(obj.data.vip, "status", 1);',
        'setTrackedValue(obj.data.vip, "due_date", 3818419199);',
        'setTrackedValue(obj.data.vip, "nickname_color", "#FB7299");',
        'setTrackedValue(obj.data.vip, "role", 3);',
        "obj.data.vip.label = {",
    )
    forbidden = (
        "obj.data.vip_type = 2;",
        "obj.data.vip.type = 2;",
        "obj.data.vip.status = 1;",
        "obj.data.vip.due_date = 3818419199;",
        'obj.data.vip.nickname_color = "#FB7299";',
        "obj.data.vip.role = 3;",
    )
    if PROFILE_VIP_NOOP_WRITES_MARKER in source:
        if (source.count(PROFILE_VIP_NOOP_WRITES_MARKER) != 1
                or any(token not in source for token in required)
                or any(token in source for token in forbidden)
                or source.count('setTrackedValue(obj.data.vip, "type", 2);') != 2
                or source.count('setTrackedValue(obj.data.vip, "status", 1);') != 2
                or source.count('setTrackedValue(obj.data.vip, "due_date", 3818419199);') != 2
                or source.count('setTrackedValue(obj.data.vip, "role", 3);') != 2):
            raise ValueError("Bilibili profile VIP no-op write marker/structure drift")
        return source

    helper = (
        "  " + PROFILE_VIP_NOOP_WRITES_MARKER + "\n"
        "  function setTrackedValue(target, key, value) {\n"
        "    if (target[key] !== value) {\n"
        "      target[key] = value;\n"
        "      modified = true;\n"
        "    }\n"
        "  }\n\n"
    )
    source = replace_once(source, "  function deleteTracked(target, key) {",
                          helper + "  function deleteTracked(target, key) {",
                          "profile VIP tracked scalar helper")
    profile_old = """    if (obj?.data?.vip?.status === 0) {
      modified = true;
      obj.data.vip_type = 2;
      obj.data.vip.type = 2;
      obj.data.vip.status = 1;
      obj.data.vip.due_date = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
      obj.data.vip.label = {
        path: "",
        text: "年度大会员",
        label_theme: "annual_vip",
        text_color: "#FFFFFF",
        bg_style: 1,
        bg_color: "#FB7299",
        border_color: "",
        image: "https://i0.hdslb.com/bfs/vip/8d4f8bfc713826a5412a0a27eaaac4d6b9ede1d9.png"
      };
      obj.data.vip.nickname_color = "#FB7299";
      obj.data.vip.role = 3;
    }"""
    profile_new = """    if (obj?.data?.vip?.status === 0) {
      setTrackedValue(obj.data, "vip_type", 2);
      setTrackedValue(obj.data.vip, "type", 2);
      setTrackedValue(obj.data.vip, "status", 1);
      setTrackedValue(obj.data.vip, "due_date", 3818419199); // Unix 时间戳 2090-12-31 23:59:59
      obj.data.vip.label = {
        path: "",
        text: "年度大会员",
        label_theme: "annual_vip",
        text_color: "#FFFFFF",
        bg_style: 1,
        bg_color: "#FB7299",
        border_color: "",
        image: "https://i0.hdslb.com/bfs/vip/8d4f8bfc713826a5412a0a27eaaac4d6b9ede1d9.png"
      };
      modified = true;
      setTrackedValue(obj.data.vip, "nickname_color", "#FB7299");
      setTrackedValue(obj.data.vip, "role", 3);
    }"""
    source = replace_once(source, profile_old, profile_new, "profile VIP scalar writes")
    myinfo_old = """    if (obj?.data?.vip?.status === 0) {
      modified = true;
      obj.data.vip.type = 2;
      obj.data.vip.status = 1;
      obj.data.vip.due_date = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
      obj.data.vip.role = 3;
    }"""
    myinfo_new = """    if (obj?.data?.vip?.status === 0) {
      setTrackedValue(obj.data.vip, "type", 2);
      setTrackedValue(obj.data.vip, "status", 1);
      setTrackedValue(obj.data.vip, "due_date", 3818419199); // Unix 时间戳 2090-12-31 23:59:59
      setTrackedValue(obj.data.vip, "role", 3);
    }"""
    return replace_once(source, myinfo_old, myinfo_new, "myinfo VIP scalar writes")


def validate(source: str) -> str:
    required = (
        MARKER,
        "function bilibiliTabRank(name, mode)",
        "function compactBilibiliList(items, mode, knownLength)",
        "const length = knownLength === undefined ? items.length : knownLength;",
        'compactBilibiliList(obj.data.bottom, "bottomTab");',
        'compactBilibiliList(obj.data.tab, "homeTab");',
        'compactBilibiliList(obj.data.top, "topMessage");',
        'compactBilibiliList(obj.data.items, "feedAv");',
        'compactBilibiliList(obj.data.new_tab_info.outer_list, "liveOuterList");',
        PGC_MODULE_CACHE_MARKER,
        "const modules = obj.result?.modules;",
        "const modulesLength = modules?.length || 0;",
        "const moduleStyle = i?.style;",
        "let moduleId;",
        "const moduleItemsLength = moduleItems?.length || 0;",
        "const splashListLength = splashList.length;",
        SPLASH_NOOP_WRITES_MARKER,
        "if (i.duration !== 0) {",
        "if (i.enable_pre_download !== false) {",
        "if (i.begin_time !== 3818332800) {",
        "if (i.end_time !== 3818419199) {",
        PROFILE_VIP_NOOP_WRITES_MARKER,
        "function setTrackedValue(target, key, value)",
        'setTrackedValue(obj.data, "vip_type", 2);',
        'setTrackedValue(obj.data.vip, "type", 2);',
        'setTrackedValue(obj.data.vip, "status", 1);',
        'setTrackedValue(obj.data.vip, "due_date", 3818419199);',
        'setTrackedValue(obj.data.vip, "nickname_color", "#FB7299");',
        'setTrackedValue(obj.data.vip, "role", 3);',
        PROFILE_COMPACTION_MARKER,
        "const originalSectionLength = sections?.length || 0;",
        "const originalItemsLength = items?.length || 0;",
        "if (itemWrite !== originalItemsLength) {",
        STORY_FEED_LENGTH_MARKER,
        "const items = obj?.data?.items;",
        "const originalItemLength = items?.length || 0;",
        "for (let itemRead = 0; itemRead < originalItemLength; itemRead++) {",
        "if (itemWrite !== originalItemLength) {",
        "if (sectionWrite !== originalSectionLength) {",
    )
    if any(token not in source for token in required):
        raise ValueError("Bilibili callback-free compaction is incomplete")
    if (source.count('setTrackedValue(obj.data.vip, "type", 2);') != 2
            or source.count('setTrackedValue(obj.data.vip, "status", 1);') != 2
            or source.count('setTrackedValue(obj.data.vip, "due_date", 3818419199);') != 2
            or source.count('setTrackedValue(obj.data.vip, "role", 3);') != 2):
        raise ValueError("Bilibili profile VIP routes are not fully guarded")
    if ROUTE_DISPATCH_MARKER in source:
        route_required = (
            "let route = 0;",
            "if (route === 0 || !$response.body)",
            "switch (route) {",
            *tuple(f'url.includes("{path}")' for path in ROUTE_PATHS),
            *tuple(f"route = {index};" for index in range(1, len(ROUTE_PATHS) + 1)),
        )
        if any(token not in source for token in route_required):
            raise ValueError("Bilibili single-pass route dispatch is incomplete")
    else:
        route_required = (
            ROUTE_GUARD_MARKER,
            "const isSupportedRoute =",
            "if (!isSupportedRoute || !$response.body)",
            'url.includes("/index/getInfoByRoom")',
        )
        if any(token not in source for token in route_required):
            raise ValueError("Bilibili pre-parse supported-route guard is incomplete")
    for forbidden in (
        "function filterInPlace(", "filterTracked(", "filterAndSortAllowed(",
        ".forEach(", ".sort(", "for (let i of ", "const modulesLength = modules.length;",
        'i?.style?.startsWith("banner")', 'i?.style?.startsWith("function")',
        "i?.module_id === 241",
        "if (i.duration !== 0 || i.enable_pre_download !== false ||",
        "obj.data.vip_type = 2;", "obj.data.vip.type = 2;",
        "obj.data.vip.status = 1;", "obj.data.vip.due_date = 3818419199;",
        'obj.data.vip.nickname_color = "#FB7299";', "obj.data.vip.role = 3;",
    ):
        if forbidden in source:
            raise ValueError(f"Bilibili callback/iterator path remains: {forbidden}")
    if source.count(MARKER) != 1:
        raise ValueError("Bilibili callback-free marker count changed")
    return source


def optimize_profile_uri_regexes(source: str) -> str:
    if PROFILE_REGEX_MARKER in source:
        required = (
            r"const USER_CENTER_FEEDBACK_URI_RE = /user_center\/feedback/;",
            r"const USER_CENTER_SETTING_URI_RE = /user_center\/setting/;",
            "USER_CENTER_FEEDBACK_URI_RE.test(i?.uri)",
            "USER_CENTER_SETTING_URI_RE.test(i?.uri)",
        )
        if source.count(PROFILE_REGEX_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Bilibili profile URI regex cache drift")
        dispatch = source.split("// loon-change: Bilibili hot-loop scalar membership v1", 1)[1]
        story = dispatch.split('url.includes("/account/mine?")', 1)[1].split('url.includes("/account/mine/ipad")', 1)[0]
        if r"/user_center\/feedback/g.test" in story or r"/user_center\/setting/g.test" in story:
            raise ValueError("Bilibili profile URI regex literals remain in item loop")
        return source

    anchor = "// loon-change: Bilibili hot-loop scalar membership v1\n"
    if source.count(anchor) != 1:
        raise ValueError("Bilibili profile URI regex insertion anchor drift")
    source = source.replace(
        anchor,
        PROFILE_REGEX_MARKER + "\n"
        r"  const USER_CENTER_FEEDBACK_URI_RE = /user_center\/feedback/;" + "\n"
        r"  const USER_CENTER_SETTING_URI_RE = /user_center\/setting/;" + "\n\n"
        + anchor,
        1,
    )
    source = replace_once(
        source,
        r"if (/user_center\/feedback/g.test(i?.uri)) {",
        "if (USER_CENTER_FEEDBACK_URI_RE.test(i?.uri)) {",
        "story feedback URI regex",
    )
    source = replace_once(
        source,
        r"} else if (/user_center\/setting/g.test(i?.uri)) {",
        "} else if (USER_CENTER_SETTING_URI_RE.test(i?.uri)) {",
        "story setting URI regex",
    )
    return source



PROFILE_COMPACTION_MARKER = "// loon-change: Bilibili profile compaction array length snapshot v1"


def optimize_profile_compaction(source: str) -> str:
    required = (
        PROFILE_COMPACTION_MARKER,
        "const sections = obj?.data?.sections_v2;",
        "const originalSectionLength = sections?.length || 0;",
        "for (let sectionRead = 0; sectionRead < originalSectionLength; sectionRead++)",
        "const items = item?.items;",
        "const originalItemsLength = items?.length || 0;",
        "if (itemWrite !== originalItemsLength) {",
        "if (sectionWrite !== originalSectionLength) {",
    )
    forbidden = (
        "for (let sectionRead = 0, sectionLength = sections.length;",
        "if (obj?.data?.sections_v2?.length > 0) {",
        "if (item?.items?.length > 0) {",
        "items.length = itemWrite;\n                if (itemWrite !== originalItemsLength) modified = true;",
        "sections.length = sectionWrite;\n    if (sectionWrite !== originalSectionLength) modified = true;",
    )
    if PROFILE_COMPACTION_MARKER in source:
        if (source.count(PROFILE_COMPACTION_MARKER) != 1
                or any(token not in source for token in required)
                or any(token in source for token in forbidden)):
            raise ValueError("Bilibili profile compaction length guard drift")
        return source

    replacements = (
        (
            "  if (obj?.data?.sections_v2?.length > 0) {\n"
            "    const sections = obj.data.sections_v2;\n"
            "    const originalSectionLength = sections.length;",
            "  " + PROFILE_COMPACTION_MARKER + "\n"
            "  const sections = obj?.data?.sections_v2;\n"
            "  const originalSectionLength = sections?.length || 0;\n"
            "  if (originalSectionLength > 0) {",
            "profile sections reference and length cache",
        ),
        (
            "    for (let sectionRead = 0, sectionLength = sections.length; sectionRead < sectionLength; sectionRead++) {",
            "    for (let sectionRead = 0; sectionRead < originalSectionLength; sectionRead++) {",
            "profile sections loop length reuse",
        ),
        (
            "              if (item?.items?.length > 0) {\n"
            "                const items = item.items;\n"
            "                const originalItemsLength = items.length;",
            "              const items = item?.items;\n"
            "              const originalItemsLength = items?.length || 0;\n"
            "              if (originalItemsLength > 0) {",
            "profile nested items reference and length cache",
        ),
        (
            "                items.length = itemWrite;\n"
            "                if (itemWrite !== originalItemsLength) modified = true;",
            "                if (itemWrite !== originalItemsLength) {\n"
            "                  items.length = itemWrite;\n"
            "                  modified = true;\n"
            "                }",
            "profile nested array length write guard",
        ),
        (
            "    sections.length = sectionWrite;\n"
            "    if (sectionWrite !== originalSectionLength) modified = true;",
            "    if (sectionWrite !== originalSectionLength) {\n"
            "      sections.length = sectionWrite;\n"
            "      modified = true;\n"
            "    }",
            "profile outer array length write guard",
        ),
    )
    for old, new, label in replacements:
        source = replace_once(source, old, new, label)
    if any(token not in source for token in required) or any(token in source for token in forbidden):
        raise ValueError("Bilibili profile compaction length guard postcondition failed")
    return source


STORY_FEED_LENGTH_MARKER = "// loon-change: Bilibili story-feed array length single-read v1"
PGC_MODULE_CACHE_MARKER = "// loon-change: Bilibili PGC module reference and length cache v1"

def optimize_story_feed_single_length(source: str) -> str:
    """Read the vertical story-feed array length once and skip no-op length writes."""
    if ROUTE_DISPATCH_MARKER in source:
        start_token = "case 6: {"
        end_token = "case 7: {"
    else:
        start_token = '} else if (url.includes("/feed/index/story")) {'
        end_token = '} else if (url.includes("/search/square")) {'
    if source.count(start_token) != 1 or source.count(end_token) != 1:
        raise ValueError("Bilibili story-feed route boundary drift")
    start = source.index(start_token)
    end = source.index(end_token, start)
    block = source[start:end]
    required = (
        STORY_FEED_LENGTH_MARKER,
        "const items = obj?.data?.items;",
        "const originalItemLength = items?.length || 0;",
        "if (originalItemLength > 0) {",
        "for (let itemRead = 0; itemRead < originalItemLength; itemRead++) {",
        "if (itemWrite !== originalItemLength) {",
        "items.length = itemWrite;",
        "modified = true;",
    )
    forbidden = (
        "if (obj?.data?.items?.length > 0) {",
        "const originalItemLength = items.length;",
        "itemLength = items.length",
        "items.length = itemWrite;\n    if (itemWrite !== originalItemLength) modified = true;",
    )
    if STORY_FEED_LENGTH_MARKER in block:
        if block.count(STORY_FEED_LENGTH_MARKER) != 1 or any(token not in block for token in required) or any(token in block for token in forbidden):
            raise ValueError("Bilibili story-feed length-cache marker/structure drift")
        return source
    block = replace_once(block, """  if (obj?.data?.items?.length > 0) {
    // vertical_live 直播内容
    // vertical_pgc 大会员专享
    const items = obj.data.items;
    const originalItemLength = items.length;""", """  // loon-change: Bilibili story-feed array length single-read v1
  const items = obj?.data?.items;
  const originalItemLength = items?.length || 0;
  if (originalItemLength > 0) {
    // vertical_live 直播内容
    // vertical_pgc 大会员专享""", "story-feed array reference and length cache")
    block = replace_once(block,
        "for (let itemRead = 0, itemLength = items.length; itemRead < itemLength; itemRead++) {",
        "for (let itemRead = 0; itemRead < originalItemLength; itemRead++) {",
        "story-feed loop length reuse")
    block = replace_once(block,
        "    items.length = itemWrite;\n    if (itemWrite !== originalItemLength) modified = true;",
        "    if (itemWrite !== originalItemLength) {\n      items.length = itemWrite;\n      modified = true;\n    }",
        "story-feed no-op length-write guard")
    if any(token not in block for token in required) or any(token in block for token in forbidden):
        raise ValueError("Bilibili story-feed length-cache postcondition failed")
    return source[:start] + block + source[end:]



def optimize_pgc_module_cache_routed(source: str) -> str:
    """Preserve PGC optimizer/idempotence coverage after outer route dispatch is cached."""
    start = "  case 9: {"
    end = "  case 10: {"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Bilibili PGC route-dispatch boundary drift")
    left = source.index(start)
    right = source.index(end, left)
    block = source[left:right]
    required = (
        PGC_MODULE_CACHE_MARKER,
        "const modules = obj.result?.modules;",
        "const modulesLength = modules?.length || 0;",
        "const moduleStyle = i?.style;",
        "let moduleId;",
        "else if ((moduleId = i?.module_id) === 241 || moduleId === 1283 ||",
        "const moduleItems = i.items;",
        "const moduleItemsLength = moduleItems?.length || 0;",
        'compactBilibiliList(moduleItems, "pgcBanner", moduleItemsLength);',
        'compactBilibiliList(moduleItems, "pgcFunction", moduleItemsLength);',
    )
    if PGC_MODULE_CACHE_MARKER in block:
        if block.count(PGC_MODULE_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Bilibili PGC module cache marker/structure drift")
        return source

    legacy = '''  case 9: {
  // 观影页
  if (obj.result?.modules?.length > 0) {
    const modules = obj.result.modules;
    const modulesLength = modules.length;
    for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {
      const i = modules[moduleRead];
      if (i?.style?.startsWith("banner")) {
        if (i?.items?.length > 0) {
          compactBilibiliList(i.items, "pgcBanner");
        }
      } else if (i?.style?.startsWith("function")) {
        if (i?.items?.length > 0) {
          compactBilibiliList(i.items, "pgcFunction");
        }
      } else if (i?.module_id === 241 || i?.module_id === 1283 ||
                 i?.module_id === 1284 || i?.module_id === 1441) {
        if (i?.items?.length > 0) {
          i.items = [];
          modified = true;
        }
      } else if (i?.style?.startsWith("tip")) {
        if (i?.items?.length > 0) {
          i.items = [];
          modified = true;
        }
      }
    }
  }
    break;
  }'''
    optimized = '''  case 9: {
  // 观影页
  // loon-change: Bilibili PGC module reference and length cache v1
  const modules = obj.result?.modules;
  const modulesLength = modules?.length || 0;
  if (modulesLength > 0) {
    for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {
      const i = modules[moduleRead];
      const moduleStyle = i?.style;
      let moduleId;
      if (moduleStyle?.startsWith("banner")) {
        const moduleItems = i.items;
        const moduleItemsLength = moduleItems?.length || 0;
        if (moduleItemsLength > 0) {
          compactBilibiliList(moduleItems, "pgcBanner", moduleItemsLength);
        }
      } else if (moduleStyle?.startsWith("function")) {
        const moduleItems = i.items;
        const moduleItemsLength = moduleItems?.length || 0;
        if (moduleItemsLength > 0) {
          compactBilibiliList(moduleItems, "pgcFunction", moduleItemsLength);
        }
      } else if ((moduleId = i?.module_id) === 241 || moduleId === 1283 ||
                 moduleId === 1284 || moduleId === 1441) {
        const moduleItems = i?.items;
        if (moduleItems?.length > 0) {
          i.items = [];
          modified = true;
        }
      } else if (moduleStyle?.startsWith("tip")) {
        const moduleItems = i?.items;
        if (moduleItems?.length > 0) {
          i.items = [];
          modified = true;
        }
      }
    }
  }

    break;
  }'''
    if block.count(legacy) != 1:
        raise ValueError("Bilibili PGC route-dispatch legacy module-walker anchor drift")
    source = source[:left] + block.replace(legacy, optimized, 1) + source[right:]

    helper_old = "function compactBilibiliList(items, mode) {\n    const length = items.length;"
    helper_new = "function compactBilibiliList(items, mode, knownLength) {\n    const length = knownLength === undefined ? items.length : knownLength;"
    if source.count(helper_old) != 1:
        raise ValueError("Bilibili compactor length-cache helper anchor drift")
    return source.replace(helper_old, helper_new, 1)


def optimize_pgc_module_cache(source: str) -> str:
    """Cache PGC modules, per-module references and array lengths in the module walker."""
    if ROUTE_DISPATCH_MARKER in source:
        return optimize_pgc_module_cache_routed(source)
    marker = PGC_MODULE_CACHE_MARKER
    start = '} else if (url.includes("/pgc/page/")) {'
    end = '} else if (url.includes("/index/getInfoByRoom")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Bilibili PGC route boundary drift")
    left = source.index(start)
    right = source.index(end, left)
    block = source[left:right]

    required = (
        marker,
        "const modules = obj.result?.modules;",
        "const modulesLength = modules?.length || 0;",
        "const moduleStyle = i?.style;",
        "let moduleId;",
        "else if ((moduleId = i?.module_id) === 241 || moduleId === 1283 ||",
        "const moduleItems = i.items;",
        "const moduleItemsLength = moduleItems?.length || 0;",
        'compactBilibiliList(moduleItems, "pgcBanner", moduleItemsLength);',
        'compactBilibiliList(moduleItems, "pgcFunction", moduleItemsLength);',
        "for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {",
    )
    if marker in block:
        if block.count(marker) != 1 or any(token not in block for token in required):
            raise ValueError("Bilibili PGC module cache marker/structure drift")
        if any(token in block for token in (
            "obj.result?.modules?.length",
            "const modulesLength = modules.length;",
            'i?.style?.startsWith("banner")',
            'i?.style?.startsWith("function")',
            "i?.module_id === 241",
            'compactBilibiliList(i.items, "pgcBanner")',
            'compactBilibiliList(i.items, "pgcFunction")',
        )):
            raise ValueError("Bilibili legacy PGC module reads remain")
        return source

    old_block = '''} else if (url.includes("/pgc/page/")) {
  // 观影页
  if (obj.result?.modules?.length > 0) {
    const modules = obj.result.modules;
    const modulesLength = modules.length;
    for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {
      const i = modules[moduleRead];
      if (i?.style?.startsWith("banner")) {
        if (i?.items?.length > 0) {
          compactBilibiliList(i.items, "pgcBanner");
        }
      } else if (i?.style?.startsWith("function")) {
        if (i?.items?.length > 0) {
          compactBilibiliList(i.items, "pgcFunction");
        }
      } else if (i?.module_id === 241 || i?.module_id === 1283 ||
                 i?.module_id === 1284 || i?.module_id === 1441) {
        if (i?.items?.length > 0) {
          i.items = [];
          modified = true;
        }
      } else if (i?.style?.startsWith("tip")) {
        if (i?.items?.length > 0) {
          i.items = [];
          modified = true;
        }
      }
    }
  }'''
    new_block = '''} else if (url.includes("/pgc/page/")) {
  // 观影页
  // loon-change: Bilibili PGC module reference and length cache v1
  const modules = obj.result?.modules;
  const modulesLength = modules?.length || 0;
  if (modulesLength > 0) {
    for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {
      const i = modules[moduleRead];
      const moduleStyle = i?.style;
      let moduleId;
      if (moduleStyle?.startsWith("banner")) {
        const moduleItems = i.items;
        const moduleItemsLength = moduleItems?.length || 0;
        if (moduleItemsLength > 0) {
          compactBilibiliList(moduleItems, "pgcBanner", moduleItemsLength);
        }
      } else if (moduleStyle?.startsWith("function")) {
        const moduleItems = i.items;
        const moduleItemsLength = moduleItems?.length || 0;
        if (moduleItemsLength > 0) {
          compactBilibiliList(moduleItems, "pgcFunction", moduleItemsLength);
        }
      } else if ((moduleId = i?.module_id) === 241 || moduleId === 1283 ||
                 moduleId === 1284 || moduleId === 1441) {
        const moduleItems = i?.items;
        if (moduleItems?.length > 0) {
          i.items = [];
          modified = true;
        }
      } else if (moduleStyle?.startsWith("tip")) {
        const moduleItems = i?.items;
        if (moduleItems?.length > 0) {
          i.items = [];
          modified = true;
        }
      }
    }
  }'''
    if block.count(old_block) != 1:
        raise ValueError("Bilibili PGC legacy module-walker anchor drift")
    source = source[:left] + block.replace(old_block, new_block, 1) + source[right:]

    helper_old = "  function compactBilibiliList(items, mode) {\n    const length = items.length;"
    helper_new = "  function compactBilibiliList(items, mode, knownLength) {\n    const length = knownLength === undefined ? items.length : knownLength;"
    if source.count(helper_old) != 1:
        raise ValueError("Bilibili compactor length-cache helper anchor drift")
    source = source.replace(helper_old, helper_new, 1)

    block_start = source.index(start)
    block_end = source.index(end, block_start)
    block = source[block_start:block_end]
    if any(token not in block for token in required):
        raise ValueError("Bilibili PGC module-cache postcondition failed")
    return source


def optimize_preparse_route_guard(source: str) -> str:
    routes = (
        '/x/resource/show/tab/', '/account/mine?', '/account/mine/ipad',
        '/account/myinfo', '/feed/index?', '/feed/index/story', '/search/square',
        '/splash', '/pgc/page/', '/index/getInfoByRoom',
    )
    if ROUTE_GUARD_MARKER in source:
        guard = source.split(ROUTE_GUARD_MARKER, 1)[1].split("if (!isSupportedRoute", 1)[0]
        if source.count(ROUTE_GUARD_MARKER) != 1 or any(f'url.includes("{route}")' not in guard for route in routes):
            raise ValueError("Bilibili pre-parse route guard drift")
        if "if (!isSupportedRoute || !$response.body)" not in source:
            raise ValueError("Bilibili pre-parse route guard is not before JSON.parse")
        return source
    anchor = "const url = $request.url;\nif (!$response.body) {\n  $done({});\n} else {\n  let obj = JSON.parse($response.body);"
    if source.count(anchor) != 1:
        raise ValueError("Bilibili pre-parse route guard insertion anchor drift")
    return source.replace(anchor, ROUTE_GUARD, 1)



def validate_single_pass_route_dispatch(source: str) -> str:
    """Fail closed if the cached route classifier and switch drift apart."""
    if source.count(ROUTE_DISPATCH_MARKER) != 1:
        raise ValueError("Bilibili single-pass route dispatch marker count changed")
    classifier = source.split(ROUTE_DISPATCH_MARKER, 1)[1].split(
        "if (route === 0 || !$response.body)", 1
    )[0]
    for index, path in enumerate(ROUTE_PATHS, 1):
        if classifier.count(f'url.includes("{path}")') != 1:
            raise ValueError(f"Bilibili route classifier changed: {path}")
        if classifier.count(f"route = {index};") != 1:
            raise ValueError(f"Bilibili route assignment changed: {index}")
    if "const isSupportedRoute" in source or "if (!isSupportedRoute" in source:
        raise ValueError("Bilibili legacy supported-route guard remains")
    if source.count("switch (route) {") != 1:
        raise ValueError("Bilibili cached route switch count changed")
    dispatch = source.split("// loon-change: Bilibili hot-loop scalar membership v1", 1)[1]
    if "url.includes(" in dispatch:
        raise ValueError("Bilibili response branches still rescan the request URL")
    cases = re.findall(r"^\s*case (\d+): \{$", dispatch, re.M)
    if [int(value) for value in cases] != list(range(1, len(ROUTE_PATHS) + 1)):
        raise ValueError("Bilibili route switch inventory/order changed")
    return source


def optimize_single_pass_route_dispatch(source: str) -> str:
    """Classify supported response routes once and dispatch by the cached integer."""
    if ROUTE_DISPATCH_MARKER in source:
        return validate_single_pass_route_dispatch(source)
    if ROUTE_GUARD_MARKER not in source:
        raise ValueError("Bilibili pre-parse route guard is required before route dispatch")

    guard_start = source.index(ROUTE_GUARD_MARKER)
    guard_end = source.index("if (!isSupportedRoute || !$response.body) {", guard_start)
    classifier_lines = [ROUTE_DISPATCH_MARKER, "let route = 0;"]
    for index, path in enumerate(ROUTE_PATHS, 1):
        keyword = "if" if index == 1 else "else if"
        classifier_lines.extend((
            f'{keyword} (url.includes("{path}")) {{',
            f"  route = {index};",
            "}",
        ))
    source = source[:guard_start] + "\n".join(classifier_lines) + "\n" + source[guard_end:]
    source = replace_once(
        source,
        "if (!isSupportedRoute || !$response.body) {",
        "if (route === 0 || !$response.body) {",
        "route dispatch pre-parse guard",
    )

    dispatch_anchor = (
        '// loon-change: Bilibili hot-loop scalar membership v1\n'
        'if (url.includes("/x/resource/show/tab/")) {'
    )
    dispatch_replacement = (
        '// loon-change: Bilibili hot-loop scalar membership v1\n'
        'switch (route) {\n  case 1: {'
    )
    source = replace_once(source, dispatch_anchor, dispatch_replacement, "route switch start")
    for index, path in enumerate(ROUTE_PATHS[1:], 2):
        old = f'}} else if (url.includes("{path}")) {{'
        new = f'\n    break;\n  }}\n  case {index}: {{'
        source = replace_once(source, old, new, f"route switch case {index}")

    end_anchor = '\n}\n\n$done(modified ? {body: JSON.stringify(obj)} : {});'
    end_replacement = '\n    break;\n  }\n}\n\n$done(modified ? {body: JSON.stringify(obj)} : {});'
    source = replace_once(source, end_anchor, end_replacement, "route switch close")
    return validate_single_pass_route_dispatch(source)


def optimize_source(source: str) -> str:
    if ROUTE_DISPATCH_MARKER in source:
        source = optimize_profile_vip_noop_writes(source)
        source = optimize_splash_fixed_field_noop_writes(source)
        return validate_single_pass_route_dispatch(validate(source))
    if MARKER in source:
        source = optimize_profile_vip_noop_writes(source)
        source = optimize_splash_fixed_field_noop_writes(source)
        prepared = optimize_preparse_route_guard(validate(
            optimize_pgc_module_cache(
                optimize_story_feed_single_length(
                    optimize_profile_compaction(optimize_profile_uri_regexes(source))
                )
            )
        ))
        return optimize_single_pass_route_dispatch(prepared)

    start_token = "  function filterInPlace(items, predicate) {"
    end_token = "  function deleteTracked(target, key) {"
    if source.count(start_token) != 1 or source.count(end_token) != 1:
        raise ValueError("Bilibili generic filter helper boundary changed; refusing rewrite")
    start = source.index(start_token)
    end = source.index(end_token, start)
    source = source[:start] + "  let modified = false;\n\n" + HELPER + end_token + source[end + len(end_token):]

    sort_start = source.index("  function filterAndSortAllowed(items, allowedNames) {")
    hot_marker = source.index("// loon-change: Bilibili hot-loop scalar membership v1", sort_start)
    source = source[:sort_start] + source[hot_marker:]

    replacements = (
        ('    const sortLists = ["首页", "动态", "关注", "我的"];\n    filterAndSortAllowed(obj.data.bottom, sortLists);',
         '    compactBilibiliList(obj.data.bottom, "bottomTab");', "bottom tab"),
        ('    const sortLists = ["推荐", "热门", "影视", "动画"];\n    filterAndSortAllowed(obj.data.tab, sortLists);',
         '    compactBilibiliList(obj.data.tab, "homeTab");', "home tab"),
        ('    filterTracked(obj.data.top, (i) => i?.name === "消息");',
         '    compactBilibiliList(obj.data.top, "topMessage");', "top message"),
        ('  const del = ["rework_v1", "vip_section", "vip_section_v2"];\n  for (let i of del) {\n    // 不必要项目\n    deleteTracked(obj.data, i);\n  }',
         '  // 不必要项目\n  deleteTracked(obj.data, "rework_v1");\n  deleteTracked(obj.data, "vip_section");\n  deleteTracked(obj.data, "vip_section_v2");', "profile removals"),
        ('    const itemList = [789, 790];\n    filterTracked(obj.data.ipad_recommend_sections, (i) => itemList.includes(i.id));',
         '    compactBilibiliList(obj.data.ipad_recommend_sections, "ipadRecommend");', "iPad recommend"),
        ('    const itemList = [797, 798];\n    filterTracked(obj.data.ipad_more_sections, (i) => itemList.includes(i.id));',
         '    compactBilibiliList(obj.data.ipad_more_sections, "ipadMore");', "iPad more"),
        ('    filterTracked(obj.data.items, (i) => i?.card_goto === "av");',
         '    compactBilibiliList(obj.data.items, "feedAv");', "feed index"),
        ('    item.forEach((i) => {\n      deleteTracked(obj.data, i);\n    });',
         '    deleteTracked(obj.data, "account");\n    deleteTracked(obj.data, "event_list");\n    deleteTracked(obj.data, "preload");\n    deleteTracked(obj.data, "show");', "splash fields"),
        ('    const item = ["account", "event_list", "preload", "show"];\\n    deleteTracked(obj.data, "account");',
         '    deleteTracked(obj.data, "account");', "splash temporary array"),
        ('      for (let i of obj.data.list) {\n        if (i.duration !== 0 || i.enable_pre_download !== false ||\n            i.begin_time !== 3818332800 || i.end_time !== 3818419199) modified = true;\n        i.duration = 0;\n        i.enable_pre_download = false;\n        i.begin_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00\n        i.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59\n      }',
         '      const splashList = obj.data.list;\n      const splashListLength = splashList.length;\n      for (let splashIndex = 0; splashIndex < splashListLength; splashIndex++) {\n        const i = splashList[splashIndex];\n        if (i.duration !== 0 || i.enable_pre_download !== false ||\n            i.begin_time !== 3818332800 || i.end_time !== 3818419199) modified = true;\n        i.duration = 0;\n        i.enable_pre_download = false;\n        i.begin_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00\n        i.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59\n      }', "splash list"),
        ('          filterTracked(i.items, (ii) => ii?.link?.includes("play"));',
         '          compactBilibiliList(i.items, "pgcBanner");', "PGC banner"),
        ('          filterTracked(i.items, (ii) => ii?.blink?.startsWith("bilibili"));',
         '          compactBilibiliList(i.items, "pgcFunction");', "PGC function"),
        ('    filterTracked(obj.data.new_tab_info.outer_list, (i) => i?.biz_id !== 33);',
         '    compactBilibiliList(obj.data.new_tab_info.outer_list, "liveOuterList");', "live tabs"),
    )
    for old, new, label in replacements:
        source = replace_once(source, old, new, label)

    pgc_start = source.index('} else if (url.includes("/pgc/page/")) {')
    pgc_end = source.index('} else if (url.includes("/index/getInfoByRoom")) {', pgc_start)
    pgc = source[pgc_start:pgc_end]
    pgc = replace_once(
        pgc,
        "    obj.result.modules.forEach((i) => {",
        "    const modules = obj.result.modules;\n    const modulesLength = modules.length;\n    for (let moduleRead = 0; moduleRead < modulesLength; moduleRead++) {\n      const i = modules[moduleRead];",
        "PGC module loop",
    )
    pgc = replace_once(pgc, "    });\n  }\n", "    }\n  }\n", "PGC module loop close")
    source = source[:pgc_start] + pgc + source[pgc_end:]
    prepared = optimize_preparse_route_guard(validate(
        optimize_profile_vip_noop_writes(
            optimize_splash_fixed_field_noop_writes(
                optimize_story_feed_single_length(
                    optimize_profile_compaction(optimize_profile_uri_regexes(source))
                )
            )
        )
    ))
    return optimize_single_pass_route_dispatch(prepared)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    path = Path(args.source)
    path.write_text(optimize_source(path.read_text(encoding="utf-8")), encoding="utf-8")
    print("Bilibili callback-free response list compaction applied")


if __name__ == "__main__":
    main()
