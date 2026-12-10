#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reproducibly optimize Zhihu's high-fanout response script."""
import argparse
import re
from pathlib import Path

REMOTE="https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/zhihu.js"
LOCAL="https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/zhihu/zhihu.js"
MARKER="// loon-change: Zhihu response hot-path optimization v1; upstream zirawell/R-Store@"

def once(src,old,new,label):
    count=src.count(old)
    if count!=1: raise ValueError(f"{label}: expected one source match, got {count}")
    return src.replace(old,new,1)

HELPERS=r'''
function compactInPlace(items, keep, onKeep) {
  let write = 0;
  const length = items.length;
  for (let read = 0; read < length; read++) {
    const item = items[read];
    if (keep(item)) {
      if (write !== read) items[write] = item;
      if (onKeep) onKeep(item, write);
      write++;
    }
  }
  // loon-change: Zhihu compaction no-op length write elision v1
  if (write !== length) items.length = write;
  return items;
}
'''

GET_URL_PARAM=r'''function getUrlParamValue(url, queryName) {
  if (typeof url !== "string") return undefined;
  const question = url.indexOf("?");
  if (question < 0) return undefined;
  const queryStart = question + 1;
  const hash = url.indexOf("#", queryStart);
  const queryEnd = hash < 0 ? url.length : hash;
  let value;
  let cursor = queryStart;
  while (cursor <= queryEnd) {
    const ampersand = url.indexOf("&", cursor);
    const partEnd = ampersand < 0 || ampersand > queryEnd ? queryEnd : ampersand;
    const equal = url.indexOf("=", cursor);
    const hasEquals = equal >= cursor && equal < partEnd;
    const keyEnd = hasEquals ? equal : partEnd;
    if (url.slice(cursor, keyEnd) === queryName) {
      value = hasEquals ? url.slice(equal + 1, partEnd) : undefined;
    }
    if (partEnd === queryEnd) break;
    cursor = partEnd + 1;
  }
  return value;
}'''



PRE_PARSE_GUARD_MARKER = "// loon-change: Zhihu pre-parse supported-route guard v1"
PRE_PARSE_GUARD = """// loon-change: Zhihu pre-parse supported-route guard v1
const shouldProcess =
  url.includes("/answers/v2/") ||
  url.includes("/articles/v2/") ||
  url.includes("/api/cloud/config/all") ||
  url.includes("/api/v4/answers") ||
  url.includes("/api/v4/articles") ||
  url.includes("/appcloud2.zhihu.com/v3/config") ||
  url.includes("/bazaar/vip_tab/header") ||
  url.includes("/commercial_api/app_float_layer") ||
  url.includes("/feed/render/tab/config") ||
  url.includes("/moments_v3") ||
  url.includes("/next-bff") ||
  url.includes("/next-data") ||
  url.includes("/next-render") ||
  url.includes("/questions/") ||
  url.includes("/root/tab") ||
  url.includes("/topstory/hot-lists/everyone-seeing") ||
  url.includes("/topstory/hot-lists/total") ||
  url.includes("/topstory/recommend");
if (!shouldProcess) {
  $done({});
} else {"""


def add_preparse_route_guard(source):
    if PRE_PARSE_GUARD_MARKER in source:
        if source.count(PRE_PARSE_GUARD_MARKER) != 1:
            raise ValueError("Zhihu pre-parse route-guard marker/structure drift")
        if "// loon-change: Zhihu cached route dispatch v1" not in source and source.count(PRE_PARSE_GUARD) != 1:
            raise ValueError("Zhihu pre-parse route inventory drift")
        guarded = set(re.findall(r"url\.includes\([\"']([^\"']+)[\"']\)", PRE_PARSE_GUARD))
        actual = set(re.findall(r"url\.includes\([\"']([^\"']+)[\"']\)", source))
        if not actual.issubset(guarded):
            raise ValueError("Zhihu pre-parse route inventory drift")
        return source
    anchor = "let obj = JSON.parse($response.body);"
    if source.count(anchor) != 1:
        raise ValueError("Zhihu pre-parse route-guard insertion anchor drift")
    source = source.replace(anchor, PRE_PARSE_GUARD + "\n" + anchor, 1)
    closing = source.rfind("}")
    if closing < 0:
        raise ValueError("Zhihu outer response guard closing brace missing")
    return source[:closing] + "}\n" + source[closing:]


