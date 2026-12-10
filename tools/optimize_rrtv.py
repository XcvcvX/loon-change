#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a lightweight, allocation-conscious local RRTV response handler."""
from __future__ import annotations

import argparse
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/rrtv.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/rrtv/rrtv.js"
EXPECTED_TRIGGERS = 9
MARKER = "// loon-change: RRTV lightweight runtime and response fast paths v1; upstream zirawell/R-Store@"
HOME_SECTIONS_MARKER = "// loon-change: RRTV homepage callback-free section compaction v1"
AD_LIST_IN_PLACE_MARKER = "// loon-change: RRTV ad-list in-place clearing v1"
EARLY_ROUTE_MARKER = "// loon-change: RRTV pre-runtime supported-route guard v1"
PLAYBACK_ROUTE_MARKER = "// loon-change: RRTV playback rewrite helper route-local init v1"
ROUTE_DISPATCH_MARKER = "// loon-change: RRTV single-pass route dispatch v2"
NOOP_ASSIGNMENTS_MARKER = "// loon-change: RRTV unchanged static response field guard v1"
ROUTE_PATHS = (
    (1, "/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX"),
    (2, "/app/config/h5NativeBar"),
    (3, "/v3plus/index/channel?pageNum=1&position=CHANNEL_MY"),
    (4, "/ad/getAll"),
    (5, "/drama/detail?"),
    (6, "/watch/v4"),
    (7, "/user/personal"),
    (8, "/level/info"),
)
ROUTE_NAMES = (
    "rrtv_tab_home",
    "rrtv_tab_cfg",
    "rrtv_tab_my",
    "rrtv_ad_getall",
    "rrtv_drama_detail",
    "rrtv_watch_v4",
    "rrtv_user_info",
    "rrtv_level",
)

RUNTIME = '''function createLoonRuntime(name) {
  return {
    isResponse: typeof $response !== "undefined" && $response !== null,
    request: typeof $request !== "undefined" ? $request : {},
    response: typeof $response !== "undefined" ? $response : {},
    logError(error) {
      console.log("[" + name + "] " + error);
    },
    logWarning(message) {
      console.log("[" + name + "] " + message);
    },
    done(value) {
      if (arguments.length === 0) $done();
      else $done(value);
    }
  };
}'''

ROUTE_LOCAL_HELPERS = r'''let compactRrtvHomeSections;
if (route === 1) {
  // loon-change: RRTV homepage callback-free section compaction v1
  compactRrtvHomeSections = function compactRrtvHomeSections(sections) {
    let write = 0;
    const length = sections.length;
    for (let read = 0; read < length; read++) {
      const section = sections[read];
      const sectionType = section.sectionType;
      if (sectionType !== "AD" && sectionType !== "SINGLE_IMAGE" && sectionType !== "SHORT_VIDEO") {
        if (write !== read) sections[write] = section;
        write++;
      }
    }
    if (write === length) return false;
    sections.length = write;
    return true;
  };
}

let rewritePlaybackFlags;
if (route === 5 || route === 6) {
  // loon-change: RRTV playback rewrite helper route-local init v1
  const playbackFlags = /currentQuality":"\w+|canPlay":false|canShowVip":true|externalAds":true/g;
  rewritePlaybackFlags = function rewritePlaybackFlags(body) {
    const rewritten = body.replace(playbackFlags, match => {
      if (match.startsWith('currentQuality":"')) return 'currentQuality":"AI_OD';
      if (match === 'canPlay":false') return 'canPlay":true';
      if (match === 'canShowVip":true') return 'canShowVip":false';
      return 'externalAds":false';
    });
    return rewritten === body ? null : rewritten;
  };

if (route === 2 || route === 3 || route === 7 || route === 8) {
  // loon-change: RRTV unchanged static response field guard v1
  magicJS.sameRrtvJsonValue = function sameRrtvJsonValue(left, right, depth) {
    if (left === right) return true;
    if (depth > 32 || left === null || right === null || typeof left !== "object" || typeof right !== "object") return false;
    const leftIsArray = Array.isArray(left);
    if (leftIsArray !== Array.isArray(right)) return false;
    if (leftIsArray) {
      if (left.length !== right.length) return false;
      for (let index = 0; index < left.length; index++) {
        if (!magicJS.sameRrtvJsonValue(left[index], right[index], (depth || 0) + 1)) return false;
      }
      return true;
    }
    const leftKeys = Object.keys(left);
    const rightKeys = Object.keys(right);
    if (leftKeys.length !== rightKeys.length) return false;
    for (let index = 0; index < leftKeys.length; index++) {
      const key = leftKeys[index];
      if (!Object.prototype.hasOwnProperty.call(right, key) ||
          !magicJS.sameRrtvJsonValue(left[key], right[key], (depth || 0) + 1)) return false;
    }
    return true;
  };
}
}'''


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError("RRTV upstream %s anchor changed: expected 1, got %d" % (label, count))
    return source.replace(old, new, 1)




