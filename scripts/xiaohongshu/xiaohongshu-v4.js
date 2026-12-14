/**
 * @author fmz200
 * @function 小红书去广告、净化、解除下载限制、画质增强等
 * @date 2026-06-05 16:00:00
 */

const $ = new Env('小红书');
const url = $request.url;
let rsp_body = $response.body;
if (!rsp_body) {
  $done({});
} else if (!isSupportedXiaohongshuV4Route(url)) {
  // loon-change: Xiaohongshu v4 pre-parse supported-route gate v1
  $done({});
} else {
  let obj = JSON.parse(rsp_body);
  let serializeResponse = true;

if (url.includes("/search/banner_list")) {
  obj.data = {};
} 

if (url.includes("/search/hot_list")) {
  // 热搜列表
  obj.data.items = [];
}

if (url.includes("/search/hint")) {
  // 搜索栏填充词
  obj.data.hint_words = [];
}

if (url.includes("/search/trending?")) {
  // 搜索栏
  obj.data.queries = [];
  obj.data.hint_word = {};
}

if (url.includes("/search/notes?")) {
  // 搜索结果
  if (obj.data.items?.length > 0) {
    compactInPlace(obj.data.items, item => item.model_type === "note");
  }
}

if (url.includes("/system_service/config?")) {
  // 整体配置
  const item = ["app_theme", "loading_img", "splash", "store"];
  if (obj.data) {
    for (let i of item) {
      delete obj.data[i];
    }
  }
}

if (url.includes("/system_service/splash_config")) {
  // 开屏广告
  if (obj?.data?.ads_groups?.length > 0) {
    for (let i of obj.data.ads_groups) {
      i.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
      i.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
      if (i?.ads?.length > 0) {
        for (let ii of i.ads) {
          ii.start_time = 3818332800; // Unix 时间戳 2090-12-31 00:00:00
          ii.end_time = 3818419199; // Unix 时间戳 2090-12-31 23:59:59
        }
      }
    }
  }
}

if (url.includes("/note/imagefeed?") || url.includes("/note/feed?")) {
  // 信息流 图片
  if (obj?.data?.length > 0) {
    if (obj.data[0]?.note_list?.length > 0) {
      for (let item of obj.data[0].note_list) {
        if (item?.media_save_config) {
          // 水印开关
          item.media_save_config.disable_save = false;
          item.media_save_config.disable_watermark = true;
          item.media_save_config.disable_weibo_cover = true;
        }
        if (item?.share_info?.function_entries?.length > 0) {
          // 下载限制
          const addItem = {type: "video_download"};
          let func = item.share_info.function_entries[0];
          if (func?.type !== "video_download") {
            // 向数组开头添加对象
            item.share_info.function_entries.unshift(addItem);
          }
        }
        // 新版下载限制
        // loon-change: Xiaohongshu v4 imagefeed callback-free indexed scan v1;
        const functionSwitch = item.function_switch;
        if (Array.isArray(functionSwitch)) {
          const functionSwitchLength = functionSwitch.length;
          for (let switchIndex = 0; switchIndex < functionSwitchLength; switchIndex++) {
            const switchItem = functionSwitch[switchIndex];
            if (switchItem?.type === 'image_download') {
              switchItem.enable = true;
            }
          }
        }
        // 复制权限
        const options = item.note_text_press_options;
        if (Array.isArray(options)) {
          let hasCopy = false;
          const optionsLength = options.length;
          for (let optionIndex = 0; optionIndex < optionsLength; optionIndex++) {
            const option = options[optionIndex];
            if (option?.key === 'copy') {
              hasCopy = true;
              break;
            }
          }
          if (!hasCopy) {
            options.push({
              key: 'copy',
              extra: ''
            });
          }
        }

        // 处理帖子引用的标签
        if (item.hash_tag) {
          compactInPlace(item.hash_tag, tag => tag.type !== "interact_vote");
        }
      }

      const images_list = obj.data[0].note_list[0].images_list;
      // Cache only fields needed by the later live-photo save handler.
      const livePhotoCache = [];
      // loon-change: Xiaohongshu v4 imagefeed and live-photo single traversal v1
      // Image URL enhancement also extracts live-photo metadata during its existing tree walk.
      obj.data[0].note_list[0].images_list = imageEnhance(images_list, livePhotoCache);
      $.setdata(JSON.stringify(livePhotoCache), "fmz200.xiaohongshu.feed.rsp");
    }
  }
} 

if (url.includes("/note/live_photo/save")) {
  const rsp = $.getdata("fmz200.xiaohongshu.feed.rsp");
  // console.log("读取缓存val：" + rsp);
  if (rsp == null || rsp.length === 0) {
    console.log('缓存无内容，返回原body');
    $done({body: rsp_body});
  }
  const cache_body = JSON.parse(rsp);
  let new_data = [];
  for (const images of cache_body) {
    if (images.live_photo_file_id) {
      new_data.push({
        file_id: images.live_photo_file_id,
        video_id: images.video_id,
        url: images.url
      });
    }
  }
  if (obj.data.datas) {
    replaceUrlContent(obj.data.datas, new_data);
  } else {
    obj = {"code": 0, "success": true, "msg": "fmz200创建响应体成功", "data": {"datas": new_data}};
  }
} 

if (url.includes("/note/widgets")) {
  const item = ["cooperate_binds", "generic", "note_next_step", "widget_list"];
  if (obj?.data) {
    for (let i of item) {
      delete obj.data[i];
    }
  }
} 

if (url.includes("/v3/note/videofeed?")) {
  // 信息流 视频
  if (obj?.data?.length > 0) {
    for (let item of obj.data) {
      if (item?.media_save_config) {
        // 水印
        item.media_save_config.disable_save = false;
        item.media_save_config.disable_watermark = true;
        item.media_save_config.disable_weibo_cover = true;
      }
      if (item?.share_info?.function_entries?.length > 0) {
        // 下载限制
        const addItem = {type: "video_download"};
        let func = item.share_info.function_entries[0];
        if (func?.type !== "video_download") {
          // 向数组开头添加对象
          item.share_info.function_entries.unshift(addItem);
        }
      }
    }
  }
}

// 信息流 视频
if (url.includes("/v4/note/videofeed")) {
  // loon-change: Xiaohongshu v4 feed lazy response serialization v1;
  let feedModified = false;
  const videoData = [];
  if (Array.isArray(obj.data)) {
    // Compact and process retained notes in one stable O(n) pass.
    const items = obj.data;
    // loon-change: Xiaohongshu v4 video-feed length snapshot and conditional trim v1
    const itemsLength = items.length;
    let write = 0;
    for (let read = 0; read < itemsLength; read++) {
      const item = items[read];
      const keepNote = item && typeof item === "object" &&
        item.model_type === "note" &&
        !Object.prototype.hasOwnProperty.call(item, "ad");
      if (!keepNote) {
        feedModified = true;
        continue;
      }
      if (write !== read) {
        items[write] = item;
        feedModified = true;
      }
      write++;
      if (processVideoFeedItem(item, videoData)) feedModified = true;
    }
    if (write !== itemsLength) {
      items.length = write;
      feedModified = true;
    }
    // Empty feeds also clear stale IDs from the previous response.
    $.setdata(JSON.stringify(videoData), "redBookVideoFeed");
  } else if (obj.data?.length > 0) {
    // Preserve the previous iterable fallback for unexpected non-array payloads.
    for (const item of obj.data) {
      if (processVideoFeedItem(item, videoData)) feedModified = true;
    }
    $.setdata(JSON.stringify(videoData), "redBookVideoFeed");
  }
  // Keep the original response body when this feed already matches target state.
  serializeResponse = feedModified;
}

// 视频保存请求
if (url.includes("/v10/note/video/save")) {
  const saveData = obj.data;
  const noteId = saveData?.note_id;
  if (noteId !== "") {
    // loon-change: Xiaohongshu v4 video-save lazy cache read v1
    // loon-change: Xiaohongshu v4 video-save reverse lookup v1
    const videoFeed = JSON.parse($.getdata("redBookVideoFeed"));
    const videoFeedLength = Array.isArray(videoFeed) ? videoFeed.length : 0;
    // The previous forward scan kept the last duplicate ID; reverse lookup
    // preserves that winner while exiting as soon as it is found.
    for (let read = videoFeedLength - 1; read >= 0; read--) {
      const item = videoFeed[read];
      if (item.id === noteId) {
        saveData.download_url = item.url;
        break;
      }
    }
  }
  // 解除下载限制
  if (obj.data?.disable) {
    delete obj.data.disable;
    delete obj.data.msg;
    obj.data.status = 2;
  }
}

if (url.includes("/user/followings/followfeed")) {
  // 关注页信息流 可能感兴趣的人
  if (obj?.data?.items?.length > 0) {
    // 白名单
    compactInPlace(obj.data.items, item => item?.recommend_reason === "friend_post");
  }
} 

if (url.includes("/v4/followfeed")) {
  // 关注列表
  if (obj?.data?.items?.length > 0) {
    // recommend_user 可能感兴趣的人
    compactInPlace(obj.data.items, item => item.recommend_reason !== "recommend_user");
  }
}  

if (url.includes("/recommend/user/follow_recommend")) {
  // 用户详情页 你可能感兴趣的人
  if (obj?.data?.title === "你可能感兴趣的人" && obj?.data?.rec_users?.length > 0) {
    obj.data = {};
  }
} 

if (url.includes("/v6/homefeed")) {
  if (obj?.data?.length > 0) {
    // 信息流广告
    compactInPlace(obj.data, item => {
      if (item?.model_type === "live_v2" ||
          item?.hasOwnProperty("ads_info") ||
          item?.hasOwnProperty("card_icon") ||
          item?.note_attributes?.includes("goods")) {
        return false;
      }
      if (item?.related_ques) delete item.related_ques;
      return true;
    });
  }
}

// 加载评论区
if (url.includes("/api/sns/v5/note/comment/list?") || url.includes("/api/sns/v3/note/comment/sub_comments?")) {
  // loon-change: Xiaohongshu v4 comment and red-id single traversal v1
  let livePhotos = [];
  let commentVideos = [];
  let note_id = "";
  const commentItems = obj.data?.comments;
  const commentItemsLength = Array.isArray(commentItems) ? commentItems.length : 0;
  const commentContext = Array.isArray(commentItems)
    ? { data: obj.data, comments: commentItems, commentsLength: commentItemsLength, livePhotos, commentVideos, noteId: "" }
    : null;
  replaceRedIdWithFmz200(obj.data, commentContext);
  if (commentContext) {
    note_id = commentContext.noteId;
  } else if (obj.data?.comments?.length > 0) {
    note_id = obj.data.comments[0].note_id;
    for (const comment of obj.data.comments) {
      // comment_type: 0-文字，2-图片/live，3-表情包，5-视频
      fixCommentType(comment);
      extractLivePhotos(comment.pictures, livePhotos, comment.id);

      // 子评论处理
      if (comment.sub_comments?.length > 0) {
        for (const sub_comment of comment.sub_comments) {
          fixCommentType(sub_comment);
          extractLivePhotos(sub_comment.pictures, livePhotos, comment.id, "_sub");
        }
      }

      // 评论视频处理 
      if (comment?.videos?.length > 0) {
        for (const video of comment.videos) {
          if (video?.video_id && video?.video_info) {
            try {
              const videoObj = JSON.parse(video.video_info);
              // 选择最佳画质
              const streams = selectBestStream(videoObj?.stream?.h265, videoObj?.stream?.h264);
              if (streams?.master_url) {
                commentVideos.push({
                  videId: video.video_id,
                  videoUrl: streams.master_url,
                  commentId: comment.id,
                  noteId: note_id,
                  width: streams.width,
                  height: streams.height,
                  bitrate: streams.video_bitrate,
                  hdr: streams.hdr_type === 1
                });
              }
            } catch (e) {
              console.log("评论视频处理出错", e);
            }
          }
        }
      }
      
    }
  }
  // 存储评论实况照片
  if (livePhotos.length > 0) {
    let commitsRsp;
    const commitsCache = $.getdata("fmz200.xiaohongshu.comments.rsp");
    if (!commitsCache) {
      commitsRsp = {noteId: note_id, livePhotos: livePhotos};
    } else {
      commitsRsp = JSON.parse(commitsCache);
      if (commitsRsp.noteId === note_id) {
        appendUniqueByVideoId(commitsRsp.livePhotos, livePhotos);
      } else {
        commitsRsp = {noteId: note_id, livePhotos: livePhotos};
      }
    }
    $.setdata(JSON.stringify(commitsRsp), "fmz200.xiaohongshu.comments.rsp");
  }

  // 存储评论视频信息
  if (commentVideos.length > 0) {
    let videosCache;
    const commitsCache = $.getdata("fmz200.xiaohongshu.comments.videos.rsp");
    if (!commitsCache) {
      videosCache = {noteId: note_id, videos: commentVideos};
    } else {
      videosCache = JSON.parse(commitsCache);
      if (videosCache.noteId === note_id) {
        appendUniqueByVideoId(videosCache.videos, commentVideos);
      } else {
        videosCache = {noteId: note_id, videos: commentVideos};
      }
    }
    $.setdata(JSON.stringify(videosCache), "fmz200.xiaohongshu.comments.videos.rsp");
  }
}

// 下载评论区live图/评论区视频
if (url.includes("/api/sns/v1/interaction/comment/video/download?")) {
  const commitsCache = $.getdata("fmz200.xiaohongshu.comments.rsp");
  const commitsVideoCache = $.getdata("fmz200.xiaohongshu.comments.videos.rsp");
  if (commitsCache) {
    let commitsRsp = JSON.parse(commitsCache);
    if (commitsRsp.livePhotos.length > 0 && obj.data?.video) {
      for (const item of commitsRsp.livePhotos) {
        // console.log("缓存video_id：" + item.videId);
        if (item.videId === obj.data.video.video_id) {
          obj.data.video.video_url = item.videoUrl;
          break;
        }
      }
    }
  } else if (commitsVideoCache){
    let commitsVideoRsp = JSON.parse(commitsVideoCache);
    if (commitsVideoRsp.videos.length > 0 && obj.data?.video) {
      for (const item of commitsVideoRsp.videos) {
        // console.log("缓存video_id：" + item.videId);
        if (item.videId === obj.data.video.video_id) {
          obj.data.video.video_url = item.videoUrl;
          break;
        }
      }
    }
  }
}

$done(serializeResponse ? {body: JSON.stringify(obj)} : {});
}

