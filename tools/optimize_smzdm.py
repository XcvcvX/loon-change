#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a reproducibly optimized, local SMZDM R-Store response handler."""
from __future__ import annotations

import argparse
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/smzdm.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/smzdm/smzdm.js"
EXPECTED_TRIGGERS = 9
LEGACY_MARKER = "// loon-change: SMZDM in-place compaction and lazy serialization v1; upstream zirawell/R-Store@"
MARKER = "// loon-change: SMZDM in-place compaction and lazy serialization v2; upstream zirawell/R-Store@"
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



def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError(f"SMZDM upstream {label} anchor changed: expected 1, got {count}")
    return source.replace(old, new, 1)



def validate_smzdm_mode_compaction(source: str) -> str:
    required = (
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

def optimize_source(source: str, commit: str = "unknown") -> str:
    if MARKER in source or LEGACY_MARKER in source:
        if source.count(MARKER) + source.count(LEGACY_MARKER) != 1:
            raise ValueError("SMZDM optimization marker count drift")
        if LEGACY_MARKER in source:
            source = source.replace(LEGACY_MARKER, MARKER, 1)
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
        return upgrade_smzdm_mode_compaction(source)

    source = replace_once(source, "if (!$response.body) $done({});",
        "if (!$response.body) {\n    $done({});\n} else {", "empty-body guard")
    source = replace_once(source, "let obj = JSON.parse(body);",
        "let obj = JSON.parse(body);\n" + HELPERS, "JSON parse")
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
        ("delete widget.pic_url;", 'deleteIfPresent(widget, "pic_url");', 1),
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
    return source

def rewrite_plugin(plugin: str) -> str:
    local_count = plugin.count(LOCAL)
    remote_count = plugin.count(REMOTE)
    if local_count and remote_count:
        raise ValueError("mixed local and remote SMZDM script URLs")
    if local_count:
        if local_count != EXPECTED_TRIGGERS:
            raise ValueError("SMZDM local trigger inventory changed: expected %d, got %d" % (EXPECTED_TRIGGERS, local_count))
        return plugin
    if remote_count != EXPECTED_TRIGGERS:
        raise ValueError("SMZDM trigger inventory changed: expected %d, got %d" % (EXPECTED_TRIGGERS, remote_count))
    result = plugin.replace(REMOTE, LOCAL)
    if REMOTE in result or result.count(LOCAL) != EXPECTED_TRIGGERS:
        raise ValueError("SMZDM local trigger migration incomplete")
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
