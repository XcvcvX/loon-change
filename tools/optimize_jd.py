#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the local Jingdong response cleaner and route the aggregate trigger to it."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/jd.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/jingdong/jd.js"
LOCAL_FULL_TRIGGER = r"http-response ^https?:\/\/api\.m\.jd\.com\/client\.action\?functionId=(?:deliverLayer|getTabHomeInfo|myOrderInfo|orderTrackBusiness|personinfoBusiness|start|welcomeHome|readCustomSurfaceList) script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/jingdong/jd.js,tag=JD,requires-body=true"
LOCAL_CORE_TRIGGER = r"http-response ^https?:\/\/api\.m\.jd\.com\/client\.action\?functionId=(?:deliverLayer|getTabHomeInfo|myOrderInfo|orderTrackBusiness|personinfoBusiness|start|readCustomSurfaceList) script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/jingdong/jd.js,tag=JD-CONSOLIDATED,requires-body=true"
LOCAL_OPTIONAL_WELCOME_TRIGGER = r'response if ${url} ~= /^https:\/\/api\.m\.jd\.com\/client\.action\?functionId=welcomeHome/i then script("https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/jingdong/jd.js", {${jkds_enable}}) with tag="JD-CONSOLIDATED-WELCOME", timeout=60, requires_body=true'
MARKER_PREFIX = "// loon-change: Jingdong in-place response compaction and lazy serialization v1; upstream zirawell/R-Store@"
ARRAY_LENGTH_OWNERSHIP_MARKER = "// loon-change: Jingdong array helper owns length checks v1"
ROUTES = (
    "start",
    "welcomeHome",
    "readCustomSurfaceList",
    "deliverLayer",
    "orderTrackBusiness",
    "getTabHomeInfo",
    "myOrderInfo",
    "personinfoBusiness",
)

HEADER = """{marker}
(function () {{
  const url = ($request && $request.url) || "";
  const body = $response && $response.body;
  const argument = typeof $argument !== "undefined" ? $argument : null;
  const welcomeExtraEnabled = Boolean(
    argument && typeof argument === "object" && argument.jkds_enable === true
  );

  // loon-change: Jingdong single-pass route classification v1
  const route =
    url.includes("functionId=start") ? "start" :
    url.includes("functionId=welcomeHome") ? "welcomeHome" :
    url.includes("functionId=readCustomSurfaceList") ? "readCustomSurfaceList" :
    url.includes("functionId=deliverLayer") ? "deliverLayer" :
    url.includes("functionId=orderTrackBusiness") ? "orderTrackBusiness" :
    url.includes("functionId=getTabHomeInfo") ? "getTabHomeInfo" :
    url.includes("functionId=myOrderInfo") ? "myOrderInfo" :
    url.includes("functionId=personinfoBusiness") ? "personinfoBusiness" : "";
  const shouldProcess = route !== "";
  if (!shouldProcess || typeof body !== "string" || !body) {{
    $done({{}});
    return;
  }}

  let obj;
  try {{
    obj = JSON.parse(body);
  }} catch (_) {{
    $done({{}});
    return;
  }}
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {{
    $done({{}});
    return;
  }}

  let modified = false;

  function compactJdServiceList(items) {{
    const length = items.length;
    let write = 0;
    for (let read = 0; read < length; read++) {{
      const card = items[read];
      if (!(card && card.serviceTitle === "精选特惠")) {{
        if (write !== read) items[write] = card;
        write++;
      }}
    }}
    if (write !== length) {{
      items.length = write;
      modified = true;
    }}
  }}

  // Dispatch once per array, then walk by index without per-item predicate callbacks.
  function compactJdInPlace(items, mode, welcomeExtraEnabled) {{
    if (!Array.isArray(items)) return items;
    const length = items.length;
    let write = 0;
    if (mode === "welcome") {{
      for (let read = 0; read < length; read++) {{
        const item = items[read];
        const type = item && item.type;
        const included = type === "topTab" || type === "searchC" || type === "dynamicIcon" ||
          type === "locPermission" || type === "login" || type === "hybrid" || type === "recommend";
        const extraExcluded = type === "bottomXview" || type === "float" || type === "photoCeiling" ||
          type === "ruleFloat" || type === "searchIcon" || type === "topRotate" || type === "tabBarAtmosphere";
        if (included && (!welcomeExtraEnabled || !extraExcluded)) {{
          if (write !== read) items[write] = item;
          write++;
        }}
      }}
    }} else if (mode === "custom") {{
      for (let read = 0; read < length; read++) {{
        const item = items[read];
        const name = item && item.functionId;
        if (name === "index" || name === "messagenew" || name === "cart" || name === "home") {{
          if (write !== read) items[write] = item;
          write++;
        }}
      }}
    }} else if (mode === "delivery") {{
      for (let read = 0; read < length; read++) {{
        const item = items[read];
        const id = item && item.mId;
        if (id !== "banner" && id !== "jdDeliveryBanner") {{
          if (write !== read) items[write] = item;
          write++;
        }}
      }}
    }} else if (mode === "order") {{
      for (let read = 0; read < length; read++) {{
        const floor = items[read];
        const id = floor && floor.mId;
        if (id === "bannerFloor" || id === "bpDynamicFloor" || id === "plusFloor") continue;
        if (id === "virtualServiceCenter") {{
          const data = floor.data;
          const centers = data && data.virtualServiceCenters;
          if (Array.isArray(centers)) {{
            const centerLength = centers.length;
            for (let centerIndex = 0; centerIndex < centerLength; centerIndex++) {{
              const center = centers[centerIndex];
              const serviceList = center && center.serviceList;
              if (Array.isArray(serviceList) && serviceList.length > 0) compactJdServiceList(serviceList);
            }}
          }}
        }} else if (id === "customerServiceFloor") {{
          const data = floor.data;
          if (data && data.moreText) {{
            deleteIfPresent(data, "moreIcon");
            deleteIfPresent(data, "moreIcon_dark");
            if (data.moreText !== " ") {{ data.moreText = " "; modified = true; }}
          }}
        }}
        if (write !== read) items[write] = floor;
        write++;
      }}
    }} else return items;
    if (write !== length) {{
      items.length = write;
      modified = true;
    }}
    return items;
  }}
  function deleteIfPresent(target, key) {{
    if (target && Object.prototype.hasOwnProperty.call(target, key)) {{
      delete target[key];
      modified = true;
    }}
  }}

  // loon-change: Jingdong clear-array property single-read cache v1
  function clearArrayIfNeeded(target, key) {{
    if (!target) return;
    const current = target[key];
    if (Array.isArray(current) && current.length > 0) {{
      target[key] = [];
      modified = true;
    }}
  }}



"""
 