function isSupportedXiaohongshuV4Route(url) {
  return url.includes("/search/banner_list") ||
    url.includes("/search/hot_list") ||
    url.includes("/search/hint") ||
    url.includes("/search/trending?") ||
    url.includes("/search/notes?") ||
    url.includes("/system_service/config?") ||
    url.includes("/system_service/splash_config") ||
    url.includes("/note/imagefeed?") ||
    url.includes("/note/feed?") ||
    url.includes("/note/live_photo/save") ||
    url.includes("/note/widgets") ||
    url.includes("/v3/note/videofeed?") ||
    url.includes("/v4/note/videofeed") ||
    url.includes("/v10/note/video/save") ||
    url.includes("/user/followings/followfeed") ||
    url.includes("/v4/followfeed") ||
    url.includes("/recommend/user/follow_recommend") ||
    url.includes("/v6/homefeed") ||
    url.includes("/api/sns/v5/note/comment/list?") ||
    url.includes("/api/sns/v3/note/comment/sub_comments?") ||
    url.includes("/api/sns/v1/interaction/comment/video/download?");
}

function compactInPlace(items, predicate) {
  let write = 0;
  for (let read = 0, length = items.length; read < length; read++) {
    const item = items[read];
    if (!predicate(item, read)) continue;
    if (write !== read) items[write] = item;
    write++;
  }
  items.length = write;
  return items;
}

