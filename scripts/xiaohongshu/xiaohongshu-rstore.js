// loon-change: R-Store Xiaohongshu hot-path optimization v1; upstream zirawell/R-Store@c3364aa3ca23a104d135edd2d03ea20ff2c2ca59
/********************************
XiaoHongShu Remove Ads - Version 2.0
Checkout Source: 
- https://raw.githubusercontent.com/RuCu6/QuanX/main/Rewrites/Cube/xiaohongshu.snippet
- https://raw.githubusercontent.com/fmz200/wool_scripts/refs/heads/main/Scripts/xiaohongshu/xiaohongshu.js


Please note that you may need to reinstall app for script to work.

QuantumultX rewrite link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/QuanX/Adblock/App/X/小红书/rewrite/xiaohongshu.conf

Surge module link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/App/X/小红书/xiaohongshu.sgmodule
********************************/

// loon-change: Xiaohongshu lazy Env initialization v1
let $;
function getEnv() {
  if (!$) $ = new Env('小红书');
  return $;
}
const url = $request.url;
if (!$response.body) { $done({}); } else {
// loon-change: Xiaohongshu callback-free mode-dispatched compaction v1
function compactXhsInPlace(items, mode, seen, responseMutation) {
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
      if (item.related_ques) {
        delete item.related_ques;
        if (responseMutation) responseMutation.modified = true;
      }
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

  if (write !== length) {
    items.length = write;
    if (responseMutation) responseMutation.modified = true;
  }
  return items;
}
function appendUniqueLivePhotos(existing, incoming) {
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
}
let rsp_body = $response.body;
// loon-change: R-Store Xiaohongshu pre-parse supported-route guard v1
const isImageFeedRoute = url.includes("/note/imagefeed") || url.includes("/note/feed");
const isLivePhotoSaveRoute = url.includes("/note/live_photo/save");
const isCommentVideoDownloadRoute = url.includes("/interaction/comment/video/download");
// loon-change: R-Store Xiaohongshu cached route dispatch v1
const isSearchBannerRoute = url.includes("/search/banner_list");
const isSearchHotListRoute = url.includes("/search/hot_list");
const isSystemConfigRoute = url.includes("/system_service/config");
const isNoteWidgetsRoute = url.includes("/note/widgets");
const isFollowingsFeedRoute = url.includes("/user/followings/followfeed");
const isVideoFeedRoute = url.includes("/note/videofeed");
const isVideoSaveRoute = url.includes("/note/video/save");
const isOtherFollowFeedRoute = url.includes("/followfeed") && !url.includes("/user/followings");
const isSearchHintRoute = url.includes("/search/hint");
const isSearchTrendingRoute = url.includes("/search/trending");
const isFollowRecommendRoute = url.includes("/recommend/user/follow_recommend");
const isHomeFeedRoute = url.includes("/homefeed");
const isSearchNotesRoute = url.includes("/search/notes");
const isNoteCommentRoute = url.includes("/note/comment");
// loon-change: R-Store Xiaohongshu cached video-feed version routes v1
const isVideoFeedV3Route = isVideoFeedRoute && url.includes("/v3/");
const isVideoFeedV4Route = isVideoFeedRoute && url.includes("/v4/");
const shouldProcess = isImageFeedRoute ||
  isLivePhotoSaveRoute ||
  isCommentVideoDownloadRoute ||
  isSearchBannerRoute ||
  isSearchHotListRoute ||
  isSystemConfigRoute ||
  isNoteWidgetsRoute ||
  isFollowingsFeedRoute ||
  isVideoFeedRoute ||
  isVideoSaveRoute ||
  isOtherFollowFeedRoute ||
  isSearchHintRoute ||
  isSearchTrendingRoute ||
  isFollowRecommendRoute ||
  isHomeFeedRoute ||
  isSearchNotesRoute ||
  isNoteCommentRoute;
// loon-change: Xiaohongshu cache-miss response fast exit v1
const livePhotoSaveCache = isLivePhotoSaveRoute ? getEnv().getdata("redBookLivePhoto") : null;
const commentVideoCache = isCommentVideoDownloadRoute ? getEnv().getdata("xiaohongshu.comments.rsp") : null;
const cacheMiss = !shouldProcess ||
  (isLivePhotoSaveRoute && (livePhotoSaveCache == null || livePhotoSaveCache.length === 0)) ||
  (isCommentVideoDownloadRoute && !commentVideoCache);
if (cacheMiss) {
  $done({body: rsp_body});
} else {
let obj = JSON.parse(rsp_body);
// loon-change: Xiaohongshu V3/V4 lazy response serialization v1
let shouldSerializeResponse = false;
// loon-change: Xiaohongshu all-route response lazy serialization v1
const responseMutation = {modified: false};
// 信息流 图片
if (isImageFeedRoute) {
  // loon-change: Xiaohongshu imagefeed note-list single-read indexed traversal v1
  const imageFeedData = obj?.data;
  const imageFeedDataLength = imageFeedData?.length || 0;
  if (imageFeedDataLength > 0) {
    const firstFeedItem = imageFeedData[0];
    const noteList = firstFeedItem?.note_list;
    const noteListLength = noteList?.length || 0;
    if (noteListLength > 0) {
      for (let noteIndex = 0; noteIndex < noteListLength; noteIndex++) {
        const item = noteList[noteIndex];
        const mediaSaveConfig = item?.media_save_config;
        if (mediaSaveConfig) {
          // 水印开关
          if (mediaSaveConfig.disable_save !== false) {
            mediaSaveConfig.disable_save = false;
            responseMutation.modified = true;
          }
          if (mediaSaveConfig.disable_watermark !== true) {
            mediaSaveConfig.disable_watermark = true;
            responseMutation.modified = true;
          }
          if (mediaSaveConfig.disable_weibo_cover !== true) {
            mediaSaveConfig.disable_weibo_cover = true;
            responseMutation.modified = true;
          }
        }
        const shareInfo = item?.share_info;
        const functionEntries = shareInfo?.function_entries;
        const functionEntriesLength = functionEntries?.length || 0;
        if (functionEntriesLength > 0) {
          // 下载限制
          const addItem = {type: "video_download"};
          const func = functionEntries[0];
          if (func?.type !== "video_download") {
            // 向数组开头添加对象
            functionEntries.unshift(addItem);
            responseMutation.modified = true;
          }
        }
        // 处理帖子引用的标签
        const hashTag = item?.hash_tag;
        if (hashTag) {
          compactXhsInPlace(hashTag, "removeVoteTags", undefined, responseMutation);
        }
      }

      const firstNote = noteList[0];
      const imagesList = firstNote.images_list;
      // Collect live-photo save fields during the image-enhancement traversal.
      const livePhotoCache = [];
      imageEnhance(imagesList, livePhotoCache, responseMutation);
      getEnv().setdata(JSON.stringify(livePhotoCache), "redBookLivePhoto");
    }
  }
// 实况照片保存请求
} else if (isLivePhotoSaveRoute) {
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
    replaceUrlContent(obj.data.datas, byFileId, responseMutation);
  } else {
    // 原始数据有问题 强制返回成功响应
    obj = {"code": 0, "success": true, "msg": "成功", "data": {"datas": newDatas}};
    responseMutation.modified = true;
  }
} else if (isSearchBannerRoute) {
  if (obj?.data && (typeof obj.data !== "object" || Array.isArray(obj.data) || Object.keys(obj.data).length > 0)) {
    obj.data = {};
    responseMutation.modified = true;
  }
// 热搜列表
} else if (isSearchHotListRoute) {
  if (obj?.data?.items?.length > 0) {
    obj.data.items = [];
    responseMutation.modified = true;
  }
// 整体配置
} else if (isSystemConfigRoute) {
  const item = ["app_theme", "loading_img", "splash", "store"];
  if (obj?.data) {
    for (let i of item) {
      if (Object.prototype.hasOwnProperty.call(obj.data, i)) {
        delete obj.data[i];
        responseMutation.modified = true;
      }
    }
  }
// 详情页小部件
} else if (isNoteWidgetsRoute) {
  const item = ["cooperate_binds", "generic", "note_next_step", "widget_list"];
  if (obj?.data) {
    for (let i of item) {
      if (Object.prototype.hasOwnProperty.call(obj.data, i)) {
        delete obj.data[i];
        responseMutation.modified = true;
      }
    }
  }
// 关注页信息流 可能感兴趣的人
} else if (isFollowingsFeedRoute) {
  if (obj?.data?.items?.length > 0) {
    // 白名单
    compactXhsInPlace(obj.data.items, "keepFriendPosts", undefined, responseMutation);
  }
// 信息流 视频
} else if (isVideoFeedRoute) {
  let videoFeedResponseModified = false;
  // loon-change: Xiaohongshu V3/V4 video-feed hot-path reference cache v1
  if (isVideoFeedV3Route) {
    // loon-change: Xiaohongshu V3 video-feed cached item references v1
    const videoFeedItemsV3 = obj?.data;
    const videoFeedItemsV3Length = videoFeedItemsV3?.length || 0;
    if (videoFeedItemsV3Length > 0) {
      for (let itemIndex = 0; itemIndex < videoFeedItemsV3Length; itemIndex++) {
        const item = videoFeedItemsV3[itemIndex];
        const mediaSaveConfig = item?.media_save_config;
        if (mediaSaveConfig) {
          // 水印开关
          if (mediaSaveConfig.disable_save !== false) {
            mediaSaveConfig.disable_save = false;
            videoFeedResponseModified = true;
          }
          if (mediaSaveConfig.disable_watermark !== true) {
            mediaSaveConfig.disable_watermark = true;
            videoFeedResponseModified = true;
          }
          if (mediaSaveConfig.disable_weibo_cover !== true) {
            mediaSaveConfig.disable_weibo_cover = true;
            videoFeedResponseModified = true;
          }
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
            videoFeedResponseModified = true;
          }
        }
      }
    }
  } else if (isVideoFeedV4Route) {
    let videoData = [];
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
              videoFeedResponseModified = true;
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
        getEnv().setdata(JSON.stringify(videoData), "redBookVideoFeed");
    }
  }
  shouldSerializeResponse = videoFeedResponseModified;
