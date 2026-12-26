#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a lightweight, allocation-conscious local Soul response handler."""
from __future__ import annotations

import argparse
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/soul.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/soul/soul.js"
EXPECTED_TRIGGERS = 9
LEGACY_MARKER = "// loon-change: Soul lightweight response runtime and in-place cleanup v2; upstream zirawell/R-Store@"
MARKER = "// loon-change: Soul core-card single-pass cleanup v3; upstream zirawell/R-Store@"
ROUTE_GUARD_MARKER = "// loon-change: Soul pre-parse supported-route guard v1"

HANDLER = r'''function isSoulGameTitleToRemove(title) {
  return title === "异世界回响" || title === "狼人魅影" ||
    title === "梦想海岛王" || title === "幻想星球" ||
    title === "爆弹喵" || title === "星球实验室" ||
    title === "兴趣群组" || title === "群聊派对";
}

(function () {
  const request = typeof $request !== "undefined" && $request ? $request : {};
  const response = typeof $response !== "undefined" && $response ? $response : {};
  const req_url = request.url || "";
  const rsp_body = response.body;
  // loon-change: Soul pre-parse supported-route guard v1
  const isSupportedRoute =
    req_url.includes("/post/homepage/guide/card") ||
    req_url.includes("/furion/position/content") ||
    req_url.includes("/hot/soul/rank") ||
    req_url.includes("/post/gift/list") ||
    req_url.includes("/mobile/app/version/queryIos") ||
    req_url.includes("/teenager/config") ||
    req_url.includes("/winterfell/v2/getIpByDomain") ||
    req_url.includes("/official/scene/module") ||
    req_url.includes("/chat/limitInfo") ||
    req_url.includes("/v6/planet/config") ||
    req_url.includes("/vip/meet/userInfo") ||
    req_url.includes("/privilege/supervip/status");

  // Skip JSON parsing entirely for responses outside Soul's supported endpoints.
  if (!isSupportedRoute) {
    $done({});
    return;
  }

  if (typeof rsp_body !== "string" || rsp_body.length === 0) {
    $done({});
    return;
  }

  let mod_rsp;
  try {
    mod_rsp = JSON.parse(rsp_body);
  } catch (error) {
    console.log("[Soul] invalid JSON; keeping original response: " + error.message);
    $done({});
    return;
  }

  let modified = false;
  let coreCardsStylesNormalized = false;
  try {
    const shouldDeleteData =
      req_url.includes("/post/homepage/guide/card") ||
      req_url.includes("/furion/position/content") ||
      req_url.includes("/hot/soul/rank") ||
      req_url.includes("/post/gift/list") ||
      req_url.includes("/mobile/app/version/queryIos") ||
      req_url.includes("/teenager/config") ||
      req_url.includes("/winterfell/v2/getIpByDomain") ||
      req_url.includes("/official/scene/module");

    const shouldModifyLimitInfo =
      req_url.includes("/chat/limitInfo") &&
      mod_rsp && mod_rsp.data &&
      mod_rsp.data.limit !== undefined;

    if (mod_rsp && mod_rsp.data && shouldDeleteData) {
      delete mod_rsp.data;
      modified = true;
    }

    if (shouldModifyLimitInfo) {
      const limitData = mod_rsp.data;
      if ("subMsg" in limitData) { delete limitData.subMsg; modified = true; }
      if ("extMsg" in limitData) { delete limitData.extMsg; modified = true; }
      if ("abValue" in limitData) { delete limitData.abValue; modified = true; }
      if ("freeEquityStatus" in limitData) { delete limitData.freeEquityStatus; modified = true; }
      if ("msg" in limitData) { delete limitData.msg; modified = true; }
      if ("remainFreeCount" in limitData) { delete limitData.remainFreeCount; modified = true; }
      if ("type" in limitData) { delete limitData.type; modified = true; }
      if (limitData.limit !== false) {
        limitData.limit = false;
        modified = true;
      }
    }

    if (req_url.includes("/v6/planet/config") && mod_rsp && mod_rsp.data) {
      const data = mod_rsp.data;
      if (data.gameInfo && Array.isArray(data.gameInfo.gameCards)) {
        modified = compactSoulGameCards(data.gameInfo.gameCards) || modified;
      }

      const coreCards = data.coreCards;
      if (Array.isArray(coreCards)) {
        modified = compactSoulGameCards(coreCards, true, true) || modified;
        coreCardsStylesNormalized = true;
      }
    }

    if (!coreCardsStylesNormalized && mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards)) {
      const cards = mod_rsp.data.coreCards;
      for (let i = 0; i < cards.length; i++) {
        if (cards[i].style === 2) {
          cards[i].style = 1;
          modified = true;
        }
      }
    }
  } catch (error) {
    console.log("[Soul] response cleanup failed; keeping original response: " + error.message);
    $done({});
    return;
  }

  if (modified) {
    $done({body: JSON.stringify(mod_rsp)});
  } else {
    $done({});
  }
})();

function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards) {
  const length = items.length;
  let write = 0;
  let modified = false;
  for (let read = 0; read < length; read++) {
    const item = items[read];
    if (!isSoulGameTitleToRemove(item.title)) {
      if (normalizeCoreCardStyle && item.style === 2) {
        item.style = 1;
        modified = true;
      }
      if (compactNestedSecondCards) {
        const secondCards = item.secondCards;
        if (Array.isArray(secondCards)) {
          modified = compactSoulGameCards(secondCards) || modified;
        }
      }
      if (write !== read) items[write] = item;
      write++;
    }
  }
  if (write !== length) {
    items.length = write;
    modified = true;
  }
  return modified;
}

'''