function processVideoFeedItem(item, videoData) {
  // loon-change: Xiaohongshu v4 video-feed changed-only field writes v1;
  let modified = false;
  const mediaSaveConfig = item?.media_save_config;
  if (mediaSaveConfig) {
    if (mediaSaveConfig.disable_save !== false) {
      mediaSaveConfig.disable_save = false;
      modified = true;
    }
    if (mediaSaveConfig.disable_watermark !== true) {
      mediaSaveConfig.disable_watermark = true;
      modified = true;
    }
    if (mediaSaveConfig.disable_weibo_cover !== true) {
      mediaSaveConfig.disable_weibo_cover = true;
      modified = true;
    }
  }

  // 处理 function_switch (修复按钮置灰)
  const switches = item?.function_switch;
  if (Array.isArray(switches)) {
    for (const switchItem of switches) {
      if (switchItem?.type === "video_download") {
        if (switchItem.enable !== true) {
          switchItem.enable = true;
          modified = true;
        }
        if (switchItem.reason) {
          delete switchItem.reason;
          modified = true;
        }
      }
    }
  }

  // 添加下载按钮（如果未存在）；避免 Array.some 的回调开销。
  const entries = item?.share_info?.function_entries;
  if (Array.isArray(entries) && entries.length > 0) {
    let hasDownload = false;
    for (const entry of entries) {
      if (entry?.type === "video_download") {
        hasDownload = true;
        break;
      }
    }
    if (!hasDownload) {
      entries.push({type: "video_download"});
      modified = true;
    }
  }

  // 缺失流列表直接传 undefined，由 selectBestStream 的数组守卫返回 null，
  // 避免每个无视频项都分配两个临时空数组。
  const streams = item?.video_info_v2?.media?.stream;
  const selectedStream = selectBestStream(streams?.h265, streams?.h264);
  if (item?.id && selectedStream?.master_url) {
    videoData.push({id: item.id, url: selectedStream.master_url});
  }
  return modified;
}

