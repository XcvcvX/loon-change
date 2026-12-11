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

SMZDM_RECURSIVE_WRITE_MARKER = "// loon-change: SMZDM homepage recursive no-op property-write elision v1"

def optimize_recursive_homepage_property_writes(source: str) -> str:
    """Skip same-value object assignments during recursive homepage cell filtering."""
    marker = SMZDM_RECURSIVE_WRITE_MARKER
    fn_anchor = "    const recursivelyFilterByCellType = (data) => {"
    nl = chr(10)
    old_loop = nl.join((
        "            for (const key in data) {",
        "                data[key] = recursivelyFilterByCellType(data[key]);",
        "            }",
    ))
    new_loop = nl.join((
        "            for (const key in data) {",
        "                const child = data[key];",
        "                const filteredChild = recursivelyFilterByCellType(child);",
        "                if (filteredChild !== child || !Object.prototype.hasOwnProperty.call(data, key)) data[key] = filteredChild;",
        "            }",
    ))
    old_root = "    obj.data = recursivelyFilterByCellType(obj.data);"
    new_root = nl.join((
        '    const hasHomepageData = Object.prototype.hasOwnProperty.call(obj, "data");',
        "    const homepageData = obj.data;",
        "    const filteredHomepageData = recursivelyFilterByCellType(homepageData);",
        "    if (filteredHomepageData !== homepageData || !hasHomepageData) {",
        "        obj.data = filteredHomepageData;",
        "    }",
    ))
    required = (
        marker,
        'const hasHomepageData = Object.prototype.hasOwnProperty.call(obj, "data");',
        "const homepageData = obj.data;",
        "const filteredHomepageData = recursivelyFilterByCellType(homepageData);",
        "if (filteredHomepageData !== homepageData || !hasHomepageData) {",
        "const child = data[key];",
        "const filteredChild = recursivelyFilterByCellType(child);",
        "if (filteredChild !== child || !Object.prototype.hasOwnProperty.call(data, key)) data[key] = filteredChild;",
    )
    forbidden = (
        "data[key] = recursivelyFilterByCellType(data[key]);",
        "obj.data = recursivelyFilterByCellType(obj.data);",
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required) or any(token in source for token in forbidden):
            raise ValueError("SMZDM recursive no-op property-write marker/structure drift")
        return source
    if source.count(fn_anchor) != 1 or source.count(old_loop) != 1 or source.count(old_root) != 1:
        raise ValueError("SMZDM recursive property-write anchor drift; refusing rewrite")
    source = source.replace(fn_anchor, "    " + marker + nl + fn_anchor, 1)
    source = source.replace(old_loop, new_loop, 1)
    source = source.replace(old_root, new_root, 1)
    if any(token not in source for token in required) or any(token in source for token in forbidden):
        raise ValueError("SMZDM recursive no-op property-write postcondition failed")
    return source

