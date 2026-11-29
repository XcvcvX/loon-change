#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reapply reviewed low-allocation transformations to the consolidated Goofish handler."""
from __future__ import annotations

import argparse
from pathlib import Path

MARKER = "// loon-change: Goofish per-response allocation hot-path optimization v1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError("Goofish %s anchor changed: expected 1, got %d" % (label, count))
    return source.replace(old, new, 1)


def validate_optimized_source(source: str) -> str:
    required = (
        MARKER,
        "const isSupportedPath =",
        "let hasKeys = false",
        "for (const key in node)",
        "const stack = [splash];",
        'if (child !== null && typeof child === "object") stack.push(child);',
        "// loon-change: Goofish object-only traversal stack v1",
        'AD_TEMPLATE_NAMES.has(String(templateName || ""))',
        'index === "0" || index === "1" || index === "3"',
        'templateName !== "idlefish_search_card_category_select"',
    )
    forbidden = (
        "const supportedPaths = [",
        "supportedPaths.some(",
        "Object.keys(node)",
        "Object.keys(current)",
        "const keepIndexes = new Set([",
        "const excludedTemplates = new Set([",
        "const adTemplate =",
        "AD_TEMPLATE_RE.test(",
    )
    missing = [token for token in required if token not in source]
    stale = [token for token in forbidden if token in source]
    if missing or stale:
        raise ValueError("Goofish optimized source drift; missing=%r forbidden=%r" % (missing, stale))
    return source


def optimize_object_only_traversal_stack(source: str) -> str:
    marker = "// loon-change: Goofish object-only traversal stack v1"
    array_guard = 'if (child !== null && typeof child === "object") stack.push(child);'
    object_guard = '} else if (child !== null && typeof child === "object") {'

    if marker in source:
        if source.count(marker) != 1:
            raise ValueError("Goofish object-only traversal marker count drift")
        if "stack.push(node[i])" in source:
            raise ValueError("Goofish primitive array traversal push remains")
        if source.count(array_guard) != 2:
            raise ValueError("Goofish guarded traversal push count drift")
        remaining = source.replace(array_guard, "")
        if "stack.push(child);" in remaining:
            raise ValueError("Goofish primitive object traversal push remains")
        return source

    # Mark the optimization even when one half of the guarded traversal was
    # already applied by an older mirror/sync result.
    source = replace_once(
        source,
        "  const stack = [splash];",
        marker + "\n  const stack = [splash];",
        "object-only traversal marker",
    )

    array_anchor = "        for (let i = 0; i < node.length; i++) stack.push(node[i]);"
    if array_anchor in source:
        source = replace_once(
            source,
            array_anchor,
            '''        for (let i = 0; i < node.length; i++) {
          const child = node[i];
          if (child !== null && typeof child === "object") stack.push(child);
        }''',
            "array traversal queue",
        )
    elif "const child = node[i];" not in source or array_guard not in source:
        raise ValueError("Goofish array traversal queue anchor changed")

    object_anchor = '''        } else {
          stack.push(child);
        }'''
    if object_anchor in source:
        source = replace_once(
            source,
            object_anchor,
            '''        } else if (child !== null && typeof child === "object") {
          stack.push(child);
        }''',
            "object traversal queue",
        )
    elif object_guard not in source:
        raise ValueError("Goofish object traversal queue anchor changed")

    if source.count(array_guard) != 2:
        raise ValueError("Goofish guarded traversal push count drift")
    remaining = source.replace(array_guard, "")
    if "stack.push(child);" in remaining or "stack.push(node[i])" in source:
        raise ValueError("Goofish primitive traversal stack push remains")
    return source