// 小红书画质增强：加载2K分辨率的图片
function imageEnhance(images, livePhotoCache) {
  // loon-change: Xiaohongshu v4 image traversal array-frame length cache v1;
  if (!images || typeof images !== "object") return [];

  const imageQuality = $.getdata("fmz200.xiaohongshu.imageQuality");
  const originalPattern = /\?imageView2\/2[^&]*(?:&redImage\/frame\/0)/;
  const widthPattern = /imageView2\/2\/w\/\d+\/format/g;
  const heightPattern = /imageView2\/2\/h\/\d+\/format/g;
  let originalReplaced = false;

  function enhanceString(value) {
    // Avoid running regular expressions against titles, IDs and descriptions.
    if (!value.includes("imageView2/2")) return value;
    if (imageQuality === "original") {
      if (originalReplaced) return value;
      const enhanced = value.replace(originalPattern, "?imageView2/0/format/png&redImage/frame/0");
      if (enhanced !== value) originalReplaced = true;
      return enhanced;
    }
    return value
      .replace(widthPattern, "imageView2/2/w/2160/format")
      .replace(heightPattern, "imageView2/2/h/2160/format");
  }

  // Iterative depth-first walk preserves property/array order without recursion.
  const livePhotoTarget = Array.isArray(livePhotoCache) ? livePhotoCache : null;
  const stack = [{ value: images, index: 0, length: Array.isArray(images) ? images.length : 0, keys: null, rootArray: Array.isArray(images) }];
  while (stack.length > 0) {
    const frame = stack[stack.length - 1];
    const value = frame.value;
    if (Array.isArray(value)) {
      if (frame.index >= frame.length) {
        stack.pop();
        continue;
      }
      const index = frame.index++;
      const child = value[index];
      if (frame.rootArray && livePhotoTarget && child && typeof child === "object") {
        // Match the former top-level images_list extraction scope and cache each nested reference once.
        const livePhoto = child.live_photo;
        const media = livePhoto?.media;
        const streamList = media?.stream?.h265;
        const firstStream = streamList?.[0];
        const fileId = child.live_photo_file_id;
        const videoId = media?.video_id;
        const masterUrl = firstStream?.master_url;
        if (fileId && videoId && masterUrl) {
          livePhotoTarget.push({
            live_photo_file_id: fileId,
            video_id: videoId,
            url: masterUrl
          });
        }
      }
      if (typeof child === "string") {
        value[index] = enhanceString(child);
      } else if (child && typeof child === "object") {
        stack.push({ value: child, index: 0, length: Array.isArray(child) ? child.length : 0, keys: null, rootArray: false });
      }
    } else {
      if (frame.keys === null) frame.keys = Object.keys(value);
      if (frame.index >= frame.keys.length) {
        stack.pop();
        continue;
      }
      const key = frame.keys[frame.index++];
      const child = value[key];
      if (typeof child === "string") {
        value[key] = enhanceString(child);
      } else if (child && typeof child === "object") {
        stack.push({ value: child, index: 0, length: Array.isArray(child) ? child.length : 0, keys: null, rootArray: false });
      }
    }
  }
  return images;
}