def optimize_source(source: str, commit: str = "unknown") -> str:
    previous_markers = (LEGACY_MARKER, EARLIER_LEGACY_MARKER)
    if MARKER in source or any(marker in source for marker in previous_markers):
        marker_count = source.count(MARKER) + sum(source.count(marker) for marker in previous_markers)
        if marker_count != 1:
            raise ValueError("SMZDM optimization marker count drift")
        for marker in previous_markers:
            if marker in source:
                source = source.replace(marker, MARKER, 1)
                break
        source = remove_shadowed_footer_handler(source)
        for forbidden in (".filter(", ".map("):
            if forbidden in source:
                raise ValueError("SMZDM optimized snapshot still allocates through %s" % forbidden)
        required = (
            "if (!$response.body) {",
            "function deleteIfPresent(target, key)",
            "const length = data.length;",
            "if (write !== length) {",
            "if (modified) {",
        )
        if any(token not in source for token in required) or not source.rstrip().endswith("}"):
            raise ValueError("SMZDM optimized snapshot structure drift")
        return optimize_recursive_homepage_property_writes(upgrade_smzdm_mode_compaction(source))

    source = replace_once(source, "if (!$response.body) $done({});",
        "if (!$response.body) {\n    $done({});\n} else {", "empty-body guard")
    source = replace_once(source, "let obj = JSON.parse(body);",
        "let obj = JSON.parse(body);\n" + HELPERS, "JSON parse")
    source = remove_shadowed_footer_handler(source)
    source = replace_once(
        source,
        '''const fixPos = (arr) => {
    for (let i = 0; i < arr.length; i++) {
        arr[i].pos = i + 1;
    }
};''',
        "",
        "fused position normalization",
    )
    source = replace_once(
        source,
        '''    const recursivelyFilterByCellType = (data) => {
        if (Array.isArray(data)) {
            return data.map(item => recursivelyFilterByCellType(item)).filter(Boolean);
        } else if (typeof data === 'object') {
            if (data['cell_type'] === '23008' || data['cell_type'] === '23005' || data['cell_type'] === '23024') {
                return null;
            } else {
                for (const key in data) {
                    data[key] = recursivelyFilterByCellType(data[key]);
                }
                return data;
            }
        }
        return data;
    };''',
        '''    const recursivelyFilterByCellType = (data) => {
        if (Array.isArray(data)) {
            const length = data.length;
            let write = 0;
            for (let read = 0; read < length; read++) {
                const item = recursivelyFilterByCellType(data[read]);
                if (item) {
                    if (write !== read) data[write] = item;
                    write++;
                }
            }
            if (write !== length) {
                data.length = write;
                modified = true;
            }
        } else if (data !== null && typeof data === "object") {
            const cellType = data.cell_type;
            if (cellType === "23008" || cellType === "23005" || cellType === "23024") {
                modified = true;
                return null;
            }
            for (const key in data) {
                data[key] = recursivelyFilterByCellType(data[key]);
            }
        }
        return data;
    };''',
        "recursive cell-type filter",
    )
    replacements = [
        ('''obj.data.component = obj.data.component.filter((item) =>
        item.zz_type === "circular_banner" || item.zz_type === "fixed_banner" || item.zz_type === "filter" || item.zz_type === "list"
    );''',
         'compactSmzdmByMode(obj.data.component, "component");', "homepage component filter"),
        ('obj.data.functions = obj.data.functions.filter((item) => item.type === "message");',
         'compactSmzdmByMode(obj.data.functions, "functions");', "homepage functions filter"),
        ('obj.data = obj.data.filter((item) => item.id === "40" || item.id === "20");',
         'compactSmzdmByMode(obj.data, "appHome");', "app home filter"),
        ('obj.data.rows = obj.data.rows.filter(item => item.model_type !== "ads");',
         'compactSmzdmByMode(obj.data.rows, "rankingRows");', "ranking rows filter"),
        ('obj.data.search_hot.home = obj.data.search_hot.home.filter(item => item.pos);',
         'compactSmzdmByMode(obj.data.search_hot.home, "hotTags");', "hot tags filter"),
        ('obj.data.services = obj.data.services.filter((item) => item.type === "articel_manage" || item.type === "199794" || item.type === "199796");',
         'compactSmzdmByMode(obj.data.services, "services");', "services filter"),
        ('''obj.data.rows = obj.data.rows.filter(
        (i) => !(i?.hasOwnProperty("ad_banner_id") || ["ad_campaign_id_", "ad_campaign_name", "abs_position"]?.includes(i?.ad))
    );''',
         'compactSmzdmByMode(obj.data.rows, "adRows");', "ad rows filter"),
    ]
    for old, new, label in replacements:
        source = replace_once(source, old, new, label)
    # The fresh upstream form still carries the four position-normalization
    # calls after each filtered array. Position writes now occur during compaction.
    position_calls = (
        "    fixPos(obj.data.component);\n",
        "        fixPos(obj.data.functions);\n",
        "        fixPos(obj.data);\n",
        "    fixPos(obj.data.services);\n",
    )
    for call in position_calls:
        source = replace_once(source, call, "", "fused position call removal")
    deletion_replacements = [
        ("delete obj.data.big_banner;", 'deleteIfPresent(obj.data, "big_banner");', 1),
        ("delete obj.data.top_banner;", 'deleteIfPresent(obj.data, "top_banner");', 1),
        ("delete obj.data.yaoqingshaiwu;", 'deleteIfPresent(obj.data, "yaoqingshaiwu");', 1),
        ("delete obj.data.rows;", 'deleteIfPresent(obj.data, "rows");', 1),
        ("delete obj.data.ad_black_list;", 'deleteIfPresent(obj.data, "ad_black_list");', 1),
        ("delete obj.data.operation_float;", 'deleteIfPresent(obj.data, "operation_float");', 1),
        ("delete obj.data.haojia_widget;", 'deleteIfPresent(obj.data, "haojia_widget");', 1),
        ("delete obj.data;", 'deleteIfPresent(obj, "data");', 2),
        ("delete obj.data.banner_v2;", 'deleteIfPresent(obj.data, "banner_v2");', 1),
        ("delete obj.data.super_coupon;", 'deleteIfPresent(obj.data, "super_coupon");', 1),
        ("delete obj.data.tonglan;", 'deleteIfPresent(obj.data, "tonglan");', 1),
        ("delete obj.data.hongbao;", 'deleteIfPresent(obj.data, "hongbao");', 1),
        ("delete obj.data.widget;", 'deleteIfPresent(obj.data, "widget");', 1),
        ("delete obj.data.operation_float_screen;", 'deleteIfPresent(obj.data, "operation_float_screen");', 1),
    ]
    for old, new, expected in deletion_replacements:
        count = source.count(old)
        if count != expected:
            raise ValueError("SMZDM upstream field deletion anchor changed: expected %d, got %d for %s" % (expected, count, old))
        source = source.replace(old, new)
    source = replace_once(
        source,
        """    if (url.includes("/creator_user_center")) {
        obj.data = {};
    } else if (url.includes("/bottom_card_list")) {""",
        """    if (url.includes("/creator_user_center")) {
        if (!obj.data || typeof obj.data !== "object" || Array.isArray(obj.data) || Object.keys(obj.data).length > 0) {
            obj.data = {};
            modified = true;
        }
    } else if (url.includes("/bottom_card_list")) {""",
        "creator center reset",
    )
    source = replace_once(
        source,
        """body = JSON.stringify(obj);
$done({body});""",
        """if (modified) {
    body = JSON.stringify(obj);
    $done({body});
} else {
    $done({});
}
}""",
        "lazy response serialization",
    )
    source = MARKER + commit + "\n" + source
    validate_smzdm_mode_compaction(source)
    return optimize_recursive_homepage_property_writes(source)