def upgrade_core_cards_single_pass(source: str) -> str:
    marker = "// loon-change: Soul core-card single-pass cleanup v3"
    complete = (
        "let coreCardsStylesNormalized = false;",
        "const coreCards = data.coreCards;",
        "compactSoulGameCards(coreCards, true, true)",
        "function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)",
        "const secondCards = item.secondCards;",
        "if (normalizeCoreCardStyle && item.style === 2)",
        "if (!coreCardsStylesNormalized && mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards))",
    )
    if marker in source and "compactSoulGameCards(coreCards, true, true)" in source:
        if any(token not in source for token in complete):
            raise ValueError("Soul core-card single-pass structure is incomplete")
        if "for (let i = 0; i < data.coreCards.length; i++)" in source:
            raise ValueError("Soul redundant nested-card traversal remains")
        return source

    old_modified = "  let modified = false;\n  try {"
    new_modified = "  let modified = false;\n  let coreCardsStylesNormalized = false;\n  try {"
    if source.count(old_modified) != 1:
        raise ValueError("Soul v2 modified flag anchor drift")
    source = source.replace(old_modified, new_modified, 1)

    old_core = """      if (Array.isArray(data.coreCards)) {
        modified = compactSoulGameCards(data.coreCards) || modified;

        for (let i = 0; i < data.coreCards.length; i++) {
          const card = data.coreCards[i];
          if (card && Array.isArray(card.secondCards)) {
            modified = compactSoulGameCards(card.secondCards) || modified;
          }
        }
      }"""
    new_core = """      const coreCards = data.coreCards;
      if (Array.isArray(coreCards)) {
        modified = compactSoulGameCards(coreCards, true, true) || modified;
        coreCardsStylesNormalized = true;
      }"""
    if source.count(old_core) != 1:
        raise ValueError("Soul v2 coreCards traversal anchor drift")
    source = source.replace(old_core, new_core, 1)

    old_style = "    if (mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards)) {"
    new_style = "    if (!coreCardsStylesNormalized && mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards)) {"
    if source.count(old_style) != 1:
        raise ValueError("Soul v2 style traversal anchor drift")
    source = source.replace(old_style, new_style, 1)

    old_helper = """function compactSoulGameCards(items) {
  const length = items.length;
  let write = 0;
  for (let read = 0; read < length; read++) {
    const item = items[read];
    if (!isSoulGameTitleToRemove(item.title)) {
      if (write !== read) items[write] = item;
      write++;
    }
  }
  if (write === length) return false;
  items.length = write;
  return true;
}"""
    new_helper = """function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards) {
  const length = items.length;
  let write = 0;
  let modified = false;
  for (let read = 0; read < length; read++) {
    const item = items[read];
    if (!isSoulGameTitleToRemove(item.title)) {
      if (normalizeCoreCardStyle && item.style === 2) {
        item.style = 1;
        modified = true;
      }
      if (compactNestedSecondCards) {
        const secondCards = item.secondCards;
        if (Array.isArray(secondCards)) {
          modified = compactSoulGameCards(secondCards) || modified;
        }
      }
      if (write !== read) items[write] = item;
      write++;
    }
  }
  if (write !== length) {
    items.length = write;
    modified = true;
  }
  return modified;
}"""
    if source.count(old_helper) != 1:
        raise ValueError("Soul v2 compactor helper anchor drift")
    source = source.replace(old_helper, new_helper, 1)

    if any(token not in source for token in complete):
        raise ValueError("Soul core-card single-pass migration postcondition failed")
    if "for (let i = 0; i < data.coreCards.length; i++)" in source:
        raise ValueError("Soul old nested-card pass remains after migration")
    return source