function replaceUrlContent(collectionA, collectionB) {
  // Index once: repeated Array.find() made large save lists O(A × B).
  // Keep the first entry for duplicate file_id values, matching Array.find().
  const byFileId = new Map();
  for (const itemB of collectionB) {
    if (itemB && !byFileId.has(itemB.file_id)) byFileId.set(itemB.file_id, itemB);
  }

  const videoBaseRegex = /(.*\.(mp4|mov|webm|m3u8|ts|avi|mkv|flv))/i;
  for (const itemA of collectionA) {
    if (!itemA) continue;
    const itemB = byFileId.get(itemA.file_id);
    if (!itemB) continue;
    if (itemA.url !== "") {
      const match = itemB.url.match(videoBaseRegex);
      itemA.url = match ? match[1] : itemB.url;
    } else {
      itemA.url = itemB.url;
    }
    itemA.author = "@fmz200";
  }
}

// Compact legacy duplicates in place, then append only genuinely new entries.
function appendUniqueByVideoId(existing, incoming) {
  const seen = new Set();
  let write = 0;
  const length = existing.length;
  for (let read = 0; read < length; read++) {
    const item = existing[read];
    if (seen.has(item.videId)) continue;
    seen.add(item.videId);
    if (write !== read) existing[write] = item;
    write++;
  }
  if (write !== length) existing.length = write;
  for (const item of incoming) {
    if (seen.has(item.videId)) continue;
    seen.add(item.videId);
    existing.push(item);
  }
  return existing;
}

function replaceRedIdWithFmz200(obj, commentContext) {
  // Fuse comment metadata extraction/type fixes into the existing iterative red_id walk.
  // Cache only selected stream fields, not the full parsed video-info object graph.
  // loon-change: Xiaohongshu v4 comment video-info compact cache v1
  const videoInfoCache = new Map();
  function getCommentVideoStream(raw, optionalRoot = false) {
    const cached = videoInfoCache.get(raw);
    if (cached !== undefined) return cached;
    const videoObject = JSON.parse(raw);
    if (optionalRoot && videoObject == null) return null;
    const videoStream = optionalRoot ? videoObject?.stream : videoObject.stream;
    const selectedStream = selectBestStream(videoStream?.h265, videoStream?.h264);
    const result = selectedStream ? {
      master_url: selectedStream.master_url,
      width: selectedStream.width,
      height: selectedStream.height,
      video_bitrate: selectedStream.video_bitrate,
      hdr_type: selectedStream.hdr_type
    } : null;
    videoInfoCache.set(raw, result);
    return result;
  }
  const stack = [obj];
  const frameTag = {};
  const pushFrame = (value, role, length, commentId) => {
    stack.push({ tag: frameTag, value, role, index: 0, length, commentId });
  };

  while (stack.length > 0) {
    const entry = stack.pop();
    if (entry && entry.tag === frameTag) {
      if (entry.role === "topComment" || entry.role === "subComment") {
        const current = entry.value;
        if (current && typeof current === "object" && "red_id" in current) {
          current.fmz200 = current.red_id;
          delete current.red_id;
        }
        fixCommentType(current);

        if (current && typeof current === "object") {
          const isTopComment = entry.role === "topComment";
          const pictures = current.pictures;
          const picturesLength = Array.isArray(pictures) ? pictures.length : 0;
          const subComments = isTopComment ? current.sub_comments : null;
          const subCommentsLength = Array.isArray(subComments) ? subComments.length : 0;
          const videos = isTopComment ? current.videos : null;
          const videosLength = Array.isArray(videos) ? videos.length : 0;

          const childStart = stack.length;
          for (const key in current) {
            if (!Object.prototype.hasOwnProperty.call(current, key)) continue;
            if (key === "pictures") {
              if (!Array.isArray(pictures) && pictures && typeof pictures === "object") stack.push(pictures);
              continue;
            }
            if (isTopComment && key === "sub_comments") {
              if (!Array.isArray(subComments) && subComments && typeof subComments === "object") stack.push(subComments);
              continue;
            }
            if (isTopComment && key === "videos") {
              if (!Array.isArray(videos) && videos && typeof videos === "object") stack.push(videos);
              continue;
            }
            const child = current[key];
            if (child && typeof child === "object") stack.push(child);
          }
          // Preserve the normal depth-first child order for all non-specialized properties.
          for (let left = childStart, right = stack.length - 1; left < right; left++, right--) {
            const child = stack[left];
            stack[left] = stack[right];
            stack[right] = child;
          }

          // LIFO order preserves the previous extraction sequence:
          // comment pictures -> each sub-comment's pictures -> comment videos.
          if (videosLength > 0) pushFrame(videos, "videos", videosLength, current.id);
          if (subCommentsLength > 0) pushFrame(subComments, "subComments", subCommentsLength);
          if (picturesLength > 0) pushFrame(pictures, "pictures", picturesLength);
        }
        continue;
      }

      if (entry.index >= entry.length) continue;
      const index = entry.index++;
      const child = entry.value[index];
      stack.push(entry);

      if (entry.role === "comments") {
        if (index === 0) commentContext.noteId = child.note_id;
        stack.push({ tag: frameTag, value: child, role: "topComment" });
      } else if (entry.role === "subComments") {
        stack.push({ tag: frameTag, value: child, role: "subComment" });
      } else if (entry.role === "pictures") {
        // Match extractLivePhotos: malformed/null picture entries remain errors.
        const videoId = child.video_id;
        if (videoId) {
          const bestStream = getCommentVideoStream(child.video_info);
          if (bestStream?.master_url) {
            commentContext.livePhotos.push({ videId: videoId, videoUrl: bestStream.master_url });
          }
        }
        if (child && typeof child === "object") stack.push(child);
      } else if (entry.role === "videos") {
        const videoId = child?.video_id;
        const videoInfo = child?.video_info;
        if (videoId && videoInfo) {
          try {
            const streams = getCommentVideoStream(videoInfo, true);
            if (streams?.master_url) {
              commentContext.commentVideos.push({
                videId: videoId,
                videoUrl: streams.master_url,
                commentId: entry.commentId,
                noteId: commentContext.noteId,
                width: streams.width,
                height: streams.height,
                bitrate: streams.video_bitrate,
                hdr: streams.hdr_type === 1
              });
            }
          } catch (e) {
            console.log("评论视频处理出错", e);
          }
        }
        if (child && typeof child === "object") stack.push(child);
      }
      continue;
    }

    const current = entry;
    if (!current || typeof current !== "object") continue;
    if (Array.isArray(current)) {
      for (let i = current.length - 1; i >= 0; i--) {
        const child = current[i];
        if (child && typeof child === "object") stack.push(child);
      }
    } else {
      if ("red_id" in current) {
        current.fmz200 = current.red_id;
        delete current.red_id;
      }
      const childStart = stack.length;
      for (const key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key)) continue;
        if (commentContext && current === commentContext.data && key === "comments") {
          pushFrame(commentContext.comments, "comments", commentContext.commentsLength);
          continue;
        }
        const child = current[key];
        if (child && typeof child === "object") stack.push(child);
      }
      for (let left = childStart, right = stack.length - 1; left < right; left++, right--) {
        const child = stack[left];
        stack[left] = stack[right];
        stack[right] = child;
      }
    }
  }
}
/**
 * 从流列表中选择最佳流（优先 H265，降级 H264）
 * @param {Array} h265List - H265 流列表
 * @param {Array} h264List - H264 流列表
 * @returns {Object|null} - 选中的流对象或 null
 */