def optimize_static_route_assignments(source: str) -> str:
    """Skip whole-response serialization when fixed RRTV fields are already normalized."""
    if source.count(NOOP_ASSIGNMENTS_MARKER) != 1:
        raise ValueError("RRTV unchanged-field helper marker missing or duplicated")
    existing_guards = source.count("if (!magicJS.sameRrtvJsonValue(")
    if existing_guards == 8 and source.count("if (responseChanged) body = JSON.stringify(obj);") == 1:
        return source
    if existing_guards != 1:
        raise ValueError("RRTV static-field optimization is partially applied")

    def bounds(route: int) -> tuple[int, int]:
        token = "      case %d:" % route
        if source.count(token) != 1:
            raise ValueError("RRTV static route branch inventory drift: %d" % route)
        start = source.index(token)
        candidates = [
            position for position in (
                source.find("\n      case ", start + len(token)),
                source.find("\n      default:", start + len(token)),
            ) if position >= 0
        ]
        return start, min(candidates) if candidates else len(source)

    def rewrite_single(route: int, assignment: str, target: str, variable: str) -> None:
        nonlocal source
        start, end = bounds(route)
        block = source[start:end]
        if block.count(assignment) != 1:
            raise ValueError("RRTV static assignment anchor drift: " + assignment)
        at = block.index(assignment)
        suffix = ";\n          body = JSON.stringify(obj);"
        serial = block.find(suffix, at)
        if serial < 0:
            raise ValueError("RRTV static serialization anchor drift: " + variable)
        expression = block[at + len(assignment):serial]
        replacement = (
            "const " + variable + " = " + expression + ";\n"
            "          if (!magicJS.sameRrtvJsonValue(" + target + ", " + variable + ")) {\n"
            "            " + target + " = " + variable + ";\n"
            "            body = JSON.stringify(obj);\n"
            "          }"
        )
        block = block[:at] + replacement + block[serial + len(suffix):]
        source = source[:start] + block + source[end:]

    rewrite_single(2, "obj['data']['homeBarPage'] = ", "obj.data.homeBarPage", "nextHomeBarPage")
    rewrite_single(3, "obj['data']['sections'] = ", "obj.data.sections", "nextMySections")

    start, end = bounds(7)
    block = source[start:end]
    parse_line = "let obj = JSON.parse(magicJS.response.body);\n"
    if block.count(parse_line) != 1:
        raise ValueError("RRTV user response parse anchor drift")
    block = block.replace(
        parse_line,
        parse_line + "          const user = obj.data.user;\n          let responseChanged = false;\n",
        1,
    )
    for field, variable in (
        ("medalList", "nextMedalList"),
        ("privilegeList", "nextPrivilegeList"),
        ("vipMedal", "nextVipMedal"),
        ("vipInfo", "nextVipInfo"),
    ):
        assignment = "obj.data.user." + field + " = "
        if block.count(assignment) != 1:
            raise ValueError("RRTV user field assignment anchor drift: " + field)
        at = block.index(assignment)
        terminator = block.find(";", at + len(assignment))
        if terminator < 0:
            raise ValueError("RRTV user field terminator missing: " + field)
        expression = block[at + len(assignment):terminator]
        replacement = (
            "const " + variable + " = " + expression + ";\n"
            "          if (!magicJS.sameRrtvJsonValue(user." + field + ", " + variable + ")) {\n"
            "            user." + field + " = " + variable + ";\n"
            "            responseChanged = true;\n"
            "          }"
        )
        block = block[:at] + replacement + block[terminator + 1:]
    if block.count("          body = JSON.stringify(obj);") != 1:
        raise ValueError("RRTV user response serialization anchor drift")
    block = block.replace(
        "          body = JSON.stringify(obj);",
        "          if (responseChanged) body = JSON.stringify(obj);",
        1,
    )
    source = source[:start] + block + source[end:]

    rewrite_single(8, "obj.data = ", "obj.data", "nextLevelInfo")
    return source

