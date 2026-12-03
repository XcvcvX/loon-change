// loon-change: Amap R-Store local fast path; upstream zirawell/R-Store@7fced120a241ee34f17a5a4ab3ce67eeb950b60a
/********************************
Amap Remove Ads - Version 1.0
Checkout Source - https://raw.githubusercontent.com/RuCu6/QuanX/main/Scripts/amap.js
Please note that you may need to reinstall app for script to work.

QuantumultX rewrite link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/QuanX/Adblock/App/G/高德地图/rewrite/amap.conf

Surge module link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/App/G/高德地图/amap.sgmodule
********************************/

const url = $request.url;
if (!$response.body) {
  $done({});
} else {
// loon-change: Amap cached route dispatch v1
const isAmapRoute01 = url.includes("/aos/perception/publicTravel/beforeNavi");
const isAmapRoute02 = url.includes("/bus/plan/integrate");
const isAmapRoute03 = url.includes("/c3frontend/af-hotel/page/main");
const isAmapRoute04 = url.includes("/c3frontend/af-launch/page/main");
const isAmapRoute05 = url.includes("/c3frontend/af-nearby/nearby");
const isAmapRoute06 = url.includes("/perception/drive/routeInfo");
const isAmapRoute07 = url.includes("/perception/drive/routePlan");
const isAmapRoute08 = url.includes("/shield/search/common/coupon/info");
const isAmapRoute09 = url.includes("/shield/search/poi/detail");
const isAmapRoute10 = url.includes("/shield/search_business/process/marketingOperationStructured");
const isAmapRoute11 = url.includes("/shield/search_poi/homepage");
const isAmapRoute12 = url.includes("/shield/search_poi/search/sp");
const isAmapRoute13 = url.includes("/shield/search_poi/mps");
const isAmapRoute14 = url.includes("/shield/search_poi/sug");
const isAmapRoute15 = url.includes("/shield/search_poi/tips_operation_location");
const isAmapRoute16 = url.includes("/faas/amap-navigation/card-service-plan-home");
const isAmapRoute17 = url.includes("/faas/amap-navigation/main-page");
const isAmapRoute18 = url.includes("/shield/frogserver/aocs/updatable/1");
const isAmapRoute19 = url.includes("/shield/dsp/profile/index/nodefaasv");
const isAmapRoute20 = url.includes("/shield/search/nearbyrec_smart");
const isAmapRoute21 = url.includes("/boss/car/order/content_info");
const isAmapRoute22 = url.includes("/boss/order_web/friendly_information");
const isAmapRoute23 = url.includes("/promotion-web/resource");
const isAmapRoute24 = url.includes("/sharedtrip/taxi/order_detail_car_tips");
const isAmapRoute25 = url.includes("/shield/search_bff/hotword");
const isAmapRoute26 = url.includes("/valueadded/alimama/splash_screen");
const isAmapRoute27 = url.includes("/shield/dsp/profile/index/nodefaasv3");
const isAmapRoute28 = url.includes("/shield/frogserver/aocs/updatable/");
// loon-change: Amap R-Store supported-route guard v1
const shouldProcess =
  isAmapRoute01 ||
  isAmapRoute02 ||
  isAmapRoute03 ||
  isAmapRoute04 ||
  isAmapRoute05 ||
  isAmapRoute06 ||
  isAmapRoute07 ||
  isAmapRoute08 ||
  isAmapRoute09 ||
  isAmapRoute10 ||
  isAmapRoute11 ||
  isAmapRoute12 ||
  isAmapRoute13 ||
  isAmapRoute14 ||
  isAmapRoute15 ||
  isAmapRoute16 ||
  isAmapRoute17 ||
  isAmapRoute18 ||
  isAmapRoute19 ||
  isAmapRoute20 ||
  isAmapRoute21 ||
  isAmapRoute22 ||
  isAmapRoute23 ||
  isAmapRoute24 ||
  isAmapRoute25 ||
  isAmapRoute26 ||
  isAmapRoute27 ||
  isAmapRoute28;
if (!shouldProcess) {
  $done({});
} else {
// loon-change: Amap deferred supported-route helpers v1
// loon-change: Amap mutation-aware lazy serialization v1
let modified = false;
// loon-change: Amap empty-object first-key comparison fast path v1
function sameValue(current, next, nextIsEmptyObject = false) {
  if (Object.is(current, next)) return true;
  if (Array.isArray(next)) return Array.isArray(current) && current.length === next.length && next.length === 0;
  if (!next || typeof next !== "object" || !current || typeof current !== "object" || Array.isArray(current)) return false;
  if (nextIsEmptyObject) {
    for (const key in current) {
      if (Object.prototype.hasOwnProperty.call(current, key)) return false;
    }
    return true;
  }
  let count = 0;
  for (const key in next) {
    if (!Object.prototype.hasOwnProperty.call(next, key)) continue;
    count++;
    if (!Object.prototype.hasOwnProperty.call(current, key) || !Object.is(current[key], next[key])) return false;
  }
  for (const key in current) {
    if (Object.prototype.hasOwnProperty.call(current, key)) count--;
  }
  return count === 0;
}
function setIfDifferent(target, key, value, nextIsEmptyObject = false) {
  if (sameValue(target[key], value, nextIsEmptyObject)) return false;
  target[key] = value;
  modified = true;
  return true;
}
function deleteIfPresent(target, key) {
  if (!Object.prototype.hasOwnProperty.call(target, key)) return false;
  delete target[key];
  modified = true;
  return true;
}

// loon-change: Amap route-local static filter arrays v1

// loon-change: Amap scalar membership hot loops v1
// loon-change: Amap shared dynamic ad matcher v1
const AMAP_AD_DYNAMIC_ID = /ads-\d+/;

// loon-change: Amap specialized in-place compaction v1
function compactInPlace(items, mode) {
  const length = items.length;
  let write = 0;

  if (mode === "withoutSchema") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (!item || !Object.prototype.hasOwnProperty.call(item, "schema")) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "homeCards") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "ContinueNavigationCard" || key === "FrequentLocation" || key === "LoginCard") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "findCar") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.dataKey === "FindCarVirtualCard") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "dynamicAds") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (!AMAP_AD_DYNAMIC_ID.test(item?.dynamic_id_s)) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "nonMusic") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item?.biz_type !== "music") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrder") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const key = item?.dataKey;
      if (key === "MyOrderCard" || key === "MineNewFootprintCard" || key === "MineNewBEntranceCardV4") {
        if (key === "MineNewBEntranceCardV4") {
          // loon-change: Amap nodefaasv3 single-pass profile cleanup v1
          // loon-change: Amap nodefaasv3 merged profile cleanup v1
          const content = item.content;
          const entranceList1 = content?.entranceList_1;
          if (Array.isArray(entranceList1)) {
            compactInPlace(entranceList1, "myOrderEntrance1");
          }
          const entranceList2 = content?.entranceList_2;
          if (Array.isArray(entranceList2)) {
            compactInPlace(entranceList2, "myOrderEntrance2");
          }
        }
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance1") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const id = item?.id;
      if (id === 7 || id === 8 || id === 10 || id === 17) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "myOrderEntrance2") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const id = item?.id;
      if (id === 1 || id === 32 || id === 9 || id === 14) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "nearbyModules") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item === "head" || item === "search_hot_words" || item === "feed_rec") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "searchContent") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const itemType = item?.item_type;
      if (itemType !== "brandAdCard" && itemType !== "toplist_al") {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "suggestions") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const tip = item?.tip;
      // loon-change: Amap suggestion scalar property cache v1
      const datatypeSpec = tip?.datatype_spec;
      const resultType = tip?.result_type;
      const taskTag = tip?.task_tag;
      if (
        datatypeSpec !== "12" &&
        resultType !== "ad" &&
        resultType !== "poi_ad" &&
        resultType !== "toplist" &&
        taskTag !== "ad" &&
        taskTag !== "exct_query_sug_merge_theme" &&
        taskTag !== "query_sug_merge_theme" &&
        taskTag !== "sp"
      ) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "citySuggestions") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const tip = item?.tip;
      // loon-change: Amap suggestion scalar property cache v1
      const datatypeSpec = tip?.datatype_spec;
      const resultType = tip?.result_type;
      if (
        datatypeSpec !== "12" &&
        resultType !== "ad" &&
        resultType !== "poi_ad"
      ) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else {
    return false;
  }

  if (write !== length) {
    items.length = write;
    modified = true;
    return true;
  }
  return false;
}
let obj = JSON.parse($response.body);

