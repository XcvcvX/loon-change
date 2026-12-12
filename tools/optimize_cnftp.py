#!/usr/bin/env python3
"""Fail-closed local performance optimization for the shared CNFTP response script."""
from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path

REMOTE_URL = "https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/cnftp.js"
LOCAL_URL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/cnftp/cnftp.js"
EXPECTED_TRIGGER_COUNT = 10
SOURCE_MARKER = "// loon-change: Youku home.query in-place compaction v1"
LITERAL_MEMBERSHIP_MARKER = "// loon-change: CNFTP literal membership scalar comparisons v1"

FILTER_MARKER = "// loon-change: CNFTP response filter in-place compaction v1"
FILTER_ASSIGNMENT_RE = re.compile(
    r"([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*=\s*\1\.filter\s*\("
)


def compact_response_filters(source: str) -> str:
    """Replace response-array filter copies with stable in-place compaction."""
    if FILTER_MARKER in source:
        if source.count(FILTER_MARKER) != 1 or FILTER_ASSIGNMENT_RE.search(source):
            raise ValueError("CNFTP in-place filter marker/structure drift")
        return source
    matches = list(FILTER_ASSIGNMENT_RE.finditer(source))
    if not matches:
        return source
    if len(matches) != 11:
        raise ValueError(
            "CNFTP response filter inventory changed: expected 11, got %d"
            % len(matches)
        )
    for match in reversed(matches):
        target = match.group(1)
        source = source[:match.start()] + "compactInPlace(%s, " % target + source[match.end():]
    if FILTER_ASSIGNMENT_RE.search(source):
        raise ValueError("CNFTP allocating response filter remains after compaction")
    return FILTER_MARKER + "\n" + source



EMPTY_BODY_MARKER = "// loon-change: CNFTP terminal empty-body guard v1"


def ensure_terminal_empty_body_guard(source: str) -> str:
    """Prevent the response parser from running after an empty-body completion."""
    wrapped = (
        EMPTY_BODY_MARKER
        + "\nif (!$response.body) {\n  $done({});\n} else {"
    )
    if EMPTY_BODY_MARKER in source:
        if source.count(EMPTY_BODY_MARKER) != 1 or wrapped not in source:
            raise ValueError("CNFTP terminal empty-body guard marker/structure drift")
        return source
    guard = "if (!$response.body) $done({});"
    if source.count(guard) == 0:
        return source
    if source.count(guard) != 1:
        raise ValueError("CNFTP empty-body guard count changed; refusing terminal guard")
    final = "$done({body: JSON.stringify(obj)});"
    if source.count(final) != 1 or not source.rstrip().endswith(final):
        raise ValueError("CNFTP final response completion changed; refusing terminal guard")
    source = source.replace(guard, wrapped, 1)
    return source.rstrip() + "\n}\n"



HELPER = """function compactInPlace(items, keep) {
  let write = 0;
  const length = items.length;
  for (let read = 0; read < length; read++) {
    const item = items[read];
    if (keep(item)) {
      if (write !== read) items[write] = item;
      write++;
    }
  }
  items.length = write;
  return items;
}

"""

HOME_FEED_BRANCH = """  } else if (url.includes("columbus.home.feed/")) {
    // 优酷 首页信息流
    if (obj?.data?.["2019061000"]?.data) {
      const objData = obj.data["2019061000"].data;
      const rootNodes = objData?.nodes;
      const rootNodesLength = rootNodes?.length || 0;
      if (rootNodesLength > 0) {
        // loon-change: Youku home.feed callback-free route v1
        compactYoukuHomeFeed(rootNodes, rootNodesLength);
      }
    }
"""
HOME_QUERY_BRANCH = """  } else if (url.includes("columbus.home.query/")) {
    // 优酷 各菜单列表 剧集 电影 综艺 信息流
    if (obj?.data?.["2019061000"]?.data) {
      let objData = obj.data["2019061000"].data;
      if (objData?.data?.indexPositionResult?.length > 0) {
        // 首页 第零层级 二楼
        objData.data.indexPositionResult = [];
      }
      if (objData?.nodes?.length > 0) {
        // Stable in-place compaction avoids four generations of nested filtered-copy arrays.
        compactInPlace(objData.nodes, (node1) => {
          if (node1?.data?.nodeKey === "CHILD" ||
              node1?.data?.nodeKey === "COMIC2" ||
              node1?.data?.nodeKey === "20230929GREATWORKMFK") {
            return false;
          }
          if (node1?.data?.indexPositionResult?.length > 0) {
            // 剧集 电影 二楼
            node1.data.indexPositionResult = [];
          }
          if (node1?.data?.refreshImg) {
            // 电影 综艺 纪录片 下拉刷新的背景图片
            delete node1.data.refreshImg;
          }
          if (node1?.nodes?.length > 0) {
            compactInPlace(node1.nodes, (node2) => {
              if (node2?.data?.crmSale) {
                // 季卡会员横幅
                delete node2.data.crmSale;
              }
              if (node2?.typeName === "UC广告抽屉" || node2?.typeName === "橱窗广告") {
                // 横版独占广告
                return false;
              }
              if (node2?.id === 31476 && node2?.data?.keywords?.length > 0) {
                // 正在热播滚动热词
                delete node2.data.keywords;
              }
              if (node2?.id === 35505 || node2?.id === 37335) {
                // 优惠购会员横幅、首页二楼
                return false;
              }
              if (node2?.nodes?.length > 0) {
                compactInPlace(node2.nodes, (node3) => {
                  if (
                    node3?.typeName === "PHONE_FEED_CARD_B_AD" ||
                    node3?.typeName === "PHONE_FEED_CARD_S_AD" ||
                    node3?.typeName === "PHONE_H_UC_AD" ||
                    node3?.typeName === "PHONE_IMG_A" ||
                    node3?.typeName === "PHONE_YK_AD_BANNER"
                  ) {
                    return false;
                  }
                  // 首页轮播广告
                  if (node3?.id === 272768) return false;
                  if (node3?.nodes?.length > 0) {
                    compactInPlace(node3.nodes, (node4) => {
                      if (node4?.typeName === "PHONE_FEED_CARD_S_AD") return false;
                      if (node4?.data?.hasOwnProperty("ad")) return false;
                      return true;
                    });
                  }
                  return true;
                });
              }
              return true;
            });
          }
          return true;
        });
      }
    }
"""

YOUKU_HOME_FEED_HELPER_MARKER = "// loon-change: Youku home.feed callback-free nested compaction v1"
YOUKU_HOME_FEED_BRANCH_MARKER = "// loon-change: Youku home.feed callback-free route v1"

YOUKU_HOME_FEED_HELPER = """// loon-change: Youku home.feed callback-free nested compaction v1
function compactYoukuHomeFeed(rootNodes, knownLength) {
  const rootLength = knownLength === undefined ? rootNodes.length : knownLength;
  for (let read = 0; read < rootLength; read++) {
    const node = rootNodes[read];
    if (node?.typeName !== "PHONE_FEED_CARD_GROUP") continue;

    const groupNodes = node?.nodes;
    const groupNodesLength = groupNodes?.length || 0;
    if (groupNodesLength === 0) continue;

    let write = 0;
    for (let groupRead = 0; groupRead < groupNodesLength; groupRead++) {
      const child = groupNodes[groupRead];
      const childTypeName = child?.typeName;
      if (childTypeName === "PHONE_FEED_CARD_S_AD" || childTypeName === "PHONE_H_UC_AD") continue;
      if (write !== groupRead) groupNodes[write] = child;
      write++;
    }

    if (write !== groupNodesLength) {
      groupNodes.length = write;
      modified = true;
    }
  }
  return rootNodes;
}"""

YOUKU_HOME_QUERY_HELPER_MARKER = "// loon-change: Youku home.query callback-free nested compaction v1"
YOUKU_HOME_QUERY_BRANCH_MARKER = "// loon-change: Youku home.query callback-free route v1"

YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER = "// loon-change: Youku home.feed route-local helper initialization v1"
YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER = "// loon-change: Youku home.query route-local helper initialization v1"

def _extract_marked_helper_block(source: str, marker: str, function_name: str):
    """Extract one marked function while validating its indentation and closing boundary."""
    if source.count(marker) != 1:
        raise ValueError("%s marker count changed" % function_name)
    marker_start = source.index(marker)
    line_start = source.rfind("\n", 0, marker_start) + 1
    indent = source[line_start:marker_start]
    if indent not in ("", "    "):
        raise ValueError("%s helper indentation changed" % function_name)
    marker_line_end = source.find("\n", marker_start)
    if marker_line_end < 0 or source[line_start:marker_line_end] != indent + marker:
        raise ValueError("%s marker line changed" % function_name)
    signature = "function " + function_name + "("
    signature_start = source.find(signature, marker_line_end)
    if signature_start < 0:
        raise ValueError("%s helper declaration missing" % function_name)
    signature_line_start = source.rfind("\n", 0, signature_start) + 1
    if source[signature_line_start:signature_start] != indent:
        raise ValueError("%s helper declaration indentation changed" % function_name)
    closing = "\n" + indent + "}"
    closing_start = source.find(closing, signature_start)
    if closing_start < 0:
        raise ValueError("%s helper closing boundary drift" % function_name)
    end = closing_start + len(closing)
    if end < len(source) and source[end] not in "\r\n":
        raise ValueError("%s helper trailing boundary drift" % function_name)
    return line_start, end, source[line_start:end], indent



