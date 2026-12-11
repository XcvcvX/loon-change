#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reproducible hot-path optimization for the R-Store Xiaohongshu response handler."""
import argparse
from pathlib import Path

REMOTE = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/xiaohongshu.js"
LOCAL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/xiaohongshu/xiaohongshu-rstore.js"
MARKER = "// loon-change: R-Store Xiaohongshu hot-path optimization v1; upstream zirawell/R-Store@"
CACHE_MISS_FAST_EXIT_MARKER = "// loon-change: Xiaohongshu cache-miss response fast exit v1"
PRE_PARSE_ROUTE_GUARD_MARKER = "// loon-change: R-Store Xiaohongshu pre-parse supported-route guard v1"
COMMENT_TREE_MARKER = "// loon-change: Xiaohongshu parsed JSON tree traversal without visited WeakSet v1;"

HELPERS = r'''
function compactInPlace(items, keep) {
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
}
function appendUniqueLivePhotos(existing, incoming) {
  const seen = new Set();
  compactInPlace(existing, item => {
    if (seen.has(item.videId)) return false;
    seen.add(item.videId);
    return true;
  });
  for (const item of incoming) {
    if (!seen.has(item.videId)) {
      seen.add(item.videId);
      existing.push(item);
    }
  }
  return existing;
}
'''

IMAGE = r'''// loon-change: Xiaohongshu imagefeed single traversal live-photo extraction v1
// loon-change: Xiaohongshu image traversal array-frame length cache v1
function imageEnhance(images, livePhotoCache) {
  // loon-change: Xiaohongshu image traversal array classification cache v1
  if (!images || typeof images !== "object") return images;
  const livePhotoTarget = Array.isArray(livePhotoCache) ? livePhotoCache : null;
  const quality = $.getdata("xiaohongshu.imageQuality");
  const originalPattern = /\?imageView2\/2[^&]*(?:&redImage\/frame\/0)/;
  const widthPattern = /imageView2\/2\/w\/\d+\/format/g;
  const heightPattern = /imageView2\/2\/h\/\d+\/format/g;
  let originalDone = false;
  const imagesIsArray = Array.isArray(images);
  const stack = [{value: images, index: 0, keys: null, length: imagesIsArray ? images.length : 0, root: true, isArray: imagesIsArray}];
  while (stack.length) {
    const frame = stack[stack.length - 1];
    const value = frame.value;
    if (frame.isArray) {
      if (frame.index >= frame.length) {
        stack.pop();
        continue;
      }
      const key = frame.index++;
      const child = value[key];
      if (frame.root && livePhotoTarget && child && typeof child === "object" && child.live_photo_file_id) {
        const livePhoto = child.live_photo;
        livePhotoTarget.push({
          file_id: child.live_photo_file_id,
          video_id: livePhoto?.media?.video_id,
          url: livePhoto?.media?.stream?.h265?.[0]?.master_url
        });
      }
      if (typeof child === "string" && child.includes("imageView2/2")) {
        if (quality === "original") {
          if (!originalDone) {
            const changed = child.replace(originalPattern, "?imageView2/0/format/png&redImage/frame/0");
            if (changed !== child) {
              value[key] = changed;
              originalDone = true;
            }
          }
        } else {
          value[key] = child.replace(widthPattern, "imageView2/2/w/2160/format")
            .replace(heightPattern, "imageView2/2/h/2160/format");
        }
      } else if (child && typeof child === "object") {
        const childIsArray = Array.isArray(child);
        stack.push({value: child, index: 0, keys: null, length: childIsArray ? child.length : 0, root: false, isArray: childIsArray});
      }
    } else {
      if (frame.keys === null) frame.keys = Object.keys(value);
      if (frame.index >= frame.keys.length) {
        stack.pop();
        continue;
      }
      const key = frame.keys[frame.index++];
      const child = value[key];
      if (typeof child === "string" && child.includes("imageView2/2")) {
        if (quality === "original") {
          if (!originalDone) {
            const changed = child.replace(originalPattern, "?imageView2/0/format/png&redImage/frame/0");
            if (changed !== child) {
              value[key] = changed;
              originalDone = true;
            }
          }
        } else {
          value[key] = child.replace(widthPattern, "imageView2/2/w/2160/format")
            .replace(heightPattern, "imageView2/2/h/2160/format");
        }
      } else if (child && typeof child === "object") {
        const childIsArray = Array.isArray(child);
        stack.push({value: child, index: 0, keys: null, length: childIsArray ? child.length : 0, root: false, isArray: childIsArray});
      }
    }
  }
  return images;
}'''

REPLACE_URL = r'''function replaceUrlContent(collectionA, collectionB) {
  const byFileId = new Map();
  for (const item of collectionB) {
    if (item && !byFileId.has(item.file_id)) byFileId.set(item.file_id, item);
  }
  for (const item of collectionA) {
    const found = byFileId.get(item.file_id);
    if (!found) continue;
    item.url = item.url !== ""
      ? item.url.replace(/^https?:\/\/.*\.mp4(\?[^"]*)?/g, found.url.match(/(.*)\.mp4/)[1] + ".mp4")
      : found.url;
  }
}'''

COMMENT_ARRAY_LENGTH_MARKER = "// loon-change: Xiaohongshu comment traversal cached array lengths v1"

COMMENT_HELPER = r'''function cleanCommentsAndCollectLivePhotos(data) {
  const livePhotos = [];
  const commentFrameTag = {};
  const videoInfoCache = new Map();
  // loon-change: Xiaohongshu parsed JSON tree traversal without visited WeakSet v1;
  // loon-change: Xiaohongshu flat comment stack frames v2;
  // JSON.parse creates a tree: nodes cannot be cyclic or shared by reference.
  // Only top-level comments and their direct sub-comments receive comment frames.
  const stack = [data];
  while (stack.length) {
    const entry = stack.pop();
    // Flat metadata slots avoid allocating a three-element tuple per comment.
    const isCommentFrame = (entry === true || entry === false) &&
      stack[stack.length - 1] === commentFrameTag;
    const isTopLevelComment = isCommentFrame && entry === true;
    let current = entry;
    let commentPictures = null;
    if (isCommentFrame) {
      stack.pop(); // commentFrameTag
      current = stack.pop();
    }
    if (!current || typeof current !== "object") continue;
    if (!Array.isArray(current) && "red_id" in current) delete current.red_id;
    if (isCommentFrame) {
      if (current.comment_type === 3) current.comment_type = 2;
      if (current.media_source_type === 1) current.media_source_type = 0;
      // loon-change: Xiaohongshu comment pictures reference cache v1
      commentPictures = current.pictures;
      // loon-change: Xiaohongshu comment traversal cached array lengths v1
      const commentPictureCount = commentPictures?.length || 0;
      if (commentPictureCount > 0) {
        for (let pictureIndex = 0; pictureIndex < commentPictureCount; pictureIndex++) {
          const picture = commentPictures[pictureIndex];
          if (picture && typeof picture === "object" && "red_id" in picture) delete picture.red_id;
          const videoId = picture.video_id;
          if (!videoId) continue;
          // loon-change: Xiaohongshu comment video-info cache single lookup v1
          const rawVideoInfo = picture.video_info;
          let picObj = videoInfoCache.get(rawVideoInfo);
          if (picObj === undefined) {
            picObj = JSON.parse(rawVideoInfo);
            videoInfoCache.set(rawVideoInfo, picObj);
          }
          const videoUrl = picObj.stream?.h265?.[0]?.master_url;
          if (videoUrl) livePhotos.push({videId: videoId, videoUrl});
        }
      }
    }
    if (Array.isArray(current)) {
      const currentLength = current.length;
      for (let index = currentLength - 1; index >= 0; index--) {
        const child = current[index];
        if (child && typeof child === "object") stack.push(child);
      }
    } else {
      for (const key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key)) continue;
        // Comment pictures were already traversed in the cached-length video pass.
        // Clean their direct red_id fields there and do not schedule the same array again.
        if (isCommentFrame && key === "pictures") continue;
        const child = current[key];
        if (!child || typeof child !== "object") continue;
        if (current === data && key === "comments" && Array.isArray(child)) {
          const commentCount = child.length;
          for (let index = commentCount - 1; index >= 0; index--) {
            const comment = child[index];
            if (comment && typeof comment === "object") stack.push(comment, commentFrameTag, true);
          }
        } else if (isCommentFrame && isTopLevelComment && key === "sub_comments" && Array.isArray(child)) {
          const subCommentCount = child.length;
          for (let index = subCommentCount - 1; index >= 0; index--) {
            const subComment = child[index];
            if (subComment && typeof subComment === "object") stack.push(subComment, commentFrameTag, false);
          }
        } else stack.push(child);
      }
    }
  }
  return livePhotos;
}'''
DEDUP = r'''function deDuplicateLivePhotos(livePhotos) {
  const seen = new Set();
  return compactInPlace(livePhotos, item => {
    if (seen.has(item.videId)) return false;
    seen.add(item.videId);
    return true;
  });
}'''

def once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise ValueError("%s anchor drift: expected 1, found %d" % (label, count))
    return source.replace(old, new, 1)

def between(source, start, end, replacement, label):
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("%s function boundary drift" % label)
    left = source.index(start)
    right = source.index(end, left + len(start))
    if right <= left:
        raise ValueError("%s function boundary order changed" % label)
    return source[:left] + replacement + "\n\n" + source[right:]

def apply_live_photo_cache_optimization(source):
    old = '''  livePhoto = JSON.parse(rsp);
  for (let item of livePhoto) {
    if (item.live_photo_file_id) {
      let myData = {
        file_id: item.live_photo_file_id,
        video_id: item.live_photo.media.video_id,
        url: item.live_photo.media.stream.h265[0].master_url
      };
      newDatas.push(myData);
    }
  }'''
    new = '''  livePhoto = JSON.parse(rsp);
  for (const item of livePhoto) {
    if (item?.file_id) {
      newDatas.push({
        file_id: item.file_id,
        video_id: item.video_id,
        url: item.url
      });
    }
  }'''
    if "const livePhotoCache = []" not in source:
        old_cache = '''      // Cache the original image URLs once, then mutate the parsed object in place.
      $.setdata(JSON.stringify(images_list), "redBookLivePhoto");
      imageEnhance(images_list);'''
        new_cache = '''      // Cache only fields consumed by the live-photo save endpoint.
      const livePhotoCache = [];
      if (Array.isArray(images_list)) {
        for (const image of images_list) {
          if (image?.live_photo_file_id) {
            livePhotoCache.push({
              file_id: image.live_photo_file_id,
              video_id: image.live_photo?.media?.video_id,
              url: image.live_photo?.media?.stream?.h265?.[0]?.master_url
            });
          }
        }
      }
      $.setdata(JSON.stringify(livePhotoCache), "redBookLivePhoto");
      imageEnhance(images_list);'''
        source = once(source, old_cache, new_cache, "compact live-photo cache writer")
    elif (
        'JSON.stringify(livePhotoCache), "redBookLivePhoto"' not in source
        or (
            "file_id: image.live_photo_file_id" not in source
            and "imageEnhance(images_list, livePhotoCache)" not in source
        )
    ):
        raise ValueError("compact live-photo cache writer drift")
    if "item?.file_id" not in source:
        source = once(source, old, new, "compact live-photo cache reader")
    elif "item.live_photo.media.stream.h265[0].master_url" in source:
        raise ValueError("legacy full live-photo cache reader remains")
    return source

IMAGE_FEED_MARKER = "// loon-change: Xiaohongshu imagefeed single traversal live-photo extraction v1"
IMAGE_ARRAY_LENGTH_MARKER = "// loon-change: Xiaohongshu image traversal array-frame length cache v1"
IMAGE_ARRAY_CLASSIFICATION_MARKER = "// loon-change: Xiaohongshu image traversal array classification cache v1"

def replace_image_enhance_helper(source, signature, label):
    end_marker = "function replaceUrlContent("
    if source.count(signature) != 1 or source.count(end_marker) != 1:
        raise ValueError("%s function boundary drift" % label)
    left = source.index(signature)
    prefix = source[:left]
    for marker in (IMAGE_ARRAY_LENGTH_MARKER, IMAGE_FEED_MARKER):
        marker_line = marker + "\n"
        if prefix.endswith(marker_line):
            prefix = prefix[:-len(marker_line)]
    right = source.index(end_marker, left + len(signature))
    return prefix + IMAGE + "\n\n" + source[right:]