ROUTE_DISPATCH_MARKER = "// loon-change: Soul cached route dispatch v1"
PLANET_HELPER_SCOPE_MARKER = "// loon-change: Soul planet-config helper lazy scope v1"
SOUL_SUPPORTED_ROUTES = (
    "/post/homepage/guide/card",
    "/furion/position/content",
    "/hot/soul/rank",
    "/post/gift/list",
    "/mobile/app/version/queryIos",
    "/teenager/config",
    "/winterfell/v2/getIpByDomain",
    "/official/scene/module",
    "/chat/limitInfo",
    "/v6/planet/config",
    "/vip/meet/userInfo",
    "/privilege/supervip/status",
)


def optimize_cached_route_dispatch(source: str) -> str:
    if ROUTE_DISPATCH_MARKER in source:
        if source.count(ROUTE_DISPATCH_MARKER) != 1 or ROUTE_GUARD_MARKER not in source or "const isSupportedRoute =" in source:
            raise ValueError("Soul cached route marker/inventory drift")
        if sum(source.count('req_url.includes("%s")' % path) for path in SOUL_SUPPORTED_ROUTES) != len(SOUL_SUPPORTED_ROUTES):
            raise ValueError("Soul cached route path inventory drift")
        if source.count("req_url.includes(") != len(SOUL_SUPPORTED_ROUTES):
            raise ValueError("Soul repeated URL route scan remains")
        required = (
            "if (route === 0)",
            "const shouldDeleteData = route >= 1 && route <= 8;",
            "route === 9 &&",
            "if (route === 10 && mod_rsp && mod_rsp.data) {",
        )
        if any(token not in source for token in required):
            raise ValueError("Soul cached route dispatch postcondition drift")
        return source

    start = source.find("// loon-change: Soul pre-parse supported-route guard v1")
    end = source.find(";\n\n  // Skip JSON parsing entirely", start)
    if start < 0 or end < 0:
        raise ValueError("Soul supported-route guard anchor drift")
    old = source[start:end + 1]
    if any(old.count('req_url.includes("%s")' % path) != 1 for path in SOUL_SUPPORTED_ROUTES):
        raise ValueError("Soul supported-route inventory changed")
    block = "  " + ROUTE_GUARD_MARKER + "\n  " + ROUTE_DISPATCH_MARKER + "\n  let route = 0;\n"
    for index, path in enumerate(SOUL_SUPPORTED_ROUTES, 1):
        block += ("  if" if index == 1 else "  else if") + ' (req_url.includes("%s")) route = %d;\n' % (path, index)
    source = source[:start] + block.rstrip("\n") + source[end + 1:]
    if source.count("if (!isSupportedRoute)") != 1:
        raise ValueError("Soul supported-route exit anchor drift")
    source = source.replace("if (!isSupportedRoute)", "if (route === 0)", 1)

    old_start = source.find("    const shouldDeleteData =")
    old_end = source.find(";\n\n    const shouldModifyLimitInfo", old_start)
    if old_start < 0 or old_end < 0:
        raise ValueError("Soul delete-data route group anchor drift")
    source = source[:old_start] + "    const shouldDeleteData = route >= 1 && route <= 8;" + source[old_end + 1:]

    chat = 'req_url.includes("/chat/limitInfo") &&'
    if source.count(chat) != 1:
        raise ValueError("Soul chat route anchor drift")
    source = source.replace(chat, "route === 9 &&", 1)
    planet = 'if (req_url.includes("/v6/planet/config") && mod_rsp && mod_rsp.data) {'
    if source.count(planet) != 1:
        raise ValueError("Soul planet config route anchor drift")
    source = source.replace(planet, "if (route === 10 && mod_rsp && mod_rsp.data) {", 1)
    if source.count("req_url.includes(") != len(SOUL_SUPPORTED_ROUTES):
        raise ValueError("Soul cached route postcondition failed")
    return source


