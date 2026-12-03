#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a guarded, in-place local Amap R-Store response handler."""
import argparse
import json
import re
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/amap.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/amap/amap.js"
MARKER = "// loon-change: Amap R-Store local fast path; upstream zirawell/R-Store@"
GUARD_MARKER = "// loon-change: Amap R-Store supported-route guard v1"
SCALAR_MARKER = "// loon-change: Amap scalar membership hot loops v1"
TRACKING_MARKER = "// loon-change: Amap mutation-aware lazy serialization v1"
DEFERRED_HELPERS_MARKER = "// loon-change: Amap deferred supported-route helpers v1"
DYNAMIC_MATCHER_MARKER = "// loon-change: Amap shared dynamic ad matcher v1"
ROUTE_INFO_MARKER = "// loon-change: Amap routeInfo cached nested references v1"
ROUTE_PLAN_MARKER = "// loon-change: Amap routePlan cached nested references v1"
COMPACTION_MARKER = "// loon-change: Amap specialized in-place compaction v1"
AF_NEARBY_MARKER = "// loon-change: Amap af-nearby promotion cleanup v1"
HOTWORD_MARKER = "// loon-change: Amap hotWordWithIcon cleanup v1"
BEFORENAVI_MARKER = "// loon-change: Amap beforeNavi bottom-tip cleanup v1"
NODEFAAS_MARKER = "// loon-change: Amap nodefaasv3 merged profile cleanup v1"
NODEFAAS_SINGLE_PASS_MARKER = "// loon-change: Amap nodefaasv3 single-pass profile cleanup v1"
NODEFAAS_PROFILE_ARRAY_MARKER = "// loon-change: Amap nodefaasv3 profile card-list reference cache v1"
SPLASH_CREATIVE_CACHE_MARKER = "// loon-change: Amap splash creative nested reference cache v1"
DYNAMIC_MATCHER_LITERAL = "/ads-\\d+/.test(i?.dynamic_id_s)"
DYNAMIC_MATCHER_CALL = "AMAP_AD_DYNAMIC_ID.test(i?.dynamic_id_s)"
DYNAMIC_MATCHER_ITEM_LITERAL = "/ads-\\d+/.test(item?.dynamic_id_s)"
DYNAMIC_MATCHER_ITEM_CALL = "AMAP_AD_DYNAMIC_ID.test(item?.dynamic_id_s)"
TRACKING_HELPER = """// loon-change: Amap mutation-aware lazy serialization v1
let modified = false;
function sameValue(current, next) {
  if (Object.is(current, next)) return true;
  if (Array.isArray(next)) return Array.isArray(current) && current.length === next.length && next.length === 0;
  if (!next || typeof next !== "object" || !current || typeof current !== "object" || Array.isArray(current)) return false;
  let count = 0;
  for (const key in next) {
    if (!Object.prototype.hasOwnProperty.call(next, key)) continue;
    count++;
    if (!Object.prototype.hasOwnProperty.call(current, key) || !Object.is(current[key], next[key])) return false;
  }
  for (const key in current) {
    if (Object.prototype.hasOwnProperty.call(current, key)) count--;
  }
  return count === 0;
}
function setIfDifferent(target, key, value) {
  if (sameValue(target[key], value)) return false;
  target[key] = value;
  modified = true;
  return true;
}
function deleteIfPresent(target, key) {
  if (!Object.prototype.hasOwnProperty.call(target, key)) return false;
  delete target[key];
  modified = true;
  return true;
}
"""
HELPER = """function compactInPlace(items, mode) {
  const length = items.length;
  let write = 0;

  if (mode === "withoutSchema") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (!item || !Object.prototype.hasOwnProperty.call(item, "schema")) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "homeCards") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "ContinueNavigationCard" || key === "FrequentLocation" || key === "LoginCard") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "findCar") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.dataKey === "FindCarVirtualCard") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "dynamicAds") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (!AMAP_AD_DYNAMIC_ID.test(item?.dynamic_id_s)) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "nonMusic") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.biz_type !== "music") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrder") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "MyOrderCard" || key === "MineNewFootprintCard" || key === "MineNewBEntranceCardV4") {
        if (key === "MineNewBEntranceCardV4") {
          // loon-change: Amap nodefaasv3 single-pass profile cleanup v1
          // loon-change: Amap nodefaasv3 merged profile cleanup v1
          const content = item.content;
          const entranceList1 = content?.entranceList_1;
          if (Array.isArray(entranceList1)) {
            compactInPlace(entranceList1, "myOrderEntrance1");
          }
          const entranceList2 = content?.entranceList_2;
          if (Array.isArray(entranceList2)) {
            compactInPlace(entranceList2, "myOrderEntrance2");
          }
        }
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance1") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const id = item?.id;
      if (id === 7 || id === 8 || id === 10 || id === 17) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance2") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const id = item?.id;
      if (id === 1 || id === 32 || id === 9 || id === 14) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "nearbyModules") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item === "head" || item === "search_hot_words" || item === "feed_rec") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "searchContent") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const itemType = item?.item_type;
      if (itemType !== "brandAdCard" && itemType !== "toplist_al") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "suggestions") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const tip = item?.tip;
      // loon-change: Amap suggestion scalar property cache v1
      const datatypeSpec = tip?.datatype_spec;
      const resultType = tip?.result_type;
      const taskTag = tip?.task_tag;
      if (
        datatypeSpec !== "12" &&
        resultType !== "ad" &&
        resultType !== "poi_ad" &&
        resultType !== "toplist" &&
        taskTag !== "ad" &&
        taskTag !== "exct_query_sug_merge_theme" &&
        taskTag !== "query_sug_merge_theme" &&
        taskTag !== "sp"
      ) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "citySuggestions") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const tip = item?.tip;
      // loon-change: Amap suggestion scalar property cache v1
      const datatypeSpec = tip?.datatype_spec;
      const resultType = tip?.result_type;
      if (
        datatypeSpec !== "12" &&
        resultType !== "ad" &&
        resultType !== "poi_ad"
      ) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else {
    return false;
  }

  if (write !== length) {
    items.length = write;
    modified = true;
    return true;
  }
  return false;
}
"""
FILTER_ASSIGNMENT = re.compile(r"([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*=\s*\1\.filter\s*\(")
ROUTE_GUARD = """// loon-change: Amap R-Store supported-route guard v1
const shouldProcess =
  url.includes("/aos/perception/publicTravel/beforeNavi") ||
  url.includes("/bus/plan/integrate") ||
  url.includes("/c3frontend/af-hotel/page/main") ||
  url.includes("/c3frontend/af-launch/page/main") ||
  url.includes("/c3frontend/af-nearby/nearby") ||
  url.includes("/perception/drive/routeInfo") ||
  url.includes("/perception/drive/routePlan") ||
  url.includes("/shield/search/common/coupon/info") ||
  url.includes("/shield/search/poi/detail") ||
  url.includes("/shield/search_business/process/marketingOperationStructured") ||
  url.includes("/shield/search_poi/homepage") ||
  url.includes("/shield/search_poi/search/sp") ||
  url.includes("/shield/search_poi/mps") ||
  url.includes("/shield/search_poi/sug") ||
  url.includes("/shield/search_poi/tips_operation_location") ||
  url.includes("/faas/amap-navigation/card-service-plan-home") ||
  url.includes("/faas/amap-navigation/main-page") ||
  url.includes("/shield/frogserver/aocs/updatable/1") ||
  url.includes("/shield/dsp/profile/index/nodefaasv") ||
  url.includes("/shield/search/nearbyrec_smart") ||
  url.includes("/boss/car/order/content_info") ||
  url.includes("/boss/order_web/friendly_information") ||
  url.includes("/promotion-web/resource") ||
  url.includes("/sharedtrip/taxi/order_detail_car_tips") ||
  url.includes("/shield/search_bff/hotword") ||
  url.includes("/valueadded/alimama/splash_screen") ||
  url.includes("/shield/dsp/profile/index/nodefaasv3") ||
  url.includes("/shield/frogserver/aocs/updatable/");
if (!shouldProcess) {
  $done({});
} else {
"""


ARRAY_MARKER = "// loon-change: Amap hoisted static filter arrays v1"
STATIC_ARRAY_PATTERN = re.compile(
    r"""(\[(?:\s*(?:"[^"\n]*"|'[^'\n]*'|-?\d+)\s*,?)+\s*\])\?\.includes\(([^()\n]*)\)"""
)

