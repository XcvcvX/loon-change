#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reapply reviewed low-allocation transformations to the consolidated Goofish handler."""
from __future__ import annotations

import argparse
from pathlib import Path

MARKER = "// loon-change: Goofish per-response allocation hot-path optimization v1"
COMPACTION_CHANGE_MARKER = "// loon-change: Goofish compaction changed-result fast path v1"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise ValueError("Goofish %s anchor changed: expected 1, got %d" % (label, count))
    return source.replace(old, new, 1)


def validate_optimized_source(source: str) -> str:
    required = (
        MARKER,
        "// loon-change: Goofish cached route dispatch v1",
        COMPACTION_CHANGE_MARKER,
        "function compactInPlace(items, keep)",
        "if (write !== length) {",
        "items.length = write;",
        "return true;",
        "return false;",
        "if (compactInPlace(items, keep)) modified = true;",
        "const route =",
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
        "const isSupportedPath =",
        "supportedPaths.some(",
        "Object.keys(node)",
        "Object.keys(current)",
        "const keepIndexes = new Set([",
        "const excludedTemplates = new Set([",
        "const adTemplate =",
        "AD_TEMPLATE_RE.test(",
        "const originalLength = items.length;",
        "if (items.length !== originalLength) modified = true;",
    )
    missing = [token for token in required if token not in source]
    stale = [token for token in forbidden if token in source]
    if missing or stale:
        raise ValueError("Goofish optimized source drift; missing=%r forbidden=%r" % (missing, stale))
    return source


def optimize_object_only_traversal_stack(source: str) -> str:
    marker = "// loon-change: Goofish object-only traversal stack v1"
    array_guard = 'if (child !== null && typeof child === "object") stack.push(child);'
    object_guard = '''} else if (child !== null && typeof child === "object") {
          stack.push(child);
        }'''
    object_guard_start = '} else if (child !== null && typeof child === "object") {'

    def validate_stack(value: str) -> str:
        if value.count(marker) != 1:
            raise ValueError("Goofish object-only traversal marker count drift")
        if value.count(array_guard) != 1 or value.count(object_guard_start) != 1:
            raise ValueError("Goofish guarded traversal shape drift")
        remaining = value.replace(array_guard, "").replace(object_guard, "")
        if "stack.push(node[i])" in remaining or "stack.push(child);" in remaining:
            raise ValueError("Goofish primitive traversal stack push remains")
        return value

    if marker in source:
        return validate_stack(source)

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
        source = replace_once(source, object_anchor, object_guard, "object traversal queue")
    elif object_guard not in source:
        raise ValueError("Goofish object traversal queue anchor changed")

    return validate_stack(source)



ROUTE_DISPATCH_MARKER = "// loon-change: Goofish cached route dispatch v1"
ROUTE_DISPATCH = (
    ("/mtop.taobao.idlehome.home.nextfresh", "nextfresh"),
    ("/mtop.taobao.idle.local.home", "localHome"),
    ("/mtop.taobao.idle.home.whale.modulet", "whaleModule"),
    ("/mtop.idle.user.page.my.adapter", "userAdapter"),
    ("/mtop.taobao.idlehome.home.circle.list", "circleList"),
    ("/mtop.taobao.idle.local.nearby.itemdetail.enter", "nearbyDetail"),
    ("/mtop.taobao.idlemtopsearch.search", "search"),
    ("/mtop.taobao.idle.local.flow.plat.section", "flowSection"),
)

