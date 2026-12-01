#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a reproducibly optimized, local SMZDM R-Store response handler."""
from __future__ import annotations

import argparse
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/smzdm.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/smzdm/smzdm.js"
EXPECTED_TRIGGERS = 9
ACTIVE_TRIGGERS = 8
EARLIER_LEGACY_MARKER = "// loon-change: SMZDM in-place compaction and lazy serialization v1; upstream zirawell/R-Store@"
LEGACY_MARKER = "// loon-change: SMZDM in-place compaction and lazy serialization v2; upstream zirawell/R-Store@"
MARKER = "// loon-change: SMZDM in-place compaction and lazy serialization v3; upstream zirawell/R-Store@"
SMZDM_MODE_MARKER = "// loon-change: SMZDM callback-free fused array compaction v1"
MODE_HELPER = "// loon-change: SMZDM callback-free fused array compaction v1\nfunction compactSmzdmByMode(items, mode) {\n    const length = items.length;\n    let write = 0;\n    if (mode === \"component\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const type = item.zz_type;\n            if (type === \"circular_banner\" || type === \"fixed_banner\" || type === \"filter\" || type === \"list\") {\n                if (write !== read) items[write] = item;\n                const position = write + 1;\n                if (item.pos !== position) { item.pos = position; modified = true; }\n                write++;\n            }\n        }\n    } else if (mode === \"functions\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const type = item.type;\n            if (type === \"message\") {\n                if (write !== read) items[write] = item;\n                const position = write + 1;\n                if (item.pos !== position) { item.pos = position; modified = true; }\n                write++;\n            }\n        }\n    } else if (mode === \"appHome\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const id = item.id;\n            if (id === \"40\" || id === \"20\") {\n                if (write !== read) items[write] = item;\n                const position = write + 1;\n                if (item.pos !== position) { item.pos = position; modified = true; }\n                write++;\n            }\n        }\n    } else if (mode === \"rankingRows\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const modelType = item.model_type;\n            if (modelType !== \"ads\") {\n                if (write !== read) items[write] = item;\n                write++;\n            }\n        }\n    } else if (mode === \"hotTags\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const position = item.pos;\n            if (position) {\n                if (write !== read) items[write] = item;\n                write++;\n            }\n        }\n    } else if (mode === \"services\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const type = item.type;\n            if (type === \"articel_manage\" || type === \"199794\" || type === \"199796\") {\n                if (write !== read) items[write] = item;\n                const position = write + 1;\n                if (item.pos !== position) { item.pos = position; modified = true; }\n                write++;\n            }\n        }\n    } else if (mode === \"adRows\") {\n        for (let read = 0; read < length; read++) {\n            const item = items[read];\n            const hasAdBanner = item?.hasOwnProperty(\"ad_banner_id\");\n            if (!hasAdBanner) {\n                const ad = item?.ad;\n                if (ad !== \"ad_campaign_id_\" && ad !== \"ad_campaign_name\" && ad !== \"abs_position\") {\n                    if (write !== read) items[write] = item;\n                    write++;\n                }\n            }\n        }\n    } else {\n        return items;\n    }\n    if (write !== length) {\n        items.length = write;\n        modified = true;\n    }\n    return items;\n}"
HELPERS = '''
let modified = false;
''' + MODE_HELPER + '''

function deleteIfPresent(target, key) {
    if (target != null && Object.prototype.hasOwnProperty.call(target, key)) {
        delete target[key];
        modified = true;
    }
}
'''




def remove_shadowed_footer_handler(source: str) -> str:
    marker = '} else if (url.includes("/ajax_app/ajax_get_footer_list")) {'
    count = source.count(marker)
    if count == 0:
        return source
    if count != 1:
        raise ValueError("SMZDM shadowed footer handler inventory changed")
    start = source.index(marker)
    opening = start + len(marker) - 1
    depth = 0
    end = -1
    for index in range(opening, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end < 0:
        raise ValueError("SMZDM shadowed footer handler boundary changed")
    return source[:start] + "}" + source[end + 1:]

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"SMZDM upstream {label} anchor changed: expected 1, got {count}")
    return source.replace(old, new, 1)