ROUTE_LOCAL_ARRAY_MARKER = "// loon-change: Amap route-local static filter arrays v1"
ROUTE_STATIC_ARRAY_ROUTES = (
    ("22", "/boss/order_web/friendly_information", "01"),
    ("03", "/c3frontend/af-hotel/page/main", "02"),
    ("07", "/perception/drive/routePlan", "03"),
    ("23", "/promotion-web/resource", "04"),
    ("28", "/shield/frogserver/aocs/updatable/", "05"),
    ("09", "/shield/search/poi/detail", "07"),
    ("15", "/shield/search_poi/tips_operation_location", "08"),
)


def _route_static_array_branch(source, route_id, route_path):
    conditions = (
        "isAmapRoute" + route_id,
        'url.includes("' + route_path + '")',
    )
    matches = []
    for condition in conditions:
        pattern = re.compile(
            r"(?m)^[ \t]*(?:}\s*else\s*)?if \("
            + re.escape(condition)
            + r"\) \{"
        )
        matches.extend(pattern.finditer(source))
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError("Amap static array route branch changed: isAmapRoute" + route_id)
    end_match = re.search(r"(?m)^} else if \(", source[matches[0].end():])
    if end_match:
        end = matches[0].end() + end_match.start()
    else:
        end_match = re.search(r"(?m)^} else\b", source[matches[0].end():])
        end = matches[0].end() + end_match.start() if end_match else len(source)
    return matches[0].start(), end


def hoist_static_arrays(source):
    marker_present = ARRAY_MARKER in source
    if marker_present and source.count(ARRAY_MARKER) != 1:
        raise ValueError("Amap static array hoist marker count drift")

    existing_ids = {
        int(value) for value in re.findall(r"const AMAP_STATIC_ITEMS_(\d+)\s*=", source)
    }
    arrays = {}
    names = {}
    used_ids = set(existing_ids)
    next_id = 1

    def register(literal, preferred_name=None):
        nonlocal next_id
        key = re.sub(r"\s+", " ", literal).strip()
        if preferred_name:
            if key in names and names[key] == preferred_name:
                return preferred_name
            preferred_id = int(preferred_name.rsplit("_", 1)[1])
            if preferred_id in used_ids:
                raise ValueError("Amap preferred static array ID is already occupied: " + preferred_name)
            # Two independent route branches may intentionally contain identical lists.
            # Keep separate intermediate declarations so each list can be localized back
            # into its own branch rather than sharing a per-response global allocation.
            storage_key = key if key not in names else key + "\0" + preferred_name
            names[storage_key] = preferred_name
            arrays[storage_key] = literal
            used_ids.add(preferred_id)
            return preferred_name

        if key in names:
            return names[key]
        while next_id in used_ids:
            next_id += 1
        name = "AMAP_STATIC_ITEMS_%02d" % next_id
        used_ids.add(next_id)
        next_id += 1
        names[key] = name
        arrays[key] = literal
        return name

    route_branches = [
        _route_static_array_branch(source, route_id, route_path)
        for route_id, route_path, _ in ROUTE_STATIC_ARRAY_ROUTES
    ]
    if any(branch is not None for branch in route_branches) and not all(
        branch is not None for branch in route_branches
    ):
        raise ValueError("Amap route-local static array route inventory is incomplete")

    for route_id, route_path, array_id in ROUTE_STATIC_ARRAY_ROUTES:
        # Earlier route replacements change source offsets. Recompute each branch
        # against the current source instead of reusing stale pre-edit positions.
        bounds = _route_static_array_branch(source, route_id, route_path)
        if bounds is None:
            continue
        branch_start, branch_end = bounds
        branch = source[branch_start:branch_end]
        declarations = list(re.finditer(
            r"(?m)^([ \t]*)const items = (\[[^\n]*\];?|\[[\s\S]*?^[ \t]*\];?)(?=\n|$)",
            branch,
        ))
        references = list(re.finditer(
            r"(?m)^([ \t]*)const items = AMAP_STATIC_ITEMS_(\d+);[ \t]*$",
            branch,
        ))
        if len(declarations) == 1 and not references:
            declaration = declarations[0]
            name = register(declaration.group(2), "AMAP_STATIC_ITEMS_" + array_id)
            absolute_start = branch_start + declaration.start()
            absolute_end = branch_start + declaration.end()
            source = (
                source[:absolute_start]
                + declaration.group(1) + "const items = " + name + ";"
                + source[absolute_end:]
            )
        elif not declarations and len(references) == 1:
            continue
        else:
            raise ValueError("Amap route static list declaration/use count drift: isAmapRoute" + route_id)

    declaration_pattern = re.compile(
        r"^([ \t]*)const items = (\[[^\n]*\];?|\[[\s\S]*?^[ \t]*\];?)(?=\n|$)",
        re.M,
    )
    source = declaration_pattern.sub(
        lambda match: match.group(1) + "const items = " + register(match.group(2)) + ";",
        source,
    )
    source = STATIC_ARRAY_PATTERN.sub(
        lambda match: register(match.group(1)) + ".includes(" + match.group(2) + ")",
        source,
    )

    if not arrays:
        return source
    declarations = [
        "const %s = %s;" % (names[key], literal)
        for key, literal in arrays.items()
    ]
    if marker_present:
        return source.replace(ARRAY_MARKER, ARRAY_MARKER + "\n" + "\n".join(declarations), 1)

    anchor = "const url = $request.url;"
    if source.count(anchor) != 1:
        raise ValueError("Amap static array insertion anchor changed")
    return source.replace(anchor, anchor + "\n" + ARRAY_MARKER + "\n" + "\n".join(declarations), 1)


def localize_route_static_filter_arrays(source):
    """Move each large static list into the only Amap route branch that consumes it."""
    marker = ROUTE_LOCAL_ARRAY_MARKER

    def branch_bounds(text, route_id):
        branch_anchor = "if (isAmapRoute" + route_id + ") {"
        if text.count(branch_anchor) != 1:
            raise ValueError("Amap static array route branch changed: isAmapRoute" + route_id)
        branch_start = text.index(branch_anchor)
        branch_end = text.find("} else if (", branch_start + len(branch_anchor))
        if branch_end < 0:
            branch_end = text.find("} else", branch_start + len(branch_anchor))
        if branch_end < 0:
            raise ValueError("Amap static array branch terminator missing: isAmapRoute" + route_id)
        return branch_start, branch_end

    def validate(result):
        if result.count(marker) != 1:
            raise ValueError("Amap route-local static array marker count drift")
        if ARRAY_MARKER in result:
            raise ValueError("Amap global static array hoist marker remains")
        if "const AMAP_STATIC_ITEMS_" in result:
            raise ValueError("Amap top-level static filter arrays remain")
        if result.count("const items = [") != len(ROUTE_STATIC_ARRAY_ROUTES):
            raise ValueError("Amap route-local static array inventory changed")
        for route_id, _, _ in ROUTE_STATIC_ARRAY_ROUTES:
            start, end = branch_bounds(result, route_id)
            if result[start:end].count("const items = [") != 1:
                raise ValueError("Amap static filter array is not local to isAmapRoute" + route_id)
        return result

    if marker in source and ARRAY_MARKER not in source:
        return validate(source)
    if source.count(ARRAY_MARKER) != 1:
        raise ValueError("Amap global static array marker missing or duplicated")
    if marker in source and source.count(marker) != 1:
        raise ValueError("Amap route-local static array marker duplicated")

    for route_id, _, _ in ROUTE_STATIC_ARRAY_ROUTES:
        branch_start, branch_end = branch_bounds(source, route_id)
        branch = source[branch_start:branch_end]
        uses = list(re.finditer(
            r"(?m)^([ \t]*)const items = (AMAP_STATIC_ITEMS_\d+);[ \t]*$",
            branch,
        ))
        if len(uses) != 1:
            raise ValueError("Expected one static filter list in isAmapRoute" + route_id)
        use = uses[0]
        name = use.group(2)
        declaration_pattern = re.compile(
            r"^const " + re.escape(name) + r" = (\[[\s\S]*?\]);;?[ \t]*$",
            re.M,
        )
        declarations = list(declaration_pattern.finditer(source))
        if len(declarations) != 1:
            raise ValueError("Expected exactly one Amap static array declaration: " + name)
        literal = declarations[0].group(1)
        absolute_use_start = branch_start + use.start()
        absolute_use_end = branch_start + use.end()
        source = (
            source[:absolute_use_start]
            + use.group(1) + "const items = " + literal + ";"
            + source[absolute_use_end:]
        )
        declaration_pattern = re.compile(
            r"^const " + re.escape(name) + r" = \[[\s\S]*?\];;?[ \t]*(?:\n|$)",
            re.M,
        )
        source, removed = declaration_pattern.subn("", source, count=1)
        if removed != 1:
            raise ValueError("Could not remove Amap top-level static array: " + name)

    if marker in source:
        source = source.replace(ARRAY_MARKER, "", 1)
    else:
        source = source.replace(ARRAY_MARKER, marker, 1)
    source = re.sub(
        r"(" + re.escape(marker) + r")\n(?:[ \t]*\n){2,}",
        r"\1\n\n",
        source,
        count=1,
    )
    # Re-hoisting an already-localized snapshot inserts an intermediate marker and
    # declarations immediately after the URL; removing them must restore the exact
    # original single-line separation before the mutation-tracking helper marker.
    source = re.sub(
        r"(const url = \$request\.url;)\n(?:[ \t]*\n)+(// loon-change: Amap mutation-aware lazy serialization v1)",
        r"\1\n\2",
        source,
        count=1,
    )
    # In the deferred-helper layout, the first executable block after the URL is
    # the empty-response guard rather than the mutation-tracking helper marker.
    source = re.sub(
        r"(const url = \$request\.url;)\n(?:[ \t]*\n)+(if \(!\$response\.body\) \{)",
        r"\1\n\2",
        source,
        count=1,
    )
    return validate(source)