def optimize_imagefeed_single_traversal(source):
    if IMAGE_FEED_MARKER in source:
        all_route = ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source
        signature = "function imageEnhance(images, livePhotoCache, responseMutation) {" if all_route else "function imageEnhance(images, livePhotoCache) {"
        if source.count(signature) != 1:
            raise ValueError("Xiaohongshu single-traversal image helper drifted; refusing overwrite")
        if IMAGE_ARRAY_LENGTH_MARKER not in source or IMAGE_ARRAY_CLASSIFICATION_MARKER not in source:
            if all_route:
                raise ValueError("Xiaohongshu all-route image helper lost traversal markers")
            source = replace_image_enhance_helper(source, signature, "image traversal classification cache")
        helper_start = source.index(signature)
        helper_end = source.index("function replaceUrlContent(", helper_start)
        helper = source[helper_start:helper_end]
        helper_signature = "function imageEnhance(images, livePhotoCache, responseMutation)" if all_route else "function imageEnhance(images, livePhotoCache)"
        required = (
            IMAGE_ARRAY_CLASSIFICATION_MARKER,
            helper_signature,
            "const livePhotoTarget = Array.isArray(livePhotoCache) ? livePhotoCache : null;",
            "const imagesIsArray = Array.isArray(images);",
            "isArray: imagesIsArray",
            "if (frame.isArray)",
            "const childIsArray = Array.isArray(child);",
            "isArray: childIsArray",
            "if (frame.index >= frame.length)",
            "frame.root && livePhotoTarget",
        )
        missing = [token for token in required if token not in helper]
        missing_source_markers = [
            marker for marker in (IMAGE_FEED_MARKER, IMAGE_ARRAY_LENGTH_MARKER)
            if marker not in source
        ]
        if missing or missing_source_markers:
            raise ValueError(
                "Xiaohongshu single-traversal image helper drifted; refusing overwrite; "
                "missing helper invariants=%r source markers=%r" % (missing, missing_source_markers)
            )
        if helper.count("Array.isArray(") != 4 or "if (Array.isArray(value))" in helper:
            raise ValueError("Xiaohongshu image array classification is not cached per traversal frame")
        if "if (frame.index >= value.length)" in helper or "for (const image of images_list)" in source:
            raise ValueError("Repeated image-array traversal or live-photo image traversal remains")
        return source

    source = replace_image_enhance_helper(
        source, "function imageEnhance(images) {", "single-traversal imageEnhance"
    )
    old = '''      const images_list = obj.data[0].note_list[0].images_list;
      // Cache only fields consumed by the live-photo save endpoint.
      const livePhotoCache = [];
      for (const image of images_list) {
        if (image?.live_photo_file_id) {
          livePhotoCache.push({
            file_id: image.live_photo_file_id,
            video_id: image.live_photo?.media?.video_id,
            url: image.live_photo?.media?.stream?.h265?.[0]?.master_url
          });
        }
      }
      $.setdata(JSON.stringify(livePhotoCache), "redBookLivePhoto");
      imageEnhance(images_list);'''
    new = '''      const images_list = obj.data[0].note_list[0].images_list;
      // Collect live-photo save fields during the image-enhancement traversal.
      const livePhotoCache = [];
      imageEnhance(images_list, livePhotoCache);
      $.setdata(JSON.stringify(livePhotoCache), "redBookLivePhoto");'''
    return once(source, old, new, "single-traversal imagefeed live-photo extraction")


VIDEO_SAVE_LOOKUP_MARKER = "// loon-change: Xiaohongshu video-save cached response and note ID v1"
VIDEO_SAVE_LOOKUP_OLD_WITH_BREAK = """} else if (url.includes("/note/video/save")) {
  let videoFeed = JSON.parse($.getdata("redBookVideoFeed")); // 读取持久化存储
  if (obj.data?.note_id !== "" && videoFeed?.length > 0) {
    for (let item of videoFeed) {
      if (item.id === obj.data.note_id) {
        obj.data.download_url = item.url;
        break;
      }
    }
  }
  // 解除下载限制
  if (obj.data?.disable) {
    delete obj.data.disable;
    delete obj.data.msg;
    obj.data.status = 2;
  }"""
VIDEO_SAVE_LOOKUP_OLD_WITHOUT_BREAK = """} else if (url.includes("/note/video/save")) {
  let videoFeed = JSON.parse($.getdata("redBookVideoFeed")); // 读取持久化存储
  if (obj.data?.note_id !== "" && videoFeed?.length > 0) {
    for (let item of videoFeed) {
      if (item.id === obj.data.note_id) {
        obj.data.download_url = item.url;
      }
    }
  }
  // 解除下载限制
  if (obj.data?.disable) {
    delete obj.data.disable;
    delete obj.data.msg;
    obj.data.status = 2;
  }"""
VIDEO_SAVE_LOOKUP_NEW = """} else if (url.includes("/note/video/save")) {
  // loon-change: Xiaohongshu video-save cached response and note ID v1
  const saveData = obj.data;
  const noteId = saveData?.note_id;
  const videoFeed = JSON.parse($.getdata("redBookVideoFeed"));
  const videoFeedLength = videoFeed?.length || 0;
  if (noteId !== "" && videoFeedLength > 0) {
    for (let read = 0; read < videoFeedLength; read++) {
      const item = videoFeed[read];
      if (item.id === noteId) {
        saveData.download_url = item.url;
        break;
      }
    }
  }
  // 解除下载限制
  if (saveData?.disable) {
    delete saveData.disable;
    delete saveData.msg;
    saveData.status = 2;
  }"""

