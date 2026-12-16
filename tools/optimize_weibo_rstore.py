#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the active R-Store Weibo response script with allocation-free array compaction."""
import argparse
import re
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/weibo.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/weibo/weibo-rstore.js"
MARKER = "// loon-change: R-Store Weibo in-place response compaction v1; upstream zirawell/R-Store@"
LAZY_MARKER = "// loon-change: Weibo feed and comment lazy serialization v1"
SDKAD_LAZY_MARKER = "// loon-change: Weibo SDK ad lazy serialization v1"
GUARD_DECLARATION = "let modified = !url.includes(\"/2/cardlist\") && !url.includes(\"/2/comments/build_comments\");"
EXPECTED = 32

LEGACY_HELPER = """function compactInPlace(items, keep) {
  let write = 0;
  for (let read = 0, length = items.length; read < length; read++) {
    const item = items[read];
    if (keep(item, read)) {
      if (write !== read) items[write] = item;
      write++;
    }
  }
  items.length = write;
  return items;
}"""

HELPER = """function compactInPlace(items, keep) {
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
  if (write !== length) modified = true;
  return items;
}"""


FILTER_REWRITES = [
    (
        r'''obj.elements = obj.elements.filter((i) => i.app_name === "写微博" || i.app_name === "图片" || i.app_name === "视频");''',
        r'''compactInPlace(obj.elements, i => i.app_name === "写微博" || i.app_name === "图片" || i.app_name === "视频");''',
        "publisher list"
    ),
    (
        r'''obj.user_list = obj.user_list.filter((i) => !["活动通知", "闪聊"]?.includes(i?.user?.name));''',
        r'''compactInPlace(obj.user_list, i => !["活动通知", "闪聊"].includes(i?.user?.name));''',
        "direct message list"
    ),
    (
        r'''obj.cards[0].card_group = obj.cards[0].card_group.filter(
            (c) => !(c?.actionlog?.ext?.includes("ads_word") || c?.itemid?.includes("t:51") || c?.itemid?.includes("ads_word"))
        );''',
        r'''compactInPlace(obj.cards[0].card_group, c => !(c?.actionlog?.ext?.includes("ads_word") || c?.itemid?.includes("t:51") || c?.itemid?.includes("ads_word")));''',
        "search card group"
    ),
    (
        r'''obj.cards = obj.cards.filter(
          (i) =>
              !(
                  i.itemid?.includes("feed_-_invite") || // 超话里的好友
                  i.itemid?.includes("infeed_friends_recommend") || // 好友关注
                  i.itemid?.includes("infeed_may_interest_in") || // 你可能感兴趣的超话
                  i.itemid?.includes("infeed_pagemanual3") || // 手动区域3
                  i.itemid?.includes("infeed_weibo_mall") || // 微博小店
                  i?.mblog?.mblogtypename?.includes("广告")
              )
      );''',
        r'''compactInPlace(obj.cards, i => !(
          i.itemid?.includes("feed_-_invite") ||
          i.itemid?.includes("infeed_friends_recommend") ||
          i.itemid?.includes("infeed_may_interest_in") ||
          i.itemid?.includes("infeed_pagemanual3") ||
          i.itemid?.includes("infeed_weibo_mall") ||
          i?.mblog?.mblogtypename?.includes("广告")
        ));''',
        "search cards"
    ),
    (
        r'''obj.card_group = obj.card_group.filter((i) => i?.desc?.includes("你可能感兴趣的超话"));''',
        r'''compactInPlace(obj.card_group, i => i?.desc?.includes("你可能感兴趣的超话"));''',
        "topic card group"
    ),
    (
        r'''item.items = item.items.filter(
                (i) =>
                    i.itemId === "100505_-_album" || // 我的相册
                    i.itemId === "100505_-_like" || // 赞/收藏
                    i.itemId === "100505_-_watchhistory" || // 浏览记录
                    i.itemId === "100505_-_draft" // 草稿箱
                // i.itemId === "100505_-_pay" || // 我的钱包
                // i.itemId === "100505_-_ordercenter" || // 我的订单
                // i.itemId === "100505_-_productcenter" || // 创作中心
                // i.itemId === "100505_-_promote" || // 广告中心
            );''',
        r'''compactInPlace(item.items, i =>
            i.itemId === "100505_-_album" ||
            i.itemId === "100505_-_like" ||
            i.itemId === "100505_-_watchhistory" ||
            i.itemId === "100505_-_draft"
          );''',
        "profile menu"
    ),
    (
        r'''obj.footer.data.menus = obj.footer.data.menus.filter((i) => !/\d+_ai\./?.test(i?.pic));''',
        r'''compactInPlace(obj.footer.data.menus, i => !/\d+_ai\./.test(i?.pic));''',
        "search footer menu"
    ),
    (
        r'''obj.channelInfo.channel_list = obj.channelInfo.channel_list.filter((t) => t.title !== "广场");''',
        r'''compactInPlace(obj.channelInfo.channel_list, t => t.title !== "广场");''',
        "topic channels"
    ),
]

def _regex_start(source, index):
    previous = source[:index].rstrip()
    if not previous:
        return True
    if previous[-1] in "=(:,[!&|?{};":
        return True
    return re.search(r"\b(return|case|throw|yield|await|else|do)\s*$", previous) is not None

def _matching_brace(source, opening):
    depth = 0
    state = "code"
    quote = ""
    escaped = False
    in_class = False
    index = opening
    while index < len(source):
        char = source[index]
        nxt = source[index + 1] if index + 1 < len(source) else ""
        if state == "code":
            if char == "/" and nxt == "/":
                state = "line"
                index += 2
                continue
            if char == "/" and nxt == "*":
                state = "block"
                index += 2
                continue
            if char == "/" and _regex_start(source, index):
                state = "regex"
                escaped = False
                in_class = False
                index += 1
                continue
            if char in ("'", '"', chr(96)):
                state = "string"
                quote = char
                escaped = False
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return index
        elif state == "line":
            if char == "\n":
                state = "code"
        elif state == "block":
            if char == "*" and nxt == "/":
                state = "code"
                index += 2
                continue
        elif state == "string":
            if escaped:
                escaped = False
            elif ord(char) == 92:
                escaped = True
            elif char == quote:
                state = "code"
        elif state == "regex":
            if escaped:
                escaped = False
            elif ord(char) == 92:
                escaped = True
            elif char == "[":
                in_class = True
            elif char == "]":
                in_class = False
            elif char == "/" and not in_class:
                state = "code"
        index += 1
    raise ValueError("unterminated JavaScript loop")

def _transform_one(source, sequence):
    declarations = list(re.finditer(r"let\s+(new[A-Za-z0-9_]*)\s*=\s*\[\s*\]\s*;", source))
    for declaration in reversed(declarations):
        name = declaration.group(1)
        header = re.search(
            r"for\s*\(\s*let\s+([A-Za-z_$][\w$]*)\s+of\s+([^)]+)\)\s*\{",
            source[declaration.end():declaration.end() + 500]
        )
        if not header:
            continue
        iterator = header.group(1)
        source_expr = header.group(2).strip()
        header_start = declaration.end() + header.start()
        opening = declaration.end() + header.end() - 1
        closing = _matching_brace(source, opening)
        body = source[opening + 1:closing]
        if re.search(r"\b" + re.escape(name) + r"\.unshift\s*\(", body):
            continue
        push = re.compile(r"\b" + re.escape(name) + r"\.push\(\s*" + re.escape(iterator) + r"\s*\)\s*;")
        body, pushes = push.subn("__SOURCE__[__WRITE__++] = " + iterator + ";", body)
        if not pushes:
            continue
        assignment = re.search(
            r"(?m)^(?P<indent>[ \t]*)(?P<dest>[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*=\s*" +
            re.escape(name) + r"\s*;",
            source[closing + 1:closing + 1 + 900]
        )
        if not assignment or assignment.group("dest") != source_expr:
            continue

        source_name = "__loonSource%d" % sequence
        write_name = "__loonWrite%d" % sequence
        read_name = "__loonRead%d" % sequence
        length_name = "__loonLength%d" % sequence
        body = body.replace("__SOURCE__", source_name).replace("__WRITE__", write_name)
        line_start = source.rfind("\n", 0, declaration.start()) + 1
        decl_indent = source[line_start:declaration.start()]
        loop_line = source.rfind("\n", 0, header_start) + 1
        loop_indent = source[loop_line:header_start]
        assign_start = closing + 1 + assignment.start()
        assign_end = closing + 1 + assignment.end()
        decl_replacement = (
            "const " + source_name + " = " + source_expr + ";\n" +
            decl_indent + "let " + write_name + " = 0;"
        )
        between = source[declaration.end():header_start]
        header_replacement = (
            "const " + length_name + " = " + source_name + ".length;\n" +
            loop_indent + "for (let " + read_name + " = 0; " + read_name + " < " +
            length_name + "; " + read_name + "++) {\n" + loop_indent + "  let " +
            iterator + " = " + source_name + "[" + read_name + "];"
        )
        assignment_replacement = assignment.group("indent") + source_name + ".length = " + write_name + ";"
        return (
            source[:declaration.start()] + decl_replacement + between +
            header_replacement + body + source[closing:assign_start] +
            assignment_replacement + source[assign_end:]
        ), True
    return source, False

def compact_collecting_loops(source):
    count = 0
    while True:
        source, changed = _transform_one(source, count + 1)
        if not changed:
            break
        count += 1
        if count > 80:
            raise ValueError("unexpectedly large Weibo array-loop inventory")
    if count != EXPECTED:
        raise ValueError("Weibo loop inventory drift: expected %d, transformed %d" % (EXPECTED, count))
    return source

def add_lazy_serialization_guard(source):
    delete_targets = [
        "data.block_card_bg", "data.buttons", "data.cardid", "data.icons",
        "data.mblog_buttons", "data.pic_bg_new", "data.user.avatargj_id",
        "data.user.avatar_extend_info", "data.user.cardid", "data.user.icons",
        "data.user.mbtype", "item.data.comment_bubble",
        "item.data.comment_bullet_screens_message", "item.data.hot_icon",
        "item.data.vip_button", "item.comment_bubble",
        "item.comment_bullet_screens_message", "item.hot_icon", "item.vip_button",
        "item.user.icons", "item.reply_comment.comment_badge",
        "item.page_info.media_info.vote_info", "obj.rootComment.comment_bubble",
    ]
    if COMMENT_DATA_CACHE_MARKER in source:
        delete_targets = [
            target.replace("item.data.", "commentData.") if target.startswith("item.data.") else target
            for target in delete_targets
        ]
    elif "item.data.hot_icon" not in source:
        delete_targets.remove("item.data.hot_icon")

    if REMOVE_AVATAR_USER_CACHE_MARKER in source:
        delete_targets = [
            target.replace("data.user.", "user.") if target.startswith("data.user.") else target
            for target in delete_targets
        ]
    if REPLY_DECORATION_SINGLE_READ_MARKER in source:
        reply_target_map = {
            "item.user.icons": "replyUser.icons",
            "item.reply_comment.comment_badge": "replyComment.comment_badge",
        }
        delete_targets = [reply_target_map.get(target, target) for target in delete_targets]
    if ROOT_COMMENT_BUBBLE_SINGLE_READ_MARKER in source:
        delete_targets = [
            "rootComment.comment_bubble" if target == "obj.rootComment.comment_bubble" else target
            for target in delete_targets
        ]
    if "// loon-change: Weibo vote-info nested reference cache v1" in source:
        delete_targets = [
            "mediaInfo.vote_info" if target == "item.page_info.media_info.vote_info" else target
            for target in delete_targets
        ]

    if LAZY_MARKER in source:
        if GUARD_DECLARATION not in source or '$done(modified ? {body: JSON.stringify(obj)} : {});' not in source:
            raise ValueError('marked Weibo lazy-serialization guard is incomplete')
        inline_loop_markers = re.findall(r'if \(__loonWrite\d+ !== __loonLength\d+\) modified = true;', source)
        guarded_loop_markers = re.findall(
            r'if \(__loonWrite\d+ !== __loonLength\d+\) \{\n[ \t]*__loonSource\d+\.length = __loonWrite\d+;\n[ \t]*modified = true;\n[ \t]*\}',
            source,
        )
        loop_markers = inline_loop_markers + guarded_loop_markers
        allowed_loop_counts = {EXPECTED}
        if TOPIC_GROUP_MARKER in source:
            allowed_loop_counts.add(EXPECTED - 1)
        if len(loop_markers) not in allowed_loop_counts:
            raise ValueError('Weibo lazy-serialization loop inventory drift')
        for target in delete_targets:
            pattern = re.compile(r'(?m)^([ \t]*)modified = true;\n[ \t]*delete ' + re.escape(target) + r';$')
            if not pattern.search(source):
                raise ValueError('Weibo tracked-delete marker missing for ' + target)
        return source

    if GUARD_DECLARATION not in source:
        anchor = 'const url = $request.url;'
        if source.count(anchor) != 1:
            raise ValueError('Weibo URL declaration anchor drift')
        source = source.replace(anchor, anchor + '\n' + GUARD_DECLARATION, 1)
    if LEGACY_HELPER in source:
        source = source.replace(LEGACY_HELPER, HELPER, 1)
    elif HELPER not in source and not any(signature in source for signature in ("function compactWeiboInPlace(items, mode)", "function compactWeiboInPlace(items, mode, knownLength")):
        raise ValueError('Weibo compaction helper anchor drift')

    loop_pattern = re.compile(r'(?m)^([ \t]*)__loonSource(\d+)\.length = __loonWrite\2;$')
    def mark_loop(match):
        index = match.group(2)
        return match.group(0) + '\n' + match.group(1) + 'if (__loonWrite' + index + ' !== __loonLength' + index + ') modified = true;'
    source, loop_count = loop_pattern.subn(mark_loop, source)
    allowed_loop_counts = {EXPECTED}
    if REPLY_COMMENT_NOOP_COMPACTION_MARKER in source:
        allowed_loop_counts.add(EXPECTED - 1)
    if loop_count not in allowed_loop_counts:
        raise ValueError('Weibo compact-loop inventory drift: expected one of %s, got %d' % (sorted(allowed_loop_counts), loop_count))

    for target in delete_targets:
        pattern = re.compile(r'(?m)^([ \t]*)delete ' + re.escape(target) + r';$')
        source, count = pattern.subn(lambda match: match.group(1) + 'modified = true;\n' + match.group(0), source)
        if count != 1:
            raise ValueError('Weibo tracked-delete inventory drift for ' + target)

    final_call = '$done({body: JSON.stringify(obj)});'
    if source.count(final_call) != 1:
        raise ValueError('Weibo common final response anchor drift')
    source = source.replace(final_call, '$done(modified ? {body: JSON.stringify(obj)} : {});', 1)
    first_line_end = source.find('\n')
    if first_line_end < 0:
        raise ValueError('Weibo header marker is missing')
    return source[:first_line_end + 1] + LAZY_MARKER + '\n' + source[first_line_end + 1:]


COMMENT_DATA_CACHE_MARKER = "// loon-change: Weibo comment data reference cache v1"
COMMENT_DATA_CACHE_OLD = "        let item = __loonSource30[__loonRead30];\n        if (item?.data) {\n          if (!isAd(item?.data)) {\n            // 微博伪装评论\n            if (item?.data?.user) {\n              // 头像挂件,关注按钮\n              removeAvatar(item?.data);\n              if ((item.data?.user?.name === \"超话社区\" || item.data?.user?.name === \"微博开新年\" || item.data?.user?.name === \"微博热搜\" || item.data?.user?.name === \"微博视频\")) {\n                continue;\n              }\n            }\n            // 评论气泡\n            if (item?.data?.comment_bubble) {\n              modified = true;\n              delete item.data.comment_bubble;\n            }\n            // 评论弹幕\n            if (item?.data?.comment_bullet_screens_message) {\n              modified = true;\n              delete item.data.comment_bullet_screens_message;\n            }\n            // 热评小图标 弹幕 首评\n            if (item?.data?.hot_icon) {\n              modified = true;\n              delete item.data.hot_icon;\n            }\n            // 会员气泡按钮\n            if (item?.data?.vip_button) {\n              modified = true;\n              delete item.data.vip_button;\n            }\n            // 6为你推荐更多精彩内容 15过滤提示\n            if (item?.type === 6 || item?.type === 15) {\n              continue;\n            }\n            if (item?.adType === \"相关内容\" || item?.adType === \"相关评论\" || item?.adType === \"推荐\") {\n              continue;\n            }\n            __loonSource30[__loonWrite30++] = item;\n          }\n        }"
COMMENT_DATA_CACHE_OLD_UNTRACKED_HOT_ICON = COMMENT_DATA_CACHE_OLD.replace("              modified = true;" + chr(10) + "              delete item.data.hot_icon;", "              delete item.data.hot_icon;")
COMMENT_DATA_CACHE_NEW = "        let item = __loonSource30[__loonRead30];\n        // loon-change: Weibo comment data reference cache v1\n        const commentData = item?.data;\n        if (commentData) {\n          if (!isAd(commentData)) {\n            // 微博伪装评论\n            if (commentData?.user) {\n              // 头像挂件,关注按钮\n              removeAvatar(commentData);\n              if ((commentData.user?.name === \"超话社区\" || commentData.user?.name === \"微博开新年\" || commentData.user?.name === \"微博热搜\" || commentData.user?.name === \"微博视频\")) {\n                continue;\n              }\n            }\n            // 评论气泡\n            if (commentData?.comment_bubble) {\n              modified = true;\n              delete commentData.comment_bubble;\n            }\n            // 评论弹幕\n            if (commentData?.comment_bullet_screens_message) {\n              modified = true;\n              delete commentData.comment_bullet_screens_message;\n            }\n            // 热评小图标 弹幕 首评\n            if (commentData?.hot_icon) {\n              modified = true;\n              delete commentData.hot_icon;\n            }\n            // 会员气泡按钮\n            if (commentData?.vip_button) {\n              modified = true;\n              delete commentData.vip_button;\n            }\n            // 6为你推荐更多精彩内容 15过滤提示\n            if (item?.type === 6 || item?.type === 15) {\n              continue;\n            }\n            if (item?.adType === \"相关内容\" || item?.adType === \"相关评论\" || item?.adType === \"推荐\") {\n              continue;\n            }\n            __loonSource30[__loonWrite30++] = item;\n          }\n        }"

def optimize_comment_data_reference_cache(source):
    if COMMENT_DATA_CACHE_MARKER in source:
        required = (
            COMMENT_DATA_CACHE_MARKER,
            "const commentData = item?.data;",
            "if (!isAd(commentData))",
            "delete commentData.comment_bubble;",
            "delete commentData.comment_bullet_screens_message;",
            "delete commentData.hot_icon;",
            "delete commentData.vip_button;",
        )
        if source.count(COMMENT_DATA_CACHE_MARKER) != 1 or COMMENT_DATA_CACHE_OLD in source or any(token not in source for token in required):
            raise ValueError("Weibo comment data-cache marker/structure drift")
        if COMMENT_USER_CACHE_MARKER in source:
            user_required = (
                "const commentUser = commentData?.user;",
                "removeAvatar(commentData, commentUser);",
                "const commentUserName = commentUser.name;",
            )
            if any(token not in source for token in user_required):
                raise ValueError("Weibo comment data/user-cache composed structure drift")
        else:
            intermediate_user_required = (
                "if (commentData?.user)",
                "removeAvatar(commentData);",
                "commentData.user?.name ===",
            )
            if any(token not in source for token in intermediate_user_required):
                raise ValueError("Weibo comment data-cache intermediate user structure drift")
        return source
    old_block = COMMENT_DATA_CACHE_OLD
    if source.count(old_block) != 1:
        old_block = COMMENT_DATA_CACHE_OLD_UNTRACKED_HOT_ICON
    if source.count(old_block) != 1:
        raise ValueError("Weibo comment data-cache anchor drift")
    source = source.replace(old_block, COMMENT_DATA_CACHE_NEW, 1)
    if source.count(COMMENT_DATA_CACHE_MARKER) != 1:
        raise ValueError("Weibo comment data-cache postcondition failed")
    return source


REMOVE_AVATAR_USER_CACHE_MARKER = "// loon-change: Weibo removeAvatar cached user reference v1"
REMOVE_AVATAR_HELPER_OLD = "function removeAvatar(data) {\n  if (data?.block_card_bg) {\n    modified = true;\n    delete data.block_card_bg;\n  }\n  if (data?.buttons) {\n    modified = true;\n    delete data.buttons;\n  }\n  if (data?.cardid) {\n    modified = true;\n    delete data.cardid;\n  }\n  if (data?.icons) {\n    modified = true;\n    delete data.icons;\n  }\n  if (data?.mblog_buttons) {\n    // 转发按钮图标\n    modified = true;\n    delete data.mblog_buttons;\n  }\n  if (data?.pic_bg_new) {\n    modified = true;\n    delete data.pic_bg_new;\n  }\n  if (data?.user?.avatargj_id) {\n    modified = true;\n    delete data.user.avatargj_id;\n  }\n  if (data?.user?.avatar_extend_info) {\n    modified = true;\n    delete data.user.avatar_extend_info;\n  }\n  if (data?.user?.cardid) {\n    modified = true;\n    delete data.user.cardid;\n  }\n  if (data?.user?.icons) {\n    modified = true;\n    delete data.user.icons;\n  }\n  if (data?.user?.mbtype) {\n    // 会员等级图标\n    modified = true;\n    delete data.user.mbtype;\n  }\n}"
REMOVE_AVATAR_HELPER_NEW = "function removeAvatar(data, user = data?.user) {\n  // loon-change: Weibo removeAvatar cached user reference v1\n  if (data?.block_card_bg) {\n    modified = true;\n    delete data.block_card_bg;\n  }\n  if (data?.buttons) {\n    modified = true;\n    delete data.buttons;\n  }\n  if (data?.cardid) {\n    modified = true;\n    delete data.cardid;\n  }\n  if (data?.icons) {\n    modified = true;\n    delete data.icons;\n  }\n  if (data?.mblog_buttons) {\n    // 转发按钮图标\n    modified = true;\n    delete data.mblog_buttons;\n  }\n  if (data?.pic_bg_new) {\n    modified = true;\n    delete data.pic_bg_new;\n  }\n  if (user?.avatargj_id) {\n    modified = true;\n    delete user.avatargj_id;\n  }\n  if (user?.avatar_extend_info) {\n    modified = true;\n    delete user.avatar_extend_info;\n  }\n  if (user?.cardid) {\n    modified = true;\n    delete user.cardid;\n  }\n  if (user?.icons) {\n    modified = true;\n    delete user.icons;\n  }\n  if (user?.mbtype) {\n    // 会员等级图标\n    modified = true;\n    delete user.mbtype;\n  }\n}"

COMMENT_USER_CACHE_MARKER = "// loon-change: Weibo comment user/name reference cache v1"
COMMENT_USER_CACHE_OLD = "            if (commentData?.user) {\n              // 头像挂件,关注按钮\n              removeAvatar(commentData);\n              if ((commentData.user?.name === \"超话社区\" || commentData.user?.name === \"微博开新年\" || commentData.user?.name === \"微博热搜\" || commentData.user?.name === \"微博视频\")) {\n                continue;\n              }\n            }"
COMMENT_USER_CACHE_NEW = "            // loon-change: Weibo comment user/name reference cache v1\n            const commentUser = commentData?.user;\n            if (commentUser) {\n              // 头像挂件,关注按钮\n              removeAvatar(commentData, commentUser);\n              const commentUserName = commentUser.name;\n              if (commentUserName === \"超话社区\" || commentUserName === \"微博开新年\" || commentUserName === \"微博热搜\" || commentUserName === \"微博视频\") {\n                continue;\n              }\n            }"

def optimize_comment_user_reference_cache(source):
    """Cache each comment's user/name and reuse the user reference in removeAvatar."""
    if REMOVE_AVATAR_USER_CACHE_MARKER in source:
        if (source.count(REMOVE_AVATAR_USER_CACHE_MARKER) != 1 or
                REMOVE_AVATAR_HELPER_OLD in source or
                "function removeAvatar(data, user = data?.user)" not in source or
                "delete user.avatargj_id;" not in source):
            raise ValueError("Weibo removeAvatar user-cache marker/structure drift")
        if REMOVE_AVATAR_PROPERTY_CACHE_MARKER in source and "const avatarGjId = user?.avatargj_id;" not in source:
            raise ValueError("Weibo removeAvatar user-cache avatar field cache drift")
    else:
        if source.count(REMOVE_AVATAR_HELPER_OLD) != 1:
            raise ValueError("Weibo removeAvatar helper anchor drift")
        source = source.replace(REMOVE_AVATAR_HELPER_OLD, REMOVE_AVATAR_HELPER_NEW, 1)

    if COMMENT_USER_CACHE_MARKER in source:
        if source.count(COMMENT_USER_CACHE_MARKER) != 1 or COMMENT_USER_CACHE_OLD in source:
            raise ValueError("Weibo comment user-cache marker/structure drift")
        marker_start = source.index(COMMENT_USER_CACHE_MARKER)
        next_marker = source.find(COMMENT_DECORATION_SINGLE_READ_MARKER, marker_start + len(COMMENT_USER_CACHE_MARKER))
        if next_marker < 0:
            raise ValueError("Weibo comment user-cache following boundary drift")
        comment_user_block = source[marker_start:next_marker]
        required_comment_user = (
            COMMENT_USER_CACHE_MARKER,
            "const commentUser = commentData?.user;",
            "removeAvatar(commentData, commentUser);",
            "const commentUserName = commentUser.name;",
        )
        if any(token not in comment_user_block for token in required_comment_user):
            raise ValueError("Weibo comment user-cache marker/structure drift")
    else:
        if source.count(COMMENT_USER_CACHE_OLD) != 1:
            raise ValueError("Weibo comment user-cache anchor drift")
        source = source.replace(COMMENT_USER_CACHE_OLD, COMMENT_USER_CACHE_NEW, 1)

    if source.count(REMOVE_AVATAR_USER_CACHE_MARKER) != 1 or source.count(COMMENT_USER_CACHE_MARKER) != 1:
        raise ValueError("Weibo comment user-cache postcondition failed")
    return source




PROFILE_TIMELINE_DATA_CACHE_MARKER = "// loon-change: Weibo profile timeline cached nested data v1"