def optimize_cached_route_dispatch(source: str) -> str:
    if ROUTE_DISPATCH_MARKER in source:
        if source.count(ROUTE_DISPATCH_MARKER) != 1:
            raise ValueError("Goofish cached route marker count drift")
        for path, name in ROUTE_DISPATCH:
            if 'url.includes("%s") ? "%s"' % (path, name) not in source:
                raise ValueError("Goofish cached route classifier drift: " + name)
            if 'if (url.includes("%s"))' % path in source:
                raise ValueError("Goofish repeated route dispatch scan remains: " + name)
            if 'if (route === "%s")' % name not in source:
                raise ValueError("Goofish cached route dispatch branch missing: " + name)
        if "const isSupportedPath =" in source or "supportedPaths.some(" in source:
            raise ValueError("Goofish legacy supported-path guard remains")
        return source

    old_guard_start = "  const isSupportedPath ="
    old_guard_end = "  if (!isSupportedPath) return $done({});"
    if source.count(old_guard_start) != 1 or source.count(old_guard_end) != 1:
        raise ValueError("Goofish supported-route guard anchor drift")
    start = source.index(old_guard_start)
    end = source.index(old_guard_end, start) + len(old_guard_end)
    classifier = [ROUTE_DISPATCH_MARKER, "  const route ="]
    for index, (path, name) in enumerate(ROUTE_DISPATCH):
        prefix = "    " if index == 0 else "    "
        suffix = " :" if index < len(ROUTE_DISPATCH) - 1 else " :"
        classifier.append(prefix + 'url.includes("%s") ? "%s"' % (path, name) + suffix)
    classifier.append('    "";')
    classifier.append('  if (route === "") return $done({});')
    source = source[:start] + "\n".join(classifier) + source[end:]

    for path, name in ROUTE_DISPATCH:
        old = 'if (url.includes("%s")) {' % path
        new = 'if (route === "%s") {' % name
        if source.count(old) != 1:
            raise ValueError("Goofish route dispatch branch anchor drift: " + name)
        source = source.replace(old, new, 1)

    if source.count(ROUTE_DISPATCH_MARKER) != 1:
        raise ValueError("Goofish cached route dispatch postcondition failed")
    return source


def optimize_compaction_change_signal(source: str) -> str:
    """Return whether compaction changed an array, avoiding no-op length writes and rereads."""
    marker = COMPACTION_CHANGE_MARKER
    helper_start = source.index("  function compactInPlace(items, keep) {") if "  function compactInPlace(items, keep) {" in source else -1
    helper_end = source.index("\n  }", helper_start) + 4 if helper_start >= 0 else -1
    helper = source[helper_start:helper_end] if helper_start >= 0 and helper_end >= 0 else ""

    required = (
        marker,
        "function compactInPlace(items, keep)",
        "if (write !== length) {",
        "items.length = write;",
        "return true;",
        "return false;",
        "if (compactInPlace(items, keep)) modified = true;",
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Goofish compaction change-signal optimized structure drift")
        if "const originalLength = items.length;" in source or \
                "if (items.length !== originalLength) modified = true;" in source:
            raise ValueError("Goofish redundant compaction length read remains")
        if helper.count("items.length = write;") != 1 or "items.length = write;\n    return items;" in helper:
            raise ValueError("Goofish compaction helper must report only actual truncation")
        return source

    old_helper = """  function compactInPlace(items, keep) {
    const length = items.length;
    let write = 0;
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (keep(item, read)) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
    items.length = write;
    return items;
  }"""
    new_helper = """  function compactInPlace(items, keep) {
    const length = items.length;
    let write = 0;
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (keep(item, read)) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
    if (write !== length) {
      items.length = write;
      return true;
    }
    return false;
  }"""
    old_tracked = """  function compactTracked(items, keep) {
    const originalLength = items.length;
    compactInPlace(items, keep);
    if (items.length !== originalLength) modified = true;
    return items;
  }"""
    new_tracked = """  function compactTracked(items, keep) {
    if (compactInPlace(items, keep)) modified = true;
    return items;
  }"""
    if source.count(old_helper) != 1 or source.count(old_tracked) != 1:
        raise ValueError("Goofish compaction helper/tracker source drift")
    source = source.replace(old_helper, new_helper, 1)
    source = source.replace(old_tracked, new_tracked, 1)
    source = source.replace("  function compactInPlace(items, keep) {",
                            marker + "\n  function compactInPlace(items, keep) {", 1)
    return source

def optimize_source(source: str) -> str:
    if MARKER in source:
        if source.count(MARKER) != 1:
            raise ValueError("Goofish optimization marker count drift")
        source = optimize_object_only_traversal_stack(optimize_cached_route_dispatch(source))
        return validate_optimized_source(optimize_compaction_change_signal(source))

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
    source = optimize_object_only_traversal_stack(optimize_cached_route_dispatch(MARKER + "\n" + source))
    return validate_optimized_source(optimize_compaction_change_signal(source))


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