def optimize_source(source: str, commit: str = "unknown") -> str:
    if MARKER in source:
        if source.count(MARKER) != 1:
            raise ValueError("RRTV optimization marker count drift")
        if "function MagicJS(" in source or "new MagicJS(" in source:
            raise ValueError("RRTV optimized snapshot still contains the unused MagicJS framework")
        if source.count("function createLoonRuntime(name)") != 1:
            raise ValueError("RRTV lightweight runtime helper count drift")
        if source.count(EARLY_ROUTE_MARKER) != 1:
            raise ValueError("RRTV pre-runtime route guard marker count drift")
        if source.count(ROUTE_DISPATCH_MARKER) != 1 or "let route = 0;" not in source:
            raise ValueError("RRTV single-pass route dispatcher marker/initialization drift")
        if "const isSupportedRoute =" in source or "if (!isSupportedRoute)" in source:
            raise ValueError("RRTV duplicate supported-route boolean guard remains")
        if source.count("if (route === 0)") != 1 or source.index(EARLY_ROUTE_MARKER) > source.index("const magicJS = createLoonRuntime(scriptName);"):
            raise ValueError("RRTV pre-runtime route exit must precede runtime allocation")
        if source.count("requestUrl.includes(") != len(ROUTE_PATHS) or "requestUrl.includes(rrtv_" in source:
            raise ValueError("RRTV URL matcher must exist only in the eight-path classifier")
        for route_id, path in ROUTE_PATHS:
            if source.count('requestUrl.includes("%s")' % path) != 1:
                raise ValueError("RRTV cached route path inventory drift: " + path)
            if source.count("      case %d:" % route_id) != 1:
                raise ValueError("RRTV numeric switch branch inventory drift: %d" % route_id)
        if "switch (route) {" not in source or "switch (true) {" in source:
            raise ValueError("RRTV response switch must use the cached route id")
        home_scope = "if (route === 1) {"
        playback_scope = "if (route === 5 || route === 6) {"
        if (source.count(HOME_SECTIONS_MARKER) != 1
                or source.count("function compactRrtvHomeSections(sections)") != 1
                or source.count(home_scope) != 1
                or not (source.index(home_scope) < source.index(HOME_SECTIONS_MARKER)
                        < source.index("compactRrtvHomeSections = function compactRrtvHomeSections(sections)")
                        < source.index("compactRrtvHomeSections(obj.data.sections)"))):
            raise ValueError("RRTV homepage helper route scope drift")
        if (source.count(PLAYBACK_ROUTE_MARKER) != 1
                or source.count("function rewritePlaybackFlags(body)") != 1
                or source.count("const playbackFlags = /currentQuality") != 1
                or source.count(playback_scope) != 1
                or not (source.index(playback_scope) < source.index(PLAYBACK_ROUTE_MARKER)
                        < source.index("const playbackFlags = /currentQuality")
                        < source.index("rewritePlaybackFlags = function rewritePlaybackFlags(body)")
                        < source.index("rewritePlaybackFlags(magicJS.response.body)"))):
            raise ValueError("RRTV playback helper route scope drift")
        if "function compactInPlace(items, keep)" in source or "compactInPlace(obj.data.sections" in source:
            raise ValueError("RRTV homepage callback-based compaction remains")
        if source.count(AD_LIST_IN_PLACE_MARKER) != 1:
            raise ValueError("RRTV ad-list in-place marker count drift")
        for token in (
            "const adList = obj.data.adList;",
            "const adListLength = adList.length;",
            "if (Array.isArray(adList)) adList.length = 0;",
            "else obj.data.adList = [];",
        ):
            if token not in source:
                raise ValueError("RRTV ad-list in-place structure missing: " + token)
        if source.count("rewritePlaybackFlags(magicJS.response.body)") != 2:
            raise ValueError("RRTV playback rewrite call count drift")
        if ".replace(/currentQuality" in source:
            raise ValueError("RRTV repeated playback regex chain remains")
        if (source.count(NOOP_ASSIGNMENTS_MARKER) != 1
                or source.count("function sameRrtvJsonValue(left, right, depth)") != 1
                or source.count("if (!magicJS.sameRrtvJsonValue(") != 8
                or source.count("if (responseChanged) body = JSON.stringify(obj);") != 1):
            raise ValueError("RRTV unchanged static response fields must use guarded serialization")
        if not source.rstrip().endswith("}"):
            raise ValueError("RRTV terminal response guard is missing")
        return source

    # The upstream helper is much larger than the response-only surface used by
    # this script. Retain only the five methods referenced by the rule body.
    runtime_anchor = 'const scriptName = "RRTV";'
    source = replace_once(
        source,
        runtime_anchor,
        RUNTIME + runtime_anchor + '\nif (!$response || !$response.body) {\n  $done({});\n} else {',
        "runtime initialization",
    )
    source = replace_once(
        source,
        'const magicJS = new MagicJS(scriptName, "INFO");',
        'const magicJS = createLoonRuntime(scriptName);',
        "MagicJS construction",
    )
    early_guard = """// loon-change: RRTV pre-runtime supported-route guard v1
const requestUrl = typeof $request !== "undefined" && $request ? ($request.url || "") : "";
let route = 0;
if (requestUrl.includes("/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX")) route = 1;
else if (requestUrl.includes("/app/config/h5NativeBar")) route = 2;
else if (requestUrl.includes("/v3plus/index/channel?pageNum=1&position=CHANNEL_MY")) route = 3;
else if (requestUrl.includes("/ad/getAll")) route = 4;
else if (requestUrl.includes("/drama/detail?")) route = 5;
else if (requestUrl.includes("/watch/v4")) route = 6;
else if (requestUrl.includes("/user/personal")) route = 7;
else if (requestUrl.includes("/level/info")) route = 8;
if (route === 0) {
  $done({});
} else {
const magicJS = createLoonRuntime(scriptName);"""
    source = replace_once(
        source,
        "const magicJS = createLoonRuntime(scriptName);",
        early_guard.strip("\n"),
        "pre-runtime route guard insertion",
    )

    old_home = '''          for (i = 0; i < obj.data.sections.length; i++) {
            if (obj.data.sections[i].sectionType === "AD" ||
                obj.data.sections[i].sectionType === "SINGLE_IMAGE" ||
                obj.data.sections[i].sectionType === "SHORT_VIDEO") {
              delete obj.data.sections[i];
            }
          }
          body = JSON.stringify(obj);'''
    new_home = '''          const sectionsChanged = compactRrtvHomeSections(obj.data.sections);
          if (sectionsChanged) body = JSON.stringify(obj);'''
    source = replace_once(source, old_home, new_home, "homepage section filtering")

    old_ad_list = '''          obj.data.adList = [];
          body = JSON.stringify(obj);'''
    new_ad_list = '''          // loon-change: RRTV ad-list in-place clearing v1
          const adList = obj.data.adList;
          const adListLength = adList.length;
          if (adListLength !== 0) {
            if (Array.isArray(adList)) adList.length = 0;
            else obj.data.adList = [];
            body = JSON.stringify(obj);
          }'''
    source = replace_once(source, old_ad_list, new_ad_list, "ad list no-op fast path")

    old_playback = '''magicJS.response.body.replace(/currentQuality":"\\w+/g, 'currentQuality":"AI_OD').replace(/canPlay":false/g, 'canPlay":true').replace(/canShowVip":true/g, 'canShowVip":false').replace(/externalAds":true/g, 'externalAds":false')'''
    if source.count(old_playback) != 2:
        raise ValueError("RRTV playback replacement inventory changed: expected 2, got %d" % source.count(old_playback))
    source = source.replace(old_playback, "rewritePlaybackFlags(magicJS.response.body)")

    helper_anchor = '\n// @formatter:off\nfunction MagicJS('
    if source.count(helper_anchor) != 1:
        raise ValueError("RRTV MagicJS framework boundary changed")
    source = source.split(helper_anchor, 1)[0].rstrip() + "\n}\n"
    route_start = source.find("const rrtv_tab_home = ")
    route_end_start = source.find("const rrtv_watch_v4 = ", route_start)
    route_end = source.find(";", route_end_start) + 1 if route_end_start >= 0 else -1
    if route_start < 0 or route_end_start < 0 or route_end <= route_end_start:
        raise ValueError("RRTV upstream route declaration inventory changed")
    route_block = ROUTE_DISPATCH_MARKER
    source = source[:route_start] + route_block + source[route_end:]
    route_block_end = source.index(route_block) + len(route_block)
    source = source[:route_block_end] + "\n\n" + ROUTE_LOCAL_HELPERS + source[route_block_end:]
    for route_id, route_name in enumerate(ROUTE_NAMES, 1):
        old_match = route_name + ".test(magicJS.request.url)"
        if source.count(old_match) != 1:
            raise ValueError("RRTV upstream route matcher changed: " + route_name)
        source = source.replace(old_match, str(route_id))
    source = replace_once(source, "switch (true) {", "switch (route) {", "cached route switch")
    source = optimize_static_route_assignments(source)
    source = MARKER + commit + "\n" + source
    if not source.rstrip().endswith("}"):
        raise ValueError("RRTV generated response handler has an unexpected ending")
    source = source.rstrip() + "\n}\n"

    if "function MagicJS(" in source or "new MagicJS(" in source:
        raise ValueError("RRTV MagicJS framework removal incomplete")
    if source.count("rewritePlaybackFlags(magicJS.response.body)") != 2:
        raise ValueError("RRTV playback rewrite migration incomplete")
    if source.count("compactRrtvHomeSections(obj.data.sections)") != 1:
        raise ValueError("RRTV homepage specialized in-place compaction missing")
    if source.count(AD_LIST_IN_PLACE_MARKER) != 1:
        raise ValueError("RRTV ad-list in-place clearing missing")
    if (source.count(NOOP_ASSIGNMENTS_MARKER) != 1
            or source.count("function sameRrtvJsonValue(left, right, depth)") != 1
            or source.count("if (!magicJS.sameRrtvJsonValue(") != 8
            or source.count("if (responseChanged) body = JSON.stringify(obj);") != 1):
        raise ValueError("RRTV unchanged static response field optimization incomplete")
    if "if (!$response || !$response.body)" not in source:
        raise ValueError("RRTV empty-body guard missing")
    if source.count(EARLY_ROUTE_MARKER) != 1 or source.count(ROUTE_DISPATCH_MARKER) != 1 or source.count("if (route === 0)") != 1:
        raise ValueError("RRTV single-pass pre-runtime route dispatcher missing")
    return source