def optimize_zhihu_route_dispatch_cache(source):
    """Evaluate each supported Zhihu URL substring once and reuse it for dispatch."""
    marker = "// loon-change: Zhihu cached route dispatch v1"
    routes = (
        ("AnswersV2", "/answers/v2/"), ("ArticlesV2", "/articles/v2/"),
        ("CloudConfig", "/api/cloud/config/all"), ("ApiV4Answers", "/api/v4/answers"),
        ("ApiV4Articles", "/api/v4/articles"), ("AppCloudConfig", "/appcloud2.zhihu.com/v3/config"),
        ("VipTabHeader", "/bazaar/vip_tab/header"), ("CommercialFloatLayer", "/commercial_api/app_float_layer"),
        ("FeedTabConfig", "/feed/render/tab/config"), ("MomentsV3", "/moments_v3"),
        ("NextBff", "/next-bff"), ("NextData", "/next-data"), ("NextRender", "/next-render"),
        ("Questions", "/questions/"), ("RootTab", "/root/tab"),
        ("HotEveryone", "/topstory/hot-lists/everyone-seeing"), ("HotTotal", "/topstory/hot-lists/total"),
        ("TopstoryRecommend", "/topstory/recommend"),
    )
    if marker in source:
        if source.count(marker) != 1:
            raise ValueError("Zhihu cached route-dispatch marker drift")
        for name, path in routes:
            declaration = f'const isZhihu{name} = url.includes("{path}");'
            if source.count(declaration) != 1 or source.count(f'url.includes("{path}")') != 1:
                raise ValueError("Zhihu cached route-dispatch inventory drift: " + path)
        return source
    anchor = "const shouldProcess ="
    if source.count(anchor) != 1:
        raise ValueError("Zhihu route-dispatch cache insertion anchor drift")
    for name, path in routes:
        needle = f'url.includes("{path}")'
        if source.count(needle) != 2:
            raise ValueError("Zhihu route-dispatch source inventory drift: " + path)
        source = source.replace(needle, f"isZhihu{name}")
    declarations = "\n".join(
        f'const isZhihu{name} = url.includes("{path}");' for name, path in routes
    )
    source = source.replace(anchor, marker + "\n" + declarations + "\n" + anchor, 1)
    return source



NOOP_LENGTH_WRITE_MARKER = "// loon-change: Zhihu compaction no-op length write elision v1"


def optimize_compaction_noop_length_write(source):
    """Avoid writing an unchanged array length after stable in-place compaction."""
    helper_start = source.find("function compactInPlace(")
    if helper_start < 0:
        raise ValueError("Zhihu compaction helper insertion anchor missing")
    helper_end = source.find("\n}", helper_start)
    if helper_end < 0:
        raise ValueError("Zhihu compaction helper closing brace missing")
    helper_end += 2
    helper = source[helper_start:helper_end]
    marker_present = NOOP_LENGTH_WRITE_MARKER in helper
    expected_length = "  const length = items.length;"
    expected_guard = "  if (write !== length) items.length = write;"
    dirty_guard = "  if (write !== length) {\n    items.length = write;\n    modified = true;\n  }"
    old_loop = "  for (let read = 0, length = items.length; read < length; read++) {"
    new_loop = "  const length = items.length;\n  for (let read = 0; read < length; read++) {"
    old_length_write = "  items.length = write;"
    if marker_present:
        if helper.count(NOOP_LENGTH_WRITE_MARKER) != 1:
            raise ValueError("Zhihu compaction no-op length-write marker/structure drift")
        valid_guard = expected_guard in helper or dirty_guard in helper
        if expected_length in helper and valid_guard and old_loop not in helper:
            return source
        # Migrate the intermediate marker version that scoped the cached length inside the for initializer.
        if helper.count(old_loop) == 1 and valid_guard:
            helper = helper.replace(old_loop, new_loop, 1)
            return source[:helper_start] + helper + source[helper_end:]
        raise ValueError("Zhihu compaction no-op length-write marker/structure drift")
    if helper.count(old_loop) != 1 or helper.count(old_length_write) != 1:
        raise ValueError("Zhihu compaction no-op length-write insertion anchor drift")
    helper = helper.replace(old_loop, new_loop, 1)
    helper = helper.replace(
        old_length_write,
        "  " + NOOP_LENGTH_WRITE_MARKER + "\n" + expected_guard,
        1,
    )
    return source[:helper_start] + helper + source[helper_end:]