if (isAmapRoute01) {
  if (obj?.data?.common_data?.bus_plan_bottom_event?.data?.length > 0) {
    // 公交出行 底部卡路里数值
    setIfDifferent(obj.data.common_data.bus_plan_bottom_event, "data", []);
  }
  // loon-change: Amap beforeNavi bottom-tip cleanup v1
  if (obj?.data?.common_data?.bus_plan_bottom_tips?.data?.length > 0) {
    setIfDifferent(obj.data.common_data.bus_plan_bottom_tips, "data", []);
  }
  if (obj?.data?.common_data?.bus_plan_segment_event?.data?.length > 0) {
    // 公交出行 中转站 卡路里数值
    setIfDifferent(obj.data.common_data.bus_plan_segment_event, "data", []);
  }
  // 导航选择路线页面 左上角动图
  if (obj?.data?.front_end?.assistant?.length > 0) {
    setIfDifferent(obj.data.front_end, "assistant", []);
  }
} else if (isAmapRoute21) {
  // 打车页面
  if (obj?.data?.lubanData?.skin?.dataList?.length > 0) {
    // oss营销皮肤
    setIfDifferent(obj.data.lubanData.skin, "dataList", []);
  }
} else if (isAmapRoute22) {
  // 打车页面
  const items = ["banners", "carouselTips", "integratedBanners", "integratedTips", "skins", "skinAndTips", "tips"];
  if (obj?.data?.["105"]) {
    for (let i of items) {
      deleteIfPresent(obj.data["105"], i);
    }
  }
} else if (isAmapRoute02) {
  // 公交列表
  if (obj?.data?.banner_lists?.data?.length > 0) {
    // 公交列表 顶部滚动横图
    setIfDifferent(obj.data.banner_lists, "data", []);
  }
  if (obj?.data?.banner_lists?.tips?.length > 0) {
    setIfDifferent(obj.data.banner_lists, "tips", []);
  }
  if (obj?.data?.mixed_plans?.data?.taxiPlans?.length > 0) {
    // 公交列表 推广打车出行
    setIfDifferent(obj.data.mixed_plans.data, "taxiPlans", []);
  }
} else if (isAmapRoute03) {
  // 酒店/民宿 景区门票 火车/飞机
  if (obj?.data?.modules?.CouponPortalCard) {
    // 横幅推广
    deleteIfPresent(obj.data.modules, "CouponPortalCard");
  }
  if (obj?.data?.modules?.CouponWidget) {
    // 右下角活动悬浮窗
    deleteIfPresent(obj.data.modules, "CouponWidget");
  }
  if (obj?.data?.modules?.recommended_list) {
    // 高德建议
    deleteIfPresent(obj.data.modules, "recommended_list");
  }
  if (obj?.data?.modules?.user_filter_card) {
    const items = [
      "banner", // 大横幅
      "bannerList", // 滚动横幅推广
      "service_data", // 全网比价 退订便捷 入住保障 资质规则
      "sug_items_data" // 高德建议
    ];
    if (obj?.data?.modules?.user_filter_card?.data) {
      for (let i of items) {
        deleteIfPresent(obj.data.modules.user_filter_card.data, i);
      }
      if (obj?.data?.modules?.user_filter_card?.data?.search_button_data?.rightbgText) {
        // 查询按钮右上角角标
        deleteIfPresent(obj.data.modules.user_filter_card.data.search_button_data, "rightbgText");
      }
    }
  }
} else if (isAmapRoute04) {
  // 步行导航结束推广卡片
  if (obj?.data?.modules?.C1EndNaviEngine?.data) {
    setIfDifferent(obj.data.modules.C1EndNaviEngine, "data", {}, true);
  }
} else if (isAmapRoute05) {
  // loon-change: Amap af-nearby promotion cleanup v1
  if (obj?.data?.modules?.banner) {
    setIfDifferent(obj.data.modules, "banner", {}, true);
  }
  if (obj?.data?.modules?.contentPoster) {
    setIfDifferent(obj.data.modules, "contentPoster", {}, true);
  }
} else if (isAmapRoute16) {
  // 路线规划页
  if (obj?.data?.children?.length > 0) {
    // 有schema参数的为推广
    compactInPlace(obj.data.children, "withoutSchema");
  }
} else if (isAmapRoute17) {
  // 首页底部卡片
  if (obj?.data?.cardList?.length > 0) {
    compactInPlace(obj.data.cardList, "homeCards");
  }
  if (obj?.data?.mapBizList?.length > 0) {
    compactInPlace(obj.data.mapBizList, "findCar");
  }
} else if (isAmapRoute06) {
  // 导航详情页
  // loon-change: Amap routeInfo cached nested references v1
  const routeInfoData = obj?.data;
  const routeInfoFrontEnd = routeInfoData?.front_end;
  const routeInfoEvents = routeInfoData?.tbt?.event;
  const routeInfoGuideTips = routeInfoFrontEnd?.guide_tips;
  const routeInfoDownloads = routeInfoFrontEnd?.download;
  if (routeInfoEvents?.length > 0) {
    compactInPlace(routeInfoEvents, "dynamicAds");
  }
  if (routeInfoFrontEnd) {
    if (routeInfoGuideTips?.length > 0) {
      // 音乐底栏
      compactInPlace(routeInfoGuideTips, "nonMusic");
    }
    if (routeInfoFrontEnd?.assistant) {
      // 助手皮肤
      deleteIfPresent(routeInfoFrontEnd, "assistant");
    }
    if (routeInfoDownloads?.length > 0) {
      // 导航插播语音广告
      compactInPlace(routeInfoDownloads, "dynamicAds");
    }
  }
} else if (isAmapRoute07) {
  // 路线规划页
  // loon-change: Amap routePlan cached nested references v1
  const routePlanData = obj?.data;
  const routePlanFrontEnd = routePlanData?.front_end;
  const routePlanEvents = routePlanData?.tbt?.event;
  const routePlanDownloads = routePlanFrontEnd?.download;
  const items = [
    "assistant", // 左上角悬浮动图
    "global_guide_data",
    "route_search",
    "start_button_tips" // 开始导航 悬浮提示 全国车道级
  ];
  if (routePlanFrontEnd) {
    for (let i of items) {
      deleteIfPresent(routePlanFrontEnd, i);
    }
  }
  if (routePlanEvents?.length > 0) {
    // 导航插播语音广告
    compactInPlace(routePlanEvents, "dynamicAds");
  }
  if (routePlanDownloads?.length > 0) {
    // 导航插播语音广告
    compactInPlace(routePlanDownloads, "dynamicAds");
  }
} else if (isAmapRoute23) {
  // 打车页面
  const items = [
    "alpha", // 出行优惠套餐
    "banner",
    "bravo", // 第三方推广 喜马拉雅月卡
    "bubble",
    "charlie", // 横版推广 单单立减 领专属优惠 体验问卷
    "icon",
    "other",
    "popup",
    "push", // 顶部通知 发单立享优惠
    "tips"
  ];
  if (obj?.data) {
    for (let i of items) {
      deleteIfPresent(obj.data, i);
    }
  }
} else if (isAmapRoute24) {
  // 打车页
  if (obj.data?.carTips?.data?.popupInfo) {
    deleteIfPresent(obj.data.carTips.data, "popupInfo");
  }
} else if (isAmapRoute27) {
  // 我的页面
  // loon-change: Amap nodefaasv3 profile card-list reference cache v1
  const profileCards = obj?.data?.cardList;
  if (profileCards != null) {
    compactInPlace(profileCards, "myOrder");
  }
  if (obj?.data?.wallet) {
    deleteIfPresent(obj.data, "wallet");
  }
  if (obj?.data?.tipData) {
    deleteIfPresent(obj.data, "tipData");
  }
  // 足迹
  // if (obj.data.footPrintV2) {
  //   delete obj.data.footPrintV2;
  // }
  // 成就勋章 lv1见习达人
  if (obj?.data?.memberInfo) {
    deleteIfPresent(obj.data, "memberInfo");
  }
  if (obj?.data?.topMixedCard) {
    // 顶部足迹、贡献卡片
    deleteIfPresent(obj.data, "topMixedCard");
  }
} else if (isAmapRoute28) {
  // 整体图层
  const items = [
    "Naviendpage_Searchwords",
    "SplashScreenControl",
    "TipsTaxiButton", // 选路线页面 打车图标
    "amapCoin",
    "favorites_info", // 收藏夹顶部横图推广
    "feedback_banner", // 店主专属通道
    "footprint", // 足迹
    "his_input_tip",
    "home_business_position_config", // 首页右上角动图
    "hotel_activity",
    "hotel_fillin_opt",
    "hotel_loop",
    // "hotel_portal", // 附近-酒店-页面布局
    "hotel_tipsicon",
    "hotsaleConfig", // 酒店限时抢购
    "landing_page_info", // 发现吃喝玩乐好去处
    "map_weather_switch", // 天气
    "maplayers", // 赏花地图
    "navi_end", // 导航结束 领油滴
    "nearby_business_popup",
    "nearby_map_entry_guide",
    "nearby_map_pull_down_guide",
    "operation_layer", // 首页右上角图层
    "poi_rec",
    "preword",
    "route_banner", // 搜索路线 免费抽机票
    "routeresult_banner",
    "search_homepage",
    "search_keyword",
    "search_moni",
    "search_perf",
    "search_poi_recommend",
    "search_service_adcode",
    "search_word",
    "sportsGroupConfig",
    "sportsHealthConfig",
    "sportsHomeConfig",
    "sportsRouteConfig",
    "sportsTaskConfig",
    "sports_walk",
    "small_biz_b2b_kb", // 入驻高德
    "small_biz_case", // 推广
    "small_biz_fun",
    "small_biz_index",
    "small_biz_news",
    "splashscreen",
    "splashview_config",
    "sur_bar", // 十一特惠
    "taxi_activity", // 打车活动
    "testflight_adiu",
    "tf_remind", // tf测试版
    "tips_bar_black_list",
    "vip"
  ];
  if (obj?.data) {
    for (let i of items) {
      if (obj?.data?.[i]) {
        setIfDifferent(obj.data, i, {status: 1, version: "", value: ""});
      }
    }
  }
} else if (isAmapRoute08) {
  if (obj?.data) {
    setIfDifferent(obj, "data", {}, true);
  }
} else if (isAmapRoute20) {
  // 附近页面
  if (Array.isArray(obj?.data?.modules) && obj.data.modules.length > 0) {
    compactInPlace(obj.data.modules, "nearbyModules");
  }
} else if (isAmapRoute09) {
  // 搜索结果 模块详情
  const items = [
    "CouponBanner", // 高德红包
    // "anchor",
    "adv_compliance_info", // 服务提供方
    "adv_gift",
    // "base_info",
    "bigListBizRec", // 周边景点推荐 三张景点大图
    "bottomDescription", // 底部描述 高德酒店 全网比价
    // "brand_introduction",
    "brand_shop_bar",
    // "brand_story",
    "checkIn",
    "check_in", // 足迹打卡
    "cityCardFeed", // 景点卡片
    // "cityPhoto", // 城市照片
    "city_discount", // 专业老师在线答疑
    "claim", // 立即认领 管理店铺
    "co_branded_card",
    "collector_guide", // 游玩的图文指南
    "common_coupon_bar", // 领券条幅 新客专享 省钱卡
    "common_coupon_card", // 优惠券卡片
    // "companyInfo", // 简介
    "comprehensiveEditEntrance", // 编辑地点信息
    // "consultancy",
    "contributor", // 地点贡献
    // "coupon_allowance",
    // "coupon_entrance",
    "cpt_service_shop", //买卖二手房
    // "craftsman_entry",
    // "crowd_index", // 人流量情况
    "dayTripList", // 热门一日游
    // "detailFeedCommodity",
    // "detail_bottom_shop_service",
    "discount_commodity", // 优惠团购
    "divergentRecommendModule", // 你可能还喜欢
    // "evaluate", // 高德出行评分
    // "events",
    "everyOneToSee", // 大家还在看
    "feedback", // 问题反馈
    "first_surround_estate_tab", // 周边小区
    // "floor_guide_second", // 楼层导览
    // "footer_logo",
    // "foreclosurehouse",
    // "gallery_info", // 现场照片
    // "ggc_entry",
    // "hkfMiniPortal", // 订票页面 飞机 火车 汽车
    "horizontalGoodsShelf",
    "hotPlay", // 热门玩法
    "hot_new_house_estate",
    "hot_shop",
    "hotelCoupon",
    "hotelList", // 热门酒店
    "hotelMustRead", // 订房必读
    // "hotelRooms", // 酒店所有房间
    // "hourHotelRooms", // 钟点房
    "houseList",
    "houseOfficeBrandIntroduction",
    "houseOfficeInfo",
    "houseOfficeNotice",
    "houseOfficeService",
    "house_apart_info",
    "house_buying_agent",
    "house_coupon",
    "house_cp_clues",
    "house_cpt_coupon",
    "house_cpt_grab",
    "house_price",
    "house_rent_sale_agency",
    // "human_traffic", // 人流量情况 有统计图
    "image_banner",
    "kaMarketingCampaign", // 附近品牌动态
    "kaProductMixServiceShelf", // 骑手送药上门
    "ka_not_enter", // 移动办卡 套餐服务
    "legSameIndustryRecEntrance", // 全城最热景点推荐
    "legal_document", // 房源法律信息
    "listBizRec_1",
    "listBizRec_2", // 周边餐饮
    "matrix_banner", // 高德车服
    "merchantSettlement", // 商家店铺管理
    "membership", // 高德菲住卡 会员项目
    "mini_hook_shelf", // 购票迷你模块
    "movie_info", // 优惠购票 景点宣传片
    "multi_page_anchor", // 二级导航菜单 门票 评论 推荐
    // "navbarMore", // 右上角三点
    "nearbyGoodCar", // 附近热门新车
    "nearbyRecommendModule", // 周边推荐
    "nearby_house",
    "nearby_new_house_estate",
    "nearby_office_estate",
    "nearby_old_sell_estate",
    "nearby_play_rec", // 附近玩乐项目
    "newGuest", // 新客专享
    "newRelatedRecommends", // 探索周边
    "new_operation_banner", // 精选活动 高德的推广
    "newsellhouse",
    // "normal_nav_bar", // 右上角图标 客服 反馈
    // "notification",
    "officerenthouse",
    "officesellhouse",
    "official_account", // 其他平台官方账号
    "oldsellhouse",
    // "opentime", // 营业时间
    "operation_banner", // 横版图片推广
    "operator_card",
    "packageShelf", // 附近酒景推荐
    "parentBizRec",
    "parentPoiRecEntrance", // 所在商圈
    "platformCustomerCommonModule", // 众安保险赔付
    "platformCustomerComplianceInfo", // 保险公司信息
    "poiDetailWaterFeed", // 附近景点瀑布流 新
    "poiDetailWaterFeedTitle", // 更多人气好去处 新
    "poster_banner",
    // "poi_intercept",
    "portal_entrance", // 高德旅游版块 引流到旅游频道
    // "question_answer_card", // 问问 地点附近的热门问题
    "quickLink", // 地点详情页图标 酒店 景点 热榜
    "relatedRecommends", // 附近同类型酒店
    // "realtorRealStep",
    "renthouse",
    "rentsaleagencyv2",
    "rentsaleagencyv3",
    "rentsalehouse",
    "residentialOwners", // 小区业主
    "reviews", // 用户评价
    // "roomSelect", // 选择订房日期 悬浮菜单
    "sameIndustryRecommendModule",
    "sameIndustry2RecommendModule",
    // "same_price_new_estate",
    "scenic_coupon", // 优惠券过期提示
    "scenic_filter", // 购票悬浮菜单 可定明日 随时退
    // "scenic_guide",
    // "scenic_helper", // 景区助手 开放时间 旺季 淡季
    // "scenic_knowledge",
    "scenic_lifeservices", // 吃住购娱 餐厅 购物
    "scenic_mustplay", // 必游景点 四张景点大图
    // "scenic_parking",
    "scenic_play_guide", // 景区攻略 游玩攻略 交通攻略
    "scenic_recommend", // 景点建议
    // "scenic_route",
    // "scenic_route_intelligent", // 推荐游玩线路
    // "scenic_service",
    // "scenic_ski", // 滑雪攻略 雪道数量 设施及服务
    // "scenic_story",
    // "scenic_ticket", // 购票
    // "scenic_ticket_activity", // 购票活动
    "scenic_voice", // 语音讲解 付费的项目
    "searchPlaMap", // 周边推荐
    "second_surround_estate_tab", // 周边房产
    "service_shop", // 中介门店
    // "shop_news",
    "smallListBizRec", // 周边热门酒店
    "smallOrListBizRec",
    "surroundHouseTab", //周边房源
    "surroundOldSellHouse", // 同城二手房
    "surroundRentHouse", // 附近租房
    "surround_facility",
    "surround_facility_new",
    "surround_house_tab",
    "surround_oldsellhouse",
    "surround_renthouse",
    "surround_rentoffice",
    "surround_selloffice",
    "thirdparty_info", // 第三方信息
    // "traffic", // 交通出行 地铁站 公交站 停车场
    "travelGuideRec", // 人气景点 路线 购票
    "uploadBar",
    "upload_bar", // 上传照片
    "verification", // 商家已入驻
    // "video",
    "waistRecEntrance", // 更多人气好去处
    "waterFallFeed", // 附近景点瀑布流
    "waterFallFeedTitle" // 更多人气好去处
  ];
  if (obj?.data?.modules) {
    for (let i of items) {
      deleteIfPresent(obj.data.modules, i);
    }
  }
} else if (isAmapRoute25) {
  // 搜索框 热榜logo
  if (obj?.data?.headerHotWord?.length > 0) {
    setIfDifferent(obj.data, "headerHotWord", []);
  }
  // loon-change: Amap hotWordWithIcon cleanup v1
  if (obj?.data?.hotWordWithIcon?.length > 0) {
    setIfDifferent(obj.data, "hotWordWithIcon", []);
  }
} else if (isAmapRoute10) {
  // 详情页 顶部优惠横幅
  if (obj?.data?.tipsOperationLocation) {
    deleteIfPresent(obj.data, "tipsOperationLocation");
  }
  if (obj?.data?.resourcePlacement) {
    deleteIfPresent(obj.data, "resourcePlacement");
  }
} else if (isAmapRoute11) {
  // 首页 搜索框历史记录 推广标签
  if (obj?.history_tags) {
    deleteIfPresent(obj, "history_tags");
  }
} else if (isAmapRoute12 || isAmapRoute13) {
  if (obj?.data?.list_data) {
    let list = obj.data.list_data.content[0];
    // 详情页 底部 房产推广
    if (list?.hookInfo) {
      let hookData = list.hookInfo.data;
      if (hookData?.header) {
        deleteIfPresent(hookData, "header");
      }
      if (hookData?.house_info) {
        deleteIfPresent(hookData, "house_info");
      }
    }
    // 详情页 底部 订酒店
    if (list?.map_bottom_bar?.hotel) {
      deleteIfPresent(list.map_bottom_bar, "hotel");
    }
    if (list?.poi?.item_info?.tips_bottombar_button?.hotel) {
      deleteIfPresent(list.poi.item_info.tips_bottombar_button, "hotel");
    }
    // 地图优惠推广
    if (list?.map?.main_point) {
      deleteIfPresent(list.map, "main_point");
    }
    if (list?.tips_operation_info) {
      deleteIfPresent(list, "tips_operation_info");
    }
    if (list?.bottom?.bottombar_button?.hotel) {
      deleteIfPresent(list.bottom.bottombar_button, "hotel");
    }
    // 搜索页 顶部卡片
    if (list?.card?.card_id === "SearchCardBrand" && list?.item_type === "brandAdCard") {
      deleteIfPresent(list, "card");
    }
    if (list?.card?.card_id === "NearbyGroupBuy" && list?.item_type === "toplist") {
      deleteIfPresent(list, "card");
    }
    if (list?.card?.card_id === "ImageBanner" && list?.item_type === "ImageBanner") {
      deleteIfPresent(list, "card");
    }
  } else if (obj?.data?.district?.poi_list) {
    // 搜索列表详情页
    let poi = obj.data.district.poi_list[0];
    // 订票横幅
    if (poi?.transportation) {
      deleteIfPresent(poi, "transportation");
    }
    // 景点门票 酒店特惠 特色美食 休闲玩乐
    if (poi?.feed_rec_tab) {
      deleteIfPresent(poi, "feed_rec_tab");
    }
  } else if (obj?.data?.modules) {
    if (obj?.data?.modules?.not_parse_result?.data?.list_data) {
      let list = obj.data.modules.not_parse_result.data.list_data.content[0];
      // 详情页 底部 房产推广
      if (list?.hookInfo) {
        let hookData = list.hookInfo.data;
        if (hookData?.header) {
          deleteIfPresent(hookData, "header");
        }
        if (hookData?.house_info) {
          deleteIfPresent(hookData, "house_info");
        }
      }
      // 详情页 底部 订酒店
      if (list?.map_bottom_bar?.hotel) {
        deleteIfPresent(list.map_bottom_bar, "hotel");
      }
      if (list?.poi?.item_info?.tips_bottombar_button?.hotel) {
        deleteIfPresent(list.poi.item_info.tips_bottombar_button, "hotel");
      }
      // 地图优惠推广
      if (list?.map?.main_point) {
        deleteIfPresent(list.map, "main_point");
      }
      // 左上角动图推广
      if (list?.tips_operation_info) {
        deleteIfPresent(list, "tips_operation_info");
      }
      if (list?.bottom?.bottombar_button?.hotel) {
        deleteIfPresent(list.bottom.bottombar_button, "hotel");
      }
    }
    if (obj?.data?.modules?.list_data?.data) {
      // 搜索列表
      let list = obj.data.modules.list_data.data;
      if (list?.content?.length > 0) {
        // brandAdCard广告卡片 toplist_al人气榜单 高德指南
        compactInPlace(list.content, "searchContent");
      }
    }
  }
} else // loon-change: Amap cached suggestion tip access v1
if (isAmapRoute14) {
  // loon-change: Amap suggestion list reference and length cache v1
  const tipList = obj?.tip_list;
  if (Array.isArray(tipList) && tipList.length > 0) {
    compactInPlace(tipList, "suggestions");
  } else {
    const cityList = obj?.city_list;
    if (Array.isArray(cityList)) {
      const cityListLength = cityList.length;
      for (let cityIndex = 0; cityIndex < cityListLength; cityIndex++) {
        const city = cityList[cityIndex];
        const cityTips = city?.tip_list;
        if (Array.isArray(cityTips) && cityTips.length > 0) {
          compactInPlace(cityTips, "citySuggestions");
        }
      }
    }
  }
} else if (isAmapRoute15) {
  // 搜索页面 底部结果上方窄横幅
  if (obj?.data?.coupon) {
    deleteIfPresent(obj.data, "coupon");
  }
  const items = [
    "belt",
    "common_float_bar",
    "common_image_banner",
    "coupon_discount_float_bar",
    "coupon_float_bar",
    "discount_coupon",
    "image_cover_bar",
    "mood_coupon_banner",
    "operation_brand",
    "promotion_wrap_card",
    "tips_top_banner"
  ];
  if (obj?.data?.modules) {
    for (let i of items) {
      deleteIfPresent(obj.data.modules, i);
    }
  }
} else if (isAmapRoute26) {
  // 开屏广告
  // loon-change: Amap splash creative nested reference cache v1
  const splashAds = obj?.data?.ad;
  if (splashAds?.length > 0) {
    for (let item of splashAds) {
      const setting = item.set.setting;
      setIfDifferent(setting, "display_time", 0);
      const creative = item.creative[0];
      setIfDifferent(creative, "start_time", 3818332800); // Unix 时间戳 2090-12-31 00:00:00
      setIfDifferent(creative, "end_time", 3818419199); // Unix 时间戳 2090-12-31 23:59:59
    }
  }
}

$done(modified ? {body: JSON.stringify(obj)} : {});
}
}