def optimize_profile_timeline_data_cache(source):
    """Cache top-level and nested feed data references in the profile timeline hot loop."""
    start = '} else if (url.includes("/2/profile/container_timeline")) {'
    end = '} else if (url.includes("/2/profile/dealatt") || url.includes("/2/friendships/")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo profile timeline block boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    if PROFILE_TIMELINE_DATA_CACHE_MARKER in block:
        required = ("const itemData = item?.data;", "const iiData = ii?.data;")
        stripped = block.replace(required[0], "").replace(required[1], "")
        if block.count(PROFILE_TIMELINE_DATA_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo profile timeline data-cache marker/structure drift")
        if any(token in stripped for token in ("item?.data", "ii?.data", "ii.data")):
            raise ValueError("Weibo repeated profile timeline data reads remain")
        return source
    item_anchor = "        let item = __loonSource19[__loonRead19];"
    ii_anchor = "                let ii = __loonSource18[__loonRead18];"
    if block.count(item_anchor) != 1 or block.count(ii_anchor) != 1:
        raise ValueError("Weibo profile timeline loop anchors drifted")
    block = block.replace(item_anchor, item_anchor + "\n        const itemData = item?.data;", 1)
    block = block.replace(ii_anchor, ii_anchor + "\n                const iiData = ii?.data;", 1)
    block = block.replace("item?.data", "itemData").replace("ii?.data", "iiData").replace("ii.data", "iiData")
    block = block.replace("const itemData = itemData;", "const itemData = item?.data;")
    block = block.replace("const iiData = iiData;", "const iiData = ii?.data;")
    block = block.replace(start, start + "\n    " + PROFILE_TIMELINE_DATA_CACHE_MARKER, 1)
    stripped = block.replace("const itemData = item?.data;", "").replace("const iiData = ii?.data;", "")
    if any(token in stripped for token in ("item?.data", "ii?.data", "ii.data")):
        raise ValueError("Weibo profile timeline cache postcondition failed")
    return source[:left] + block + source[right:]




PROFILE_TIMELINE_PROPERTY_CACHE_MARKER = "// loon-change: Weibo profile timeline hot-property cache v1"
def optimize_profile_timeline_property_cache(source):
    start = '} else if (url.includes("/2/profile/container_timeline")) {'
    end = '} else if (url.includes("/2/profile/dealatt") || url.includes("/2/friendships/")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo profile property-cache route boundary drift")
    left, right = source.index(start), source.index(end, source.index(start) + len(start))
    block = source[left:right]
    required = (
        PROFILE_TIMELINE_PROPERTY_CACHE_MARKER, "const profileItems = obj?.items;",
        "const profileItemsLength = profileItems?.length || 0;", "const itemCategory = item?.category;",
        "const itemCardType = itemData?.card_type;", "const itemName = itemData?.name;",
        "const itemLeftHint = itemData?.left_hint;", "const groupItems = item?.items;",
        "const groupItemsLength = groupItems?.length || 0;", "const iiCategory = ii?.category;",
        "const iiCardType = iiData?.card_type;", "const itemHeaderData = itemHeader?.data;",
        "const itemTitle = itemData?.title;",
    )
    if PROFILE_TIMELINE_PROPERTY_CACHE_MARKER in block:
        if block.count(PROFILE_TIMELINE_PROPERTY_CACHE_MARKER) != 1 or any(x not in block for x in required):
            raise ValueError("Weibo profile property-cache marker/structure drift")
        stripped = block
        for x in ("const itemData = item?.data;", "const itemCategory = item?.category;",
                  "const itemCardType = itemData?.card_type;", "const itemName = itemData?.name;",
                  "const itemLeftHint = itemData?.left_hint;", "const groupItems = item?.items;",
                  "const iiData = ii?.data;", "const iiCategory = ii?.category;",
                  "const iiCardType = iiData?.card_type;", "const iiRightImage = iiData?.rightImage;",
                  "const iiBackgroundImage = iiData?.backgroundImage;", "const enableCommentGuide = iiData?.enable_comment_guide;",
                  "const itemSource = itemData?.source;", "const itemHeaderData = itemHeader?.data;",
                  "const itemTitle = itemData?.title;"):
            stripped = stripped.replace(x, "")
        if "removeAvatar(iiData);" in block or block.count("removeFeedAd(iiData);") != 1:
            raise ValueError("Weibo profile duplicate avatar-cleanup structure drift")
        if any(x in stripped for x in ("obj?.items?.length", "item?.data", "item?.category",
                  "itemData?.card_type", "itemData?.name", "itemData?.left_hint", "item?.items?.length",
                  "ii?.data", "ii?.category", "iiData?.card_type", "iiData?.rightImage",
                  "iiData?.backgroundImage", "itemData?.source", "itemData?.title?.")):
            raise ValueError("Weibo repeated profile hot-property reads remain")
        return source
    changes = (
      ("    if (obj?.items?.length > 0) {", "    const profileItems = obj?.items;\n    const profileItemsLength = profileItems?.length || 0;\n    if (profileItemsLength > 0) {"),
      ("      const __loonSource19 = obj.items;", "      const __loonSource19 = profileItems;"),
      ("      const __loonLength19 = __loonSource19.length;", "      const __loonLength19 = profileItemsLength;"),
      ("        let item = __loonSource19[__loonRead19];\n        const itemData = item?.data;", "        let item = __loonSource19[__loonRead19];\n        const itemData = item?.data;\n        const itemCategory = item?.category;\n        const itemCardType = itemData?.card_type;\n        const itemName = itemData?.name;\n        const itemLeftHint = itemData?.left_hint;"),
      ("            if (item?.header?.data?.icon) {", "            const itemHeader = item?.header;\n            const itemHeaderData = itemHeader?.data;\n            if (itemHeaderData?.icon) {"),
      ("              delete item.header.data.icon;", "              delete itemHeaderData.icon;"),
      ("            if (item?.itemId?.includes(\"INTEREST_PEOPLE\")) {", "            const itemId = item?.itemId;\n            if (itemId?.includes(\"INTEREST_PEOPLE\")) {"),
      ("            if (item?.profile_type_id === \"weibo_cardpics\") {", "            const profileTypeId = item?.profile_type_id;\n            if (profileTypeId === \"weibo_cardpics\") {"),
      ("            if (item?.items?.length > 0) {", "            const groupItems = item?.items;\n            const groupItemsLength = groupItems?.length || 0;\n            if (groupItemsLength > 0) {"),
      ("              const __loonSource18 = item.items;", "              const __loonSource18 = groupItems;"),
      ("              const __loonLength18 = __loonSource18.length;", "              const __loonLength18 = groupItemsLength;"),
      ("                let ii = __loonSource18[__loonRead18];\n                const iiData = ii?.data;", "                let ii = __loonSource18[__loonRead18];\n                const iiData = ii?.data;\n                const iiCategory = ii?.category;"),
      ("                if (ii?.category === \"feed\") {", "                if (iiCategory === \"feed\") {"),
      ("                } else if (ii?.category === \"card\") {", "                } else if (iiCategory === \"card\") {\n                  const iiCardType = iiData?.card_type;"),
      ("                  if ((iiData?.card_type === 10 || iiData?.card_type === 48 || iiData?.card_type === 176)) {", "                  if ((iiCardType === 10 || iiCardType === 48 || iiCardType === 176)) {"),
      ("                  if (iiData?.rightImage) {", "                  const iiRightImage = iiData?.rightImage;\n                  if (iiRightImage) {"),
      ("                  if (iiData?.backgroundImage) {", "                  const iiBackgroundImage = iiData?.backgroundImage;\n                  if (iiBackgroundImage) {"),
      ("                  if (iiData?.enable_comment_guide) {", "                  const enableCommentGuide = iiData?.enable_comment_guide;\n                  if (enableCommentGuide) {"),
      ("              if (itemData?.source?.includes(\"生日动态\")) {", "              const itemSource = itemData?.source;\n              if (itemSource?.includes(\"生日动态\")) {"),
      ("              if (itemData?.title?.text !== \"热门\" && itemData?.title?.structs?.length > 0) {", "              const itemTitle = itemData?.title;\n              if (itemTitle?.text !== \"热门\" && itemTitle?.structs?.length > 0) {"),
    )
    for old, new in changes:
        if block.count(old) != 1:
            raise ValueError("Weibo profile property-cache anchor drift: " + old[:72])
        block = block.replace(old, new, 1)
    duplicate_avatar = """                  // 头像挂件,关注按钮
                  removeAvatar(iiData);
                  // 信息流推广
                  removeFeedAd(iiData);"""
    compact_avatar = """                  // 信息流推广（removeFeedAd 内部已处理头像挂件与关注按钮）
                  removeFeedAd(iiData);"""
    if block.count(duplicate_avatar) != 1:
        raise ValueError("Weibo profile duplicate avatar-cleanup anchor drift")
    block = block.replace(duplicate_avatar, compact_avatar, 1)
    block = block.replace("item?.data", "itemData").replace("item?.category", "itemCategory")
    block = block.replace("itemData?.card_type", "itemCardType").replace("itemData?.name", "itemName")
    block = block.replace("itemData?.left_hint", "itemLeftHint")
    block = block.replace("ii?.data", "iiData").replace("ii?.category", "iiCategory")
    for old,new in (("const itemData = itemData;","const itemData = item?.data;"),
                    ("const itemCategory = itemCategory;","const itemCategory = item?.category;"),
                    ("const itemCardType = itemCardType;","const itemCardType = itemData?.card_type;"),
                    ("const itemName = itemName;","const itemName = itemData?.name;"),
                    ("const itemLeftHint = itemLeftHint;","const itemLeftHint = itemData?.left_hint;"),
                    ("const iiData = iiData;","const iiData = ii?.data;"),
                    ("const iiCategory = iiCategory;","const iiCategory = ii?.category;")):
        block = block.replace(old, new)
    block = block.replace(start, start + "\n    " + PROFILE_TIMELINE_PROPERTY_CACHE_MARKER, 1)
    if "removeAvatar(iiData);" in block or block.count("removeFeedAd(iiData);") != 1:
        raise ValueError("Weibo profile duplicate avatar-cleanup postcondition failed")
    if any(x not in block for x in required):
        raise ValueError("Weibo profile property-cache postcondition failed")
    stripped = block
    for x in ("const itemData = item?.data;", "const itemCategory = item?.category;",
              "const itemCardType = itemData?.card_type;", "const itemName = itemData?.name;",
              "const itemLeftHint = itemData?.left_hint;", "const groupItems = item?.items;",
              "const iiData = ii?.data;", "const iiCategory = ii?.category;",
              "const iiCardType = iiData?.card_type;", "const iiRightImage = iiData?.rightImage;",
              "const iiBackgroundImage = iiData?.backgroundImage;", "const enableCommentGuide = iiData?.enable_comment_guide;",
              "const itemSource = itemData?.source;", "const itemHeaderData = itemHeader?.data;",
              "const itemTitle = itemData?.title;"):
        stripped = stripped.replace(x, "")
    if any(x in stripped for x in ("obj?.items?.length", "item?.data", "item?.category",
              "itemData?.card_type", "itemData?.name", "itemData?.left_hint", "item?.items?.length",
              "ii?.data", "ii?.category", "iiData?.card_type", "iiData?.rightImage",
              "iiData?.backgroundImage", "itemData?.source", "itemData?.title?.")):
        raise ValueError("Weibo profile property-cache repeated-read postcondition failed")
    return source[:left] + block + source[right:]

def _weibo_helper_block_is_present(source, block):
    """Recognize a helper block both at script scope and inside the JSON branch."""
    indented = chr(10).join("  " + line if line else "" for line in block.splitlines())
    return block in source or indented in source

IS_AD_PROPERTY_CACHE_MARKER = "// loon-change: Weibo shared ad predicate single-read cache v1"
IS_AD_OLD = '''function isAd(data) {
  if (data?.mblogtypename?.includes("广告")) {
    return true;
  }
  if (data?.mblogtypename?.includes("热推")) {
    return true;
  }
  if (data?.promotion?.type?.includes("ad")) {
    return true;
  }
  if (data?.content_auth_info?.content_auth_title?.includes("广告")) {
    return true;
  }
  if (data?.ads_material_info?.is_ads === true) {
    return true;
  }
  return false;
}'''
IS_AD_NEW = '''function isAd(data) {
  // loon-change: Weibo shared ad predicate single-read cache v1
  const mblogTypeName = data?.mblogtypename;
  if (mblogTypeName?.includes("广告")) {
    return true;
  }
  if (mblogTypeName?.includes("热推")) {
    return true;
  }
  const promotion = data?.promotion;
  const promotionType = promotion?.type;
  if (promotionType?.includes("ad")) {
    return true;
  }
  const contentAuthInfo = data?.content_auth_info;
  const contentAuthTitle = contentAuthInfo?.content_auth_title;
  if (contentAuthTitle?.includes("广告")) {
    return true;
  }
  const adsMaterialInfo = data?.ads_material_info;
  const isAds = adsMaterialInfo?.is_ads;
  if (isAds === true) {
    return true;
  }
  return false;
}'''
def optimize_is_ad_property_cache(source):
    if IS_AD_PROPERTY_CACHE_MARKER in source:
        if source.count(IS_AD_PROPERTY_CACHE_MARKER) != 1 or not _weibo_helper_block_is_present(source, IS_AD_NEW):
            raise ValueError("Weibo isAd cache marker/structure drift")
        return source
    if source.count(IS_AD_OLD) != 1:
        raise ValueError("Weibo isAd cache anchor drift")
    source = source.replace(IS_AD_OLD, IS_AD_NEW, 1)
    if source.count(IS_AD_PROPERTY_CACHE_MARKER) != 1:
        raise ValueError("Weibo isAd cache postcondition failed")
    return source




REMOVE_FEED_AD_CACHE_MARKER = "// loon-change: Weibo shared feed cleanup nested reference cache v1"
REMOVE_FEED_AD_OLD = '''function removeFeedAd(item) {
  // 头像挂件,关注按钮
  removeAvatar(item);
  if (item?.retweeted_status) {
    removeAvatar(item?.retweeted_status);
  }
  // 商品橱窗
  if (item?.common_struct) {
    delete item.common_struct;
  }
  // 移除信息流中的热评
  if (item?.comment_summary) {
    delete item.comment_summary;
  }
  // 商品橱窗
  if (item?.semantic_brand_params) {
    delete item.semantic_brand_params;
  }
}'''
REMOVE_FEED_AD_NEW = '''function removeFeedAd(item) {
  // loon-change: Weibo shared feed cleanup nested reference cache v1
  // 头像挂件,关注按钮
  removeAvatar(item);
  const retweetedStatus = item?.retweeted_status;
  if (retweetedStatus) {
    removeAvatar(retweetedStatus);
  }
  // 商品橱窗
  if (item?.common_struct) {
    modified = true;
    delete item.common_struct;
  }
  // 移除信息流中的热评
  if (item?.comment_summary) {
    modified = true;
    delete item.comment_summary;
  }
  // 商品橱窗
  if (item?.semantic_brand_params) {
    modified = true;
    delete item.semantic_brand_params;
  }
}'''
REMOVE_FEED_AD_PREVIOUS_NEW = REMOVE_FEED_AD_NEW.replace("    modified = true;\n", "")

def optimize_shared_feed_cleanup_cache(source):
    if REMOVE_FEED_AD_CACHE_MARKER in source:
        if source.count(REMOVE_FEED_AD_CACHE_MARKER) != 1:
            raise ValueError("Weibo shared feed-cleanup cache marker/structure drift")
        if _weibo_helper_block_is_present(source, REMOVE_FEED_AD_NEW):
            return source
        if not _weibo_helper_block_is_present(source, REMOVE_FEED_AD_PREVIOUS_NEW):
            raise ValueError("Weibo shared feed-cleanup cache marker/structure drift")
        old_indented = chr(10).join("  " + line if line else "" for line in REMOVE_FEED_AD_PREVIOUS_NEW.splitlines())
        new_indented = chr(10).join("  " + line if line else "" for line in REMOVE_FEED_AD_NEW.splitlines())
        if REMOVE_FEED_AD_PREVIOUS_NEW in source:
            source = source.replace(REMOVE_FEED_AD_PREVIOUS_NEW, REMOVE_FEED_AD_NEW, 1)
        elif old_indented in source:
            source = source.replace(old_indented, new_indented, 1)
        else:
            raise ValueError("Weibo shared feed-cleanup cache migration anchor drift")
        if not _weibo_helper_block_is_present(source, REMOVE_FEED_AD_NEW):
            raise ValueError("Weibo shared feed-cleanup cache migration postcondition failed")
        return source
    if source.count(REMOVE_FEED_AD_OLD) != 1:
        raise ValueError("Weibo shared feed-cleanup cache anchor drift")
    source = source.replace(REMOVE_FEED_AD_OLD, REMOVE_FEED_AD_NEW, 1)
    if source.count(REMOVE_FEED_AD_CACHE_MARKER) != 1:
        raise ValueError("Weibo shared feed-cleanup cache postcondition failed")
    return source


CALLBACK_FREE_COMPACTION_MARKER = "// loon-change: Weibo callback-free mode-dispatched compaction v1"
CALLBACK_FREE_COMPACTION_HELPER = "// loon-change: Weibo callback-free mode-dispatched compaction v1\nfunction compactWeiboInPlace(items, mode) {\n  const length = items.length;\n  let write = 0;\n  if (mode === \"publisher\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; if (item.app_name === \"写微博\" || item.app_name === \"图片\" || item.app_name === \"视频\") { if (write !== read) items[write] = item; write++; } }\n  } else if (mode === \"directMessages\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; if (!(item?.user?.name === \"活动通知\" || item?.user?.name === \"闪聊\")) { if (write !== read) items[write] = item; write++; } }\n  } else if (mode === \"pageCardGroup\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; if (item?.actionlog?.ext?.includes(\"ads_word\")) continue; const itemId = item?.itemid; if (!(itemId?.includes(\"t:51\") || itemId?.includes(\"ads_word\"))) { if (write !== read) items[write] = item; write++; } }\n  } else if (mode === \"pageCards\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; const itemId = item.itemid; if (!(itemId?.includes(\"feed_-_invite\") || itemId?.includes(\"infeed_friends_recommend\") || itemId?.includes(\"infeed_may_interest_in\") || itemId?.includes(\"infeed_pagemanual3\") || itemId?.includes(\"infeed_weibo_mall\") || item?.mblog?.mblogtypename?.includes(\"广告\"))) { if (write !== read) items[write] = item; write++; } }\n  } else if (mode === \"topicCardGroup\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; if (item?.desc?.includes(\"你可能感兴趣的超话\")) { if (write !== read) items[write] = item; write++; } }\n  } else if (mode === \"footerMenus\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; if (!/\\d+_ai\\./.test(item?.pic)) { if (write !== read) items[write] = item; write++; } }\n  } else if (mode === \"channelList\") {\n    for (let read = 0; read < length; read++) { const item = items[read]; if (item.title !== \"广场\") { if (write !== read) items[write] = item; write++; } }\n  } else { return items; }\n  if (write !== length) { items.length = write; modified = true; }\n  return items;\n}"

def optimize_callback_free_compaction(source):
    if CALLBACK_FREE_COMPACTION_MARKER in source:
        required = [
            'compactWeiboInPlace(obj.elements, "publisher");',
            'compactWeiboInPlace(obj.user_list, "directMessages");',
            'compactWeiboInPlace(obj.footer.data.menus, "footerMenus");',
            'compactWeiboInPlace(obj.channelInfo.channel_list, "channelList");',
        ]
        if PAGE_ROUTE_ARRAY_CACHE_MARKER in source:
            required.extend((
                'compactWeiboInPlace(pageCardGroup, "pageCardGroup", pageCardGroupLength);',
                'compactWeiboInPlace(pageCards, "pageCards", pageCardsLength);',
                'compactWeiboInPlace(topicCardGroup, "topicCardGroup", topicCardGroupLength);',
            ))
        else:
            required.extend((
                'compactWeiboInPlace(obj.cards[0].card_group, "pageCardGroup");',
                'compactWeiboInPlace(obj.cards, "pageCards");',
                'compactWeiboInPlace(obj.card_group, "topicCardGroup");',
            ))
        if source.count(CALLBACK_FREE_COMPACTION_MARKER) != 1 or any(x not in source for x in required) or not any(signature in source for signature in ("function compactWeiboInPlace(items, mode)", "function compactWeiboInPlace(items, mode, knownLength)")) or "compactInPlace(" in source:
            raise ValueError("Weibo callback-free compaction marker/structure drift")
        return source
    if source.count("function compactInPlace(items, keep)") != 1:
        raise ValueError("Weibo callback-free compaction helper anchor drift")
    source = source.replace(HELPER, CALLBACK_FREE_COMPACTION_HELPER, 1)
    replacements = [["compactInPlace(obj.elements, i => i.app_name === \"写微博\" || i.app_name === \"图片\" || i.app_name === \"视频\");","compactWeiboInPlace(obj.elements, \"publisher\");"],["compactInPlace(obj.user_list, i => !(i?.user?.name === \"活动通知\" || i?.user?.name === \"闪聊\"));","compactWeiboInPlace(obj.user_list, \"directMessages\");"],["compactInPlace(obj.cards[0].card_group, c => {\n          if (c?.actionlog?.ext?.includes(\"ads_word\")) return false;\n          const itemId = c?.itemid;\n          return !(itemId?.includes(\"t:51\") || itemId?.includes(\"ads_word\"));\n        });","compactWeiboInPlace(obj.cards[0].card_group, \"pageCardGroup\");"],["compactInPlace(obj.cards, i => {\n        const itemId = i.itemid;\n        return !(\n          itemId?.includes(\"feed_-_invite\") ||\n          itemId?.includes(\"infeed_friends_recommend\") ||\n          itemId?.includes(\"infeed_may_interest_in\") ||\n          itemId?.includes(\"infeed_pagemanual3\") ||\n          itemId?.includes(\"infeed_weibo_mall\") ||\n          i?.mblog?.mblogtypename?.includes(\"广告\")\n        );\n      });","compactWeiboInPlace(obj.cards, \"pageCards\");"],["compactInPlace(obj.card_group, i => i?.desc?.includes(\"你可能感兴趣的超话\"));","compactWeiboInPlace(obj.card_group, \"topicCardGroup\");"],["compactInPlace(obj.footer.data.menus, i => !/\\d+_ai\\./.test(i?.pic));","compactWeiboInPlace(obj.footer.data.menus, \"footerMenus\");"],["compactInPlace(obj.channelInfo.channel_list, t => t.title !== \"广场\");","compactWeiboInPlace(obj.channelInfo.channel_list, \"channelList\");"]]
    for old, new in replacements:
        if source.count(old) != 1:
            raise ValueError("Weibo callback-free compaction callsite inventory drift")
        source = source.replace(old, new, 1)
    if source.count(CALLBACK_FREE_COMPACTION_MARKER) != 1 or "compactInPlace(" in source:
        raise ValueError("Weibo callback-free compaction postcondition failed")
    return source


CARDLIST_ARRAY_CACHE_MARKER = "// loon-change: Weibo cardlist array references and lengths cached v1"

def optimize_cardlist_array_reference_length_cache(source):
    """Reuse both cardlist array references and their length snapshots."""
    start = '  if (url.includes("/2/cardlist")) {'
    end = '  } else if (url.includes("/2/checkin/show")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo cardlist route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        CARDLIST_ARRAY_CACHE_MARKER,
        "const cardlistCards = obj?.cards;",
        "const cardlistCardsLength = cardlistCards?.length || 0;",
        "if (cardlistCardsLength > 0) {",
        "const __loonSource32 = cardlistCards;",
        "const __loonLength32 = cardlistCardsLength;",
        "const cardGroup = card?.card_group;",
        "const cardGroupLength = cardGroup?.length || 0;",
        "if (cardGroupLength > 0) {",
        "const __loonSource31 = cardGroup;",
        "const __loonLength31 = cardGroupLength;",
    )
    if CARDLIST_ARRAY_CACHE_MARKER in block:
        forbidden = (
            "obj?.cards?.length",
            "const __loonSource32 = obj.cards;",
            "card?.card_group?.length",
            "const __loonSource31 = card.card_group;",
            "const __loonLength32 = __loonSource32.length;",
            "const __loonLength31 = __loonSource31.length;",
        )
        if block.count(CARDLIST_ARRAY_CACHE_MARKER) != 1 or any(token not in block for token in required) or any(token in block for token in forbidden):
            raise ValueError("Weibo cardlist array-cache marker/structure drift")
        block = guard_cardlist_noop_length_writes(block)
        return source[:left] + block + source[right:]

    changes = (
        (
            "  if (url.includes(\"/2/cardlist\")) {\n"
            "    if (obj?.cards?.length > 0) {\n"
            "      const __loonSource32 = obj.cards;\n"
            "      let __loonWrite32 = 0;\n"
            "      const __loonLength32 = __loonSource32.length;",
            "  if (url.includes(\"/2/cardlist\")) {\n"
            "    " + CARDLIST_ARRAY_CACHE_MARKER + "\n"
            "    const cardlistCards = obj?.cards;\n"
            "    const cardlistCardsLength = cardlistCards?.length || 0;\n"
            "    if (cardlistCardsLength > 0) {\n"
            "      const __loonSource32 = cardlistCards;\n"
            "      let __loonWrite32 = 0;\n"
            "      const __loonLength32 = cardlistCardsLength;",
        ),
        (
            "        let card = __loonSource32[__loonRead32];\n"
            "        if (card?.card_group?.length > 0) {\n"
            "          const __loonSource31 = card.card_group;\n"
            "          let __loonWrite31 = 0;\n"
            "          const __loonLength31 = __loonSource31.length;",
            "        let card = __loonSource32[__loonRead32];\n"
            "        const cardGroup = card?.card_group;\n"
            "        const cardGroupLength = cardGroup?.length || 0;\n"
            "        if (cardGroupLength > 0) {\n"
            "          const __loonSource31 = cardGroup;\n"
            "          let __loonWrite31 = 0;\n"
            "          const __loonLength31 = cardGroupLength;",
        ),
    )
    for old, new in changes:
        if block.count(old) != 1:
            raise ValueError("Weibo cardlist array-cache anchor drift: " + old[:80])
        block = block.replace(old, new, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo cardlist array-cache postcondition failed")
    block = guard_cardlist_noop_length_writes(block)
    return source[:left] + block + source[right:]

def guard_cardlist_noop_length_writes(block):
    """Avoid writing array lengths when /2/cardlist filtering removes nothing."""
    for index, indent in ((31, "          "), (32, "      ")):
        assignment = indent + "__loonSource%d.length = __loonWrite%d;" % (index, index)
        guarded = (indent + "if (__loonWrite%d !== __loonLength%d) {\n" % (index, index) +
                   indent + "  __loonSource%d.length = __loonWrite%d;\n" % (index, index) +
                   indent + "  modified = true;\n" + indent + "}")
        legacy_tracking = indent + "if (__loonWrite%d !== __loonLength%d) modified = true;" % (index, index)
        if block.count(assignment) == 1:
            block = block.replace(assignment + "\n" + legacy_tracking, guarded, 1)
        elif block.count(guarded) != 1:
            raise ValueError("Weibo cardlist no-op length-write anchor drift for array %d" % index)
    return block




PAGE_ROUTE_ARRAY_CACHE_MARKER = "// loon-change: Weibo /2/page array references and lengths cached v1"

def optimize_page_route_array_reference_cache(source):
    """Cache /2/page array references and pass length snapshots into compaction."""
    old_helper_pattern = re.compile(
        r"(?m)^([ \t]*)function compactWeiboInPlace\(items, mode\) \{\n\1  const length = items\.length;$"
    )
    new_helper_pattern = re.compile(
        r"(?m)^([ \t]*)function compactWeiboInPlace\(items, mode, knownLength\) \{\n\1  const length = knownLength === undefined \? items\.length : knownLength;$"
    )
    old_matches = list(old_helper_pattern.finditer(source))
    new_matches = list(new_helper_pattern.finditer(source))
    if old_matches:
        if len(old_matches) != 1:
            raise ValueError("Weibo compaction helper length-cache anchor drift")
        match = old_matches[0]
        indent = match.group(1)
        replacement = (
            indent + "function compactWeiboInPlace(items, mode, knownLength) {\n"
            + indent + "  const length = knownLength === undefined ? items.length : knownLength;"
        )
        source = source[:match.start()] + replacement + source[match.end():]
    elif len(new_matches) != 1:
        raise ValueError("Weibo compaction helper length-cache structure drift")

    start = '  } else if (url.includes("/2/page")) {'
    end = '  } else if (url.includes("/2/profile/container_timeline")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo /2/page route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        PAGE_ROUTE_ARRAY_CACHE_MARKER,
        "const pageCards = obj?.cards;",
        "const pageCardsLength = pageCards?.length || 0;",
        "const firstPageCard = pageCards[0];",
        "const pageCardGroup = firstPageCard?.card_group;",
        "const pageCardGroupLength = pageCardGroup?.length || 0;",
        'compactWeiboInPlace(pageCardGroup, "pageCardGroup", pageCardGroupLength);',
        'compactWeiboInPlace(pageCards, "pageCards", pageCardsLength);',
        "const topicCardGroup = obj?.card_group;",
        "const topicCardGroupLength = topicCardGroup?.length || 0;",
        'compactWeiboInPlace(topicCardGroup, "topicCardGroup", topicCardGroupLength);',
    )
    forbidden = ("if (obj?.cards?.length > 0) {", 'compactWeiboInPlace(obj.cards[0].card_group, "pageCardGroup");', "else if (obj?.card_group?.length > 0) {")
    if PAGE_ROUTE_ARRAY_CACHE_MARKER in block:
        missing = [x for x in required if x not in block]
        present_forbidden = [x for x in forbidden if x in block]
        if block.count(PAGE_ROUTE_ARRAY_CACHE_MARKER) != 1 or missing or present_forbidden:
            raise ValueError("Weibo /2/page array-cache marker/structure drift: missing=%r forbidden=%r" % (missing, present_forbidden))
        return source

    comment = "    // 搜索页列表,超话\n"
    if block.count(comment) != 1:
        raise ValueError("Weibo /2/page array-cache insertion anchor drift")
    replacement = (
        comment
        + "    " + PAGE_ROUTE_ARRAY_CACHE_MARKER + "\n"
        + "    const pageCards = obj?.cards;\n"
        + "    const pageCardsLength = pageCards?.length || 0;\n"
        + "    if (pageCardsLength > 0) {\n"
        + "      const firstPageCard = pageCards[0];\n"
        + "      const pageCardGroup = firstPageCard?.card_group;\n"
        + "      const pageCardGroupLength = pageCardGroup?.length || 0;\n"
        + "      if (pageCardGroupLength > 0) {\n"
        + '        compactWeiboInPlace(pageCardGroup, "pageCardGroup", pageCardGroupLength);\n'
        + "      }\n"
        + '      compactWeiboInPlace(pageCards, "pageCards", pageCardsLength);\n'
        + "    } else {\n"
        + "      const topicCardGroup = obj?.card_group;\n"
        + "      const topicCardGroupLength = topicCardGroup?.length || 0;\n"
        + "      if (topicCardGroupLength > 0) {\n"
        + '        compactWeiboInPlace(topicCardGroup, "topicCardGroup", topicCardGroupLength);\n'
        + "      }\n"
        + "    }\n"
    )
    comment_index = block.index(comment)
    block = block[:comment_index] + replacement
    if any(x not in block for x in required) or any(x in block for x in forbidden):
        raise ValueError("Weibo /2/page array-cache postcondition failed")
    return source[:left] + block + source[right:]



