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
if (requestUrl.includes(rrtv_tab_home)) {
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
if (requestUrl.includes(rrtv_drama_detail) || requestUrl.includes(rrtv_watch_v4)) {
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
}'''


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError("RRTV upstream %s anchor changed: expected 1, got %d" % (label, count))
    return source.replace(old, new, 1)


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
        if source.count("const isSupportedRoute =") != 1 or source.count("if (!isSupportedRoute)") != 1:
            raise ValueError("RRTV pre-runtime route guard structure drift")
        if source.index(EARLY_ROUTE_MARKER) > source.index("const magicJS = createLoonRuntime(scriptName);"):
            raise ValueError("RRTV pre-runtime route guard must precede runtime allocation")
        if source.count("// loon-change: RRTV cached substring route dispatch v1") != 1 or ".test(magicJS.request.url)" in source:
            raise ValueError("RRTV cached substring route dispatch is missing")
        for route_name in ("rrtv_tab_home", "rrtv_tab_my", "rrtv_tab_cfg", "rrtv_drama_detail", "rrtv_user_info", "rrtv_level", "rrtv_ad_getall", "rrtv_watch_v4"):
            expected_uses = 2 if route_name in ("rrtv_tab_home", "rrtv_drama_detail", "rrtv_watch_v4") else 1
            if source.count("requestUrl.includes(" + route_name + ")") != expected_uses:
                raise ValueError("RRTV route matcher/helper-scope count drift: " + route_name)
        home_scope = "if (requestUrl.includes(rrtv_tab_home)) {"
        playback_scope = "if (requestUrl.includes(rrtv_drama_detail) || requestUrl.includes(rrtv_watch_v4)) {"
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
const isSupportedRoute =
  requestUrl.includes("/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX") ||
  requestUrl.includes("/v3plus/index/channel?pageNum=1&position=CHANNEL_MY") ||
  requestUrl.includes("/app/config/h5NativeBar") ||
  requestUrl.includes("/drama/detail?") ||
  requestUrl.includes("/user/personal") ||
  requestUrl.includes("/level/info") ||
  requestUrl.includes("/ad/getAll") ||
  requestUrl.includes("/watch/v4");
if (!isSupportedRoute) {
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
    route_block = """// loon-change: RRTV cached substring route dispatch v1
const rrtv_tab_home = "/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX";
const rrtv_tab_my = "/v3plus/index/channel?pageNum=1&position=CHANNEL_MY";
const rrtv_tab_cfg = "/app/config/h5NativeBar";
const rrtv_drama_detail = "/drama/detail?";
const rrtv_user_info = "/user/personal";
const rrtv_level = "/level/info";
const rrtv_ad_getall = "/ad/getAll";
const rrtv_watch_v4 = "/watch/v4";"""
    source = source[:route_start] + route_block + source[route_end:]
    route_block_end = source.index(route_block) + len(route_block)
    source = source[:route_block_end] + "\n\n" + ROUTE_LOCAL_HELPERS + source[route_block_end:]
    for route_name in ("rrtv_tab_home", "rrtv_tab_my", "rrtv_tab_cfg", "rrtv_drama_detail", "rrtv_user_info", "rrtv_level", "rrtv_ad_getall", "rrtv_watch_v4"):
        old_match = route_name + ".test(magicJS.request.url)"
        if source.count(old_match) != 1:
            raise ValueError("RRTV upstream route matcher changed: " + route_name)
        source = source.replace(old_match, "requestUrl.includes(" + route_name + ")")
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
    if "if (!$response || !$response.body)" not in source:
        raise ValueError("RRTV empty-body guard missing")
    if source.count(EARLY_ROUTE_MARKER) != 1 or source.count("if (!isSupportedRoute)") != 1:
        raise ValueError("RRTV pre-runtime route guard missing")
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