def optimize_source(source: str) -> str:
    if MARKER in source:
        if source.count(MARKER) != 1:
            raise ValueError("Goofish optimization marker count drift")
        return validate_optimized_source(optimize_object_only_traversal_stack(source))

    source = replace_once(
        source,
        """  const supportedPaths = [
      "/mtop.taobao.idlehome.home.nextfresh",
      "/mtop.taobao.idle.local.home",
      "/mtop.taobao.idle.home.whale.modulet",
      "/mtop.idle.user.page.my.adapter",
      "/mtop.taobao.idlehome.home.circle.list",
      "/mtop.taobao.idle.local.nearby.itemdetail.enter",
      "/mtop.taobao.idlemtopsearch.search",
      "/mtop.taobao.idle.local.flow.plat.section"
    ];
    if (!supportedPaths.some(path => url.includes(path))) return $done({});""",
        """  const isSupportedPath =
    url.includes("/mtop.taobao.idlehome.home.nextfresh") ||
    url.includes("/mtop.taobao.idle.local.home") ||
    url.includes("/mtop.taobao.idle.home.whale.modulet") ||
    url.includes("/mtop.idle.user.page.my.adapter") ||
    url.includes("/mtop.taobao.idlehome.home.circle.list") ||
    url.includes("/mtop.taobao.idle.local.nearby.itemdetail.enter") ||
    url.includes("/mtop.taobao.idlemtopsearch.search") ||
    url.includes("/mtop.taobao.idle.local.flow.plat.section");
  if (!isSupportedPath) return $done({});""",
        "supported-path array",
    )
    source = replace_once(
        source,
        """      for (const key of Object.keys(node)) {
        if (key === "realTimeAd" && node[key] && typeof node[key] === "object") {
          delete node[key];
          removed++;
        } else {
          stack.push(node[key]);
        }
      }""",
        """      for (const key in node) {
        if (!Object.prototype.hasOwnProperty.call(node, key)) continue;
        const child = node[key];
        if (key === "realTimeAd" && child && typeof child === "object") {
          delete node[key];
          removed++;
        } else {
          stack.push(child);
        }
      }""",
        "splash object traversal",
    )
    source = replace_once(
        source,
        """    const current = holder.rightTagImage;
    if (!current || typeof current !== "object" ||
        Array.isArray(current) || Object.keys(current).length > 0) {""",
        """    const current = holder.rightTagImage;
    let hasKeys = false;
    if (current && typeof current === "object" && !Array.isArray(current)) {
      for (const key in current) {
        if (Object.prototype.hasOwnProperty.call(current, key)) {
          hasKeys = true;
          break;
        }
      }
    }
    if (!current || typeof current !== "object" ||
        Array.isArray(current) || hasKeys) {""",
        "recycle-card key scan",
    )
    source = replace_once(
        source,
        'const AD_TEMPLATE_RE = /^(fish_home_advertise_card_d[34]|fish_local_advertise_card_d4|idlefish_local_feed2_marketing|fish_home_feeds_pager_banner|detail_recommend_ad_card)$/;\n',
        "",
        "unused template regex",
    )
    source = replace_once(
        source,
        """        const excludedTemplates = new Set([
          "fish_home_yunying_card_d3",
          "idlefish_seafood_market",
          "fish_home_chat_room"
        ]);
""",
        "",
        "homepage excluded-template Set",
    )
    source = replace_once(
        source,
        "excludedTemplates.has(templateName) || AD_TEMPLATE_NAMES.has(templateName) ||",
        '(templateName === "fish_home_yunying_card_d3" ||\n'
        '             templateName === "idlefish_seafood_market" ||\n'
        '             templateName === "fish_home_chat_room") || AD_TEMPLATE_NAMES.has(templateName) ||',
        "homepage Set lookup",
    )
    source = replace_once(
        source,
        '        const adTemplate = /^(fish_home_advertise_card_d[34]|fish_local_advertise_card_d4|idlefish_local_feed2_marketing|fish_home_feeds_pager_banner|detail_recommend_ad_card)$/;\n',
        "",
        "unused local template regex",
    )
    source = replace_once(source, '!AD_TEMPLATE_RE.test(templateName || "")',
                          '!AD_TEMPLATE_NAMES.has(String(templateName || ""))', "local-home template matcher")
    source = replace_once(source, '!AD_TEMPLATE_RE.test(dataTemplateName || "")',
                          '!AD_TEMPLATE_NAMES.has(String(dataTemplateName || ""))', "local-home data-template matcher")
    source = replace_once(
        source,
        '''      const keepIndexes = new Set(["0", "1", "3"]);
      compactTracked(data.container.sections, item =>
        item && keepIndexes.has(String(item.index))
      );''',
        '''      compactTracked(data.container.sections, item => {
        const index = item && String(item.index);
        return index === "0" || index === "1" || index === "3";
      });''',
        "user-center index Set",
    )
    source = replace_once(
        source,
        '''      const excludedTemplates = new Set([
        "idlefish_search_card_category_select",
        "idlefish_search_spu_market_publish"
      ]);
''',
        "",
        "search excluded-template Set",
    )
    source = replace_once(
        source,
        "return !excludedTemplates.has(templateName);",
        'return templateName !== "idlefish_search_card_category_select" &&\n'
        '          templateName !== "idlefish_search_spu_market_publish";',
        "search Set lookup",
    )
    return validate_optimized_source(optimize_object_only_traversal_stack(MARKER + "\n" + source))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    args = parser.parse_args()
    path = args.runtime
    result = optimize_source(path.read_text(encoding="utf-8-sig"))
    path.write_text(result, encoding="utf-8")
    print("Applied/verified Goofish allocation fast paths: %s (%d bytes)" % (path, len(result)))


if __name__ == "__main__":
    main()