// 视频保存请求
} else if (isVideoSaveRoute) {
  // loon-change: Xiaohongshu video-save cached response and note ID v1
  const saveData = obj.data;
  const noteId = saveData?.note_id;
  if (noteId !== "") {
    // loon-change: Xiaohongshu video-save lazy cache load v1
    const videoFeed = JSON.parse(getEnv().getdata("redBookVideoFeed"));
    const videoFeedLength = videoFeed?.length || 0;
    if (videoFeedLength > 0) {
    for (let read = 0; read < videoFeedLength; read++) {
      const item = videoFeed[read];
      if (item.id === noteId) {
        if (saveData.download_url !== item.url) {
          saveData.download_url = item.url;
          responseMutation.modified = true;
        }
        break;
      }
    }
    }
  }
  // 解除下载限制
  if (saveData?.disable) {
    if (Object.prototype.hasOwnProperty.call(saveData, "disable")) {
      delete saveData.disable;
      responseMutation.modified = true;
    }
    if (Object.prototype.hasOwnProperty.call(saveData, "msg")) {
      delete saveData.msg;
      responseMutation.modified = true;
    }
    if (saveData.status !== 2) {
      saveData.status = 2;
      responseMutation.modified = true;
    }
  }
// 关注列表
} else if (isOtherFollowFeedRoute) {
  if (obj?.data?.items?.length > 0) {
    // recommend_user可能感兴趣的人
    compactXhsInPlace(obj.data.items, "removeRecommendUsers", undefined, responseMutation);
  }
// 搜索栏填充词
} else if (isSearchHintRoute) {
  if (obj?.data?.hint_words?.length > 0) {
    obj.data.hint_words = [];
    responseMutation.modified = true;
  }
// 搜索栏
} else if (isSearchTrendingRoute) {
  if (obj?.data?.queries?.length > 0) {
    obj.data.queries = [];
    responseMutation.modified = true;
  }
  if (obj?.data?.hint_word && (typeof obj.data.hint_word !== "object" || Array.isArray(obj.data.hint_word) || Object.keys(obj.data.hint_word).length > 0)) {
    obj.data.hint_word = {};
    responseMutation.modified = true;
  }
// 用户详情页 你可能感兴趣的人
} else if (isFollowRecommendRoute) {
  if (obj?.data?.title === "你可能感兴趣的人" && obj?.data?.rec_users?.length > 0) {
    obj.data = {};
    responseMutation.modified = true;
  }
// 信息流广告
} else if (isHomeFeedRoute) {
  if (obj?.data?.length > 0) {
    compactXhsInPlace(obj.data, "removeHomefeedAds", undefined, responseMutation);
  }
// 搜索结果
} else if (isSearchNotesRoute) {
  if (obj?.data?.items?.length > 0) {
    compactXhsInPlace(obj.data.items, "keepNotes", undefined, responseMutation);
  }
// 加载评论区
} else if (isNoteCommentRoute) {
  const commentData = obj.data;
  const livePhotos = cleanCommentsAndCollectLivePhotos(commentData, responseMutation);
  const note_id = commentData?.comments?.[0]?.note_id || "";
  if (livePhotos.length > 0) {
    let commitsRsp;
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
    }
  }


} else if (isCommentVideoDownloadRoute) {
  const commitsCache = commentVideoCache;
  if (commitsCache) {
    let commitsRsp = JSON.parse(commitsCache);
    if (commitsRsp.livePhotos.length > 0 && obj.data?.video) {
      for (const item of commitsRsp.livePhotos) {
        if (item.videId === obj.data.video.video_id) {
          if (obj.data.video.video_url !== item.videoUrl) {
            obj.data.video.video_url = item.videoUrl;
            responseMutation.modified = true;
          }
          break;
        }
      }
    }
  }
}