def validate_smzdm_mode_compaction(source: str) -> str:
    required = (
        MARKER,
        SMZDM_MODE_MARKER,
        "function compactSmzdmByMode(items, mode)",
        'compactSmzdmByMode(obj.data.component, "component");',
        'compactSmzdmByMode(obj.data.functions, "functions");',
        'compactSmzdmByMode(obj.data, "appHome");',
        'compactSmzdmByMode(obj.data.rows, "rankingRows");',
        'compactSmzdmByMode(obj.data.search_hot.home, "hotTags");',
        'compactSmzdmByMode(obj.data.services, "services");',
        'compactSmzdmByMode(obj.data.rows, "adRows");',
        "const length = items.length;",
        "function deleteIfPresent(target, key)",
    )
    if source.count(SMZDM_MODE_MARKER) != 1 or any(token not in source for token in required):
        raise ValueError("SMZDM callback-free array compaction structure is incomplete")
    if "function compactInPlace(" in source or "compactInPlace(" in source or "fixPos(" in source:
        raise ValueError("SMZDM generic compaction or second position pass remains")
    if "/ajax_app/ajax_get_footer_list" in source:
        raise ValueError("SMZDM shadowed footer response handler remains")
    helper_start = source.index(SMZDM_MODE_MARKER)
    helper_end = source.index("function deleteIfPresent", helper_start)
    helper = source[helper_start:helper_end]
    if helper.count('mode === "') != 7 or helper.count("for (let read = 0; read < length; read++)") != 7:
        raise ValueError("SMZDM specialized mode/loop inventory changed")
    if "=>" in helper or ".includes(" in helper or "keep(" in helper:
        raise ValueError("SMZDM per-item callback or array membership allocation remains")
    if '["ad_campaign_id_", "ad_campaign_name", "abs_position"]?.includes' in source:
        raise ValueError("SMZDM per-row ad allowlist allocation remains")
    return source


def upgrade_smzdm_mode_compaction(source: str) -> str:
    if SMZDM_MODE_MARKER in source:
        return validate_smzdm_mode_compaction(source)
    helper_start = "function compactInPlace(items, keep) {"
    delete_helper = "function deleteIfPresent"
    if source.count(helper_start) != 1 or source.count(delete_helper) != 1:
        raise ValueError("SMZDM legacy compaction helper structure changed")
    start = source.index(helper_start)
    end = source.index(delete_helper, start)
    source = source[:start] + MODE_HELPER + "\n\n" + source[end:]
    fix_start = source.find("const fixPos = (arr) => {")
    if fix_start < 0:
        raise ValueError("SMZDM legacy position helper anchor missing")
    fix_end = source.find("\n};", fix_start)
    if fix_end < 0:
        raise ValueError("SMZDM legacy position helper boundary missing")
    source = source[:fix_start] + source[fix_end + 3:]
    replacements = [
        (r'compactInPlace\(obj\.data\.component,\s*item\s*=>\s*item\.zz_type\s*===\s*"circular_banner"\s*\|\|\s*item\.zz_type\s*===\s*"fixed_banner"\s*\|\|\s*item\.zz_type\s*===\s*"filter"\s*\|\|\s*item\.zz_type\s*===\s*"list"\s*\);\s*fixPos\(obj\.data\.component\);',
         'compactSmzdmByMode(obj.data.component, "component");', "component"),
        (r'compactInPlace\(obj\.data\.functions,\s*item\s*=>\s*item\.type\s*===\s*"message"\s*\);\s*fixPos\(obj\.data\.functions\);',
         'compactSmzdmByMode(obj.data.functions, "functions");', "functions"),
        (r'compactInPlace\(obj\.data,\s*item\s*=>\s*item\.id\s*===\s*"40"\s*\|\|\s*item\.id\s*===\s*"20"\s*\);\s*fixPos\(obj\.data\);',
         'compactSmzdmByMode(obj.data, "appHome");', "app home"),
        (r'compactInPlace\(obj\.data\.rows,\s*item\s*=>\s*item\.model_type\s*!==\s*"ads"\s*\);',
         'compactSmzdmByMode(obj.data.rows, "rankingRows");', "ranking rows"),
        (r'compactInPlace\(obj\.data\.search_hot\.home,\s*item\s*=>\s*item\.pos\s*\);',
         'compactSmzdmByMode(obj.data.search_hot.home, "hotTags");', "hot tags"),
        (r'compactInPlace\(obj\.data\.services,\s*item\s*=>\s*item\.type\s*===\s*"articel_manage"\s*\|\|\s*item\.type\s*===\s*"199794"\s*\|\|\s*item\.type\s*===\s*"199796"\s*\);\s*fixPos\(obj\.data\.services\);',
         'compactSmzdmByMode(obj.data.services, "services");', "services"),
        (r'compactInPlace\(obj\.data\.rows,\s*i\s*=>\s*!\(i\?\.hasOwnProperty\("ad_banner_id"\)\s*\|\|\s*\["ad_campaign_id_",\s*"ad_campaign_name",\s*"abs_position"\]\?\.includes\(i\?\.ad\)\)\s*\);',
         'compactSmzdmByMode(obj.data.rows, "adRows");', "ad rows"),
    ]
    for pattern, replacement, label in replacements:
        source, count = re.subn(pattern, replacement, source, count=1)
        if count != 1:
            raise ValueError("SMZDM legacy %s callsite changed; refusing mode migration" % label)
    return validate_smzdm_mode_compaction(source)