YOUKU_HOME_QUERY_HELPER = """// loon-change: Youku home.query callback-free nested compaction v1
function compactYoukuHomeQuery(items, mode, knownLength) {
  const length = knownLength === undefined ? items.length : knownLength;
  let write = 0;

  if (mode === "root") {
    for (let read = 0; read < length; read++) {
      const node1 = items[read];
      const node1Data = node1?.data;
      const nodeKey = node1Data?.nodeKey;
      if (nodeKey === "CHILD" || nodeKey === "COMIC2" || nodeKey === "20230929GREATWORKMFK") continue;

      const indexPositionResult = node1Data?.indexPositionResult;
      if (indexPositionResult?.length > 0) {
        // 剧集 电影 二楼
        setIfDifferent(node1Data, "indexPositionResult", []);
      }
      const refreshImg = node1Data?.refreshImg;
      if (refreshImg) {
        // 电影 综艺 纪录片 下拉刷新的背景图片
        deleteIfPresent(node1Data, "refreshImg");
      }

      const node1Nodes = node1?.nodes;
      const node1NodesLength = node1Nodes?.length || 0;
      if (node1NodesLength > 0) {
        compactYoukuHomeQuery(node1Nodes, "level2", node1NodesLength);
      }
      if (write !== read) items[write] = node1;
      write++;
    }
  } else if (mode === "level2") {
    for (let read = 0; read < length; read++) {
      const node2 = items[read];
      const node2Data = node2?.data;
      const crmSale = node2Data?.crmSale;
      if (crmSale) {
        // 季卡会员横幅
        deleteIfPresent(node2Data, "crmSale");
      }
      const node2TypeName = node2?.typeName;
      if (node2TypeName === "UC广告抽屉" || node2TypeName === "橱窗广告") continue;

      const node2Id = node2?.id;
      const keywords = node2Data?.keywords;
      if (node2Id === 31476 && keywords?.length > 0) {
        // 正在热播滚动热词
        deleteIfPresent(node2Data, "keywords");
      }
      if (node2Id === 35505 || node2Id === 37335) continue;

      const node2Nodes = node2?.nodes;
      const node2NodesLength = node2Nodes?.length || 0;
      if (node2NodesLength > 0) {
        compactYoukuHomeQuery(node2Nodes, "level3", node2NodesLength);
      }
      if (write !== read) items[write] = node2;
      write++;
    }
  } else if (mode === "level3") {
    for (let read = 0; read < length; read++) {
      const node3 = items[read];
      const node3TypeName = node3?.typeName;
      if (node3TypeName === "PHONE_FEED_CARD_B_AD" ||
          node3TypeName === "PHONE_FEED_CARD_S_AD" ||
          node3TypeName === "PHONE_H_UC_AD" ||
          node3TypeName === "PHONE_IMG_A" ||
          node3TypeName === "PHONE_YK_AD_BANNER") continue;
      const node3Id = node3?.id;
      // 首页轮播广告
      if (node3Id === 272768) continue;

      const node3Nodes = node3?.nodes;
      const node3NodesLength = node3Nodes?.length || 0;
      if (node3NodesLength > 0) {
        compactYoukuHomeQuery(node3Nodes, "level4", node3NodesLength);
      }
      if (write !== read) items[write] = node3;
      write++;
    }
  } else if (mode === "level4") {
    for (let read = 0; read < length; read++) {
      const node4 = items[read];
      const node4TypeName = node4?.typeName;
      const node4Data = node4?.data;
      if (node4TypeName === "PHONE_FEED_CARD_S_AD" || node4Data?.hasOwnProperty("ad")) continue;
      if (write !== read) items[write] = node4;
      write++;
    }
  } else {
    return items;
  }

  if (write !== length) {
    items.length = write;
    modified = true;
  }
  return items;
}"""

YOUKU_HOME_QUERY_BRANCH = """  } else if (url.includes("columbus.home.query/")) {
    // 优酷 各菜单列表 剧集 电影 综艺 信息流
    if (obj?.data?.["2019061000"]?.data) {
      const objData = obj.data["2019061000"].data;
      const homeData = objData?.data;
      const indexPositionResult = homeData?.indexPositionResult;
      if (indexPositionResult?.length > 0) {
        // 首页 第零层级 二楼
        setIfDifferent(homeData, "indexPositionResult", []);
      }
      const rootNodes = objData?.nodes;
      const rootNodesLength = rootNodes?.length || 0;
      if (rootNodesLength > 0) {
        // loon-change: Youku home.query callback-free route v1
        compactYoukuHomeQuery(rootNodes, "root", rootNodesLength);
      }
    }
"""

