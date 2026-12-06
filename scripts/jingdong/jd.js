/********************************
Jingdong Remove Ads - Version 1.0
Please note that you may need to reinstall app for script to work.

QuantumultX rewrite link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/QuanX/Adblock/App/J/京东/rewrite/jd.conf

Surge module link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/App/J/京东/jd.sgmodule
********************************/

// loon-change: Jingdong in-place response compaction and lazy serialization v1; upstream zirawell/R-Store@069786488c64265db1aac0793d39b92ecb31f216
(function () {
  const url = ($request && $request.url) || "";
  const body = $response && $response.body;
  const argument = typeof $argument !== "undefined" ? $argument : null;
  const welcomeExtraEnabled = Boolean(
    argument && typeof argument === "object" && argument.jkds_enable === true
  );

  // loon-change: Jingdong single-pass route classification v1
  const route =
    url.includes("functionId=start") ? "start" :
    url.includes("functionId=welcomeHome") ? "welcomeHome" :
    url.includes("functionId=readCustomSurfaceList") ? "readCustomSurfaceList" :
    url.includes("functionId=deliverLayer") ? "deliverLayer" :
    url.includes("functionId=orderTrackBusiness") ? "orderTrackBusiness" :
    url.includes("functionId=getTabHomeInfo") ? "getTabHomeInfo" :
    url.includes("functionId=myOrderInfo") ? "myOrderInfo" :
    url.includes("functionId=personinfoBusiness") ? "personinfoBusiness" : "";
  const shouldProcess = route !== "";
  if (!shouldProcess || typeof body !== "string" || !body) {
    $done({});
    return;
  }

  let obj;
  try {
    obj = JSON.parse(body);
  } catch (_) {
    $done({});
    return;
  }
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    $done({});
    return;
  }

  let modified = false;


  let compactJdInPlace;
  if (
    route === "welcomeHome" ||
    route === "readCustomSurfaceList" ||
    route === "deliverLayer" ||
    route === "orderTrackBusiness" ||
    route === "myOrderInfo"
  ) {
    // loon-change: Jingdong route-scoped compaction helper v1
    // Dispatch once per array, then walk by index without per-item predicate callbacks.
    compactJdInPlace = function compactJdInPlace(items, mode, welcomeExtraEnabled) {
      if (!Array.isArray(items)) return items;
      const length = items.length;
      let write = 0;
      if (mode === "welcome") {
        for (let read = 0; read < length; read++) {
          const item = items[read];
          const type = item && item.type;
          const included = type === "topTab" || type === "searchC" || type === "dynamicIcon" ||
            type === "locPermission" || type === "login" || type === "hybrid" || type === "recommend";
          const extraExcluded = type === "bottomXview" || type === "float" || type === "photoCeiling" ||
            type === "ruleFloat" || type === "searchIcon" || type === "topRotate" || type === "tabBarAtmosphere";
          if (included && (!welcomeExtraEnabled || !extraExcluded)) {
            if (write !== read) items[write] = item;
            write++;
          }
        }
      } else if (mode === "custom") {
        for (let read = 0; read < length; read++) {
          const item = items[read];
          const name = item && item.functionId;
          if (name === "index" || name === "messagenew" || name === "cart" || name === "home") {
            if (write !== read) items[write] = item;
            write++;
          }
        }
      } else if (mode === "delivery") {
        for (let read = 0; read < length; read++) {
          const item = items[read];
          const id = item && item.mId;
          if (id !== "banner" && id !== "jdDeliveryBanner") {
            if (write !== read) items[write] = item;
            write++;
          }
        }
      } else if (mode === "order") {
        // loon-change: Jingdong order-only service-list helper v1
        // loon-change: Jingdong array helper owns length checks v1
        const compactJdServiceList = function compactJdServiceList(items) {
          const length = items.length;
          let write = 0;
          for (let read = 0; read < length; read++) {
            const card = items[read];
            if (!(card && card.serviceTitle === "精选特惠")) {
              if (write !== read) items[write] = card;
              write++;
            }
          }
          if (write !== length) {
            items.length = write;
            modified = true;
          }
        };
        for (let read = 0; read < length; read++) {
          const floor = items[read];
          const id = floor && floor.mId;
          if (id === "bannerFloor" || id === "bpDynamicFloor" || id === "plusFloor") continue;
          if (id === "virtualServiceCenter") {
            const data = floor.data;
            const centers = data && data.virtualServiceCenters;
            if (Array.isArray(centers)) {
              const centerLength = centers.length;
              for (let centerIndex = 0; centerIndex < centerLength; centerIndex++) {
                const center = centers[centerIndex];
                const serviceList = center && center.serviceList;
                if (Array.isArray(serviceList)) compactJdServiceList(serviceList);
              }
            }
          } else if (id === "customerServiceFloor") {
            const data = floor.data;
            if (data && data.moreText) {
              deleteIfPresent(data, "moreIcon");
              deleteIfPresent(data, "moreIcon_dark");
              if (data.moreText !== " ") { data.moreText = " "; modified = true; }
            }
          }
          if (write !== read) items[write] = floor;
          write++;
        }
      } else return items;
      if (write !== length) {
        items.length = write;
        modified = true;
      }
      return items;
    };
  }

  function deleteIfPresent(target, key) {
    if (target && Object.prototype.hasOwnProperty.call(target, key)) {
      delete target[key];
      modified = true;
    }
  }

  // loon-change: Jingdong clear-array property single-read cache v1
  function clearArrayIfNeeded(target, key) {
    if (!target) return;
    const current = target[key];
    if (Array.isArray(current) && current.length > 0) {
      target[key] = [];
      modified = true;
    }
  }













// 开屏广告
if (route === "start") {
  // loon-change: Jingdong start splash property read cache v1
  const splashImages = obj?.images;
  if (splashImages?.length > 0) {
    obj.images = [];
    modified = true;
  }
  const showTimesDaily = obj?.showTimesDaily;
  if (showTimesDaily) {
    obj.showTimesDaily = 0;
    modified = true;
  }
} else if (route === "welcomeHome") {
  // 首页配置
  // 首页 图层列表
  compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);
  // 首页 下拉二楼
  clearArrayIfNeeded(obj, "webViewFloorList");
  // 首页 顶部右部推荐
  if (obj?.promotionTabs) {
    deleteIfPresent(obj, "promotionTabs");
  }
} else if (route === "readCustomSurfaceList") {
  const modeMap = obj.result && obj.result.modeMap;
  const darkNavigation = modeMap && modeMap.dark && modeMap.dark.navigationAll;
  compactJdInPlace(darkNavigation, "custom");
  const normalNavigation = modeMap && modeMap.normal && modeMap.normal.navigationAll;
  compactJdInPlace(normalNavigation, "custom");
} else if (route === "deliverLayer" || route === "orderTrackBusiness") {
  // 物流页面
  if (obj?.bannerInfo) {
    // 收货时寄快递享八折 享受条件苛刻 故移除
    deleteIfPresent(obj, "bannerInfo");
  }
  // 运费八折
  compactJdInPlace(obj.floors, "delivery");
} else if (route === "getTabHomeInfo") {
  // 新品页面
  if (obj?.result?.iconInfo) {
    // 新品页 悬浮动图
    deleteIfPresent(obj.result, "iconInfo");
  }
  if (obj?.result?.roofTop) {
    // 新品页 下拉二楼
    deleteIfPresent(obj.result, "roofTop");
  }
} else if (route === "myOrderInfo") {
  compactJdInPlace(obj.floors, "order");
} else if (route === "personinfoBusiness") {
  // loon-change: Jingdong personinfo route-scoped floor helpers v1
  const cleanFloorData = function cleanFloorData(floor, id) {
    if (!floor || !id) return;
  
    // loon-change: Jingdong lazy floor.data access v1
    if (id === "basefloorinfo") {
      const data = floor.data;
      deleteIfPresent(data, "commonPopup");
      deleteIfPresent(data, "commonPopup_dynamic");
      clearArrayIfNeeded(data, "commonTips");
      clearArrayIfNeeded(data, "commonWindows");
      deleteIfPresent(data, "floatLayer");
    } else if (id === "orderIdFloor") {
      const data = floor.data;
      // loon-change: Jingdong order comment-remind reference cache v1
      const commentRemindInfo = data && data.commentRemindInfo;
      const infos = commentRemindInfo && commentRemindInfo.infos;
      if (Array.isArray(infos) && infos.length > 0) {
        commentRemindInfo.infos = [];
        modified = true;
      }
    } else if (id === "userinfo") {
      deleteIfPresent(floor.data, "newPlusBlackCard");
    }
  };

  const processFloors = function processFloors(floors) {
    if (!Array.isArray(floors)) return floors;
    const length = floors.length;
    if (length === 0) return floors;
    let write = 0;
    for (let read = 0; read < length; read++) {
      const floor = floors[read];
      const id = floor && floor.mId;
      if (
        id === "bigSaleFloor" || id === "buyOften" || id === "newAttentionCard" ||
        id === "newBigSaleFloor" || id === "newStyleAttentionCard" ||
        id === "newsFloor" || id === "noticeFloor" || id === "recommendfloor"
      ) continue;
      cleanFloorData(floor, id);
      if (write !== read) floors[write] = floor;
      write++;
    }
    if (write !== length) {
      floors.length = write;
      modified = true;
    }
    return floors;
  };
  const personalFloors = obj?.floors;
  if (Array.isArray(personalFloors)) {
    obj.floors = processFloors(personalFloors);
  }
  const others = obj?.others;
  const othersFloors = others?.floors;
  if (Array.isArray(othersFloors)) {
    others.floors = processFloors(othersFloors);
  }
}

$done(modified ? { body: JSON.stringify(obj) } : {});
})();