def remove_shadowed_footer_trigger(plugin: str) -> tuple[str, int]:
    section = None
    removed = 0
    output = []
    for line in plugin.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip().lower()
        if (
            section == "script"
            and "ajax_get_footer_list" in line
            and "smzdm.js" in line
            and ("script-path=" in line or 'script("' in line)
        ):
            removed += 1
            continue
        output.append(line)
    if removed > 1:
        raise ValueError("SMZDM shadowed footer script trigger inventory changed")
    return "".join(output), removed


def rewrite_plugin(plugin: str) -> str:
    local_count = plugin.count(LOCAL)
    remote_count = plugin.count(REMOTE)
    if local_count and remote_count:
        raise ValueError("mixed local and remote SMZDM script URLs")
    if not local_count and not remote_count:
        return plugin
    if local_count:
        if local_count not in (ACTIVE_TRIGGERS, EXPECTED_TRIGGERS):
            raise ValueError("SMZDM local trigger inventory changed: expected %d active (or %d pre-prune), got %d" % (ACTIVE_TRIGGERS, EXPECTED_TRIGGERS, local_count))
        result = plugin
        expected_removed = 1 if local_count == EXPECTED_TRIGGERS else 0
    else:
        if remote_count != EXPECTED_TRIGGERS:
            raise ValueError("SMZDM trigger inventory changed: expected %d, got %d" % (EXPECTED_TRIGGERS, remote_count))
        result = plugin.replace(REMOTE, LOCAL)
        expected_removed = 1
    result, removed = remove_shadowed_footer_trigger(result)
    if removed != expected_removed:
        raise ValueError("SMZDM shadowed footer script trigger removal mismatch")
    if REMOTE in result or result.count(LOCAL) != ACTIVE_TRIGGERS:
        raise ValueError("SMZDM local trigger migration incomplete")
    return result