def scope_planet_config_helpers(source: str) -> str:
    marker = PLANET_HELPER_SCOPE_MARKER
    branch = "if (route === 10 && mod_rsp && mod_rsp.data) {"
    if marker in source:
        branch_index = source.find(branch)
        marker_index = source.find(marker)
        title_index = source.find("function isSoulGameTitleToRemove(title)", branch_index)
        compact_index = source.find("function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)", branch_index)
        data_index = source.find("const data = mod_rsp.data;", branch_index)
        if source.count(marker) != 1 or any(i < 0 for i in (branch_index, marker_index, title_index, compact_index, data_index)):
            raise ValueError("Soul planet-config helper scope marker/inventory drift")
        if not (branch_index < marker_index < title_index < compact_index < data_index):
            raise ValueError("Soul planet-config helpers are not inside their consuming route")
        if source.count("function isSoulGameTitleToRemove(title)") != 1 or source.count("function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)") != 1:
            raise ValueError("Soul planet-config helper declaration duplicated")
        if "const isSoulGameTitleToRemove = function isSoulGameTitleToRemove(title)" not in source or "const compactSoulGameCards = function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)" not in source:
            raise ValueError("Soul planet-config helpers must use branch-local bindings")
        title_start = source.find("const isSoulGameTitleToRemove = ", branch_index)
        compact_start = source.find("const compactSoulGameCards = ", branch_index)
        if not source[title_start:compact_start].rstrip().endswith("};") or not source[compact_start:data_index].rstrip().endswith("};"):
            raise ValueError("Soul branch-local helper function expression terminator drift")
        return source

    title_start = source.find("function isSoulGameTitleToRemove(title) {")
    iife_start = source.find("(function () {", title_start)
    iife_end = source.find("\n})();", iife_start)
    compact_start = source.find("\nfunction compactSoulGameCards(", iife_end)
    if title_start < 0 or iife_start < 0 or iife_end < 0 or compact_start < 0:
        raise ValueError("Soul global helper relocation anchors drift")
    title_function = "const isSoulGameTitleToRemove = " + source[title_start:iife_start].strip() + ";"
    compact_function = "const compactSoulGameCards = " + source[compact_start + 1:].strip() + ";"
    if not compact_function.startswith("const compactSoulGameCards = function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards) {"):
        raise ValueError("Soul global compactor signature drift")
    if source[iife_end + len("\n})();"):compact_start].strip():
        raise ValueError("Unexpected source between Soul handler and global compactor")
    iife = source[iife_start:compact_start]
    branch_index = iife.find(branch)
    data_index = iife.find("      const data = mod_rsp.data;", branch_index)
    if branch_index < 0 or data_index < 0:
        raise ValueError("Soul planet-config branch insertion anchor drift")

    def indent_function(value: str) -> str:
        return "\n".join("        " + line for line in value.splitlines())

    injected = "        " + marker + "\n" + indent_function(title_function) + "\n\n" + indent_function(compact_function) + "\n"
    iife = iife[:data_index] + injected + iife[data_index:]
    result = source[:title_start] + iife
    branch_index = result.find(branch)
    marker_index = result.find(marker)
    title_index = result.find("function isSoulGameTitleToRemove(title)", branch_index)
    compact_index = result.find("function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)", branch_index)
    data_index = result.find("const data = mod_rsp.data;", branch_index)
    if not (branch_index < marker_index < title_index < compact_index < data_index):
        raise ValueError("Soul planet-config helper relocation postcondition failed")
    title_start = result.find("const isSoulGameTitleToRemove = ", branch_index)
    compact_start = result.find("const compactSoulGameCards = ", branch_index)
    if not result[title_start:compact_start].rstrip().endswith("};") or not result[compact_start:data_index].rstrip().endswith("};"):
        raise ValueError("Soul branch-local helper function expression terminator drift")
    return result


def validate_core_cards_single_pass(source: str) -> str:
    source = upgrade_core_cards_single_pass(source)
    source = optimize_cached_route_dispatch(source)
    source = scope_planet_config_helpers(source)
    return source