function selectBestStream(h265List, h264List) {
  // A full filter + sort only needs the maximum item. Scan once instead:
  // O(n) time, O(1) auxiliary memory, with the same resolution/bitrate order.
  const selectFromList = (list) => {
    if (!Array.isArray(list) || list.length === 0) return null;
    let best = null;
    let bestResolution = 0;
    let bestBitrate = 0;
    for (const item of list) {
      if (!item || !item.master_url) continue;
      const resolution = (item.width || 0) * (item.height || 0);
      const bitrate = Number(item.avg_bitrate) || 0;
      if (
        best === null ||
        resolution > bestResolution ||
        (resolution === bestResolution && bitrate > bestBitrate)
      ) {
        best = item;
        bestResolution = resolution;
        bestBitrate = bitrate;
      }
    }
    return best;
  };

  return selectFromList(h265List) || selectFromList(h264List);
}

/**
 * 修复评论类型（3->2, 1->0）
 * @param {Object} comment - 评论对象
 */
function fixCommentType(comment) {
  if (comment.comment_type === 3) {
    comment.comment_type = 2;
  }
  if (comment.media_source_type === 1) {
    comment.media_source_type = 0;
  }
}

/**
 * 从图片列表中提取live照片
 * @param {Array} pictures - 图片列表
 * @param {Array} livePhotos - live照片数组（会被修改）
 * @param {string} commentId - 评论ID（用于日志）
 * @param {string} prefix - 日志前缀
 */
function extractLivePhotos(pictures, livePhotos, commentId, prefix = "") {
  if (!pictures?.length > 0) return;
  for (const picture of pictures) {
    if (picture.video_id) {
      const picObj = JSON.parse(picture.video_info);
      const bestStream = selectBestStream(picObj.stream?.h265, picObj.stream?.h264);
      if (bestStream?.master_url) {
        livePhotos.push({
          videId: picture.video_id,
          videoUrl: bestStream.master_url
        });
      }
    }
  }
}