CARDLIST_MBLOG_REFERENCE_CACHE_MARKER = "// loon-change: Weibo cardlist mblog reference cache v1"

def optimize_cardlist_mblog_reference_cache(source):
    """Reuse card/group mblog references in the high-frequency /2/cardlist loop."""
    start = '  if (url.includes("/2/cardlist")) {'
    end = '  } else if (url.includes("/2/checkin/show")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo cardlist mblog-cache route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        CARDLIST_MBLOG_REFERENCE_CACHE_MARKER,
        "const groupMblog = group?.mblog;",
        "removeAvatar(groupMblog);",
        "const cardMblog = card?.mblog;",
        "removeAvatar(cardMblog);",
    )
    forbidden = ("if (group?.mblog)", "removeAvatar(group?.mblog)", "if (card?.mblog)", "removeAvatar(card?.mblog)")
    if CARDLIST_MBLOG_REFERENCE_CACHE_MARKER in block:
        if block.count(CARDLIST_MBLOG_REFERENCE_CACHE_MARKER) != 1 or any(token not in block for token in required) or any(token in block for token in forbidden):
            raise ValueError("Weibo cardlist mblog-cache marker/structure drift")
        return source

    group_old = "\n".join((
        "            if (group?.mblog) {",
        "              // 卡片挂件,关注按钮",
        "              removeAvatar(group?.mblog);",
        "            }",
    ))
    group_new = "\n".join((
        "            const groupMblog = group?.mblog;",
        "            if (groupMblog) {",
        "              // 卡片挂件,关注按钮",
        "              removeAvatar(groupMblog);",
        "            }",
    ))
    card_old = "\n".join((
        "          if (card?.mblog) {",
        "            // 卡片挂件,关注按钮",
        "            removeAvatar(card?.mblog);",
        "          }",
    ))
    card_new = "\n".join((
        "          const cardMblog = card?.mblog;",
        "          if (cardMblog) {",
        "            // 卡片挂件,关注按钮",
        "            removeAvatar(cardMblog);",
        "          }",
    ))
    if block.count(group_old) != 1 or block.count(card_old) != 1:
        raise ValueError("Weibo cardlist mblog-cache anchor drift")
    block = block.replace(group_old, group_new, 1)
    block = block.replace(card_old, card_new, 1)
    block = block.replace(CARDLIST_ARRAY_CACHE_MARKER, CARDLIST_ARRAY_CACHE_MARKER + "\n    " + CARDLIST_MBLOG_REFERENCE_CACHE_MARKER, 1)
    if any(token not in block for token in required) or any(token in block for token in forbidden):
        raise ValueError("Weibo cardlist mblog-cache postcondition failed")
    return source[:left] + block + source[right:]

PRE_PARSE_ROUTE_GUARD_MARKER = "// loon-change: Weibo pre-parse supported-route guard v1"

WEIBO_SUPPORTED_ROUTE_PATTERNS = (
    "/2/cardlist",
    "/2/comments/build_comments",
    "/interface/sdk/sdkad.php",
    "/2/checkin/show",
    "/2/client/publisher_list",
    "/2/container/asyn",
    "/2/direct_messages/user_list",
    "/2/flowlist",
    "/2/flowpage",
    "/2/groups/allgroups/v2",
    "/2/messageflow/notice",
    "/2/page",
    "/2/profile/container_timeline",
    "/2/profile/dealatt",
    "/2/friendships/",
    "/2/profile/me",
    "/2/profile/statuses/tab",
    "/2/profile/userinfo",
    "/2/push/active",
    "/2/search/",
    "container_timeline",
    "finder",
    "/2/searchall",
    "/2/statuses/container_timeline_hot",
    "/2/statuses/unread_hot_timeline",
    "/2/statuses/container_timeline?",
    "/2/statuses/container_timeline_unread",
    "/2/statuses/container_timeline_topic",
    "/2/statuses/extend",
    "/2/statuses/show",
    "/2/video/tiny_stream_video_list",
    "/2/!/huati/discovery_home_bottom_channels",
    "/aj/appicon/list",
    "/v1/ad/preload",
    "/v2/ad/preload",
    "/wbapplua/wbpullad.lua",
    "/preload/get_ad",
)
WEIBO_SUPPORTED_ROUTE_REGEX = "(?:" + "|".join(
    re.escape(route).replace("/", r"\/") for route in WEIBO_SUPPORTED_ROUTE_PATTERNS
) + ")"

PRE_PARSE_ROUTE_GUARD = """// loon-change: Weibo pre-parse supported-route guard v1
const shouldProcess = /%s/.test(url);
if (!shouldProcess) { $done({}); } else {""" % WEIBO_SUPPORTED_ROUTE_REGEX

PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER = "// loon-change: Weibo pre-parse route guard scope close v1"


def optimize_preparse_route_guard(source):
    close_marker = PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER
    source_routes = set(re.findall(r"url\.includes\(['\"]([^'\"]+)['\"]\)", source))
    if source_routes != set(WEIBO_SUPPORTED_ROUTE_PATTERNS):
        raise ValueError("Weibo pre-parse route-guard route inventory drift")
    if PRE_PARSE_ROUTE_GUARD_MARKER in source:
        if (source.count(PRE_PARSE_ROUTE_GUARD_MARKER) != 1 or
                source.count(PRE_PARSE_ROUTE_GUARD) != 1 or
                source.count(close_marker) != 1 or
                "if (!shouldProcess) { $done({}); } else {" not in source):
            raise ValueError("Weibo pre-parse route-guard marker/structure drift")
        return source
    anchor = "let body = $response.body;\n"
    helper_anchor = "\n// 判断信息流"
    if source.count(anchor) != 1 or source.count(helper_anchor) != 1:
        raise ValueError("Weibo pre-parse route-guard insertion anchor drift")
    source = source.replace(anchor, anchor + "\n" + PRE_PARSE_ROUTE_GUARD + "\n", 1)
    close = "}\n\n" + close_marker + helper_anchor
    return source.replace(helper_anchor, "\n" + close, 1)

HOT_LOOP_SUBSTRING_MARKER = "// loon-change: Weibo hot-loop literal substring checks v1"
HOT_LOOP_SUBSTRING_REWRITES = (
    ('/infeed_may_interest_in/.test(itemId)', 'itemId?.includes("infeed_may_interest_in")', 1),
    ('/_selfrecomm/.test(flowId)', 'flowId?.includes("_selfrecomm")', 1),
    ('/_chaohua/.test(flowId)', 'flowId?.includes("_chaohua")', 1),
    ('/_img_search_stick/.test(i?.data?.pic)', 'i?.data?.pic?.includes("_img_search_stick")', 1),
    ('/reward_/.test(item?.identifier)', 'item?.identifier?.includes("reward_")', 2),
)


def optimize_hot_loop_substring_checks(source):
    """Replace literal regex tests inside repeated response loops with allocation-free substring checks."""
    if HOT_LOOP_SUBSTRING_MARKER in source:
        if source.count(HOT_LOOP_SUBSTRING_MARKER) != 1:
            raise ValueError("Weibo hot-loop substring marker duplicated")
        if any(old in source for old, _, _ in HOT_LOOP_SUBSTRING_REWRITES):
            raise ValueError("Weibo hot-loop substring marker/structure drift")
        return source
    for old, new, expected in HOT_LOOP_SUBSTRING_REWRITES:
        count = source.count(old)
        if count != expected:
            raise ValueError("Weibo hot-loop substring inventory drift: expected %d for %s, got %d" % (expected, old, count))
        source = source.replace(old, new)
    anchor = '        if (itemId?.includes("infeed_may_interest_in"))'
    if source.count(anchor) != 1:
        raise ValueError("Weibo hot-loop substring marker anchor drift")
    source = source.replace(anchor, "        " + HOT_LOOP_SUBSTRING_MARKER + "\n" + anchor, 1)
    if source.count(HOT_LOOP_SUBSTRING_MARKER) != 1 or any(old in source for old, _, _ in HOT_LOOP_SUBSTRING_REWRITES):
        raise ValueError("Weibo hot-loop substring postcondition failed")
    return source



CHECKIN_LAZY_MARKER = "// loon-change: Weibo checkin lazy serialization v1"