def compact_search_suggestions_in_place(source):
    marker = "// loon-change: Amap cached suggestion tip access v1"
    start = 'if (url.includes("/shield/search_poi/sug")) {'
    end = '} else if (url.includes("/shield/search_poi/tips_operation_location")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Amap search suggestion block boundary drift")
    if source.count(marker) > 1:
        raise ValueError("Amap cached suggestion marker is duplicated")
    i = source.index(start)
    j = source.index(end, i + len(start))
    prefix = marker + "\n" if marker not in source else ""
    replacement = prefix + """if (url.includes("/shield/search_poi/sug")) {
  if (Array.isArray(obj?.tip_list) && obj.tip_list.length > 0) {
    compactInPlace(obj.tip_list, item => {
      const tip = item?.tip;
      return tip?.datatype_spec !== "12" &&
        tip?.result_type !== "ad" &&
        tip?.result_type !== "poi_ad" &&
        tip?.result_type !== "toplist" &&
        tip?.task_tag !== "ad" &&
        tip?.task_tag !== "exct_query_sug_merge_theme" &&
        tip?.task_tag !== "query_sug_merge_theme" &&
        tip?.task_tag !== "sp";
    });
  } else if (Array.isArray(obj?.city_list) && obj.city_list.length > 0) {
    for (const city of obj.city_list) {
      if (Array.isArray(city?.tip_list) && city.tip_list.length > 0) {
        compactInPlace(city.tip_list, item => {
          const tip = item?.tip;
          return tip?.datatype_spec !== "12" &&
            tip?.result_type !== "ad" &&
            tip?.result_type !== "poi_ad";
        });
      }
    }
  }"""
    return source[:i] + replacement + "\n" + source[j:]


def optimize_compaction_modes(source):
    """Replace callback predicates with mode-specialized direct loops."""
    callback = re.compile(
        r'compactInPlace\(([^,\n]+),\s*(?:\(([A-Za-z_$][\w$]*)\)|([A-Za-z_$][\w$]*))\s*=>\s*([\s\S]*?)\);'
    )
    expected = {
        "withoutSchema": 1,
        "homeCards": 1,
        "findCar": 1,
        "dynamicAds": 4,
        "nonMusic": 1,
        "myOrder": 1,
        "myOrderEntrance1": 1,
        "myOrderEntrance2": 1,
        "nearbyModules": 1,
        "searchContent": 1,
        "suggestions": 1,
        "citySuggestions": 1,
    }

    def mode_for(predicate):
        if "hasOwnProperty" in predicate and "schema" in predicate:
            return "withoutSchema"
        if "ContinueNavigationCard" in predicate:
            return "homeCards"
        if "FindCarVirtualCard" in predicate:
            return "findCar"
        if "AMAP_AD_DYNAMIC_ID.test" in predicate:
            return "dynamicAds"
        if "biz_type" in predicate and '"music"' in predicate:
            return "nonMusic"
        if "MyOrderCard" in predicate:
            return "myOrder"
        if '"head"' in predicate and "search_hot_words" in predicate and "feed_rec" in predicate:
            return "nearbyModules"
        if "item_type" in predicate and "brandAdCard" in predicate and "toplist_al" in predicate:
            return "searchContent"
        if "task_tag" in predicate and "exct_query_sug_merge_theme" in predicate:
            return "suggestions"
        if "datatype_spec" in predicate and "poi_ad" in predicate and "task_tag" not in predicate:
            return "citySuggestions"
        raise ValueError("Amap compaction predicate is not in the reviewed inventory")

    actual = {name: 0 for name in expected}

    def replace_call(match):
        mode = mode_for(match.group(4))
        actual[mode] += 1
        return 'compactInPlace(%s, "%s");' % (match.group(1).strip(), mode)

    source = callback.sub(replace_call, source)
    if any(actual[name] > expected[name] for name in expected):
        raise ValueError("Amap callback compaction inventory drift: %r" % actual)

    helper_start = "function compactInPlace(items, keep) {"
    helper_end = "function compactInPlace(items, mode) {"
    marker_count = source.count(COMPACTION_MARKER)
    if marker_count > 1:
        raise ValueError("Amap specialized compaction marker is duplicated")
    if helper_start in source:
        if source.count(helper_start) != 1 or marker_count:
            raise ValueError("Amap legacy compaction helper/marker drift")
        start = source.index(helper_start)
        end = source.index("\n}", start) + 2
        source = source[:start] + HELPER.strip() + source[end:]
    elif source.count(helper_end) != 1:
        raise ValueError("Amap specialized compaction helper signature drift")

    if source.count(COMPACTION_MARKER) == 0:
        source = source.replace(helper_end, COMPACTION_MARKER + "\n" + helper_end, 1)
    elif source.count(COMPACTION_MARKER) != 1:
        raise ValueError("Amap specialized compaction marker count drift")

    for name, count in expected.items():
        actual_count = source.count(', "' + name + '")')
        if actual_count != count:
            raise ValueError(
                "Amap specialized mode %s expected %d call(s), found %d"
                % (name, count, actual_count)
            )
    expected_calls = 16
    if source.count("compactInPlace(") != expected_calls:
        raise ValueError("Amap specialized compaction call inventory drift")
    if re.search(
        r'compactInPlace\([^,\n]+,\s*(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>',
        source,
    ):
        raise ValueError("Amap per-item compaction callback remains")
    if source.count(COMPACTION_MARKER) != 1 or source.count(helper_end) != 1:
        raise ValueError("Amap specialized compaction marker/signature drift")
    scalar_marker = "// loon-change: Amap suggestion scalar property cache v1"
    if source.count(scalar_marker) != 2:
        raise ValueError("Amap suggestion scalar property cache marker drift")
    for token in (
        "const datatypeSpec = tip?.datatype_spec;",
        "const resultType = tip?.result_type;",
        "const taskTag = tip?.task_tag;",
        'datatypeSpec !== "12"',
        'resultType !== "ad"',
        'taskTag !== "sp"',
    ):
        if token not in source:
            raise ValueError("Amap suggestion scalar property cache missing: " + token)
    if "tip?.result_type !==" in source or "tip?.task_tag !==" in source or "tip?.datatype_spec !==" in source:
        raise ValueError("Amap repeated suggestion scalar property reads remain")
    return source




def optimize_before_navi_tips(source):
    if source.count(BEFORENAVI_MARKER) > 1:
        raise ValueError("Amap beforeNavi tip marker is duplicated")
    if BEFORENAVI_MARKER in source:
        required = (
            'bus_plan_bottom_tips',
            'setIfDifferent(obj.data.common_data.bus_plan_bottom_tips, "data", [])',
        )
        if any(token not in source for token in required):
            raise ValueError("Amap beforeNavi bottom-tip cleanup drift")
        return source
    anchor = '''if (obj?.data?.common_data?.bus_plan_bottom_event?.data?.length > 0) {
    // 公交出行 底部卡路里数值
    setIfDifferent(obj.data.common_data.bus_plan_bottom_event, "data", []);
  }'''
    if source.count(anchor) != 1:
        raise ValueError("Amap beforeNavi bottom-tip insertion anchor changed")
    replacement = anchor + '''
  // loon-change: Amap beforeNavi bottom-tip cleanup v1
  if (obj?.data?.common_data?.bus_plan_bottom_tips?.data?.length > 0) {
    setIfDifferent(obj.data.common_data.bus_plan_bottom_tips, "data", []);
  }'''
    return source.replace(anchor, replacement, 1)