LAZY_SERIALIZATION_MARKER = "// loon-change: Zhihu lazy no-op response serialization v1"


def optimize_lazy_noop_response_serialization(source):
    """Track real Zhihu response mutations and skip no-op root serialization."""
    conditional_done = """if (modified) $done({body: JSON.stringify(obj)});
else $done({});"""
    if LAZY_SERIALIZATION_MARKER in source:
        if (source.count(LAZY_SERIALIZATION_MARKER) != 1
                or source.count("let modified = false;") != 1
                or source.count("function setZhihuValue(target, key, value)") != 1
                or source.count(conditional_done) != 1
                or source.count("modified = true;") < 5
                or "$done({body: JSON.stringify(obj)});" in source.replace(conditional_done, "")):
            raise ValueError("Zhihu lazy response serialization marker/structure drift")
        return source

    source = once(
        source,
        "const url = $request.url;",
        """const url = $request.url;

""" + LAZY_SERIALIZATION_MARKER + """
let modified = false;
function setZhihuValue(target, key, value) {
  if (target[key] !== value) {
    target[key] = value;
    modified = true;
  }
}""",
        "Zhihu dirty-state helper",
    )
    source = once(
        source,
        "  if (write !== length) items.length = write;",
        """  if (write !== length) {
    items.length = write;
    modified = true;
  }""",
        "Zhihu compaction dirty flag",
    )
    source = once(
        source,
        "    obj.third_business.related_queries.queries = [];",
        """    obj.third_business.related_queries.queries = [];
    modified = true;""",
        "Zhihu related-query cleanup",
    )
    old_cloud = """          i.configValue.start_time = "3818332800"; // Unix 时间戳 2090-12-31 00:00:00
          i.configValue.end_time = "3818419199"; // Unix 时间戳 2090-12-31 23:59:59
          i.status = false;"""
    new_cloud = """          setZhihuValue(i.configValue, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
          setZhihuValue(i.configValue, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59
          setZhihuValue(i, "status", false);"""
    if source.count(old_cloud) != 2:
        raise ValueError("Zhihu cloud config normalization anchors drift")
    source = source.replace(old_cloud, new_cloud)
    source = once(
        source,
        """  if (obj?.data) {
    delete obj.data;
  }
  if (obj?.paging) {
    delete obj.paging;
  }
} else if (isZhihuApiV4Articles) {""",
        """  if (obj?.data) {
    delete obj.data;
    modified = true;
  }
  if (obj?.paging) {
    delete obj.paging;
    modified = true;
  }
} else if (isZhihuApiV4Articles) {""",
        "Zhihu v4 answer cleanup",
    )
    source = once(
        source,
        """  item.forEach((i) => {
    delete obj[i];
  });""",
        """  item.forEach((i) => {
    if (Object.prototype.hasOwnProperty.call(obj, i)) {
      delete obj[i];
      modified = true;
    }
  });""",
        "Zhihu v4 article cleanup",
    )
    source = once(
        source,
        """          i.start_time = "3818332800"; // Unix 时间戳 2090-12-31 00:00:00
          i.end_time = "3818419199"; // Unix 时间戳 2090-12-31 23:59:59""",
        """          setZhihuValue(i, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
          setZhihuValue(i, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59""",
        "Zhihu app-cloud activity tab",
    )
    source = once(
        source,
        """    if (obj.config?.hp_channel_tab) {
      delete obj.config.hp_channel_tab;
    }""",
        """    if (obj.config?.hp_channel_tab) {
      delete obj.config.hp_channel_tab;
      modified = true;
    }""",
        "Zhihu homepage channel cleanup",
    )
    source = once(
        source,
        """    if (obj.config?.zombie_conf) {
      obj.config.zombie_conf.zombieEnable = false;
    }""",
        """    if (obj.config?.zombie_conf) {
      setZhihuValue(obj.config.zombie_conf, "zombieEnable", false);
    }""",
        "Zhihu zombie config",
    )
    source = once(
        source,
        """    if (obj.config?.gray_mode) {
      obj.config.gray_modeenable = false;
      obj.config.gray_mode.start_time = "3818332800"; // Unix 时间戳 2090-12-31 00:00:00
      obj.config.gray_mode.end_time = "3818419199"; // Unix 时间戳 2090-12-31 23:59:59
    }""",
        """    if (obj.config?.gray_mode) {
      setZhihuValue(obj.config, "gray_modeenable", false);
      setZhihuValue(obj.config.gray_mode, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
      setZhihuValue(obj.config.gray_mode, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59
    }""",
        "Zhihu gray-mode config",
    )
    source = once(
        source,
        """    if (obj.config?.zhcnh_thread_sync) {
      obj.config.zhcnh_thread_sync.LocalDNSSetHostWhiteList = [];
      obj.config.zhcnh_thread_sync.isOpenLocalDNS = "0";
      obj.config.zhcnh_thread_sync.ZHBackUpIP_Switch_Open = "0";
      obj.config.zhcnh_thread_sync.dns_ip_detector_operation_lock = "1";
      obj.config.zhcnh_thread_sync.ZHHTTPSessionManager_setupZHHTTPHeaderField = "1";
    }""",
        """    if (obj.config?.zhcnh_thread_sync) {
      const threadSync = obj.config.zhcnh_thread_sync;
      if (!Array.isArray(threadSync.LocalDNSSetHostWhiteList) || threadSync.LocalDNSSetHostWhiteList.length !== 0) {
        threadSync.LocalDNSSetHostWhiteList = [];
        modified = true;
      }
      setZhihuValue(threadSync, "isOpenLocalDNS", "0");
      setZhihuValue(threadSync, "ZHBackUpIP_Switch_Open", "0");
      setZhihuValue(threadSync, "dns_ip_detector_operation_lock", "1");
      setZhihuValue(threadSync, "ZHHTTPSessionManager_setupZHHTTPHeaderField", "1");
    }""",
        "Zhihu thread-sync config",
    )
    source = once(
        source,
        """    obj.config.zvideo_max_number = 1;
    obj.config.is_show_followguide_alert = false;""",
        """    setZhihuValue(obj.config, "zvideo_max_number", 1);
    setZhihuValue(obj.config, "is_show_followguide_alert", false);""",
        "Zhihu app-cloud scalar config",
    )
    for field in ("activity_banner", "activity_window", "vip_tip"):
        source = once(
            source,
            "    delete obj." + field + ";",
            "    delete obj." + field + ";\n    modified = true;",
            "Zhihu VIP field cleanup: " + field,
        )
    source = once(
        source,
        """  if (obj?.data?.ad_info) {
    delete obj.data.ad_info;
  }
  if (obj?.ad_info) {
    delete obj.ad_info;
  }
  if (obj?.query_info) {
    delete obj.query_info;
  }""",
        """  if (obj?.data?.ad_info) {
    delete obj.data.ad_info;
    modified = true;
  }
  if (obj?.ad_info) {
    delete obj.ad_info;
    modified = true;
  }
  if (obj?.query_info) {
    delete obj.query_info;
    modified = true;
  }""",
        "Zhihu question metadata cleanup",
    )
    source = once(
        source,
        """        if (videoID) {
          i.fields.body.video.id = videoID;
        }""",
        """        if (videoID && i.fields.body.video.id !== videoID) {
          setZhihuValue(i.fields.body.video, "id", videoID);
        }""",
        "Zhihu market-card video ID",
    )
    source = once(
        source,
        """          if (videoID) {
            i.common_card.feed_content.video.id = videoID;
          }""",
        """          if (videoID && i.common_card.feed_content.video.id !== videoID) {
            setZhihuValue(i.common_card.feed_content.video, "id", videoID);
          }""",
        "Zhihu promoted-video ID",
    )
    source = once(
        source,
        """          if (fallbackVideoID !== undefined) {
            i.common_card.feed_content.video.id = fallbackVideoID;
          }""",
        """          if (fallbackVideoID !== undefined && i.common_card.feed_content.video.id !== fallbackVideoID) {
            setZhihuValue(i.common_card.feed_content.video, "id", fallbackVideoID);
          }""",
        "Zhihu fallback video ID",
    )
    source = once(
        source,
        "    }, (item, index) => { item.offset = index + 1; });",
        '    }, (item, index) => { setZhihuValue(item, "offset", index + 1); });',
        "Zhihu recommendation offset",
    )
    source = once(
        source,
        "$done({body: JSON.stringify(obj)});",
        """if (modified) $done({body: JSON.stringify(obj)});
else $done({});""",
        "Zhihu lazy root serialization",
    )
    return source


