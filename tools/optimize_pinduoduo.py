#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Collapse overlapping Pinduoduo order response rewrites into one JSON pass."""
import argparse
from pathlib import Path

MARKER = "# loon-change: Pinduoduo order response single-pass JSON cleanup v1"
SHIPPING_RULE = "response if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com\\/order\\/\\d+-\\d+\\/shipping/i then response.json.jq(\"del(.shipping.banner_above_recommend)\")"
ORDER_RULE = "response if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com\\/order\\//i then response.json.delete([\"marketing_banner_vo\", \"shipping.banner_above_recommend\"])"


QUERY_MATCHER_MARKER = "# loon-change: Pinduoduo redundant query matcher consolidation v1"
EXPECTED_REDUNDANT_QUERY_MATCHERS = 7
QUERY_ENDPOINT_MARKER = "# loon-change: Pinduoduo query endpoint matcher alternation consolidation v1"
QUERY_ENDPOINT_PATHS = (
    "/search_hotquery",
    "/api/zaire_biz/chat/resource/get_list_data",
    "/api/caterham/v3/query/new_chat_group",
    "/api/alexa/goods/back_up",
    "/api/caterham/v3/query/personal",
    "/api/caterham/v3/query/my_order_group",
    "/api/caterham/v3/query/likes",
)
QUERY_ENDPOINT_LEGACY_RULES = tuple(
    r"request if ${url} ~= /^https:\/\/api\.pinduoduo\.com" + path.replace("/", r"\/")
    + r"/i then reject_dict(200)"
    for path in QUERY_ENDPOINT_PATHS
)
QUERY_ENDPOINT_PATH_GROUPS = (
    r"\/search_hotquery",
    r"\/api\/(?:zaire_biz\/chat\/resource\/get_list_data|alexa\/goods\/back_up|caterham\/v3\/query\/(?:new_chat_group|personal|my_order_group|likes))",
)
QUERY_ENDPOINT_RULE = (
    r"request if ${url} ~= /^https:\/\/api\.pinduoduo\.com(?:"
    + "|".join(QUERY_ENDPOINT_PATH_GROUPS)
    + r")/i then reject_dict(200)"
)
MRK_MATCHER_MARKER = "# loon-change: Pinduoduo mrk matcher consolidation v1"
MRK_DEDUP_MARKER = "# loon-change: Pinduoduo duplicate mrk matcher removal v1"
MRK_BROAD_RULE = r"request if ${url} ~= /^https:\/\/(?:t-dsp\.pinduoduo\.com\/dspcb\/i\/mrk_|images\.pinduoduo\.com\/(?:mrk|marketing_api)\/)/i then reject(404)"
MRK_NARROW_RULE = r"request if ${url} ~= /^https?:\/\/images\.pinduoduo\.com\/(mrk|marketing_api)\// then reject(404)"


def optimize_order_rules(plugin: str) -> str:
    if MARKER in plugin:
        if (plugin.count(MARKER) != 1
                or plugin.count(SHIPPING_RULE) != 0
                or plugin.count(ORDER_RULE) != 1):
            raise ValueError("Pinduoduo order single-pass marker/structure drift")
        return plugin
    if plugin.count(SHIPPING_RULE) != 1 or plugin.count(ORDER_RULE) != 1:
        raise ValueError("Pinduoduo order response rule inventory changed; refusing optimization")
    plugin = plugin.replace(SHIPPING_RULE + "\n", "", 1)
    plugin = plugin.replace(ORDER_RULE, MARKER + "\n" + ORDER_RULE, 1)
    if (plugin.count(MARKER) != 1 or plugin.count(SHIPPING_RULE) != 0
            or plugin.count(ORDER_RULE) != 1):
        raise ValueError("Pinduoduo order single-pass postcondition failed")
    return plugin


def optimize_redundant_query_matchers(plugin: str) -> str:
    lines = plugin.splitlines()
    narrow_rules = []
    for line in lines:
        if "pinduoduo" not in line or not line.endswith(r"\?/i then reject_dict(200)"):
            continue
        broad = line.replace(r"\?/i then reject_dict(200)", "/i then reject_dict(200)")
        if lines.count(broad) == 1:
            narrow_rules.append(line)
    if QUERY_MATCHER_MARKER in plugin:
        if plugin.count(QUERY_MATCHER_MARKER) != 1 or narrow_rules:
            raise ValueError("Pinduoduo query matcher marker/structure drift")
        return plugin
    if len(narrow_rules) == 0 and all(
            lines.count(rule) == 1 for rule in QUERY_ENDPOINT_LEGACY_RULES):
        # Frozen PDD snapshot: merge already dropped the narrow duplicates
        # covered by the seven broad endpoint matchers.
        broad_rules = list(QUERY_ENDPOINT_LEGACY_RULES)
    elif len(narrow_rules) != EXPECTED_REDUNDANT_QUERY_MATCHERS:
        raise ValueError("Pinduoduo query matcher inventory changed; refusing optimization")
    else:
        broad_rules = []
        for narrow in narrow_rules:
            broad = narrow.replace("\\?/i then reject_dict(200)", "/i then reject_dict(200)")
            if lines.count(broad) != 1:
                raise ValueError("Pinduoduo broad query matcher missing or duplicated")
            broad_rules.append(broad)
    result = []
    first_broad = broad_rules[0]
    for line in lines:
        if line in narrow_rules:
            continue
        if line == first_broad:
            result.append(QUERY_MATCHER_MARKER)
        result.append(line)
    optimized = "\n".join(result) + ("\n" if plugin.endswith("\n") else "")
    if (optimized.count(QUERY_MATCHER_MARKER) != 1
            or any(optimized.count(rule) != 1 for rule in broad_rules)
            or any(rule in optimized for rule in narrow_rules)):
        raise ValueError("Pinduoduo query matcher postcondition failed")
    return optimized