function Env(t, e) { class s { constructor(t) { this.env = t } send(t, e = "GET") { t = "string" == typeof t ? { url: t } : t; let s = this.get; return "POST" === e && (s = this.post), new Promise((e, i) => { s.call(this, t, (t, s, r) => { t ? i(t) : e(s) }) }) } get(t) { return this.send.call(this.env, t) } post(t) { return this.send.call(this.env, t, "POST") } } return new class { constructor(t, e) { this.name = t, this.http = new s(this), this.data = null, this.dataFile = "box.dat", this.logs = [], this.isMute = !1, this.isNeedRewrite = !1, this.logSeparator = "\n", this.encoding = "utf-8", this.startTime = (new Date).getTime(), Object.assign(this, e), this.log("", `\ud83d\udd14${this.name}, \u5f00\u59cb!`) } isNode() { return "undefined" != typeof module && !!module.exports } isQuanX() { return "undefined" != typeof $task } isSurge() { return "undefined" != typeof $httpClient && "undefined" == typeof $loon } isLoon() { return "undefined" != typeof $loon } isShadowrocket() { return "undefined" != typeof $rocket } isStash() { return "undefined" != typeof $environment && $environment["stash-version"] } toObj(t, e = null) { try { return JSON.parse(t) } catch { return e } } toStr(t, e = null) { try { return JSON.stringify(t) } catch { return e } } getjson(t, e) { let s = e; const i = this.getdata(t); if (i) try { s = JSON.parse(this.getdata(t)) } catch { } return s } setjson(t, e) { try { return this.setdata(JSON.stringify(t), e) } catch { return !1 } } getScript(t) { return new Promise(e => { this.get({ url: t }, (t, s, i) => e(i)) }) } runScript(t, e) { return new Promise(s => { let i = this.getdata("@chavy_boxjs_userCfgs.httpapi"); i = i ? i.replace(/\n/g, "").trim() : i; let r = this.getdata("@chavy_boxjs_userCfgs.httpapi_timeout"); r = r ? 1 * r : 20, r = e && e.timeout ? e.timeout : r; const [o, a] = i.split("@"), n = { url: `http://${a}/v1/scripting/evaluate`, body: { script_text: t, mock_type: "cron", timeout: r }, headers: { "X-Key": o, Accept: "*/*" } }; this.post(n, (t, e, i) => s(i)) }).catch(t => this.logErr(t)) } loaddata() { if (!this.isNode()) return {}; { this.fs = this.fs ? this.fs : require("fs"), this.path = this.path ? this.path : require("path"); const t = this.path.resolve(this.dataFile), e = this.path.resolve(process.cwd(), this.dataFile), s = this.fs.existsSync(t), i = !s && this.fs.existsSync(e); if (!s && !i) return {}; { const i = s ? t : e; try { return JSON.parse(this.fs.readFileSync(i)) } catch (t) { return {} } } } } writedata() { if (this.isNode()) { this.fs = this.fs ? this.fs : require("fs"), this.path = this.path ? this.path : require("path"); const t = this.path.resolve(this.dataFile), e = this.path.resolve(process.cwd(), this.dataFile), s = this.fs.existsSync(t), i = !s && this.fs.existsSync(e), r = JSON.stringify(this.data); s ? this.fs.writeFileSync(t, r) : i ? this.fs.writeFileSync(e, r) : this.fs.writeFileSync(t, r) } } lodash_get(t, e, s) { const i = e.replace(/\[(\d+)\]/g, ".$1").split("."); let r = t; for (const t of i) if (r = Object(r)[t], void 0 === r) return s; return r } lodash_set(t, e, s) { return Object(t) !== t ? t : (Array.isArray(e) || (e = e.toString().match(/[^.[\]]+/g) || []), e.slice(0, -1).reduce((t, s, i) => Object(t[s]) === t[s] ? t[s] : t[s] = Math.abs(e[i + 1]) >> 0 == +e[i + 1] ? [] : {}, t)[e[e.length - 1]] = s, t) } getdata(t) { let e = this.getval(t); if (/^@/.test(t)) { const [, s, i] = /^@(.*?)\.(.*?)$/.exec(t), r = s ? this.getval(s) : ""; if (r) try { const t = JSON.parse(r); e = t ? this.lodash_get(t, i, "") : e } catch (t) { e = "" } } return e } setdata(t, e) { let s = !1; if (/^@/.test(e)) { const [, i, r] = /^@(.*?)\.(.*?)$/.exec(e), o = this.getval(i), a = i ? "null" === o ? null : o || "{}" : "{}"; try { const e = JSON.parse(a); this.lodash_set(e, r, t), s = this.setval(JSON.stringify(e), i) } catch (e) { const o = {}; this.lodash_set(o, r, t), s = this.setval(JSON.stringify(o), i) } } else s = this.setval(t, e); return s } getval(t) { return this.isSurge() || this.isLoon() ? $persistentStore.read(t) : this.isQuanX() ? $prefs.valueForKey(t) : this.isNode() ? (this.data = this.loaddata(), this.data[t]) : this.data && this.data[t] || null } setval(t, e) { return this.isSurge() || this.isLoon() ? $persistentStore.write(t, e) : this.isQuanX() ? $prefs.setValueForKey(t, e) : this.isNode() ? (this.data = this.loaddata(), this.data[e] = t, this.writedata(), !0) : this.data && this.data[e] || null } initGotEnv(t) { this.got = this.got ? this.got : require("got"), this.cktough = this.cktough ? this.cktough : require("tough-cookie"), this.ckjar = this.ckjar ? this.ckjar : new this.cktough.CookieJar, t && (t.headers = t.headers ? t.headers : {}, void 0 === t.headers.Cookie && void 0 === t.cookieJar && (t.cookieJar = this.ckjar)) } get(t, e = (() => { })) { if (t.headers && (delete t.headers["Content-Type"], delete t.headers["Content-Length"]), this.isSurge() || this.isLoon()) this.isSurge() && this.isNeedRewrite && (t.headers = t.headers || {}, Object.assign(t.headers, { "X-Surge-Skip-Scripting": !1 })), $httpClient.get(t, (t, s, i) => { !t && s && (s.body = i, s.statusCode = s.status ? s.status : s.statusCode, s.status = s.statusCode), e(t, s, i) }); else if (this.isQuanX()) this.isNeedRewrite && (t.opts = t.opts || {}, Object.assign(t.opts, { hints: !1 })), $task.fetch(t).then(t => { const { statusCode: s, statusCode: i, headers: r, body: o } = t; e(null, { status: s, statusCode: i, headers: r, body: o }, o) }, t => e(t && t.error || "UndefinedError")); else if (this.isNode()) { let s = require("iconv-lite"); this.initGotEnv(t), this.got(t).on("redirect", (t, e) => { try { if (t.headers["set-cookie"]) { const s = t.headers["set-cookie"].map(this.cktough.Cookie.parse).toString(); s && this.ckjar.setCookieSync(s, null), e.cookieJar = this.ckjar } } catch (t) { this.logErr(t) } }).then(t => { const { statusCode: i, statusCode: r, headers: o, rawBody: a } = t, n = s.decode(a, this.encoding); e(null, { status: i, statusCode: r, headers: o, rawBody: a, body: n }, n) }, t => { const { message: i, response: r } = t; e(i, r, r && s.decode(r.rawBody, this.encoding)) }) } } post(t, e = (() => { })) { const s = t.method ? t.method.toLocaleLowerCase() : "post"; if (t.body && t.headers && !t.headers["Content-Type"] && (t.headers["Content-Type"] = "application/x-www-form-urlencoded"), t.headers && delete t.headers["Content-Length"], this.isSurge() || this.isLoon()) this.isSurge() && this.isNeedRewrite && (t.headers = t.headers || {}, Object.assign(t.headers, { "X-Surge-Skip-Scripting": !1 })), $httpClient[s](t, (t, s, i) => { !t && s && (s.body = i, s.statusCode = s.status ? s.status : s.statusCode, s.status = s.statusCode), e(t, s, i) }); else if (this.isQuanX()) t.method = s, this.isNeedRewrite && (t.opts = t.opts || {}, Object.assign(t.opts, { hints: !1 })), $task.fetch(t).then(t => { const { statusCode: s, statusCode: i, headers: r, body: o } = t; e(null, { status: s, statusCode: i, headers: r, body: o }, o) }, t => e(t && t.error || "UndefinedError")); else if (this.isNode()) { let i = require("iconv-lite"); this.initGotEnv(t); const { url: r, ...o } = t; this.got[s](r, o).then(t => { const { statusCode: s, statusCode: r, headers: o, rawBody: a } = t, n = i.decode(a, this.encoding); e(null, { status: s, statusCode: r, headers: o, rawBody: a, body: n }, n) }, t => { const { message: s, response: r } = t; e(s, r, r && i.decode(r.rawBody, this.encoding)) }) } } time(t, e = null) { const s = e ? new Date(e) : new Date; let i = { "M+": s.getMonth() + 1, "d+": s.getDate(), "H+": s.getHours(), "m+": s.getMinutes(), "s+": s.getSeconds(), "q+": Math.floor((s.getMonth() + 3) / 3), S: s.getMilliseconds() }; /(y+)/.test(t) && (t = t.replace(RegExp.$1, (s.getFullYear() + "").substr(4 - RegExp.$1.length))); for (let e in i) new RegExp("(" + e + ")").test(t) && (t = t.replace(RegExp.$1, 1 == RegExp.$1.length ? i[e] : ("00" + i[e]).substr(("" + i[e]).length))); return t } msg(e = t, s = "", i = "", r) { const o = t => { if (!t) return t; if ("string" == typeof t) return this.isLoon() ? t : this.isQuanX() ? { "open-url": t } : this.isSurge() ? { url: t } : void 0; if ("object" == typeof t) { if (this.isLoon()) { let e = t.openUrl || t.url || t["open-url"], s = t.mediaUrl || t["media-url"]; return { openUrl: e, mediaUrl: s } } if (this.isQuanX()) { let e = t["open-url"] || t.url || t.openUrl, s = t["media-url"] || t.mediaUrl, i = t["update-pasteboard"] || t.updatePasteboard; return { "open-url": e, "media-url": s, "update-pasteboard": i } } if (this.isSurge()) { let e = t.url || t.openUrl || t["open-url"]; return { url: e } } } }; if (this.isMute || (this.isSurge() || this.isLoon() ? $notification.post(e, s, i, o(r)) : this.isQuanX() && $notify(e, s, i, o(r))), !this.isMuteLog) { let t = ["", "==============\ud83d\udce3\u7cfb\u7edf\u901a\u77e5\ud83d\udce3=============="]; t.push(e), s && t.push(s), i && t.push(i), console.log(t.join("\n")), this.logs = this.logs.concat(t) } } log(...t) { t.length > 0 && (this.logs = [...this.logs, ...t]), console.log(t.join(this.logSeparator)) } logErr(t, e) { const s = !this.isSurge() && !this.isQuanX() && !this.isLoon(); s ? this.log("", `\u2757\ufe0f${this.name}, \u9519\u8bef!`, t.stack) : this.log("", `\u2757\ufe0f${this.name}, \u9519\u8bef!`, t) } wait(t) { return new Promise(e => setTimeout(e, t)) } done(t = {}) { const e = (new Date).getTime(), s = (e - this.startTime) / 1e3; this.log("", `\ud83d\udd14${this.name}, \u7ed3\u675f! \ud83d\udd5b ${s} \u79d2`), this.log(), this.isSurge() || this.isQuanX() || this.isLoon() ? $done(t) : this.isNode() && process.exit(1) } }(t, e) }