def optimize_checkin_lazy_serialization(source):
    """Skip JSON serialization for check-in responses that need no field changes."""
    if CHECKIN_LAZY_MARKER in source:
        required = (
            CHECKIN_LAZY_MARKER,
            "    modified = false;",
            "      obj.show = 0;",
            "      modified = true;",
            "      obj.show_time = 0;",
        )
        if source.count(CHECKIN_LAZY_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Weibo check-in lazy-serialization marker/structure drift")
        start = source.index(CHECKIN_LAZY_MARKER)
        end = source.index('  } else if (url.includes("/2/client/publisher_list")) {', start)
        block = source[start:end]
        if block.count("modified = false;") != 1 or block.count("modified = true;") != 2:
            raise ValueError("Weibo check-in lazy-serialization marker/structure drift")
        return source
    old = """  } else if (url.includes("/2/checkin/show")) {
    // 首页签到
    if (obj?.show) {
      obj.show = 0;
    }
    if (obj?.show_time) {
      obj.show_time = 0;
    }"""
    new = """  } else if (url.includes("/2/checkin/show")) {
    CHECKIN_LAZY_MARKER
    // 首页签到
    modified = false;
    if (obj?.show) {
      obj.show = 0;
      modified = true;
    }
    if (obj?.show_time) {
      obj.show_time = 0;
      modified = true;
    }""".replace("CHECKIN_LAZY_MARKER", CHECKIN_LAZY_MARKER)
    if source.count(old) != 1:
        raise ValueError("Weibo check-in lazy-serialization anchor drift")
    source = source.replace(old, new, 1)
    if source.count(CHECKIN_LAZY_MARKER) != 1:
        raise ValueError("Weibo check-in lazy-serialization postcondition failed")
    return source


def optimize_sdkad_lazy_serialization(source):
    """Skip response reserialization when the SDK splash-ad payload is already normalized."""
    if SDKAD_LAZY_MARKER in source:
        if source.count(SDKAD_LAZY_MARKER) != 1 or '$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});' not in source:
            raise ValueError("Weibo SDK-ad lazy-serialization marker/structure drift")
        return source
    old = "if (url.includes(\"/interface/sdk/sdkad.php\")) {\n  // 开屏广告\n  let obj = JSON.parse(body.substring(0, body.length - 2));\n  if (obj?.needlocation) {\n    obj.needlocation = false;\n  }\n  if (obj?.show_push_splash_ad) {\n    obj.show_push_splash_ad = false;\n  }\n  if (obj?.background_delay_display_time) {\n    obj.background_delay_display_time = 31536000; // 60 * 60 * 24 * 365 = 31536000\n  }\n  if (obj?.lastAdShow_delay_display_time) {\n    obj.lastAdShow_delay_display_time = 31536000;\n  }\n  if (obj?.realtime_ad_video_stall_time) {\n    obj.realtime_ad_video_stall_time = 0;\n  }\n  if (obj?.realtime_ad_timeout_duration) {\n    obj.realtime_ad_timeout_duration = 0;\n  }\n  if (obj?.ads?.length > 0) {\n    for (let item of obj.ads) {\n      item.displaytime = 0;\n      item.displayintervel = 31536000;\n      item.allowdaydisplaynum = 0;\n      item.begintime = \"2040-01-01 00:00:00\";\n      item.endtime = \"2040-01-01 23:59:59\";\n    }\n  }\n  $done({body: JSON.stringify(obj) + \"OK\"});\n}"
    new = "if (url.includes(\"/interface/sdk/sdkad.php\")) {\n  // loon-change: Weibo SDK ad lazy serialization v1\n  // 开屏广告\n  let obj = JSON.parse(body.substring(0, body.length - 2));\n  let sdkAdModified = false;\n  if (obj?.needlocation && obj.needlocation !== false) {\n    obj.needlocation = false;\n    sdkAdModified = true;\n  }\n  if (obj?.show_push_splash_ad && obj.show_push_splash_ad !== false) {\n    obj.show_push_splash_ad = false;\n    sdkAdModified = true;\n  }\n  if (obj?.background_delay_display_time && obj.background_delay_display_time !== 31536000) {\n    obj.background_delay_display_time = 31536000; // 60 * 60 * 24 * 365 = 31536000\n    sdkAdModified = true;\n  }\n  if (obj?.lastAdShow_delay_display_time && obj.lastAdShow_delay_display_time !== 31536000) {\n    obj.lastAdShow_delay_display_time = 31536000;\n    sdkAdModified = true;\n  }\n  if (obj?.realtime_ad_video_stall_time && obj.realtime_ad_video_stall_time !== 0) {\n    obj.realtime_ad_video_stall_time = 0;\n    sdkAdModified = true;\n  }\n  if (obj?.realtime_ad_timeout_duration && obj.realtime_ad_timeout_duration !== 0) {\n    obj.realtime_ad_timeout_duration = 0;\n    sdkAdModified = true;\n  }\n  if (obj?.ads?.length > 0) {\n    for (let item of obj.ads) {\n      if (item.displaytime !== 0) { item.displaytime = 0; sdkAdModified = true; }\n      if (item.displayintervel !== 31536000) { item.displayintervel = 31536000; sdkAdModified = true; }\n      if (item.allowdaydisplaynum !== 0) { item.allowdaydisplaynum = 0; sdkAdModified = true; }\n      if (item.begintime !== \"2040-01-01 00:00:00\") { item.begintime = \"2040-01-01 00:00:00\"; sdkAdModified = true; }\n      if (item.endtime !== \"2040-01-01 23:59:59\") { item.endtime = \"2040-01-01 23:59:59\"; sdkAdModified = true; }\n    }\n  }\n  $done(sdkAdModified ? {body: JSON.stringify(obj) + \"OK\"} : {});\n}"
    if source.count(old) != 1:
        raise ValueError("Weibo SDK-ad lazy-serialization anchor drift")
    source = source.replace(old, new, 1)
    if source.count(SDKAD_LAZY_MARKER) != 1:
        raise ValueError("Weibo SDK-ad lazy-serialization postcondition failed")
    return source




WEIBO_PUSH_ACTIVE_LAZY_MARKER = "// loon-change: Weibo push-active lazy serialization v1"

PUSH_ACTIVE_OLD = r'''  } else if (url.includes("/2/push/active")) {
    // 首页右上角红包图标
    if (obj?.feed_redpacket) {
      obj.feed_redpacket.starttime = "2208960000";
      obj.feed_redpacket.interval = "31536000";
      obj.feed_redpacket.endtime = "2209046399";
    }
'''
PUSH_ACTIVE_NEW = r'''  } else if (url.includes("/2/push/active")) {
    // loon-change: Weibo push-active lazy serialization v1
    modified = false;
    // 首页右上角红包图标
    const feedRedpacket = obj?.feed_redpacket;
    if (feedRedpacket) {
      if (feedRedpacket.starttime !== "2208960000") {
        feedRedpacket.starttime = "2208960000";
        modified = true;
      }
      if (feedRedpacket.interval !== "31536000") {
        feedRedpacket.interval = "31536000";
        modified = true;
      }
      if (feedRedpacket.endtime !== "2209046399") {
        feedRedpacket.endtime = "2209046399";
        modified = true;
      }
    }
'''


def optimize_push_active_lazy_serialization(source):
    """Skip whole-response serialization if Weibo's red-packet config is already normalized."""
    start = '  } else if (url.includes("/2/push/active")) {'
    end = '  } else if (url.includes("/2/search/")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo push-active route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        WEIBO_PUSH_ACTIVE_LAZY_MARKER,
        "    modified = false;",
        "const feedRedpacket = obj?.feed_redpacket;",
        'if (feedRedpacket.starttime !== "2208960000") {',
        'feedRedpacket.starttime = "2208960000";\n        modified = true;',
        'if (feedRedpacket.interval !== "31536000") {',
        'feedRedpacket.interval = "31536000";\n        modified = true;',
        'if (feedRedpacket.endtime !== "2209046399") {',
        'feedRedpacket.endtime = "2209046399";\n        modified = true;',
    )
    if WEIBO_PUSH_ACTIVE_LAZY_MARKER in block:
        if block.count(WEIBO_PUSH_ACTIVE_LAZY_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo push-active lazy-serialization marker/structure drift")
        if any(token in block for token in (
            'obj.feed_redpacket.starttime = "2208960000";',
            'obj.feed_redpacket.interval = "31536000";',
            'obj.feed_redpacket.endtime = "2209046399";',
        )):
            raise ValueError("Weibo push-active unconditional fixed-field writes remain")
        return source

    if block.strip() != PUSH_ACTIVE_OLD.strip():
        raise ValueError("Weibo push-active source anchor drift")
    source = source[:left] + PUSH_ACTIVE_NEW + source[right:]
    if source.count(WEIBO_PUSH_ACTIVE_LAZY_MARKER) != 1:
        raise ValueError("Weibo push-active lazy-serialization postcondition failed")
    return source


WEIBO_STATUS_SHOW_LAZY_MARKER = "// loon-change: Weibo statuses-show lazy serialization v1"
WEIBO_TINY_VIDEO_LAZY_MARKER = "// loon-change: Weibo tiny-video-list lazy serialization v1"
WEIBO_TOPIC_CHANNEL_LAZY_MARKER = "// loon-change: Weibo topic-channel lazy serialization v1"


def optimize_detail_routes_lazy_serialization(source):
    """Skip whole-response serialization for unchanged Weibo detail, video and topic payloads."""
    routes = (
        (
            '  } else if (url.includes("/2/statuses/show")) {',
            '  } else if (url.includes("/2/video/tiny_stream_video_list")) {',
            WEIBO_STATUS_SHOW_LAZY_MARKER,
            "statuses-show",
        ),
        (
            '  } else if (url.includes("/2/video/tiny_stream_video_list")) {',
            '  } else if (url.includes("/2/!/huati/discovery_home_bottom_channels")) {',
            WEIBO_TINY_VIDEO_LAZY_MARKER,
            "tiny-video-list",
        ),
        (
            '  } else if (url.includes("/2/!/huati/discovery_home_bottom_channels")) {',
            '  } else if (url.includes("/aj/appicon/list")) {',
            WEIBO_TOPIC_CHANNEL_LAZY_MARKER,
            "topic-channel",
        ),
    )
    markers = [item[2] for item in routes]
    if any(source.count(start) != 1 or source.count(end) != 1 for start, end, _, _ in routes):
        raise ValueError("Weibo detail-route lazy-serialization boundary drift")

    def validate_feed_cleanup_flags(text):
        for field in ("common_struct", "comment_summary", "semantic_brand_params"):
            expected = (
                "    if (item?.%s) {\n"
                "      modified = true;\n"
                "      delete item.%s;\n"
                "    }" % (field, field)
            )
            if text.count(expected) != 1:
                raise ValueError("Weibo feed cleanup modification tracking drift: " + field)

    def ensure_signal(text, old, new, label):
        new_count = text.count(new)
        if new_count == 1:
            return text
        if new_count != 0 or text.count(old) != 1:
            raise ValueError("Weibo %s mutation-tracking anchor drift" % label)
        return text.replace(old, new, 1)

    def ensure_route_mutations(text):
        old_reward = "if (obj?.reward_info) {\n      delete obj.reward_info;\n    }"
        new_reward = "if (obj?.reward_info) {\n      modified = true;\n      delete obj.reward_info;\n    }"
        text = ensure_signal(text, old_reward, new_reward, "reward-info")
        for field in ("statuses", "tab_list"):
            old = "      obj.%s = [];" % field
            new = old + "\n      modified = true;"
            text = ensure_signal(text, old, new, "tiny-video-list " + field)
        old_button = "    if (obj?.button_configs) {\n      delete obj.button_configs;\n    }"
        new_button = "    if (obj?.button_configs) {\n      modified = true;\n      delete obj.button_configs;\n    }"
        text = ensure_signal(text, old_button, new_button, "topic-channel button-config")
        return text

    def validate_route_mutations(text):
        required = (
            "if (obj?.reward_info) {\n      modified = true;\n      delete obj.reward_info;\n    }",
            "obj.statuses = [];\n      modified = true;",
            "obj.tab_list = [];\n      modified = true;",
            "if (obj?.button_configs) {\n      modified = true;\n      delete obj.button_configs;\n    }",
        )
        if any(text.count(token) != 1 for token in required):
            raise ValueError("Weibo detail-route mutation tracking drift")

    has_any_marker = any(marker in source for marker in markers)
    if has_any_marker:
        if any(source.count(marker) != 1 for marker in markers):
            raise ValueError("Weibo detail-route lazy-serialization marker inventory drift")
        for start, end, marker, label in routes:
            left = source.index(start)
            right = source.index(end, left + len(start))
            route_block = source[left:right]
            if route_block.count(marker) != 1 or route_block.count("    modified = false;") != 1:
                raise ValueError("Weibo %s lazy-serialization reset drift" % label)
    else:
        for start, end, _, label in routes:
            left = source.index(start)
            right = source.index(end, left + len(start))
            if "    modified = false;" in source[left:right]:
                raise ValueError("Weibo %s lazy-serialization partial state detected" % label)

    # The shared-feed optimizer owns these helper writes; this pass verifies and migrates them.
    validate_feed_cleanup_flags(source)
    source = ensure_route_mutations(source)

    if not has_any_marker:
        for start, _, marker, label in routes:
            if source.count(start) != 1:
                raise ValueError("Weibo %s route anchor drift" % label)
            source = source.replace(start, start + "\n    " + marker + "\n    modified = false;", 1)
        return optimize_detail_routes_lazy_serialization(source)

    validate_route_mutations(source)
    return optimize_topic_feed_lazy_serialization(optimize_push_active_lazy_serialization(source))


WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER = "// loon-change: Weibo topic-feed lazy response serialization v1"


def optimize_topic_feed_lazy_serialization(source):
    """Skip serialization for unchanged Weibo topic-feed responses and track every mutation."""
    start = '  } else if (url.includes("/2/statuses/container_timeline_topic")) {'
    end = '  } else if (url.includes("/2/statuses/extend")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo topic-feed lazy-serialization boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]

    required = (
        WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER,
        "    modified = false;",
        "      modified = true;\n      delete obj.header.data.follow_guide_info;",
        "                modified = true;\n                delete itemData.title;",
        '                      modified = true;\n                      itemData.hotwords = [{word: "搜索超话"}];',
        "              if (groupWrite !== groupLength) {\n                groupItems.length = groupWrite;\n                modified = true;\n              }",
        "                    modified = true;\n                    delete iiData.common_struct;",
        "            modified = true;\n            delete item.style.topHover;",
        "      if (__loonWrite1 !== __loonLength1) {\n        __loonSource1.length = __loonWrite1;\n        modified = true;\n      }",
    )
    if WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER in block:
        if any(block.count(token) != 1 for token in required):
            raise ValueError("Weibo topic-feed mutation tracking drift")
        return source
    if "    modified = false;" in block:
        raise ValueError("Weibo topic-feed partial lazy-serialization state")

    def replace_once(text, old, new, label):
        if text.count(old) != 1:
            raise ValueError("Weibo topic-feed %s anchor drift" % label)
        return text.replace(old, new, 1)

    block = replace_once(block, start,
        start + "\n    " + WEIBO_TOPIC_FEED_LAZY_SERIALIZATION_MARKER + "\n    modified = false;", "route marker")
    block = replace_once(block,
        "    if (obj?.header?.data?.follow_guide_info) {\n      // 底部弹出的关注按钮\n      delete obj.header.data.follow_guide_info;\n    }",
        "    if (obj?.header?.data?.follow_guide_info) {\n      // 底部弹出的关注按钮\n      modified = true;\n      delete obj.header.data.follow_guide_info;\n    }", "follow-guide")
    block = replace_once(block,
        '              if (itemData?.title?.text?.includes("新人导师")) {\n                // 萌新帖 互动赢新人导师\n                delete itemData.title;\n              }',
        '              if (itemData?.title?.text?.includes("新人导师")) {\n                // 萌新帖 互动赢新人导师\n                modified = true;\n                delete itemData.title;\n              }', "mentor-title")
    block = replace_once(block,
        '                    if (itemData?.hotwords) {\n                      // 删除热搜词\n                      itemData.hotwords = [{word: "搜索超话"}];\n                    }',
        '                    if (itemData?.hotwords) {\n                      // 删除热搜词\n                      modified = true;\n                      itemData.hotwords = [{word: "搜索超话"}];\n                    }', "hotwords")
    block = replace_once(block, "              groupItems.length = groupWrite;",
        "              if (groupWrite !== groupLength) {\n                groupItems.length = groupWrite;\n                modified = true;\n              }", "nested-group compaction")
    block = replace_once(block,
        "                  if (commonStruct) {\n                    delete iiData.common_struct;\n                  }",
        "                  if (commonStruct) {\n                    modified = true;\n                    delete iiData.common_struct;\n                  }", "common-struct")
    block = replace_once(block,
        "          if (item?.style?.topHover) {\n            // 空降发帖背景图\n            delete item.style.topHover;\n          }",
        "          if (item?.style?.topHover) {\n            // 空降发帖背景图\n            modified = true;\n            delete item.style.topHover;\n          }", "top-hover")
    block = replace_once(block,
        "      __loonSource1.length = __loonWrite1;\n      if (__loonWrite1 !== __loonLength1) modified = true;",
        "      if (__loonWrite1 !== __loonLength1) {\n        __loonSource1.length = __loonWrite1;\n        modified = true;\n      }", "outer compaction")
    return source[:left] + block + source[right:]


def optimize_source(source, commit="unknown"):
    if MARKER in source:
        if "__loonSource32" not in source or not any(signature in source for signature in ("compactWeiboInPlace(items, mode)", "compactWeiboInPlace(items, mode, knownLength")):
            raise ValueError("marked Weibo script is incomplete")
        optimized = optimize_comment_status_page_info_cache(optimize_vote_info_nested_reference_cache(optimize_shared_feed_cleanup_cache(optimize_is_ad_property_cache(optimize_profile_timeline_property_cache(optimize_search_timeline_category_cache(optimize_search_timeline_nested_reference_cache(optimize_flowlist_asyn_nested_reference_cache(optimize_hot_timeline_data_cache(optimize_following_timeline_data_cache(optimize_comment_array_reference_cache(optimize_profile_timeline_data_cache(optimize_comment_decoration_single_read(optimize_remove_avatar_property_cache(optimize_comment_user_reference_cache(optimize_comment_data_reference_cache(optimize_root_comment_user_cache(optimize_topic_group_nested_data_cache(optimize_topic_group_in_place(optimize_page_filter_cached_itemid(optimize_scalar_membership(add_lazy_serialization_guard(source)))))))))))))))))) ))))
        return optimize_detail_routes_lazy_serialization(optimize_shared_cleanup_helpers_json_scope(optimize_route_scoped_compaction_helper(optimize_preload_lazy_serialization(optimize_preload_array_reference_cache(optimize_topic_feed_item_cache(optimize_searchall_group_mblog_cache(optimize_searchall_card_mblog_cache(optimize_hot_loop_substring_checks(optimize_preparse_route_guard(optimize_status_extend_menu_compaction(optimize_cardlist_mblog_reference_cache(optimize_page_route_array_reference_cache(optimize_cardlist_array_reference_length_cache(optimize_callback_free_compaction(optimize_profile_statuses_tab_array_cache(optimize_profile_me_array_cache(optimize_reply_comment_noop_compaction(optimize_comment_array_length_cache(optimize_checkin_lazy_serialization(optimize_sdkad_lazy_serialization(optimized)))))))))))))))))))))
    source = source.replace("const url = $request.url;", "const url = $request.url;\n" + GUARD_DECLARATION + "\n\n" + HELPER, 1)
    if source.count(HELPER) != 1:
        raise ValueError("Weibo helper insertion failed")
    source = compact_collecting_loops(source)
    for old, new, label in FILTER_REWRITES:
        if source.count(old) != 1:
            raise ValueError(label + " filter anchor drift")
        source = source.replace(old, new, 1)
    remaining = re.findall(r"\b(new[A-Za-z0-9_]*)\s*=\s*\[\s*\]", source)
    if sorted(remaining) != ["newActions", "newII"]:
        raise ValueError("unexpected remaining Weibo temporary arrays: " + repr(remaining))
    optimized = optimize_comment_status_page_info_cache(optimize_vote_info_nested_reference_cache(optimize_shared_feed_cleanup_cache(optimize_is_ad_property_cache(optimize_profile_timeline_property_cache(optimize_search_timeline_category_cache(optimize_search_timeline_nested_reference_cache(optimize_flowlist_asyn_nested_reference_cache(optimize_hot_timeline_data_cache(optimize_following_timeline_data_cache(optimize_comment_array_reference_cache(optimize_profile_timeline_data_cache(optimize_comment_decoration_single_read(optimize_remove_avatar_property_cache(optimize_comment_user_reference_cache(optimize_comment_data_reference_cache(optimize_root_comment_user_cache(optimize_topic_group_nested_data_cache(optimize_topic_group_in_place(optimize_page_filter_cached_itemid(optimize_scalar_membership(add_lazy_serialization_guard(MARKER + commit + "\n" + source)))))))))))))))))) ))))
    return optimize_detail_routes_lazy_serialization(optimize_shared_cleanup_helpers_json_scope(optimize_route_scoped_compaction_helper(optimize_preload_lazy_serialization(optimize_preload_array_reference_cache(optimize_topic_feed_item_cache(optimize_searchall_group_mblog_cache(optimize_searchall_card_mblog_cache(optimize_hot_loop_substring_checks(optimize_preparse_route_guard(optimize_status_extend_menu_compaction(optimize_cardlist_mblog_reference_cache(optimize_page_route_array_reference_cache(optimize_cardlist_array_reference_length_cache(optimize_callback_free_compaction(optimize_profile_statuses_tab_array_cache(optimize_profile_me_array_cache(optimize_reply_comment_noop_compaction(optimize_comment_array_length_cache(optimize_checkin_lazy_serialization(optimize_sdkad_lazy_serialization(optimized)))))))))))))))))))))

SCALAR_MEMBERSHIP_MARKER = "// loon-change: Weibo hot-loop scalar membership v1"
SCALAR_MEMBERSHIP_REWRITES = [
    ("[120, 145, 192]?.includes(cardType)", "(cardType === 120 || cardType === 145 || cardType === 192)", 1),
    ("[6, 101]?.includes(cardType)", "(cardType === 6 || cardType === 101)", 1),
    ("[17, 58]?.includes(cardType)", "(cardType === 17 || cardType === 58)", 1),
    ("[\"超话社区\", \"微博开新年\", \"微博热搜\", \"微博视频\"]?.includes(item.data?.user?.name)", "(item.data?.user?.name === \"超话社区\" || item.data?.user?.name === \"微博开新年\" || item.data?.user?.name === \"微博热搜\" || item.data?.user?.name === \"微博视频\")", 1),
    ("![\"活动通知\", \"闪聊\"].includes(i?.user?.name)", "!(i?.user?.name === \"活动通知\" || i?.user?.name === \"闪聊\")", 1),
    ("[\"最新微博\", \"特别关注\", \"好友圈\", \"视频\"]?.includes(ii?.title)", "(ii?.title === \"最新微博\" || ii?.title === \"特别关注\" || ii?.title === \"好友圈\" || ii?.title === \"视频\")", 1),
    ("[58, 216]?.includes(item?.data?.card_type)", "(item?.data?.card_type === 58 || item?.data?.card_type === 216)", 1),
    ("[10, 48, 176]?.includes(ii?.data?.card_type)", "(ii?.data?.card_type === 10 || ii?.data?.card_type === 48 || ii?.data?.card_type === 176)", 1),
    ("[22]?.includes(cardType)", "cardType === 22", 1),
    ("[19, 118, 206, 208, 217, 236, 249, 261]?.includes(item?.data?.card_type)", "(item?.data?.card_type === 19 || item?.data?.card_type === 118 || item?.data?.card_type === 206 || item?.data?.card_type === 208 || item?.data?.card_type === 217 || item?.data?.card_type === 236 || item?.data?.card_type === 249 || item?.data?.card_type === 261)", 2),
    ("[118, 182, 217, 247]?.includes(ii?.data?.card_type)", "(ii?.data?.card_type === 118 || ii?.data?.card_type === 182 || ii?.data?.card_type === 217 || ii?.data?.card_type === 247)", 1),
    ("[118, 182, 192, 217, 247]?.includes(ii?.data?.card_type)", "(ii?.data?.card_type === 118 || ii?.data?.card_type === 182 || ii?.data?.card_type === 192 || ii?.data?.card_type === 217 || ii?.data?.card_type === 247)", 1),
    ("[3, 17, 22, 30, 42, 89, 206, 236]?.includes(ii?.data?.card_type)", "(ii?.data?.card_type === 3 || ii?.data?.card_type === 17 || ii?.data?.card_type === 22 || ii?.data?.card_type === 30 || ii?.data?.card_type === 42 || ii?.data?.card_type === 89 || ii?.data?.card_type === 206 || ii?.data?.card_type === 236)", 1),
    ("![4, 197, 1012]?.includes(item?.data?.card_type)", "!(item?.data?.card_type === 4 || item?.data?.card_type === 197 || item?.data?.card_type === 1012)", 1),
]

def optimize_scalar_membership(source):
    if SCALAR_MEMBERSHIP_MARKER in source:
        if source.count(SCALAR_MEMBERSHIP_MARKER) != 1:
            raise ValueError("Weibo scalar-membership marker duplicated")
        for old, _, _ in SCALAR_MEMBERSHIP_REWRITES:
            if old in source:
                raise ValueError("Weibo scalar-membership marker/structure drift")
        return source
    for old, new, expected in SCALAR_MEMBERSHIP_REWRITES:
        count = source.count(old)
        if count != expected:
            raise ValueError("Weibo scalar-membership inventory drift: expected %d for %s, got %d" % (expected, old, count))
        source = source.replace(old, new)
    if source.count(LAZY_MARKER) != 1:
        raise ValueError("Weibo lazy marker anchor drift")
    source = source.replace(LAZY_MARKER, LAZY_MARKER + "\n" + SCALAR_MEMBERSHIP_MARKER, 1)
    for old, _, _ in SCALAR_MEMBERSHIP_REWRITES:
        if old in source:
            raise ValueError("Weibo scalar-membership postcondition failed")
    return source



PAGE_ITEMID_MARKER = "// loon-change: Weibo /2/page cached itemid reads v1"
PAGE_ITEMID_OLD = "      if (obj?.cards?.[0]?.card_group?.length > 0) {\n        compactInPlace(obj.cards[0].card_group, c => !(c?.actionlog?.ext?.includes(\"ads_word\") || c?.itemid?.includes(\"t:51\") || c?.itemid?.includes(\"ads_word\")));\n      }\n      compactInPlace(obj.cards, i => !(\n          i.itemid?.includes(\"feed_-_invite\") ||\n          i.itemid?.includes(\"infeed_friends_recommend\") ||\n          i.itemid?.includes(\"infeed_may_interest_in\") ||\n          i.itemid?.includes(\"infeed_pagemanual3\") ||\n          i.itemid?.includes(\"infeed_weibo_mall\") ||\n          i?.mblog?.mblogtypename?.includes(\"广告\")\n        ));"
PAGE_ITEMID_NEW = "      if (obj?.cards?.[0]?.card_group?.length > 0) {\n        compactInPlace(obj.cards[0].card_group, c => {\n          if (c?.actionlog?.ext?.includes(\"ads_word\")) return false;\n          const itemId = c?.itemid;\n          return !(itemId?.includes(\"t:51\") || itemId?.includes(\"ads_word\"));\n        });\n      }\n      compactInPlace(obj.cards, i => {\n        const itemId = i.itemid;\n        return !(\n          itemId?.includes(\"feed_-_invite\") ||\n          itemId?.includes(\"infeed_friends_recommend\") ||\n          itemId?.includes(\"infeed_may_interest_in\") ||\n          itemId?.includes(\"infeed_pagemanual3\") ||\n          itemId?.includes(\"infeed_weibo_mall\") ||\n          i?.mblog?.mblogtypename?.includes(\"广告\")\n        );\n      });"

def optimize_page_filter_cached_itemid(source):
    if PAGE_ITEMID_MARKER in source:
        if source.count(PAGE_ITEMID_MARKER) != 1 or PAGE_ITEMID_OLD in source:
            raise ValueError("Weibo /2/page cached-itemid marker/structure drift")
        callback_free_page_block = (
            'compactWeiboInPlace(obj.cards[0].card_group, "pageCardGroup");' in source and
            'compactWeiboInPlace(obj.cards, "pageCards");' in source and
            "const itemId = item?.itemid;" in source and
            "const itemId = item.itemid;" in source
        )
        cached_page_route_block = (
            PAGE_ROUTE_ARRAY_CACHE_MARKER in source
            and "const pageCards = obj?.cards;" in source
            and 'compactWeiboInPlace(pageCards, "pageCards", pageCardsLength);' in source
            and "const itemId = item?.itemid;" in source
            and "const itemId = item.itemid;" in source
        )
        if PAGE_ITEMID_NEW not in source and not callback_free_page_block and not cached_page_route_block:
            raise ValueError("Weibo /2/page cached-itemid transformed block missing")
        return source
    if source.count(PAGE_ITEMID_OLD) != 1:
        raise ValueError("Weibo /2/page filter anchor drift")
    source = source.replace(PAGE_ITEMID_OLD, PAGE_ITEMID_NEW, 1)
    if source.count(SCALAR_MEMBERSHIP_MARKER) != 1:
        raise ValueError("Weibo scalar membership marker anchor drift")
    source = source.replace(SCALAR_MEMBERSHIP_MARKER, SCALAR_MEMBERSHIP_MARKER + "\n" + PAGE_ITEMID_MARKER, 1)
    return source


TOPIC_GROUP_MARKER = "// loon-change: Weibo topic-group in-place item compaction v1"
TOPIC_GROUP_OLD = """              // 超话页顶部乱七八糟
              let newII = [];
              for (let ii of item.items) {
                if (ii?.data?.hasOwnProperty(\"itemid\")) {
                  if (ii?.data?.itemid?.includes(\"mine_topics\")) {
                    // 保留我的超话
                    newII.push(ii);
                  } else if (ii?.data?.itemid?.includes(\"tab_search_input\")) {
                    // 保留搜索框
                    if (ii?.data?.hotwords) {
                      // 删除热搜词
                      ii.data.hotwords = [{word: \"搜索超话\"}];
                    }
                    newII.push(ii);
                  } else if (ii?.data?.itemid?.includes(\"poiRankList\")) {
                    // 保留地点超话 地标人气榜
                    newII.push(ii);
                  }
                } else {
                  // 放行无itemid字段的内容
                  newII.push(ii);
                }
                // 头像挂件,关注按钮
                removeAvatar(ii?.data);
                item.items = newII;
              }"""
TOPIC_GROUP_NEW = """              // 超话页顶部乱七八糟
              // loon-change: Weibo topic-group in-place item compaction v1;
              const groupItems = item.items;
              const groupLength = groupItems.length;
              let groupWrite = 0;
              for (let groupRead = 0; groupRead < groupLength; groupRead++) {
                const ii = groupItems[groupRead];
                const itemData = ii?.data;
                const itemId = itemData?.itemid;
                let keep = false;
                if (itemData?.hasOwnProperty(\"itemid\")) {
                  if (itemId?.includes(\"mine_topics\")) {
                    // 保留我的超话
                    keep = true;
                  } else if (itemId?.includes(\"tab_search_input\")) {
                    // 保留搜索框
                    if (itemData?.hotwords) {
                      // 删除热搜词
                      itemData.hotwords = [{word: \"搜索超话\"}];
                    }
                    keep = true;
                  } else if (itemId?.includes(\"poiRankList\")) {
                    // 保留地点超话 地标人气榜
                    keep = true;
                  }
                } else {
                  // 放行无itemid字段的内容
                  keep = true;
                }
                if (keep) groupItems[groupWrite++] = ii;
                // 头像挂件,关注按钮
                removeAvatar(itemData);
              }
              groupItems.length = groupWrite;"""

def optimize_topic_group_in_place(source):
    if TOPIC_GROUP_MARKER in source:
        required = (
            TOPIC_GROUP_MARKER,
            "const groupItems = nestedItems;",
            "const groupLength = groupItems.length;",
            "if (keep) groupItems[groupWrite++] = ii;",
            "groupItems.length = groupWrite;",
        )
        if (source.count(TOPIC_GROUP_MARKER) != 1 or TOPIC_GROUP_OLD in source or any(token not in source for token in required)):
            raise ValueError("Weibo topic-group compaction marker/structure drift")
        if "let newII = [];" in source or "item.items = newII;" in source:
            raise ValueError("Weibo topic-group compaction legacy allocation remains")
        return source
    if source.count(TOPIC_GROUP_OLD) != 1:
        raise ValueError("Weibo topic-group compaction anchor drift")
    source = source.replace(TOPIC_GROUP_OLD, TOPIC_GROUP_NEW, 1)
    if source.count(TOPIC_GROUP_MARKER) != 1 or "let newII = [];" in source:
        raise ValueError("Weibo topic-group compaction postcondition failed")
    return source


def rewrite_plugin(plugin):
    if LOCAL in plugin:
        if REMOTE in plugin:
            raise ValueError("mixed local and remote Weibo references")
        return plugin
    section = None
    count = 0
    output = []
    for line in plugin.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip().lower()
        if section == "script" and REMOTE in line:
            count += line.count(REMOTE)
            line = line.replace(REMOTE, LOCAL)
        output.append(line)
    if count != 10:
        raise ValueError("expected 10 R-Store Weibo triggers, found %d" % count)
    result = "\n".join(output)
    if REMOTE in result:
        raise ValueError("remote Weibo references remain")
    return result + ("\n" if plugin.endswith("\n") else "")


VOTE_INFO_NESTED_REFERENCE_CACHE_MARKER = "// loon-change: Weibo vote-info nested reference cache v1"
VOTE_INFO_NESTED_REFERENCE_CACHE_OLD = """function removeVoteInfo(item) {
  if (item?.page_info?.media_info?.vote_info) {
    modified = true;
    delete item.page_info.media_info.vote_info;
  }
}"""
VOTE_INFO_NESTED_REFERENCE_CACHE_NEW = """// loon-change: Weibo vote-info nested reference cache v1
function removeVoteInfo(item, cachedPageInfo, hasCachedPageInfo) {
  const pageInfo = hasCachedPageInfo ? cachedPageInfo : item?.page_info;
  const mediaInfo = pageInfo?.media_info;
  const voteInfo = mediaInfo?.vote_info;
  if (voteInfo) {
    modified = true;
    delete mediaInfo.vote_info;
  }
}"""

def optimize_vote_info_nested_reference_cache(source):
    """Cache nested vote-info references before the conditional delete."""
    if VOTE_INFO_NESTED_REFERENCE_CACHE_MARKER in source:
        if not _weibo_helper_block_is_present(source, VOTE_INFO_NESTED_REFERENCE_CACHE_NEW):
            raise ValueError("Weibo vote-info nested reference cache structure drift")
        return source
    if source.count(VOTE_INFO_NESTED_REFERENCE_CACHE_OLD) != 1:
        raise ValueError("Weibo removeVoteInfo helper anchor drift")
    return source.replace(VOTE_INFO_NESTED_REFERENCE_CACHE_OLD, VOTE_INFO_NESTED_REFERENCE_CACHE_NEW, 1)

COMMENT_STATUS_PAGE_INFO_CACHE_MARKER = "// loon-change: Weibo comment-status page-info reference cache v1"
COMMENT_STATUS_OLD = """    if (obj?.status?.page_info) {
      removeVoteInfo(obj?.status);
    }"""
COMMENT_STATUS_NEW = """    // loon-change: Weibo comment-status page-info reference cache v1
    const commentStatus = obj?.status;
    const commentStatusPageInfo = commentStatus?.page_info;
    if (commentStatusPageInfo) {
      removeVoteInfo(commentStatus, commentStatusPageInfo, true);
    }"""
VOTE_INFO_HELPER_OLD = VOTE_INFO_NESTED_REFERENCE_CACHE_NEW
VOTE_INFO_HELPER_NEW = """// loon-change: Weibo vote-info nested reference cache v1
function removeVoteInfo(item, cachedPageInfo, hasCachedPageInfo) {
  const pageInfo = hasCachedPageInfo ? cachedPageInfo : item?.page_info;
  const mediaInfo = pageInfo?.media_info;
  const voteInfo = mediaInfo?.vote_info;
  if (voteInfo) {
    modified = true;
    delete mediaInfo.vote_info;
  }
}"""

COMMENT_ADTYPE_SINGLE_READ_MARKER = "// loon-change: Weibo comment adType single-read cache v1"
COMMENT_ADTYPE_OLD = '            if (item?.adType === "相关内容" || item?.adType === "相关评论" || item?.adType === "推荐") {'
COMMENT_ADTYPE_NEW = """            // loon-change: Weibo comment adType single-read cache v1
            const commentAdType = item?.adType;
            if (commentAdType === "相关内容" || commentAdType === "相关评论" || commentAdType === "推荐") {"""

def optimize_comment_adtype_single_read(source):
    if COMMENT_ADTYPE_SINGLE_READ_MARKER in source:
        if (source.count(COMMENT_ADTYPE_SINGLE_READ_MARKER) != 1
                or COMMENT_ADTYPE_NEW not in source
                or COMMENT_ADTYPE_OLD in source):
            raise ValueError("Weibo comment adType marker/structure drift")
        return source
    if source.count(COMMENT_ADTYPE_OLD) != 1:
        raise ValueError("Weibo comment adType cache anchor drift")
    source = source.replace(COMMENT_ADTYPE_OLD, COMMENT_ADTYPE_NEW, 1)
    if source.count(COMMENT_ADTYPE_SINGLE_READ_MARKER) != 1:
        raise ValueError("Weibo comment adType cache postcondition failed")
    return source


def optimize_comment_status_page_info_cache(source):
    if COMMENT_STATUS_PAGE_INFO_CACHE_MARKER in source:
        if (source.count(COMMENT_STATUS_PAGE_INFO_CACHE_MARKER) != 1
                or COMMENT_STATUS_NEW not in source
                or not _weibo_helper_block_is_present(source, VOTE_INFO_HELPER_NEW)):
            raise ValueError("Weibo comment-status page-info marker/structure drift")
        return optimize_comment_adtype_single_read(source)
    if source.count(COMMENT_STATUS_OLD) != 1 or source.count(VOTE_INFO_HELPER_OLD) != 1:
        raise ValueError("Weibo comment-status page-info cache anchor drift")
    source = source.replace(COMMENT_STATUS_OLD, COMMENT_STATUS_NEW, 1)
    source = source.replace(VOTE_INFO_HELPER_OLD, VOTE_INFO_HELPER_NEW, 1)
    if source.count(COMMENT_STATUS_PAGE_INFO_CACHE_MARKER) != 1:
        raise ValueError("Weibo comment-status page-info cache postcondition failed")
    return optimize_comment_adtype_single_read(source)

def main():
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
        print("Optimized R-Store Weibo script", len(result))
    if args.plugin:
        path = Path(args.plugin)
        path.write_text(rewrite_plugin(path.read_text(encoding="utf-8-sig")), encoding="utf-8")
        print("Routed 10 Weibo triggers to the local optimized handler")
    if not (args.source or args.output or args.plugin):
        parser.error("provide --source/--output and/or --plugin")

TOPIC_GROUP_NESTED_DATA_MARKER = "// loon-change: Weibo topic-group nested data reference cache v1"
TOPIC_GROUP_NESTED_DATA_OLD = """          if (item?.items?.length > 0) {
            if (item?.itemId === null) {
              // 超话页顶部乱七八糟
              // loon-change: Weibo topic-group in-place item compaction v1;
              const groupItems = item.items;
              const groupLength = groupItems.length;
              let groupWrite = 0;
              for (let groupRead = 0; groupRead < groupLength; groupRead++) {
                const ii = groupItems[groupRead];
                const itemData = ii?.data;
                const itemId = itemData?.itemid;
                let keep = false;
                if (itemData?.hasOwnProperty("itemid")) {
                  if (itemId?.includes("mine_topics")) {
                    // 保留我的超话
                    keep = true;
                  } else if (itemId?.includes("tab_search_input")) {
                    // 保留搜索框
                    if (itemData?.hotwords) {
                      // 删除热搜词
                      itemData.hotwords = [{word: "搜索超话"}];
                    }
                    keep = true;
                  } else if (itemId?.includes("poiRankList")) {
                    // 保留地点超话 地标人气榜
                    keep = true;
                  }
                } else {
                  // 放行无itemid字段的内容
                  keep = true;
                }
                if (keep) groupItems[groupWrite++] = ii;
                // 头像挂件,关注按钮
                removeAvatar(itemData);
              }
              groupItems.length = groupWrite;
            } else {
              for (let ii of item.items) {
                if (ii?.data) {
                  removeAvatar(ii?.data);
                  if (ii?.data?.common_struct) {
                    delete ii.data.common_struct;
                  }
                }
              }
            }
          }"""
TOPIC_GROUP_NESTED_DATA_NEW = """          // loon-change: Weibo topic-group nested array reference cache v1
          const nestedItems = item?.items;
          if (nestedItems?.length > 0) {
            if (item?.itemId === null) {
              // 超话页顶部乱七八糟
              // loon-change: Weibo topic-group in-place item compaction v1;
              const groupItems = nestedItems;
              const groupLength = groupItems.length;
              let groupWrite = 0;
              for (let groupRead = 0; groupRead < groupLength; groupRead++) {
                const ii = groupItems[groupRead];
                const itemData = ii?.data;
                const itemId = itemData?.itemid;
                let keep = false;
                if (itemData?.hasOwnProperty("itemid")) {
                  if (itemId?.includes("mine_topics")) {
                    // 保留我的超话
                    keep = true;
                  } else if (itemId?.includes("tab_search_input")) {
                    // 保留搜索框
                    if (itemData?.hotwords) {
                      // 删除热搜词
                      itemData.hotwords = [{word: "搜索超话"}];
                    }
                    keep = true;
                  } else if (itemId?.includes("poiRankList")) {
                    // 保留地点超话 地标人气榜
                    keep = true;
                  }
                } else {
                  // 放行无itemid字段的内容
                  keep = true;
                }
                if (keep) groupItems[groupWrite++] = ii;
                // 头像挂件,关注按钮
                removeAvatar(itemData);
              }
              groupItems.length = groupWrite;
            } else {
              // loon-change: Weibo topic-group nested data reference cache v1
              const nestedLength = nestedItems.length;
              for (let nestedIndex = 0; nestedIndex < nestedLength; nestedIndex++) {
                const ii = nestedItems[nestedIndex];
                const iiData = ii?.data;
                if (iiData) {
                  removeAvatar(iiData);
                  const commonStruct = iiData.common_struct;
                  if (commonStruct) {
                    delete iiData.common_struct;
                  }
                }
              }
            }
          }"""

TOPIC_GROUP_NESTED_DATA_REQUIRED = (
    "const nestedItems = item?.items;",
    "const nestedLength = nestedItems.length;",
    "const iiData = ii?.data;",
    "const commonStruct = iiData.common_struct;",
    "removeAvatar(iiData);",
)

def optimize_topic_group_nested_data_cache(source):
    """Cache nested topic-group arrays and per-item data references on hot-topic paths."""
    start = '} else if (url.includes("/2/statuses/container_timeline_topic")) {'
    end = '} else if (url.includes("/2/statuses/extend")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo nested topic-group route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    marker = TOPIC_GROUP_NESTED_DATA_MARKER
    if marker in block:
        if block.count(marker) != 1 or any(token not in block for token in TOPIC_GROUP_NESTED_DATA_REQUIRED):
            raise ValueError("Weibo nested topic-group data-cache structure drift")
        if (TOPIC_GROUP_NESTED_DATA_OLD in block or
                "for (let ii of item.items)" in block or
                "removeAvatar(ii?.data)" in block):
            raise ValueError("Weibo repeated nested topic-group property reads remain")
        return source
    if block.count(TOPIC_GROUP_NESTED_DATA_OLD) != 1:
        raise ValueError("Weibo nested topic-group cache anchor drift")
    block = block.replace(TOPIC_GROUP_NESTED_DATA_OLD, TOPIC_GROUP_NESTED_DATA_NEW, 1)
    if block.count(marker) != 1 or any(token not in block for token in TOPIC_GROUP_NESTED_DATA_REQUIRED):
        raise ValueError("Weibo nested topic-group data-cache postcondition failed")
    if "for (let ii of item.items)" in block or "removeAvatar(ii?.data)" in block:
        raise ValueError("Weibo repeated nested topic-group property reads remain")
    return source[:left] + block + source[right:]



ROOT_COMMENT_USER_CACHE_MARKER = "// loon-change: Weibo root-comment user reference cache v1"
ROOT_COMMENT_USER_CACHE_OLD = """          if (item.user) {
            // 头像挂件,关注按钮
            removeAvatar(item);
            if (item?.user?.name === "超话社区" || item?.user?.name === "微博视频") {
              continue;
            }
          }"""
ROOT_COMMENT_USER_CACHE_NEW = """          // loon-change: Weibo root-comment user reference cache v1
          const commentUser = item.user;
          if (commentUser) {
            // 头像挂件,关注按钮
            removeAvatar(item, commentUser);
            const commentUserName = commentUser.name;
            if (commentUserName === "超话社区" || commentUserName === "微博视频") {
              continue;
            }
          }"""

def optimize_root_comment_user_cache(source):
    """Reuse root-comment user/name references during the high-frequency comment loop."""
    marker = ROOT_COMMENT_USER_CACHE_MARKER
    required = (
        marker,
        "const commentUser = item.user;",
        "removeAvatar(item, commentUser);",
        "const commentUserName = commentUser.name;",
        'commentUserName === "超话社区" || commentUserName === "微博视频"',
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Weibo root-comment user-cache structure drift")
        root_block = source[source.index(marker):source.index(marker) + 600]
        if "item?.user?.name ===" in root_block or "removeAvatar(item);" in root_block:
            raise ValueError("Weibo repeated root-comment user property reads remain")
        return source
    if source.count(ROOT_COMMENT_USER_CACHE_OLD) != 1:
        raise ValueError("Weibo root-comment user-cache anchor drift")
    source = source.replace(ROOT_COMMENT_USER_CACHE_OLD, ROOT_COMMENT_USER_CACHE_NEW, 1)
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise ValueError("Weibo root-comment user-cache postcondition failed")
    return source



REMOVE_AVATAR_PROPERTY_CACHE_MARKER = "// loon-change: Weibo removeAvatar single-read property cache v1"
REMOVE_AVATAR_HELPER_PROPERTY_CACHE_NEW = "function removeAvatar(data, user = data?.user) {\n  // loon-change: Weibo removeAvatar cached user reference v1\n  // loon-change: Weibo removeAvatar single-read property cache v1\n  const blockCardBg = data?.block_card_bg;\n  if (blockCardBg) {\n    modified = true;\n    delete data.block_card_bg;\n  }\n  const buttons = data?.buttons;\n  if (buttons) {\n    modified = true;\n    delete data.buttons;\n  }\n  const cardId = data?.cardid;\n  if (cardId) {\n    modified = true;\n    delete data.cardid;\n  }\n  const icons = data?.icons;\n  if (icons) {\n    modified = true;\n    delete data.icons;\n  }\n  const mblogButtons = data?.mblog_buttons;\n  if (mblogButtons) {\n    // 转发按钮图标\n    modified = true;\n    delete data.mblog_buttons;\n  }\n  const picBgNew = data?.pic_bg_new;\n  if (picBgNew) {\n    modified = true;\n    delete data.pic_bg_new;\n  }\n  const avatarGjId = user?.avatargj_id;\n  if (avatarGjId) {\n    modified = true;\n    delete user.avatargj_id;\n  }\n  const avatarExtendInfo = user?.avatar_extend_info;\n  if (avatarExtendInfo) {\n    modified = true;\n    delete user.avatar_extend_info;\n  }\n  const userCardId = user?.cardid;\n  if (userCardId) {\n    modified = true;\n    delete user.cardid;\n  }\n  const userIcons = user?.icons;\n  if (userIcons) {\n    modified = true;\n    delete user.icons;\n  }\n  const memberType = user?.mbtype;\n  if (memberType) {\n    // 会员等级图标\n    modified = true;\n    delete user.mbtype;\n  }\n}"

def optimize_remove_avatar_property_cache(source):
    """Read each removable Weibo avatar decoration field once before deleting it."""
    marker = REMOVE_AVATAR_PROPERTY_CACHE_MARKER
    start_token = "function removeAvatar(data, user = data?.user) {"
    start = source.find(start_token)
    if start < 0:
        raise ValueError("Weibo removeAvatar property-cache helper start anchor drift")
    opening = source.find("{", start + len("function removeAvatar(data, user = data?.user) "))
    if opening < 0:
        raise ValueError("Weibo removeAvatar property-cache helper opening brace missing")
    end = _matching_brace(source, opening) + 1
    block = source[start:end]
    required = (
        marker,
        "const blockCardBg = data?.block_card_bg;",
        "const buttons = data?.buttons;",
        "const cardId = data?.cardid;",
        "const icons = data?.icons;",
        "const mblogButtons = data?.mblog_buttons;",
        "const picBgNew = data?.pic_bg_new;",
        "const avatarGjId = user?.avatargj_id;",
        "const avatarExtendInfo = user?.avatar_extend_info;",
        "const userCardId = user?.cardid;",
        "const userIcons = user?.icons;",
        "const memberType = user?.mbtype;",
    )
    if marker in block:
        if block.count(marker) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo removeAvatar single-read cache structure drift")
        if "if (data?.block_card_bg)" in block or "if (user?.avatargj_id)" in block:
            raise ValueError("Weibo repeated removeAvatar property reads remain")
        return source
    expected_old = (
        "function removeAvatar(data, user = data?.user) {",
        "if (data?.block_card_bg)",
        "if (data?.buttons)",
        "if (data?.cardid)",
        "if (data?.icons)",
        "if (data?.mblog_buttons)",
        "if (data?.pic_bg_new)",
        "if (user?.avatargj_id)",
        "if (user?.avatar_extend_info)",
        "if (user?.cardid)",
        "if (user?.icons)",
        "if (user?.mbtype)",
    )
    if any(token not in block for token in expected_old):
        raise ValueError("Weibo removeAvatar property-cache source structure drift")
    source = source[:start] + REMOVE_AVATAR_HELPER_PROPERTY_CACHE_NEW + source[end:]
    return source



COMMENT_DECORATION_SINGLE_READ_MARKER = "// loon-change: Weibo comment data decoration single-read cache v1"
ROOT_COMMENT_DECORATION_SINGLE_READ_MARKER = "// loon-change: Weibo root-comment decoration single-read cache v1"
REPLY_DECORATION_SINGLE_READ_MARKER = "// loon-change: Weibo reply-comment decoration single-read cache v1"
ROOT_COMMENT_BUBBLE_SINGLE_READ_MARKER = "// loon-change: Weibo rootComment bubble single-read cache v1"

COMMENT_DECORATION_OLD_TOP = """            // 评论气泡
            if (commentData?.comment_bubble) {
              modified = true;
              delete commentData.comment_bubble;
            }
            // 评论弹幕
            if (commentData?.comment_bullet_screens_message) {
              modified = true;
              delete commentData.comment_bullet_screens_message;
            }
            // 热评小图标 弹幕 首评
            if (commentData?.hot_icon) {
              modified = true;
              delete commentData.hot_icon;
            }
            // 会员气泡按钮
            if (commentData?.vip_button) {
              modified = true;
              delete commentData.vip_button;
            }"""
COMMENT_DECORATION_NEW_TOP = """            // loon-change: Weibo comment data decoration single-read cache v1
            // 评论气泡
            const commentBubble = commentData?.comment_bubble;
            if (commentBubble) {
              modified = true;
              delete commentData.comment_bubble;
            }
            // 评论弹幕
            const commentBulletMessage = commentData?.comment_bullet_screens_message;
            if (commentBulletMessage) {
              modified = true;
              delete commentData.comment_bullet_screens_message;
            }
            // 热评小图标 弹幕 首评
            const commentHotIcon = commentData?.hot_icon;
            if (commentHotIcon) {
              modified = true;
              delete commentData.hot_icon;
            }
            // 会员气泡按钮
            const commentVipButton = commentData?.vip_button;
            if (commentVipButton) {
              modified = true;
              delete commentData.vip_button;
            }"""
COMMENT_DECORATION_OLD_ROOT = """          // 评论气泡
          if (item?.comment_bubble) {
            modified = true;
            delete item.comment_bubble;
          }
          // 评论弹幕
          if (item?.comment_bullet_screens_message) {
            modified = true;
            delete item.comment_bullet_screens_message;
          }
          // 热评小图标 弹幕 首评
          if (item?.hot_icon) {
            modified = true;
            delete item.hot_icon;
          }
          // 会员气泡按钮
          if (item?.vip_button) {
            modified = true;
            delete item.vip_button;
          }"""
COMMENT_DECORATION_NEW_ROOT = """          // loon-change: Weibo root-comment decoration single-read cache v1
          // 评论气泡
          const rootCommentBubble = item?.comment_bubble;
          if (rootCommentBubble) {
            modified = true;
            delete item.comment_bubble;
          }
          // 评论弹幕
          const rootCommentBulletMessage = item?.comment_bullet_screens_message;
          if (rootCommentBulletMessage) {
            modified = true;
            delete item.comment_bullet_screens_message;
          }
          // 热评小图标 弹幕 首评
          const rootCommentHotIcon = item?.hot_icon;
          if (rootCommentHotIcon) {
            modified = true;
            delete item.hot_icon;
          }
          // 会员气泡按钮
          const rootCommentVipButton = item?.vip_button;
          if (rootCommentVipButton) {
            modified = true;
            delete item.vip_button;
          }"""
COMMENT_DECORATION_OLD_REPLIES = """        if (item?.user?.icons) {
          modified = true;
          delete item.user.icons;
        }
        if (item?.reply_comment?.comment_badge) {
          modified = true;
          delete item.reply_comment.comment_badge;
        }"""
COMMENT_DECORATION_NEW_REPLIES = """        // loon-change: Weibo reply-comment decoration single-read cache v1
        const replyUser = item?.user;
        const replyUserIcons = replyUser?.icons;
        if (replyUserIcons) {
          modified = true;
          delete replyUser.icons;
        }
        const replyComment = item?.reply_comment;
        const replyCommentBadge = replyComment?.comment_badge;
        if (replyCommentBadge) {
          modified = true;
          delete replyComment.comment_badge;
        }"""
COMMENT_DECORATION_OLD_ROOT_COMMENT = """    if (obj?.rootComment) {
      if (obj?.rootComment?.comment_bubble) {
        modified = true;
        delete obj.rootComment.comment_bubble;
      }
    }"""
COMMENT_DECORATION_NEW_ROOT_COMMENT = """    // loon-change: Weibo rootComment bubble single-read cache v1
    const rootComment = obj?.rootComment;
    const rootCommentBubble = rootComment?.comment_bubble;
    if (rootCommentBubble) {
      modified = true;
      delete rootComment.comment_bubble;
    }"""

def optimize_comment_decoration_single_read(source):
    """Cache frequently removed Weibo comment decoration values once before deletion."""
    markers = (
        COMMENT_DECORATION_SINGLE_READ_MARKER,
        ROOT_COMMENT_DECORATION_SINGLE_READ_MARKER,
        REPLY_DECORATION_SINGLE_READ_MARKER,
        ROOT_COMMENT_BUBBLE_SINGLE_READ_MARKER,
    )
    required = (
        "const commentBubble = commentData?.comment_bubble;",
        "const commentBulletMessage = commentData?.comment_bullet_screens_message;",
        "const commentHotIcon = commentData?.hot_icon;",
        "const commentVipButton = commentData?.vip_button;",
        "const rootCommentBubble = item?.comment_bubble;",
        "const rootCommentBulletMessage = item?.comment_bullet_screens_message;",
        "const rootCommentHotIcon = item?.hot_icon;",
        "const rootCommentVipButton = item?.vip_button;",
        "const replyUser = item?.user;",
        "const replyUserIcons = replyUser?.icons;",
        "const replyComment = item?.reply_comment;",
        "const replyCommentBadge = replyComment?.comment_badge;",
        "const rootComment = obj?.rootComment;",
        "const rootCommentBubble = rootComment?.comment_bubble;",
    )
    if any(marker in source for marker in markers):
        if any(source.count(marker) != 1 for marker in markers) or any(token not in source for token in required):
            raise ValueError("Weibo comment decoration single-read cache structure drift")
        old_patterns = (
            "if (commentData?.comment_bubble)",
            "if (commentData?.comment_bullet_screens_message)",
            "if (commentData?.hot_icon)",
            "if (commentData?.vip_button)",
            "if (item?.comment_bubble)",
            "if (item?.comment_bullet_screens_message)",
            "if (item?.hot_icon)",
            "if (item?.vip_button)",
            "if (item?.user?.icons)",
            "if (item?.reply_comment?.comment_badge)",
            "if (obj?.rootComment?.comment_bubble)",
        )
        if any(token in source for token in old_patterns):
            raise ValueError("Weibo repeated comment decoration property reads remain")
        return source

    replacements = (
        (COMMENT_DECORATION_OLD_TOP, COMMENT_DECORATION_NEW_TOP, "datas comment decorations"),
        (COMMENT_DECORATION_OLD_ROOT, COMMENT_DECORATION_NEW_ROOT, "root comment decorations"),
        (COMMENT_DECORATION_OLD_REPLIES, COMMENT_DECORATION_NEW_REPLIES, "reply comment decorations"),
        (COMMENT_DECORATION_OLD_ROOT_COMMENT, COMMENT_DECORATION_NEW_ROOT_COMMENT, "rootComment bubble"),
    )
    for old, new, label in replacements:
        if source.count(old) != 1:
            raise ValueError("Weibo " + label + " cache anchor drift")
        source = source.replace(old, new, 1)
    if any(source.count(marker) != 1 for marker in markers) or any(token not in source for token in required):
        raise ValueError("Weibo comment decoration single-read cache postcondition failed")
    return source


COMMENT_ARRAY_REFERENCE_CACHE_MARKER = "// loon-change: Weibo comment top-level array reference cache v1"

def optimize_comment_array_reference_cache(source):
    """Read the mutually exclusive Weibo comment response arrays once per tested branch."""
    start = '} else if (url.includes("/2/comments/build_comments")) {'
    end = '} else if (url.includes("/2/container/asyn")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo comment-array cache route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        COMMENT_ARRAY_REFERENCE_CACHE_MARKER,
        "const commentDatas = obj?.datas;",
        "let rootComments;",
        "let replyComments;",
        "const __loonSource30 = commentDatas;",
        "const __loonSource29 = rootComments;",
    )
    if COMMENT_ARRAY_REFERENCE_CACHE_MARKER in block:
        if block.count(COMMENT_ARRAY_REFERENCE_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo comment-array reference cache structure drift")
        reply_compaction_removed = REPLY_COMMENT_NOOP_COMPACTION_MARKER in block
        if reply_compaction_removed:
            if ("for (let __loonRead28 = 0; __loonRead28 < replyCommentsLength; __loonRead28++) {" not in block
                    or "const item = replyComments[__loonRead28];" not in block
                    or "const __loonSource28 = replyComments;" in block
                    or "__loonSource28[__loonWrite28++] = item;" in block):
                raise ValueError("Weibo reply-comment read-only traversal structure drift")
        elif "const __loonSource28 = replyComments;" not in block:
            raise ValueError("Weibo reply-comment array reference cache is missing")
        branch_shapes = (
            ("if (commentDatas?.length > 0)", "if (commentDatasLength > 0)"),
            ("(rootComments = obj?.root_comments)?.length > 0",
             "(rootComments = obj?.root_comments) && (rootCommentsLength = rootComments.length) > 0"),
            ("(replyComments = obj?.comments)?.length > 0",
             "(replyComments = obj?.comments) && (replyCommentsLength = replyComments.length) > 0"),
        )
        if any(not any(token in block for token in variants) for variants in branch_shapes):
            raise ValueError("Weibo comment-array reference cache branch structure drift")
        old = (
            "if (obj?.datas?.length > 0)",
            "obj?.root_comments?.length > 0",
            "obj?.comments?.length > 0",
            "const __loonSource30 = obj.datas;",
            "const __loonSource29 = obj.root_comments;",
            "const __loonSource28 = obj.comments;",
        )
        if any(token in block for token in old):
            raise ValueError("Weibo repeated top-level comment array reads remain")
        return source
    replacements = (
        ("    if (obj?.datas?.length > 0) {",
         "    // loon-change: Weibo comment top-level array reference cache v1\n"
         "    const commentDatas = obj?.datas;\n"
         "    let rootComments;\n"
         "    let replyComments;\n"
         "    if (commentDatas?.length > 0) {"),
        ("    } else if (obj?.root_comments?.length > 0) {",
         "    } else if ((rootComments = obj?.root_comments)?.length > 0) {"),
        ("    } else if (obj?.comments?.length > 0) {",
         "    } else if ((replyComments = obj?.comments)?.length > 0) {"),
        ("      const __loonSource30 = obj.datas;", "      const __loonSource30 = commentDatas;"),
        ("      const __loonSource29 = obj.root_comments;", "      const __loonSource29 = rootComments;"),
        ("      const __loonSource28 = obj.comments;", "      const __loonSource28 = replyComments;"),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo comment-array cache anchor drift: " + old[:70])
        block = block.replace(old, new, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo comment-array reference cache postcondition failed")
    return source[:left] + block + source[right:]




PROFILE_ME_ARRAY_CACHE_MARKER = "// loon-change: Weibo profile/me nested array cache v1"

def optimize_profile_me_array_cache(source):
    """Cache Weibo profile/me arrays while preserving in-place filtering and order."""
    start = '} else if (url.includes("/2/profile/me")) {'
    end = '} else if (url.includes("/2/profile/statuses/tab")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo profile/me route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        PROFILE_ME_ARRAY_CACHE_MARKER,
        "const profileMeItems = obj?.items;",
        "const profileMeItemsLength = profileMeItems?.length || 0;",
        "const __loonLength16 = profileMeItemsLength;",
        "const mineItems = item?.items;",
        "const mineItemsLength = mineItems?.length || 0;",
        "for (let mineIndex = 0; mineIndex < mineItemsLength; mineIndex++)",
        "const d = mineItems[mineIndex];",
        "const topItems = item?.items;",
        "const topItemsLength = topItems?.length || 0;",
        "for (let topItemsRead = 0; topItemsRead < topItemsLength; topItemsRead++)",
        "topItems.length = topItemsWrite;",
    )
    forbidden = (
        "if (obj?.items?.length > 0)",
        "for (let d of item.items)",
        "if (item?.items?.length > 0)",
        "compactInPlace(item.items",
    )
    if PROFILE_ME_ARRAY_CACHE_MARKER in block:
        if block.count(PROFILE_ME_ARRAY_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo profile/me cache marker/structure drift")
        if any(token in block for token in forbidden):
            raise ValueError("Weibo repeated profile/me array reads remain")
        return source

    block = block.replace(start, start + "\n     " + PROFILE_ME_ARRAY_CACHE_MARKER, 1)
    replacements = (
        (
            "    if (obj?.items?.length > 0) {\n"
            "      const __loonSource16 = obj.items;\n"
            "      let __loonWrite16 = 0;\n"
            "      const __loonLength16 = __loonSource16.length;",
            "    const profileMeItems = obj?.items;\n"
            "    const profileMeItemsLength = profileMeItems?.length || 0;\n"
            "    if (profileMeItemsLength > 0) {\n"
            "      const __loonSource16 = profileMeItems;\n"
            "      let __loonWrite16 = 0;\n"
            "      const __loonLength16 = profileMeItemsLength;",
        ),
        (
            "          if (item?.items?.length > 0) {\n"
            "            for (let d of item.items) {\n"
            "              if (d.itemId === \"mainnums_friends\") {",
            "          const mineItems = item?.items;\n"
            "          const mineItemsLength = mineItems?.length || 0;\n"
            "          if (mineItemsLength > 0) {\n"
            "            for (let mineIndex = 0; mineIndex < mineItemsLength; mineIndex++) {\n"
            "              const d = mineItems[mineIndex];\n"
            "              if (d.itemId === \"mainnums_friends\") {",
        ),
        (
            "          if (item?.items?.length > 0) {\n"
            "            compactInPlace(item.items, i =>\n"
            "            i.itemId === \"100505_-_album\" ||\n"
            "            i.itemId === \"100505_-_like\" ||\n"
            "            i.itemId === \"100505_-_watchhistory\" ||\n"
            "            i.itemId === \"100505_-_draft\"\n"
            "          );\n"
            "          }",
            "          const topItems = item?.items;\n"
            "          const topItemsLength = topItems?.length || 0;\n"
            "          if (topItemsLength > 0) {\n"
            "            let topItemsWrite = 0;\n"
            "            for (let topItemsRead = 0; topItemsRead < topItemsLength; topItemsRead++) {\n"
            "              const topItem = topItems[topItemsRead];\n"
            "              if (topItem.itemId === \"100505_-_album\" ||\n"
            "                  topItem.itemId === \"100505_-_like\" ||\n"
            "                  topItem.itemId === \"100505_-_watchhistory\" ||\n"
            "                  topItem.itemId === \"100505_-_draft\") {\n"
            "                if (topItemsWrite !== topItemsRead) topItems[topItemsWrite] = topItem;\n"
            "                topItemsWrite++;\n"
            "              }\n"
            "            }\n"
            "            topItems.length = topItemsWrite;\n"
            "            if (topItemsWrite !== topItemsLength) modified = true;\n"
            "          }",
        ),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo profile/me cache anchor drift: " + old[:80])
        block = block.replace(old, new, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo profile/me cache postcondition failed")
    if any(token in block for token in forbidden):
        raise ValueError("Weibo repeated profile/me array reads remain")
    return source[:left] + block + source[right:]



PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER = "// loon-change: Weibo profile/statuses tab array cache v1"

def optimize_profile_statuses_tab_array_cache(source):
    """Cache profile/statuses/tab arrays and mblog references within the selected route."""
    start = '} else if (url.includes("/2/profile/statuses/tab")) {'
    end = '} else if (url.includes("/2/profile/userinfo")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo profile/statuses-tab route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER,
        "const profileStatusCards = obj?.cards;",
        "const profileStatusCardsLength = profileStatusCards?.length || 0;",
        "const __loonLength15 = profileStatusCardsLength;",
        "const cardGroup = card?.card_group;",
        "const cardGroupLength = cardGroup?.length || 0;",
        "const __loonLength14 = cardGroupLength;",
        "const groupMblog = group?.mblog;",
        "removeAvatar(groupMblog);",
        "removeVoteInfo(groupMblog);",
        "const cardMblog = card?.mblog;",
        "removeAvatar(cardMblog);",
        "removeVoteInfo(cardMblog);",
    )
    forbidden = (
        "if (obj?.cards?.length > 0)",
        "const __loonSource15 = obj.cards;",
        "if (card?.card_group?.length > 0)",
        "const __loonSource14 = card.card_group;",
        "if (group?.mblog)",
        "removeAvatar(group?.mblog);",
        "removeVoteInfo(group?.mblog);",
        "if (card?.mblog)",
        "removeAvatar(card?.mblog);",
        "removeVoteInfo(card?.mblog);",
    )
    if PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER in block:
        if block.count(PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo profile/statuses-tab cache marker/structure drift")
        if any(token in block for token in forbidden):
            raise ValueError("Weibo repeated profile/statuses-tab property reads remain")
        return source

    block = block.replace(start, start + "\n     " + PROFILE_STATUSES_TAB_ARRAY_CACHE_MARKER, 1)
    old = (
        "    if (obj?.cards?.length > 0) {\n"
        "      const __loonSource15 = obj.cards;\n"
        "      let __loonWrite15 = 0;\n"
        "      const __loonLength15 = __loonSource15.length;\n"
        "      for (let __loonRead15 = 0; __loonRead15 < __loonLength15; __loonRead15++) {\n"
        "        let card = __loonSource15[__loonRead15];\n"
        "        if (card?.card_group?.length > 0) {\n"
        "          const __loonSource14 = card.card_group;\n"
        "          let __loonWrite14 = 0;\n"
        "          const __loonLength14 = __loonSource14.length;\n"
        "          for (let __loonRead14 = 0; __loonRead14 < __loonLength14; __loonRead14++) {\n"
        "            let group = __loonSource14[__loonRead14];\n"
        "            let cardType = group.card_type;\n"
        "            // 22那年今天\n"
        "            if (cardType === 22) {\n"
        "              continue;\n"
        "            }\n"
        "            if (group?.mblog) {\n"
        "              // 卡片挂件,关注按钮\n"
        "              removeAvatar(group?.mblog);\n"
        "              // 投票窗口\n"
        "              removeVoteInfo(group?.mblog);\n"
        "            }\n"
        "            __loonSource14[__loonWrite14++] = group;\n"
        "          }\n"
        "          __loonSource14.length = __loonWrite14;\n"
        "          if (__loonWrite14 !== __loonLength14) modified = true;\n"
        "          __loonSource15[__loonWrite15++] = card;\n"
        "        } else {\n"
        "          if (card?.mblog) {\n"
        "            // 卡片挂件,关注按钮\n"
        "            removeAvatar(card?.mblog);\n"
        "            // 投票窗口\n"
        "            removeVoteInfo(card?.mblog);\n"
        "          }\n"
        "          __loonSource15[__loonWrite15++] = card;\n"
        "        }\n"
        "      }\n"
        "      __loonSource15.length = __loonWrite15;\n"
        "      if (__loonWrite15 !== __loonLength15) modified = true;\n"
        "    }"
    )
    new = (
        "    const profileStatusCards = obj?.cards;\n"
        "    const profileStatusCardsLength = profileStatusCards?.length || 0;\n"
        "    if (profileStatusCardsLength > 0) {\n"
        "      const __loonSource15 = profileStatusCards;\n"
        "      let __loonWrite15 = 0;\n"
        "      const __loonLength15 = profileStatusCardsLength;\n"
        "      for (let __loonRead15 = 0; __loonRead15 < __loonLength15; __loonRead15++) {\n"
        "        let card = __loonSource15[__loonRead15];\n"
        "        const cardGroup = card?.card_group;\n"
        "        const cardGroupLength = cardGroup?.length || 0;\n"
        "        if (cardGroupLength > 0) {\n"
        "          const __loonSource14 = cardGroup;\n"
        "          let __loonWrite14 = 0;\n"
        "          const __loonLength14 = cardGroupLength;\n"
        "          for (let __loonRead14 = 0; __loonRead14 < __loonLength14; __loonRead14++) {\n"
        "            let group = __loonSource14[__loonRead14];\n"
        "            let cardType = group.card_type;\n"
        "            // 22那年今日\n"
        "            if (cardType === 22) {\n"
        "              continue;\n"
        "            }\n"
        "            const groupMblog = group?.mblog;\n"
        "            if (groupMblog) {\n"
        "              // 卡片挂件,关注按钮\n"
        "              removeAvatar(groupMblog);\n"
        "              // 投票窗口\n"
        "              removeVoteInfo(groupMblog);\n"
        "            }\n"
        "            __loonSource14[__loonWrite14++] = group;\n"
        "          }\n"
        "          __loonSource14.length = __loonWrite14;\n"
        "          if (__loonWrite14 !== __loonLength14) modified = true;\n"
        "          __loonSource15[__loonWrite15++] = card;\n"
        "        } else {\n"
        "          const cardMblog = card?.mblog;\n"
        "          if (cardMblog) {\n"
        "            // 卡片挂件,关注按钮\n"
        "            removeAvatar(cardMblog);\n"
        "            // 投票窗口\n"
        "            removeVoteInfo(cardMblog);\n"
        "          }\n"
        "          __loonSource15[__loonWrite15++] = card;\n"
        "        }\n"
        "      }\n"
        "      __loonSource15.length = __loonWrite15;\n"
        "      if (__loonWrite15 !== __loonLength15) modified = true;\n"
        "    }"
    )
    if block.count(old) != 1:
        raise ValueError("Weibo profile/statuses-tab cache anchor drift")
    block = block.replace(old, new, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo profile/statuses-tab cache postcondition failed")
    if any(token in block for token in forbidden):
        raise ValueError("Weibo repeated profile/statuses-tab property reads remain")
    return source[:left] + block + source[right:]


COMMENT_COMPACTION_WRITE_ELISION_MARKER = "// loon-change: Weibo comment compaction no-op write elision v1"

def optimize_comment_compaction_write_elision(source):
    """Avoid same-index item writes and no-op truncation in comment-array compaction."""
    start = '} else if (url.includes("/2/comments/build_comments")) {'
    end = '} else if (url.includes("/2/container/asyn")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo comment-compaction write-elision route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        COMMENT_COMPACTION_WRITE_ELISION_MARKER,
        "if (__loonWrite30 !== __loonRead30) {",
        "__loonSource30[__loonWrite30] = item;",
        "__loonWrite30++;",
        "if (__loonWrite29 !== __loonRead29) {",
        "__loonSource29[__loonWrite29] = item;",
        "__loonWrite29++;",
        "if (__loonWrite30 !== __loonLength30) {",
        "__loonSource30.length = __loonWrite30;",
        "if (__loonWrite29 !== __loonLength29) {",
        "__loonSource29.length = __loonWrite29;",
    )
    stale = (
        "__loonSource30[__loonWrite30++] = item;",
        "__loonSource29[__loonWrite29++] = item;",
        "__loonSource30.length = __loonWrite30;\n      if (__loonWrite30 !== __loonLength30) modified = true;",
        "__loonSource29.length = __loonWrite29;\n      if (__loonWrite29 !== __loonLength29) modified = true;",
    )
    if COMMENT_COMPACTION_WRITE_ELISION_MARKER in block:
        if (block.count(COMMENT_COMPACTION_WRITE_ELISION_MARKER) != 1
                or any(token not in block for token in required)
                or any(token in block for token in stale)):
            raise ValueError("Weibo comment-compaction write-elision marker/structure drift")
        return source

    if "// loon-change: Weibo comment top-level array length cache v1" not in block:
        raise ValueError("Weibo comment-compaction write-elision prerequisite drift")
    replacements = (
        (
            "            __loonSource30[__loonWrite30++] = item;",
            "            if (__loonWrite30 !== __loonRead30) {\n"
            "              __loonSource30[__loonWrite30] = item;\n"
            "            }\n"
            "            __loonWrite30++;",
        ),
        (
            "          __loonSource29[__loonWrite29++] = item;",
            "          if (__loonWrite29 !== __loonRead29) {\n"
            "            __loonSource29[__loonWrite29] = item;\n"
            "          }\n"
            "          __loonWrite29++;",
        ),
        (
            "      __loonSource30.length = __loonWrite30;\n"
            "      if (__loonWrite30 !== __loonLength30) modified = true;",
            "      if (__loonWrite30 !== __loonLength30) {\n"
            "        __loonSource30.length = __loonWrite30;\n"
            "        modified = true;\n"
            "      }",
        ),
        (
            "      __loonSource29.length = __loonWrite29;\n"
            "      if (__loonWrite29 !== __loonLength29) modified = true;",
            "      if (__loonWrite29 !== __loonLength29) {\n"
            "        __loonSource29.length = __loonWrite29;\n"
            "        modified = true;\n"
            "      }",
        ),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo comment-compaction write-elision anchor drift: " + old[:70])
        block = block.replace(old, new, 1)
    marker_anchor = "    // 评论区\n"
    if block.count(marker_anchor) != 1:
        raise ValueError("Weibo comment-compaction write-elision marker anchor drift")
    block = block.replace(marker_anchor, marker_anchor + "    " + COMMENT_COMPACTION_WRITE_ELISION_MARKER + "\n", 1)
    if any(token not in block for token in required) or any(token in block for token in stale):
        raise ValueError("Weibo comment-compaction write-elision postcondition failed")
    return source[:left] + block + source[right:]


COMMENT_ARRAY_LENGTH_CACHE_MARKER = "// loon-change: Weibo comment top-level array length cache v1"

def optimize_comment_array_length_cache(source):
    """Read each selected top-level comment-array length once, including branch selection."""
    start = '} else if (url.includes("/2/comments/build_comments")) {'
    end = '} else if (url.includes("/2/container/asyn")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo comment-array length-cache route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        COMMENT_ARRAY_LENGTH_CACHE_MARKER,
        "const commentDatas = obj?.datas;",
        "const commentDatasLength = commentDatas?.length || 0;",
        "let rootCommentsLength = 0;",
        "let replyCommentsLength = 0;",
        "if (commentDatasLength > 0)",
        "(rootCommentsLength = rootComments.length) > 0",
        "(replyCommentsLength = replyComments.length) > 0",
        "const __loonLength30 = commentDatasLength;",
        "const __loonLength29 = rootCommentsLength;",
    )
    if COMMENT_ARRAY_LENGTH_CACHE_MARKER in block:
        if block.count(COMMENT_ARRAY_LENGTH_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo comment-array length-cache marker/structure drift")
        if REPLY_COMMENT_NOOP_COMPACTION_MARKER in block:
            if ("for (let __loonRead28 = 0; __loonRead28 < replyCommentsLength; __loonRead28++) {" not in block
                    or "const item = replyComments[__loonRead28];" not in block):
                raise ValueError("Weibo reply-comment length snapshot compatibility structure drift")
        elif "const __loonLength28 = replyCommentsLength;" not in block:
            raise ValueError("Weibo reply-comment length snapshot is missing")
        repeated = (
            "if (commentDatas?.length > 0)",
            "(rootComments = obj?.root_comments)?.length > 0",
            "(replyComments = obj?.comments)?.length > 0",
            "const __loonLength30 = __loonSource30.length;",
            "const __loonLength29 = __loonSource29.length;",
            "const __loonLength28 = __loonSource28.length;",
        )
        if any(token in block for token in repeated):
            raise ValueError("Weibo repeated top-level comment-array length reads remain")
        return optimize_comment_compaction_write_elision(source)

    replacements = (
        (
            "    const commentDatas = obj?.datas;\n"
            "    let rootComments;\n"
            "    let replyComments;\n"
            "    if (commentDatas?.length > 0) {",
            "    const commentDatas = obj?.datas;\n"
            "    // loon-change: Weibo comment top-level array length cache v1\n"
            "    const commentDatasLength = commentDatas?.length || 0;\n"
            "    let rootComments;\n"
            "    let rootCommentsLength = 0;\n"
            "    let replyComments;\n"
            "    let replyCommentsLength = 0;\n"
            "    if (commentDatasLength > 0) {",
        ),
        (
            "    } else if ((rootComments = obj?.root_comments)?.length > 0) {",
            "    } else if ((rootComments = obj?.root_comments) && (rootCommentsLength = rootComments.length) > 0) {",
        ),
        (
            "    } else if ((replyComments = obj?.comments)?.length > 0) {",
            "    } else if ((replyComments = obj?.comments) && (replyCommentsLength = replyComments.length) > 0) {",
        ),
        ("      const __loonLength30 = __loonSource30.length;", "      const __loonLength30 = commentDatasLength;"),
        ("      const __loonLength29 = __loonSource29.length;", "      const __loonLength29 = rootCommentsLength;"),
        ("      const __loonLength28 = __loonSource28.length;", "      const __loonLength28 = replyCommentsLength;"),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo comment-array length-cache anchor drift: " + old[:75])
        block = block.replace(old, new, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo comment-array length-cache postcondition failed")
    repeated = (
        "if (commentDatas?.length > 0)",
        "(rootComments = obj?.root_comments)?.length > 0",
        "(replyComments = obj?.comments)?.length > 0",
        "const __loonLength30 = __loonSource30.length;",
        "const __loonLength29 = __loonSource29.length;",
        "const __loonLength28 = __loonSource28.length;",
    )
    if any(token in block for token in repeated):
        raise ValueError("Weibo repeated top-level comment-array length reads remain")
    return optimize_comment_compaction_write_elision(source[:left] + block + source[right:])




REPLY_COMMENT_NOOP_COMPACTION_MARKER = "// loon-change: Weibo reply-comment no-op array compaction removed v1"

def optimize_reply_comment_noop_compaction(source):
    """Remove same-index writes from the reply-comment cleanup-only traversal."""
    start = '} else if (url.includes("/2/comments/build_comments")) {'
    end = '} else if (url.includes("/2/container/asyn")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo reply-comment no-op compaction route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]

    required = (
        REPLY_COMMENT_NOOP_COMPACTION_MARKER,
        "for (let __loonRead28 = 0; __loonRead28 < replyCommentsLength; __loonRead28++) {",
        "const item = replyComments[__loonRead28];",
        "const replyUser = item?.user;",
        "const replyUserIcons = replyUser?.icons;",
        "const replyComment = item?.reply_comment;",
        "const replyCommentBadge = replyComment?.comment_badge;",
    )
    forbidden = (
        "const __loonSource28 = replyComments;",
        "let __loonWrite28 = 0;",
        "const __loonLength28 = replyCommentsLength;",
        "__loonSource28[__loonWrite28++] = item;",
        "__loonSource28.length = __loonWrite28;",
        "if (__loonWrite28 !== __loonLength28) modified = true;",
    )

    if REPLY_COMMENT_NOOP_COMPACTION_MARKER in block:
        if block.count(REPLY_COMMENT_NOOP_COMPACTION_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo reply-comment no-op compaction marker/structure drift")
        if any(token in block for token in forbidden):
            raise ValueError("Weibo redundant reply-comment array writes remain")
        return source

    old_prefix = """      const __loonSource28 = replyComments;
      let __loonWrite28 = 0;
      const __loonLength28 = replyCommentsLength;
      for (let __loonRead28 = 0; __loonRead28 < __loonLength28; __loonRead28++) {
        let item = __loonSource28[__loonRead28];
"""
    old_suffix = """        __loonSource28[__loonWrite28++] = item;
      }
      __loonSource28.length = __loonWrite28;
      if (__loonWrite28 !== __loonLength28) modified = true;"""
    if block.count(old_prefix) != 1 or block.count(old_suffix) != 1:
        raise ValueError("Weibo reply-comment no-op compaction anchor drift")
    body_start = block.index(old_prefix) + len(old_prefix)
    body_end = block.index(old_suffix, body_start)
    body = block[body_start:body_end]
    if any(token in body for token in ("__loonSource28", "__loonWrite28", "__loonLength28")):
        raise ValueError("Weibo reply-comment loop body depends on compaction state")
    new_prefix = """      // loon-change: Weibo reply-comment no-op array compaction removed v1
      for (let __loonRead28 = 0; __loonRead28 < replyCommentsLength; __loonRead28++) {
        const item = replyComments[__loonRead28];
"""
    new_block = block.replace(old_prefix + body + old_suffix, new_prefix + body + "      }", 1)
    if new_block.count(REPLY_COMMENT_NOOP_COMPACTION_MARKER) != 1:
        raise ValueError("Weibo reply-comment no-op compaction postcondition failed")
    if any(token in new_block for token in forbidden) or any(token not in new_block for token in required):
        raise ValueError("Weibo reply-comment no-op compaction postcondition failed")
    return source[:left] + new_block + source[right:]


FOLLOWING_TIMELINE_DATA_CACHE_MARKER = "// loon-change: Weibo following timeline nested reference cache v1"

def optimize_following_timeline_data_cache(source):
    """Cache the high-frequency following-feed item and nested response references."""
    start = '} else if (url.includes("/2/statuses/container_timeline?") || url.includes("/2/statuses/container_timeline_unread")) {'
    end = '} else if (url.includes("/2/statuses/container_timeline_topic")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo following timeline cache route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        FOLLOWING_TIMELINE_DATA_CACHE_MARKER,
        "const timelineItems = obj?.items;",
        "const timelineItemsLength = timelineItems?.length || 0;",
        "const __loonSource2 = timelineItems;",
        "const __loonLength2 = timelineItemsLength;",
        "const itemData = item?.data;",
        "const itemTitle = itemData?.title;",
        "const screenNameSuffixNew = itemData?.screen_name_suffix_new;",
        "const itemUser = itemData?.user;",
        "const tagStruct = itemData?.tag_struct;",
        "removeFeedAd(itemData);",
        "removeVoteInfo(itemData);",
    )
    if FOLLOWING_TIMELINE_DATA_CACHE_MARKER in block:
        if block.count(FOLLOWING_TIMELINE_DATA_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo following timeline cache structure drift")
        stripped = block.replace("const itemData = item?.data;", "")
        if any(token in stripped for token in ("item?.data", "item.data", "obj?.items?.length", "const __loonLength2 = __loonSource2.length;")):
            raise ValueError("Weibo following timeline repeated data/array reads remain")
        return source
    replacements = (
        ("    if (obj?.items?.length > 0) {",
         "    const timelineItems = obj?.items;\n"
         "    const timelineItemsLength = timelineItems?.length || 0;\n"
         "    if (timelineItemsLength > 0) {"),
        ("      const __loonSource2 = obj.items;", "      const __loonSource2 = timelineItems;"),
        ("      const __loonLength2 = __loonSource2.length;", "      const __loonLength2 = timelineItemsLength;"),
        ("        let item = __loonSource2[__loonRead2];",
         "        let item = __loonSource2[__loonRead2];\n        const itemData = item?.data;"),
        ("        if (!isAd(item?.data)) {", "        if (!isAd(itemData)) {"),
        ("            removeFeedAd(item?.data);", "            removeFeedAd(itemData);"),
        ("            if (item.data?.title?.structs) {",
         "            const itemTitle = itemData?.title;\n            if (itemTitle?.structs) {"),
        ("            if (item?.data?.action_button_icon_dic) {", "            if (itemData?.action_button_icon_dic) {"),
        ("              delete item.data.action_button_icon_dic;", "              delete itemData.action_button_icon_dic;"),
        ("            removeVoteInfo(item?.data);", "            removeVoteInfo(itemData);"),
        ("            if (item?.data?.screen_name_suffix_new?.length > 0) {\n"
         "              if (item?.data?.screen_name_suffix_new?.[3]?.content === \"快转了\") {",
         "            const screenNameSuffixNew = itemData?.screen_name_suffix_new;\n"
         "            if (screenNameSuffixNew?.length > 0) {\n"
         "              if (screenNameSuffixNew[3]?.content === \"快转了\") {"),
        ("            if (item?.data?.title?.text?.includes(\"精选\")) {", "            if (itemTitle?.text?.includes(\"精选\")) {"),
        ("            if (item?.data?.user?.following === false) {",
         "            const itemUser = itemData?.user;\n            if (itemUser?.following === false) {"),
        ("            if (item?.data?.user?.unfollowing_recom_switch === 1) {\n"
         "              item.data.user.unfollowing_recom_switch = 0;",
         "            if (itemUser?.unfollowing_recom_switch === 1) {\n"
         "              itemUser.unfollowing_recom_switch = 0;"),
        ("            if (item?.data?.tag_struct?.length > 0) {\n"
         "              item.data.tag_struct = [];",
         "            const tagStruct = itemData?.tag_struct;\n"
         "            if (tagStruct?.length > 0) {\n"
         "              itemData.tag_struct = [];"),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo following timeline cache anchor drift: " + old[:75])
        block = block.replace(old, new, 1)
    block = block.replace(start, start + "\n    " + FOLLOWING_TIMELINE_DATA_CACHE_MARKER, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo following timeline cache postcondition failed")
    stripped = block.replace("const itemData = item?.data;", "")
    if any(token in stripped for token in ("item?.data", "item.data", "obj?.items?.length", "const __loonLength2 = __loonSource2.length;")):
        raise ValueError("Weibo following timeline repeated data/array reads remain")
    return source[:left] + block + source[right:]


HOT_TIMELINE_DATA_CACHE_MARKER = "// loon-change: Weibo hot timeline nested reference cache v1"

def optimize_hot_timeline_data_cache(source):
    """Cache item/status arrays, their lengths, and each hot-feed card data reference."""
    start = '} else if (url.includes("/2/statuses/container_timeline_hot") || url.includes("/2/statuses/unread_hot_timeline")) {'
    end = '} else if (url.includes("/2/statuses/container_timeline?") || url.includes("/2/statuses/container_timeline_unread")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo hot timeline cache route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        HOT_TIMELINE_DATA_CACHE_MARKER,
        "const hotItems = obj?.items;",
        "const hotItemsLength = hotItems?.length || 0;",
        "const __loonSource4 = hotItems;",
        "const __loonLength4 = hotItemsLength;",
        "const itemData = item?.data;",
        "if (!isAd(itemData))",
        "removeFeedAd(itemData);",
        "removeVoteInfo(itemData);",
        "const hotStatuses = obj?.statuses;",
        "const hotStatusesLength = hotStatuses?.length || 0;",
        "const __loonSource3 = hotStatuses;",
        "const __loonLength3 = hotStatusesLength;",
    )
    if HOT_TIMELINE_DATA_CACHE_MARKER in block:
        if block.count(HOT_TIMELINE_DATA_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo hot timeline cache structure drift")
        stripped = block.replace("const itemData = item?.data;", "")
        old = ("item?.data", "obj?.items?.length", "obj?.statuses?.length",
               "const __loonLength4 = __loonSource4.length;", "const __loonLength3 = __loonSource3.length;")
        if any(token in stripped for token in old):
            raise ValueError("Weibo hot timeline repeated response reads remain")
        return source
    replacements = (
        ("    if (obj?.items?.length > 0) {",
         "    const hotItems = obj?.items;\n"
         "    const hotItemsLength = hotItems?.length || 0;\n"
         "    if (hotItemsLength > 0) {"),
        ("      const __loonSource4 = obj.items;", "      const __loonSource4 = hotItems;"),
        ("      const __loonLength4 = __loonSource4.length;", "      const __loonLength4 = hotItemsLength;"),
        ("        let item = __loonSource4[__loonRead4];",
         "        let item = __loonSource4[__loonRead4];\n        const itemData = item?.data;"),
        ("        if (!isAd(item?.data)) {", "        if (!isAd(itemData)) {"),
        ("            removeFeedAd(item?.data);", "            removeFeedAd(itemData);"),
        ("            removeVoteInfo(item?.data);", "            removeVoteInfo(itemData);"),
        ("    if (obj?.statuses?.length > 0) {",
         "    const hotStatuses = obj?.statuses;\n"
         "    const hotStatusesLength = hotStatuses?.length || 0;\n"
         "    if (hotStatusesLength > 0) {"),
        ("      const __loonSource3 = obj.statuses;", "      const __loonSource3 = hotStatuses;"),
        ("      const __loonLength3 = __loonSource3.length;", "      const __loonLength3 = hotStatusesLength;"),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo hot timeline cache anchor drift: " + old[:75])
        block = block.replace(old, new, 1)
    block = block.replace(start, start + "\n    " + HOT_TIMELINE_DATA_CACHE_MARKER, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo hot timeline cache postcondition failed")
    stripped = block.replace("const itemData = item?.data;", "")
    if any(token in stripped for token in ("item?.data", "obj?.items?.length", "obj?.statuses?.length",
                                            "const __loonLength4 = __loonSource4.length;",
                                            "const __loonLength3 = __loonSource3.length;")):
        raise ValueError("Weibo hot timeline repeated response reads remain")
    return source[:left] + block + source[right:]


FLOWLIST_ASYN_REFERENCE_CACHE_MARKER = "// loon-change: Weibo flowlist/asyn nested reference cache v1"

def optimize_flowlist_asyn_nested_reference_cache(source):
    """Cache top-level/nested array and card references on Weibo flowlist/asyn paths."""
    asyn_start = '} else if (url.includes("/2/container/asyn")) {'
    asyn_end = '} else if (url.includes("/2/direct_messages/user_list")) {'
    flow_start = '} else if (url.includes("/2/flowlist")) {'
    flow_end = '} else if (url.includes("/2/flowpage")) {'
    if any(source.count(token) != 1 for token in (asyn_start, asyn_end, flow_start, flow_end)):
        raise ValueError("Weibo flowlist/asyn route boundary drift")
    def extract(start, end):
        left = source.index(start)
        right = source.index(end, left + len(start))
        return source[left:right]
    asyn = extract(asyn_start, asyn_end)
    flow = extract(flow_start, flow_end)
    required_asyn = (
        "// loon-change: Weibo container/asyn nested reference cache v1",
        "const asynItems = obj?.items;",
        "const asynItemsLength = asynItems?.length || 0;",
        "const itemData = item?.data;",
        "const itemId = item?.itemId;",
        "const nestedItems = item?.items;",
        "const nestedItemsLength = nestedItems?.length || 0;",
        "const nestedData = nestedItem?.data;",
    )
    required_flow = (
        "// loon-change: Weibo flowlist nested reference cache v1",
        "const flowItems = obj?.items;",
        "const flowItemsLength = flowItems?.length || 0;",
        "const channelInfo = obj?.channelInfo;",
        "const flowChannels = channelInfo?.channels;",
        "const flowChannelCount = flowChannels?.length || 0;",
        "const nestedItems = item?.items;",
        "const nestedItemsLength = nestedItems?.length || 0;",
        "const nestedData = nestedItem?.data;",
        "const flowId = tab?.flowId;",
        "const __loonLength26 = flowChannelCount;",
    )
    if FLOWLIST_ASYN_REFERENCE_CACHE_MARKER in source:
        if source.count(FLOWLIST_ASYN_REFERENCE_CACHE_MARKER) != 1 or any(x not in asyn for x in required_asyn) or any(x not in flow for x in required_flow):
            raise ValueError("Weibo flowlist/asyn reference cache structure drift")
        stripped_asyn = asyn.replace("const itemId = item?.itemId;", "")
        stripped_flow = flow.replace("const flowId = tab?.flowId;", "")
        forbidden_asyn = ("obj?.items?.length", "const __loonSource27 = obj.items;", "item?.items?.length", "for (let i of item.items)", "removeAvatar(i?.data)", "removeVoteInfo(i?.data)", "item?.itemId")
        forbidden_flow = ("obj?.items?.length", "obj?.channelInfo?.channels?.length", "const __loonSource26 = obj.channelInfo.channels;", "item?.items?.length", "for (let i of item.items)", "removeAvatar(i?.data)", "removeVoteInfo(i?.data)", "tab?.flowId")
        if any(x in stripped_asyn for x in forbidden_asyn) or any(x in stripped_flow for x in forbidden_flow):
            raise ValueError("Weibo flowlist/asyn repeated property reads remain")
        return source
    changes_asyn = (
        ("    if (obj?.items?.length > 0) {",
         "    const asynItems = obj?.items;\n"
         "    const asynItemsLength = asynItems?.length || 0;\n"
         "    if (asynItemsLength > 0) {"),
        ("      const __loonSource27 = obj.items;", "      const __loonSource27 = asynItems;"),
        ("      const __loonLength27 = __loonSource27.length;", "      const __loonLength27 = asynItemsLength;"),
        ("        let item = __loonSource27[__loonRead27];\n"
         "        // 关注按钮\n"
         "        removeAvatar(item?.data);\n"
         "        if (/infeed_may_interest_in/.test(item?.itemId)) {",
         "        let item = __loonSource27[__loonRead27];\n"
         "        const itemData = item?.data;\n"
         "        const itemId = item?.itemId;\n"
         "        // 关注按钮\n"
         "        removeAvatar(itemData);\n"
         "        if (/infeed_may_interest_in/.test(itemId)) {"),
        ("        if (item?.itemId === null) {", "        if (itemId === null) {"),
        ("        if (item?.items?.length > 0) {\n"
         "          for (let i of item.items) {\n"
         "            // 背景卡片\n"
         "            removeAvatar(i?.data);\n"
         "            // 投票窗口\n"
         "            removeVoteInfo(i?.data);\n"
         "          }\n"
         "        }",
         "        const nestedItems = item?.items;\n"
         "        const nestedItemsLength = nestedItems?.length || 0;\n"
         "        if (nestedItemsLength > 0) {\n"
         "          for (let nestedIndex = 0; nestedIndex < nestedItemsLength; nestedIndex++) {\n"
         "            const nestedItem = nestedItems[nestedIndex];\n"
         "            const nestedData = nestedItem?.data;\n"
         "            // 背景卡片\n"
         "            removeAvatar(nestedData);\n"
         "            // 投票窗口\n"
         "            removeVoteInfo(nestedData);\n"
         "          }\n"
         "        }"),
    )
    changes_flow = (
        ("    if (obj?.items?.length > 0) {\n"
         "      for (let item of obj.items) {\n"
         "        if (item?.items?.length > 0) {\n"
         "          for (let i of item.items) {\n"
         "            // 背景卡片\n"
         "            removeAvatar(i?.data);\n"
         "            // 投票窗口\n"
         "            removeVoteInfo(i?.data);\n"
         "          }\n"
         "        }\n"
         "      }\n"
         "    }\n"
         "    if (obj?.channelInfo?.channels?.length > 0) {\n"
         "      const __loonSource26 = obj.channelInfo.channels;",
         "    const flowItems = obj?.items;\n"
         "    const flowItemsLength = flowItems?.length || 0;\n"
         "    if (flowItemsLength > 0) {\n"
         "      for (let itemIndex = 0; itemIndex < flowItemsLength; itemIndex++) {\n"
         "        const item = flowItems[itemIndex];\n"
         "        const nestedItems = item?.items;\n"
         "        const nestedItemsLength = nestedItems?.length || 0;\n"
         "        if (nestedItemsLength > 0) {\n"
         "          for (let nestedIndex = 0; nestedIndex < nestedItemsLength; nestedIndex++) {\n"
         "            const nestedItem = nestedItems[nestedIndex];\n"
         "            const nestedData = nestedItem?.data;\n"
         "            // 背景卡片\n"
         "            removeAvatar(nestedData);\n"
         "            // 投票窗口\n"
         "            removeVoteInfo(nestedData);\n"
         "          }\n"
         "        }\n"
         "      }\n"
         "    }\n"
         "    const channelInfo = obj?.channelInfo;\n"
         "    const flowChannels = channelInfo?.channels;\n"
         "    const flowChannelCount = flowChannels?.length || 0;\n"
         "    if (flowChannelCount > 0) {\n"
         "      const __loonSource26 = flowChannels;"),
        ("      const __loonLength26 = __loonSource26.length;", "      const __loonLength26 = flowChannelCount;"),
        ("        let tab = __loonSource26[__loonRead26];\n"
         "        if (/_selfrecomm/.test(tab?.flowId)) {",
         "        let tab = __loonSource26[__loonRead26];\n"
         "        const flowId = tab?.flowId;\n"
         "        if (/_selfrecomm/.test(flowId)) {"),
        ("        } else if (/_chaohua/.test(tab?.flowId)) {",
         "        } else if (/_chaohua/.test(flowId)) {"),
    )
    def patch_block(source_block, changes, label):
        for old, new in changes:
            if source_block.count(old) != 1:
                raise ValueError("Weibo " + label + " cache anchor drift: " + old[:72])
            source_block = source_block.replace(old, new, 1)
        return source_block
    asyn = patch_block(asyn, changes_asyn, "container/asyn")
    flow = patch_block(flow, changes_flow, "flowlist")
    asyn = asyn.replace(asyn_start, asyn_start + "\n    // loon-change: Weibo container/asyn nested reference cache v1", 1)
    flow = flow.replace(flow_start, flow_start + "\n    // loon-change: Weibo flowlist nested reference cache v1", 1)
    if any(x not in asyn for x in required_asyn) or any(x not in flow for x in required_flow):
        raise ValueError("Weibo flowlist/asyn reference-cache postcondition failed")
    result = source[:source.index(asyn_start)] + asyn + source[source.index(asyn_end):source.index(flow_start)] + flow + source[source.index(flow_end):]
    if FLOWLIST_ASYN_REFERENCE_CACHE_MARKER not in result:
        first_line_end = result.find("\n")
        if first_line_end < 0:
            raise ValueError("Weibo flowlist/asyn marker insertion anchor missing")
        result = result[:first_line_end + 1] + FLOWLIST_ASYN_REFERENCE_CACHE_MARKER + "\n" + result[first_line_end + 1:]
    return result



SEARCH_TIMELINE_REFERENCE_CACHE_MARKER = "// loon-change: Weibo search timeline nested reference cache v1"

def optimize_search_timeline_nested_reference_cache(source):
    """Cache search timeline arrays and card data only in branches that consume them."""
    start = '    if (url.includes("container_timeline")) {'
    end = '    } else if (url.includes("finder")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo search timeline route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        SEARCH_TIMELINE_REFERENCE_CACHE_MARKER,
        "const searchItems = obj?.items;",
        "const searchItemsLength = searchItems?.length || 0;",
        "const __loonLength12 = searchItemsLength;",
        "const itemData = item?.data;",
        "const cardData = item?.data;",
        "const cardType = cardData?.card_type;",
        "const groupItems = item?.items;",
        "const groupItemsLength = groupItems?.length || 0;",
        "const innerData = ii?.data;",
        "const innerCardType = innerData?.card_type;",
    )
    if SEARCH_TIMELINE_REFERENCE_CACHE_MARKER in block:
        if block.count(SEARCH_TIMELINE_REFERENCE_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo search timeline cache structure drift")
        stripped = block.replace("const itemData = item?.data;", "").replace("const cardData = item?.data;", "").replace("const innerData = ii?.data;", "")
        forbidden = (
            "obj?.items?.length", "const __loonSource12 = obj.items;",
            "item?.data?.card_type", "item?.data?.cate_id", "item?.data?.hasOwnProperty",
            "item?.items?.length", "const __loonSource11 = item.items;", "ii?.data?.card_type",
        )
        if any(token in stripped for token in forbidden):
            raise ValueError("Weibo search timeline repeated property reads remain")
        return source
    changes = (
        ("      if (obj?.items?.length > 0) {\n"
         "        const __loonSource12 = obj.items;\n"
         "        let __loonWrite12 = 0;\n"
         "        const __loonLength12 = __loonSource12.length;",
         "      const searchItems = obj?.items;\n"
         "      const searchItemsLength = searchItems?.length || 0;\n"
         "      if (searchItemsLength > 0) {\n"
         "        const __loonSource12 = searchItems;\n"
         "        let __loonWrite12 = 0;\n"
         "        const __loonLength12 = searchItemsLength;"),
        ("          if (item?.category === \"feed\") {\n"
         "            if (!isAd(item?.data)) {\n"
         "              // 信息流推广\n"
         "              removeFeedAd(item?.data);",
         "          if (item?.category === \"feed\") {\n"
         "            const itemData = item?.data;\n"
         "            if (!isAd(itemData)) {\n"
         "              // 信息流推广\n"
         "              removeFeedAd(itemData);"),
        ("          } else if (item?.category === \"card\") {\n"
         "            // 19热议等tab 118横版广告图片 206,249横版视频广告 208实况热聊 217错过了热词 236微博趋势 261奥运滚动横幅\n"
         "            if ((item?.data?.card_type === 19 || item?.data?.card_type === 118 || item?.data?.card_type === 206 || item?.data?.card_type === 208 || item?.data?.card_type === 217 || item?.data?.card_type === 236 || item?.data?.card_type === 249 || item?.data?.card_type === 261)) {\n"
         "              continue;\n"
         "            } else if (item?.data?.card_type === 101 && item?.data?.cate_id === \"1114\") {",
         "          } else if (item?.category === \"card\") {\n"
         "            // 19热议等tab 118横版广告图片 206,249横版视频广告 208实况热聊 217错过了热词 236微博趋势 261奥运滚动横幅\n"
         "            const cardData = item?.data;\n"
         "            const cardType = cardData?.card_type;\n"
         "            if ((cardType === 19 || cardType === 118 || cardType === 206 || cardType === 208 || cardType === 217 || cardType === 236 || cardType === 249 || cardType === 261)) {\n"
         "              continue;\n"
         "            } else if (cardType === 101 && cardData?.cate_id === \"1114\") {"),
        ("            } else if (item?.data?.card_type === 196 && item?.data?.hasOwnProperty(\"rank\")) {",
         "            } else if (cardType === 196 && cardData?.hasOwnProperty(\"rank\")) {"),
        ("          } else if (item?.category === \"group\") {\n"
         "            if (item?.items?.length > 0) {\n"
         "              const __loonSource11 = item.items;\n"
         "              let __loonWrite11 = 0;\n"
         "              const __loonLength11 = __loonSource11.length;",
         "          } else if (item?.category === \"group\") {\n"
         "            const groupItems = item?.items;\n"
         "            const groupItemsLength = groupItems?.length || 0;\n"
         "            if (groupItemsLength > 0) {\n"
         "              const __loonSource11 = groupItems;\n"
         "              let __loonWrite11 = 0;\n"
         "              const __loonLength11 = groupItemsLength;"),
        ("                let ii = __loonSource11[__loonRead11];\n"
         "                // 118横版广告图片 182热议话题 217错过了热词 247横版视频广告\n"
         "                if ((ii?.data?.card_type === 118 || ii?.data?.card_type === 182 || ii?.data?.card_type === 217 || ii?.data?.card_type === 247)) {",
         "                let ii = __loonSource11[__loonRead11];\n"
         "                const innerData = ii?.data;\n"
         "                const innerCardType = innerData?.card_type;\n"
         "                // 118横版广告图片 182热议话题 217错过了热词 247横版视频广告\n"
         "                if ((innerCardType === 118 || innerCardType === 182 || innerCardType === 217 || innerCardType === 247)) {"),
    )
    for old, new in changes:
        if block.count(old) != 1:
            raise ValueError("Weibo search timeline cache anchor drift: " + old[:80])
        block = block.replace(old, new, 1)
    block = block.replace(start, start + "\n      " + SEARCH_TIMELINE_REFERENCE_CACHE_MARKER, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo search timeline cache postcondition failed")
    return source[:left] + block + source[right:]


STATUS_EXTEND_MENU_COMPACTION_MARKER = "// loon-change: Weibo status-extend in-place menu compaction v1"
STATUS_EXTEND_MENU_COMPACTION_OLD = "    const item = [\n      \"bubble_guide_data\", // 评论区弹窗\n      \"button_extra_info\", // 推荐评论\n      \"display_info\", // 二楼\n      \"extend_info\", // 拓展卡片\n      \"floating_button\", // 悬浮购物车按钮\n      \"follow_data\", // 关注提醒\n      \"head_cards\", // 超话投票\n      \"highlight\", // 二楼\n      \"interaction_extra_info\", // ai评论\n      \"page_alerts\", // 超话新帖 新用户通知\n      \"reward_info\", // 公益赞赏\n      \"source_tag_struct\" // 二楼\n    ];\n    if (obj) {\n      item.forEach((i) => {\n        delete obj[i];\n      });\n    }\n    if (obj?.custom_action_list?.length > 0) {\n      let newActions = [];\n      for (let item of obj.custom_action_list) {\n        let type = item.type;\n        let add = itemMenusConfig[type];\n        if (type === \"mblog_menus_copy_url\") {\n          newActions.unshift(item);\n        } else if (add) {\n          newActions.push(item);\n        }\n      }\n      obj.custom_action_list = newActions;\n    }\n"
STATUS_EXTEND_MENU_COMPACTION_NEW = "    // loon-change: Weibo status-extend in-place menu compaction v1\n    if (obj) {\n      delete obj.bubble_guide_data;\n      delete obj.button_extra_info;\n      delete obj.display_info;\n      delete obj.extend_info;\n      delete obj.floating_button;\n      delete obj.follow_data;\n      delete obj.head_cards;\n      delete obj.highlight;\n      delete obj.interaction_extra_info;\n      delete obj.page_alerts;\n      delete obj.reward_info;\n      delete obj.source_tag_struct;\n    }\n    const customActions = obj?.custom_action_list;\n    const customActionsLength = customActions?.length || 0;\n    if (customActionsLength > 0) {\n      let priorityActions;\n      let actionWrite = 0;\n      for (let actionRead = 0; actionRead < customActionsLength; actionRead++) {\n        const action = customActions[actionRead];\n        const type = action.type;\n        const add = itemMenusConfig[type];\n        if (type === \"mblog_menus_copy_url\") {\n          if (!priorityActions) priorityActions = [];\n          priorityActions.push(action);\n        } else if (add) {\n          customActions[actionWrite++] = action;\n        }\n      }\n      customActions.length = actionWrite;\n      const priorityLength = priorityActions?.length || 0;\n      if (priorityLength > 0) {\n        const combinedLength = actionWrite + priorityLength;\n        for (let actionRead = actionWrite - 1; actionRead >= 0; actionRead--) {\n          customActions[actionRead + priorityLength] = customActions[actionRead];\n        }\n        for (let priorityIndex = 0; priorityIndex < priorityLength; priorityIndex++) {\n          customActions[priorityIndex] = priorityActions[priorityLength - priorityIndex - 1];\n        }\n        customActions.length = combinedLength;\n      }\n    }\n"

LAZY_MENU_CONFIG_MARKER = "// loon-change: Weibo lazy status-extend menu config v1"


def optimize_lazy_menu_config(source):
    start = '  } else if (url.includes("/2/statuses/extend")) {'
    end = '  } else if (url.includes("/2/statuses/show")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo lazy menu-config route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    if LAZY_MENU_CONFIG_MARKER in source:
        if source.count(LAZY_MENU_CONFIG_MARKER) != 1 or block.count("const itemMenusConfig = {") != 1:
            raise ValueError("Weibo lazy menu-config marker/structure drift")
        if source.count("const itemMenusConfig = {") != 1:
            raise ValueError("Weibo lazy menu-config declaration duplicated")
        return source
    if block.count("const itemMenusConfig = {") != 0:
        raise ValueError("Weibo lazy menu-config marker/structure drift")
    old = "// 微博详情页菜单配置\nconst itemMenusConfig = {"
    if source.count(old) != 1:
        raise ValueError("Weibo menu-config allocation anchor drift")
    config_start = source.index(old)
    config_end = source.index("\n};", config_start) + 3
    config = source[config_start:config_end]
    source = source[:config_start] + source[config_end:]
    start = '  } else if (url.includes("/2/statuses/extend")) {'
    moved = start + "\n    " + LAZY_MENU_CONFIG_MARKER + "\n    " + config.replace("\n", "\n    ")
    if source.count(start) != 1:
        raise ValueError("Weibo lazy menu-config insertion anchor drift")
    source = source.replace(start, moved, 1)
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    if block.count("const itemMenusConfig = {") != 1 or source.count("const itemMenusConfig = {") != 1:
        raise ValueError("Weibo lazy menu-config postcondition failed")
    return source


def optimize_status_extend_menu_compaction(source):
    """Remove the status-extend key list/callback and compact allowed menu actions in place."""
    source = optimize_lazy_menu_config(source)
    start = '  } else if (url.includes("/2/statuses/extend")) {'
    end = '  } else if (url.includes("/2/statuses/show")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo status-extend route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        STATUS_EXTEND_MENU_COMPACTION_MARKER,
        "delete obj.bubble_guide_data;",
        "delete obj.source_tag_struct;",
        "const customActions = obj?.custom_action_list;",
        "const customActionsLength = customActions?.length || 0;",
        "const action = customActions[actionRead];",
        "const type = action.type;",
        "const add = itemMenusConfig[type];",
        "priorityActions.push(action);",
        "customActions[actionWrite++] = action;",
        "customActions.length = actionWrite;",
        "customActions[priorityIndex] = priorityActions[priorityLength - priorityIndex - 1];",
        "customActions.length = combinedLength;",
    )
    forbidden = (
        '    const item = [\n      "bubble_guide_data"',
        "item.forEach((i) => {",
        "let newActions = [];",
        "newActions.unshift(item);",
        "obj.custom_action_list = newActions;",
    )
    if STATUS_EXTEND_MENU_COMPACTION_MARKER in block:
        already_optimized = (
            STATUS_EXTEND_MENU_COMPACTION_MARKER,
            "if (Object.prototype.hasOwnProperty.call(obj, \"bubble_guide_data\")) {",
            "const customActions = obj?.custom_action_list;",
            "if (actionWrite !== actionRead) customActions[actionWrite] = action;",
            "if (combinedLength !== customActionsLength) customActions.length = combinedLength;",
            "else if (actionWrite !== customActionsLength) {",
            "customActions.length = actionWrite;",
        )
        already_forbidden = (
            "customActions[actionWrite++] = action;",
            "let newActions = [];",
            "obj.custom_action_list = newActions;",
        )
        if (block.count(STATUS_EXTEND_MENU_COMPACTION_MARKER) != 1
                or any(x not in block for x in already_optimized)
                or any(x in block for x in already_forbidden)):
            raise ValueError("Weibo status-extend menu-compaction structure drift")
        return optimize_status_extend_lazy_serialization(source)
    if block.count(STATUS_EXTEND_MENU_COMPACTION_OLD) != 1:
        raise ValueError("Weibo status-extend menu-compaction anchor drift")
    block = block.replace(STATUS_EXTEND_MENU_COMPACTION_OLD, STATUS_EXTEND_MENU_COMPACTION_NEW, 1)
    if any(x not in block for x in required) or any(x in block for x in forbidden):
        raise ValueError("Weibo status-extend menu-compaction postcondition failed")
    return optimize_status_extend_lazy_serialization(source[:left] + block + source[right:])


STATUS_EXTEND_LAZY_SERIALIZATION_MARKER = "// loon-change: Weibo status-extend lazy response serialization v1"

def optimize_status_extend_lazy_serialization(source):
    """Serialize status-extend only when the route actually removes or changes content."""
    start = '  } else if (url.includes("/2/statuses/extend")) {'
    end = '  } else if (url.includes("/2/statuses/show")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo status-extend lazy-serialization route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        STATUS_EXTEND_LAZY_SERIALIZATION_MARKER,
        "modified = false;",
        '''if (Object.prototype.hasOwnProperty.call(obj, "bubble_guide_data")) {''',
        "modified = true;",
        "if (actionWrite !== actionRead) customActions[actionWrite] = action;",
        "if (combinedLength !== customActionsLength) customActions.length = combinedLength;",
        "else if (actionWrite !== customActionsLength) {",
        "customActions.length = actionWrite;",
    )
    forbidden = (
        "customActions[actionWrite++] = action;",
    )
    completion = '$done(modified ? {body: JSON.stringify(obj)} : {});'
    if STATUS_EXTEND_LAZY_SERIALIZATION_MARKER in block:
        if (block.count(STATUS_EXTEND_LAZY_SERIALIZATION_MARKER) != 1
                or any(token not in block for token in required)
                or any(token in block for token in forbidden)
                or block.count("modified = true;") < 5
                or completion not in source):
            raise ValueError("Weibo status-extend lazy-serialization marker/structure drift")
        return source

    nl = chr(10)
    block_lines = block.splitlines()
    result_lines = []
    trend_count = 0
    for line in block_lines:
        result_lines.append(line)
        if line.strip() == "delete obj.trend;":
            indent = line[:len(line) - len(line.lstrip())]
            result_lines.append(indent + "modified = true;")
            trend_count += 1
    if trend_count != 2:
        raise ValueError("Weibo status-extend trend-delete inventory drift")
    block = nl.join(result_lines) + (nl if block.endswith(nl) else "")
    block = block.replace(
        start,
        start + nl + "    " + STATUS_EXTEND_LAZY_SERIALIZATION_MARKER + nl + "    modified = false;",
        1,
    )

    old_delete = """    if (obj) {
      delete obj.bubble_guide_data;
      delete obj.button_extra_info;
      delete obj.display_info;
      delete obj.extend_info;
      delete obj.floating_button;
      delete obj.follow_data;
      delete obj.head_cards;
      delete obj.highlight;
      delete obj.interaction_extra_info;
      delete obj.page_alerts;
      delete obj.reward_info;
      delete obj.source_tag_struct;
    }"""
    keys = (
        "bubble_guide_data", "button_extra_info", "display_info", "extend_info",
        "floating_button", "follow_data", "head_cards", "highlight",
        "interaction_extra_info", "page_alerts", "reward_info", "source_tag_struct",
    )
    new_delete = "    if (obj) {" + nl
    for key in keys:
        new_delete += '      if (Object.prototype.hasOwnProperty.call(obj, "' + key + '")) {' + nl
        new_delete += "        delete obj." + key + ";" + nl
        new_delete += "        modified = true;" + nl
        new_delete += "      }" + nl
    new_delete += "    }"
    if block.count(old_delete) != 1:
        raise ValueError("Weibo status-extend root-delete anchor drift")
    block = block.replace(old_delete, new_delete, 1)

    old_actions = """    const customActions = obj?.custom_action_list;
    const customActionsLength = customActions?.length || 0;
    if (customActionsLength > 0) {
      let priorityActions;
      let actionWrite = 0;
      for (let actionRead = 0; actionRead < customActionsLength; actionRead++) {
        const action = customActions[actionRead];
        const type = action.type;
        const add = itemMenusConfig[type];
        if (type === "mblog_menus_copy_url") {
          if (!priorityActions) priorityActions = [];
          priorityActions.push(action);
        } else if (add) {
          customActions[actionWrite++] = action;
        }
      }
      customActions.length = actionWrite;
      const priorityLength = priorityActions?.length || 0;
      if (priorityLength > 0) {
        const combinedLength = actionWrite + priorityLength;
        for (let actionRead = actionWrite - 1; actionRead >= 0; actionRead--) {
          customActions[actionRead + priorityLength] = customActions[actionRead];
        }
        for (let priorityIndex = 0; priorityIndex < priorityLength; priorityIndex++) {
          customActions[priorityIndex] = priorityActions[priorityLength - priorityIndex - 1];
        }
        customActions.length = combinedLength;
      }
    }"""
    new_actions = """    const customActions = obj?.custom_action_list;
    const customActionsLength = customActions?.length || 0;
    if (customActionsLength > 0) {
      let priorityActions;
      let actionWrite = 0;
      for (let actionRead = 0; actionRead < customActionsLength; actionRead++) {
        const action = customActions[actionRead];
        const type = action.type;
        const add = itemMenusConfig[type];
        if (type === "mblog_menus_copy_url") {
          if (!priorityActions) priorityActions = [];
          priorityActions.push(action);
        } else if (add) {
          if (actionWrite !== actionRead) customActions[actionWrite] = action;
          actionWrite++;
        }
      }
      const priorityLength = priorityActions?.length || 0;
      if (priorityLength > 0) {
        const combinedLength = actionWrite + priorityLength;
        for (let actionRead = actionWrite - 1; actionRead >= 0; actionRead--) {
          customActions[actionRead + priorityLength] = customActions[actionRead];
        }
        for (let priorityIndex = 0; priorityIndex < priorityLength; priorityIndex++) {
          customActions[priorityIndex] = priorityActions[priorityLength - priorityIndex - 1];
        }
        if (combinedLength !== customActionsLength) customActions.length = combinedLength;
        modified = true;
      } else if (actionWrite !== customActionsLength) {
        customActions.length = actionWrite;
        modified = true;
      }
    }"""
    if block.count(old_actions) != 1:
        raise ValueError("Weibo status-extend custom-action anchor drift")
    block = block.replace(old_actions, new_actions, 1)

    for old, new in (
        ("      obj.has_common_struct = false;",
         "      obj.has_common_struct = false;" + nl + "      modified = true;"),
        ("      obj.enable_comment_guide = false;",
         "      obj.enable_comment_guide = false;" + nl + "      modified = true;"),
    ):
        if block.count(old) != 1:
            raise ValueError("Weibo status-extend flag anchor drift: " + old)
        block = block.replace(old, new, 1)

    if (any(token not in block for token in required)
            or any(token in block for token in forbidden)
            or block.count("modified = true;") < 5
            or completion not in source):
        raise ValueError("Weibo status-extend lazy-serialization postcondition failed")
    return source[:left] + block + source[right:]


SEARCHALL_CARD_MBLOG_CACHE_MARKER = "// loon-change: Weibo searchall card mblog/page-card reference cache v1"
SEARCHALL_CARD_MBLOG_CACHE_OLD = "        } else {\n          if (card?.mblog) {\n            if (!isAd(card?.mblog)) {\n              // 头像挂件,关注按钮\n              removeAvatar(card?.mblog);\n              if (card?.mblog?.title_source) {\n                delete card.mblog.title_source;\n              }\n              if (card?.mblog?.source_tag_struct) {\n                delete card.mblog.source_tag_struct;\n              }\n              if (card?.mblog?.extend_info) {\n                delete card.mblog.extend_info;\n              }\n              // 商品橱窗\n              if (card?.mblog?.common_struct) {\n                delete card.mblog.common_struct;\n              }\n              // 投票窗口\n              removeVoteInfo(card?.mblog);\n              // 隐藏在 cards 里面的投票窗口\n              if (card?.mblog?.page_info?.cards?.length > 0) {\n                let page = card.mblog.page_info;\n                for (let i of page.cards) {\n                  if (i?.media_info?.vote_info) {\n                    delete i.media_info.vote_info;\n                  }\n                }\n              }\n              __loonSource8[__loonWrite8++] = card;\n            }\n          }\n        }"
SEARCHALL_CARD_MBLOG_CACHE_NEW = "        } else {\n          const cardMblog = card?.mblog;\n          if (cardMblog) {\n            if (!isAd(cardMblog)) {\n              // 头像挂件,关注按钮\n              removeAvatar(cardMblog);\n              if (cardMblog?.title_source) {\n                delete cardMblog.title_source;\n              }\n              if (cardMblog?.source_tag_struct) {\n                delete cardMblog.source_tag_struct;\n              }\n              if (cardMblog?.extend_info) {\n                delete cardMblog.extend_info;\n              }\n              // 商品橱窗\n              if (cardMblog?.common_struct) {\n                delete cardMblog.common_struct;\n              }\n              // 投票窗口\n              const cardPageInfo = cardMblog?.page_info;\n              removeVoteInfo(cardMblog, cardPageInfo, true);\n              // 隐藏在 cards 里面的投票窗口\n              const cardPageCards = cardPageInfo?.cards;\n              const cardPageCardsLength = cardPageCards?.length || 0;\n              for (let pageCardIndex = 0; pageCardIndex < cardPageCardsLength; pageCardIndex++) {\n                const pageCard = cardPageCards[pageCardIndex];\n                const pageCardMediaInfo = pageCard?.media_info;\n                if (pageCardMediaInfo?.vote_info) {\n                  delete pageCardMediaInfo.vote_info;\n                }\n              }\n              __loonSource8[__loonWrite8++] = card;\n            }\n          }\n        }"

def optimize_searchall_card_mblog_cache(source):
    if SEARCHALL_CARD_MBLOG_CACHE_MARKER in source:
        if (source.count(SEARCHALL_CARD_MBLOG_CACHE_MARKER) != 1
                or source.count(SEARCHALL_CARD_MBLOG_CACHE_NEW) != 1
                or SEARCHALL_CARD_MBLOG_CACHE_OLD in source):
            raise ValueError("Weibo searchall card mblog/page-card cache marker/structure drift")
        return source
    if source.count(SEARCHALL_CARD_MBLOG_CACHE_OLD) != 1:
        raise ValueError("Weibo searchall card mblog/page-card cache anchor drift")
    route = '  } else if (url.includes("/2/searchall")) {'
    next_route = '  } else if (url.includes("/2/statuses/container_timeline_hot")'
    if source.count(route) != 1 or source.count(next_route) != 1:
        raise ValueError("Weibo searchall route boundary drift")
    source = source.replace(SEARCHALL_CARD_MBLOG_CACHE_OLD, SEARCHALL_CARD_MBLOG_CACHE_NEW, 1)
    if source.count(SEARCHALL_CARD_MBLOG_CACHE_NEW) != 1:
        raise ValueError("Weibo searchall cache postcondition failed")
    left = source.index(route)
    right = source.index(next_route, left + len(route))
    block = source[left:right]
    if block.count(SEARCHALL_CARD_MBLOG_CACHE_NEW) != 1:
        raise ValueError("Weibo searchall cache escaped its route")
    source = source[:right] + "    " + SEARCHALL_CARD_MBLOG_CACHE_MARKER + "\n" + source[right:]
    return source




SEARCHALL_GROUP_MBLOG_CACHE_MARKER = "// loon-change: Weibo searchall grouped-card mblog single-read cache v1"
SEARCHALL_GROUP_MBLOG_CACHE_OLD = """            if (group?.mblog) {
              // 有mblog字段的过滤广告
              if (!isAd(group?.mblog)) {
                // 头像挂件,关注按钮
                removeAvatar(group?.mblog);
                if (group?.mblog?.title_source) {
                  delete group.mblog.title_source;
                }
                if (group?.mblog?.source_tag_struct) {
                  delete group.mblog.source_tag_struct;
                }
                if (group?.mblog?.extend_info) {
                  delete group.mblog.extend_info;
                }
                // 商品橱窗
                if (group?.mblog?.common_struct) {
                  delete group.mblog.common_struct;
                }
                // 投票窗口
                removeVoteInfo(group?.mblog);
                // 新版热推
                if (group?.mblog?.is_ad === 1) {
                  continue;
                }
                __loonSource7[__loonWrite7++] = group;
              }
            } else {"""
SEARCHALL_GROUP_MBLOG_CACHE_NEW = """            // loon-change: Weibo searchall grouped-card mblog single-read cache v1
            const searchGroupMblog = group?.mblog;
            if (searchGroupMblog) {
              // 有mblog字段的过滤广告
              if (!isAd(searchGroupMblog)) {
                // 头像挂件,关注按钮
                removeAvatar(searchGroupMblog);
                if (searchGroupMblog?.title_source) {
                  delete searchGroupMblog.title_source;
                }
                if (searchGroupMblog?.source_tag_struct) {
                  delete searchGroupMblog.source_tag_struct;
                }
                if (searchGroupMblog?.extend_info) {
                  delete searchGroupMblog.extend_info;
                }
                // 商品橱窗
                if (searchGroupMblog?.common_struct) {
                  delete searchGroupMblog.common_struct;
                }
                // 投票窗口
                removeVoteInfo(searchGroupMblog);
                // 新版热推
                if (searchGroupMblog?.is_ad === 1) {
                  continue;
                }
                __loonSource7[__loonWrite7++] = group;
              }
            } else {"""

SEARCHALL_GROUP_MBLOG_CACHE_OLD = "\n".join("  " + line for line in SEARCHALL_GROUP_MBLOG_CACHE_OLD.split("\n"))
SEARCHALL_GROUP_MBLOG_CACHE_NEW = "\n".join("  " + line for line in SEARCHALL_GROUP_MBLOG_CACHE_NEW.split("\n"))


def optimize_searchall_group_mblog_cache(source):
    """Read each /2/searchall grouped card's mblog reference only once."""
    route = '  } else if (url.includes("/2/searchall")) {'
    next_route = '  } else if (url.includes("/2/statuses/container_timeline_hot")'
    if source.count(route) != 1 or source.count(next_route) != 1:
        raise ValueError("Weibo searchall grouped-card route boundary drift")
    left = source.index(route)
    right = source.index(next_route, left + len(route))
    block = source[left:right]
    if SEARCHALL_GROUP_MBLOG_CACHE_MARKER in block:
        if (block.count(SEARCHALL_GROUP_MBLOG_CACHE_MARKER) != 1
                or block.count(SEARCHALL_GROUP_MBLOG_CACHE_NEW) != 1
                or SEARCHALL_GROUP_MBLOG_CACHE_OLD in block):
            raise ValueError("Weibo searchall grouped-card mblog cache marker/structure drift")
        if any(token in block for token in (
            "if (group?.mblog) {",
            "group?.mblog?.",
            "group.mblog.",
            "isAd(group?.mblog)",
            "removeAvatar(group?.mblog)",
            "removeVoteInfo(group?.mblog)",
        )):
            raise ValueError("Weibo searchall grouped-card repeated mblog reads remain")
        return source
    if block.count(SEARCHALL_GROUP_MBLOG_CACHE_OLD) != 1:
        raise ValueError("Weibo searchall grouped-card mblog anchor drift")
    block = block.replace(SEARCHALL_GROUP_MBLOG_CACHE_OLD, SEARCHALL_GROUP_MBLOG_CACHE_NEW, 1)
    if (block.count(SEARCHALL_GROUP_MBLOG_CACHE_MARKER) != 1
            or block.count(SEARCHALL_GROUP_MBLOG_CACHE_NEW) != 1
            or SEARCHALL_GROUP_MBLOG_CACHE_OLD in block):
        raise ValueError("Weibo searchall grouped-card mblog cache postcondition failed")
    if any(token in block for token in (
        "if (group?.mblog) {",
            "group?.mblog?.",
        "group.mblog.",
        "isAd(group?.mblog)",
        "removeAvatar(group?.mblog)",
        "removeVoteInfo(group?.mblog)",
    )):
        raise ValueError("Weibo searchall grouped-card repeated mblog reads remain")
    return source[:left] + block + source[right:]


TOPIC_FEED_ITEM_CACHE_MARKER = "// loon-change: Weibo topic-feed item category/data/card-type single-read cache v1"
TOPIC_FEED_ITEM_CACHE_REQUIRED = (
    TOPIC_FEED_ITEM_CACHE_MARKER,
    "const itemCategory = item?.category;",
    "const itemData = item?.data;",
    "const cardType = itemData?.card_type;",
    "if (itemCategory === \"feed\")",
    "else if (itemCategory === \"card\")",
    "else if (itemCategory === \"group\")",
)


def optimize_topic_feed_item_cache(source):
    """Cache category/data/card-type once per topic timeline item without eager reads."""
    start = '  } else if (url.includes("/2/statuses/container_timeline_topic")) {'
    end = '  } else if (url.includes("/2/statuses/extend")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo topic-feed route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    if TOPIC_FEED_ITEM_CACHE_MARKER in block:
        if block.count(TOPIC_FEED_ITEM_CACHE_MARKER) != 1 or any(token not in block for token in TOPIC_FEED_ITEM_CACHE_REQUIRED):
            raise ValueError("Weibo topic-feed item-cache marker/structure drift")
        if any(token in block for token in (
            'item?.category === "feed"',
            'item?.category === "card"',
            'item?.category === "group"',
            "item?.data?.card_type ===",
            "removeAvatar(item?.data)",
            "isAd(item?.data)",
        )):
            raise ValueError("Weibo topic-feed repeated item property reads remain")
        return source
    old = "        let item = __loonSource1[__loonRead1];\n        if (item?.category === \"feed\") {\n          if (item.data) {\n            // 头像挂件,关注按钮\n            removeAvatar(item?.data);\n            if (!isAd(item?.data)) {\n              if (item?.data?.title?.text?.includes(\"新人导师\")) {\n                // 萌新帖 互动赢新人导师\n                delete item.data.title;\n              }\n              __loonSource1[__loonWrite1++] = item;\n            }\n          }\n        } else if (item?.category === \"card\") {\n          if (!(item?.data?.card_type === 4 || item?.data?.card_type === 197 || item?.data?.card_type === 1012)) {\n            // 4 你可能感兴趣的超话\n            // 197 你可能感兴趣的超话\n            // 1012 热门超话\n            __loonSource1[__loonWrite1++] = item;\n          }\n        } else if (item?.category === \"group\") {"
    new = "        let item = __loonSource1[__loonRead1];\n        // loon-change: Weibo topic-feed item category/data/card-type single-read cache v1\n        const itemCategory = item?.category;\n        if (itemCategory === \"feed\") {\n          const itemData = item?.data;\n          if (itemData) {\n            // 头像挂件,关注按钮\n            removeAvatar(itemData);\n            if (!isAd(itemData)) {\n              if (itemData?.title?.text?.includes(\"新人导师\")) {\n                // 萌新帖 互动赢新人导师\n                delete itemData.title;\n              }\n              __loonSource1[__loonWrite1++] = item;\n            }\n          }\n        } else if (itemCategory === \"card\") {\n          const itemData = item?.data;\n          const cardType = itemData?.card_type;\n          if (!(cardType === 4 || cardType === 197 || cardType === 1012)) {\n            // 4 你可能感兴趣的超话\n            // 197 你可能感兴趣的超话\n            // 1012 热门超话\n            __loonSource1[__loonWrite1++] = item;\n          }\n        } else if (itemCategory === \"group\") {"
    if block.count(old) != 1:
        raise ValueError("Weibo topic-feed item-cache anchor drift")
    block = block.replace(old, new, 1)
    if block.count(TOPIC_FEED_ITEM_CACHE_MARKER) != 1 or any(token not in block for token in TOPIC_FEED_ITEM_CACHE_REQUIRED):
        raise ValueError("Weibo topic-feed item-cache postcondition failed")
    if any(token in block for token in (
        'item?.category === "feed"',
        'item?.category === "card"',
        'item?.category === "group"',
        "item?.data?.card_type ===",
        "removeAvatar(item?.data)",
        "isAd(item?.data)",
    )):
        raise ValueError("Weibo topic-feed repeated item property reads remain")
    return source[:left] + block + source[right:]


SEARCH_TIMELINE_CATEGORY_CACHE_MARKER = "// loon-change: Weibo search timeline item category single-read cache v1"


def optimize_search_timeline_category_cache(source):
    """Read each search-timeline item's category once before branch dispatch."""
    start = '    if (url.includes("container_timeline")) {'
    end = '    } else if (url.includes("finder")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Weibo search timeline category-cache route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        SEARCH_TIMELINE_CATEGORY_CACHE_MARKER,
        "const itemCategory = item?.category;",
        'if (itemCategory === "feed")',
        'else if (itemCategory === "card")',
        'else if (itemCategory === "cell")',
        'else if (itemCategory === "group")',
    )
    legacy = (
        'item?.category === "feed"',
        'item?.category === "card"',
        'item?.category === "cell"',
        'item?.category === "group"',
    )
    if SEARCH_TIMELINE_CATEGORY_CACHE_MARKER in block:
        if block.count(SEARCH_TIMELINE_CATEGORY_CACHE_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Weibo search timeline category-cache marker/structure drift")
        stripped = block.replace("const itemCategory = item?.category;", "")
        if any(token in stripped for token in legacy):
            raise ValueError("Weibo repeated search-timeline category reads remain")
        return source

    old_anchor = '          let item = __loonSource12[__loonRead12];\n          if (item?.category === "feed") {'
    new_anchor = ('          let item = __loonSource12[__loonRead12];\n'
                  '          const itemCategory = item?.category;\n'
                  '          if (itemCategory === "feed") {')
    if block.count(old_anchor) != 1:
        raise ValueError("Weibo search timeline category-cache item-loop anchor drift")
    block = block.replace(old_anchor, new_anchor, 1)
    replacements = (
        ('} else if (item?.category === "card") {', '} else if (itemCategory === "card") {'),
        ('} else if (item?.category === "cell") {', '} else if (itemCategory === "cell") {'),
        ('} else if (item?.category === "group") {', '} else if (itemCategory === "group") {'),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Weibo search timeline category-cache branch anchor drift: " + old)
        block = block.replace(old, new, 1)
    block = block.replace(start, start + "\n      " + SEARCH_TIMELINE_CATEGORY_CACHE_MARKER, 1)
    if any(token not in block for token in required):
        raise ValueError("Weibo search timeline category-cache postcondition failed")
    stripped = block.replace("const itemCategory = item?.category;", "")
    if any(token in stripped for token in legacy):
        raise ValueError("Weibo repeated search-timeline category reads remain")
    return source[:left] + block + source[right:]


WEIBO_PRELOAD_ARRAY_CACHE_MARKER = "// loon-change: Weibo preload array reference and length cache v1"


def optimize_preload_array_reference_cache(source):
    """Cache preload response arrays and lengths before indexed mutation loops."""
    marker = WEIBO_PRELOAD_ARRAY_CACHE_MARKER
    required = (
        marker,
        "const appIconItems = obj?.data?.list;",
        "const appIconItemsLength = Array.isArray(appIconItems) ? appIconItems.length : 0;",
        "for (let itemIndex = 0; itemIndex < appIconItemsLength; itemIndex++) {",
        "const preloadAds = obj?.ads;",
        "const preloadAdsLength = Array.isArray(preloadAds) ? preloadAds.length : 0;",
        "const preloadCreatives = preloadAds.creatives;",
        "const preloadCreativesLength = Array.isArray(preloadCreatives) ? preloadCreatives.length : 0;",
        "const cachedAds = obj?.cached_ad?.ads;",
        "const cachedAdsLength = Array.isArray(cachedAds) ? cachedAds.length : 0;",
        "for (let adIndex = 0; adIndex < preloadAdsLength; adIndex++) {",
        "for (let creativeIndex = 0; creativeIndex < preloadCreativesLength; creativeIndex++) {",
        "for (let adIndex = 0; adIndex < cachedAdsLength; adIndex++) {",
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Weibo preload-array cache marker/structure drift")
        if (
            '  } else if (url.includes("/aj/appicon/list")) {\n    if (obj?.data?.list?.length > 0) {' in source
            or '  } else if (url.includes("/v1/ad/preload") || url.includes("/v2/ad/preload")) {\n    // 开屏广告\n    if (obj?.ads?.length > 0) {' in source
            or '  } else if (url.includes("/wbapplua/wbpullad.lua") || url.includes("/preload/get_ad")) {\n    // 开屏广告\n    if (obj?.cached_ad?.ads?.length > 0) {' in source
        ):
            raise ValueError("Weibo legacy preload-array traversal remains")
        return source

    app_icon_old = """  } else if (url.includes("/aj/appicon/list")) {
    if (obj?.data?.list?.length > 0) {
      for (let item of obj.data.list) {
        if (item?.cardType) {
          item.cardType = 2;
        }
      }
    }"""
    app_icon_new = """  } else if (url.includes("/aj/appicon/list")) {
    // loon-change: Weibo preload array reference and length cache v1
    const appIconItems = obj?.data?.list;
    const appIconItemsLength = Array.isArray(appIconItems) ? appIconItems.length : 0;
    for (let itemIndex = 0; itemIndex < appIconItemsLength; itemIndex++) {
      const item = appIconItems[itemIndex];
      if (item?.cardType) {
        item.cardType = 2;
      }
    }"""
    preload_old = """  } else if (url.includes("/v1/ad/preload") || url.includes("/v2/ad/preload")) {
    // 开屏广告
    if (obj?.ads?.length > 0) {
      for (let item of obj.ads) {
        item.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
        item.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
        item.daily_display_cnt = 50; // total_display_cnt: 50
        item.display_duration = 0;
      }
      if (obj?.ads?.creatives?.length > 0) {
        for (let item of obj.ads.creatives) {
          item.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
          item.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
          item.daily_display_cnt = 50; // total_display_cnt: 50
          item.display_duration = 0;
        }
      }
    }"""
    preload_new = """  } else if (url.includes("/v1/ad/preload") || url.includes("/v2/ad/preload")) {
    // 开屏广告
    const preloadAds = obj?.ads;
    const preloadAdsLength = Array.isArray(preloadAds) ? preloadAds.length : 0;
    if (preloadAdsLength > 0) {
      for (let adIndex = 0; adIndex < preloadAdsLength; adIndex++) {
        const item = preloadAds[adIndex];
        item.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
        item.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
        item.daily_display_cnt = 50; // total_display_cnt: 50
        item.display_duration = 0;
      }
      const preloadCreatives = preloadAds.creatives;
      const preloadCreativesLength = Array.isArray(preloadCreatives) ? preloadCreatives.length : 0;
      for (let creativeIndex = 0; creativeIndex < preloadCreativesLength; creativeIndex++) {
        const item = preloadCreatives[creativeIndex];
        item.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
        item.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
        item.daily_display_cnt = 50; // total_display_cnt: 50
        item.display_duration = 0;
      }
    }"""
    cached_old = """  } else if (url.includes("/wbapplua/wbpullad.lua") || url.includes("/preload/get_ad")) {
    // 开屏广告
    if (obj?.cached_ad?.ads?.length > 0) {
      for (let item of obj.cached_ad.ads) {
        item.show_count = 50;
        item.duration = 0; // 60 * 60 * 24 * 365 = 31536000
        item.start_date = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
        item.end_date = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
      }
    }"""
    cached_new = """  } else if (url.includes("/wbapplua/wbpullad.lua") || url.includes("/preload/get_ad")) {
    // 开屏广告
    const cachedAds = obj?.cached_ad?.ads;
    const cachedAdsLength = Array.isArray(cachedAds) ? cachedAds.length : 0;
    for (let adIndex = 0; adIndex < cachedAdsLength; adIndex++) {
      const item = cachedAds[adIndex];
      item.show_count = 50;
      item.duration = 0; // 60 * 60 * 24 * 365 = 31536000
      item.start_date = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
      item.end_date = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
    }"""
    for old, new in (
        (app_icon_old, app_icon_new),
        (preload_old, preload_new),
        (cached_old, cached_new),
    ):
        if source.count(old) != 1:
            raise ValueError("Weibo preload-array optimizer anchor drift")
        source = source.replace(old, new, 1)
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise ValueError("Weibo preload-array cache postcondition failed")
    return source


WEIBO_SPLASH_PRELOAD_LAZY_MARKER = "// loon-change: Weibo splash preload lazy serialization v1"


def optimize_preload_lazy_serialization(source):
    """Skip rebuilding Weibo splash/preload JSON when its response is already normalized."""
    marker = WEIBO_SPLASH_PRELOAD_LAZY_MARKER
    app_start = '  } else if (url.includes("/aj/appicon/list")) {'
    preload_start = '  } else if (url.includes("/v1/ad/preload") || url.includes("/v2/ad/preload")) {'
    cached_start = '  } else if (url.includes("/wbapplua/wbpullad.lua") || url.includes("/preload/get_ad")) {'
    finish = '  $done(modified ? {body: JSON.stringify(obj)} : {});'

    def block_between(text, start, end, label):
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError("Weibo %s route boundary drift" % label)
        left = text.index(start)
        right = text.index(end, left + len(start))
        return left, right, text[left:right]

    app_left, app_right, app = block_between(source, app_start, preload_start, "app-icon")
    preload_left, preload_right, preload = block_between(source, preload_start, cached_start, "ad-preload")
    cached_left, cached_right, cached = block_between(source, cached_start, finish, "cached-ad")

    if marker in source:
        required = (
            marker,
            "    modified = false;",
            "const cardType = item?.cardType;",
            "if (cardType && cardType !== 2) {",
            "if (item.start_time !== 3818332800) {",
            "if (item.end_time !== 3818419199) {",
            "if (item.daily_display_cnt !== 50) {",
            "if (item.display_duration !== 0) {",
            "if (item.show_count !== 50) {",
            "if (item.duration !== 0) {",
            "if (item.start_date !== 3818332800) {",
            "if (item.end_date !== 3818419199) {",
            "modified = true;",
        )
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Weibo splash/preload lazy-serialization marker/structure drift")
        for route, name in ((app, "app-icon"), (preload, "ad-preload"), (cached, "cached-ad")):
            if route.count("modified = false;") != 1:
                raise ValueError("Weibo %s lazy-serialization reset drift" % name)
        if "    if (item?.cardType) {\n        item.cardType = 2;" in app:
            raise ValueError("Weibo app-icon unconditional cardType write remains")
        if "for (let item of obj.ads)" in preload or "for (let item of obj.cached_ad.ads)" in cached:
            raise ValueError("Weibo legacy preload iterator remains")
        return source

    if source.count("// loon-change: Weibo preload array reference and length cache v1") != 1:
        raise ValueError("Weibo preload lazy serialization requires the array-reference cache")
    if app.count("const appIconItemsLength = Array.isArray(appIconItems) ? appIconItems.length : 0;") != 1:
        raise ValueError("Weibo app-icon cached array traversal drift")
    if preload.count("const preloadAdsLength = Array.isArray(preloadAds) ? preloadAds.length : 0;") != 1:
        raise ValueError("Weibo ad-preload cached array traversal drift")
    if cached.count("const cachedAdsLength = Array.isArray(cachedAds) ? cachedAds.length : 0;") != 1:
        raise ValueError("Weibo cached-ad cached array traversal drift")

    app_new = app.replace(
        '    // loon-change: Weibo preload array reference and length cache v1',
        marker + '\n    modified = false;\n    // loon-change: Weibo preload array reference and length cache v1',
        1,
    )
    old_icon = """      const item = appIconItems[itemIndex];
      if (item?.cardType) {
        item.cardType = 2;
      }"""
    new_icon = """      const item = appIconItems[itemIndex];
      const cardType = item?.cardType;
      if (cardType && cardType !== 2) {
        item.cardType = 2;
        modified = true;
      }"""
    if app_new.count(old_icon) != 1:
        raise ValueError("Weibo app-icon lazy-serialization anchor drift")
    app_new = app_new.replace(old_icon, new_icon, 1)

    preload_new = preload.replace(
        preload_start,
        preload_start + "\n    modified = false;",
        1,
    )
    old_ad_assignments = """        item.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
        item.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
        item.daily_display_cnt = 50; // total_display_cnt: 50
        item.display_duration = 0;"""
    new_ad_assignments = """        if (item.start_time !== 3818332800) { item.start_time = 3818332800; modified = true; }
        if (item.end_time !== 3818419199) { item.end_time = 3818419199; modified = true; }
        if (item.daily_display_cnt !== 50) { item.daily_display_cnt = 50; modified = true; }
        if (item.display_duration !== 0) { item.display_duration = 0; modified = true; }"""
    if preload_new.count(old_ad_assignments) != 2:
        raise ValueError("Weibo ad/creative-preload item assignment inventory drift")
    preload_new = preload_new.replace(old_ad_assignments, new_ad_assignments, 2)

    cached_new = cached.replace(
        cached_start,
        cached_start + "\n    modified = false;",
        1,
    )
    old_cached_assignments = """      item.show_count = 50;
      item.duration = 0; // 60 * 60 * 24 * 365 = 31536000
      item.start_date = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
      item.end_date = 3818419199; // Unix 时间戳 2090-12-31 23:59:59"""
    new_cached_assignments = """      if (item.show_count !== 50) { item.show_count = 50; modified = true; }
      if (item.duration !== 0) { item.duration = 0; modified = true; }
      if (item.start_date !== 3818332800) { item.start_date = 3818332800; modified = true; }
      if (item.end_date !== 3818419199) { item.end_date = 3818419199; modified = true; }"""
    if cached_new.count(old_cached_assignments) != 1:
        raise ValueError("Weibo cached-ad item assignment inventory drift")
    cached_new = cached_new.replace(old_cached_assignments, new_cached_assignments, 1)

    result = source[:app_left] + app_new + source[app_right:preload_left] + preload_new + source[preload_right:cached_left] + cached_new + source[cached_right:]
    if result.count(marker) != 1:
        raise ValueError("Weibo splash/preload lazy-serialization postcondition failed")
    return result



WEIBO_ROUTE_SCOPED_COMPACTION_MARKER = "// loon-change: Weibo route-scoped compaction helper v1"


def optimize_route_scoped_compaction_helper(source):
    """Initialize Weibo's mode-dispatched compactor only inside the non-SDK JSON-response branch."""
    scope_marker = WEIBO_ROUTE_SCOPED_COMPACTION_MARKER
    helper_marker = CALLBACK_FREE_COMPACTION_MARKER
    helper_signature = "function compactWeiboInPlace(items, mode"
    if source.count(helper_marker) != 1 or source.count(helper_signature) != 1:
        raise ValueError("Weibo callback-free compaction helper inventory changed")
    if source.count(scope_marker) > 1:
        raise ValueError("Weibo route-scoped compaction marker is duplicated")

    route_guard_marker = PRE_PARSE_ROUTE_GUARD_MARKER
    route_guard = "if (!shouldProcess) { $done({}); } else {"
    body_guard = "if (!$response) $done({});"
    generic_parse = "  let obj = JSON.parse(body);"
    scope_at = source.find(scope_marker)
    helper_at = source.find(helper_marker)
    route_guard_at = source.find(route_guard)
    body_guard_at = source.find(body_guard)
    parse_at = source.find(generic_parse)
    if min(helper_at, route_guard_at, body_guard_at, parse_at) < 0 or route_guard_marker not in source:
        raise ValueError("Weibo route-scoped helper anchors changed")

    if scope_at >= 0:
        sdk_done = source.find('$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});')
        generic_else_at = source.find("} else {", sdk_done + 1)
        if not (body_guard_at < route_guard_at < sdk_done < generic_else_at < scope_at < helper_at < parse_at):
            raise ValueError("Weibo route-scoped helper placement drift")
        if source.find(helper_marker, 0, body_guard_at) >= 0:
            raise ValueError("Weibo top-level callback-free helper remains")
        return source

    # Migrate the reviewed legacy layout where the compactor is above both early-return gates.
    if helper_at > body_guard_at:
        raise ValueError("Weibo legacy top-level helper anchor changed")
    end_anchor = "\n}\nif (!$response) $done({});"
    end_at = source.find(end_anchor, helper_at)
    if end_at < 0:
        raise ValueError("Weibo legacy callback-free helper boundary changed")
    helper_block = source[helper_at:end_at + 2].rstrip()
    source = source[:helper_at] + source[end_at + 2:]

    parse_at = source.find(generic_parse)
    if parse_at < 0 or source.find(generic_parse, parse_at + 1) >= 0:
        raise ValueError("Weibo generic JSON parse anchor changed")
    indented = "  " + scope_marker + "\n" + "\n".join(
        "  " + line if line else "" for line in helper_block.splitlines()
    )
    source = source[:parse_at] + indented + "\n" + source[parse_at:]

    scope_at = source.find(scope_marker)
    helper_at = source.find(helper_marker)
    route_guard_at = source.find(route_guard)
    body_guard_at = source.find(body_guard)
    parse_at = source.find(generic_parse)
    sdk_done = source.find('$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});')
    generic_else_at = source.find("} else {", sdk_done + 1)
    if not (body_guard_at < route_guard_at < sdk_done < generic_else_at < scope_at < helper_at < parse_at):
        raise ValueError("Weibo route-scoped helper postcondition failed")
    if source.find(helper_marker, 0, body_guard_at) >= 0:
        raise ValueError("Weibo top-level callback-free helper remains")
    return source


WEIBO_SHARED_HELPERS_JSON_SCOPE_MARKER = "// loon-change: Weibo shared cleanup helpers JSON-branch scope v1"


def optimize_shared_cleanup_helpers_json_scope(source):
    """Create Weibo's shared cleanup helpers only for the ordinary JSON-response branch."""
    marker = WEIBO_SHARED_HELPERS_JSON_SCOPE_MARKER
    signatures = (
        "function isAd(data) {",
        "function removeAvatar(data, user = data?.user) {",
        "function removeFeedAd(item) {",
        "function removeVoteInfo(item, cachedPageInfo, hasCachedPageInfo) {",
    )
    if any(source.count(signature) != 1 for signature in signatures):
        raise ValueError("Weibo shared cleanup helper inventory changed")

    close_marker = PRE_PARSE_ROUTE_GUARD_CLOSE_MARKER
    parse_anchor = "  let obj = JSON.parse(body);"
    route_guard = "if (!shouldProcess) { $done({}); } else {"
    body_guard = "if (!$response) $done({});"
    sdk_done_anchor = '$done(sdkAdModified ? {body: JSON.stringify(obj) + "OK"} : {});'

    if source.count(close_marker) != 1 or source.count(parse_anchor) != 1:
        raise ValueError("Weibo shared cleanup helper scope anchors changed")

    def validate_placement(text):
        if text.count(marker) != 1:
            raise ValueError("Weibo shared cleanup helper scope marker duplicated/missing")
        marker_at = text.index(marker)
        parse_at = text.index(parse_anchor)
        close_at = text.index(close_marker)
        body_at = text.find(body_guard)
        route_at = text.find(route_guard)
        sdk_at = text.find(sdk_done_anchor)
        else_at = text.find("} else {", sdk_at + len(sdk_done_anchor)) if sdk_at >= 0 else -1
        compact_scope_at = text.find(WEIBO_ROUTE_SCOPED_COMPACTION_MARKER)
        compact_helper_at = text.find(CALLBACK_FREE_COMPACTION_MARKER)
        if min(body_at, route_at, sdk_at, else_at, compact_scope_at, compact_helper_at) < 0:
            raise ValueError("Weibo shared cleanup helper placement anchors changed")
        if not (body_at < route_at < sdk_at < else_at < compact_scope_at < compact_helper_at < marker_at < parse_at < close_at):
            raise ValueError("Weibo shared cleanup helpers are outside the ordinary JSON branch")
        for signature in signatures:
            helper_at = text.index(signature)
            brace_at = text.find("{", helper_at)
            if not (marker_at < helper_at < parse_at < close_at):
                raise ValueError("Weibo shared cleanup helper escaped JSON branch: " + signature)
            if brace_at < 0 or _matching_brace(text, brace_at) >= parse_at:
                raise ValueError("Weibo shared cleanup helper body is malformed: " + signature)
            if text.find(signature, 0, marker_at) >= 0 or text.find(signature, close_at) >= 0:
                raise ValueError("Weibo global shared cleanup helper remains: " + signature)
        return text

    if marker in source:
        return validate_placement(source)

    first_helper_at = source.find(signatures[0])
    if first_helper_at < 0:
        raise ValueError("Weibo legacy shared cleanup helper declaration anchor drift")
    tail_at = source.rfind(chr(10), 0, first_helper_at) + 1
    base_indent = source[tail_at:first_helper_at]
    if base_indent.strip():
        raise ValueError("Weibo shared cleanup helper declaration indentation drift")

    # Keep any // comment immediately attached to isAd with the moved helper block.
    cursor = tail_at
    while cursor > 0:
        previous_end = cursor - 1
        previous_start = source.rfind(chr(10), 0, previous_end) + 1
        previous_line = source[previous_start:previous_end].strip()
        if not previous_line.startswith("//") or previous_line == close_marker:
            break
        tail_at = previous_start
        cursor = previous_start

    close_at = source.index(close_marker)
    if tail_at <= close_at:
        raise ValueError("Weibo shared cleanup helpers are not in the legacy tail")
    legacy_lines = source[tail_at:].rstrip().splitlines()
    if base_indent:
        legacy_lines = [
            line[len(base_indent):] if line.startswith(base_indent) else line
            for line in legacy_lines
        ]
    legacy_tail = chr(10).join(legacy_lines)
    declarations = [
        line.lstrip().split("(", 1)[0].removeprefix("function ").strip()
        for line in legacy_tail.splitlines()
        if line.lstrip().startswith("function ")
    ]
    if declarations != ["isAd", "removeAvatar", "removeFeedAd", "removeVoteInfo"]:
        raise ValueError("Weibo shared cleanup helper declaration order/inventory drift")
    final_brace = legacy_tail.find("{", legacy_tail.index(signatures[-1]))
    if final_brace < 0 or _matching_brace(legacy_tail, final_brace) != len(legacy_tail) - 1:
        raise ValueError("Weibo shared cleanup helper legacy tail boundary drift")

    base = source[:tail_at].rstrip() + chr(10)
    parse_at = base.find(parse_anchor)
    if parse_at < 0 or base.find(parse_anchor, parse_at + 1) >= 0:
        raise ValueError("Weibo generic JSON parse anchor drift")
    indented = "  " + marker + chr(10) + chr(10).join(
        "  " + line if line else "" for line in legacy_tail.splitlines()
    ) + chr(10)
    result = base[:parse_at] + indented + base[parse_at:]
    return validate_placement(result)


if __name__ == "__main__":
    main()