$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});

}
}

// 小红书画质增强：加载2K分辨率的图片
// loon-change: Xiaohongshu imagefeed single traversal live-photo extraction v1
// loon-change: Xiaohongshu image traversal array-frame length cache v1
function imageEnhance(images, livePhotoCache, responseMutation) {
  // loon-change: Xiaohongshu image traversal array classification cache v1
  if (!images || typeof images !== "object") return images;
  const livePhotoTarget = Array.isArray(livePhotoCache) ? livePhotoCache : null;
  const quality = getEnv().getdata("xiaohongshu.imageQuality");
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
              if (responseMutation) responseMutation.modified = true;
            }
          }
        } else {
          const changed = child.replace(widthPattern, "imageView2/2/w/2160/format")
            .replace(heightPattern, "imageView2/2/h/2160/format");
          if (changed !== child) {
            value[key] = changed;
            if (responseMutation) responseMutation.modified = true;
          }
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
              if (responseMutation) responseMutation.modified = true;
            }
          }
        } else {
          const changed = child.replace(widthPattern, "imageView2/2/w/2160/format")
            .replace(heightPattern, "imageView2/2/h/2160/format");
          if (changed !== child) {
            value[key] = changed;
            if (responseMutation) responseMutation.modified = true;
          }
        }
      } else if (child && typeof child === "object") {
        const childIsArray = Array.isArray(child);
        stack.push({value: child, index: 0, keys: null, length: childIsArray ? child.length : 0, root: false, isArray: childIsArray});
      }
    }
  }
  return images;
}