ROUTE_GUARD_MARKER = "// loon-change: SMZDM pre-parse supported-route gate v1"
_BASE_OPTIMIZE_SOURCE = optimize_source

def add_preparse_route_guard(source: str) -> str:
    if ROUTE_GUARD_MARKER in source:
        if source.count(ROUTE_GUARD_MARKER) != 1:
            raise ValueError("SMZDM pre-parse route guard marker count drift")
        marker_index = source.index(ROUTE_GUARD_MARKER)
        parse_index = source.find("let obj = JSON.parse(body);", marker_index)
        if parse_index < 0:
            raise ValueError("SMZDM pre-parse route guard order drift")
        gate = source[marker_index:parse_index]
        if "SMZDM single-pass cached route dispatch v1" in gate:
            if 'if (route === "" && !isHomepageApi)' not in gate:
                raise ValueError("SMZDM pre-parse route guard route inventory drift")
            return source
        for token in ('url.includes("/vip")', 'url.includes("/util/update")', 'url.includes("/util/loading")', 'url.includes("/home/list")', 'url.includes("homepage-api")', 'url.includes("/publish/get_bubble")', 'url.includes("/app/home")', 'url.includes("/detail_modul/user_related_modul")', 'url.includes("/ranking_list/articles")', 'url.includes("/sou/list_v")', 'url.includes("/sou/filter/tags/hot_tags")', "if (!isSupportedRoute)"):
            if token not in gate:
                raise ValueError("SMZDM pre-parse route guard route inventory drift")
        return source
    body_anchor = "let body = $response.body;"
    parse_anchor = "let obj = JSON.parse(body);"
    if source.count(body_anchor) != 1 or source.count(parse_anchor) != 1:
        raise ValueError("SMZDM pre-parse route guard parse anchor drift")
    block = """// loon-change: SMZDM pre-parse supported-route gate v1
const isSupportedRoute =
    url.includes("/vip") ||
    url.includes("/util/update") ||
    url.includes("/util/loading") ||
    url.includes("/home/list") ||
    (url.includes("/home") && url.includes("homepage-api")) ||
    url.includes("/publish/get_bubble") ||
    url.includes("/app/home") ||
    url.includes("/detail_modul/user_related_modul") ||
    url.includes("/ranking_list/articles") ||
    url.includes("/sou/list_v") ||
    url.includes("/sou/filter/tags/hot_tags");
if (!isSupportedRoute) {
    $done({});
} else {
"""
    source = source.replace(parse_anchor, block + parse_anchor, 1)
    stripped = source.rstrip()
    if not stripped.endswith("}"):
        raise ValueError("SMZDM pre-parse route guard outer boundary drift")
    return add_preparse_route_guard(stripped + "\n}\n")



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

    homepage_old = 'if (url.includes("/home") && url.includes("homepage-api")) {'
    if source.count(homepage_old) != 2:
        raise ValueError("SMZDM homepage route inventory drift: expected standalone + dispatch checks")
    source = source.replace(homepage_old, "if (isHomepageApi) {", 1)

    replacements = (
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