def optimize_video_save_lookup(source):
    """Cache the response data, note ID and feed length before an indexed early-exit search."""
    required = (
        VIDEO_SAVE_LOOKUP_MARKER,
        "const saveData = obj.data;",
        "const noteId = saveData?.note_id;",
        "const videoFeedLength = videoFeed?.length || 0;",
        "for (let read = 0; read < videoFeedLength; read++)",
        "const item = videoFeed[read];",
        "if (item.id === noteId)",
        "saveData.download_url = item.url;",
        "if (saveData?.disable)",
    )
    if VIDEO_SAVE_LOOKUP_MARKER in source:
        if source.count(VIDEO_SAVE_LOOKUP_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Xiaohongshu video-save lookup structure drift")
        if "obj.data.note_id" in source or "obj.data.download_url" in source or "for (let item of videoFeed)" in source:
            raise ValueError("Xiaohongshu repeated video-save response reads remain")
        return source
    if source.count(VIDEO_SAVE_LOOKUP_OLD_WITH_BREAK) == 1:
        old = VIDEO_SAVE_LOOKUP_OLD_WITH_BREAK
    elif source.count(VIDEO_SAVE_LOOKUP_OLD_WITHOUT_BREAK) == 1:
        old = VIDEO_SAVE_LOOKUP_OLD_WITHOUT_BREAK
    else:
        raise ValueError("R-Store video-save lookup anchor drift; refusing optimization")
    source = source.replace(old, VIDEO_SAVE_LOOKUP_NEW, 1)
    if source.count(VIDEO_SAVE_LOOKUP_MARKER) != 1 or any(token not in source for token in required):
        raise ValueError("Xiaohongshu video-save lookup postcondition failed")
    return source

XIAOHONGSHU_V4_FUNCTION_ENTRY_MARKER = "// loon-change: Xiaohongshu v4 function-entry indexed scan v1"
OLD_V4_FUNCTION_ENTRY_BLOCK = """          if (item?.share_info?.function_entries?.length > 0) {
            const hasDownload = item.share_info.function_entries.some(entry => entry.type === "video_download");
            if (!hasDownload) {
              item.share_info.function_entries.push({type: "video_download"});
            }
          }"""
NEW_V4_FUNCTION_ENTRY_BLOCK = """          // loon-change: Xiaohongshu v4 function-entry indexed scan v1
          const shareInfo = item?.share_info;
          const functionEntries = shareInfo?.function_entries;
          const functionEntryCount = functionEntries?.length || 0;
          if (functionEntryCount > 0) {
            let hasDownload = false;
            for (let entryIndex = 0; entryIndex < functionEntryCount; entryIndex++) {
              const entry = functionEntries[entryIndex];
              if (entry.type === "video_download") {
                hasDownload = true;
                break;
              }
            }
            if (!hasDownload) {
              functionEntries.push({type: "video_download"});
            }
          }"""

VIDEO_SAVE_LAZY_CACHE_LOAD_MARKER = "// loon-change: Xiaohongshu video-save lazy cache load v1"

def optimize_video_save_lazy_cache_load(source):
    """Defer persistent cache read/JSON.parse until a non-empty note ID needs lookup."""
    marker = VIDEO_SAVE_LAZY_CACHE_LOAD_MARKER
    storage_read = 'getEnv().getdata("redBookVideoFeed")' if ENV_LAZY_INIT_MARKER in source else '$.getdata("redBookVideoFeed")'
    parse_statement = "const videoFeed = JSON.parse(" + storage_read + ");"
    required = (
        marker,
        'const noteId = saveData?.note_id;',
        'if (noteId !== "") {',
        parse_statement,
        'const videoFeedLength = videoFeed?.length || 0;',
        'if (videoFeedLength > 0) {',
        'saveData.download_url = item.url;',
        'if (saveData?.disable)',
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Xiaohongshu video-save lazy cache load structure drift")
        marker_index = source.index(marker)
        parse_index = source.index(parse_statement)
        guard_index = source.index('if (noteId !== "") {')
        restriction_index = source.index('if (saveData?.disable)')
        if not guard_index < marker_index < parse_index < restriction_index:
            raise ValueError("Xiaohongshu video-save cache parse escaped its lazy guard")
        legacy = 'const noteId = saveData?.note_id;\n  ' + parse_statement
        if legacy in source:
            raise ValueError("Xiaohongshu eager video-save cache load remains")
        return source

    if ENV_LAZY_INIT_MARKER in source:
        raise ValueError("Xiaohongshu Env marker exists without video-save lazy cache migration")
    old = '''  const noteId = saveData?.note_id;
  const videoFeed = JSON.parse($.getdata("redBookVideoFeed"));
  const videoFeedLength = videoFeed?.length || 0;
  if (noteId !== "" && videoFeedLength > 0) {'''
    new = '''  const noteId = saveData?.note_id;
  if (noteId !== "") {
    // loon-change: Xiaohongshu video-save lazy cache load v1
    const videoFeed = JSON.parse($.getdata("redBookVideoFeed"));
    const videoFeedLength = videoFeed?.length || 0;
    if (videoFeedLength > 0) {'''
    end_old = "\n  }\n  // 解除下载限制\n  if (saveData?.disable) {"
    end_new = "\n    }\n  }\n  // 解除下载限制\n  if (saveData?.disable) {"
    if source.count(old) != 1 or source.count(end_old) != 1:
        raise ValueError("Xiaohongshu video-save lazy cache insertion anchor drift")
    source = source.replace(old, new, 1).replace(end_old, end_new, 1)
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise ValueError("Xiaohongshu video-save lazy cache load postcondition failed")
    return source

def optimize_v4_function_entry_scan(source):
    """Cache V4 share-info/entries references and replace per-item some callbacks with an indexed scan."""
    marker = XIAOHONGSHU_V4_FUNCTION_ENTRY_MARKER
    required = (
        marker,
        "const shareInfo = item?.share_info;",
        "const functionEntries = shareInfo?.function_entries;",
        "const functionEntryCount = functionEntries?.length || 0;",
        "for (let entryIndex = 0; entryIndex < functionEntryCount; entryIndex++)",
        "const entry = functionEntries[entryIndex];",
        'if (entry.type === "video_download")',
        'functionEntries.push({type: "video_download"});',
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Xiaohongshu V4 function-entry scan structure drift")
        if "functionEntries.some(" in source or "item.share_info.function_entries.some(" in source:
            raise ValueError("Xiaohongshu V4 some callback remains")
        return source
    if source.count(OLD_V4_FUNCTION_ENTRY_BLOCK) != 1:
        if '.some(entry => entry.type === "video_download")' in source:
            raise ValueError("Xiaohongshu V4 function-entry anchor drift")
        return source
    source = source.replace(OLD_V4_FUNCTION_ENTRY_BLOCK, NEW_V4_FUNCTION_ENTRY_BLOCK, 1)
    if source.count(marker) != 1 or any(token not in source for token in required):
        raise ValueError("Xiaohongshu V4 function-entry scan postcondition failed")
    if "functionEntries.some(" in source or "item.share_info.function_entries.some(" in source:
        raise ValueError("Xiaohongshu V4 some callback remains")
    return source


VIDEO_FEED_LAZY_SERIALIZATION_MARKER = "// loon-change: Xiaohongshu V3/V4 lazy response serialization v1"

def optimize_videofeed_lazy_serialization(source):
    """Skip serializing unchanged V3/V4 video-feed response objects; retain V4 cache writes."""
    start = "} else if (isVideoFeedRoute) {"
    end = "} else if (isVideoSaveRoute) {"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Xiaohongshu video-feed lazy-serialization route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    all_route = ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source
    response_default = "let shouldSerializeResponse = false;" if all_route else "let shouldSerializeResponse = true;"
    done_expression = (
        '$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});'
        if all_route else '$done(shouldSerializeResponse ? {body: JSON.stringify(obj)} : {});'
    )
    required = (
        VIDEO_FEED_LAZY_SERIALIZATION_MARKER,
        response_default,
        "let videoFeedResponseModified = false;",
        "mediaSaveConfig.disable_save !== false",
        "mediaSaveConfig.disable_watermark !== true",
        "mediaSaveConfig.disable_weibo_cover !== true",
        "videoFeedResponseModified = true;",
        "shouldSerializeResponse = videoFeedResponseModified;",
        done_expression,
    )
    if VIDEO_FEED_LAZY_SERIALIZATION_MARKER in source:
        if (source.count(VIDEO_FEED_LAZY_SERIALIZATION_MARKER) != 1
                or any(token not in source for token in required)
                or '$done({body: JSON.stringify(obj)});' in source):
            raise ValueError("Xiaohongshu video-feed lazy-serialization marker/structure drift")
        if block.count("videoFeedResponseModified = true;") < 2:
            raise ValueError("Xiaohongshu video-feed mutation tracking is incomplete")
        return source

    parse_anchor = "let obj = JSON.parse(rsp_body);"
    if source.count(parse_anchor) != 1:
        raise ValueError("Xiaohongshu response parse anchor drift")
    source = source.replace(
        parse_anchor,
        parse_anchor + "\n" + VIDEO_FEED_LAZY_SERIALIZATION_MARKER
        + "\nlet shouldSerializeResponse = true;",
        1,
    )
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    block = block.replace(start, start + "\n  let videoFeedResponseModified = false;", 1)

    replacements = (
        (
            "          mediaSaveConfig.disable_save = false;",
            "          if (mediaSaveConfig.disable_save !== false) {\n"
            "            mediaSaveConfig.disable_save = false;\n"
            "            videoFeedResponseModified = true;\n"
            "          }",
        ),
        (
            "          mediaSaveConfig.disable_watermark = true;",
            "          if (mediaSaveConfig.disable_watermark !== true) {\n"
            "            mediaSaveConfig.disable_watermark = true;\n"
            "            videoFeedResponseModified = true;\n"
            "          }",
        ),
        (
            "          mediaSaveConfig.disable_weibo_cover = true;",
            "          if (mediaSaveConfig.disable_weibo_cover !== true) {\n"
            "            mediaSaveConfig.disable_weibo_cover = true;\n"
            "            videoFeedResponseModified = true;\n"
            "          }",
        ),
        (
            "            functionEntries.unshift(additem);",
            "            functionEntries.unshift(additem);\n"
            "            videoFeedResponseModified = true;",
        ),
        (
            '              functionEntries.push({type: "video_download"});',
            '              functionEntries.push({type: "video_download"});\n'
            "              videoFeedResponseModified = true;",
        ),
    )
    for old, new in replacements:
        if block.count(old) != 1:
            raise ValueError("Xiaohongshu video-feed lazy-serialization mutation anchor drift: " + old[:70])
        block = block.replace(old, new, 1)

    route_close = "  }\n// 视频保存请求\n"
    if block.count(route_close) != 1:
        raise ValueError("Xiaohongshu video-feed lazy-serialization route close drift")
    block = block.replace(
        route_close,
        "  }\n  shouldSerializeResponse = videoFeedResponseModified;\n// 视频保存请求\n",
        1,
    )
    source = source[:left] + block + source[right:]

    done_anchor = "$done({body: JSON.stringify(obj)});"
    if source.count(done_anchor) != 1:
        raise ValueError("Xiaohongshu response completion anchor drift")
    source = source.replace(
        done_anchor,
        "$done(shouldSerializeResponse ? {body: JSON.stringify(obj)} : {});",
        1,
    )
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    if (any(token not in source for token in required)
            or block.count("videoFeedResponseModified = true;") < 2):
        raise ValueError("Xiaohongshu video-feed lazy-serialization postcondition failed")
    return source


VIDEO_FEED_HOTPATH_MARKER = "// loon-change: Xiaohongshu V3/V4 video-feed hot-path reference cache v1"

def optimize_videofeed_hotpath_references(source):
    """Cache V3/V4 video-feed arrays, per-item nested references, and H.265 stream fields."""
    if CACHED_ROUTE_DISPATCH_MARKER in source:
        start = "} else if (isVideoFeedRoute) {"
        end = "} else if (isVideoSaveRoute) {"
    else:
        start = '} else if (url.includes("/note/videofeed")) {'
        end = '// 视频保存请求\n} else if (url.includes("/note/video/save")) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Xiaohongshu video-feed route boundary drift")
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    required = (
        VIDEO_FEED_HOTPATH_MARKER,
        "const videoFeedItemsV3 = obj?.data;",
        "const videoFeedItemsV3Length = videoFeedItemsV3?.length || 0;",
        "const mediaSaveConfig = item?.media_save_config;",
        "const shareInfo = item?.share_info;",
        "const functionEntries = shareInfo?.function_entries;",
        "const functionEntryCount = functionEntries?.length || 0;",
        "if (functionEntryCount > 0)",
        "const videoFeedItemsV4 = obj?.data;",
        "const videoFeedItemsV4Length = videoFeedItemsV4?.length || 0;",
        "const videoInfoV2 = item?.video_info_v2;",
        "const h265ListLength = Array.isArray(h265List) ? h265List.length : 0;",
        "const streamUrl = stream.master_url;",
        "const rawHeight = stream.height;",
        "const noteId = item?.id;",
    )
    if VIDEO_FEED_HOTPATH_MARKER in block:
        if block.count(VIDEO_FEED_HOTPATH_MARKER) != 1 or any(token not in block for token in required):
            raise ValueError("Xiaohongshu video-feed cache structure drift")
        forbidden = (
            "for (let item of obj.data)",
            "if (obj?.data?.length > 0)",
            "if (obj.data?.length > 0)",
            "item?.share_info?.function_entries",
            "item.media_save_config.",
            "item.share_info.function_entries",
            "item?.video_info_v2?.media?.stream?.h265",
            "stream.master_url || !stream.height",
            "Number(stream.height)",
            "selectedStream?.master_url",
        )
        if any(token in block for token in forbidden):
            raise ValueError("Xiaohongshu repeated video-feed response reads remain")
        return source
    oldV3 = '''    if (obj?.data?.length > 0) {
      for (let item of obj.data) {
        if (item?.media_save_config) {
          // 水印开关
          item.media_save_config.disable_save = false;
          item.media_save_config.disable_watermark = true;
          item.media_save_config.disable_weibo_cover = true;
        }
        if (item?.share_info?.function_entries?.length > 0) {
          // 下载限制
          const additem = {type: "video_download"};
          let func = item.share_info.function_entries[0];
          if (func?.type !== "video_download") {
            // 向数组开头添加对象
            item.share_info.function_entries.unshift(additem);
          }
        }
      }
    }'''
    newV3 = '''    // loon-change: Xiaohongshu V3 video-feed cached item references v1
    const videoFeedItemsV3 = obj?.data;
    const videoFeedItemsV3Length = videoFeedItemsV3?.length || 0;
    if (videoFeedItemsV3Length > 0) {
      for (let itemIndex = 0; itemIndex < videoFeedItemsV3Length; itemIndex++) {
        const item = videoFeedItemsV3[itemIndex];
        const mediaSaveConfig = item?.media_save_config;
        if (mediaSaveConfig) {
          // 水印开关
          mediaSaveConfig.disable_save = false;
          mediaSaveConfig.disable_watermark = true;
          mediaSaveConfig.disable_weibo_cover = true;
        }
        const shareInfo = item?.share_info;
        const functionEntries = shareInfo?.function_entries;
        const functionEntriesLength = functionEntries?.length || 0;
        if (functionEntriesLength > 0) {
          // 下载限制
          const additem = {type: "video_download"};
          const func = functionEntries[0];
          if (func?.type !== "video_download") {
            // 向数组开头添加对象
            functionEntries.unshift(additem);
          }
        }
      }
    }'''
    oldV4Start = '    let videoData = [];\n    if (obj.data?.length > 0) {'
    oldV4End = '        $.setdata(JSON.stringify(videoData), "redBookVideoFeed");\n    }'
    newV4 = '''    let videoData = [];
    // loon-change: Xiaohongshu V4 video-feed cached item references v1
    const videoFeedItemsV4 = obj?.data;
    const videoFeedItemsV4Length = videoFeedItemsV4?.length || 0;
    if (videoFeedItemsV4Length > 0) {
        for (let itemIndex = 0; itemIndex < videoFeedItemsV4Length; itemIndex++) {
          const item = videoFeedItemsV4[itemIndex];
          // 添加下载按钮（如果未存在）
          // loon-change: Xiaohongshu v4 function-entry indexed scan v1
          const shareInfo = item?.share_info;
          const functionEntries = shareInfo?.function_entries;
          const functionEntryCount = functionEntries?.length || 0;
          if (functionEntryCount > 0) {
            let hasDownload = false;
            for (let entryIndex = 0; entryIndex < functionEntryCount; entryIndex++) {
              const entry = functionEntries[entryIndex];
              if (entry.type === "video_download") {
                hasDownload = true;
                break;
              }
            }
            if (!hasDownload) {
              functionEntries.push({type: "video_download"});
            }
          }
    
          // 提取 H.265 视频流
          const videoInfoV2 = item?.video_info_v2;
          const mediaInfo = videoInfoV2?.media;
          const streamInfo = mediaInfo?.stream;
          const h265List = streamInfo?.h265 || [];
          const h265ListLength = Array.isArray(h265List) ? h265List.length : 0;
          if (h265ListLength === 0) {
            continue;
          }
    
          // Select the highest-resolution stream in one pass; preserve first item on ties.
          let selectedStreamUrl = "";
          let selectedHeight = -Infinity;
          for (let streamIndex = 0; streamIndex < h265ListLength; streamIndex++) {
            const stream = h265List[streamIndex];
            if (!stream) continue;
            const streamUrl = stream.master_url;
            const rawHeight = stream.height;
            if (!streamUrl || !rawHeight) continue;
            const streamHeight = Number(rawHeight);
            if (streamHeight > selectedHeight) {
              selectedStreamUrl = streamUrl;
              selectedHeight = streamHeight;
            }
          }
    
          // 存入缓存数组
          const noteId = item?.id;
          if (noteId && selectedStreamUrl) {
            videoData.push({id: noteId, url: selectedStreamUrl});
          }
        }
        // 写入本地持久化缓存
        $.setdata(JSON.stringify(videoData), "redBookVideoFeed");
    }'''
    if source.count(oldV3) != 1:
        raise ValueError("Xiaohongshu V3 video-feed cache anchor drift")
    source = source.replace(oldV3, newV3, 1)
    if source.count(oldV4Start) != 1 or source.count(oldV4End) != 1:
        raise ValueError("Xiaohongshu V4 video-feed cache anchor drift")
    leftV4 = source.index(oldV4Start)
    rightV4 = source.index(oldV4End, leftV4) + len(oldV4End)
    source = source[:leftV4] + newV4 + source[rightV4:]
    left = source.index(start)
    right = source.index(end, left + len(start))
    block = source[left:right]
    block = block.replace(start, start + "\n  " + VIDEO_FEED_HOTPATH_MARKER, 1)
    if any(token not in block for token in required):
        raise ValueError("Xiaohongshu video-feed cache postcondition failed")
    return source[:left] + block + source[right:]



COMPACTION_MARKER = "// loon-change: Xiaohongshu callback-free mode-dispatched compaction v1"
COMPACT_HELPER = r'''// loon-change: Xiaohongshu callback-free mode-dispatched compaction v1
function compactXhsInPlace(items, mode, seen) {
  const length = items.length;
  let write = 0;

  if (mode === "removeVoteTags") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.type !== "interact_vote") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "keepFriendPosts") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.recommend_reason === "friend_post") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "removeRecommendUsers") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.recommend_reason !== "recommend_user") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "keepNotes") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.model_type === "note") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "removeHomefeedAds") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (!item) {
        if (write !== read) items[write] = item;
        write++;
        continue;
      }
      if (item.model_type === "live_v2" ||
          Object.prototype.hasOwnProperty.call(item, "ads_info") ||
          Object.prototype.hasOwnProperty.call(item, "card_icon") ||
          item.note_attributes?.includes("goods")) continue;
      if (item.related_ques) delete item.related_ques;
      if (write !== read) items[write] = item;
      write++;
    }
  } else if (mode === "dedupeLivePhotos") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const videoId = item.videId;
      if (seen.has(videoId)) continue;
      seen.add(videoId);
      if (write !== read) items[write] = item;
      write++;
    }
  } else {
    return items;
  }

  if (write !== length) items.length = write;
  return items;
}'''
APPEND_UNIQUE_OLD = r'''function appendUniqueLivePhotos(existing, incoming) {
  const seen = new Set();
  compactInPlace(existing, item => {
    if (seen.has(item.videId)) return false;
    seen.add(item.videId);
    return true;
  });
  for (const item of incoming) {
    if (!seen.has(item.videId)) {
      seen.add(item.videId);
      existing.push(item);
    }
  }
  return existing;
}'''
APPEND_UNIQUE_NEW = r'''function appendUniqueLivePhotos(existing, incoming) {
  const seen = new Set();
  compactXhsInPlace(existing, "dedupeLivePhotos", seen);
  for (const item of incoming) {
    const videoId = item.videId;
    if (!seen.has(videoId)) {
      seen.add(videoId);
      existing.push(item);
    }
  }
  return existing;
}'''
HOMEFEED_OLD = r'''compactInPlace(obj.data, item => {
      if (!item) return true;
      if (item.model_type === "live_v2" ||
          Object.prototype.hasOwnProperty.call(item, "ads_info") ||
          Object.prototype.hasOwnProperty.call(item, "card_icon") ||
          item.note_attributes?.includes("goods")) return false;
      if (item.related_ques) delete item.related_ques;
      return true;
    });'''
HOMEFEED_NEW = r'''compactXhsInPlace(obj.data, "removeHomefeedAds");'''
DEDUP_NEW = r'''function deDuplicateLivePhotos(livePhotos) {
  const seen = new Set();
  return compactXhsInPlace(livePhotos, "dedupeLivePhotos", seen);
}'''

DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER = "// loon-change: Xiaohongshu duplicate live-photo cache persistence elision v1"
APPEND_UNIQUE_RESULT = r'''function appendUniqueLivePhotos(existing, incoming) {
  // loon-change: Xiaohongshu duplicate live-photo cache persistence elision v1
  const originalLength = existing.length;
  const seen = new Set();
  compactXhsInPlace(existing, "dedupeLivePhotos", seen);
  let modified = existing.length !== originalLength;
  for (const item of incoming) {
    const videoId = item.videId;
    if (!seen.has(videoId)) {
      seen.add(videoId);
      existing.push(item);
      modified = true;
    }
  }
  return modified;
}'''
COMMENT_CACHE_PERSISTENCE_OLD = r'''    let commitsRsp;
    const commitsCache = getEnv().getdata("xiaohongshu.comments.rsp");
    if (!commitsCache) {
      commitsRsp = {noteId: note_id, livePhotos: livePhotos};
    } else {
      commitsRsp = JSON.parse(commitsCache);
      if (commitsRsp.noteId === note_id) {
        commitsRsp.livePhotos = appendUniqueLivePhotos(commitsRsp.livePhotos, livePhotos);
      } else {
        commitsRsp = {noteId: note_id, livePhotos: livePhotos};
      }
    }
    getEnv().setdata(JSON.stringify(commitsRsp), "xiaohongshu.comments.rsp");'''
COMMENT_CACHE_PERSISTENCE_NEW = r'''    let commitsRsp;
    let shouldPersistCache = false;
    const commitsCache = getEnv().getdata("xiaohongshu.comments.rsp");
    if (!commitsCache) {
      commitsRsp = {noteId: note_id, livePhotos: livePhotos};
      shouldPersistCache = true;
    } else {
      commitsRsp = JSON.parse(commitsCache);
      if (commitsRsp.noteId === note_id) {
        shouldPersistCache = appendUniqueLivePhotos(commitsRsp.livePhotos, livePhotos);
      } else {
        commitsRsp = {noteId: note_id, livePhotos: livePhotos};
        shouldPersistCache = true;
      }
    }
    if (shouldPersistCache) {
      getEnv().setdata(JSON.stringify(commitsRsp), "xiaohongshu.comments.rsp");
    }'''


def optimize_duplicate_live_photo_cache_persistence(source):
    """Skip cache serialization/storage writes when a comment page adds no new live-photo data."""
    if DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER in source:
        required = (
            DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER,
            "const originalLength = existing.length;",
            "let modified = existing.length !== originalLength;",
            "modified = true;",
            "return modified;",
            "let shouldPersistCache = false;",
            "shouldPersistCache = appendUniqueLivePhotos(commitsRsp.livePhotos, livePhotos);",
            'if (shouldPersistCache) {\n      getEnv().setdata(JSON.stringify(commitsRsp), "xiaohongshu.comments.rsp");\n    }',
        )
        if source.count(DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Xiaohongshu duplicate live-photo cache persistence marker/structure drift")
        if APPEND_UNIQUE_NEW in source or COMMENT_CACHE_PERSISTENCE_OLD in source:
            raise ValueError("Xiaohongshu live-photo cache persistence is still unconditional")
        return source

    if source.count(APPEND_UNIQUE_NEW) != 1:
        raise ValueError("Xiaohongshu append-unique live-photo helper anchor drift")
    if source.count(COMMENT_CACHE_PERSISTENCE_OLD) != 1:
        raise ValueError("Xiaohongshu comment cache persistence route anchor drift")
    source = source.replace(APPEND_UNIQUE_NEW, APPEND_UNIQUE_RESULT, 1)
    source = source.replace(COMMENT_CACHE_PERSISTENCE_OLD, COMMENT_CACHE_PERSISTENCE_NEW, 1)
    if DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER not in source or "if (shouldPersistCache) {" not in source:
        raise ValueError("Xiaohongshu duplicate live-photo cache persistence postcondition failed")
    return source



def optimize_callback_free_compaction(source):
    """Replace predicate callbacks with explicit stable in-place compaction loops."""
    if COMPACTION_MARKER in source:
        all_route = ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source
        helper_signature = "function compactXhsInPlace(items, mode, seen, responseMutation)" if all_route else "function compactXhsInPlace(items, mode, seen)"
        response_suffix = ", undefined, responseMutation" if all_route else ""
        required = (
            COMPACTION_MARKER,
            helper_signature,
            'compactXhsInPlace(obj.data.items, "keepFriendPosts"' + response_suffix + ');',
            'compactXhsInPlace(obj.data.items, "removeRecommendUsers"' + response_suffix + ');',
            'compactXhsInPlace(obj.data, "removeHomefeedAds"' + response_suffix + ');',
            'compactXhsInPlace(obj.data.items, "keepNotes"' + response_suffix + ');',
            'compactXhsInPlace(existing, "dedupeLivePhotos", seen);',
            'return compactXhsInPlace(livePhotos, "dedupeLivePhotos", seen);',
        )
        hashtag_call = ('compactXhsInPlace(hashTag, "removeVoteTags", undefined, responseMutation);'
                        if all_route else 'compactXhsInPlace(hashTag, "removeVoteTags");')
        if (source.count(COMPACTION_MARKER) != 1
                or any(token not in source for token in required)
                or hashtag_call not in source):
            raise ValueError("Xiaohongshu callback-free compaction marker/structure drift")
        if "compactInPlace(" in source or "keep(item, read)" in source:
            raise ValueError("Xiaohongshu predicate-callback compaction remains")
        return source

    old_helper = """function compactInPlace(items, keep) {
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
    if source.count(old_helper) != 1:
        raise ValueError("Xiaohongshu generic compaction helper anchor drift")
    source = source.replace(old_helper, COMPACT_HELPER, 1)
    source = once(source, APPEND_UNIQUE_OLD, APPEND_UNIQUE_NEW, "append unique live-photo compaction")
    source = once(source, 'compactInPlace(item.hash_tag, tag => tag?.type !== "interact_vote");',
                  'compactXhsInPlace(item.hash_tag, "removeVoteTags");', "hashtag compaction")
    source = once(source, 'compactInPlace(obj.data.items, item => item?.recommend_reason === "friend_post");',
                  'compactXhsInPlace(obj.data.items, "keepFriendPosts");', "followings compaction")
    source = once(source, 'compactInPlace(obj.data.items, item => item?.recommend_reason !== "recommend_user");',
                  'compactXhsInPlace(obj.data.items, "removeRecommendUsers");', "follow-list compaction")
    source = once(source, 'compactInPlace(obj.data.items, item => item?.model_type === "note");',
                  'compactXhsInPlace(obj.data.items, "keepNotes");', "search compaction")
    source = once(source, HOMEFEED_OLD, HOMEFEED_NEW, "homefeed compaction")
    source = once(source, DEDUP, DEDUP_NEW, "live-photo deduplication")
    if "compactInPlace(" in source:
        raise ValueError("Xiaohongshu generic predicate compaction remains")
    if source.count(COMPACTION_MARKER) != 1:
        raise ValueError("Xiaohongshu callback-free compaction marker postcondition failed")
    return source


def apply_cache_miss_fast_exit(source):
    if CACHE_MISS_FAST_EXIT_MARKER in source:
        if source.count(CACHE_MISS_FAST_EXIT_MARKER) != 1:
            raise ValueError("Xiaohongshu cache-miss fast-exit marker duplicated")
        return source
    old = "let rsp_body = $response.body;\nlet obj = JSON.parse(rsp_body);"
    snippet = '''let rsp_body = $response.body;
// loon-change: Xiaohongshu cache-miss response fast exit v1
const livePhotoSaveCache = url.includes("/note/live_photo/save") ? $.getdata("redBookLivePhoto") : null;
const commentVideoCache = url.includes("/interaction/comment/video/download") ? $.getdata("xiaohongshu.comments.rsp") : null;
const cacheMiss = (url.includes("/note/live_photo/save") && (livePhotoSaveCache == null || livePhotoSaveCache.length === 0)) ||
  (url.includes("/interaction/comment/video/download") && !commentVideoCache);
if (cacheMiss) {
  $done({body: rsp_body});
} else {
let obj = JSON.parse(rsp_body);'''
    source = once(source, old, snippet, "cache-miss response fast exit")
    source = once(source, 'let rsp = $.getdata("redBookLivePhoto");', "let rsp = livePhotoSaveCache;", "live-photo cache reuse")
    branch = '} else if (url.includes("/interaction/comment/video/download")) {'
    start = source.index(branch)
    prefix, tail = source[:start], source[start:]
    tail = once(tail, 'const commitsCache = $.getdata("xiaohongshu.comments.rsp");',
                 "const commitsCache = commentVideoCache;", "comment cache reuse")
    source = prefix + tail
    source = once(source, "\n}\n\n// 小红书画质增强：加载2K分辨率的图片",
                  "\n}\n}\n\n// 小红书画质增强：加载2K分辨率的图片", "close cache guard")
    return source


def apply_preparse_route_guard(source):
    if PRE_PARSE_ROUTE_GUARD_MARKER in source:
        required = (
            PRE_PARSE_ROUTE_GUARD_MARKER,
            "const shouldProcess = isImageFeedRoute ||",
            "const cacheMiss = !shouldProcess ||",
            'url.includes("/interaction/comment/video/download")',
            'url.includes("/note/imagefeed")',
            'url.includes("/note/feed")',
            'url.includes("/search/banner_list")',
            'url.includes("/search/hot_list")',
            'url.includes("/system_service/config")',
            'url.includes("/note/widgets")',
            'url.includes("/user/followings/followfeed")',
            'url.includes("/note/videofeed")',
            'url.includes("/note/video/save")',
            'url.includes("/followfeed")',
            'url.includes("/search/hint")',
            'url.includes("/search/trending")',
            'url.includes("/recommend/user/follow_recommend")',
            'url.includes("/homefeed")',
            'url.includes("/search/notes")',
            'url.includes("/note/comment")',
        )
        guard_start = source.index(PRE_PARSE_ROUTE_GUARD_MARKER)
        guard_end = source.index("if (cacheMiss) {", guard_start)
        guard_block = source[guard_start:guard_end]
        if source.count(PRE_PARSE_ROUTE_GUARD_MARKER) != 1 or any(token not in guard_block for token in required):
            raise ValueError("R-Store Xiaohongshu pre-parse route guard marker/structure drift")
        return source

    old = '''let rsp_body = $response.body;
// loon-change: Xiaohongshu cache-miss response fast exit v1
const livePhotoSaveCache = url.includes("/note/live_photo/save") ? $.getdata("redBookLivePhoto") : null;
const commentVideoCache = url.includes("/interaction/comment/video/download") ? $.getdata("xiaohongshu.comments.rsp") : null;
const cacheMiss = (url.includes("/note/live_photo/save") && (livePhotoSaveCache == null || livePhotoSaveCache.length === 0)) ||
  (url.includes("/interaction/comment/video/download") && !commentVideoCache);'''
    new = '''let rsp_body = $response.body;
// loon-change: R-Store Xiaohongshu pre-parse supported-route guard v1
const isImageFeedRoute = url.includes("/note/imagefeed") || url.includes("/note/feed");
const isLivePhotoSaveRoute = url.includes("/note/live_photo/save");
const isCommentVideoDownloadRoute = url.includes("/interaction/comment/video/download");
const shouldProcess = isImageFeedRoute ||
  isLivePhotoSaveRoute ||
  isCommentVideoDownloadRoute ||
  url.includes("/search/banner_list") ||
  url.includes("/search/hot_list") ||
  url.includes("/system_service/config") ||
  url.includes("/note/widgets") ||
  url.includes("/user/followings/followfeed") ||
  url.includes("/note/videofeed") ||
  url.includes("/note/video/save") ||
  (url.includes("/followfeed") && !url.includes("/user/followings")) ||
  url.includes("/search/hint") ||
  url.includes("/search/trending") ||
  url.includes("/recommend/user/follow_recommend") ||
  url.includes("/homefeed") ||
  url.includes("/search/notes") ||
  url.includes("/note/comment");
// loon-change: Xiaohongshu cache-miss response fast exit v1
const livePhotoSaveCache = isLivePhotoSaveRoute ? $.getdata("redBookLivePhoto") : null;
const commentVideoCache = isCommentVideoDownloadRoute ? $.getdata("xiaohongshu.comments.rsp") : null;
const cacheMiss = !shouldProcess ||
  (isLivePhotoSaveRoute && (livePhotoSaveCache == null || livePhotoSaveCache.length === 0)) ||
  (isCommentVideoDownloadRoute && !commentVideoCache);'''
    return once(source, old, new, "pre-parse supported-route guard")


CACHED_ROUTE_DISPATCH_MARKER = "// loon-change: R-Store Xiaohongshu cached route dispatch v1"
CACHED_VIDEO_ROUTE_MARKER = "// loon-change: R-Store Xiaohongshu cached video-feed version routes v1"

def optimize_cached_route_dispatch(source):
    if CACHED_ROUTE_DISPATCH_MARKER in source:
        required = (
            CACHED_ROUTE_DISPATCH_MARKER,
            "const isSearchBannerRoute = url.includes(\"/search/banner_list\");",
            "const isOtherFollowFeedRoute = url.includes(\"/followfeed\") && !url.includes(\"/user/followings\");",
            "const isNoteCommentRoute = url.includes(\"/note/comment\");",
            CACHED_VIDEO_ROUTE_MARKER,
            "const isVideoFeedV3Route = isVideoFeedRoute && url.includes(\"/v3/\");",
            "const isVideoFeedV4Route = isVideoFeedRoute && url.includes(\"/v4/\");",
            "if (isSearchHotListRoute) {",
            "} else if (isOtherFollowFeedRoute) {",
            "if (isVideoFeedV3Route) {",
            "} else if (isVideoFeedV4Route) {",
        )
        if any(token not in source for token in required):
            raise ValueError("R-Store Xiaohongshu cached route dispatch marker/structure drift")
        return source

    declarations = (
        CACHED_ROUTE_DISPATCH_MARKER + "\n"
        "const isSearchBannerRoute = url.includes(\"/search/banner_list\");\n"
        "const isSearchHotListRoute = url.includes(\"/search/hot_list\");\n"
        "const isSystemConfigRoute = url.includes(\"/system_service/config\");\n"
        "const isNoteWidgetsRoute = url.includes(\"/note/widgets\");\n"
        "const isFollowingsFeedRoute = url.includes(\"/user/followings/followfeed\");\n"
        "const isVideoFeedRoute = url.includes(\"/note/videofeed\");\n"
        "const isVideoSaveRoute = url.includes(\"/note/video/save\");\n"
        "const isOtherFollowFeedRoute = url.includes(\"/followfeed\") && !url.includes(\"/user/followings\");\n"
        "const isSearchHintRoute = url.includes(\"/search/hint\");\n"
        "const isSearchTrendingRoute = url.includes(\"/search/trending\");\n"
        "const isFollowRecommendRoute = url.includes(\"/recommend/user/follow_recommend\");\n"
        "const isHomeFeedRoute = url.includes(\"/homefeed\");\n"
        "const isSearchNotesRoute = url.includes(\"/search/notes\");\n"
        "const isNoteCommentRoute = url.includes(\"/note/comment\");\n"
        + CACHED_VIDEO_ROUTE_MARKER + "\n"
        "const isVideoFeedV3Route = isVideoFeedRoute && url.includes(\"/v3/\");\n"
        "const isVideoFeedV4Route = isVideoFeedRoute && url.includes(\"/v4/\");"
    )
    anchor = 'const isCommentVideoDownloadRoute = url.includes("/interaction/comment/video/download");\n'
    source = once(source, anchor, anchor + declarations + "\n", "cached route declarations")

    guard_replacements = (
        ('  url.includes("/search/banner_list") ||', "  isSearchBannerRoute ||"),
        ('  url.includes("/search/hot_list") ||', "  isSearchHotListRoute ||"),
        ('  url.includes("/system_service/config") ||', "  isSystemConfigRoute ||"),
        ('  url.includes("/note/widgets") ||', "  isNoteWidgetsRoute ||"),
        ('  url.includes("/user/followings/followfeed") ||', "  isFollowingsFeedRoute ||"),
        ('  url.includes("/note/videofeed") ||', "  isVideoFeedRoute ||"),
        ('  url.includes("/note/video/save") ||', "  isVideoSaveRoute ||"),
        ('  (url.includes("/followfeed") && !url.includes("/user/followings")) ||', "  isOtherFollowFeedRoute ||"),
        ('  url.includes("/search/hint") ||', "  isSearchHintRoute ||"),
        ('  url.includes("/search/trending") ||', "  isSearchTrendingRoute ||"),
        ('  url.includes("/recommend/user/follow_recommend") ||', "  isFollowRecommendRoute ||"),
        ('  url.includes("/homefeed") ||', "  isHomeFeedRoute ||"),
        ('  url.includes("/search/notes") ||', "  isSearchNotesRoute ||"),
        ('  url.includes("/note/comment");', "  isNoteCommentRoute;"),
    )
    for old, new in guard_replacements:
        source = once(source, old, new, "cached shouldProcess route")

    branch_replacements = (
        ('if (url.includes("/note/imagefeed") || url.includes("/note/feed")) {', "if (isImageFeedRoute) {"),
        ('} else if (url.includes("/note/live_photo/save")) {', "} else if (isLivePhotoSaveRoute) {"),
        ('} else if (url.includes("/search/banner_list")) {', "} else if (isSearchBannerRoute) {"),
        ('} else if (url.includes("/search/hot_list")) {', "} else if (isSearchHotListRoute) {"),
        ('} else if (url.includes("/system_service/config")) {', "} else if (isSystemConfigRoute) {"),
        ('} else if (url.includes("/note/widgets")) {', "} else if (isNoteWidgetsRoute) {"),
        ('} else if (url.includes("/user/followings/followfeed")) {', "} else if (isFollowingsFeedRoute) {"),
        ('} else if (url.includes("/note/videofeed")) {', "} else if (isVideoFeedRoute) {"),
        ('if (url.includes("/v3/")) {', "if (isVideoFeedV3Route) {"),
        ('} else if (url.includes("/v4/")) {', "} else if (isVideoFeedV4Route) {"),
        ('} else if (url.includes("/note/video/save")) {', "} else if (isVideoSaveRoute) {"),
        ('} else if (url.includes("/followfeed") && !url.includes("/user/followings")) {', "} else if (isOtherFollowFeedRoute) {"),
        ('} else if (url.includes("/search/hint")) {', "} else if (isSearchHintRoute) {"),
        ('} else if (url.includes("/search/trending")) {', "} else if (isSearchTrendingRoute) {"),
        ('} else if (url.includes("/recommend/user/follow_recommend")) {', "} else if (isFollowRecommendRoute) {"),
        ('} else if (url.includes("/homefeed")) {', "} else if (isHomeFeedRoute) {"),
        ('} else if (url.includes("/search/notes")) {', "} else if (isSearchNotesRoute) {"),
        ('} else if (url.includes("/note/comment")) {', "} else if (isNoteCommentRoute) {"),
        ('} else if (url.includes("/interaction/comment/video/download")) {', "} else if (isCommentVideoDownloadRoute) {"),
    )
    for old, new in branch_replacements:
        source = once(source, old, new, "cached route branch")
    return source


IMAGEFEED_NOTE_LIST_CACHE_MARKER = "// loon-change: Xiaohongshu imagefeed note-list single-read indexed traversal v1"
IMAGEFEED_NOTE_LIST_CACHE_OLD = "  if (obj?.data?.length > 0) {\n    if (obj.data[0]?.note_list?.length > 0) {\n      for (let item of obj.data[0].note_list) {\n        if (item?.media_save_config) {\n          // 水印开关\n          item.media_save_config.disable_save = false;\n          item.media_save_config.disable_watermark = true;\n          item.media_save_config.disable_weibo_cover = true;\n        }\n        if (item?.share_info?.function_entries?.length > 0) {\n          // 下载限制\n          const addItem = {type: \"video_download\"};\n          let func = item.share_info.function_entries[0];\n          if (func?.type !== \"video_download\") {\n            // 向数组开头添加对象\n            item.share_info.function_entries.unshift(addItem);\n          }\n        }\n        // 处理帖子引用的标签\n        if (item.hash_tag) {\n          compactXhsInPlace(item.hash_tag, \"removeVoteTags\");\n        }\n      }\n\n      const images_list = obj.data[0].note_list[0].images_list;\n      // Collect live-photo save fields during the image-enhancement traversal.\n      const livePhotoCache = [];\n      imageEnhance(images_list, livePhotoCache);\n      $.setdata(JSON.stringify(livePhotoCache), \"redBookLivePhoto\");\n    }\n  }"
IMAGEFEED_NOTE_LIST_CACHE_NEW = "  // loon-change: Xiaohongshu imagefeed note-list single-read indexed traversal v1\n  const imageFeedData = obj?.data;\n  const imageFeedDataLength = imageFeedData?.length || 0;\n  if (imageFeedDataLength > 0) {\n    const firstFeedItem = imageFeedData[0];\n    const noteList = firstFeedItem?.note_list;\n    const noteListLength = noteList?.length || 0;\n    if (noteListLength > 0) {\n      for (let noteIndex = 0; noteIndex < noteListLength; noteIndex++) {\n        const item = noteList[noteIndex];\n        const mediaSaveConfig = item?.media_save_config;\n        if (mediaSaveConfig) {\n          // 水印开关\n          mediaSaveConfig.disable_save = false;\n          mediaSaveConfig.disable_watermark = true;\n          mediaSaveConfig.disable_weibo_cover = true;\n        }\n        const shareInfo = item?.share_info;\n        const functionEntries = shareInfo?.function_entries;\n        const functionEntriesLength = functionEntries?.length || 0;\n        if (functionEntriesLength > 0) {\n          // 下载限制\n          const addItem = {type: \"video_download\"};\n          const func = functionEntries[0];\n          if (func?.type !== \"video_download\") {\n            // 向数组开头添加对象\n            functionEntries.unshift(addItem);\n          }\n        }\n        // 处理帖子引用的标签\n        const hashTag = item?.hash_tag;\n        if (hashTag) {\n          compactXhsInPlace(hashTag, \"removeVoteTags\");\n        }\n      }\n\n      const firstNote = noteList[0];\n      const imagesList = firstNote.images_list;\n      // Collect live-photo save fields during the image-enhancement traversal.\n      const livePhotoCache = [];\n      imageEnhance(imagesList, livePhotoCache);\n      $.setdata(JSON.stringify(livePhotoCache), \"redBookLivePhoto\");\n    }\n  }"

def optimize_imagefeed_note_list_cache(source):
    if IMAGEFEED_NOTE_LIST_CACHE_MARKER in source:
        all_route = ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source
        expected_block = IMAGEFEED_NOTE_LIST_CACHE_NEW
        if ENV_LAZY_INIT_MARKER in source:
            expected_block = expected_block.replace('$.setdata(', 'getEnv().setdata(')
        if (source.count(IMAGEFEED_NOTE_LIST_CACHE_MARKER) != 1
                or (not all_route and source.count(expected_block) != 1)
                or IMAGEFEED_NOTE_LIST_CACHE_OLD in source):
            raise ValueError("Xiaohongshu imagefeed note-list cache marker/structure drift")
        image_call = "imageEnhance(imagesList, livePhotoCache, responseMutation);" if ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source else "imageEnhance(imagesList, livePhotoCache);"
        required = (
            "const imageFeedData = obj?.data;",
            "const imageFeedDataLength = imageFeedData?.length || 0;",
            "const firstFeedItem = imageFeedData[0];",
            "const noteList = firstFeedItem?.note_list;",
            "const noteListLength = noteList?.length || 0;",
            "for (let noteIndex = 0; noteIndex < noteListLength; noteIndex++) {",
            "const mediaSaveConfig = item?.media_save_config;",
            "const shareInfo = item?.share_info;",
            "const functionEntries = shareInfo?.function_entries;",
            "const functionEntriesLength = functionEntries?.length || 0;",
            "const hashTag = item?.hash_tag;",
            image_call,
        )
        if any(token not in source for token in required):
            raise ValueError("Xiaohongshu imagefeed note-list cache structure is incomplete")
        return source
    if source.count(IMAGEFEED_NOTE_LIST_CACHE_OLD) != 1:
        raise ValueError("Xiaohongshu imagefeed note-list cache source anchor drift")
    return source.replace(IMAGEFEED_NOTE_LIST_CACHE_OLD, IMAGEFEED_NOTE_LIST_CACHE_NEW, 1)



LIVE_PHOTO_SAVE_SINGLE_PASS_MARKER = "// loon-change: Xiaohongshu live-photo save cache single-pass index v1"


def optimize_live_photo_save_single_pass(source):
    """Build the file-ID index while compacting live-photo cache records."""
    helper_old = r'''function replaceUrlContent(collectionA, collectionB) {
  const byFileId = new Map();
  for (const item of collectionB) {
    if (item && !byFileId.has(item.file_id)) byFileId.set(item.file_id, item);
  }
  for (const item of collectionA) {
    const found = byFileId.get(item.file_id);
    if (!found) continue;
    item.url = item.url !== ""
      ? item.url.replace(/^https?:\/\/.*\.mp4(\?[^"]*)?/g, found.url.match(/(.*)\.mp4/)[1] + ".mp4")
      : found.url;
  }
}'''
    helper_new = r'''function replaceUrlContent(collectionA, byFileId) {
  for (const item of collectionA) {
    const found = byFileId.get(item.file_id);
    if (!found) continue;
    item.url = item.url !== ""
      ? item.url.replace(/^https?:\/\/.*\.mp4(\?[^"]*)?/g, found.url.match(/(.*)\.mp4/)[1] + ".mp4")
      : found.url;
  }
}'''
    route_old = r'''} else if (isLivePhotoSaveRoute) {
  let livePhoto;
  let newDatas = [];
  let rsp = livePhotoSaveCache;
  if (rsp == null || rsp.length === 0) {
    $done({body: rsp_body});
  }
  livePhoto = JSON.parse(rsp);
  for (const item of livePhoto) {
    if (item?.file_id) {
      newDatas.push({
        file_id: item.file_id,
        video_id: item.video_id,
        url: item.url
      });
    }
  }
  if (obj?.data?.datas?.length > 0) {
    replaceUrlContent(obj.data.datas, newDatas);
  } else {
    // 原始数据有问题 强制返回成功响应
    obj = {"code": 0, "success": true, "msg": "成功", "data": {"datas": newDatas}};
  }
'''
    route_new = r'''} else if (isLivePhotoSaveRoute) {
  // loon-change: Xiaohongshu live-photo save cache single-pass index v1
  let newDatas = [];
  let rsp = livePhotoSaveCache;
  if (rsp == null || rsp.length === 0) {
    $done({body: rsp_body});
  }
  const livePhoto = JSON.parse(rsp);
  const livePhotoLength = livePhoto?.length || 0;
  const byFileId = new Map();
  for (let read = 0; read < livePhotoLength; read++) {
    const item = livePhoto[read];
    const fileId = item?.file_id;
    if (fileId) {
      const videoId = item.video_id;
      const itemUrl = item.url;
      const cacheItem = {file_id: fileId, video_id: videoId, url: itemUrl};
      newDatas.push(cacheItem);
      if (!byFileId.has(fileId)) byFileId.set(fileId, cacheItem);
    }
  }
  if (obj?.data?.datas?.length > 0) {
    replaceUrlContent(obj.data.datas, byFileId);
  } else {
    // 原始数据有问题 强制返回成功响应
    obj = {"code": 0, "success": true, "msg": "成功", "data": {"datas": newDatas}};
  }
'''
    start = '} else if (isLivePhotoSaveRoute) {'
    end = '} else if (isSearchBannerRoute) {'
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("Xiaohongshu live-photo single-pass route boundary drift")
    if LIVE_PHOTO_SAVE_SINGLE_PASS_MARKER in source:
        left = source.index(start)
        right = source.index(end, left + len(start))
        block = source[left:right]
        all_route = ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source
        helper_signature = "function replaceUrlContent(collectionA, byFileId, responseMutation) {" if all_route else "function replaceUrlContent(collectionA, byFileId) {"
        url_call = "replaceUrlContent(obj.data.datas, byFileId, responseMutation);" if all_route else "replaceUrlContent(obj.data.datas, byFileId);"
        required = (
            LIVE_PHOTO_SAVE_SINGLE_PASS_MARKER,
            "const livePhotoLength = livePhoto?.length || 0;",
            "const byFileId = new Map();",
            "const fileId = item?.file_id;",
            "const videoId = item.video_id;",
            "const itemUrl = item.url;",
            "if (!byFileId.has(fileId)) byFileId.set(fileId, cacheItem);",
            url_call,
        )
        if any(token not in block for token in required):
            raise ValueError("Xiaohongshu live-photo save marker/route structure drift")
        if "for (const item of livePhoto)" in block or "replaceUrlContent(obj.data.datas, newDatas);" in block:
            raise ValueError("Xiaohongshu live-photo cache traversal was not consolidated")
        helper_start = helper_signature
        helper_end = "\nfunction deDuplicateLivePhotos("
        if source.count(helper_start) != 1 or source.count(helper_end) != 1:
            raise ValueError("Xiaohongshu live-photo lookup helper boundary drift")
        hleft = source.index(helper_start)
        hright = source.index(helper_end, hleft + len(helper_start))
        helper = source[hleft:hright]
        if "for (const item of collectionB)" in helper or "const byFileId = new Map();" in helper:
            raise ValueError("Xiaohongshu live-photo lookup still rebuilds the index")
        if "const found = byFileId.get(item.file_id);" not in helper:
            raise ValueError("Xiaohongshu live-photo lookup map access drift")
        return source
    if source.count(helper_old) != 1 or source.count(route_old) != 1:
        raise ValueError("Xiaohongshu live-photo single-pass source anchor drift")
    source = source.replace(helper_old, helper_new, 1)
    source = source.replace(route_old, route_new, 1)
    if source.count(LIVE_PHOTO_SAVE_SINGLE_PASS_MARKER) != 1 or helper_new not in source or route_new not in source:
        raise ValueError("Xiaohongshu live-photo single-pass postcondition failed")
    return source


ENV_LAZY_INIT_MARKER = "// loon-change: Xiaohongshu lazy Env initialization v1"


def optimize_lazy_env_initialization(source):
    """Create the Env wrapper only when a route first reads or writes persistent storage."""
    if ENV_LAZY_INIT_MARKER in source:
        required = (
            "let $;",
            "function getEnv() {",
            "if (!$) $ = new Env('小红书');",
            "return $;",
        )
        if source.count(ENV_LAZY_INIT_MARKER) != 1 or any(token not in source for token in required):
            raise ValueError("Xiaohongshu lazy Env marker/initializer structure drift")
        if source.count("new Env('小红书')") != 1 or "const $ = new Env('小红书');" in source:
            raise ValueError("Xiaohongshu Env constructor is not uniquely lazy")
        if "$.getdata(" in source or "$.setdata(" in source:
            raise ValueError("Xiaohongshu direct eager Env access remains")
        if "getEnv().getdata(" not in source or "getEnv().setdata(" not in source:
            raise ValueError("Xiaohongshu lazy Env call sites are missing")
        return source

    anchor = "const $ = new Env('小红书');"
    if source.count(anchor) != 1 or "function getEnv()" in source:
        raise ValueError("Xiaohongshu Env construction anchor changed; refusing lazy initialization")
    replacement = (
        ENV_LAZY_INIT_MARKER + "\n"
        "let $;\n"
        "function getEnv() {\n"
        "  if (!$) $ = new Env('小红书');\n"
        "  return $;\n"
        "}"
    )
    source = source.replace(anchor, replacement, 1)
    source = source.replace("$.getdata(", "getEnv().getdata(")
    source = source.replace("$.setdata(", "getEnv().setdata(")
    if source.count(ENV_LAZY_INIT_MARKER) != 1 or "const $ = new Env('小红书');" in source:
        raise ValueError("Xiaohongshu lazy Env insertion failed")
    if "$.getdata(" in source or "$.setdata(" in source:
        raise ValueError("Xiaohongshu eager Env access remains after migration")
    if source.count("new Env('小红书')") != 1:
        raise ValueError("Xiaohongshu lazy Env constructor count drift")
    return source


ALL_ROUTE_LAZY_SERIALIZATION_MARKER = "// loon-change: Xiaohongshu all-route response lazy serialization v1"

def optimize_all_route_lazy_serialization(source):
    """Skip root response JSON.stringify when every supported R-Store route is a no-op."""
    marker = ALL_ROUTE_LAZY_SERIALIZATION_MARKER
    required = (
        marker,
        "let shouldSerializeResponse = false;",
        "const responseMutation = {modified: false};",
        "function compactXhsInPlace(items, mode, seen, responseMutation)",
        "function imageEnhance(images, livePhotoCache, responseMutation)",
        "function replaceUrlContent(collectionA, byFileId, responseMutation)",
        "function cleanCommentsAndCollectLivePhotos(data, responseMutation)",
        "replaceUrlContent(obj.data.datas, byFileId, responseMutation)",
        "cleanCommentsAndCollectLivePhotos(commentData, responseMutation)",
        "$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});",
    )
    if marker in source:
        if source.count(marker) != 1 or any(token not in source for token in required):
            raise ValueError("Xiaohongshu all-route lazy-serialization marker/structure drift")
        if "let shouldSerializeResponse = true;" in source:
            raise ValueError("Xiaohongshu response serialization default is still eager")
        if 'compactXhsInPlace(obj.data, "removeHomefeedAds");' in source:
            raise ValueError("Xiaohongshu homefeed mutation state is not wired")
        return source

    def replace_exact(value, old, new, expected=1, label="replacement"):
        count = value.count(old)
        if count != expected:
            raise ValueError(f"Xiaohongshu all-route lazy-serialization {label} drift: expected {expected}, got {count}")
        return value.replace(old, new)

    source = replace_exact(source, "let shouldSerializeResponse = true;",
        "let shouldSerializeResponse = false;\n" + marker + "\nconst responseMutation = {modified: false};",
        label="response state")
    source = replace_exact(source, "function compactXhsInPlace(items, mode, seen) {",
        "function compactXhsInPlace(items, mode, seen, responseMutation) {", label="compaction signature")
    source = replace_exact(source, "      if (item.related_ques) delete item.related_ques;",
        "      if (item.related_ques) {\n        delete item.related_ques;\n        if (responseMutation) responseMutation.modified = true;\n      }", label="homefeed related question")
    source = replace_exact(source, "  if (write !== length) items.length = write;",
        "  if (write !== length) {\n    items.length = write;\n    if (responseMutation) responseMutation.modified = true;\n  }", label="compaction mutation state")

    def patch_section(value, start, end, patches, label):
        left = value.find(start)
        right = value.find(end, left + len(start)) if left >= 0 else -1
        if left < 0 or right < 0:
            raise ValueError(f"Xiaohongshu all-route lazy-serialization {label} boundaries drift")
        block = value[left:right]
        for old, new, expected, patch_label in patches:
            block = replace_exact(block, old, new, expected, patch_label)
        return value[:left] + block + value[right:]

    source = patch_section(source, "function imageEnhance(images, livePhotoCache) {",
        "function replaceUrlContent(collectionA, byFileId) {", [
        ("function imageEnhance(images, livePhotoCache) {", "function imageEnhance(images, livePhotoCache, responseMutation) {", 1, "image helper signature"),
        ("              value[key] = changed;\n              originalDone = true;", "              value[key] = changed;\n              originalDone = true;\n              if (responseMutation) responseMutation.modified = true;", 2, "original image URL"),
        ('          value[key] = child.replace(widthPattern, "imageView2/2/w/2160/format")\n            .replace(heightPattern, "imageView2/2/h/2160/format");',
         '          const changed = child.replace(widthPattern, "imageView2/2/w/2160/format")\n            .replace(heightPattern, "imageView2/2/h/2160/format");\n          if (changed !== child) {\n            value[key] = changed;\n            if (responseMutation) responseMutation.modified = true;\n          }', 2, "dimension image URL"),
    ], "image helper")

    source = replace_exact(source, "function replaceUrlContent(collectionA, byFileId) {",
        "function replaceUrlContent(collectionA, byFileId, responseMutation) {", label="URL helper signature")
    url_old = r'''    item.url = item.url !== ""
      ? item.url.replace(/^https?:\/\/.*\.mp4(\?[^"]*)?/g, found.url.match(/(.*)\.mp4/)[1] + ".mp4")
      : found.url;'''
    url_new = r'''    const nextUrl = item.url !== ""
      ? item.url.replace(/^https?:\/\/.*\.mp4(\?[^"]*)?/g, found.url.match(/(.*)\.mp4/)[1] + ".mp4")
      : found.url;
    if (nextUrl !== item.url) {
      item.url = nextUrl;
      if (responseMutation) responseMutation.modified = true;
    }'''
    source = replace_exact(source, url_old, url_new, label="URL response mutation")

    source = replace_exact(source, "function cleanCommentsAndCollectLivePhotos(data) {",
        "function cleanCommentsAndCollectLivePhotos(data, responseMutation) {", label="comment helper signature")
    source = replace_exact(source, '    if (!Array.isArray(current) && "red_id" in current) delete current.red_id;',
        '    if (!Array.isArray(current) && "red_id" in current) {\n      delete current.red_id;\n      if (responseMutation) responseMutation.modified = true;\n    }', label="comment red ID")
    source = replace_exact(source, "      if (current.comment_type === 3) current.comment_type = 2;\n      if (current.media_source_type === 1) current.media_source_type = 0;",
        "      if (current.comment_type === 3) {\n        current.comment_type = 2;\n        if (responseMutation) responseMutation.modified = true;\n      }\n      if (current.media_source_type === 1) {\n        current.media_source_type = 0;\n        if (responseMutation) responseMutation.modified = true;\n      }", label="comment metadata")
    source = replace_exact(source, '          if (picture && typeof picture === "object" && "red_id" in picture) delete picture.red_id;',
        '          if (picture && typeof picture === "object" && "red_id" in picture) {\n            delete picture.red_id;\n            if (responseMutation) responseMutation.modified = true;\n          }', label="picture red ID")

    for old, new, label in (
        ('compactXhsInPlace(hashTag, "removeVoteTags");', 'compactXhsInPlace(hashTag, "removeVoteTags", undefined, responseMutation);', "imagefeed tags"),
        ('compactXhsInPlace(obj.data.items, "keepFriendPosts");', 'compactXhsInPlace(obj.data.items, "keepFriendPosts", undefined, responseMutation);', "followings"),
        ('compactXhsInPlace(obj.data.items, "removeRecommendUsers");', 'compactXhsInPlace(obj.data.items, "removeRecommendUsers", undefined, responseMutation);', "other follow"),
        ('compactXhsInPlace(obj.data, "removeHomefeedAds");', 'compactXhsInPlace(obj.data, "removeHomefeedAds", undefined, responseMutation);', "homefeed"),
        ('compactXhsInPlace(obj.data.items, "keepNotes");', 'compactXhsInPlace(obj.data.items, "keepNotes", undefined, responseMutation);', "search notes"),
        ("imageEnhance(imagesList, livePhotoCache);", "imageEnhance(imagesList, livePhotoCache, responseMutation);", "image helper call"),
        ("replaceUrlContent(obj.data.datas, byFileId);", "replaceUrlContent(obj.data.datas, byFileId, responseMutation);", "URL helper call"),
        ("const livePhotos = cleanCommentsAndCollectLivePhotos(commentData);", "const livePhotos = cleanCommentsAndCollectLivePhotos(commentData, responseMutation);", "comment helper call"),
    ):
        source = replace_exact(source, old, new, label=label)

    source = patch_section(source, "if (isImageFeedRoute) {", "// 实况照片保存请求", [
        ("          mediaSaveConfig.disable_save = false;", "          if (mediaSaveConfig.disable_save !== false) {\n            mediaSaveConfig.disable_save = false;\n            responseMutation.modified = true;\n          }", 1, "image disable save"),
        ("          mediaSaveConfig.disable_watermark = true;", "          if (mediaSaveConfig.disable_watermark !== true) {\n            mediaSaveConfig.disable_watermark = true;\n            responseMutation.modified = true;\n          }", 1, "image watermark"),
        ("          mediaSaveConfig.disable_weibo_cover = true;", "          if (mediaSaveConfig.disable_weibo_cover !== true) {\n            mediaSaveConfig.disable_weibo_cover = true;\n            responseMutation.modified = true;\n          }", 1, "image cover"),
        ("            functionEntries.unshift(addItem);", "            functionEntries.unshift(addItem);\n            responseMutation.modified = true;", 1, "download entry"),
    ], "imagefeed branch")

    source = patch_section(source, "} else if (isSearchBannerRoute) {", "} else if (isFollowingsFeedRoute) {", [
        ("  if (obj?.data) {\n    obj.data = {};\n  }", "  if (obj?.data && (typeof obj.data !== \"object\" || Array.isArray(obj.data) || Object.keys(obj.data).length > 0)) {\n    obj.data = {};\n    responseMutation.modified = true;\n  }", 1, "search banner"),
        ("  if (obj?.data?.items?.length > 0) {\n    obj.data.items = [];\n  }", "  if (obj?.data?.items?.length > 0) {\n    obj.data.items = [];\n    responseMutation.modified = true;\n  }", 1, "search hot list"),
        ("  if (obj?.data) {\n    for (let i of item) {\n      delete obj.data[i];\n    }\n  }", "  if (obj?.data) {\n    for (let i of item) {\n      if (Object.prototype.hasOwnProperty.call(obj.data, i)) {\n        delete obj.data[i];\n        responseMutation.modified = true;\n      }\n    }\n  }", 2, "config widget delete"),
    ], "search and config branches")

    source = replace_exact(source, '    obj = {"code": 0, "success": true, "msg": "成功", "data": {"datas": newDatas}};',
        '    obj = {"code": 0, "success": true, "msg": "成功", "data": {"datas": newDatas}};\n    responseMutation.modified = true;', label="live-photo fallback")
    source = replace_exact(source, "        saveData.download_url = item.url;\n        break;",
        "        if (saveData.download_url !== item.url) {\n          saveData.download_url = item.url;\n          responseMutation.modified = true;\n        }\n        break;", label="video-save URL")
    source = replace_exact(source, "  if (saveData?.disable) {\n    delete saveData.disable;\n    delete saveData.msg;\n    saveData.status = 2;\n  }",
        "  if (saveData?.disable) {\n    if (Object.prototype.hasOwnProperty.call(saveData, \"disable\")) {\n      delete saveData.disable;\n      responseMutation.modified = true;\n    }\n    if (Object.prototype.hasOwnProperty.call(saveData, \"msg\")) {\n      delete saveData.msg;\n      responseMutation.modified = true;\n    }\n    if (saveData.status !== 2) {\n      saveData.status = 2;\n      responseMutation.modified = true;\n    }\n  }", label="video-save disable")
    source = replace_exact(source, "  if (obj?.data?.hint_words?.length > 0) {\n    obj.data.hint_words = [];\n  }",
        "  if (obj?.data?.hint_words?.length > 0) {\n    obj.data.hint_words = [];\n    responseMutation.modified = true;\n  }", label="search hint")
    source = replace_exact(source, "  if (obj?.data?.queries?.length > 0) {\n    obj.data.queries = [];\n  }\n  if (obj?.data?.hint_word) {\n    obj.data.hint_word = {};\n  }",
        "  if (obj?.data?.queries?.length > 0) {\n    obj.data.queries = [];\n    responseMutation.modified = true;\n  }\n  if (obj?.data?.hint_word && (typeof obj.data.hint_word !== \"object\" || Array.isArray(obj.data.hint_word) || Object.keys(obj.data.hint_word).length > 0)) {\n    obj.data.hint_word = {};\n    responseMutation.modified = true;\n  }", label="search trending")
    source = replace_exact(source, '    obj.data = {};\n  }\n// 信息流广告',
        '    obj.data = {};\n    responseMutation.modified = true;\n  }\n// 信息流广告', label="follow recommendation")
    source = replace_exact(source, "          obj.data.video.video_url = item.videoUrl;\n          break;",
        "          if (obj.data.video.video_url !== item.videoUrl) {\n            obj.data.video.video_url = item.videoUrl;\n            responseMutation.modified = true;\n          }\n          break;", label="comment video URL")
    source = replace_exact(source, "$done(shouldSerializeResponse ? {body: JSON.stringify(obj)} : {});",
        "$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});", label="final response")

    if marker not in source or any(token not in source for token in required):
        raise ValueError("Xiaohongshu all-route lazy-serialization postcondition failed")
    return source


def optimize_source(source, commit="unknown"):
    COMMENT_BRANCH = r"""} else if (url.includes("/note/comment")) {
  const commentData = obj.data;
  const livePhotos = cleanCommentsAndCollectLivePhotos(commentData);
  const note_id = commentData?.comments?.[0]?.note_id || "";
  if (livePhotos.length > 0) {
    let commitsRsp;
    const commitsCache = $.getdata("xiaohongshu.comments.rsp");
    if (!commitsCache) {
      commitsRsp = {noteId: note_id, livePhotos: livePhotos};
    } else {
      commitsRsp = JSON.parse(commitsCache);
      if (commitsRsp.noteId === note_id) {
        commitsRsp.livePhotos = appendUniqueLivePhotos(commitsRsp.livePhotos, livePhotos);
      } else {
        commitsRsp = {noteId: note_id, livePhotos: livePhotos};
      }
    }
    $.setdata(JSON.stringify(commitsRsp), "xiaohongshu.comments.rsp");
  }
"""
    if MARKER in source:
        source = optimize_video_save_lookup(source)
        source = optimize_live_photo_save_single_pass(source)
        source = optimize_video_save_lazy_cache_load(source)
        source = optimize_v4_function_entry_scan(source)
        source = optimize_videofeed_hotpath_references(source)
        all_route = ALL_ROUTE_LAZY_SERIALIZATION_MARKER in source
        image_helper_signature = "function imageEnhance(images, livePhotoCache, responseMutation)" if all_route else "function imageEnhance(images, livePhotoCache)"
        comment_helper_signature = "function cleanCommentsAndCollectLivePhotos(data, responseMutation)" if all_route else "function cleanCommentsAndCollectLivePhotos(data)"
        required = (image_helper_signature, "appendUniqueLivePhotos",
                    "const byFileId = new Map()", comment_helper_signature,
                    "const videoInfoCache = new Map()", "let commentPictures = null;", "commentPictures = current.pictures;", COMMENT_ARRAY_LENGTH_MARKER, "const commentPictureCount = commentPictures?.length || 0;", "if (isCommentFrame && key === \"pictures\") continue;", "const currentLength = current.length;", "const commentCount = child.length;", "const subCommentCount = child.length")
        if any(token not in source for token in required):
            raise ValueError("marked R-Store Xiaohongshu source is incomplete")
        if "function removeRedId(obj) {" in source:
            source = between(source, "function removeRedId(obj) {", "function Env(", COMMENT_HELPER, "comment helper")
        elif "function cleanCommentsAndCollectLivePhotos(data) {" in source:
            source = between(source, "function cleanCommentsAndCollectLivePhotos(data) {",
                             "function Env(", COMMENT_HELPER, "comment helper refresh")
        elif not all_route or "function cleanCommentsAndCollectLivePhotos(data, responseMutation) {" not in source:
            raise ValueError("R-Store comment traversal helper anchor missing; refusing upgrade")
        if '} else if (url.includes("/note/comment")) {' in source:
            source = between(source, '} else if (url.includes("/note/comment")) {',
                             '} else if (url.includes("/interaction/comment/video/download")) {',
                             COMMENT_BRANCH, "comment branch")
        elif '} else if (isNoteCommentRoute) {' not in source:
            raise ValueError("R-Store comment dispatch route anchor missing; refusing upgrade")
        if IMAGEFEED_NOTE_LIST_CACHE_MARKER not in source:
            source = apply_live_photo_cache_optimization(source)
        source = optimize_imagefeed_note_list_cache(source)
        source = optimize_imagefeed_single_traversal(source)
        source = optimize_callback_free_compaction(source)
        if (COMMENT_TREE_MARKER not in source or "Xiaohongshu flat comment stack frames v2;" not in source or "const commentFrameTag = {};" not in source or "new WeakSet()" in source or "visited.has(current)" in source or "const visited = new WeakSet()" in source):
            raise ValueError("comment traversal still allocates/checks a visited WeakSet")
        source = source.replace("if (!$response.body) $done({});" + chr(10), "")
        guard = "if (!$response.body) { $done({}); } else {"
        if guard not in source:
            source = once(source, "const url = $request.url;", "const url = $request.url;\n" + guard,
                          "terminal empty-body guard")
            source = once(source, "\n\n// 小红书画质增强：加载2K分辨率的图片",
                          "\n}\n\n// 小红书画质增强：加载2K分辨率的图片",
                          "terminal empty-body guard close")
        source = apply_cache_miss_fast_exit(source)
        source = apply_cache_miss_fast_exit(source)
        source = apply_preparse_route_guard(source)
        source = optimize_cached_route_dispatch(source)
        source = optimize_videofeed_lazy_serialization(source)
        source = optimize_all_route_lazy_serialization(source)
        source = optimize_duplicate_live_photo_cache_persistence(source)
        source = optimize_lazy_env_initialization(source)
        return source
    source = once(source, "const url = $request.url;",
                  "const url = $request.url;\n" + HELPERS.strip(), "array helpers")
    source = optimize_video_save_lookup(source)
    source = optimize_video_save_lazy_cache_load(source)
    source = optimize_v4_function_entry_scan(source)
    source = optimize_videofeed_hotpath_references(source)

    image_block = '''      const images_list = obj.data[0].note_list[0].images_list;
      // 画质增强
      obj.data[0].note_list[0].images_list = imageEnhance(JSON.stringify(images_list));
      // 保存无水印信息
      $.setdata(JSON.stringify(images_list), "redBookLivePhoto");'''
    image_replacement = '''      const images_list = obj.data[0].note_list[0].images_list;
      // Collect live-photo save fields during the image-enhancement traversal.
      const livePhotoCache = [];
      imageEnhance(images_list, livePhotoCache);
      $.setdata(JSON.stringify(livePhotoCache), "redBookLivePhoto");'''
    source = once(source, image_block, image_replacement, "image-feed JSON round trip")
    source = apply_live_photo_cache_optimization(source)

    source = once(
        source,
        'obj.data.items = obj.data.items.filter((i) => i?.recommend_reason === "friend_post");',
        'compactInPlace(obj.data.items, item => item?.recommend_reason === "friend_post");',
        "follow feed filter")
    source = once(
        source,
        'obj.data.items = obj.data.items.filter((i) => !["recommend_user"]?.includes(i.recommend_reason));',
        'compactInPlace(obj.data.items, item => item?.recommend_reason !== "recommend_user");',
        "follow list filter")
    source = once(
        source,
        'obj.data.items = obj.data.items.filter((i) => i.model_type === "note");',
        'compactInPlace(obj.data.items, item => item?.model_type === "note");',
        "search result filter")
    source = once(
        source,
        'item.hash_tag = item.hash_tag.filter(tag => tag.type !== "interact_vote");',
        'compactInPlace(item.hash_tag, tag => tag?.type !== "interact_vote");',
        "hashtag filter")

    home_old = '''    let newItems = [];
    for (let item of obj.data) {
      // 信息流-直播
      if (item?.model_type === "live_v2") {
        continue;
        // 信息流-赞助
      } else if (item?.hasOwnProperty("ads_info")) {
        continue;
        // 信息流-带货
      } else if (item?.hasOwnProperty("card_icon")) {
        continue;
        // 信息流-商品
      } else if (item?.note_attributes?.includes("goods")) {
        continue;
      } else {
        if (item?.related_ques) {
          delete item.related_ques;
        }
        newItems.push(item);
      }
    }
    obj.data = newItems;'''
    home_new = '''    compactInPlace(obj.data, item => {
      if (!item) return true;
      if (item.model_type === "live_v2" ||
          Object.prototype.hasOwnProperty.call(item, "ads_info") ||
          Object.prototype.hasOwnProperty.call(item, "card_icon") ||
          item.note_attributes?.includes("goods")) return false;
      if (item.related_ques) delete item.related_ques;
      return true;
    });'''
    source = once(source, home_old, home_new, "homefeed allocation")

    # H.265 single-pass selection is applied by optimize_videofeed_hotpath_references.

    source = between(source, "function imageEnhance(jsonStr) {",
                     "\nfunction replaceUrlContent(", IMAGE, "imageEnhance")
    source = between(source, "function replaceUrlContent(collectionA, collectionB) {",
                     "\nfunction deDuplicateLivePhotos(", REPLACE_URL, "live-photo lookup")
    source = between(source, "function deDuplicateLivePhotos(livePhotos) {",
                     "\nfunction removeRedId(", DEDUP, "live-photo deduplication")
    source = between(source, "function removeRedId(obj) {",
                     "function Env(", COMMENT_HELPER, "comment helper")
    source = between(source, '} else if (url.includes("/note/comment")) {',
                     '} else if (url.includes("/interaction/comment/video/download")) {',
                     COMMENT_BRANCH, "comment branch")
    source = source.replace("if (!$response.body) $done({});" + chr(10), "")
    guard = "if (!$response.body) { $done({}); } else {"
    if guard not in source:
        source = once(source, "const url = $request.url;", "const url = $request.url;\n" + guard,
                      "terminal empty-body guard")
        source = once(source, "\n\n// 小红书画质增强：加载2K分辨率的图片",
                      "\n}\n\n// 小红书画质增强：加载2K分辨率的图片",
                      "terminal empty-body guard close")

    source = optimize_callback_free_compaction(source)
    source = apply_cache_miss_fast_exit(source)
    source = apply_preparse_route_guard(source)
    source = optimize_cached_route_dispatch(source)
    source = optimize_videofeed_lazy_serialization(source)
    source = optimize_live_photo_save_single_pass(source)
    source = optimize_imagefeed_note_list_cache(source)
    source = optimize_all_route_lazy_serialization(source)
    source = optimize_duplicate_live_photo_cache_persistence(source)
    result = MARKER + commit + "\n" + source
    invariants = (
        PRE_PARSE_ROUTE_GUARD_MARKER, "const shouldProcess = isImageFeedRoute ||", "const cacheMiss = !shouldProcess ||",
        "imageEnhance(imagesList, livePhotoCache, responseMutation)", COMPACTION_MARKER,
        "appendUniqueLivePhotos(commitsRsp.livePhotos, livePhotos)",
        "const byFileId = new Map()", "const stack = [data]", "Xiaohongshu flat comment stack frames v2;", "const commentFrameTag = {}", "stack.push(comment, commentFrameTag, true)", "stack.push(subComment, commentFrameTag, false)",
        COMMENT_TREE_MARKER, "let selectedStreamUrl = \"\";",
        "// loon-change: Xiaohongshu comment video-info cache single lookup v1",
        "let picObj = videoInfoCache.get(rawVideoInfo);",
      COMMENT_ARRAY_LENGTH_MARKER,
      "const commentPictureCount = commentPictures?.length || 0;",
      "const currentLength = current.length;",
      "const commentCount = child.length;",
      "const subCommentCount = child.length",
    )
    for token in invariants:
        if token not in result:
            raise ValueError("missing optimization invariant: " + token)
    if "imageEnhance(JSON.stringify(images_list))" in result:
        raise ValueError("image-feed JSON round trip remains")
    if ".filter(v => !!v.master_url && !!v.height).sort(" in result:
        raise ValueError("video filter/sort allocation remains")
    if "new WeakSet()" in result or "const visited = new WeakSet()" in result or "visited.has(current)" in result:
        raise ValueError("comment traversal visited WeakSet overhead remains")
    if "stack.push([commentFrameTag" in result or "Array.isArray(entry) && entry[0] === commentFrameTag" in result:
        raise ValueError("comment traversal tuple-frame allocation remains")
    result = optimize_lazy_env_initialization(result)
    return result

def rewrite_plugin(plugin):
    if LOCAL in plugin:
        if REMOTE in plugin:
            raise ValueError("mixed local and upstream Xiaohongshu script URLs")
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
        raise ValueError("R-Store Xiaohongshu trigger inventory changed: expected 10, got %d" % count)
    result = "\n".join(output)
    if REMOTE in result:
        raise ValueError("R-Store Xiaohongshu URL remains after local routing")
    return result + ("\n" if plugin.endswith("\n") else "")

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
        print("Optimized R-Store Xiaohongshu source", len(result))
    if args.plugin:
        path = Path(args.plugin)
        path.write_text(rewrite_plugin(path.read_text(encoding="utf-8-sig")), encoding="utf-8")
        print("Routed 10 R-Store Xiaohongshu response triggers to the local optimized script")
    if not (args.source or args.output or args.plugin):
        parser.error("provide --source/--output and/or --plugin")

if __name__ == "__main__":
    main()