def optimize_nodefaasv3_profile_cleanup(source):
    helper_old = '''  } else if (mode === "myOrder") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "MyOrderCard" || key === "MineNewFootprintCard" || key === "MineNewBEntranceCardV4") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance1") {'''
    helper_new = '''  } else if (mode === "myOrder") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "MyOrderCard" || key === "MineNewFootprintCard" || key === "MineNewBEntranceCardV4") {
        if (key === "MineNewBEntranceCardV4") {
          // loon-change: Amap nodefaasv3 single-pass profile cleanup v1
          // loon-change: Amap nodefaasv3 merged profile cleanup v1
          const content = item.content;
          const entranceList1 = content?.entranceList_1;
          if (Array.isArray(entranceList1)) {
            compactInPlace(entranceList1, "myOrderEntrance1");
          }
          const entranceList2 = content?.entranceList_2;
          if (Array.isArray(entranceList2)) {
            compactInPlace(entranceList2, "myOrderEntrance2");
          }
        }
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance1") {'''
    route_anchor = '''  if (obj?.data?.cardList?.length > 0) {
    compactInPlace(obj.data.cardList, "myOrder");
  }'''
    route_old = route_anchor + '''
  // loon-change: Amap nodefaasv3 merged profile cleanup v1
  for (let i = 0; i < obj.data.cardList.length; i++) {
    const card = obj.data.cardList[i];
    if (card?.dataKey === "MineNewBEntranceCardV4") {
      const content = card.content;
      if (Array.isArray(content?.entranceList_1)) {
        compactInPlace(content.entranceList_1, "myOrderEntrance1");
      }
      if (Array.isArray(content?.entranceList_2)) {
        compactInPlace(content.entranceList_2, "myOrderEntrance2");
      }
    }
  }
  if (obj?.data?.wallet) {
    deleteIfPresent(obj.data, "wallet");
  }'''
    route_new = '''  // loon-change: Amap nodefaasv3 profile card-list reference cache v1
  const profileCards = obj?.data?.cardList;
  if (profileCards != null) {
    compactInPlace(profileCards, "myOrder");
  }
  if (obj?.data?.wallet) {
    deleteIfPresent(obj.data, "wallet");
  }'''
    helper_required = (
        NODEFAAS_SINGLE_PASS_MARKER,
        NODEFAAS_MARKER,
        "const content = item.content;",
        "const entranceList1 = content?.entranceList_1;",
        'compactInPlace(entranceList1, "myOrderEntrance1");',
        "const entranceList2 = content?.entranceList_2;",
        'compactInPlace(entranceList2, "myOrderEntrance2");',
    )
    route_required = (
        NODEFAAS_PROFILE_ARRAY_MARKER,
        "const profileCards = obj?.data?.cardList;",
        "if (profileCards != null)",
        'compactInPlace(profileCards, "myOrder");',
        'deleteIfPresent(obj.data, "wallet");',
    )

    # The canonical HELPER template emits this fast path for fresh upstream builds.
    # Older local snapshots are migrated by replacing their former myOrder branch.
    if NODEFAAS_SINGLE_PASS_MARKER in source:
        if source.count(NODEFAAS_SINGLE_PASS_MARKER) != 1 or any(token not in source for token in helper_required):
            raise ValueError("Amap nodefaasv3 single-pass profile cleanup drift")
        if helper_old in source:
            raise ValueError("Amap nodefaasv3 legacy myOrder helper remains")
    else:
        if source.count(helper_old) != 1:
            raise ValueError("Amap nodefaasv3 myOrder helper anchor changed")
        source = source.replace(helper_old, helper_new, 1)

    if NODEFAAS_PROFILE_ARRAY_MARKER in source:
        if source.count(NODEFAAS_PROFILE_ARRAY_MARKER) != 1 or any(token not in source for token in route_required):
            raise ValueError("Amap nodefaasv3 cached profile route drift")
        if route_anchor in source or route_old in source or "for (let i = 0; i < obj.data.cardList.length; i++)" in source:
            raise ValueError("Amap nodefaasv3 second profile traversal remains")
        return source

    if source.count(route_old) == 1:
        source = source.replace(route_old, route_new, 1)
    elif source.count(route_anchor) == 1:
        source = source.replace(route_anchor, route_new, 1)
    else:
        raise ValueError("Amap nodefaasv3 profile route cleanup anchor changed")

    if (source.count(NODEFAAS_PROFILE_ARRAY_MARKER) != 1
            or any(token not in source for token in helper_required + route_required)
            or source.count('compactInPlace(entranceList1, "myOrderEntrance1");') != 1
            or source.count('compactInPlace(entranceList2, "myOrderEntrance2");') != 1
            or "for (let i = 0; i < obj.data.cardList.length; i++)" in source):
        raise ValueError("Amap nodefaasv3 single-pass profile cleanup postcondition failed")
    return source



def optimize_af_nearby(source):
    if source.count(AF_NEARBY_MARKER) > 1:
        raise ValueError("Amap af-nearby marker is duplicated")
    if AF_NEARBY_MARKER in source:
        required = ('url.includes("/c3frontend/af-nearby/nearby")',)
        empty_object_calls = (
            'setIfDifferent(obj.data.modules, "banner", {})',
            'setIfDifferent(obj.data.modules, "banner", {}, true)',
            'setIfDifferent(obj.data.modules, "contentPoster", {})',
            'setIfDifferent(obj.data.modules, "contentPoster", {}, true)',
        )
        if (any(token not in source for token in required) or
                sum(source.count(token) for token in empty_object_calls[:2]) != 1 or
                sum(source.count(token) for token in empty_object_calls[2:]) != 1):
            raise ValueError("Amap af-nearby cleanup drift")
        return source
    anchor = '} else if (url.includes("/faas/amap-navigation/card-service-plan-home")) {'
    if source.count(anchor) != 1:
        raise ValueError("Amap af-nearby branch insertion anchor changed")
    branch = '''} else if (url.includes("/c3frontend/af-nearby/nearby")) {
  // loon-change: Amap af-nearby promotion cleanup v1
  if (obj?.data?.modules?.banner) {
    setIfDifferent(obj.data.modules, "banner", {});
  }
  if (obj?.data?.modules?.contentPoster) {
    setIfDifferent(obj.data.modules, "contentPoster", {});
  }
''' + anchor
    return source.replace(anchor, branch, 1)


def optimize_hotword(source):
    if source.count(HOTWORD_MARKER) > 1:
        raise ValueError("Amap hotWordWithIcon marker is duplicated")
    if HOTWORD_MARKER in source:
        required = (
            'setIfDifferent(obj.data, "headerHotWord", [])',
            'setIfDifferent(obj.data, "hotWordWithIcon", [])',
        )
        if any(token not in source for token in required):
            raise ValueError("Amap hotWordWithIcon cleanup drift")
        return source
    anchor = '''if (obj?.data?.headerHotWord?.length > 0) {
    setIfDifferent(obj.data, "headerHotWord", []);
  }'''
    if source.count(anchor) != 1:
        raise ValueError("Amap hotword cleanup insertion anchor changed")
    replacement = anchor + '''
  // loon-change: Amap hotWordWithIcon cleanup v1
  if (obj?.data?.hotWordWithIcon?.length > 0) {
    setIfDifferent(obj.data, "hotWordWithIcon", []);
  }'''
    return source.replace(anchor, replacement, 1)