def optimize_source(src, commit="unknown"):
    if MARKER in src:
        src = add_preparse_route_guard(src)
        src = optimize_zhihu_route_dispatch_cache(src)
        src = optimize_compaction_noop_length_write(src)
        src = optimize_lazy_noop_response_serialization(src)
        if '.split("&")' in src or "fixPos(obj.data)" in src:
            raise ValueError("Zhihu snapshot contains pre-fusion feed traversal")
        return src
    src=once(src,"if (!$response.body) $done({});",
             "if (!$response.body) {\n  $done({});\n} else {","body guard")
    src=once(src,"const url = $request.url;","const url = $request.url;\n"+HELPERS.strip(),"in-place helper")
    transforms=[
      ("obj.config.homepage_feed_tab.tab_infos = obj.config.homepage_feed_tab.tab_infos.filter(",
       "compactInPlace(obj.config.homepage_feed_tab.tab_infos, ","homepage tabs",1),
      ("obj.selected_sections = obj.selected_sections.filter(",
       "compactInPlace(obj.selected_sections, ","selected sections",1),
      ("obj.data = obj.data.filter(","compactInPlace(obj.data, ","data arrays",6),
      ("obj.data.data = obj.data.data.filter(","compactInPlace(obj.data.data, ","nested data arrays",2),
      ("obj.tab_list = obj.tab_list.filter(","compactInPlace(obj.tab_list, ","tab list",1),
    ]
    for old,new,label,expected in transforms:
        count=src.count(old)
        if count!=expected: raise ValueError(f"{label}: expected {expected} matches, got {count}")
        src=src.replace(old,new)
    src=src.replace(
      '!["activity", "live"]?.includes(i?.tab_type)',
      '(i?.tab_type !== "activity" && i?.tab_type !== "live")')
    src=src.replace(
      '!["故事", "活动", "想法"]?.includes(i?.tab_name)',
      '(i?.tab_name !== "故事" && i?.tab_name !== "活动" && i?.tab_name !== "想法")')
    src=once(src,
      'let videoID = getUrlParamValue(item.fields.header.url, "videoID");',
      'let videoID = getUrlParamValue(i.fields.header.url, "videoID");',
      "market card variable")
    src=once(src,
      '} else if (url.includes("/topstory/recommend")) {',
      '''} else if (url.includes("/topstory/recommend")) {
  const fallbackSearch = '"feed_content":{"video":{"id":';
  const fallbackIndex = $response.body.indexOf(fallbackSearch);
  let fallbackVideoID;
  if (fallbackIndex >= 0) {
    const valueStart = fallbackIndex + fallbackSearch.length;
    const commaIndex = $response.body.indexOf(",", valueStart);
    const valueEnd = commaIndex < 0 ? $response.body.length : commaIndex;
    let trimmedEnd = valueEnd;
    while (trimmedEnd > valueStart && $response.body.charCodeAt(trimmedEnd - 1) === 125) trimmedEnd--;
    fallbackVideoID = $response.body.slice(valueStart, trimmedEnd);
  }''',
      "precompute response fallback video id")
    src=once(src,
      '''          let search = '"feed_content":{"video":{"id":';
          let str = $response.body.substring($response.body.indexOf(search) + search.length);
          let videoID = str.substring(0, str.indexOf(","));
          i.common_card.feed_content.video.id = videoID;''',
      '''          if (fallbackVideoID !== undefined) {
            i.common_card.feed_content.video.id = fallbackVideoID;
          }''',
      "avoid repeated full-body scan")
    src=once(src,
      """function getUrlParamValue(url, queryName) {
  return Object.fromEntries(
      url
          .substring(url.indexOf("?") + 1)
          .split("&")
          .map((pair) => pair.split("="))
  )[queryName];
}""",
      GET_URL_PARAM,
      "allocation-free URL parameter parser")
    src=once(src, "    });\n    fixPos(obj.data);", "    }, (item, index) => { item.offset = index + 1; });", "fuse recommendation offsets into compaction")
    src=once(src, "// 修复offset\nfunction fixPos(arr) {\n  for (let i = 0; i < arr.length; i++) {\n    arr[i].offset = i + 1;\n  }\n}", "", "remove second offset traversal")
    if src.count("function getUrlParamValue(url, queryName) {") != 1:
        raise ValueError("URL parser definition count drift")
    # Close the response-body guard opened near the top of the script.
    src=src.rstrip()+"\n}\n"
    result=add_preparse_route_guard(MARKER+commit+"\n"+src)
    result=optimize_zhihu_route_dispatch_cache(result)
    result=optimize_compaction_noop_length_write(result)
    result=optimize_lazy_noop_response_serialization(result)
    if (result.count("compactInPlace(")-1)!=11:
        raise ValueError("expected all 11 Zhihu filters to use stable in-place compaction")
    if '.split("&")' in result or 'split(",", 1)' in result or "fixPos(obj.data)" in result or "function fixPos(" in result:
        raise ValueError("allocating URL parameter parser remains")
    if "getUrlParamValue(item.fields.header.url" in result:
        raise ValueError("market card undefined variable remains")
    if result.count("fallbackSearch")!=3:
        raise ValueError("fallback response scan was not hoisted exactly once")
    return result