function replaceUrlContent(collectionA, byFileId, responseMutation) {
  for (const item of collectionA) {
    const found = byFileId.get(item.file_id);
    if (!found) continue;
    const nextUrl = item.url !== ""
      ? item.url.replace(/^https?:\/\/.*\.mp4(\?[^"]*)?/g, found.url.match(/(.*)\.mp4/)[1] + ".mp4")
      : found.url;
    if (nextUrl !== item.url) {
      item.url = nextUrl;
      if (responseMutation) responseMutation.modified = true;
    }
  }
}


function deDuplicateLivePhotos(livePhotos) {
  const seen = new Set();
  return compactXhsInPlace(livePhotos, "dedupeLivePhotos", seen);
}


function cleanCommentsAndCollectLivePhotos(data, responseMutation) {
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
    if (!Array.isArray(current) && "red_id" in current) {
      delete current.red_id;
      if (responseMutation) responseMutation.modified = true;
    }
    if (isCommentFrame) {
      if (current.comment_type === 3) {
        current.comment_type = 2;
        if (responseMutation) responseMutation.modified = true;
      }
      if (current.media_source_type === 1) {
        current.media_source_type = 0;
        if (responseMutation) responseMutation.modified = true;
      }
      // loon-change: Xiaohongshu comment pictures reference cache v1
      commentPictures = current.pictures;
      // loon-change: Xiaohongshu comment traversal cached array lengths v1
      const commentPictureCount = commentPictures?.length || 0;
      if (commentPictureCount > 0) {
        for (let pictureIndex = 0; pictureIndex < commentPictureCount; pictureIndex++) {
          const picture = commentPictures[pictureIndex];
          if (picture && typeof picture === "object" && "red_id" in picture) {
            delete picture.red_id;
            if (responseMutation) responseMutation.modified = true;
          }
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
}

function Env(t,e){class s{constructor(t){this.env=t}send(t,e="GET"){t="string"==typeof t?{url:t}:t;let s=this.get;"POST"===e&&(s=this.post);const i=new Promise(((e,i)=>{s.call(this,t,((t,s,o)=>{t?i(t):e(s)}))}));return t.timeout?((t,e=1e3)=>Promise.race([t,new Promise(((t,s)=>{setTimeout((()=>{s(new Error("请求超时"))}),e)}))]))(i,t.timeout):i}get(t){return this.send.call(this.env,t)}post(t){return this.send.call(this.env,t,"POST")}}return new class{constructor(t,e){this.logLevels={debug:0,info:1,warn:2,error:3},this.logLevelPrefixs={debug:"[DEBUG] ",info:"[INFO] ",warn:"[WARN] ",error:"[ERROR] "},this.logLevel="info",this.name=t,this.http=new s(this),this.data=null,this.dataFile="box.dat",this.logs=[],this.isMute=!1,this.isNeedRewrite=!1,this.logSeparator="\n",this.encoding="utf-8",this.startTime=(new Date).getTime(),Object.assign(this,e)}getEnv(){return"undefined"!=typeof $environment&&$environment["surge-version"]?"Surge":"undefined"!=typeof $environment&&$environment["stash-version"]?"Stash":"undefined"!=typeof module&&module.exports?"Node.js":"undefined"!=typeof $task?"Quantumult X":"undefined"!=typeof $loon?"Loon":"undefined"!=typeof $rocket?"Shadowrocket":void 0}isNode(){return"Node.js"===this.getEnv()}isQuanX(){return"Quantumult X"===this.getEnv()}isSurge(){return"Surge"===this.getEnv()}isLoon(){return"Loon"===this.getEnv()}isShadowrocket(){return"Shadowrocket"===this.getEnv()}isStash(){return"Stash"===this.getEnv()}toObj(t,e=null){try{return JSON.parse(t)}catch{return e}}toStr(t,e=null,...s){try{return JSON.stringify(t,...s)}catch{return e}}getjson(t,e){let s=e;if(this.getdata(t))try{s=JSON.parse(this.getdata(t))}catch{}return s}setjson(t,e){try{return this.setdata(JSON.stringify(t),e)}catch{return!1}}getScript(t){return new Promise((e=>{this.get({url:t},((t,s,i)=>e(i)))}))}runScript(t,e){return new Promise((s=>{let i=this.getdata("@chavy_boxjs_userCfgs.httpapi");i=i?i.replace(/\n/g,"").trim():i;let o=this.getdata("@chavy_boxjs_userCfgs.httpapi_timeout");o=o?1*o:20,o=e&&e.timeout?e.timeout:o;const[r,a]=i.split("@"),n={url:`http://${a}/v1/scripting/evaluate`,body:{script_text:t,mock_type:"cron",timeout:o},headers:{"X-Key":r,Accept:"*/*"},policy:"DIRECT",timeout:o};this.post(n,((t,e,i)=>s(i)))})).catch((t=>this.logErr(t)))}loaddata(){if(!this.isNode())return{};{this.fs=this.fs?this.fs:require("fs"),this.path=this.path?this.path:require("path");const t=this.path.resolve(this.dataFile),e=this.path.resolve(process.cwd(),this.dataFile),s=this.fs.existsSync(t),i=!s&&this.fs.existsSync(e);if(!s&&!i)return{};{const i=s?t:e;try{return JSON.parse(this.fs.readFileSync(i))}catch(t){return{}}}}}writedata(){if(this.isNode()){this.fs=this.fs?this.fs:require("fs"),this.path=this.path?this.path:require("path");const t=this.path.resolve(this.dataFile),e=this.path.resolve(process.cwd(),this.dataFile),s=this.fs.existsSync(t),i=!s&&this.fs.existsSync(e),o=JSON.stringify(this.data);s?this.fs.writeFileSync(t,o):i?this.fs.writeFileSync(e,o):this.fs.writeFileSync(t,o)}}lodash_get(t,e,s){const i=e.replace(/\[(\d+)\]/g,".$1").split(".");let o=t;for(const t of i)if(o=Object(o)[t],void 0===o)return s;return o}lodash_set(t,e,s){return Object(t)!==t||(Array.isArray(e)||(e=e.toString().match(/[^.[\]]+/g)||[]),e.slice(0,-1).reduce(((t,s,i)=>Object(t[s])===t[s]?t[s]:t[s]=Math.abs(e[i+1])>>0==+e[i+1]?[]:{}),t)[e[e.length-1]]=s),t}getdata(t){let e=this.getval(t);if(/^@/.test(t)){const[,s,i]=/^@(.*?)\.(.*?)$/.exec(t),o=s?this.getval(s):"";if(o)try{const t=JSON.parse(o);e=t?this.lodash_get(t,i,""):e}catch(t){e=""}}return e}setdata(t,e){let s=!1;if(/^@/.test(e)){const[,i,o]=/^@(.*?)\.(.*?)$/.exec(e),r=this.getval(i),a=i?"null"===r?null:r||"{}":"{}";try{const e=JSON.parse(a);this.lodash_set(e,o,t),s=this.setval(JSON.stringify(e),i)}catch(e){const r={};this.lodash_set(r,o,t),s=this.setval(JSON.stringify(r),i)}}else s=this.setval(t,e);return s}getval(t){switch(this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":return $persistentStore.read(t);case"Quantumult X":return $prefs.valueForKey(t);case"Node.js":return this.data=this.loaddata(),this.data[t];default:return this.data&&this.data[t]||null}}setval(t,e){switch(this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":return $persistentStore.write(t,e);case"Quantumult X":return $prefs.setValueForKey(t,e);case"Node.js":return this.data=this.loaddata(),this.data[e]=t,this.writedata(),!0;default:return this.data&&this.data[e]||null}}initGotEnv(t){this.got=this.got?this.got:require("got"),this.cktough=this.cktough?this.cktough:require("tough-cookie"),this.ckjar=this.ckjar?this.ckjar:new this.cktough.CookieJar,t&&(t.headers=t.headers?t.headers:{},t&&(t.headers=t.headers?t.headers:{},void 0===t.headers.cookie&&void 0===t.headers.Cookie&&void 0===t.cookieJar&&(t.cookieJar=this.ckjar)))}get(t,e=(()=>{})){switch(t.headers&&(delete t.headers["Content-Type"],delete t.headers["Content-Length"],delete t.headers["content-type"],delete t.headers["content-length"]),t.params&&(t.url+="?"+this.queryStr(t.params)),void 0===t.followRedirect||t.followRedirect||((this.isSurge()||this.isLoon())&&(t["auto-redirect"]=!1),this.isQuanX()&&(t.opts?t.opts.redirection=!1:t.opts={redirection:!1})),this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":default:this.isSurge()&&this.isNeedRewrite&&(t.headers=t.headers||{},Object.assign(t.headers,{"X-Surge-Skip-Scripting":!1})),$httpClient.get(t,((t,s,i)=>{!t&&s&&(s.body=i,s.statusCode=s.status?s.status:s.statusCode,s.status=s.statusCode),e(t,s,i)}));break;case"Quantumult X":this.isNeedRewrite&&(t.opts=t.opts||{},Object.assign(t.opts,{hints:!1})),$task.fetch(t).then((t=>{const{statusCode:s,statusCode:i,headers:o,body:r,bodyBytes:a}=t;e(null,{status:s,statusCode:i,headers:o,body:r,bodyBytes:a},r,a)}),(t=>e(t&&t.error||"UndefinedError")));break;case"Node.js":let s=require("iconv-lite");this.initGotEnv(t),this.got(t).on("redirect",((t,e)=>{try{if(t.headers["set-cookie"]){const s=t.headers["set-cookie"].map(this.cktough.Cookie.parse).toString();s&&this.ckjar.setCookieSync(s,null),e.cookieJar=this.ckjar}}catch(t){this.logErr(t)}})).then((t=>{const{statusCode:i,statusCode:o,headers:r,rawBody:a}=t,n=s.decode(a,this.encoding);e(null,{status:i,statusCode:o,headers:r,rawBody:a,body:n},n)}),(t=>{const{message:i,response:o}=t;e(i,o,o&&s.decode(o.rawBody,this.encoding))}));break}}post(t,e=(()=>{})){const s=t.method?t.method.toLocaleLowerCase():"post";switch(t.body&&t.headers&&!t.headers["Content-Type"]&&!t.headers["content-type"]&&(t.headers["content-type"]="application/x-www-form-urlencoded"),t.headers&&(delete t.headers["Content-Length"],delete t.headers["content-length"]),void 0===t.followRedirect||t.followRedirect||((this.isSurge()||this.isLoon())&&(t["auto-redirect"]=!1),this.isQuanX()&&(t.opts?t.opts.redirection=!1:t.opts={redirection:!1})),this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":default:this.isSurge()&&this.isNeedRewrite&&(t.headers=t.headers||{},Object.assign(t.headers,{"X-Surge-Skip-Scripting":!1})),$httpClient[s](t,((t,s,i)=>{!t&&s&&(s.body=i,s.statusCode=s.status?s.status:s.statusCode,s.status=s.statusCode),e(t,s,i)}));break;case"Quantumult X":t.method=s,this.isNeedRewrite&&(t.opts=t.opts||{},Object.assign(t.opts,{hints:!1})),$task.fetch(t).then((t=>{const{statusCode:s,statusCode:i,headers:o,body:r,bodyBytes:a}=t;e(null,{status:s,statusCode:i,headers:o,body:r,bodyBytes:a},r,a)}),(t=>e(t&&t.error||"UndefinedError")));break;case"Node.js":let i=require("iconv-lite");this.initGotEnv(t);const{url:o,...r}=t;this.got[s](o,r).then((t=>{const{statusCode:s,statusCode:o,headers:r,rawBody:a}=t,n=i.decode(a,this.encoding);e(null,{status:s,statusCode:o,headers:r,rawBody:a,body:n},n)}),(t=>{const{message:s,response:o}=t;e(s,o,o&&i.decode(o.rawBody,this.encoding))}));break}}time(t,e=null){const s=e?new Date(e):new Date;let i={"M+":s.getMonth()+1,"d+":s.getDate(),"H+":s.getHours(),"m+":s.getMinutes(),"s+":s.getSeconds(),"q+":Math.floor((s.getMonth()+3)/3),S:s.getMilliseconds()};/(y+)/.test(t)&&(t=t.replace(RegExp.$1,(s.getFullYear()+"").substr(4-RegExp.$1.length)));for(let e in i)new RegExp("("+e+")").test(t)&&(t=t.replace(RegExp.$1,1==RegExp.$1.length?i[e]:("00"+i[e]).substr((""+i[e]).length)));return t}queryStr(t){let e="";for(const s in t){let i=t[s];null!=i&&""!==i&&("object"==typeof i&&(i=JSON.stringify(i)),e+=`${s}=${i}&`)}return e=e.substring(0,e.length-1),e}msg(e=t,s="",i="",o={}){const r=t=>{const{$open:e,$copy:s,$media:i,$mediaMime:o}=t;switch(typeof t){case void 0:return t;case"string":switch(this.getEnv()){case"Surge":case"Stash":default:return{url:t};case"Loon":case"Shadowrocket":return t;case"Quantumult X":return{"open-url":t};case"Node.js":return}case"object":switch(this.getEnv()){case"Surge":case"Stash":case"Shadowrocket":default:{const r={};let a=t.openUrl||t.url||t["open-url"]||e;a&&Object.assign(r,{action:"open-url",url:a});let n=t["update-pasteboard"]||t.updatePasteboard||s;if(n&&Object.assign(r,{action:"clipboard",text:n}),i){let t,e,s;if(i.startsWith("http"))t=i;else if(i.startsWith("data:")){const[t]=i.split(";"),[,o]=i.split(",");e=o,s=t.replace("data:","")}else{e=i,s=(t=>{const e={JVBERi0:"application/pdf",R0lGODdh:"image/gif",R0lGODlh:"image/gif",iVBORw0KGgo:"image/png","/9j/":"image/jpg"};for(var s in e)if(0===t.indexOf(s))return e[s];return null})(i)}Object.assign(r,{"media-url":t,"media-base64":e,"media-base64-mime":o??s})}return Object.assign(r,{"auto-dismiss":t["auto-dismiss"],sound:t.sound}),r}case"Loon":{const s={};let o=t.openUrl||t.url||t["open-url"]||e;o&&Object.assign(s,{openUrl:o});let r=t.mediaUrl||t["media-url"];return i?.startsWith("http")&&(r=i),r&&Object.assign(s,{mediaUrl:r}),console.log(JSON.stringify(s)),s}case"Quantumult X":{const o={};let r=t["open-url"]||t.url||t.openUrl||e;r&&Object.assign(o,{"open-url":r});let a=t["media-url"]||t.mediaUrl;i?.startsWith("http")&&(a=i),a&&Object.assign(o,{"media-url":a});let n=t["update-pasteboard"]||t.updatePasteboard||s;return n&&Object.assign(o,{"update-pasteboard":n}),console.log(JSON.stringify(o)),o}case"Node.js":return}default:return}};if(!this.isMute)switch(this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":default:$notification.post(e,s,i,r(o));break;case"Quantumult X":$notify(e,s,i,r(o));break;case"Node.js":break}if(!this.isMuteLog){let t=["","==============📣系统通知📣=============="];t.push(e),s&&t.push(s),i&&t.push(i),console.log(t.join("\n")),this.logs=this.logs.concat(t)}}debug(...t){this.logLevels[this.logLevel]<=this.logLevels.debug&&(t.length>0&&(this.logs=[...this.logs,...t]),console.log(`${this.logLevelPrefixs.debug}${t.map((t=>t??String(t))).join(this.logSeparator)}`))}info(...t){this.logLevels[this.logLevel]<=this.logLevels.info&&(t.length>0&&(this.logs=[...this.logs,...t]),console.log(`${this.logLevelPrefixs.info}${t.map((t=>t??String(t))).join(this.logSeparator)}`))}warn(...t){this.logLevels[this.logLevel]<=this.logLevels.warn&&(t.length>0&&(this.logs=[...this.logs,...t]),console.log(`${this.logLevelPrefixs.warn}${t.map((t=>t??String(t))).join(this.logSeparator)}`))}error(...t){this.logLevels[this.logLevel]<=this.logLevels.error&&(t.length>0&&(this.logs=[...this.logs,...t]),console.log(`${this.logLevelPrefixs.error}${t.map((t=>t??String(t))).join(this.logSeparator)}`))}log(...t){t.length>0&&(this.logs=[...this.logs,...t]),console.log(t.map((t=>t??String(t))).join(this.logSeparator))}logErr(t,e){switch(this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":case"Quantumult X":default:this.log("",`❗️${this.name}, 错误!`,e,t);break;case"Node.js":this.log("",`❗️${this.name}, 错误!`,e,void 0!==t.message?t.message:t,t.stack);break}}wait(t){return new Promise((e=>setTimeout(e,t)))}done(t={}){const e=((new Date).getTime()-this.startTime)/1e3;switch(this.log("",`🔔${this.name}, 结束! 🕛 ${e} 秒`),this.log(),this.getEnv()){case"Surge":case"Loon":case"Stash":case"Shadowrocket":case"Quantumult X":default:$done(t);break;case"Node.js":process.exit(1)}}}(t,e)}