def optimize_scalar_membership(source):
    if source.count(SCALAR_MARKER) > 1:
        raise ValueError("Amap scalar membership marker is duplicated")
    if SCALAR_MARKER not in source:
        nearby_old = """  const items = AMAP_STATIC_ITEMS_06;
  if (obj?.data?.modules?.length > 0) {
    if (obj?.data?.modules?.length > 0) {
      compactInPlace(obj.data.modules, (i) => items?.includes(i));
    }
  }"""
        nearby_new = """  if (Array.isArray(obj?.data?.modules) && obj.data.modules.length > 0) {
    compactInPlace(obj.data.modules, (i) =>
      i === "head" || i === "search_hot_words" || i === "feed_rec"
    );
  }"""
        if source.count(nearby_old) != 1:
            raise ValueError("Amap nearby modules membership block changed")
        source = source.replace(nearby_old, nearby_new, 1)

        brand_old = "compactInPlace(list.content, (i) => !AMAP_STATIC_ITEMS_09.includes(i?.item_type));"
        brand_new = """compactInPlace(list.content, (i) => {
          const itemType = i?.item_type;
          return itemType !== "brandAdCard" && itemType !== "toplist_al";
        });"""
        if source.count(brand_old) != 1:
            raise ValueError("Amap search card membership block changed")
        source = source.replace(brand_old, brand_new, 1)

        for name, literal in (
            ("AMAP_STATIC_ITEMS_06", r'\["head", "search_hot_words", "feed_rec"\]'),
            ("AMAP_STATIC_ITEMS_09", r'\["brandAdCard", "toplist_al"\]'),
            ("AMAP_STATIC_ITEMS_10", r'\["12"\]'),
            ("AMAP_STATIC_ITEMS_11", r'\["ad", "poi_ad", "toplist"\]'),
            ("AMAP_STATIC_ITEMS_12", r'\["ad", "exct_query_sug_merge_theme", "query_sug_merge_theme", "sp"\]'),
            ("AMAP_STATIC_ITEMS_13", r'\["ad", "poi_ad"\]'),
        ):
            pattern = re.compile(r"^const " + name + r"\s*=\s*" + literal + r";*\s*$", re.M)
            if len(pattern.findall(source)) != 1:
                raise ValueError("Amap unused membership array changed: " + name)
            source = pattern.sub("", source, count=1)

        anchors = (
            "function compactInPlace(items, mode) {",
            "function compactInPlace(items, keep) {",
        )
        anchor = next((value for value in anchors if source.count(value) == 1), None)
        if anchor is None:
            raise ValueError("Amap scalar membership marker insertion anchor changed")
        source = source.replace(anchor, SCALAR_MARKER + "\n" + anchor, 1)

    if source.count(SCALAR_MARKER) != 1:
        raise ValueError("Amap scalar membership marker count drift")
    forbidden = (
        "AMAP_STATIC_ITEMS_06", "AMAP_STATIC_ITEMS_09",
        "AMAP_STATIC_ITEMS_10", "AMAP_STATIC_ITEMS_11",
        "AMAP_STATIC_ITEMS_12", "AMAP_STATIC_ITEMS_13",
        ".includes(item?.tip?.", ".includes(i?.item_type)",
        "items?.includes(i)",
    )
    if any(value in source for value in forbidden):
        raise ValueError("Amap scalar membership optimization is incomplete")
    nearby_predicates = (
        'i === "head" || i === "search_hot_words" || i === "feed_rec"',
        'item === "head" || item === "search_hot_words" || item === "feed_rec"',
    )
    if not any(predicate in source for predicate in nearby_predicates):
        raise ValueError("Amap nearby scalar predicate is missing")
    card_pattern = re.compile(
        r'compactInPlace\(list\.content, \((\w+)\) =>\s*\1\?\.item_type !== "brandAdCard" && \1\?\.item_type !== "toplist_al"\s*\);'
    )
    source, card_rewrites = card_pattern.subn(
        lambda match: (
            "compactInPlace(list.content, (" + match.group(1) + ") => {\n"
            "          const itemType = " + match.group(1) + "?.item_type;\n"
            "          return itemType !== \"brandAdCard\" && itemType !== \"toplist_al\";\n"
            "        });"
        ),
        source,
    )
    if card_rewrites > 1:
        raise ValueError("Amap search card itemType cache anchor is duplicated")
    if not re.search(r"const itemType = \w+\?\.item_type;", source):
        raise ValueError("Amap search card itemType cache is missing")
    if re.search(r"\b\w+\?\.item_type !== \"(?:brandAdCard|toplist_al)\"", source):
        raise ValueError("Amap repeated search card itemType access remains")
    return source


def optimize_shared_dynamic_ad_matcher(source):
    if source.count(DYNAMIC_MATCHER_MARKER) > 1:
        raise ValueError("Amap shared dynamic matcher marker is duplicated")
    specialized = "function compactInPlace(items, mode) {" in source

    if DYNAMIC_MATCHER_MARKER not in source:
        old_literal_count = source.count(DYNAMIC_MATCHER_LITERAL)
        item_literal_count = source.count(DYNAMIC_MATCHER_ITEM_LITERAL)
        if old_literal_count == 4:
            source = source.replace(DYNAMIC_MATCHER_LITERAL, DYNAMIC_MATCHER_CALL)
        elif specialized and old_literal_count == 0 and item_literal_count == 1:
            source = source.replace(DYNAMIC_MATCHER_ITEM_LITERAL, DYNAMIC_MATCHER_ITEM_CALL)
        else:
            raise ValueError("Amap dynamic ad matcher inventory changed")

        anchors = (
            "function compactInPlace(items, mode) {",
            "function compactInPlace(items, keep) {",
        )
        anchor = next((value for value in anchors if source.count(value) == 1), None)
        if anchor is None:
            raise ValueError("Amap shared matcher insertion anchor changed")
        source = source.replace(
            anchor,
            DYNAMIC_MATCHER_MARKER + "\nconst AMAP_AD_DYNAMIC_ID = /ads-\\d+/;\n\n" + anchor,
            1,
        )

    if source.count(DYNAMIC_MATCHER_MARKER) != 1:
        raise ValueError("Amap shared dynamic matcher marker count drift")
    if source.count(r"const AMAP_AD_DYNAMIC_ID = /ads-\d+/;") != 1:
        raise ValueError("Amap shared dynamic matcher declaration drift")

    if specialized:
        if source.count(DYNAMIC_MATCHER_ITEM_CALL) != 1 or DYNAMIC_MATCHER_ITEM_LITERAL in source:
            raise ValueError("Amap specialized dynamic matcher helper drift")
        if source.count(DYNAMIC_MATCHER_CALL) not in (0, 4) or DYNAMIC_MATCHER_LITERAL in source:
            raise ValueError("Amap upstream dynamic matcher transition drift")
    else:
        if source.count(DYNAMIC_MATCHER_CALL) != 4 or DYNAMIC_MATCHER_LITERAL in source:
            raise ValueError("Amap shared dynamic matcher call inventory drift")
    return source


def optimize_route_info_cached_references(source):
    if source.count(ROUTE_INFO_MARKER) > 1:
        raise ValueError("Amap routeInfo cache marker is duplicated")
    start = '} else if (url.includes("/perception/drive/routeInfo")) {'
    end = '} else if (url.includes("/perception/drive/routePlan")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Amap routeInfo branch boundary drift")
    i = source.index(start)
    j = source.index(end, i + len(start))
    block = source[i:j]
    if ROUTE_INFO_MARKER in block:
        required = (
            "const routeInfoData = obj?.data;",
            "const routeInfoFrontEnd = routeInfoData?.front_end;",
            "const routeInfoEvents = routeInfoData?.tbt?.event;",
            "const routeInfoGuideTips = routeInfoFrontEnd?.guide_tips;",
            "const routeInfoDownloads = routeInfoFrontEnd?.download;",
        )
        if any(value not in block for value in required):
            raise ValueError("Amap routeInfo cached reference declarations drift")
        return source

    replacements = (
        ("obj?.data?.tbt?.event?.length", "routeInfoEvents?.length"),
        ("obj.data.tbt.event", "routeInfoEvents"),
        ("obj?.data?.front_end?.guide_tips?.length", "routeInfoGuideTips?.length"),
        ("obj.data.front_end.guide_tips", "routeInfoGuideTips"),
        ("obj?.data?.front_end?.download?.length", "routeInfoDownloads?.length"),
        ("obj.data.front_end.download", "routeInfoDownloads"),
        ("obj?.data?.front_end", "routeInfoFrontEnd"),
        ("obj.data.front_end", "routeInfoFrontEnd"),
    )
    for old, new in replacements:
        block = block.replace(old, new)

    required_accesses = (
        "routeInfoEvents?.length", "compactInPlace(routeInfoEvents,",
        "routeInfoFrontEnd", "routeInfoGuideTips", "routeInfoDownloads",
    )
    if any(value not in block for value in required_accesses):
        raise ValueError("Amap routeInfo nested access inventory changed")
    declaration = """  // loon-change: Amap routeInfo cached nested references v1
  const routeInfoData = obj?.data;
  const routeInfoFrontEnd = routeInfoData?.front_end;
  const routeInfoEvents = routeInfoData?.tbt?.event;
  const routeInfoGuideTips = routeInfoFrontEnd?.guide_tips;
  const routeInfoDownloads = routeInfoFrontEnd?.download;"""
    comment = "  // 导航详情页"
    if block.count(comment) != 1:
        raise ValueError("Amap routeInfo declaration anchor changed")
    block = block.replace(comment, comment + "\n" + declaration, 1)
    return source[:i] + block + source[j:]