def replace_once(source: str, old: str, new: str, description: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError("%s anchor count changed: expected 1, got %d" % (description, count))
    return source.replace(old, new, 1)


def _replace_array_constant(source: str, name: str, function: str) -> str:
    pattern = re.compile(r"const " + re.escape(name) + r"\s*=\s*\[[\s\S]*?\];")
    source, count = pattern.subn(function, source, count=1)
    if count != 1:
        raise ValueError("%s upstream allowlist changed; refusing optimization" % name)
    return source


def _remove_array_constant(source: str, name: str) -> str:
    pattern = re.compile(r"const " + re.escape(name) + r"\s*=\s*\[[\s\S]*?\];")
    source, count = pattern.subn("", source, count=1)
    if count != 1:
        raise ValueError("%s upstream allowlist changed; refusing optimization" % name)
    return source

def _validate_upstream(source: str) -> None:
    for route in ROUTES:
        token = "functionId=" + route
        if source.count(token) != 1:
            raise ValueError("Jingdong route inventory changed: %s count != 1" % route)
    if source.count(".filter(") != 4:
        raise ValueError("Jingdong array-filter inventory changed; expected four reviewed filters")
    expected_arrays = {
        "newFloors": 2,
        "newItems": 1,
        "newCards": 1,
    }
    for name, expected in expected_arrays.items():
        count = len(re.findall(r"\b(?:let|const)\s+" + name + r"\s*=\s*\[\]", source))
        if count != expected:
            raise ValueError("Jingdong %s allocation inventory changed: expected %d, got %d"
                             % (name, expected, count))
    for token in (
        'obj.floorList = obj.floorList.filter((i) => WELCOME_HOME_TYPE_INCLUDE.includes(i?.type));',
        'obj.result.modeMap.dark.navigationAll = obj.result.modeMap.dark.navigationAll.filter((i) => CUSTOM_SURFACE_NAME_INCLUDE.includes(i?.functionId));',
        'obj.result.modeMap.normal.navigationAll = obj.result.modeMap.normal.navigationAll.filter((i) => CUSTOM_SURFACE_NAME_INCLUDE.includes(i?.functionId));',
        'obj.floors = obj.floors.filter((i) => !["banner", "jdDeliveryBanner"]?.includes(i?.mId));',
        'if (card?.serviceTitle === "精选特惠") {',
        'floor.data.virtualServiceCenters = newItems;',
        'floor.data.moreText = " ";',
        'newFloors.push(floor);',
        'floor.data?.commonPopup_dynamic;',
        'floor.data?.commonWindows?.length',
        'floor.data?.newPlusBlackCard;',
    ):
        if token not in source:
            raise ValueError("Jingdong upstream behavior marker missing: " + token)



def optimize_array_length_ownership(source: str) -> str:
    """Let indexed compaction helpers own the one array-length read."""
    marker = ARRAY_LENGTH_OWNERSHIP_MARKER
    required = (
        marker,
        "if (Array.isArray(serviceList)) compactJdServiceList(serviceList);",
        'compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
        'compactJdInPlace(darkNavigation, "custom");',
        'compactJdInPlace(normalNavigation, "custom");',
        'compactJdInPlace(obj.floors, "delivery");',
        'compactJdInPlace(obj.floors, "order");',
        "const personalFloors = obj?.floors;",
        "const othersFloors = others?.floors;",
    )
    forbidden = (
        "serviceList.length > 0",
        "if (obj?.floorList?.length > 0)",
        "if (Array.isArray(darkNavigation) && darkNavigation.length > 0)",
        "if (Array.isArray(normalNavigation) && normalNavigation.length > 0)",
        "if (obj?.floors?.length > 0)",
        "if (Array.isArray(obj.floors) && obj.floors.length > 0)",
        "if (!Array.isArray(floors) || floors.length === 0)",
        "obj?.others?.floors?.length > 0",
    )
    if marker in source:
        length_owner = r"const length = floors\.length;\n[ \t]+if \(length === 0\) return floors;"
        if (any(token not in source for token in required) or
                len(re.findall(length_owner, source)) != 1):
            raise ValueError("Jingdong array length ownership marker exists but structure is incomplete")
        if any(token in source for token in forbidden):
            raise ValueError("Jingdong duplicate array length guard remains after optimization")
        return source

    replacements = (
        (
            "if (Array.isArray(serviceList) && serviceList.length > 0) compactJdServiceList(serviceList);",
            "if (Array.isArray(serviceList)) compactJdServiceList(serviceList);",
            "Jingdong nested service-list guard",
        ),
        (
            '  if (obj?.floorList?.length > 0) {\n    // 首页 图层列表\n    compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);\n  }',
            '  // 首页 图层列表\n  compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
            "Jingdong welcome floor guard",
        ),
        (
            '  if (Array.isArray(darkNavigation) && darkNavigation.length > 0) {\n    compactJdInPlace(darkNavigation, "custom");\n  }',
            '  compactJdInPlace(darkNavigation, "custom");',
            "Jingdong dark navigation guard",
        ),
        (
            '  if (Array.isArray(normalNavigation) && normalNavigation.length > 0) {\n    compactJdInPlace(normalNavigation, "custom");\n  }',
            '  compactJdInPlace(normalNavigation, "custom");',
            "Jingdong normal navigation guard",
        ),
        (
            '  if (obj?.floors?.length > 0) {\n    // 运费八折\n    compactJdInPlace(obj.floors, "delivery");\n  }',
            '  // 运费八折\n  compactJdInPlace(obj.floors, "delivery");',
            "Jingdong delivery floor guard",
        ),
        (
            '  if (Array.isArray(obj.floors) && obj.floors.length > 0) {\n    compactJdInPlace(obj.floors, "order");\n  }',
            '  compactJdInPlace(obj.floors, "order");',
            "Jingdong order floor guard",
        ),
        (
            "  if (!Array.isArray(floors) || floors.length === 0) return floors;\n  const length = floors.length;",
            "  if (!Array.isArray(floors)) return floors;\n  const length = floors.length;\n  if (length === 0) return floors;",
            "Jingdong processFloors length owner",
        ),
        (
            '  if (obj?.floors?.length > 0) {\n    obj.floors = processFloors(obj.floors);\n  }\n  \n  if (obj?.others?.floors?.length > 0) {\n    obj.others.floors = processFloors(obj.others.floors);\n  }',
            '  const personalFloors = obj?.floors;\n  if (Array.isArray(personalFloors)) {\n    obj.floors = processFloors(personalFloors);\n  }\n  const others = obj?.others;\n  const othersFloors = others?.floors;\n  if (Array.isArray(othersFloors)) {\n    others.floors = processFloors(othersFloors);\n  }',
            "Jingdong profile floor references",
        ),
    )
    for old, new, label in replacements:
        count = source.count(old)
        if count != 1:
            raise ValueError("%s anchor changed: expected 1, got %d" % (label, count))
        source = source.replace(old, new, 1)

    marker_anchor = "  function compactJdServiceList(items) {"
    if source.count(marker_anchor) != 1:
        raise ValueError("Jingdong array helper marker anchor changed")
    source = source.replace(marker_anchor, "  " + marker + "\n" + marker_anchor, 1)

    length_owner = r"const length = floors\.length;\n[ \t]+if \(length === 0\) return floors;"
    if any(token not in source for token in required) or len(re.findall(length_owner, source)) != 1:
        raise ValueError("Jingdong array length ownership postcondition failed")
    if any(token in source for token in forbidden):
        raise ValueError("Jingdong duplicate array length guard remains after optimization")
    return source



START_SPLASH_PROPERTY_CACHE_MARKER = "// loon-change: Jingdong start splash property read cache v1"
ORDER_COMMENT_INFO_CACHE_MARKER = "// loon-change: Jingdong order comment-remind reference cache v1"


def optimize_start_splash_property_reads(source: str) -> str:
    marker = START_SPLASH_PROPERTY_CACHE_MARKER
    required = (
        marker,
        "const splashImages = obj?.images;",
        "if (splashImages?.length > 0) {",
        "const showTimesDaily = obj?.showTimesDaily;",
        "if (showTimesDaily) {",
        "obj.images = [];",
        "obj.showTimesDaily = 0;",
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Jingdong start splash property-cache marker/structure drift")
        if "if (obj?.images?.length > 0)" in source or "if (obj?.showTimesDaily)" in source:
            raise ValueError("Jingdong start splash repeated property reads remain")
        return source

    old_images = """  if (obj?.images?.length > 0) {
    obj.images = [];"""
    new_images = """  // loon-change: Jingdong start splash property read cache v1
  const splashImages = obj?.images;
  if (splashImages?.length > 0) {
    obj.images = [];"""
    old_daily = """  if (obj?.showTimesDaily) {
    obj.showTimesDaily = 0;"""
    new_daily = """  const showTimesDaily = obj?.showTimesDaily;
  if (showTimesDaily) {
    obj.showTimesDaily = 0;"""
    if source.count(old_images) != 1 or source.count(old_daily) != 1:
        raise ValueError("Jingdong start splash property-cache anchors changed; refusing optimization")
    source = source.replace(old_images, new_images, 1)
    source = source.replace(old_daily, new_daily, 1)
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise ValueError("Jingdong start splash property-cache postcondition failed")
    return source

def optimize_order_comment_info_reference(source: str) -> str:
    marker = ORDER_COMMENT_INFO_CACHE_MARKER
    required = (
        marker,
        "const commentRemindInfo = data && data.commentRemindInfo;",
        "const infos = commentRemindInfo && commentRemindInfo.infos;",
        "commentRemindInfo.infos = [];",
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Jingdong order comment-remind reference-cache marker/structure drift")
        if "data.commentRemindInfo.infos = [];" in source:
            raise ValueError("Jingdong order comment-remind repeated nested access remains")
        return source
    old = "    const infos = data && data.commentRemindInfo && data.commentRemindInfo.infos;\n    if (Array.isArray(infos) && infos.length > 0) {\n      data.commentRemindInfo.infos = [];"
    new = "    // loon-change: Jingdong order comment-remind reference cache v1\n    const commentRemindInfo = data && data.commentRemindInfo;\n    const infos = commentRemindInfo && commentRemindInfo.infos;\n    if (Array.isArray(infos) && infos.length > 0) {\n      commentRemindInfo.infos = [];"
    if source.count(old) != 1:
        raise ValueError("Jingdong order comment-remind reference-cache anchor changed; refusing optimization")
    source = source.replace(old, new, 1)
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise ValueError("Jingdong order comment-remind reference-cache postcondition failed")
    return source

FLOOR_DATA_LAZY_READ_MARKER = "// loon-change: Jingdong lazy floor.data access v1"


def optimize_lazy_floor_data_access(source: str) -> str:
    marker = FLOOR_DATA_LAZY_READ_MARKER
    required_patterns = (
        r'if \(id === "basefloorinfo"\) \{\n[ \t]+const data = floor\.data;',
        r'\} else if \(id === "orderIdFloor"\) \{\n[ \t]+const data = floor\.data;',
        r'\} else if \(id === "userinfo"\) \{\n[ \t]+deleteIfPresent\(floor\.data, "newPlusBlackCard"\);',
    )
    if marker in source:

        if source.count(marker) != 1 or any(not re.search(pattern, source) for pattern in required_patterns):
            raise ValueError("Jingdong lazy floor.data marker/structure drift")
        if re.search(r'(?m)^[ \t]+const data = floor\.data;\n[ \t]*\n[ \t]*(?:if|else if) \(id ===', source):
            raise ValueError("Jingdong eager floor.data read remains")
        return source
    old = '''function cleanFloorData(floor, id) {
  if (!floor || !id) return;
  const data = floor.data;

  if (id === "basefloorinfo") {
    deleteIfPresent(data, "commonPopup");
    deleteIfPresent(data, "commonPopup_dynamic");
    clearArrayIfNeeded(data, "commonTips");
    clearArrayIfNeeded(data, "commonWindows");
    deleteIfPresent(data, "floatLayer");
  } else if (id === "orderIdFloor") {
    // loon-change: Jingdong order comment-remind reference cache v1
    const commentRemindInfo = data && data.commentRemindInfo;
    const infos = commentRemindInfo && commentRemindInfo.infos;
    if (Array.isArray(infos) && infos.length > 0) {
      commentRemindInfo.infos = [];
      modified = true;
    }
  } else if (id === "userinfo") {
    deleteIfPresent(data, "newPlusBlackCard");
  }
}'''
    new = '''function cleanFloorData(floor, id) {
  if (!floor || !id) return;

  // loon-change: Jingdong lazy floor.data access v1
  if (id === "basefloorinfo") {
    const data = floor.data;
    deleteIfPresent(data, "commonPopup");
    deleteIfPresent(data, "commonPopup_dynamic");
    clearArrayIfNeeded(data, "commonTips");
    clearArrayIfNeeded(data, "commonWindows");
    deleteIfPresent(data, "floatLayer");
  } else if (id === "orderIdFloor") {
    const data = floor.data;
    // loon-change: Jingdong order comment-remind reference cache v1
    const commentRemindInfo = data && data.commentRemindInfo;
    const infos = commentRemindInfo && commentRemindInfo.infos;
    if (Array.isArray(infos) && infos.length > 0) {
      commentRemindInfo.infos = [];
      modified = true;
    }
  } else if (id === "userinfo") {
    deleteIfPresent(floor.data, "newPlusBlackCard");
  }
}'''
    if source.count(old) != 1:
        raise ValueError("Jingdong cleanFloorData anchor changed; refusing lazy access optimization")
    source = source.replace(old, new, 1)
    if source.count(marker) != 1 or any(not re.search(pattern, source) for pattern in required_patterns):
        raise ValueError("Jingdong lazy floor.data postcondition failed")
    return source



ORDER_SERVICE_HELPER_MARKER = "// loon-change: Jingdong order-only service-list helper v1"
PERSONINFO_HELPERS_MARKER = "// loon-change: Jingdong personinfo route-scoped floor helpers v1"
COMPACTION_HELPER_MARKER = "// loon-change: Jingdong route-scoped compaction helper v1"


def optimize_route_scoped_helpers(source: str) -> str:
    """Create the order/profile-only helpers only after their consuming route is selected."""
    if ORDER_SERVICE_HELPER_MARKER in source or PERSONINFO_HELPERS_MARKER in source:
        if (source.count(ORDER_SERVICE_HELPER_MARKER) != 1 or
                source.count(PERSONINFO_HELPERS_MARKER) != 1):
            raise ValueError("Jingdong route-scoped helper markers are incomplete")
        order_at = source.index(ORDER_SERVICE_HELPER_MARKER)
        order_branch = source.index('} else if (mode === "order") {')
        order_length_marker_at = source.index(ARRAY_LENGTH_OWNERSHIP_MARKER)
        order_call = source.index("compactJdServiceList(serviceList);", order_at)
        person_at = source.index(PERSONINFO_HELPERS_MARKER)
        person_branch = source.index('} else if (route === "personinfoBusiness") {')
        person_use = source.index("const personalFloors = obj?.floors;", person_at)
        if not (order_branch < order_at < order_length_marker_at < order_call and
                person_branch < person_at < person_use):
            raise ValueError("Jingdong route-scoped helper placement drift")
        if (source.count("const compactJdServiceList = function compactJdServiceList(items)") != 1 or
                source.count("const cleanFloorData = function cleanFloorData(floor, id)") != 1 or
                source.count("const processFloors = function processFloors(floors)") != 1):
            raise ValueError("Jingdong route-scoped helper inventory drift")
        if (re.search(r"(?m)^  function compactJdServiceList\(items\)", source) or
                re.search(r"(?m)^function (?:cleanFloorData|processFloors)\(", source)):
            raise ValueError("Jingdong eager helper declaration remains")
        return source

    if re.search(r"(?m)^  const compactJdServiceList = function", source):
        raise ValueError("Jingdong order helper has an unmarked partial migration")
    service_pattern = re.compile(
        r"(?m)^  function compactJdServiceList\(items\) \{\n([\s\S]*?)\n  \}\n"
    )
    service_matches = list(service_pattern.finditer(source))
    if len(service_matches) != 1:
        raise ValueError("Jingdong service-list helper anchor changed")
    service_body = service_matches[0].group(1)
    service_nested = (
        "      " + ORDER_SERVICE_HELPER_MARKER + "\n"
        "      " + ARRAY_LENGTH_OWNERSHIP_MARKER + "\n"
        "      const compactJdServiceList = function compactJdServiceList(items) {\n"
        + "\n".join("    " + line for line in service_body.splitlines())
        + "\n      };"
    )
    source = service_pattern.sub("", source, count=1)
    length_marker_line = "  " + ARRAY_LENGTH_OWNERSHIP_MARKER + "\n"
    if source.count(length_marker_line) != 1:
        raise ValueError("Jingdong array-length ownership marker location drift")
    source = source.replace(length_marker_line, "", 1)
    order_anchor = '    } else if (mode === "order") {\n'
    if source.count(order_anchor) != 1:
        raise ValueError("Jingdong order-mode helper insertion anchor changed")
    source = source.replace(order_anchor, order_anchor + service_nested + "\n", 1)

    clean_pattern = re.compile(
        r"(?m)^function cleanFloorData\(floor, id\) \{\n([\s\S]*?)\n\}\n\n(?=function processFloors)"
    )
    clean_matches = list(clean_pattern.finditer(source))
    if len(clean_matches) != 1:
        raise ValueError("Jingdong cleanFloorData helper anchor changed")
    clean_body = clean_matches[0].group(1)
    source = clean_pattern.sub("", source, count=1)

    process_pattern = re.compile(
        r"(?m)^function processFloors\(floors\) \{\n([\s\S]*?)\n\}(?=\n\}\)\(\);|$)"
    )
    process_matches = list(process_pattern.finditer(source))
    if len(process_matches) != 1:
        raise ValueError("Jingdong processFloors helper anchor changed")
    process_body = process_matches[0].group(1)
    source = process_pattern.sub("", source, count=1)

    person_nested = (
        "  " + PERSONINFO_HELPERS_MARKER + "\n"
        "  const cleanFloorData = function cleanFloorData(floor, id) {\n"
        + "\n".join("  " + line for line in clean_body.splitlines())
        + "\n  };\n\n"
        "  const processFloors = function processFloors(floors) {\n"
        + "\n".join("  " + line for line in process_body.splitlines())
        + "\n  };"
    )
    person_anchor = '  const personalFloors = obj?.floors;'
    if source.count(person_anchor) != 1:
        raise ValueError("Jingdong personinfo helper insertion anchor changed")
    source = source.replace(person_anchor, person_nested + "\n" + person_anchor, 1)

    required = (
        ORDER_SERVICE_HELPER_MARKER,
        PERSONINFO_HELPERS_MARKER,
        ARRAY_LENGTH_OWNERSHIP_MARKER,
        "const compactJdServiceList = function compactJdServiceList(items)",
        "const cleanFloorData = function cleanFloorData(floor, id)",
        "const processFloors = function processFloors(floors)",
        "compactJdServiceList(serviceList);",
        "cleanFloorData(floor, id);",
    )
    if any(source.count(token) != 1 for token in required):
        raise ValueError("Jingdong route-scoped helper postcondition failed")
    return source


def optimize_route_scoped_compaction_helper(source: str) -> str:
    """Create the shared array compactor only for routes that actually call it."""
    marker = COMPACTION_HELPER_MARKER
    condition = """  if (
    route === "welcomeHome" ||
    route === "readCustomSurfaceList" ||
    route === "deliverLayer" ||
    route === "orderTrackBusiness" ||
    route === "myOrderInfo"
  ) {"""
    assignment = "compactJdInPlace = function compactJdInPlace(items, mode, welcomeExtraEnabled)"
    delete_anchor = "  function deleteIfPresent(target, key) {"

    def validate(result: str) -> str:
        required = (
            marker,
            "  let compactJdInPlace;",
            condition,
            assignment,
            'compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
            'compactJdInPlace(darkNavigation, "custom");',
            'compactJdInPlace(normalNavigation, "custom");',
            'compactJdInPlace(obj.floors, "delivery");',
            'compactJdInPlace(obj.floors, "order");',
        )
        if result.count(marker) != 1 or any(token not in result for token in required):
            raise ValueError("Jingdong route-scoped compaction helper marker/structure drift")
        if result.count(assignment) != 1 or re.search(r"(?m)^  function compactJdInPlace\(", result):
            raise ValueError("Jingdong eager compaction helper declaration remains")
        marker_at = result.index(marker)
        parse_at = result.index("obj = JSON.parse(body);")
        helper_at = result.index(assignment)
        delete_at = result.index(delete_anchor)
        if not (parse_at < marker_at < helper_at < delete_at):
            raise ValueError("Jingdong compaction helper is outside the parsed route gate")
        if result.index(condition) < marker_at or result.index(condition) > helper_at:
            raise ValueError("Jingdong compaction helper route condition drift")
        return result

    if marker in source:
        return validate(source)

    if re.search(r"(?m)^  let compactJdInPlace;", source) or assignment in source:
        raise ValueError("Jingdong compaction helper has an unmarked partial migration")

    start_anchor = "  // Dispatch once per array, then walk by index without per-item predicate callbacks.\n  function compactJdInPlace("
    if source.count(start_anchor) != 1 or source.count(delete_anchor) != 1:
        raise ValueError("Jingdong shared compaction helper boundary changed")
    start = source.index(start_anchor)
    end = source.index(delete_anchor, start)
    legacy_block = source[start:end].rstrip()
    if not legacy_block.endswith("  }"):
        raise ValueError("Jingdong shared compaction helper closing anchor changed")

    indented = "\n".join(("  " + line) if line else "" for line in legacy_block.splitlines())
    function_anchor = "    function compactJdInPlace(items, mode, welcomeExtraEnabled) {"
    if indented.count(function_anchor) != 1:
        raise ValueError("Jingdong compaction function declaration anchor changed")
    indented = indented.replace(
        function_anchor,
        "    compactJdInPlace = function compactJdInPlace(items, mode, welcomeExtraEnabled) {",
        1,
    )
    if not indented.endswith("    }"):
        raise ValueError("Jingdong compaction function expression closing anchor changed")
    indented = indented[:-5] + "    };"

    wrapped = (
        "  " + marker + "\n"
        "  let compactJdInPlace;\n"
        + condition + "\n"
        + indented + "\n"
        "  }\n\n"
    )
    source = source[:start] + wrapped + source[end:]
    return validate(source)


def optimize_source(source: str, upstream_commit: str = "unknown") -> str:
    if MARKER_PREFIX in source:
        source = optimize_array_length_ownership(source)
        source = optimize_start_splash_property_reads(source)
        source = optimize_order_comment_info_reference(source)
        source = optimize_lazy_floor_data_access(source)
        source = optimize_route_scoped_helpers(source)
        source = optimize_route_scoped_compaction_helper(source)
        required = (
            COMPACTION_HELPER_MARKER,
            "let compactJdInPlace;",
            "compactJdInPlace = function compactJdInPlace(items, mode, welcomeExtraEnabled)",
            ORDER_SERVICE_HELPER_MARKER,
            PERSONINFO_HELPERS_MARKER,
            "const compactJdServiceList = function compactJdServiceList(items)",
            START_SPLASH_PROPERTY_CACHE_MARKER,
            "const splashImages = obj?.images;",
            "const showTimesDaily = obj?.showTimesDaily;",
            ORDER_COMMENT_INFO_CACHE_MARKER,
            "const commentRemindInfo = data && data.commentRemindInfo;",
            "const infos = commentRemindInfo && commentRemindInfo.infos;",
            "commentRemindInfo.infos = [];",
            "const processFloors = function processFloors(floors)",
            "const cleanFloorData = function cleanFloorData(floor, id)",
            "cleanFloorData(floor, id);",
            "// loon-change: Jingdong clear-array property single-read cache v1",
            "const current = target[key];",
            'clearArrayIfNeeded(obj, "webViewFloorList");',
            'compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
            'compactJdInPlace(darkNavigation, "custom");',
            'compactJdInPlace(normalNavigation, "custom");',
            'compactJdInPlace(obj.floors, "delivery");',
            'compactJdInPlace(obj.floors, "order");',
            "compactJdServiceList(serviceList);",
            '$done(modified ? { body: JSON.stringify(obj) } : {});',
        )
        if any(token not in source for token in required):
            raise ValueError("Jingdong optimization marker exists but required behavior is incomplete")
        if any(token in source for token in ("compactInPlace(", ".filter(", ".map(", ".forEach(", "newFloors = []", "newItems = []", "newCards = []")):
            raise ValueError("Jingdong optimization marker exists but allocation regression remains")
        if "readCustomSurfaceList\").*forEach" in source:
            raise ValueError("Jingdong custom-surface callback traversal remains")
        return source

    _validate_upstream(source)
    head = (
        'const url = $request.url;\n'
        'if (!$response.body) $done({});\n'
        'let obj = JSON.parse($response.body);'
    )
    if source.count(head) != 1:
        raise ValueError("Jingdong response entry point changed; refusing optimization")
    source = replace_once(
        source, head, HEADER.format(marker=MARKER_PREFIX + upstream_commit),
        "Jingdong response entry point",
    )

    source = _remove_array_constant(source, "PERSON_INFO_BUSINESS_MID_EXCLUDE")
    source = _remove_array_constant(source, "WELCOME_HOME_TYPE_INCLUDE")
    source = _remove_array_constant(source, "CUSTOM_SURFACE_NAME_INCLUDE")

    source = replace_once(
        source,
        "obj.images = [];",
        "obj.images = [];\n    modified = true;",
        "Jingdong splash image clear",
    )
    source = replace_once(
        source,
        "obj.showTimesDaily = 0;",
        "obj.showTimesDaily = 0;\n    modified = true;",
        "Jingdong splash daily count",
    )
    source = replace_once(
        source,
        "obj.floorList = obj.floorList.filter((i) => WELCOME_HOME_TYPE_INCLUDE.includes(i?.type));",
        "compactJdInPlace(obj.floorList, \"welcome\", welcomeExtraEnabled);",
        "Jingdong welcomeHome floor filter",
    )
    source = replace_once(
        source,
        '  if (obj?.webViewFloorList?.length > 0) {\n    obj.webViewFloorList = [];\n  }',
        '  clearArrayIfNeeded(obj, "webViewFloorList");',
        "Jingdong welcomeHome webview clear",
    )
    source = replace_once(
        source, "delete obj.promotionTabs;",
        "deleteIfPresent(obj, \"promotionTabs\");",
        "Jingdong welcomeHome promotion delete",
    )
    read_start = '} else if (url.includes("functionId=readCustomSurfaceList")) {'
    deliver_start = '}else if (url.includes("functionId=deliverLayer")'
    if source.count(read_start) != 1 or source.count(deliver_start) != 1:
        raise ValueError("Jingdong custom-surface route boundaries changed")
    start = source.index(read_start)
    end = source.index(deliver_start, start)
    read_branch = """} else if (url.includes("functionId=readCustomSurfaceList")) {
  const modeMap = obj.result && obj.result.modeMap;
  const darkNavigation = modeMap && modeMap.dark && modeMap.dark.navigationAll;
  if (Array.isArray(darkNavigation) && darkNavigation.length > 0) {
    compactJdInPlace(darkNavigation, "custom");
  }
  const normalNavigation = modeMap && modeMap.normal && modeMap.normal.navigationAll;
  if (Array.isArray(normalNavigation) && normalNavigation.length > 0) {
    compactJdInPlace(normalNavigation, "custom");
  }
"""
    source = source[:start] + read_branch + "} else if (url.includes(\"functionId=deliverLayer\")" + source[end + len(deliver_start):]

    source = replace_once(
        source, "delete obj.bannerInfo;",
        "deleteIfPresent(obj, \"bannerInfo\");",
        "Jingdong delivery banner delete",
    )
    source = replace_once(
        source,
        'obj.floors = obj.floors.filter((i) => !["banner", "jdDeliveryBanner"]?.includes(i?.mId));',
        "compactJdInPlace(obj.floors, \"delivery\");",
        "Jingdong delivery floor filter",
    )
    source = replace_once(
        source, "delete obj.result.iconInfo;",
        'deleteIfPresent(obj.result, "iconInfo");',
        "Jingdong new-products floating icon delete",
    )
    source = replace_once(
        source, "delete obj.result.roofTop;",
        'deleteIfPresent(obj.result, "roofTop");',
        "Jingdong new-products roof delete",
    )

    my_order_start = '} else if (url.includes("functionId=myOrderInfo")) {'
    person_start = '} else if (url.includes("functionId=personinfoBusiness")) {'
    if source.count(my_order_start) != 1 or source.count(person_start) != 1:
        raise ValueError("Jingdong order/profile route boundaries changed")
    start = source.index(my_order_start)
    end = source.index(person_start, start)
    my_order = """} else if (url.includes("functionId=myOrderInfo")) {
  if (Array.isArray(obj.floors) && obj.floors.length > 0) {
    compactJdInPlace(obj.floors, "order");
  }
"""
    source = source[:start] + my_order + source[end:]

    source = replace_once(
        source,
        "$done({body: JSON.stringify(obj)});",
        "$done(modified ? { body: JSON.stringify(obj) } : {});",
        "Jingdong lazy serialization",
    )

    clean_start = "/**\n * 清理单个楼层数据"
    process_start = "/**\n * 过滤并处理楼层数组"
    if source.count(clean_start) != 1 or source.count(process_start) != 1:
        raise ValueError("Jingdong floor helper boundaries changed")
    start = source.index(clean_start)
    end = source.index(process_start, start)
    clean_helper = """function cleanFloorData(floor, id) {
  if (!floor || !id) return;
  const data = floor.data;

  if (id === "basefloorinfo") {
    deleteIfPresent(data, "commonPopup");
    deleteIfPresent(data, "commonPopup_dynamic");
    clearArrayIfNeeded(data, "commonTips");
    clearArrayIfNeeded(data, "commonWindows");
    deleteIfPresent(data, "floatLayer");
  } else if (id === "orderIdFloor") {
    const infos = data && data.commentRemindInfo && data.commentRemindInfo.infos;
    if (Array.isArray(infos) && infos.length > 0) {
      data.commentRemindInfo.infos = [];
      modified = true;
    }
  } else if (id === "userinfo") {
    deleteIfPresent(data, "newPlusBlackCard");
  }
}

"""
    source = source[:start] + clean_helper + source[end:]

    process_start = "/**\n * 过滤并处理楼层数组"
    if source.count(process_start) != 1:
        raise ValueError("Jingdong processFloors helper missing")
    start = source.index(process_start)
    process_helper = """function processFloors(floors) {
  if (!Array.isArray(floors) || floors.length === 0) return floors;
  const length = floors.length;
  let write = 0;
  for (let read = 0; read < length; read++) {
    const floor = floors[read];
    const id = floor && floor.mId;
    if (
      id === "bigSaleFloor" || id === "buyOften" || id === "newAttentionCard" ||
      id === "newBigSaleFloor" || id === "newStyleAttentionCard" ||
      id === "newsFloor" || id === "noticeFloor" || id === "recommendfloor"
    ) continue;
    cleanFloorData(floor, id);
    if (write !== read) floors[write] = floor;
    write++;
  }
  if (write !== length) {
    floors.length = write;
    modified = true;
  }
  return floors;
}"""
    source = source[:start] + process_helper

    # Cache route classification once; dispatch branches reuse the selected route.
    route_branches = (
        ('if (url.includes("functionId=start"))', 'if (route === "start")'),
        ('} else if (url.includes("functionId=welcomeHome"))', '} else if (route === "welcomeHome")'),
        ('} else if (url.includes("functionId=readCustomSurfaceList"))', '} else if (route === "readCustomSurfaceList")'),
        ('} else if (url.includes("functionId=deliverLayer") || url.includes("functionId=orderTrackBusiness"))', '} else if (route === "deliverLayer" || route === "orderTrackBusiness")'),
        ('} else if (url.includes("functionId=getTabHomeInfo"))', '} else if (route === "getTabHomeInfo")'),
        ('} else if (url.includes("functionId=myOrderInfo"))', '} else if (route === "myOrderInfo")'),
        ('} else if (url.includes("functionId=personinfoBusiness"))', '} else if (route === "personinfoBusiness")'),
    )
    for old_route, new_route in route_branches:
        source = replace_once(source, old_route, new_route, "Jingdong cached route dispatch")

    source = optimize_array_length_ownership(source)
    source = optimize_start_splash_property_reads(source)
    source = optimize_order_comment_info_reference(source)
    source = optimize_lazy_floor_data_access(source)
    source = optimize_route_scoped_helpers(source)
    source = optimize_route_scoped_compaction_helper(source)
    source = source.rstrip() + "\n})();\n"
    required = (
        MARKER_PREFIX + upstream_commit,
        START_SPLASH_PROPERTY_CACHE_MARKER,
        "const splashImages = obj?.images;",
        "const showTimesDaily = obj?.showTimesDaily;",
        ORDER_COMMENT_INFO_CACHE_MARKER,
        FLOOR_DATA_LAZY_READ_MARKER,
        "const commentRemindInfo = data && data.commentRemindInfo;",
        "const infos = commentRemindInfo && commentRemindInfo.infos;",
        "commentRemindInfo.infos = [];",
        COMPACTION_HELPER_MARKER,
        "let compactJdInPlace;",
        "compactJdInPlace = function compactJdInPlace(items, mode, welcomeExtraEnabled)",
        "function compactJdServiceList(items)",
        "function processFloors(floors)",
        "// loon-change: Jingdong clear-array property single-read cache v1",
        "const current = target[key];",
        'clearArrayIfNeeded(obj, "webViewFloorList");',
        "const modeMap = obj.result && obj.result.modeMap;",
        "const shouldProcess =",
        'compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
        'compactJdInPlace(darkNavigation, "custom");',
        'compactJdInPlace(normalNavigation, "custom");',
        'compactJdInPlace(obj.floors, "delivery");',
        'compactJdInPlace(obj.floors, "order");',
        "compactJdServiceList(serviceList);",
        "$done(modified ? { body: JSON.stringify(obj) } : {});",
    )
    if any(token not in source for token in required):
        raise ValueError("Jingdong generated runtime is missing a required optimization marker")
    if any(token in source for token in ("compactInPlace(", ".filter(", ".map(", ".forEach(", "newFloors = []", "newItems = []", "newCards = []")):
        raise ValueError("Jingdong generated runtime retains allocating array transforms")
    if ".forEach(" in source or ".map(" in source:
        raise ValueError("Jingdong generated runtime retains callback array traversals")
    return source


def rewrite_plugin(plugin: str) -> str:
    lines = plugin.splitlines(keepends=True)
    section = ""
    script_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].lower()
        elif section == "script":
            script_lines.append(stripped)

    remote_full_count = sum(line.count(REMOTE) for line in script_lines)
    local_path_count = sum(line.count(LOCAL) for line in script_lines)
    full_local_count = script_lines.count(LOCAL_FULL_TRIGGER)
    core_count = script_lines.count(LOCAL_CORE_TRIGGER)
    optional_count = script_lines.count(LOCAL_OPTIONAL_WELCOME_TRIGGER)

    # The checked-in snapshot uses one combined local matcher; the build-time
    # JD consolidation emits a core matcher plus the switch-gated welcome route.
    # Both reviewed layouts are already optimized and must remain unchanged.
    if local_path_count == 1 and not (remote_full_count or core_count or optional_count):
        return plugin
    if core_count == 1 and optional_count == 1 and not (remote_full_count or full_local_count):
        return plugin

    if remote_full_count == 1 and not (full_local_count or core_count or optional_count):
        output = []
        section = ""
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped[1:-1].lower()
            if section == "script":
                line = line.replace(REMOTE, LOCAL)
            output.append(line)
        result = "".join(output)
        if REMOTE in result or result.count(LOCAL) != 1:
            raise ValueError("Jingdong local script route migration incomplete")
        return result

    if not (remote_full_count or local_path_count or core_count or optional_count):
        raise ValueError("Jingdong response trigger not found in [Script]")
    raise ValueError("Jingdong trigger inventory changed: expected one reviewed local layout")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source")
    parser.add_argument("--output")
    parser.add_argument("--upstream-commit", default="unknown")
    parser.add_argument("--plugin")
    args = parser.parse_args()
    if args.source or args.output:
        if not args.source or not args.output:
            parser.error("--source and --output must be supplied together")
        source = Path(args.source).read_text(encoding="utf-8-sig")
        result = optimize_source(source, args.upstream_commit)
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(result, encoding="utf-8")
        print("Generated optimized Jingdong runtime: %s (%d bytes)" % (target, len(result)))
    if args.plugin:
        path = Path(args.plugin)
        path.write_text(rewrite_plugin(path.read_text(encoding="utf-8-sig")), encoding="utf-8")
        print("Routed the Jingdong response trigger to the protected local runtime")
    if not (args.source or args.output or args.plugin):
        parser.error("provide --source/--output and/or --plugin")


if __name__ == "__main__":
    main()