ROUTE_DISPATCH_MARKER = "// loon-change: SMZDM single-pass cached route dispatch v1"
ROUTE_DISPATCH_BLOCK = """// loon-change: SMZDM pre-parse supported-route gate v1
// loon-change: SMZDM single-pass cached route dispatch v1
const isHomepageApi = url.includes("/home") && url.includes("homepage-api");
const route =
    url.includes("/vip") ? "vip" :
    url.includes("/util/update") ? "utilUpdate" :
    url.includes("/util/loading") ? "utilLoading" :
    url.includes("/home/list") ? "homeList" :
    isHomepageApi ? "homepageApi" :
    url.includes("/publish/get_bubble") ? "publishBubble" :
    url.includes("/app/home") ? "appHome" :
    url.includes("/detail_modul/user_related_modul") ? "detailRelated" :
    (url.includes("/ranking_list/articles") || url.includes("/sou/list_v")) ? "ranking" :
    url.includes("/sou/filter/tags/hot_tags") ? "hotTags" : "";
if (route === "" && !isHomepageApi) {
    $done({});
} else {
"""


def add_cached_route_dispatch(source: str) -> str:
    """Classify the SMZDM URL once and reuse the route for pre-parse gating and dispatch."""
    required = (
        ROUTE_DISPATCH_MARKER,
        'const isHomepageApi = url.includes("/home") && url.includes("homepage-api");',
        'url.includes("/vip") ? "vip" :',
        'url.includes("/util/update") ? "utilUpdate" :',
        'url.includes("/util/loading") ? "utilLoading" :',
        'url.includes("/home/list") ? "homeList" :',
        'isHomepageApi ? "homepageApi" :',
        'url.includes("/publish/get_bubble") ? "publishBubble" :',
        'url.includes("/app/home") ? "appHome" :',
        'url.includes("/detail_modul/user_related_modul") ? "detailRelated" :',
        '(url.includes("/ranking_list/articles") || url.includes("/sou/list_v")) ? "ranking" :',
        'url.includes("/sou/filter/tags/hot_tags") ? "hotTags" : "";',
        'if (route === "" && !isHomepageApi)',
        "if (isHomepageApi) {",
        'if (route === "vip") {',
        '} else if (route === "utilUpdate") {',
        '} else if (route === "utilLoading") {',
        '} else if (route === "homeList") {',
        '} else if (route === "homepageApi") {',
        '} else if (route === "publishBubble") {',
        '} else if (route === "appHome") {',
        '} else if (route === "detailRelated") {',
        '} else if (route === "ranking") {',
        '} else if (route === "hotTags") {',
    )
    forbidden = (
        "const isSupportedRoute =",
        "if (!isSupportedRoute)",
        'if (url.includes("/home") && url.includes("homepage-api")) {',
        'if (url.includes("/vip")) {',
        '} else if (url.includes("/util/update")) {',
        '} else if (url.includes("/util/loading")) {',
        '} else if (url.includes("/home/list")) {',
        '} else if (url.includes("/publish/get_bubble")) {',
        '} else if (url.includes("/app/home")) {',
        '} else if (url.includes("/detail_modul/user_related_modul")) {',
        '} else if (url.includes("/ranking_list/articles") || url.includes("/sou/list_v")) {',
        '} else if (url.includes("/sou/filter/tags/hot_tags")) {',
    )
    if ROUTE_DISPATCH_MARKER in source:
        if source.count(ROUTE_DISPATCH_MARKER) != 1:
            raise ValueError("SMZDM cached route-dispatch marker count drift")
        missing = [token for token in required if token not in source]
        present_forbidden = [token for token in forbidden if token in source]
        if missing or present_forbidden:
            raise ValueError(
                "SMZDM cached route-dispatch marker/structure drift: missing=%r forbidden=%r"
                % (missing, present_forbidden)
            )
        return source

    if source.count(ROUTE_GUARD_MARKER) != 1:
        raise ValueError("SMZDM cached route-dispatch guard marker drift")
    marker_index = source.index(ROUTE_GUARD_MARKER)
    parse_index = source.find("let obj = JSON.parse(body);", marker_index)
    if parse_index < 0:
        raise ValueError("SMZDM cached route-dispatch parse boundary drift")
    source = source[:marker_index] + ROUTE_DISPATCH_BLOCK + source[parse_index:]

    replacements = (
        ('if (url.includes("/home") && url.includes("homepage-api")) {', "if (isHomepageApi) {", 1),
        ('} else if (url.includes("/home") && url.includes("homepage-api")) {', '} else if (route === "homepageApi") {', 1),
        ('if (url.includes("/vip")) {', 'if (route === "vip") {', 1),
        ('} else if (url.includes("/util/update")) {', '} else if (route === "utilUpdate") {', 1),
        ('} else if (url.includes("/util/loading")) {', '} else if (route === "utilLoading") {', 1),
        ('} else if (url.includes("/home/list")) {', '} else if (route === "homeList") {', 1),
        ('} else if (url.includes("/publish/get_bubble")) {', '} else if (route === "publishBubble") {', 1),
        ('} else if (url.includes("/app/home")) {', '} else if (route === "appHome") {', 1),
        ('} else if (url.includes("/detail_modul/user_related_modul")) {', '} else if (route === "detailRelated") {', 1),
        ('} else if (url.includes("/ranking_list/articles") || url.includes("/sou/list_v")) {', '} else if (route === "ranking") {', 1),
        ('} else if (url.includes("/sou/filter/tags/hot_tags")) {', '} else if (route === "hotTags") {', 1),
    )
    for old, new, expected_count in replacements:
        count = source.count(old)
        if count != expected_count:
            raise ValueError(
                "SMZDM cached route-dispatch anchor drift: expected %d for %s, found %d"
                % (expected_count, old, count)
            )
        source = source.replace(old, new, expected_count)

    missing = [token for token in required if token not in source]
    present_forbidden = [token for token in forbidden if token in source]
    if missing or present_forbidden:
        raise ValueError(
            "SMZDM cached route-dispatch postcondition failed: missing=%r forbidden=%r"
            % (missing, present_forbidden)
        )
    return source


def optimize_source(source: str, commit: str = "unknown") -> str:
    return add_cached_route_dispatch(add_preparse_route_guard(_BASE_OPTIMIZE_SOURCE(source, commit)))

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
        print("Optimized SMZDM response script: %s (%d bytes)" % (args.output, len(result)))
    if args.plugin:
        path = Path(args.plugin)
        rewritten = rewrite_plugin(path.read_text(encoding="utf-8-sig"))
        path.write_text(rewritten, encoding="utf-8")
        print("Routed all %d SMZDM response triggers to the local optimized handler" % EXPECTED_TRIGGERS)
    if not (args.source or args.output or args.plugin):
        parser.error("provide source/output and/or plugin")


if __name__ == "__main__":
    main()