def rewrite_plugin(plugin: str) -> str:
    local_count = plugin.count(LOCAL)
    remote_count = plugin.count(REMOTE)
    if local_count and remote_count:
        raise ValueError("mixed local and remote RRTV script URLs")
    if local_count:
        if local_count != EXPECTED_TRIGGERS:
            raise ValueError(
                "RRTV local trigger inventory changed: expected %d, got %d"
                % (EXPECTED_TRIGGERS, local_count)
            )
        return plugin
    if remote_count != EXPECTED_TRIGGERS:
        raise ValueError(
            "RRTV trigger inventory changed: expected %d, got %d"
            % (EXPECTED_TRIGGERS, remote_count)
        )
    result = plugin.replace(REMOTE, LOCAL)
    if REMOTE in result or result.count(LOCAL) != EXPECTED_TRIGGERS:
        raise ValueError("RRTV local trigger migration incomplete")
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
        result = optimize_source(
            Path(args.source).read_text(encoding="utf-8-sig"), args.upstream_commit
        )
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(result, encoding="utf-8")
        print("Optimized RRTV response script: %s (%d bytes)" % (args.output, len(result)))
    if args.plugin:
        path = Path(args.plugin)
        rewritten = rewrite_plugin(path.read_text(encoding="utf-8-sig"))
        path.write_text(rewritten, encoding="utf-8")
        print("Routed all %d RRTV response triggers to the local handler" % EXPECTED_TRIGGERS)
    if not (args.source or args.output or args.plugin):
        parser.error("provide source/output and/or plugin")


if __name__ == "__main__":
    main()