def optimize_query_endpoint_matcher(plugin: str) -> str:
    """Collapse seven equivalent Pinduoduo endpoint rules into one alternation."""
    if QUERY_ENDPOINT_MARKER in plugin:
        required = (
            QUERY_MATCHER_MARKER,
            QUERY_ENDPOINT_MARKER,
            QUERY_ENDPOINT_RULE,
        )
        if (plugin.count(QUERY_ENDPOINT_MARKER) != 1
                or plugin.count(QUERY_ENDPOINT_RULE) != 1
                or any(token not in plugin for token in required)
                or any(plugin.count(rule) != 0 for rule in QUERY_ENDPOINT_LEGACY_RULES)):
            raise ValueError("Pinduoduo query endpoint alternation marker/structure drift")
        if plugin.index(QUERY_ENDPOINT_MARKER) < plugin.index(QUERY_MATCHER_MARKER):
            raise ValueError("Pinduoduo query endpoint marker moved outside its matcher group")
        return plugin

    # The cross-app stage creates this reviewed seven-route inventory.
    # Earlier upstream stages are intentionally left untouched.
    if QUERY_MATCHER_MARKER not in plugin:
        return plugin

    if plugin.count(QUERY_MATCHER_MARKER) != 1:
        raise ValueError("Pinduoduo query endpoint group marker is duplicated")
    if any(plugin.count(rule) != 1 for rule in QUERY_ENDPOINT_LEGACY_RULES):
        raise ValueError("Pinduoduo query endpoint inventory changed; refusing consolidation")

    lines = plugin.splitlines()
    legacy_set = set(QUERY_ENDPOINT_LEGACY_RULES)
    first_index = min(index for index, line in enumerate(lines) if line in legacy_set)
    optimized_lines = []
    for index, line in enumerate(lines):
        if index == first_index:
            optimized_lines.append(QUERY_ENDPOINT_MARKER)
            optimized_lines.append(QUERY_ENDPOINT_RULE)
        if line not in legacy_set:
            optimized_lines.append(line)
    result = "\n".join(optimized_lines) + ("\n" if plugin.endswith("\n") else "")
    if (result.count(QUERY_ENDPOINT_MARKER) != 1
            or result.count(QUERY_ENDPOINT_RULE) != 1
            or any(result.count(rule) != 0 for rule in QUERY_ENDPOINT_LEGACY_RULES)):
        raise ValueError("Pinduoduo query endpoint alternation postcondition failed")
    return result



def optimize_mrk_matcher(plugin: str) -> str:
    if MRK_DEDUP_MARKER in plugin:
        if (plugin.count(MRK_DEDUP_MARKER) != 1
                or plugin.count(MRK_MATCHER_MARKER) != 1
                or plugin.count(MRK_BROAD_RULE) != 1
                or MRK_NARROW_RULE in plugin):
            raise ValueError("Pinduoduo mrk duplicate-removal marker/structure drift")
        return plugin
    if MRK_MATCHER_MARKER not in plugin and MRK_BROAD_RULE not in plugin:
        # This tool runs before the cross-app stage creates the canonical matcher.
        return plugin
    if (plugin.count(MRK_MATCHER_MARKER) != 1
            or plugin.count(MRK_BROAD_RULE) != 1
            or plugin.count(MRK_NARROW_RULE) != 1):
        raise ValueError("Pinduoduo mrk matcher inventory changed; refusing optimization")
    result = plugin.replace(MRK_NARROW_RULE + "\n", "", 1)
    result = result.replace(MRK_MATCHER_MARKER + "\n", MRK_MATCHER_MARKER + "\n" + MRK_DEDUP_MARKER + "\n", 1)
    if (result.count(MRK_DEDUP_MARKER) != 1
            or result.count(MRK_MATCHER_MARKER) != 1
            or result.count(MRK_BROAD_RULE) != 1
            or MRK_NARROW_RULE in result):
        raise ValueError("Pinduoduo mrk matcher postcondition failed")
    return result

def optimize_plugin(plugin: str) -> str:
    return optimize_mrk_matcher(optimize_query_endpoint_matcher(
        optimize_redundant_query_matchers(optimize_order_rules(plugin))
    ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    path.write_text(optimize_plugin(path.read_text(encoding="utf-8-sig")), encoding="utf-8")
    print("Pinduoduo order cleanup and seven query endpoints consolidated")


if __name__ == "__main__":
    main()