def optimize_route_plan_cached_references(source):
    if source.count(ROUTE_PLAN_MARKER) > 1:
        raise ValueError("Amap routePlan cache marker is duplicated")
    start = '} else if (url.includes("/perception/drive/routePlan")) {'
    end = '} else if (url.includes("/promotion-web/resource")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Amap routePlan branch boundary drift")
    i = source.index(start)
    j = source.index(end, i + len(start))
    block = source[i:j]
    if ROUTE_PLAN_MARKER in block:
        required = (
            "const routePlanData = obj?.data;",
            "const routePlanFrontEnd = routePlanData?.front_end;",
            "const routePlanEvents = routePlanData?.tbt?.event;",
            "const routePlanDownloads = routePlanFrontEnd?.download;",
        )
        if any(value not in block for value in required):
            raise ValueError("Amap routePlan cached reference declarations drift")
        return source
    replacements = (
        ("obj?.data?.tbt?.event?.length", "routePlanEvents?.length"),
        ("obj.data.tbt.event", "routePlanEvents"),
        ("obj?.data?.front_end?.download?.length", "routePlanDownloads?.length"),
        ("obj.data.front_end.download", "routePlanDownloads"),
        ("obj?.data?.front_end", "routePlanFrontEnd"),
        ("obj.data.front_end", "routePlanFrontEnd"),
    )
    for old, new in replacements:
        block = block.replace(old, new)
    required_accesses = (
        "routePlanEvents?.length", "compactInPlace(routePlanEvents,",
        "routePlanFrontEnd", "routePlanDownloads",
    )
    if any(value not in block for value in required_accesses):
        raise ValueError("Amap routePlan nested access inventory changed")
    declaration = """  // loon-change: Amap routePlan cached nested references v1
  const routePlanData = obj?.data;
  const routePlanFrontEnd = routePlanData?.front_end;
  const routePlanEvents = routePlanData?.tbt?.event;
  const routePlanDownloads = routePlanFrontEnd?.download;"""
    comment = "  // 路线规划页"
    if block.count(comment) != 1:
        raise ValueError("Amap routePlan declaration anchor changed")
    block = block.replace(comment, comment + "\n" + declaration, 1)
    return source[:i] + block + source[j:]

def repair_supported_route_guard(source):
    pattern = re.compile(
        re.escape(GUARD_MARKER)
        + r"\nconst shouldProcess =[\s\S]*?if \(!shouldProcess\) \{\n  \$done\(\{\}\);\n\} else \{\n"
    )
    if len(pattern.findall(source)) != 1:
        raise ValueError("Amap supported-route guard structure changed")
    return pattern.sub(lambda _: ROUTE_GUARD, source, count=1)


def _split_member_path(path):
    match = re.match(r"^(.*)(?:\.([A-Za-z_$][\w$]*)|\[([^\]]+)\])$", path)
    if not match or not match.group(1):
        raise ValueError("Amap mutation target is unsupported: " + path)
    key = '"' + match.group(2) + '"' if match.group(2) else match.group(3).strip()
    return match.group(1), key


def instrument_mutations(source):
    if source.count(TRACKING_MARKER) > 1:
        raise ValueError("Amap mutation tracking marker is duplicated")
    was_instrumented = TRACKING_MARKER in source
    if not was_instrumented:
        url_anchor = "const url = $request.url;"
        if source.count(url_anchor) != 1:
            raise ValueError("Amap mutation tracking insertion anchor changed")
        source = source.replace(url_anchor, url_anchor + "\n" + TRACKING_HELPER, 1)

    compact_pattern = re.compile(r"function compactInPlace\(items, (?:keep|mode)\) \{[\s\S]*?\n\}")
    if len(compact_pattern.findall(source)) != 1:
        raise ValueError("Amap compaction helper structure changed")
    source = compact_pattern.sub(lambda _: HELPER.rstrip(), source, count=1)

    parse_anchor = "let obj = JSON.parse($response.body);"
    old_done = "$done({body: JSON.stringify(obj)});"
    lazy_done = "$done(modified ? {body: JSON.stringify(obj)} : {});"
    if source.count(parse_anchor) != 1:
        raise ValueError("Amap mutation tracking parse anchor changed")
    if source.count(old_done) + source.count(lazy_done) != 1:
        raise ValueError("Amap mutation tracking completion anchor changed")
    start = source.index(parse_anchor)
    done = old_done if old_done in source else lazy_done
    end = source.index(done, start)
    body = source[start:end]
    delete_count = 0
    set_count = 0
    rewritten = []
    for raw_line in body.splitlines(keepends=True):
        line = raw_line[:-1] if raw_line.endswith("\n") else raw_line
        ending = "\n" if raw_line.endswith("\n") else ""
        match = re.match(r"^(\s*)delete\s+(.+?);(\s*(?://.*)?)$", line)
        if match:
            parent, key = _split_member_path(match.group(2))
            rewritten.append(match.group(1) + "deleteIfPresent(" + parent + ", " + key + ");" + match.group(3) + ending)
            delete_count += 1
            continue
        match = re.match(
            r"^(\s*)([A-Za-z_$][\w$]*(?:(?:\.[A-Za-z_$][\w$]*)|(?:\[[^\]]+\]))*)\s*=\s*(.+?);(\s*(?://.*)?)$",
            line,
        )
        if match:
            parent, key = _split_member_path(match.group(2))
            rewritten.append(
                match.group(1) + "setIfDifferent(" + parent + ", " + key + ", "
                + match.group(3) + ");" + match.group(4) + ending
            )
            set_count += 1
            continue
        rewritten.append(raw_line)
    body = "".join(rewritten)
    if not was_instrumented and delete_count + set_count < 50:
        raise ValueError(
            "Amap mutation inventory changed: delete=%d set=%d"
            % (delete_count, set_count)
        )
    if re.search(r"^\s*delete\s+", body, re.M):
        raise ValueError("Untracked Amap delete remains")
    # Handler mutations are rooted in the parsed response object or its item aliases.
    if re.search(r"^\s*(?:obj|item|list|poi|hookData)\b.*(?:\.|\[).*\s=(?!=)", body, re.M):
        raise ValueError("Untracked Amap response assignment remains")

    source = source[:start] + body + source[end:]
    if done == old_done:
        source = source.replace(old_done, lazy_done, 1)
    return source


ROUTE_CACHE_MARKER = "// loon-change: Amap cached route dispatch v1"


def restore_cached_route_dispatch(source):
    start = source.find(ROUTE_CACHE_MARKER)
    if start < 0:
        return source
    guard = source.find(GUARD_MARKER, start)
    if guard < 0:
        raise ValueError("Amap cached route dispatch block boundary drift")
    block = source[start:guard]
    pairs = re.findall(r'''const (isAmapRoute\d+) = url\.includes\((['"])(.*?)\2\);''', block)
    if len(pairs) < 20:
        raise ValueError("Amap cached route declaration inventory drift")
    source = source[:start] + source[guard:]
    for name, quote, path in pairs:
        source = re.sub(r"\b" + re.escape(name) + r"\b", 'url.includes("' + path + '")', source)
    return source