def rewrite_plugin(plugin):
    if LOCAL in plugin:
        if REMOTE in plugin: raise ValueError("mixed local and remote Zhihu script URLs")
        return plugin
    section=None;count=0;out=[]
    for line in plugin.splitlines():
        stripped=line.strip()
        if stripped.startswith("[") and stripped.endswith("]"): section=stripped[1:-1].strip().lower()
        if section=="script" and REMOTE in line:
            count+=line.count(REMOTE)
            line=line.replace(REMOTE,LOCAL)
        out.append(line)
    if count!=8: raise ValueError(f"Zhihu trigger inventory changed: expected 8, got {count}")
    result="\n".join(out)
    if REMOTE in result: raise ValueError("upstream Zhihu URL remains")
    return result+("\n" if plugin.endswith("\n") else "")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source");p.add_argument("--output");p.add_argument("--upstream-commit",default="unknown");p.add_argument("--plugin")
    a=p.parse_args()
    if a.source or a.output:
        if not a.source or not a.output:p.error("--source and --output must be supplied together")
        out=optimize_source(Path(a.source).read_text(encoding="utf-8-sig"),a.upstream_commit)
        Path(a.output).parent.mkdir(parents=True,exist_ok=True)
        Path(a.output).write_text(out,encoding="utf-8")
        print(f"Optimized Zhihu response script: {a.output} ({len(out)} bytes)")
    if a.plugin:
        path=Path(a.plugin)
        path.write_text(rewrite_plugin(path.read_text(encoding="utf-8-sig")),encoding="utf-8")
        print("Routed eight Zhihu response triggers to local optimized script")
    if not(a.source or a.output or a.plugin):p.error("provide source/output and/or plugin")

if __name__=="__main__":main()