def optimize_source(source: str, commit: str = "unknown") -> str:
    if MARKER in source or LEGACY_MARKER in source:
        if source.count(MARKER) + source.count(LEGACY_MARKER) != 1:
            raise ValueError("Soul optimization marker count drift")
        if LEGACY_MARKER in source:
            source = source.replace(LEGACY_MARKER, MARKER, 1)
        source = validate_core_cards_single_pass(source)
        for required in ("function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards)", "function isSoulGameTitleToRemove(title)"):
            if source.count(required) != 1:
                raise ValueError("Soul optimized runtime helper drift: " + required)
        if "compactInPlace(" in source or "GAME_TITLES_TO_REMOVE.indexOf(" in source:
            raise ValueError("Soul callback or linear title-list membership remains")
        if "function Env(" in source or "new Env(" in source:
            raise ValueError("Soul optimized snapshot still contains the unused Env framework")
        if ".filter(" in source or ".map(" in source:
            raise ValueError("Soul allocating Array.filter/map call remains")
        if "if (modified)" not in source:
            raise ValueError("Soul lazy serialization guard is missing")
        if ROUTE_GUARD_MARKER not in source or ROUTE_DISPATCH_MARKER not in source or "if (route === 0)" not in source:
            raise ValueError("Soul cached supported-route dispatcher is missing")
        if PLANET_HELPER_SCOPE_MARKER not in source:
            raise ValueError("Soul planet-config helpers are not route-local")
        for field in ("subMsg", "extMsg", "abValue", "freeEquityStatus", "msg", "remainFreeCount", "type"):
            if ('"' + field + '" in limitData') not in source:
                raise ValueError("Soul limitInfo field cleanup is missing: " + field)
        return source

    required_anchors = (
        'const $ = new Env("soul去广告");',
        "const shouldDeleteData =",
        "const shouldModifyLimitInfo =",
        "const gamesToRemove = [",
        "mod_rsp.data.gameInfo.gameCards = mod_rsp.data.gameInfo.gameCards.filter",
        "mod_rsp.data.coreCards = mod_rsp.data.coreCards.filter",
        "mod_rsp.data.coreCards = mod_rsp.data.coreCards.map",
        "function Env(t,e)",
        "/post/homepage/guide/card",
        "/furion/position/content",
        "/hot/soul/rank",
        "/post/gift/list",
        "/mobile/app/version/queryIos",
        "/teenager/config",
        "/winterfell/v2/getIpByDomain",
        "/official/scene/module",
    )
    missing = [anchor for anchor in required_anchors if anchor not in source]
    if missing:
        raise ValueError("Soul upstream behavior/runtime anchors changed: " + ", ".join(missing))
    result = MARKER + commit + "\n" + HANDLER + "\n"
    return validate_core_cards_single_pass(result)


def rewrite_plugin(plugin: str) -> str:
    local_count = plugin.count(LOCAL)
    remote_count = plugin.count(REMOTE)
    if local_count and remote_count:
        raise ValueError("mixed local and remote Soul script URLs")
    if local_count:
        if local_count != EXPECTED_TRIGGERS:
            raise ValueError("Soul local trigger inventory changed: expected %d, got %d" % (EXPECTED_TRIGGERS, local_count))
        result = plugin
    else:
        if remote_count != EXPECTED_TRIGGERS:
            raise ValueError("Soul trigger inventory changed: expected %d, got %d" % (EXPECTED_TRIGGERS, remote_count))
        result = plugin.replace(REMOTE, LOCAL)
        if REMOTE in result or result.count(LOCAL) != EXPECTED_TRIGGERS:
            raise ValueError("Soul local trigger migration incomplete")

    # Romeo's helper also handled /chat/limitInfo, duplicating the local Soul
    # response handler. Remove only that route; retain its Snapchat notification.
    qx_lines = [line for line in result.splitlines() if ("ishowshu_soul_qx.js" in line or "ishowshu/qx/main/script/soul_qx.js" in line)]
    limit_lines = [line for line in qx_lines if "\\/chat\\/limitInfo" in line]
    snapchat_lines = [line for line in qx_lines if "\\/snapchat\\/url" in line]
    if len(qx_lines) == 2 and len(limit_lines) == 1 and len(snapchat_lines) == 1:
        result = "\n".join(line for line in result.splitlines() if line != limit_lines[0])
    elif len(qx_lines) != 1 or len(limit_lines) != 0 or len(snapchat_lines) != 1:
        raise ValueError("Soul QX route inventory changed; refusing partial consolidation")
    return result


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
        result = optimize_source(Path(args.source).read_text(encoding="utf-8-sig"), args.upstream_commit)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(result, encoding="utf-8")
        print("Optimized Soul response script: %s (%d bytes)" % (args.output, len(result.encode("utf-8"))))
    if args.plugin:
        path = Path(args.plugin)
        rewritten = rewrite_plugin(path.read_text(encoding="utf-8-sig"))
        path.write_text(rewritten, encoding="utf-8")
        print("Routed all %d Soul response triggers to the local optimized handler" % EXPECTED_TRIGGERS)
    if not (args.source or args.output or args.plugin):
        parser.error("provide source/output and/or plugin")


if __name__ == "__main__":
    main()