def ensure_youku_home_query_helper(source: str) -> str:
    """Insert the bounded, callback-free four-level Youku home.query walker once."""
    required = (
        "function compactYoukuHomeQuery(items, mode, knownLength) {",
        'if (mode === "root")',
        'if (mode === "level2")',
        'if (mode === "level3")',
        'if (mode === "level4")',
        'const length = knownLength === undefined ? items.length : knownLength;',
        'compactYoukuHomeQuery(node1Nodes, "level2", node1NodesLength);',
        'compactYoukuHomeQuery(node2Nodes, "level3", node2NodesLength);',
        'compactYoukuHomeQuery(node3Nodes, "level4", node3NodesLength);',
        'deleteIfPresent(node2Data, "crmSale");',
        'setIfDifferent(node1Data, "indexPositionResult", []);',
    )
    if YOUKU_HOME_QUERY_HELPER_MARKER in source:
        if source.count(YOUKU_HOME_QUERY_HELPER_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Youku home.query callback-free helper marker/structure drift")
        _, _, helper, _ = _extract_marked_helper_block(
            source, YOUKU_HOME_QUERY_HELPER_MARKER, "compactYoukuHomeQuery"
        )
        if "=>" in helper or "keep(" in helper or "compactInPlace(" in helper:
            raise ValueError("Youku home.query helper unexpectedly retains callback compaction")
        return source

    helper_signature = "function compactInPlace(items, keep) {"
    if source.count(helper_signature) != 1:
        raise ValueError("Youku home.query helper insertion anchor drift")
    helper_start = source.index(helper_signature)
    helper_end_marker = "  return items;\n}"
    helper_end = source.find(helper_end_marker, helper_start)
    if helper_end < 0:
        raise ValueError("Youku home.query compaction helper end anchor drift")
    helper_end += len(helper_end_marker)
    source = source[:helper_end] + "\n\n" + YOUKU_HOME_QUERY_HELPER + source[helper_end:]
    if source.count(YOUKU_HOME_QUERY_HELPER_MARKER) != 1 or any(token not in source for token in required):
        raise ValueError("Youku home.query helper insertion postcondition failed")
    return source


def ensure_youku_home_query_callback_free(source: str) -> str:
    """Replace the four-level callback walker and fail closed on upstream shape drift."""
    start = '  } else if (url.includes("columbus.home.query/")) {'
    end = '  } else if (url.includes("columbus.uc.query/")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Youku home.query route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        YOUKU_HOME_QUERY_BRANCH_MARKER,
        "const rootNodes = objData?.nodes;",
        "const rootNodesLength = rootNodes?.length || 0;",
        'compactYoukuHomeQuery(rootNodes, "root", rootNodesLength);',
    )
    if YOUKU_HOME_QUERY_BRANCH_MARKER in block:
        if block.count(YOUKU_HOME_QUERY_BRANCH_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Youku home.query callback-free route marker/structure drift")
        if "compactInPlace(" in block or "=>" in block or "return false;" in block:
            raise ValueError("Youku home.query route still contains per-item callbacks")
        return source
    legacy_required = (
        "compactInPlace(objData.nodes, (node1) =>",
        "compactInPlace(node1.nodes, (node2) =>",
        "compactInPlace(node2.nodes, (node3) =>",
        "compactInPlace(node3.nodes, (node4) =>",
        "node3?.id === 272768",
        'node2?.typeName === "UC广告抽屉"',
        "node2?.id === 35505 || node2?.id === 37335",
    )
    if block.count("compactInPlace(") != 4 or block.count("=>") != 4 or any(token not in block for token in legacy_required):
        raise ValueError("Youku home.query callback branch drift; refusing an unreviewed rewrite")
    return source[:left] + YOUKU_HOME_QUERY_BRANCH + source[right:]


def ensure_youku_home_feed_helper(source: str) -> str:
    """Insert a callback-free feed walker next to the home.query helper."""
    required = (
        "function compactYoukuHomeFeed(rootNodes, knownLength) {",
        "const rootLength = knownLength === undefined ? rootNodes.length : knownLength;",
        'node?.typeName !== "PHONE_FEED_CARD_GROUP"',
        "const groupNodesLength = groupNodes?.length || 0;",
        'childTypeName === "PHONE_FEED_CARD_S_AD" || childTypeName === "PHONE_H_UC_AD"',
        "if (write !== groupNodesLength) {",
        "groupNodes.length = write;",
        "modified = true;",
    )
    if YOUKU_HOME_FEED_HELPER_MARKER in source:
        if source.count(YOUKU_HOME_FEED_HELPER_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Youku home.feed callback-free helper marker/structure drift")
        _, _, helper, _ = _extract_marked_helper_block(
            source, YOUKU_HOME_FEED_HELPER_MARKER, "compactYoukuHomeFeed"
        )
        if "=>" in helper or "compactInPlace(" in helper or ".forEach(" in helper:
            raise ValueError("Youku home.feed helper unexpectedly retains per-item callbacks")
        return source

    anchor = YOUKU_HOME_QUERY_HELPER_MARKER
    if source.count(anchor) != 1:
        raise ValueError("Youku home.feed helper insertion anchor drift")
    source = source.replace(anchor, YOUKU_HOME_FEED_HELPER + "\n\n" + anchor, 1)
    if source.count(YOUKU_HOME_FEED_HELPER_MARKER) != 1 or any(token not in source for token in required):
        raise ValueError("Youku home.feed helper insertion postcondition failed")
    return source


def ensure_youku_home_feed_callback_free(source: str) -> str:
    """Remove the no-op root compaction and filter feed-group children without callbacks."""
    start = '  } else if (url.includes("columbus.home.feed/")) {'
    end = '  } else if (url.includes("columbus.home.query/")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Youku home.feed route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        YOUKU_HOME_FEED_BRANCH_MARKER,
        "const rootNodes = objData?.nodes;",
        "const rootNodesLength = rootNodes?.length || 0;",
        "compactYoukuHomeFeed(rootNodes, rootNodesLength);",
    )
    if YOUKU_HOME_FEED_BRANCH_MARKER in block:
        if block.count(YOUKU_HOME_FEED_BRANCH_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Youku home.feed callback-free route marker/structure drift")
        if "compactInPlace(" in block or "=>" in block:
            raise ValueError("Youku home.feed route still contains per-item callbacks")
        return source

    legacy_required = (
        "compactInPlace(objData.nodes, (node1) =>",
        'node1?.typeName === "PHONE_FEED_CARD_GROUP"',
        "compactInPlace(node1.nodes, (node2) =>",
        'node2?.typeName !== "PHONE_FEED_CARD_S_AD"',
        'node2?.typeName !== "PHONE_H_UC_AD"',
    )
    if block.count("compactInPlace(") != 2 or block.count("=>") != 2 or any(token not in block for token in legacy_required):
        raise ValueError("Youku home.feed callback branch drift; refusing an unreviewed rewrite")
    return source[:left] + HOME_FEED_BRANCH + source[right:]



LITERAL_MEMBERSHIP_RE = re.compile(
    r"(?P<neg>!?)(?P<values>\[(?:\s*(?:\"[^\"]*\"|'[^']*'|-?\d+)\s*,?)+\s*\])\?\.includes\((?P<expr>[^()\n]+)\)"
)


def optimize_literal_membership(source: str) -> str:
    """Replace per-item literal-array includes calls with scalar comparisons."""
    if LITERAL_MEMBERSHIP_MARKER in source:
        if source.count(LITERAL_MEMBERSHIP_MARKER) != 1 or LITERAL_MEMBERSHIP_RE.search(source):
            raise ValueError("CNFTP literal membership marker/structure drift")
        return source

    def replace(match: re.Match[str]) -> str:
        values = ast.literal_eval(match.group("values"))
        if not values:
            raise ValueError("CNFTP empty literal membership list")
        expression = match.group("expr").strip()
        comparisons = " || ".join(
            expression + " === " + (json.dumps(value, ensure_ascii=False) if isinstance(value, str) else repr(value))
            for value in values
        )
        return "!(" + comparisons + ")" if match.group("neg") else "(" + comparisons + ")"

    optimized, count = LITERAL_MEMBERSHIP_RE.subn(replace, source)
    if count == 0:
        return source
    if count < 12:
        raise ValueError("CNFTP literal membership inventory changed; expected at least 12, got %d" % count)
    if LITERAL_MEMBERSHIP_RE.search(optimized):
        raise ValueError("CNFTP per-item literal array membership remains")
    source_marker = re.search(r"(?m)^// loon-change: Youku home\.query in-place compaction v1[^\n]*\n", optimized)
    if not source_marker:
        raise ValueError("CNFTP source marker missing before literal membership optimization")
    return optimized[:source_marker.end()] + LITERAL_MEMBERSHIP_MARKER + "\n" + optimized[source_marker.end():]



def _ensure_youku_helper_route_local(
    source: str,
    helper_marker: str,
    route_local_marker: str,
    function_name: str,
    route_start: str,
    route_end: str,
    route_comment: str,
) -> str:
    """Move one global Youku walker into its sole consuming route, or validate it there."""
    if source.count(route_start) != 1 or source.count(route_end) != 1:
        raise ValueError("%s route boundary drift" % function_name)
    left = source.index(route_start)
    right = source.index(route_end, left + len(route_start))
    if right <= left:
        raise ValueError("%s route order changed" % function_name)

    helper_start, helper_end, helper, indent = _extract_marked_helper_block(
        source, helper_marker, function_name
    )
    local_count = source.count(route_local_marker)
    branch = source[left:right]

    if indent == "    ":
        local_position = source.find(route_local_marker)
        if local_count != 1 or not (left <= local_position < right):
            raise ValueError("%s route-local marker/branch mismatch" % function_name)
        if local_position > helper_start or route_local_marker not in branch:
            raise ValueError("%s route-local marker order changed" % function_name)
        call = function_name + "("
        helper_end_in_branch = helper_end - left
        if branch.find(call, helper_end_in_branch) < 0:
            raise ValueError("%s route-local helper is not followed by its route call" % function_name)
        return source

    if indent != "" or local_count != 0 or left <= helper_start < right:
        raise ValueError("%s helper is neither global nor correctly route-local" % function_name)

    # Remove the global helper before calculating the target branch offsets again.
    source = source[:helper_start] + source[helper_end:]
    if source.count(route_start) != 1 or source.count(route_end) != 1:
        raise ValueError("%s route boundary changed while moving helper" % function_name)
    left = source.index(route_start)
    right = source.index(route_end, left + len(route_start))
    branch = source[left:right]
    if branch.count(route_comment) != 1:
        raise ValueError("%s route insertion anchor drift" % function_name)
    anchor_end = branch.index(route_comment) + len(route_comment)

    indented_helper = "\n".join(
        "    " + line if line else ""
        for line in helper.splitlines()
    )
    insertion = (
        "    " + route_local_marker + "\n"
        + indented_helper + "\n\n"
    )
    insert_at = left + anchor_end
    source = source[:insert_at] + insertion + source[insert_at:]

    # Fail closed if the relocated declaration or invocation is no longer inside the route.
    new_left = source.index(route_start)
    new_right = source.index(route_end, new_left + len(route_start))
    new_branch = source[new_left:new_right]
    new_helper_start, new_helper_end, _, new_indent = _extract_marked_helper_block(
        source, helper_marker, function_name
    )
    if new_indent != "    " or not (new_left <= new_helper_start < new_right):
        raise ValueError("%s helper relocation postcondition failed" % function_name)
    if new_branch.count(route_local_marker) != 1 or new_branch.find(function_name + "(", new_helper_end - new_left) < 0:
        raise ValueError("%s route-local invocation postcondition failed" % function_name)
    return source


def ensure_youku_route_local_helpers(source: str) -> str:
    """Defer the two Youku-only walkers until their consuming route branch is entered."""
    source = _ensure_youku_helper_route_local(
        source,
        YOUKU_HOME_FEED_HELPER_MARKER,
        YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER,
        "compactYoukuHomeFeed",
        '  } else if (url.includes("columbus.home.feed/")) {',
        '  } else if (url.includes("columbus.home.query/")) {',
        "    // 优酷 首页信息流\n",
    )
    source = _ensure_youku_helper_route_local(
        source,
        YOUKU_HOME_QUERY_HELPER_MARKER,
        YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER,
        "compactYoukuHomeQuery",
        '  } else if (url.includes("columbus.home.query/")) {',
        '  } else if (url.includes("columbus.uc.query/")) {',
        "    // 优酷 各菜单列表 剧集 电影 综艺 信息流\n",
    )
    return source


def finalize_youku_home_query_optimization(source: str) -> str:
    source = ensure_youku_home_query_helper(source)
    source = ensure_youku_home_query_callback_free(source)
    source = ensure_youku_home_feed_helper(source)
    source = ensure_youku_home_feed_callback_free(source)
    source = ensure_youku_route_local_helpers(source)
    return optimize_literal_membership(source)


MANGO_VRSLIST_OLD = """      let newItems = [];
      for (let item of obj.data) {
        if (item?.vclassId > 100033 && item?.vclassId !== 100160) {
          // 100033热门 100043短剧 100160会员频道精选 100308短视频
          continue;
        } else {
          newItems.push(item);
        }
      }
      obj.data = newItems;"""
MANGO_VRSLIST_NEW = """      // loon-change: Mango vrsList stable in-place compaction v1
      compactInPlace(obj.data, (item) =>
        !(item?.vclassId > 100033 && item?.vclassId !== 100160)
      );"""
MANGO_ODIN_OLD = """      let newItems = [];
      for (let item of obj.data) {
        if (item?.moduleType === "childslideicon") {
          // 横版按钮
          continue;
        } else {
          newItems.push(item);
        }
      }
      obj.data = newItems;"""
MANGO_ODIN_NEW = """      // loon-change: Mango odin channel stable in-place compaction v1
      compactInPlace(obj.data, (item) => item?.moduleType !== "childslideicon");"""
IQIYI_WATERFALL_OLD = """      let newCards = [];
      for (let card of obj.cards) {
        if (card.hasOwnProperty("block_class")) {
          // 有block_class字段的为广告
          continue;
        } else {
          if (card?.blocks?.length > 0) {
            let newItems = [];
            for (let item of card.blocks) {
              if (item.hasOwnProperty("block_class")) {
                // 有block_class字段的为广告
                continue;
              } else {
                newItems.push(item);
              }
            }
            card.blocks = newItems;
            newCards.push(card);
          } else {
            newCards.push(card);
          }
        }
      }
      obj.cards = newCards;"""
IQIYI_WATERFALL_NEW = """      // loon-change: iQIYI waterfall nested stable in-place compaction v1
      compactInPlace(obj.cards, (card) => {
        if (card.hasOwnProperty("block_class")) return false;
        if (card?.blocks?.length > 0) {
          compactInPlace(card.blocks, (item) => !item.hasOwnProperty("block_class"));
        }
        return true;
      });"""


IQIYI_HOME_CARDS_UPSTREAM_OLD = """    if (obj?.cards?.length > 0) {
      let newCards = [];
      for (let card of obj.cards) {
        // ad_mobile_flow信息流广告 ad_trueview信息流广告 focus顶部横版广告 qy_home_vip_opr_banner会员营销banner
        if (["ad_mobile_flow", "ad_trueview", "focus", "qy_home_vip_opr_banner"]?.includes(card?.alias_name)) {
          continue;
        } else {
          if (card?.top_banner?.l_blocks?.length > 0) {
            // 模块右边文字按钮
            for (let item of card.top_banner.l_blocks) {
              if (item?.buttons?.length > 0) {
                // 移除按钮 娱乐资源
                delete item.buttons;
              }
            }
            newCards.push(card);
          } else {
            newCards.push(card);
          }
        }
      }
      obj.cards = newCards;
    }"""
IQIYI_HOME_CARDS_CALLBACK_FREE_BLOCK = """    // loon-change: iQIYI home cards route-local helper initialization v1
    // loon-change: iQIYI home cards callback-free compaction v1
    function compactIqiyiHomeCards(cards, knownLength) {
      const length = knownLength === undefined ? cards.length : knownLength;
      let write = 0;
      for (let read = 0; read < length; read++) {
        const card = cards[read];
        const aliasName = card?.alias_name;
        if (aliasName === "ad_mobile_flow" || aliasName === "ad_trueview" ||
            aliasName === "focus" || aliasName === "qy_home_vip_opr_banner") continue;

        const topBanner = card?.top_banner;
        const blocks = topBanner?.l_blocks;
        const blocksLength = blocks?.length || 0;
        for (let blockIndex = 0; blockIndex < blocksLength; blockIndex++) {
          const block = blocks[blockIndex];
          const buttons = block?.buttons;
          if (buttons?.length > 0) {
            // 移除按钮 娱乐资源
            deleteIfPresent(block, "buttons");
          }
        }

        if (write !== read) cards[write] = card;
        write++;
      }
      if (write !== length) {
        cards.length = write;
        modified = true;
      }
      return cards;
    }

    const cards = obj?.cards;
    const cardsLength = cards?.length || 0;
    if (cardsLength > 0) {
      compactIqiyiHomeCards(cards, cardsLength);
    }"""


def ensure_iqiyi_mango_compaction(source: str) -> str:
    """Reapply audited response-array compactions after upstream refresh."""
    replacements = (
        ("          let newNodes = [];\n          for (let item of objNodes.nodes) {\n            if (item?.id === 32133) {\n              // 横幅视频广告\n              continue;\n            } else if (item?.id === 32775) {\n              // 个人中心二楼\n              continue;\n            } else if (item?.id === 22570) {\n              // 横版轮播图\n              continue;\n            } else if (item?.id === 28912) {\n              // 我的下载 收藏 购买 场景\n              if (item?.nodes?.length > 0) {\n                let newII = [];\n                for (let ii of item.nodes) {\n                  if (ii?.id === 110429) {\n                    // 免费兑换VIP\n                    continue;\n                  }\n                  newII.push(ii);\n                }\n                item.nodes = newII;\n                newNodes.push(item);\n              } else {\n                newNodes.push(item);\n              }\n            } else if (item?.id === 35942) {\n              // 我的专属推荐\n              continue;\n            } else if (item?.id === 36014) {\n              // 业务区 星光币 优酷购 数字藏品\n              continue;\n            } else if (item?.id === 36015) {\n              // 功能区 卡卷包 商城 设置\n              if (item?.nodes?.length > 0) {\n                let node0 = item.nodes[0];\n                if (node0?.nodes?.length > 0) {\n                  let newII = [];\n                  for (let ii of node0.nodes) {\n                    // 683364卡卷包 683359个性商城 683501TV助手 683367设置\n                    // 683368我的客服 683502意见反馈 683366有奖调研 683372更多\n                    if ([683367, 683368, 683372, 683502]?.includes(ii?.id)) {\n                      newII.push(ii);\n                    }\n                  }\n                  node0.nodes = newII;\n                  newNodes.push(item);\n                } else {\n                  newNodes.push(item);\n                }\n              } else {\n                newNodes.push(item);\n              }\n            } else if (item?.id === 38466) {\n              // 横幅广告\n              continue;\n            } else {\n              newNodes.push(item);\n            }\n          }\n          objNodes.nodes = newNodes;", "          // loon-change: Youku personal center nested stable in-place compaction v1\n          compactInPlace(objNodes.nodes, (item) => {\n            if ([32133, 32775, 22570, 35942, 36014, 38466]?.includes(item?.id)) return false;\n            if (item?.id === 28912 && item?.nodes?.length > 0) {\n              compactInPlace(item.nodes, (ii) => ii?.id !== 110429);\n            } else if (item?.id === 36015 && item?.nodes?.length > 0) {\n              const node0 = item.nodes[0];\n              if (node0?.nodes?.length > 0) {\n                compactInPlace(node0.nodes, (ii) =>\n                  [683367, 683368, 683372, 683502]?.includes(ii?.id)\n                );\n              }\n            }\n            return true;\n          });", "Youku personal", '// 优酷 我的页面组件'),
        ("          let newNodes = [];\n          for (let item of objNodes.nodes) {\n            if (item?.id === 23242) {\n              // 评论区顶部\n              if (item?.nodes?.length > 0) {\n                let newItems = [];\n                for (let i of item.nodes) {\n                  if (i?.typeName === \"COMPONENT_YCP_NOTICE\") {\n                    // 评论区守则 轮播通告\n                    continue;\n                  } else if (i?.id === 113941) {\n                    // 明星空降评论区\n                    continue;\n                  } else {\n                    newItems.push(i);\n                  }\n                }\n                item.nodes = newItems;\n                newNodes.push(item);\n              } else {\n                newNodes.push(item);\n              }\n            } else if (item?.id === 23243) {\n              // 评论区留言\n              if (item?.nodes?.length > 0) {\n                let newItems = [];\n                for (let i of item.nodes) {\n                  if (i?.id === -1000) {\n                    // 评论区广告\n                    continue;\n                  } else {\n                    newItems.push(i);\n                  }\n                }\n                item.nodes = newItems;\n                newNodes.push(item);\n              } else {\n                newNodes.push(item);\n              }\n            } else {\n              newNodes.push(item);\n            }\n          }\n          objNodes.nodes = newNodes;", "          // loon-change: Youku comment nested stable in-place compaction v1\n          compactInPlace(objNodes.nodes, (item) => {\n            if ((item?.id === 23242 || item?.id === 23243) && item?.nodes?.length > 0) {\n              if (item.id === 23242) {\n                compactInPlace(item.nodes, (entry) =>\n                  entry?.typeName !== \"COMPONENT_YCP_NOTICE\" && entry?.id !== 113941\n                );\n              } else {\n                compactInPlace(item.nodes, (entry) => entry?.id !== -1000);\n              }\n            }\n            return true;\n          });", "Youku comments", '// 优酷 播放页评论区'),
        ("      let newList = [];\n      for (let item of obj.data.list) {\n        // 1顶部模块 扫一扫 消息 搜索 设置\n        // 2用户信息模块 芒果卡 个人信息\n        // 3推荐位模块 购买会员 会员周边\n        // 4用户内容模块 播放记录 追更\n        // 5大芒计划 创作中心 热门作品 征稿活动\n        // 5我的小芒 电商 订单\n        // 6banner图模块 广告轮播图\n        // 7我的服务 客服 皮肤 意见反馈\n        // 8运营商专区 芒果卡 免流\n        // 8兴趣中心 抓娃娃\n        // 8推荐功能 钱包 福袋 芒果公益\n        if ([3, 5, 6, 8]?.includes(item?.moduleType)) {\n          // 推广模块\n          continue;\n        } else if (item?.moduleType === 2 && item?.title === \"用户信息模块\") {\n          // 用户信息\n          if (item?.data?.length > 0) {\n            let newItems = [];\n            for (let i of item.data) {\n              if ([\"领取芒果卡权益\", \"签到赢积分\"]?.includes(i?.title)) {\n                continue;\n              } else {\n                newItems.push(i);\n              }\n            }\n            item.data = newItems;\n            newList.push(item);\n          } else {\n            newList.push(item);\n          }\n        } else if (item?.moduleType === 7 && item?.title === \"我的服务\") {\n          // 我的服务\n          if (item?.data?.length > 0) {\n            let newItems = [];\n            for (let i of item.data) {\n              if ([\"功能实验室\", \"芒果壁纸\", \"我的音乐\"]?.includes(i?.title)) {\n                continue;\n              } else {\n                newItems.push(i);\n              }\n            }\n            item.data = newItems;\n            newList.push(item);\n          } else {\n            newList.push(item);\n          }\n        } else {\n          newList.push(item);\n        }\n      }\n      obj.data.list = newList;", "      // loon-change: Mango personal center nested stable in-place compaction v1\n      compactInPlace(obj.data.list, (item) => {\n        if ([3, 5, 6, 8]?.includes(item?.moduleType)) return false;\n        if (item?.moduleType === 2 && item?.title === \"用户信息模块\" && item?.data?.length > 0) {\n          compactInPlace(item.data, (entry) =>\n            ![\"领取芒果卡权益\", \"签到赢积分\"]?.includes(entry?.title)\n          );\n        } else if (item?.moduleType === 7 && item?.title === \"我的服务\" && item?.data?.length > 0) {\n          compactInPlace(item.data, (entry) =>\n            ![\"功能实验室\", \"芒果壁纸\", \"我的音乐\"]?.includes(entry?.title)\n          );\n        }\n        return true;\n      });", "Mango personal", '// 芒果 我的页面组件'),
        ("      let newMenus = [];\n      for (let item of obj.data) {\n        if ([\"wd_liebiao_2\", \"wd_liebiao_3\", \"wd_liebiao_4\"]?.includes(item?.statistic?.block)) {\n          // 精简列表\n          continue;\n        } else {\n          if (item?.menuList?.length > 0) {\n            let newLists = [];\n            for (let i of item.menuList) {\n              if (i?.menuType === 121) {\n                // 121有奖限时问卷\n                continue;\n              } else {\n                newLists.push(i);\n              }\n            }\n            item.menuList = newLists;\n            newMenus.push(item);\n          } else {\n            newMenus.push(item);\n          }\n        }\n      }\n      obj.data = newMenus;", "      // loon-change: iQIYI personal menus nested stable in-place compaction v1\n      compactInPlace(obj.data, (item) => {\n        if ([\"wd_liebiao_2\", \"wd_liebiao_3\", \"wd_liebiao_4\"]?.includes(item?.statistic?.block)) return false;\n        if (item?.menuList?.length > 0) {\n          compactInPlace(item.menuList, (entry) => entry?.menuType !== 121);\n        }\n        return true;\n      });", "iQIYI personal menus", 'url.includes("/getMyMenus?")'),
        ("      let newMods = [];\n      for (let item of obj.data.template.modules) {\n        if ([202, 203, 301, 601, 701, 702]?.includes(item?.dataType)) {\n          continue;\n        } else {\n          if (item?.clipInfo?.rcInfo) {\n            // 播放界面推荐语\n            delete item.clipInfo.rcInfo;\n          }\n          newMods.push(item);\n        }\n      }\n      obj.data.template.modules = newMods;", "      // loon-change: Mango player modules stable in-place compaction v1\n      compactInPlace(obj.data.template.modules, (item) => {\n        if ([202, 203, 301, 601, 701, 702]?.includes(item?.dataType)) return false;\n        if (item?.clipInfo?.rcInfo) {\n          // 播放界面推荐语\n          delete item.clipInfo.rcInfo;\n        }\n        return true;\n      });", "Mango player modules", 'url.includes("/v1/vod/info?")'),
        (MANGO_VRSLIST_OLD, MANGO_VRSLIST_NEW, "Mango vrsList", 'url.includes("/dynamic/v1/channel/vrsList/")'),
        (MANGO_ODIN_OLD, MANGO_ODIN_NEW, "Mango odin", 'url.includes("/odin/c1/channel/index?")'),
        (IQIYI_WATERFALL_OLD, IQIYI_WATERFALL_NEW, "iQIYI waterfall", 'url.includes("/waterfall/")'),
        ("      let newCards = [];\n      for (let card of obj.cards) {\n        if (card?.blocks?.length > 0) {\n          let newItems = [];\n          for (let item of card.blocks) {\n            // block_321顶部轮播广告 block_415横版独占广告标题 block_416 横版独占视频广告\n            if ([\"block_321\", \"block_415\", \"block_416\"]?.includes(item?.block_name)) {\n              continue;\n            } else if (item?.buttons?.[0]?.id === \"ad\") {\n              continue;\n            } else {\n              newItems.push(item);\n            }\n          }\n          card.blocks = newItems;\n          newCards.push(card);\n        } else {\n          newCards.push(card);\n        }\n      }\n      obj.cards = newCards;", "      // loon-change: iQIYI category nested stable in-place compaction v1\n      compactInPlace(obj.cards, (card) => {\n        if (card?.blocks?.length > 0) compactInPlace(card.blocks, (item) =>\n          ![\"block_321\", \"block_415\", \"block_416\"]?.includes(item?.block_name) &&\n          item?.buttons?.[0]?.id !== \"ad\"\n        );\n        return true;\n      });", "iQIYI category", 'url.includes("/views_category/")'),
        ("      let newCards = [];\n      for (let card of obj.cards) {\n        if (\n          [\n            \"ad_mobile_flow\", // 信息流广告\n            \"hot_query_bottom\", // 底部图标\n            \"hot_query_search_top_ad\", //顶部广告\n            \"search_com_related_query\", // 相关搜索\n            \"search_intent_detail_onesearch\", // 为你推荐信息流\n            \"search_mid_text_ad\", // 底部广告\n            \"search_onebox_v2\", // 搜索界面 赢年卡\n            \"search_small_card_ad\", // 搜索短视频小图广告\n            \"search_topbanner_text\", // 为你推荐标题\n            \"search_vip_banner\" // vip营销\n          ]?.includes(card?.strategy_com_id)\n        ) {\n          continue;\n        } else {\n          // 相关内容推荐 相关短视频\n          if (card?.blocks?.length > 0) {\n            let newBlocks = [];\n            for (let i of card.blocks) {\n              if (i.hasOwnProperty(\"block_name\")) {\n                newBlocks.push(i);\n              } else if (i.hasOwnProperty(\"block_type\")) {\n                if (![861, 959]?.includes(i?.block_type)) {\n                  // 861搜索页精确搜索时 第一个自动播放的内容\n                  // 959广告\n                  newBlocks.push(i);\n                }\n              }\n            }\n            card.blocks = newBlocks;\n            newCards.push(card);\n          } else {\n            newCards.push(card);\n          }\n        }\n      }\n      obj.cards = newCards;", "      // loon-change: iQIYI search nested stable in-place compaction v1\n      compactInPlace(obj.cards, (card) => {\n        if ([\"ad_mobile_flow\",\"hot_query_bottom\",\"hot_query_search_top_ad\",\"search_com_related_query\",\"search_intent_detail_onesearch\",\"search_mid_text_ad\",\"search_onebox_v2\",\"search_small_card_ad\",\"search_topbanner_text\",\"search_vip_banner\"]?.includes(card?.strategy_com_id)) return false;\n        if (card?.blocks?.length > 0) compactInPlace(card.blocks, (item) =>\n          item.hasOwnProperty(\"block_name\") ||\n          (item.hasOwnProperty(\"block_type\") && ![861,959]?.includes(item?.block_type))\n        );\n        return true;\n      });", "iQIYI search", 'url.includes("/views_search/")'),
        ("      let newItems = [];\n      for (let item of obj.data) {\n        // 908热剧轮播\n        if (item?.moduleEntityId === \"91\") {\n          // 首页正在追模块\n          if (item?.DSLList?.length > 0) {\n            let newLists = [];\n            for (let i of item.DSLList) {\n              if (i?.data?.items?.length > 0) {\n                let newII = [];\n                for (let ii of i.data.items) {\n                  if (ii?.id === 0) {\n                    // 正在追模块 艺人周边 小芒\n                    continue;\n                  } else if ([\"热门\", \"推荐\"]?.includes(ii?.cornerTitle)) {\n                    continue;\n                  } else {\n                    newII.push(ii);\n                  }\n                }\n                i.data.items = newII;\n                newLists.push(i);\n              } else {\n                newLists.push(i);\n              }\n            }\n            item.DSLList = newLists;\n            newItems.push(item);\n          } else {\n            newItems.push(item);\n          }\n        } else if ([\"842\", \"2237\", \"5418\"]?.includes(item?.moduleEntityId)) {\n          // 842会员首月特惠 2237横版购物tab 5418横版推广图片\n          continue;\n        } else {\n          newItems.push(item);\n        }\n      }\n      obj.data = newItems;", "      // loon-change: Mango dynamic channel nested stable in-place compaction v1\n      compactInPlace(obj.data, (item) => {\n        if ([\"842\",\"2237\",\"5418\"]?.includes(item?.moduleEntityId)) return false;\n        if (item?.moduleEntityId === \"91\" && item?.DSLList?.length > 0) {\n          compactInPlace(item.DSLList, (list) => {\n            if (list?.data?.items?.length > 0) compactInPlace(list.data.items, (entry) =>\n              entry?.id !== 0 && ![\"热门\",\"推荐\"]?.includes(entry?.cornerTitle)\n            );\n            return true;\n          });\n        }\n        return true;\n      });", "Mango dynamic", 'url.includes("/dynamic/v1/channel/index/")'),
    )
    for old, new, label, route_anchor in replacements:
        marker = new.splitlines()[0]
        if label == "iQIYI home cards" and IQIYI_HOME_CALLBACK_FREE_MARKER in source:
            if source.count(IQIYI_HOME_CALLBACK_FREE_MARKER) != 1:
                raise ValueError("iQIYI home cards callback-free marker/structure drift")
            if old in source:
                raise ValueError("iQIYI home cards callback-free marker conflicts with legacy code")
            continue
        if marker in source:
            if source.count(marker) != 1 or old in source:
                raise ValueError(label + " compaction marker/structure drift")
            continue
        if source.count(old) != 1:
            if route_anchor not in source:
                continue
            raise ValueError(label + " upstream structure changed; refusing an unreviewed optimization")
        source = source.replace(old, new, 1)
    return source





IQIYI_HOME_CALLBACK_FREE_MARKER = "// loon-change: iQIYI home cards callback-free compaction v1"
IQIYI_HOME_ROUTE_LOCAL_MARKER = "// loon-change: iQIYI home cards route-local helper initialization v1"


def ensure_iqiyi_home_callback_free(source: str) -> str:
    """Migrate the complete iQIYI home card block, including its outer length guard."""
    route_start = '  } else if (url.includes("/views_home/")) {'
    route_end = '  } else if (url.includes("/views_plt/")) {'
    if route_start not in source and route_end not in source:
        return source
    if source.count(route_start) != 1 or source.count(route_end) != 1:
        raise ValueError("CNFTP iQIYI home route boundary drift")
    left = source.index(route_start)
    right = source.index(route_end, left + len(route_start))
    branch = source[left:right]

    if IQIYI_HOME_CALLBACK_FREE_MARKER in branch:
        required = (
            IQIYI_HOME_ROUTE_LOCAL_MARKER,
            "function compactIqiyiHomeCards(cards, knownLength) {",
            "const cardsLength = cards?.length || 0;",
            "const blocks = topBanner?.l_blocks;",
            "const blocksLength = blocks?.length || 0;",
            "const buttons = block?.buttons;",
            "compactIqiyiHomeCards(cards, cardsLength);",
            "if (write !== length) {",
            "cards.length = write;",
            "modified = true;",
        )
        missing = [token for token in required if token not in branch]
        marker_count = branch.count(IQIYI_HOME_CALLBACK_FREE_MARKER)
        if marker_count != 1 or missing:
            raise ValueError(
                "CNFTP iQIYI home callback-free marker/structure drift "
                "(marker_count=%s, missing=%r)" % (marker_count, missing)
            )
        _, _, helper, indent = _extract_marked_helper_block(
            source, IQIYI_HOME_CALLBACK_FREE_MARKER, "compactIqiyiHomeCards"
        )
        if (indent != "    " or helper.count("modified = true;") != 1
                or "=>" in helper or "compactInPlace(" in branch
                or ".forEach(" in helper or "for (let item of" in helper):
            raise ValueError("CNFTP iQIYI home callback-free helper drift")
        if branch.find(IQIYI_HOME_ROUTE_LOCAL_MARKER) > branch.find(IQIYI_HOME_CALLBACK_FREE_MARKER):
            raise ValueError("CNFTP iQIYI home route-local marker order drift")
        if branch.find("compactIqiyiHomeCards(cards, cardsLength);") < branch.find("function compactIqiyiHomeCards("):
            raise ValueError("CNFTP iQIYI home helper invocation order drift")
        return source

    upstream_count = source.count(IQIYI_HOME_CARDS_UPSTREAM_OLD)
    if upstream_count:
        if upstream_count != 1:
            raise ValueError("CNFTP iQIYI upstream home block count drift")
        source = source.replace(IQIYI_HOME_CARDS_UPSTREAM_OLD, IQIYI_HOME_CARDS_CALLBACK_FREE_BLOCK, 1)
        if source.count(IQIYI_HOME_CALLBACK_FREE_MARKER) != 1:
            raise ValueError("CNFTP iQIYI upstream home full-block migration postcondition failed")
        return ensure_iqiyi_home_callback_free(source)

    # Support the prior callback-based in-place snapshot while preserving its route semantics.
    legacy_marker = "// loon-change: iQIYI home cards allocation-free traversal v1"
    if branch.count(legacy_marker) != 1:
        raise ValueError("CNFTP iQIYI home upstream structure changed; refusing an unreviewed optimization")
    marker_at = source.index(legacy_marker, left, right)
    marker_line_start = source.rfind("\n", left, marker_at) + 1
    outer_guard = "    if (obj?.cards?.length > 0) {"
    block_start = source.rfind(outer_guard, left, marker_line_start)
    if block_start < left:
        raise ValueError("CNFTP iQIYI home cards guard drift")
    block_end_token = "\n      });\n    }"
    block_end = source.find(block_end_token, marker_at, right)
    if block_end < 0:
        raise ValueError("CNFTP iQIYI home callback body boundary drift")
    block_end += len(block_end_token)
    legacy_block = source[block_start:block_end]
    required_legacy = (
        "compactInPlace(obj.cards, (card) => {",
        "ad_mobile_flow", "ad_trueview", "focus", "qy_home_vip_opr_banner",
        "for (let item of card.top_banner.l_blocks)",
        "item?.buttons?.length > 0",
    )
    if (any(token not in legacy_block for token in required_legacy)
            or not ('delete item.buttons;' in legacy_block
                    or 'deleteIfPresent(item, "buttons");' in legacy_block)):
        raise ValueError("CNFTP iQIYI home callback structure drift; refusing unreviewed rewrite")
    source = source[:block_start] + IQIYI_HOME_CARDS_CALLBACK_FREE_BLOCK + source[block_end:]
    return ensure_iqiyi_home_callback_free(source)


SUPPORTED_ROUTE_MARKER = "// loon-change: CNFTP pre-parse supported-route guard v1"
SUPPORTED_ROUTE_GUARD = """// loon-change: CNFTP pre-parse supported-route guard v1
const shouldProcess =
  (url.includes("iqiyi.com/") && (
    url.includes("/bottom_theme?") ||
    url.includes("/common_switch?") ||
    url.includes("/control/") ||
    url.includes("/getMyMenus?") ||
    url.includes("/home_top_menu?") ||
    url.includes("/mixer?") ||
    url.includes("/search.video.iqiyi.com/") ||
    url.includes("/views_category/") ||
    url.includes("/views_comment/") ||
    url.includes("/views_home/") ||
    url.includes("/views_plt/") ||
    url.includes("/views_search/") ||
    url.includes("/waterfall/")
  )) ||
  (url.includes("mgtv.com/") && (
    url.includes("/dynamic/v1/channel/index/") ||
    url.includes("/dynamic/v1/channel/vrsList/") ||
    url.includes("/mobile/config?") ||
    url.includes("/mobile/recommend/v2?") ||
    url.includes("/odin/c1/channel/index?") ||
    url.includes("/v1/vod/info?") ||
    url.includes("/v3/module/list?") ||
    url.includes("/v10/video/info?")
  )) ||
  (url.includes("youku.com/") && (
    url.includes("/collect-api/get_push_interval_config_wx?") ||
    url.includes("columbus.gateway.new.execute") ||
    url.includes("columbus.home.feed/") ||
    url.includes("columbus.home.query/") ||
    url.includes("columbus.uc.query/") ||
    url.includes("columbus.ycp.query/") ||
    url.includes("haidai.lantern.appconfig.get/") ||
    url.includes("huluwa.dispatcher.youthmode.config2/") ||
    url.includes("play.ups.appinfo.get/") ||
    url.includes("soku.yksearch/")
  ));

if (!shouldProcess) {
  $done({});
} else {"""
 
def ensure_supported_route_guard(source: str) -> str:
    """Skip JSON parsing for host responses outside the CNFTP script's handled routes."""
    if SUPPORTED_ROUTE_MARKER in source:
        if source.count(SUPPORTED_ROUTE_MARKER) != 1 or source.count(SUPPORTED_ROUTE_GUARD) != 1:
            raise ValueError("CNFTP supported-route guard marker/structure drift")
        if source.count("let obj = JSON.parse($response.body);") != 1:
            raise ValueError("CNFTP supported-route parse anchor drift")
        terminal_forms = (
            "$done({body: JSON.stringify(obj)});\n}\n}",
            "$done(modified ? {body: JSON.stringify(obj)} : {});\n}\n}",
        )
        if not any(source.rstrip().endswith(terminal) for terminal in terminal_forms):
            raise ValueError("CNFTP supported-route terminal structure drift")
        return source
    parse_line = "let obj = JSON.parse($response.body);"
    if "const shouldProcess =" in source or "if (!shouldProcess)" in source:
        raise ValueError("CNFTP supported-route guard marker/structure drift")
    parse_count = source.count(parse_line)
    if parse_count == 0:
        return source
    if parse_count != 1:
        raise ValueError("CNFTP response parse anchor changed; refusing pre-parse guard")
    if source.count('const isIQY = url.includes("iqiyi.com/");') != 1:
        raise ValueError("CNFTP domain dispatch anchor changed; refusing pre-parse guard")
    if not source.rstrip().endswith("$done({body: JSON.stringify(obj)});\n}"):
        raise ValueError("CNFTP terminal response structure changed; refusing pre-parse guard")
    source = source.replace(parse_line, SUPPORTED_ROUTE_GUARD + "\n" + parse_line, 1)
    source = source.rstrip() + "\n}\n"
    return source



LAZY_SERIALIZATION_MARKER = "// loon-change: CNFTP lazy response serialization v1"


def ensure_lazy_serialization(source: str) -> str:
    """Serialize only when a reviewed CNFTP mutation actually changes the response."""
    final = "$done({body: JSON.stringify(obj)});"
    lazy_final = "$done(modified ? {body: JSON.stringify(obj)} : {});"
    if LAZY_SERIALIZATION_MARKER in source:
        if (source.count(LAZY_SERIALIZATION_MARKER) != 1
                or source.count("let modified = false;") != 1
                or source.count(lazy_final) != 1
                or "function sameValue(" not in source
                or "function setIfDifferent(" not in source
                or "function deleteIfPresent(" not in source):
            raise ValueError("CNFTP lazy serialization marker/structure drift")
        parse_line = "let obj = JSON.parse($response.body);"
        start, finish = source.index(parse_line), source.index(lazy_final)
        body = source[start:finish]
        # Audited Youku walkers and the iQIYI home walker live inside their consuming routes.
        # Exclude those exact marked helper bodies from the generic mutation scan; each must
        # still contain its explicit changed-result flag.
        for helper_marker, route_marker, function_name in (
                (YOUKU_HOME_FEED_HELPER_MARKER, YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER, "compactYoukuHomeFeed"),
                (YOUKU_HOME_QUERY_HELPER_MARKER, YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER, "compactYoukuHomeQuery"),
                (IQIYI_HOME_CALLBACK_FREE_MARKER, IQIYI_HOME_ROUTE_LOCAL_MARKER, "compactIqiyiHomeCards")):
            if helper_marker in body:
                _, _, helper, indent = _extract_marked_helper_block(source, helper_marker, function_name)
                if (indent != "    " or source.count(route_marker) != 1
                        or helper.count("modified = true;") != 1):
                    raise ValueError("CNFTP route-local helper mutation tracking drift")
                if body.count(helper) != 1:
                    raise ValueError("CNFTP route-local helper is outside response mutation scan")
                body = body.replace(helper, "", 1)
        if (re.search(r"^[ \t]*delete\s+", body, re.MULTILINE)
                or re.search(r"^[ \t]*[A-Za-z_$][\w$]*(?:(?:\.[A-Za-z_$][\w$]*)|(?:\[[^\]]+\]))+\s*=(?!=).*;$", body, re.MULTILINE)):
            raise ValueError("CNFTP lazy serialization untracked mutation; refusing unsafe pass-through")
        return source
    if "let modified = false;" in source or lazy_final in source:
        raise ValueError("CNFTP lazy serialization marker/structure drift")
    if source.count("const url = $request.url;") != 1:
        raise ValueError("CNFTP URL initialization changed; refusing lazy serialization")
    if source.count("function compactInPlace(items, keep) {") != 1:
        raise ValueError("CNFTP compaction helper changed; refusing lazy serialization")
    if source.count("  items.length = write;\n  return items;") != 1:
        raise ValueError("CNFTP compaction mutation anchor changed; refusing lazy serialization")
    parse_count = source.count("let obj = JSON.parse($response.body);")
    final_count = source.count(final)
    if parse_count == 0 and final_count == 0:
        return source
    if parse_count != 1 or final_count != 1:
        raise ValueError("CNFTP response parse/serialize anchors changed; refusing lazy serialization")

    source = source.replace("const url = $request.url;",
                            "const url = $request.url;\n\nlet modified = false;", 1)
    source = source.replace(
        "  items.length = write;\n  return items;",
        "  if (write !== length) {\n    items.length = write;\n    modified = true;\n  }\n  return items;",
        1,
    )
    helper = """\n\n""" + LAZY_SERIALIZATION_MARKER + """\nfunction sameValue(current, value) {
  if (current === value) return true;
  if (Array.isArray(value)) {
    if (!Array.isArray(current) || current.length !== value.length) return false;
    for (let i = 0; i < value.length; i++) {
      if (!sameValue(current[i], value[i])) return false;
    }
    return true;
  }
  if (value && typeof value === "object") {
    if (!current || typeof current !== "object" || Array.isArray(current)) return false;
    let valueCount = 0;
    for (const key in value) {
      if (!Object.prototype.hasOwnProperty.call(value, key)) continue;
      valueCount++;
      if (!Object.prototype.hasOwnProperty.call(current, key) ||
          !sameValue(current[key], value[key])) return false;
    }
    let currentCount = 0;
    for (const key in current) {
      if (Object.prototype.hasOwnProperty.call(current, key)) currentCount++;
    }
    return valueCount === currentCount;
  }
  return false;
}

function setIfDifferent(target, key, value) {
  if (!sameValue(target[key], value)) {
    target[key] = value;
    modified = true;
  }
}

function deleteIfPresent(target, key) {
  if (Object.prototype.hasOwnProperty.call(target, key)) {
    delete target[key];
    modified = true;
  }
}
"""
    compact_end = "  return items;\n}\n"
    if source.count(compact_end) != 1:
        raise ValueError("CNFTP compaction helper insertion anchor changed")
    source = source.replace(compact_end, compact_end + helper, 1)

    parse_line = "let obj = JSON.parse($response.body);"
    start, finish = source.index(parse_line), source.index(final)
    body = source[start:finish]
    # Keep route-local indexed walkers intact: their direct array truncation
    # is part of the single-pass compaction algorithm and must not be rewritten.
    protected_helpers = []
    for index, (helper_marker, route_marker, function_name) in enumerate((
            (YOUKU_HOME_FEED_HELPER_MARKER, YOUKU_HOME_FEED_ROUTE_LOCAL_MARKER, "compactYoukuHomeFeed"),
            (YOUKU_HOME_QUERY_HELPER_MARKER, YOUKU_HOME_QUERY_ROUTE_LOCAL_MARKER, "compactYoukuHomeQuery"),
            (IQIYI_HOME_CALLBACK_FREE_MARKER, IQIYI_HOME_ROUTE_LOCAL_MARKER, "compactIqiyiHomeCards"))):
        if helper_marker in body:
            _, _, route_helper, indent = _extract_marked_helper_block(source, helper_marker, function_name)
            if (indent != "    " or source.count(route_marker) != 1
                    or route_helper.count("modified = true;") != 1
                    or body.count(route_helper) != 1):
                raise ValueError("CNFTP route-local helper mutation tracking drift")
            token = "__CNFTP_PROTECTED_ROUTE_HELPER_%d__" % index
            if token in body:
                raise ValueError("CNFTP protected helper placeholder collision")
            body = body.replace(route_helper, token, 1)
            protected_helpers.append((token, route_helper))
    body, deleted = re.subn(
        r"^([ \t]*)delete\s+(.+)\.([A-Za-z_$][\w$]*);$",
        lambda m: m.group(1) + "deleteIfPresent(" + m.group(2) + ', "' + m.group(3) + '");',
        body, flags=re.MULTILINE,
    )
    body, deleted_index = re.subn(
        r"^([ \t]*)delete\s+(.+)\[([^\]]+)\];$",
        lambda m: m.group(1) + "deleteIfPresent(" + m.group(2) + ", " + m.group(3) + ");",
        body, flags=re.MULTILINE,
    )
    body, assigned = re.subn(
        r"^([ \t]*)([A-Za-z_$][\w$]*(?:(?:\.[A-Za-z_$][\w$]*)|(?:\[[^\]]+\]))*)\.([A-Za-z_$][\w$]*)\s*=\s*(.*);$",
        lambda m: m.group(1) + "setIfDifferent(" + m.group(2) + ', "' + m.group(3) + '", ' + m.group(4) + ");",
        body, flags=re.MULTILINE,
    )
    body, assigned_index = re.subn(
        r"^([ \t]*)([A-Za-z_$][\w$]*(?:(?:\.[A-Za-z_$][\w$]*)|(?:\[[^\]]+\]))*)\[([^\]]+)\]\s*=\s*(.*);$",
        lambda m: m.group(1) + "setIfDifferent(" + m.group(2) + ", " + m.group(3) + ", " + m.group(4) + ");",
        body, flags=re.MULTILINE,
    )
    if deleted + deleted_index + assigned + assigned_index == 0:
        raise ValueError("CNFTP mutation inventory unexpectedly empty")
    if re.search(r"^[ \t]*delete\s+", body, re.MULTILINE):
        raise ValueError("CNFTP untracked delete remains; refusing lazy serialization")
    for token, route_helper in protected_helpers:
        if body.count(token) != 1:
            raise ValueError("CNFTP protected route helper placeholder drift")
        body = body.replace(token, route_helper, 1)
    source = source[:start] + body + source[finish:]
    source = source.replace(final, lazy_final, 1)
    return source



def optimize_source(source: str, upstream_commit: str | None = None) -> str:
    """Optimize high-volume CNFTP routes with callback-free in-place response walkers."""
    if SOURCE_MARKER in source:
        if not upstream_commit:
            return finalize_youku_home_query_optimization(ensure_lazy_serialization(compact_response_filters(ensure_supported_route_guard(ensure_terminal_empty_body_guard(ensure_iqiyi_home_callback_free(ensure_iqiyi_mango_compaction(source)))))))
        if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
            raise ValueError("invalid Wool Scripts upstream commit")
        source = re.sub(r"^// loon-change:.*\n", "", source, count=1)
        source = SOURCE_MARKER + "; upstream fmz200/wool_scripts@" + upstream_commit + "\n" + source
        return finalize_youku_home_query_optimization(ensure_lazy_serialization(compact_response_filters(ensure_supported_route_guard(ensure_terminal_empty_body_guard(ensure_iqiyi_home_callback_free(ensure_iqiyi_mango_compaction(source)))))))

    feed_start = '  } else if (url.includes("columbus.home.feed/")) {'
    feed_end = '  } else if (url.includes("columbus.home.query/")) {'
    if source.count(feed_start) != 1 or source.count(feed_end) != 1:
        raise ValueError("CNFTP Youku home.feed branch changed; refusing an unreviewed optimization")
    feed_begin, feed_finish = source.index(feed_start), source.index(feed_end)
    feed_branch = source[feed_begin:feed_finish]
    feed_required = ("let newNodes1 = [];", "let newNode2 = [];",
                     'node2?.typeName === "PHONE_FEED_CARD_S_AD"',
                     'node2?.typeName === "PHONE_H_UC_AD"')
    if any(token not in feed_branch for token in feed_required):
        raise ValueError("CNFTP Youku home.feed structure changed; refusing an unreviewed optimization")
    source = source[:feed_begin] + HOME_FEED_BRANCH + source[feed_finish:]

    start = '  } else if (url.includes("columbus.home.query/")) {'
    end = '  } else if (url.includes("columbus.uc.query/")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("CNFTP Youku home.query branch changed; refusing an unreviewed optimization")
    begin, finish = source.index(start), source.index(end)
    branch = source[begin:finish]
    required = ("let newNodes1 = [];", "let newNode2 = [];", "let newNode3 = [];", "let newNode4 = [];", "node3.id === 272768")
    if any(token not in branch for token in required):
        raise ValueError("CNFTP Youku nested-list structure changed; refusing an unreviewed optimization")
    source = source[:begin] + HOME_QUERY_BRANCH + source[finish:]
    url_line = "const url = $request.url;"
    if source.count(url_line) != 1:
        raise ValueError("CNFTP URL initialization changed; refusing helper insertion")
    source = source.replace(url_line, url_line + "\n\n" + HELPER, 1)
    if upstream_commit:
        if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
            raise ValueError("invalid Wool Scripts upstream commit")
    else:
        upstream_commit = "unrecorded"
    result = SOURCE_MARKER + "; upstream fmz200/wool_scripts@" + upstream_commit + "\n// loon-change: Youku home.feed in-place compaction v1\n" + source
    return finalize_youku_home_query_optimization(ensure_lazy_serialization(compact_response_filters(ensure_supported_route_guard(ensure_terminal_empty_body_guard(ensure_iqiyi_home_callback_free(ensure_iqiyi_mango_compaction(result)))))))


def rewrite_plugin(plugin: str) -> str:
    """Use the local optimized copy for exactly the ten reviewed active CNFTP triggers."""
    lines, section = [], ""
    remote_count = local_count = 0
    for line in plugin.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            lines.append(line)
            continue
        if section == "Script" and REMOTE_URL in line:
            remote_count += 1
            line = line.replace(REMOTE_URL, LOCAL_URL)
        elif section == "Script" and LOCAL_URL in line:
            local_count += 1
        lines.append(line)
    if remote_count == 0 and local_count == 0:
        # The supplemental CNFTP handler is absent from the base-only feed.
        return plugin
    if remote_count == EXPECTED_TRIGGER_COUNT and local_count == 0:
        return "\n".join(lines) + ("\n" if plugin.endswith("\n") else "")
    if remote_count == 0 and local_count == EXPECTED_TRIGGER_COUNT:
        return plugin
    raise ValueError(
        "CNFTP trigger inventory changed; expected exactly %d upstream or local references, got remote=%d local=%d"
        % (EXPECTED_TRIGGER_COUNT, remote_count, local_count)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="upstream cnftp.js input")
    parser.add_argument("--output", help="optimized local script output")
    parser.add_argument("--upstream-commit", help="full Wool Scripts commit SHA")
    parser.add_argument("--plugin", help="plugin to rewrite to the local optimized script")
    args = parser.parse_args()
    if args.source:
        if not args.output:
            parser.error("--source requires --output")
        source = Path(args.source).read_text(encoding="utf-8-sig")
        result = optimize_source(source, args.upstream_commit)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(result, encoding="utf-8")
        print("Optimized CNFTP iQIYI home and Youku feed/query in place; upstream=%s" % (args.upstream_commit or "unrecorded"))
    if args.plugin:
        path = Path(args.plugin)
        result = rewrite_plugin(path.read_text(encoding="utf-8-sig"))
        path.write_text(result, encoding="utf-8")
        print("Migrated %d CNFTP response triggers to the local optimized script" % EXPECTED_TRIGGER_COUNT)
    if not args.source and not args.plugin:
        parser.error("provide --source or --plugin")


if __name__ == "__main__":
    main()