def optimize_cached_route_dispatch(source):
    guard = GUARD_MARKER
    if source.count(guard) != 1:
        raise ValueError("Amap cached route dispatch guard marker drift")
    start = source.find(ROUTE_CACHE_MARKER)
    if start >= 0:
        end = source.find(guard, start)
        if end < 0:
            raise ValueError("Amap cached route dispatch block boundary drift")
        source = source[:start] + source[end:]
    pattern = re.compile(r'url\.includes\("([^"]+)"\)')
    paths = list(dict.fromkeys(match.group(1) for match in pattern.finditer(source)))
    if len(paths) < 20:
        raise ValueError("Amap route inventory unexpectedly small: %d" % len(paths))
    names = {path: "isAmapRoute%02d" % (index + 1) for index, path in enumerate(paths)}
    source = pattern.sub(lambda match: names[match.group(1)], source)
    declarations = [ROUTE_CACHE_MARKER]
    declarations.extend(
        "const %s = url.includes(%s);" % (names[path], json.dumps(path))
        for path in paths
    )
    source = source.replace(guard, "\n".join(declarations) + "\n" + guard, 1)
    if source.count(ROUTE_CACHE_MARKER) != 1:
        raise ValueError("Amap cached route dispatch marker count drift")
    block_start = source.index(ROUTE_CACHE_MARKER)
    block_end = source.index(guard, block_start)
    handler = source[source.index("let obj = JSON.parse($response.body);", block_end):]
    if "url.includes(" in handler:
        raise ValueError("Amap repeated response route scans remain")
    return source



def optimize_splash_creative_reference_cache(source):
    marker = SPLASH_CREATIVE_CACHE_MARKER
    if source.count(marker) > 1:
        raise ValueError("Amap splash creative cache marker is duplicated")
    start = "} else if (isAmapRoute26) {"
    end = "\n}"
    if source.count(start) != 1:
        raise ValueError("Amap splash route branch boundary drift")
    i = source.index(start)
    j = source.index(end, i + len(start))
    block = source[i:j + 2]
    if marker in block:
        required = (
            "const splashAds = obj?.data?.ad;",
            "const setting = item.set.setting;",
            "const creative = item.creative[0];",
            'setIfDifferent(creative, "start_time", 3818332800);',
            'setIfDifferent(creative, "end_time", 3818419199);',
        )
        if any(value not in block for value in required):
            raise ValueError("Amap splash creative cached references drift")
        return source
    old = """} else if (isAmapRoute26) {
  // 开屏广告
  if (obj?.data?.ad?.length > 0) {
    for (let item of obj.data.ad) {
      setIfDifferent(item.set.setting, "display_time", 0);
      setIfDifferent(item.creative[0], "start_time", 3818332800); // Unix 时间戳 2090-12-31 00:00:00
      setIfDifferent(item.creative[0], "end_time", 3818419199); // Unix 时间戳 2090-12-31 23:59:59
    }
  }
}"""
    new = """} else if (isAmapRoute26) {
  // 开屏广告
  """ + marker + """
  const splashAds = obj?.data?.ad;
  if (splashAds?.length > 0) {
    for (let item of splashAds) {
      const setting = item.set.setting;
      setIfDifferent(setting, "display_time", 0);
      const creative = item.creative[0];
      setIfDifferent(creative, "start_time", 3818332800); // Unix 时间戳 2090-12-31 00:00:00
      setIfDifferent(creative, "end_time", 3818419199); // Unix 时间戳 2090-12-31 23:59:59
    }
  }
}"""
    if block != old:
        raise ValueError("Amap splash route mutation inventory changed")
    return source[:i] + new + source[j + 2:]


SUGGESTION_LIST_CACHE_MARKER = "// loon-change: Amap suggestion list reference and length cache v1"


def optimize_suggestion_list_reference_cache(source):
    """Cache suggestion arrays and stabilize nested city-list traversal."""
    old = '''} else // loon-change: Amap cached suggestion tip access v1
if (isAmapRoute14) {
  if (Array.isArray(obj?.tip_list) && obj.tip_list.length > 0) {
    compactInPlace(obj.tip_list, "suggestions");
  } else if (Array.isArray(obj?.city_list) && obj.city_list.length > 0) {
    for (const city of obj.city_list) {
      if (Array.isArray(city?.tip_list) && city.tip_list.length > 0) {
        compactInPlace(city.tip_list, "citySuggestions");
      }
    }
  }
}'''
    new = '''} else // loon-change: Amap cached suggestion tip access v1
if (isAmapRoute14) {
  SUGGESTION_LIST_CACHE_MARKER
  const tipList = obj?.tip_list;
  if (Array.isArray(tipList) && tipList.length > 0) {
    compactInPlace(tipList, "suggestions");
  } else {
    const cityList = obj?.city_list;
    if (Array.isArray(cityList)) {
      const cityListLength = cityList.length;
      for (let cityIndex = 0; cityIndex < cityListLength; cityIndex++) {
        const city = cityList[cityIndex];
        const cityTips = city?.tip_list;
        if (Array.isArray(cityTips) && cityTips.length > 0) {
          compactInPlace(cityTips, "citySuggestions");
        }
      }
    }
  }
}'''.replace("SUGGESTION_LIST_CACHE_MARKER", SUGGESTION_LIST_CACHE_MARKER)
    if SUGGESTION_LIST_CACHE_MARKER in source:
        start = source.index(SUGGESTION_LIST_CACHE_MARKER)
        end = source.index("\n} else if (isAmapRoute15)", start)
        block = source[start:end]
        required = ("const tipList = obj?.tip_list;", "const cityList = obj?.city_list;",
                    "const cityListLength = cityList.length;", "cityIndex < cityListLength",
                    'compactInPlace(cityTips, "citySuggestions")')
        if source.count(SUGGESTION_LIST_CACHE_MARKER) != 1 or any(x not in block for x in required):
            raise ValueError("Amap suggestion list cache marker/structure drift")
        if "obj?.city_list" in block.replace("const cityList = obj?.city_list;", ""):
            raise ValueError("Amap repeated city_list root access remains")
        return source
    if source.count(old) != 1:
        raise ValueError("Amap suggestion route anchor drift")
    source = source.replace(old, new, 1)
    if source.count(SUGGESTION_LIST_CACHE_MARKER) != 1:
        raise ValueError("Amap suggestion list cache postcondition failed")
    return source



AMAP_EMPTY_OBJECT_COMPARE_MARKER = "// loon-change: Amap empty-object first-key comparison fast path v1"
AMAP_EMPTY_OBJECT_COMPARE_CALLS = (
    (
        'setIfDifferent(obj.data.modules.C1EndNaviEngine, "data", {});',
        'setIfDifferent(obj.data.modules.C1EndNaviEngine, "data", {}, true);',
    ),
    (
        'setIfDifferent(obj.data.modules, "banner", {});',
        'setIfDifferent(obj.data.modules, "banner", {}, true);',
    ),
    (
        'setIfDifferent(obj.data.modules, "contentPoster", {});',
        'setIfDifferent(obj.data.modules, "contentPoster", {}, true);',
    ),
    (
        'setIfDifferent(obj, "data", {});',
        'setIfDifferent(obj, "data", {}, true);',
    ),
)


def optimize_empty_object_first_key_comparison(source):
    """Avoid enumerating every key when a non-empty JSON object is replaced with {}."""
    marker = AMAP_EMPTY_OBJECT_COMPARE_MARKER
    same_value_signature = "function sameValue(current, next, nextIsEmptyObject = false) {"
    set_signature = "function setIfDifferent(target, key, value, nextIsEmptyObject = false) {"
    fast_path = """  if (nextIsEmptyObject) {
    for (const key in current) {
      if (Object.prototype.hasOwnProperty.call(current, key)) return false;
    }
    return true;
  }"""
    compare_call = "if (sameValue(target[key], value, nextIsEmptyObject)) return false;"

    if marker in source:
        required = (
            marker,
            same_value_signature,
            set_signature,
            "if (nextIsEmptyObject) {",
            "if (Object.prototype.hasOwnProperty.call(current, key)) return false;",
            "sameValue(target[key], value, nextIsEmptyObject)",
        )
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Amap empty-object comparison marker/structure drift")
        for old, new in AMAP_EMPTY_OBJECT_COMPARE_CALLS:
            if source.count(new) != 1 or old in source:
                raise ValueError("Amap empty-object callsite inventory drift")
        return source

    old_same_signature = "function sameValue(current, next) {"
    old_set_signature = "function setIfDifferent(target, key, value) {"
    generic_guard = (
        '  if (!next || typeof next !== "object" || !current || typeof current !== "object" || Array.isArray(current)) return false;'
    )
    old_compare_call = "if (sameValue(target[key], value)) return false;"
    if (source.count(old_same_signature) != 1 or source.count(old_set_signature) != 1 or
            source.count(generic_guard) != 1 or source.count(old_compare_call) != 1):
        raise ValueError("Amap empty-object comparison helper anchors changed")

    source = source.replace(old_same_signature, same_value_signature, 1)
    source = source.replace(generic_guard, generic_guard + "\n" + fast_path, 1)
    source = source.replace(old_set_signature, set_signature, 1)
    source = source.replace(old_compare_call, compare_call, 1)
    for old, new in AMAP_EMPTY_OBJECT_COMPARE_CALLS:
        if source.count(old) != 1:
            raise ValueError("Amap empty-object callsite inventory drift: " + old)
        source = source.replace(old, new, 1)

    source = source.replace(
        same_value_signature,
        marker + "\n" + same_value_signature,
        1,
    )
    if (source.count(marker) != 1 or source.count("if (nextIsEmptyObject) {") != 1 or
            source.count("sameValue(target[key], value, nextIsEmptyObject)") != 1):
        raise ValueError("Amap empty-object comparison postcondition failed")
    return source


