// loon-change: Zhihu response hot-path optimization v1; upstream zirawell/R-Store@069786488c64265db1aac0793d39b92ecb31f216
/********************************
Zhihu Remove Ads - Version 1.0
Checkout Source - https://raw.githubusercontent.com/RuCu6/QuanX/main/Scripts/zhihu.js
Please note that you may need to reinstall app for script to work.

QuantumultX rewrite link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/QuanX/Adblock/App/Z/知乎/rewrite/zhihu.conf

Surge module link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/App/Z/知乎/zhihu.sgmodule
********************************/

if (!$response.body) {
  $done({});
} else {
const url = $request.url;

// loon-change: Zhihu lazy no-op response serialization v1
let modified = false;
function setZhihuValue(target, key, value) {
  if (target[key] !== value) {
    target[key] = value;
    modified = true;
  }
}
function compactInPlace(items, keep, onKeep) {
  let write = 0;
  const length = items.length;
  for (let read = 0; read < length; read++) {
    const item = items[read];
    if (keep(item)) {
      if (write !== read) items[write] = item;
      if (onKeep) onKeep(item, write);
      write++;
    }
  }
  // loon-change: Zhihu compaction no-op length write elision v1
  if (write !== length) {
    items.length = write;
    modified = true;
  }
  return items;
}
// loon-change: Zhihu pre-parse supported-route guard v1
// loon-change: Zhihu cached route dispatch v1
const isZhihuAnswersV2 = url.includes("/answers/v2/");
const isZhihuArticlesV2 = url.includes("/articles/v2/");
const isZhihuCloudConfig = url.includes("/api/cloud/config/all");
const isZhihuApiV4Answers = url.includes("/api/v4/answers");
const isZhihuApiV4Articles = url.includes("/api/v4/articles");
const isZhihuAppCloudConfig = url.includes("/appcloud2.zhihu.com/v3/config");
const isZhihuVipTabHeader = url.includes("/bazaar/vip_tab/header");
const isZhihuCommercialFloatLayer = url.includes("/commercial_api/app_float_layer");
const isZhihuFeedTabConfig = url.includes("/feed/render/tab/config");
const isZhihuMomentsV3 = url.includes("/moments_v3");
const isZhihuNextBff = url.includes("/next-bff");
const isZhihuNextData = url.includes("/next-data");
const isZhihuNextRender = url.includes("/next-render");
const isZhihuQuestions = url.includes("/questions/");
const isZhihuRootTab = url.includes("/root/tab");
const isZhihuHotEveryone = url.includes("/topstory/hot-lists/everyone-seeing");
const isZhihuHotTotal = url.includes("/topstory/hot-lists/total");
const isZhihuTopstoryRecommend = url.includes("/topstory/recommend");
const shouldProcess =
  isZhihuAnswersV2 ||
  isZhihuArticlesV2 ||
  isZhihuCloudConfig ||
  isZhihuApiV4Answers ||
  isZhihuApiV4Articles ||
  isZhihuAppCloudConfig ||
  isZhihuVipTabHeader ||
  isZhihuCommercialFloatLayer ||
  isZhihuFeedTabConfig ||
  isZhihuMomentsV3 ||
  isZhihuNextBff ||
  isZhihuNextData ||
  isZhihuNextRender ||
  isZhihuQuestions ||
  isZhihuRootTab ||
  isZhihuHotEveryone ||
  isZhihuHotTotal ||
  isZhihuTopstoryRecommend;
if (!shouldProcess) {
  $done({});
} else {
let obj = JSON.parse($response.body);


if (isZhihuAnswersV2 || isZhihuArticlesV2) {
  // 2024-04-29 新版知乎 回答列表下的相关提问
  if (obj?.third_business?.related_queries?.queries?.length > 0) {
    obj.third_business.related_queries.queries = [];
    modified = true;
  }
} else if (isZhihuCloudConfig) {
  if (obj?.data?.configs) {
    obj.data.configs.forEach((i) => {
      if (i.configKey === "feed_gray_theme") {
        if (i.configValue) {
          setZhihuValue(i.configValue, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
          setZhihuValue(i.configValue, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59
          setZhihuValue(i, "status", false);
        }
      } else if (i.configKey === "feed_top_res") {
        if (i.configValue) {
          setZhihuValue(i.configValue, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
          setZhihuValue(i.configValue, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59
          setZhihuValue(i, "status", false);
        }
      }
    });
  }
} else if (isZhihuApiV4Answers) {
  if (obj?.data) {
    delete obj.data;
    modified = true;
  }
  if (obj?.paging) {
    delete obj.paging;
    modified = true;
  }
} else if (isZhihuApiV4Articles) {
  const item = ["ad_info", "paging", "recommend_info"];
  item.forEach((i) => {
    if (Object.prototype.hasOwnProperty.call(obj, i)) {
      delete obj[i];
      modified = true;
    }
  });
} else if (isZhihuAppCloudConfig) {
  if (obj?.config) {
    if (obj.config?.homepage_feed_tab) {
      compactInPlace(obj.config.homepage_feed_tab.tab_infos, (i) => {
        if (i.tab_type === "activity_tab") {
          setZhihuValue(i, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
          setZhihuValue(i, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59
          return true;
        } else {
          return false;
        }
      });
    }
    if (obj.config?.hp_channel_tab) {
      delete obj.config.hp_channel_tab;
      modified = true;
    }
    if (obj.config?.zombie_conf) {
      setZhihuValue(obj.config.zombie_conf, "zombieEnable", false);
    }
    if (obj.config?.gray_mode) {
      setZhihuValue(obj.config, "gray_modeenable", false);
      setZhihuValue(obj.config.gray_mode, "start_time", "3818332800"); // Unix 时间戳 2090-12-31 00:00:00
      setZhihuValue(obj.config.gray_mode, "end_time", "3818419199"); // Unix 时间戳 2090-12-31 23:59:59
    }
    if (obj.config?.zhcnh_thread_sync) {
      const threadSync = obj.config.zhcnh_thread_sync;
      if (!Array.isArray(threadSync.LocalDNSSetHostWhiteList) || threadSync.LocalDNSSetHostWhiteList.length !== 0) {
        threadSync.LocalDNSSetHostWhiteList = [];
        modified = true;
      }
      setZhihuValue(threadSync, "isOpenLocalDNS", "0");
      setZhihuValue(threadSync, "ZHBackUpIP_Switch_Open", "0");
      setZhihuValue(threadSync, "dns_ip_detector_operation_lock", "1");
      setZhihuValue(threadSync, "ZHHTTPSessionManager_setupZHHTTPHeaderField", "1");
    }
    setZhihuValue(obj.config, "zvideo_max_number", 1);
    setZhihuValue(obj.config, "is_show_followguide_alert", false);
  }
} else if (isZhihuVipTabHeader) {
  if (obj?.activity_banner) {
    // 一元领会员
    delete obj.activity_banner;
    modified = true;
  }
  if (obj?.activity_window) {
    // 会员弹窗
    delete obj.activity_window;
    modified = true;
  }
  if (obj?.vip_tip) {
    // 开通会员提示信息
    delete obj.vip_tip;
    modified = true;
  }
} else if (isZhihuCommercialFloatLayer) {
  // 悬浮图标
  if ("feed_egg" in obj) {
    delete obj;
  }
} else if (isZhihuFeedTabConfig) {
  if (obj?.selected_sections?.length > 0) {
    // 首页顶部tab
    compactInPlace(obj.selected_sections, (i) => (i?.tab_type !== "activity" && i?.tab_type !== "live"));
  }
} else if (isZhihuMomentsV3) {
  if (obj?.data?.length > 0) {
    compactInPlace(obj.data, (i) => !i?.title?.includes("为您推荐"));
  }
} else if (isZhihuNextBff) {
  if (obj?.data?.length > 0) {
    compactInPlace(obj.data, 
        (i) =>
            !(
                i?.origin_data?.type?.includes("ad") ||
                i?.origin_data?.resource_type?.includes("ad") ||
                i?.origin_data?.next_guide?.title?.includes("推荐")
            )
    );
  }
} else if (isZhihuNextData) {
  if (obj?.data?.data?.length > 0) {
    compactInPlace(obj.data.data, (i) => !(i?.type?.includes("ad") || i?.data?.answer_type?.includes("PAID")));
  }
} else if (isZhihuNextRender) {
  if (obj?.data?.length > 0) {
    compactInPlace(obj.data, 
        (i) =>
            !(
                i?.adjson ||
                i?.biz_type_list?.includes("article") ||
                i?.biz_type_list?.includes("content") ||
                i?.business_type?.includes("paid") ||
                i?.section_info ||
                i?.tips ||
                i?.type?.includes("ad")
            )
    );
  }
} else if (isZhihuQuestions) {
  // 问题回答列表
  if (obj?.data?.length > 0) {
    compactInPlace(obj.data, (i) => !i?.target?.answer_type?.includes("paid"));
  }
  if (obj?.data?.ad_info) {
    delete obj.data.ad_info;
    modified = true;
  }
  if (obj?.ad_info) {
    delete obj.ad_info;
    modified = true;
  }
  if (obj?.query_info) {
    delete obj.query_info;
    modified = true;
  }
} else if (isZhihuRootTab) {
  // 首页顶部标签页
  if (obj?.tab_list?.length > 0) {
    compactInPlace(obj.tab_list, (i) => (i?.tab_name !== "故事" && i?.tab_name !== "活动" && i?.tab_name !== "想法"));
  }
} else if (isZhihuHotEveryone) {
  // 热榜信息流
  if (obj?.data?.data?.length > 0) {
    // 合作推广
    compactInPlace(obj.data.data, (i) => !i.target?.metrics_area?.text?.includes("合作推广"));
  }
} else if (isZhihuHotTotal) {
  // 热榜排行榜
  if (obj?.data?.length > 0) {
    // 品牌甄选
    compactInPlace(obj.data, (i) => !i.hasOwnProperty("ad"));
  }
} else if (isZhihuTopstoryRecommend) {
  const fallbackSearch = '"feed_content":{"video":{"id":';
  const fallbackIndex = $response.body.indexOf(fallbackSearch);
  let fallbackVideoID;
  if (fallbackIndex >= 0) {
    const valueStart = fallbackIndex + fallbackSearch.length;
    const commaIndex = $response.body.indexOf(",", valueStart);
    const valueEnd = commaIndex < 0 ? $response.body.length : commaIndex;
    let trimmedEnd = valueEnd;
    while (trimmedEnd > valueStart && $response.body.charCodeAt(trimmedEnd - 1) === 125) trimmedEnd--;
    fallbackVideoID = $response.body.slice(valueStart, trimmedEnd);
  }
  // 推荐信息流
  if (obj?.data?.length > 0) {
    compactInPlace(obj.data, (i) => {
      if (i.type === "market_card" && i.fields?.header?.url && i.fields.body?.video?.id) {
        let videoID = getUrlParamValue(i.fields.header.url, "videoID");
        if (videoID && i.fields.body.video.id !== videoID) {
          setZhihuValue(i.fields.body.video, "id", videoID);
        }
      } else if (i.type === "common_card") {
        if (i.extra?.type === "drama") {
          // 直播内容
          return false;
        } else if (i.extra?.type === "zvideo") {
          // 推广视频
          let videoUrl = i.common_card.feed_content.video.customized_page_url;
          let videoID = getUrlParamValue(videoUrl, "videoID");
          if (videoID && i.common_card.feed_content.video.id !== videoID) {
            setZhihuValue(i.common_card.feed_content.video, "id", videoID);
          }
        } else if (i.common_card?.feed_content?.video?.id) {
          if (fallbackVideoID !== undefined && i.common_card.feed_content.video.id !== fallbackVideoID) {
            setZhihuValue(i.common_card.feed_content.video, "id", fallbackVideoID);
          }
        } else if (i.common_card?.footline?.elements?.[0]?.text?.panel_text?.includes("广告")) {
          return false;
        } else if (i.common_card?.feed_content?.source_line?.elements?.[1]?.text?.panel_text?.includes("盐选")) {
          return false;
        } else if (i?.promotion_extra) {
          // 营销信息
          return false;
        }
        return true;
      } else if (i.type?.includes("aggregation_card")) {
        // 横排卡片 知乎热榜
        return false;
      } else if (i.type === "feed_advert") {
        // 伪装成正常内容的卡片
        return false;
      }
      return true;
    }, (item, index) => { setZhihuValue(item, "offset", index + 1); });
  }
}

if (modified) $done({body: JSON.stringify(obj)});
else $done({});



function getUrlParamValue(url, queryName) {
  if (typeof url !== "string") return undefined;
  const question = url.indexOf("?");
  if (question < 0) return undefined;
  const queryStart = question + 1;
  const hash = url.indexOf("#", queryStart);
  const queryEnd = hash < 0 ? url.length : hash;
  let value;
  let cursor = queryStart;
  while (cursor <= queryEnd) {
    const ampersand = url.indexOf("&", cursor);
    const partEnd = ampersand < 0 || ampersand > queryEnd ? queryEnd : ampersand;
    const equal = url.indexOf("=", cursor);
    const hasEquals = equal >= cursor && equal < partEnd;
    const keyEnd = hasEquals ? equal : partEnd;
    if (url.slice(cursor, keyEnd) === queryName) {
      value = hasEquals ? url.slice(equal + 1, partEnd) : undefined;
    }
    if (partEnd === queryEnd) break;
    cursor = partEnd + 1;
  }
  return value;
}
}
}