def defer_response_helpers(source):
    """Initialize Amap response helpers only after both early-exit gates."""
    marker = DEFERRED_HELPERS_MARKER
    if source.count(marker) > 1:
        raise ValueError("Amap deferred helper marker is duplicated")
    if source.count(TRACKING_MARKER) != 1:
        raise ValueError("Amap deferred helper tracking marker missing or duplicated")

    body_guard = "if (!$response.body) {"
    parse_anchor = "let obj = JSON.parse($response.body);"
    if source.count(body_guard) != 1 or source.count(parse_anchor) != 1 or source.count(GUARD_MARKER) != 1:
        raise ValueError("Amap deferred helper gate boundaries changed")

    body_position = source.index(body_guard)
    guard_position = source.index(GUARD_MARKER)
    marker_position = source.find(marker)
    tracking_position = source.index(TRACKING_MARKER)
    parse_position = source.index(parse_anchor)

    required = (
        "let modified = false;",
        "function sameValue(",
        "function setIfDifferent(",
        "function deleteIfPresent(",
        "const AMAP_AD_DYNAMIC_ID = /ads-\\d+/;",
        "function compactInPlace(items, mode)",
    )
    if any(token not in source[tracking_position:parse_position] for token in required):
        raise ValueError("Amap deferred response helper inventory changed")

    if marker_position >= 0:
        if not (body_position < guard_position < marker_position < tracking_position < parse_position):
            raise ValueError("Amap deferred helpers are outside the supported non-empty route gate")
        return source

    if not tracking_position < body_position:
        raise ValueError("Amap legacy helper block is not at the expected pre-gate location")

    helper_block = source[tracking_position:body_position].strip()
    if not helper_block.startswith(TRACKING_MARKER):
        raise ValueError("Amap legacy helper block boundary changed")

    source = source[:tracking_position] + source[body_position:]
    parse_position = source.index(parse_anchor)
    insertion = marker + "\n" + helper_block + "\n"
    source = source[:parse_position] + insertion + source[parse_position:]

    marker_position = source.index(marker)
    tracking_position = source.index(TRACKING_MARKER)
    body_position = source.index(body_guard)
    guard_position = source.index(GUARD_MARKER)
    parse_position = source.index(parse_anchor)
    if not (body_position < guard_position < marker_position < tracking_position < parse_position):
        raise ValueError("Amap deferred helper migration did not reach the canonical layout")
    return source

def optimize_source(source, commit="unknown"):
    if MARKER in source:
        if source.count(MARKER) != 1 or source.count(GUARD_MARKER) != 1:
            raise ValueError("Amap optimizer markers are inconsistent")
        source = restore_cached_route_dispatch(source)
        source = repair_supported_route_guard(source)
        source = optimize_shared_dynamic_ad_matcher(optimize_scalar_membership(compact_search_suggestions_in_place(hoist_static_arrays(source))))
        source = optimize_route_info_cached_references(source)
        source = optimize_route_plan_cached_references(source)
        source = instrument_mutations(source)
        source = compact_search_suggestions_in_place(hoist_static_arrays(source))
        source = optimize_compaction_modes(source)
        source = optimize_nodefaasv3_profile_cleanup(source)
        source = optimize_compaction_modes(source)
        source = optimize_af_nearby(source)
        source = optimize_hotword(source)
        source = optimize_before_navi_tips(source)
        source = instrument_mutations(source)
        source = optimize_cached_route_dispatch(source)
        source = optimize_splash_creative_reference_cache(source)
        source = optimize_suggestion_list_reference_cache(source)
        source = localize_route_static_filter_arrays(source)
        source = optimize_empty_object_first_key_comparison(source)
        source = defer_response_helpers(source)
        if ".filter(" in source or "function compactInPlace(items, mode)" not in source:
            raise ValueError("Amap optimized runtime has drifted")
        return source
    body_guard = "if (!$response.body) $done({});"
    if source.count(body_guard) != 1:
        raise ValueError("Amap empty-body guard anchor changed")
    source = source.replace(body_guard, "if (!$response.body) {\n  $done({});\n} else {", 1)
    url_anchor = "const url = $request.url;"
    if source.count(url_anchor) != 1:
        raise ValueError("Amap URL anchor changed")
    source = source.replace(url_anchor, url_anchor + "\n" + HELPER, 1)
    parse_anchor = "let obj = JSON.parse($response.body);"
    if source.count(parse_anchor) != 1:
        raise ValueError("Amap JSON.parse anchor changed")
    source = source.replace(parse_anchor, ROUTE_GUARD + parse_anchor, 1)
    end_anchor = "\n$done({body: JSON.stringify(obj)});"
    if source.count(end_anchor) != 1:
        raise ValueError("Amap completion anchor changed")
    source = source.replace(end_anchor, end_anchor + "\n}\n}", 1)
    matches = list(FILTER_ASSIGNMENT.finditer(source))
    if len(matches) != 11:
        raise ValueError("Amap filter inventory changed: expected 11, got %d" % len(matches))
    source = FILTER_ASSIGNMENT.sub(lambda match: "compactInPlace(%s, " % match.group(1), source)
    if re.search(r"\.filter\s*\(", source):
        raise ValueError("Amap allocating Array.filter remains")
    if source.count("compactInPlace(") != 14:
        raise ValueError("Amap in-place compaction call inventory drift")
    source = compact_search_suggestions_in_place(hoist_static_arrays(source))
    source = optimize_scalar_membership(source)
    source = optimize_shared_dynamic_ad_matcher(source)
    source = optimize_route_info_cached_references(source)
    source = optimize_route_plan_cached_references(source)
    source = instrument_mutations(source)
    source = optimize_compaction_modes(source)
    source = optimize_nodefaasv3_profile_cleanup(source)
    source = optimize_compaction_modes(source)
    source = optimize_af_nearby(source)
    source = optimize_hotword(source)
    source = optimize_before_navi_tips(source)
    source = instrument_mutations(source)
    source = optimize_cached_route_dispatch(source)
    source = optimize_splash_creative_reference_cache(source)
    source = optimize_suggestion_list_reference_cache(source)
    source = localize_route_static_filter_arrays(source)
    source = optimize_empty_object_first_key_comparison(source)
    source = defer_response_helpers(source)
    return MARKER + commit + "\n" + source

def rewrite_plugin(plugin):
    local_count, remote_count = plugin.count(LOCAL), plugin.count(REMOTE)
    if local_count and remote_count:
        raise ValueError("mixed local and remote Amap R-Store script URLs")
    if local_count:
        if local_count != 14:
            raise ValueError("Amap local trigger inventory changed: expected 14, got %d" % local_count)
        return plugin
    if remote_count != 14:
        raise ValueError("Amap trigger inventory changed: expected 14, got %d" % remote_count)
    result = plugin.replace(REMOTE, LOCAL)
    if REMOTE in result or result.count(LOCAL) != 14:
        raise ValueError("Amap local trigger migration incomplete")
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source")
    parser.add_argument("--output")
    parser.add_argument("--upstream-commit", default="unknown")
    parser.add_argument("--plugin")
    args = parser.parse_args()
    if args.source or args.output:
        if not args.source or not args.output:
            parser.error("--source and --output must be supplied together")
        result = optimize_source(Path(args.source).read_text(encoding="utf-8-sig"), args.upstream_commit)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(result, encoding="utf-8")
        print("Optimized Amap R-Store handler: %s (%d bytes)" % (args.output, len(result)))
    if args.plugin:
        path = Path(args.plugin)
        path.write_text(rewrite_plugin(path.read_text(encoding="utf-8-sig")), encoding="utf-8")
        print("Migrated all fourteen Amap R-Store response hooks to the local handler")
    if not (args.source or args.output or args.plugin):
        parser.error("provide source/output and/or plugin")

if __name__ == "__main__":
    main()
