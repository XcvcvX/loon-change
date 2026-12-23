(function () {
  "use strict";

  var req = typeof $request === "object" && $request ? $request : {};
  var res = typeof $response === "object" && $response ? $response : null;
  var url = String(req.url || "");
  if (!res || typeof res.body !== "string" || !res.body) {
    $done({});
    return;
  }

  function enabled(key, fallback) {
    var args = typeof $argument === "object" && $argument ? $argument : {};
    var value = args[key];
    if (value === undefined || value === null || value === "") return fallback;
    if (value === false || value === 0) return false;
    var text = String(value).toLowerCase();
    return text !== "false" && text !== "0" && text !== "off" && text !== "no";
  }

  function decodeLuckinBase64(text) {
    var alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    var out = [], buffer = 0, bits = 0;
    text = String(text || "").replace(/\s/g, "").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    if (!text || text.length > 700000) return null;
    for (var i = 0; i < text.length; i++) {
      var value = alphabet.indexOf(text.charAt(i));
      if (value < 0) return null;
      buffer = (buffer << 6) | value;
      bits += 6;
      if (bits >= 8) {
        bits -= 8;
        out.push((buffer >> bits) & 255);
      }
    }
    return new Uint8Array(out);
  }

  function decodeLuckinEncryptedBody(text) {
    if (!/^https?:\/\/(?:capi|capisk|ecapi)\.lkcoffee\.com\/resource\//i.test(url) ||
        typeof $crypto === "undefined" || !$crypto.aes || text.length > 700000) return null;
    var cipher = decodeLuckinBase64(text);
    if (!cipher || !cipher.length || cipher.length % 16 !== 0) return null;
    try {
      var keyText = "dUFBKi7Hcs6JAetP";
      var key = new Uint8Array(keyText.length);
      for (var k = 0; k < keyText.length; k++) key[k] = keyText.charCodeAt(k);
      var plain = $crypto.aes.decrypt(cipher, { mode: "ecb", key: key, padding: "none" });
      if (!plain || !plain.length || (plain[0] !== 0x7b && plain[0] !== 0x5b)) return null;
      var padding = plain[plain.length - 1];
      if (padding < 1 || padding > 16 || padding > plain.length) return null;
      for (var p = plain.length - padding; p < plain.length; p++) {
        if (plain[p] !== padding) return null;
      }
      return new TextDecoder("utf-8").decode(plain.subarray(0, plain.length - padding));
    } catch (e) {
      return null;
    }
  }

  var bodyText = res.body;
  var root;
  try {
    root = JSON.parse(bodyText);
  } catch (e) {
    var decodedLuckin = decodeLuckinEncryptedBody(bodyText);
    if (!decodedLuckin) {
      $done({});
      return;
    }
    try {
      bodyText = decodedLuckin;
      root = JSON.parse(bodyText);
    } catch (decodeError) {
      $done({});
      return;
    }
  }
  if (!root || typeof root !== "object") {
    $done({});
    return;
  }

  var data = root.data;
  var changed = false;

  function remove(obj, key) {
    if (obj && Object.prototype.hasOwnProperty.call(obj, key)) {
      delete obj[key];
      changed = true;
    }
  }

  function clearArray(obj, key) {
    if (obj && Array.isArray(obj[key]) && obj[key].length) {
      obj[key] = [];
      changed = true;
    }
  }

  function setValue(obj, key, value) {
    if (obj && obj[key] !== value) {
      obj[key] = value;
      changed = true;
    }
  }

  /* Meruki: only touch the named RPC payloads; keep the response envelope. */
  if (/^https:\/\/app\.meruki\.cn\/\?.*[\?&]n=Sig\.Front\./i.test(url)) {
    var rpc = (/[?&]n=([A-Za-z0-9_.]+)/.exec(url) || [])[1] || "";
    if (rpc === "Sig.Front.SubSite.AppMercari.GetHomeInfoV2" && data && typeof data === "object") {
      ["ads", "banners0", "banners1", "banners2", "banners3", "coupons", "newbie"].forEach(function (key) {
        remove(data, key);
      });
      if (enabled("guides", true)) remove(data, "guides");
      if (enabled("experiences", true)) remove(data, "experiences");
      if (enabled("zones", true)) {
        remove(data, "category_zones");
        if (!Array.isArray(data.searchCat) || data.searchCat.length) {
          data.searchCat = [];
          changed = true;
        }
      }
    } else if (rpc === "Sig.Front.SubSite.AppMercari.GetHomeGoods" && enabled("goods", true)) {
      if (Array.isArray(data)) {
        root.data = [];
        changed = true;
      } else if (data && typeof data === "object") {
        Object.keys(data).forEach(function (key) { clearArray(data, key); });
        ["hasMore", "hasNext", "has_next"].forEach(function (key) {
          if (Object.prototype.hasOwnProperty.call(data, key)) setValue(data, key, false);
        });
        ["total", "count", "totalCount"].forEach(function (key) {
          if (Object.prototype.hasOwnProperty.call(data, key)) setValue(data, key, 0);
        });
      } else {
        root.data = [];
        changed = true;
      }
    } else if (rpc === "Sig.Front.User.AppUser.GetNoticeMC" && data && typeof data === "object") {
      remove(data, "activity");
    } else if (rpc === "Sig.Front.AppFront.GetCoupons" && enabled("coupon", true)) {
      root.data = [];
      setValue(root, "couponNum", 0);
      changed = true;
    } else if (rpc === "Sig.Front.AppFront.GetHotSearchV1" && enabled("hotsearch", true)) {
      root.data = [];
      changed = true;
    } else if (rpc === "Sig.Front.AppFront.GetOpenAd") {
      setValue(root, "data", null);
    }
  }

  /* Damai: remove only ad/promotion nodes; preserve ticket and order data. */
  if (/\/gw\/mtop\.(?:damai\.|alibaba\.emas\.publish\.update\.get|film\.)/i.test(url) && data && typeof data === "object") {
    if (/mtop\.damai\.wireless\.home\.welcome/i.test(url)) remove(data, "adList");
    if (/mtop\.alibaba\.emas\.publish\.update\.get/i.test(url) && Array.isArray(data.updateInfo)) {
      var isDamaiUpdate = data.updateInfo.some(function (item) {
        item = item || {};
        return String(item.applicationId) === "60529" || String(item.productId) === "133";
      });
      if (isDamaiUpdate) {
        setValue(data, "hasUpdate", false);
        remove(data, "updateInfo");
      }
    }
    if (/mtop\.damai\.wireless\.user\.my\.content\.get/i.test(url)) {
      remove(data, "banner");
      remove(data, "performFilmVip");
    }
    if (/mtop\.damai\.wireless\.mypage\.feed/i.test(url)) {
      remove(data, "feedCard");
      setValue(data, "hasNext", false);
    }
    if (/mtop\.damai\.wireless\.content\.my\.list/i.test(url)) remove(data, "card");
    if (/mtop\.damai\.search\.pioneer\.page\.get/i.test(url)) {
      remove(data, "mightLike");
      remove(data, "rankInfo");
    }
    if (/mtop\.damai\.search\.tips\.get/i.test(url)) remove(data, "result");
    if (/mtop\.damai\.wireless\.ai\.pageconfig/i.test(url)) {
      setValue(data, "enable", "false");
      remove(data, "aiLottieUrl");
    }
    if (/mtop\.damai\.mec\.aristotle\.get/i.test(url)) {
      var page = data.data;
      var top = page && page.top;
      if (top && typeof top === "object") {
        ["aiUrl", "aiLottieUrl", "aiLottieAmbientUrl", "keywords"].forEach(function (key) { remove(top, key); });
      }
      var blacklist = {
        dm_pioneer_home_pf_broadcast_with_wantcount: 1,
        dm_pioneer_function_area_with_city_rank: 1,
        dm_home_supper_banner: 1,
        dm_pioneer_home_feed: 1,
        dm_channel_member_profit: 1,
        dm_channel_commom_banner: 1,
        dm_pioneer_category_task: 1,
        dm_pioneer_banner_card: 1,
        dm_pier_movie_marketing_card: 1,
        dm_pier_movie_recommend_card: 1,
        dm_pier_movie_preview: 1,
        dm_pier_movie_feed: 1,
        dm_artiste_feed: 1
      };
      if (enabled("hide_home_hotitem", true)) blacklist.pioneer_home_hotitem_v2 = 1;
      if (enabled("hide_home_hotshow", true)) {
        blacklist.pioneer_home_hotshow_v2 = 1;
        blacklist.dm_hkmo_hot_movie = 1;
      }
      if (enabled("hide_home_movie_coming", true)) blacklist.dm_pier_movie_recommmend_show = 1;
      function prune(nodes) {
        if (!Array.isArray(nodes)) return nodes;
        var kept = [];
        nodes.forEach(function (node) {
          if (!node || typeof node !== "object") {
            kept.push(node);
            return;
          }
          var component = node.data && node.data.componentId;
          if (component && blacklist[component]) {
            changed = true;
            return;
          }
          if (Array.isArray(node.nodes)) {
            node.nodes = prune(node.nodes);
            if (!node.nodes.length && !(node.data && node.data.componentId)) {
              changed = true;
              return;
            }
          }
          kept.push(node);
        });
        return kept;
      }
      if (data && Array.isArray(data.nodes)) data.nodes = prune(data.nodes);
    }
    if (/mtop\.film\./i.test(url)) {
      clearArray(data, "adList");
      clearArray(data, "advList");
      clearArray(data, "preloadAdvList");
    }
  }

  /* Sam's Club: preserve useful discovery modules; drop known ad modules only. */
  if (/^https:\/\/api-sams\.walmartmobile\.cn\/api\/v\d+\/sams\//i.test(url) && data && typeof data === "object") {
    if (/searchTextConf\/queryList|hotwordsStore\/queryList/i.test(url) && Array.isArray(data)) {
      if (data.length) { root.data = []; changed = true; }
    }
    if (/searchRankGroup\/getOneGroup/i.test(url)) clearArray(data, "moduleList");
    if (/getUserGoodsConfiguration/i.test(url)) clearArray(data, "goodsInfo");
    if (/batchGetDiscoverModuleData/i.test(url) && Array.isArray(data.pageModuleVOList)) {
      var discover = data.pageModuleVOList.filter(function (module) {
        return !module || module.moduleSign !== "imageAdsModule";
      });
      if (discover.length !== data.pageModuleVOList.length) {
        data.pageModuleVOList = discover;
        changed = true;
      }
    }
    if (/sams-user\/window\/get|AdgroupData\/queryNonmemberAd|member_guide\/pop_up|membership\/one_card_popup|get_save_money_pop/i.test(url)) {
      if (Object.keys(data).length) { root.data = null; changed = true; }
    }
    if (/getPageModuleData|homePageRecommendByLocation/i.test(url) && Array.isArray(data.pageModuleVOList)) {
      var modules = data.pageModuleVOList.filter(function (module) {
        var sign = module && module.moduleSign;
        return sign !== "imageAdsModule" && sign !== "rankTopModule";
      });
      if (modules.length !== data.pageModuleVOList.length) {
        data.pageModuleVOList = modules;
        changed = true;
      }
      modules.forEach(function (module) {
        var categories = module && module.renderContent && module.renderContent.categories;
        if (!Array.isArray(categories)) return;
        categories.forEach(function (category) {
          var content = category && category.categoryContent;
          if (content && Array.isArray(content.originalItemList) && content.originalItemList.length) {
            content.originalItemList = [];
            changed = true;
          }
        });
      });
    }
  }

  /* Maoyan: trim promotional fields and optional recommendation/search modules. */
  if (/maoyan\.com|portal-portm\.meituan\.com/i.test(url)) {
    function clearListIfPresent(obj, keys) {
      if (!obj || typeof obj !== "object") return;
      keys.forEach(function (key) { clearArray(obj, key); });
    }
    if (/\/intelligent\/opening-popup\/query\.json/i.test(url)) {
      if (root.data !== null) { root.data = null; changed = true; }
    } else if (/\/operation\/v[23]\/queryAd\.json|\/operation\/reservation\/list\.json/i.test(url)) {
      if (Array.isArray(root.data)) { root.data = []; changed = true; }
      else if (data && typeof data === "object") {
        clearListIfPresent(data, ["list", "items", "ads", "adList", "reservationList"]);
        if (data.paging && typeof data.paging === "object") {
          setValue(data.paging, "hasMore", false);
          if (Object.prototype.hasOwnProperty.call(data.paging, "total")) setValue(data.paging, "total", 0);
        }
      }
    } else if (/\/asset\/integration\/user\/coupon\/queryUserAsset\.json|\/media\/activity\/ad\/|\/avitrade\/gateway\/tag\/popus\/cinemapoint\.json|\/market\/user\/coupon\/couponReceive\.json/i.test(url)) {
      setValue(root, "data", null);
    } else if (/\/sns\/user\/mine\/tip\.json/i.test(url)) {
      if (data && data.coupon && typeof data.coupon === "object") setValue(data.coupon, "hasNew", 0);
    } else if (/\/sns\/common\/feed\/channel\//i.test(url)) {
      if (data && typeof data === "object") {
        if (data.config && typeof data.config === "object") setValue(data.config, "advertisementId", 0);
        var channelId = /[?&]feedChannelId=100000(?:&|$)/.test(url);
        var hideFeed = channelId ? enabled("mineWaterfall", true) : enabled("homeWaterfall", true);
        if (Array.isArray(data.feeds)) {
          if (hideFeed) clearArray(data, "feeds");
          else {
            var filteredFeeds = data.feeds.filter(function (item) {
              if (!item || typeof item !== "object") return true;
              return !(item.isAd === true || item.isAd === 1 || item.advertisementId || item.adInfo || item.adVO);
            });
            if (filteredFeeds.length !== data.feeds.length) { data.feeds = filteredFeeds; changed = true; }
          }
        }
        if (hideFeed && data.paging && typeof data.paging === "object") setValue(data.paging, "hasMore", false);
      }
    } else if (/\/mmdb\/core\/movie\/hotWords(?:V2)?\.json/i.test(url)) {
      if (enabled("searchHotWords", true) && data && typeof data === "object") {
        clearListIfPresent(data, ["hotWords", "words", "list", "items"]);
        if (Object.prototype.hasOwnProperty.call(data, "size")) setValue(data, "size", 0);
      }
    } else if (/\/mmdb\/search\/integrated\/tabs(?:V2)?\.json/i.test(url)) {
      if (data && Array.isArray(data.tabs)) {
        var hiddenTabs = [];
        if (enabled("searchResultVideo", true)) hiddenTabs.push(8);
        if (enabled("searchResultNews", true)) hiddenTabs.push(4);
        if (enabled("searchExtraTabs", true)) hiddenTabs.push(11, 14);
        var tabCount = data.tabs.length;
        data.tabs = data.tabs.filter(function (tab) { return !tab || hiddenTabs.indexOf(tab.tabType) < 0; });
        if (tabCount !== data.tabs.length) changed = true;
      }
    } else if (/\/mmdb\/support\/hotTopic\/list|\/review\/topic\/hotList|\/review\/v2\/comments\/movie\/(?:commentsTopic|tagAndTopic)/i.test(url)) {
      if (enabled("movieHotTopic", true)) {
        clearListIfPresent(root, ["topics", "hotTopics", "topicList", "commentsTopic", "hotTopicList"]);
        clearListIfPresent(data, ["topics", "hotTopics", "topicList", "commentsTopic", "hotTopicList", "list", "items", "actionList"]);
        if (Array.isArray(root.data)) { root.data = []; changed = true; }
      }
    } else if (/\/sns\/news\/v3\/type\/|\/sns\/common\/feed\/channel\/|\/sns\/common\/feed\/overseas\/list/i.test(url)) {
      if (enabled("movieRelatedNews", true)) {
        clearListIfPresent(data, ["newsList", "feeds", "list", "topNews", "items", "articles", "news"]);
        if (data && data.paging && typeof data.paging === "object") setValue(data.paging, "hasMore", false);
      }
    } else if (/\/mmdb\/movie\/(?:like\/list|v5\/\d+|\d+\/feature\/(?:v2\/list|related[^\/]*))/i.test(url)) {
      if (enabled("movieRelatedMovies", true)) {
        clearListIfPresent(data, ["relatedFilm", "relatedMovies", "relatedMovie", "likeMovies", "recommendMovies", "movies", "list", "items", "features", "modules"]);
        if (data && data.paging && typeof data.paging === "object") setValue(data.paging, "hasMore", false);
      }
    }
    if (/\/api\/config\/getOperates\.json/i.test(url) && data && typeof data === "object") {
      if (enabled("homeDiscountCard", true)) {
        if (data.miaoCoinInfo && typeof data.miaoCoinInfo === "object") setValue(data.miaoCoinInfo, "tagMessage", "");
        clearListIfPresent(data, ["middleBannerAds", "recommendAds"]);
        if (Array.isArray(data.goldenAds)) {
          var keptGolden = data.goldenAds.filter(function (ad) {
            if (!ad || typeof ad !== "object") return false;
            var name = String(ad.adPlanName || "");
            return ad.positionId !== 1230 && ad.positionId !== 2441 && !/角标|运营金刚位/.test(name);
          });
          if (keptGolden.length !== data.goldenAds.length) { data.goldenAds = keptGolden; changed = true; }
        }
      }
    }
    if (/\/operation\/v[23]\/queryAd\.json/i.test(url) && enabled("homeBroadcast", true)) {
      clearListIfPresent(data, ["ads", "adList", "bannerList"]);
    }
    if (/\/mmdb\/support\/entrance\/boardSights\.json/i.test(url) && enabled("searchBoardSights", true)) {
      if (data && data.tileAreaData) clearArray(data.tileAreaData, "tileAreaList");
    }
  }

  if (/maoyan\.com/i.test(url)) {
    if (/\/goods\/queryItemForHomePage\.json/i.test(url) && data && Array.isArray(data)) {
      data.forEach(function (item) {
        if (!item || typeof item !== "object") return;
        setValue(item, "advertisementId", 0);
        if (!Array.isArray(item.floors)) return;
        var keptFloors = item.floors.filter(function (floor) {
          if (!floor || typeof floor !== "object") return false;
          var name = String(floor.floorName || "");
          if (floor.floorId === 8 || /广告/.test(name)) return false;
          if (enabled("homeGoodsFloor", true) && (floor.floorId === 13 || name.indexOf("爆款周边") >= 0)) return false;
          if (enabled("homeSightsFloor", false) && (floor.floorId === 9 || name.indexOf("景点门票") >= 0)) return false;
          if (enabled("homeMustSeeFloor", false) && (floor.floorId === 10 || name.indexOf("必看演出") >= 0)) return false;
          return true;
        });
        if (keptFloors.length !== item.floors.length) { item.floors = keptFloors; changed = true; }
      });
    }
    if (/\/avitrade\/gateway\/attractions\/homes\/sights\.json/i.test(url) &&
        enabled("homeSightsFloor", false) && data && typeof data === "object") {
      clearArray(data, "sights");
    }
    if (/\/avitrade\/gateway\/resk\/project\/list\.json/i.test(url) &&
        enabled("homeMustSeeFloor", false) && data && typeof data === "object") {
      clearArray(data, "projects");
      clearArray(data, "recordList");
    }
    if (/\/my\/ianvs\/movie\/mustSeeShows\/v2/i.test(url) &&
        enabled("homeMustSeeFloor", false)) {
      if (Array.isArray(root.data)) { root.data = []; changed = true; }
      else if (data && typeof data === "object") {
        clearArray(data, "projects");
        clearArray(data, "recordList");
      }
    }
    if (/\/mmdb\/search\/integrated\/keyword\/(?:v1\/)?list\.json/i.test(url) &&
        enabled("searchRanking", true) && data && typeof data === "object") {
      root.data = {};
      changed = true;
    }
    if (/\/myshow\/ajax\/(?:ad\/detail|position\/detail|recommend\/(?:performances|groupPurchase\/list|brand\/query|algoBillBoard\/list)|tx\/yellowStrip\/query)/i.test(url) &&
        enabled("showFeatured", true)) {
      if (root.data !== null) { root.data = null; changed = true; }
    }
    if (/\/mmdb\/support\/entrance\/notification\.json/i.test(url)) {
      if (root.success !== true) { root.success = true; changed = true; }
    }
  }

  /* KFC: response transforms are scoped to the documented app API routes. */
  if (/kfc\.com\.cn/i.test(url)) {
    if (/\/CRM\/kfcad\/newFeeds\/[^?]+\.json(?:\?|$)/i.test(url) &&
        !/\/index\.json(?:\?|$)/i.test(url) && data && Array.isArray(data.feeds)) {
      var nextFeeds = enabled("homeRetailFeeds", true) ? [] : data.feeds.filter(function (item) {
        if (!item || typeof item !== "object") return true;
        return !/加盟|招商/.test(String(item.title || "") + " " + String(item.ccTag || "") + " " + String(item.remarkTitle || ""));
      });
      if (nextFeeds.length !== data.feeds.length) { data.feeds = nextFeeds; changed = true; }
    }
    if (/\/CRM\/kfcad\/(?:apphome6|bootStrap\/rn)\//i.test(url)) {
      function stripKfcBootstrap(value) {
        if (Array.isArray(value)) {
          var filtered = value.filter(function (item) {
            var signature = item && typeof item === "object" ?
              String(item.positionType || "") + " " + String(item.positionId || "") + " " + String(item.ccTag || "") : "";
            return !/bootstrap.*ad|app6_bootstrapad/i.test(signature);
          });
          if (filtered.length !== value.length) changed = true;
          for (var ai = 0; ai < filtered.length; ai++) stripKfcBootstrap(filtered[ai]);
          return filtered;
        }
        if (!value || typeof value !== "object") return value;
        Object.keys(value).forEach(function (key) {
          if (/^(?:app6_)?(?:active)?bootstrapad$|^newhomepage_.*bootstrapad/i.test(key)) {
            delete value[key];
            changed = true;
          } else {
            var beforeChild = value[key];
            var afterChild = stripKfcBootstrap(beforeChild);
            if (afterChild !== beforeChild) value[key] = afterChild;
          }
        });
        return value;
      }
      root = stripKfcBootstrap(root);
      data = root.data;
    }
    if (/\/CRM\/kfcad\/configuration\/index\.json(?:\?|$)/i.test(url)) remove(root, "splash_screen");
    if (/\/CRM\/kfcad\/promotionZone\/[^?]+\.json(?:\?|$)/i.test(url) && enabled("homePromoZone", true)) {
      if (root.data === undefined || root.data === null || typeof root.data !== "object") { root.data = {}; changed = true; }
      else { Object.keys(root.data).forEach(function (key) { remove(root.data, key); }); }
    }
    if (/\/custom_v2\/rn\/kfc(?:Delivery|Preorder)Config/i.test(url)) {
      var target = root.body && root.body.data && typeof root.body.data === "object" ? root.body.data :
                   (root.body && typeof root.body === "object" ? root.body :
                   (data && typeof data === "object" ? data : root));
      if (Array.isArray(target)) {
        var oldTarget = target.length;
        var prunedTarget = target.filter(function (item) {
          return !item || (item.positionType !== "searchMenuWords" && item.positionType !== "searchHotWords");
        });
        if (prunedTarget.length !== oldTarget) {
          if (root.body && root.body.data === target) root.body.data = prunedTarget;
          else if (root.body === target) root.body = prunedTarget;
          else if (data === target) root.data = prunedTarget;
          changed = true;
        }
      } else if (target && typeof target === "object") {
        ["searchMenuWords", "searchHotWords", "searchTerm"].forEach(function (key) { remove(target, key); });
      }
    }
    if (/\/agent-service\/aiagent\/(?:menu\/)?getUserWelcome(?:\?|$)/i.test(url) && enabled("aiOrderBubble", true) && data && typeof data === "object") {
      setValue(data, "quickText", "");
      setValue(data, "openText", "");
      setValue(data, "welcomeText", "");
      setValue(data, "showMenuTips", false);
    }
    if (/\/api\/v2\/activity\/magicCube(?:\?|$)/i.test(url) && enabled("orderRecommend", true) && data && typeof data === "object") {
      clearArray(data, "bannerList");
      clearArray(data, "productList");
      clearArray(data, "primeTags");
    }
    if (/\/map_coupon\/crowdChannel\/memberCenter\/query(?:\?|$)/i.test(url) && enabled("memberCampus", true)) {
      if (data && Array.isArray(data.configs)) clearArray(data, "configs");
    }
    if (/\/CRM\/kfcad\/components\/app\/calendar\//i.test(url) && enabled("memberCalendar", true)) {
      if (root.data && typeof root.data === "object") {
        Object.keys(root.data).forEach(function (key) { remove(root.data, key); });
      }
    }
  }

  /* Huazhu: response-only cleanup for hotel app promotions and configurable modules. */
  if (/huazhu\.com/i.test(url)) {
    var content = root.content;
    if (/\/start\/getAppStartPage/i.test(url)) {
      if (Object.prototype.hasOwnProperty.call(root, "content") && root.content !== null) {
        delete root.content;
        changed = true;
      }
    } else if (/\/notice\/getAppPopupNotifyAlert/i.test(url)) {
      root.content = { isAlert: false };
      changed = true;
    } else if (/\/notice\/getMemberCenterAlert/i.test(url)) {
      if (content && typeof content === "object") setValue(content, "isAlert", false);
    } else if (/\/rightAndInterest\/getTabbarPop/i.test(url)) {
      if (content && typeof content === "object") {
        setValue(content, "havePop", false);
        setValue(content, "popContent", "");
        setValue(content, "popImageUrl", "");
      }
    } else if (/\/login\/secNumVerify\/guidePopup/i.test(url)) {
      if (content && typeof content === "object") setValue(content, "showPopup", false);
    } else if (/\/api\/ma\/v1\/callback\/client\/popUp\/list/i.test(url)) {
      setValue(root, "data", null);
    } else if (/\/hotels\/ad\/getHotelListNoticeMerge/i.test(url)) {
      root.content = { hotelListShowBanner: false };
      changed = true;
    } else if (/\/hotels\/ad\/getHotelListNotice/i.test(url)) {
      root.content = {};
      changed = true;
    } else if (/\/home\/getHomeLoinBanner/i.test(url)) {
      if (Array.isArray(content) && content.length) { root.content = []; changed = true; }
    } else if (/\/rightAndInterest\/getLoinBanner/i.test(url)) {
      if (content && Array.isArray(content.generalBannerList)) clearArray(content, "generalBannerList");
    } else if (/\/frontconf\/tabbarconfig_45\//i.test(url)) {
      if (content && Array.isArray(content.tabbar)) {
        if (Array.isArray(content.guideToast) && content.guideToast.length) clearArray(content, "guideToast");
        var oldTabs = content.tabbar.length;
        content.tabbar = content.tabbar.filter(function (item) {
          if (!item || !item.attributes) return true;
          var type = String(item.attributes.type || "");
          var name = String(item.attributes.tabName || "");
          if (enabled("removeTabMall", true) && (type === "5" || name === "商城" || name === "逛逛")) return false;
          if (enabled("removeTabService", true) && (type === "2" || name === "服务")) return false;
          if (enabled("removeTabMember", true) && (type === "6" || name === "华住号" || (name === "会员" && type !== "4"))) return false;
          return true;
        });
        if (oldTabs !== content.tabbar.length) changed = true;
      }
    } else if (/\/frontconf\/homeconfig_45\//i.test(url)) {
      if (content && typeof content === "object" && Array.isArray(content.components)) {
        var oldComponents = content.components.length;
        content.components = content.components.filter(function (item) {
          var type = item && item.attributes && item.attributes.type;
          if (type === "dynamic_banner") return false;
          if (enabled("removeHomeNewGuest", true) && type === "dynamic_coupon_notice") return false;
          if (enabled("removeHomeQuickEntry", true) &&
              (type === "dynamic_function_btn" || type === "dynamic_function_position" ||
               type === "dynamic_function_btn_harmony" || type === "dynamic_function_btn_xcx")) return false;
          if (enabled("removeHomeMember", true) && (type === "dynamic_member_group" || type === "dynamic_member_group_new")) return false;
          if (enabled("removeHomeActivity", true) && type === "dynamic_selection_group") return false;
          if (enabled("removeHomeAbout", true) && type === "dynamic_huazhuWorld_group") return false;
          if (enabled("removeHomeBrand", true) && type === "dynamic_brand_group") return false;
          if (type === "dynamic_brand_zone_group" && enabled("removeHomeBrand", true) && enabled("removeHomeAbout", true)) return false;
          if (type === "dynamic_brand_zone_group" && enabled("removeHomeAbout", true) &&
              item.attributes && item.attributes.data && item.attributes.data.footer) {
            delete item.attributes.data.footer;
            changed = true;
          }
          return true;
        });
        if (oldComponents !== content.components.length) changed = true;
      }
      if (enabled("removeHomeAbout", true) && content && Array.isArray(content.commonData)) {
        content.commonData.forEach(function (item) {
          var attrs = item && item.attributes;
          if (attrs && Array.isArray(attrs.understandList)) clearArray(attrs, "understandList");
        });
      }
    } else if (/\/frontconf\/personalconfig\//i.test(url)) {
      if (content && typeof content === "object") {
        clearArray(content, "middleBanner");
        if (enabled("removeMeTools", true)) {
          clearArray(content, "usualTools");
          clearArray(content, "usualToolsIndex");
          clearArray(content, "usualToolsNew");
        }
      }
    } else if (/\/frontconf\/membercentermarketingconfig\//i.test(url)) {
      if (content && typeof content === "object") clearArray(content, "middleBanner");
    } else if (/\/hotels\/hotel\/search\/defaultword/i.test(url)) {
      if (enabled("removeSearchWord", true) && Array.isArray(content) && content.length) { root.content = []; changed = true; }
    } else if (/\/home\/queryNewNotice/i.test(url)) {
      if (enabled("removeHomeNewGuest", true) && content !== null && content !== undefined) { root.content = null; changed = true; }
    } else if (/\/home\/v2\/queryMemberRight/i.test(url)) {
      if (enabled("removeHomeMember", true) && content !== null && content !== undefined) { root.content = null; changed = true; }
    } else if (/\/home\/querySelectHotel/i.test(url)) {
      if (enabled("removeHomeActivity", true) && content && typeof content === "object" && Object.keys(content).length) { root.content = {}; changed = true; }
    } else if (/\/home\/queryHotelBrand/i.test(url)) {
      if (enabled("removeHomeBrand", true) && Array.isArray(content) && content.length) { root.content = []; changed = true; }
    } else if (/\/v2\/hotels\/hotelDetail\/getMergeDetail/i.test(url)) {
      if (enabled("removeDetailRecommend", true) && content && content.recommendedHotels) {
        if (Array.isArray(content.recommendedHotels) && content.recommendedHotels.length) {
          content.recommendedHotels = [];
          changed = true;
        } else if (content.recommendedHotels &&
                   Array.isArray(content.recommendedHotels.recommendedHotels) &&
                   content.recommendedHotels.recommendedHotels.length) {
          content.recommendedHotels.recommendedHotels = [];
          changed = true;
        }
      }
    }
  }

  /* Walmart: only suppress promotional modules and ad payload fields. */
  if (/^https:\/\/api-hyper\.walmartmobile\.cn\//i.test(url)) {
    if (/\/cms-web\/frontapi\/common\/page\/get/i.test(url) && data && Array.isArray(data.moduleList)) {
      var hideNew = enabled("walmart_hide_newcomer", true);
      var hideCard = enabled("walmart_hide_card_row", true);
      var before = data.moduleList.length;
      data.moduleList = data.moduleList.filter(function (module) {
        if (!module || typeof module !== "object") return true;
        var code = String(module.templateCode || "");
        var name = String(module.name || "");
        var vars = module.templateVariable || {};
        if (hideNew && code === "new-member-goods") return false;
        if (hideCard && code === "img-icon-nav" &&
            (name.indexOf("营销") >= 0 || String(vars.customName || "").indexOf("营销") >= 0)) return false;
        if (code === "swiper" && JSON.stringify(vars).indexOf("survey.walmartmobile.cn") >= 0) return false;
        return true;
      });
      if (before !== data.moduleList.length) changed = true;
    }
    if (/\/cms-web\/frontapi\/shadedWords\/list/i.test(url)) {
      if (!Array.isArray(root.data) || root.data.length) { root.data = []; changed = true; }
    }
    if (/\/search\/frontapi\/discovery-words\/list/i.test(url)) clearArray(data, "discoveryWordList");
    if (/\/search\/frontapi\/cart\/recommend\/list/i.test(url)) clearArray(data, "productList");
    if (/\/search\/frontapi\/search\/list/i.test(url)) {
      var requestBody = String(req.body || "");
      if (requestBody.indexOf('"keyword"') < 0 && data && Array.isArray(data.productList)) {
        clearArray(data, "productList");
        setValue(data, "hasMore", false);
      }
    }
  }


  /* Hema: keep endpoint dispatch narrow and prune only confirmed promotional modules. */
  var HEMA_TITLE_MARKERS = ["新人商品2023", "新人三单立减2023", "搜索底纹", "文字搜索发现", "搜索热榜", "互动专区1", "三排圈", "一拖四", "广告", "推广"];
  var HEMA_PROMO_MARKERS = ["双12", "今日疯抢", "轻松下厨房"];
  var HEMA_SPLASH_CODES = ["poweron_ad", "powerOnAd", "startup", "explosion_screen"];

  function hasAnyMarker(text, markers) {
    text = String(text || "");
    for (var i = 0; i < markers.length; i++) if (text.indexOf(markers[i]) >= 0) return true;
    return false;
  }

  function hemaMemberCard(item) {
    if (!enabled("mine_hide_member_card", true) || !item || !Array.isArray(item.content)) return false;
    for (var i = 0; i < item.content.length; i++) {
      var child = item.content[i];
      if (!child || typeof child !== "object") continue;
      var moduleCode = String(child.moduleCode || "");
      var schema = String(child.resourceSchemaCode || "");
      if (moduleCode.indexOf("xinhuiyuan") >= 0 || moduleCode.indexOf("vipcontent") >= 0 ||
          schema === "vipCenterInTemplate" || schema === "newMemberCenterContentTemplate") return true;
    }
    return false;
  }

  function hemaSavingCard(item) {
    if (!enabled("mine_hide_saving_card", true) || !item || typeof item !== "object") return false;
    if (item.bizCode === "money_saving_card_entrance") return true;
    if (!Array.isArray(item.content)) return false;
    for (var i = 0; i < item.content.length; i++) {
      var child = item.content[i];
      if (!child || typeof child !== "object") continue;
      var moduleCode = String(child.moduleCode || "");
      var schema = String(child.resourceSchemaCode || "");
      if (moduleCode.indexOf("money_saving_card_entrance") >= 0 || schema === "moneySavingCardEntranceSPI") return true;
    }
    return false;
  }

  function hemaHasSmallPromoPayload(item) {
    try {
      var encoded = JSON.stringify(item);
      return encoded.length <= 60000 && hasAnyMarker(encoded, HEMA_PROMO_MARKERS);
    } catch (e) {
      return false;
    }
  }

  function hemaShouldRemoveArrayItem(item) {
    if (!item || typeof item !== "object") return false;
    var title = String(item.title || "");
    if (hasAnyMarker(title, HEMA_TITLE_MARKERS) || hasAnyMarker(title, HEMA_PROMO_MARKERS)) return true;
    if (hemaMemberCard(item) || hemaSavingCard(item)) return true;
    if (item.bizCode === "bottom_feed_stream" && Array.isArray(item.content)) {
      for (var i = 0; i < item.content.length; i++) {
        if (String(item.content[i] && item.content[i].feedStreamType || "") === "3") return true;
      }
    }
    return false;
  }

  function hemaPrune(value, depth) {
    if (!value || typeof value !== "object" || depth > 10) return false;
    var modified = false;
    if (Array.isArray(value)) {
      for (var i = value.length - 1; i >= 0; i--) {
        var item = value[i];
        if (hemaShouldRemoveArrayItem(item)) {
          value.splice(i, 1);
          modified = true;
          continue;
        }
        if (item && typeof item === "object" && Array.isArray(item.subScenes)) {
          for (var j = item.subScenes.length - 1; j >= 0; j--) {
            var sub = item.subScenes[j];
            if (hemaHasSmallPromoPayload(sub) || hemaShouldRemoveArrayItem(sub)) {
              item.subScenes.splice(j, 1);
              modified = true;
            }
          }
        }
        if (item && typeof item === "object" && hemaPrune(item, depth + 1)) modified = true;
      }
    } else {
      Object.keys(value).forEach(function (key) {
        if (value[key] && typeof value[key] === "object" && hemaPrune(value[key], depth + 1)) modified = true;
      });
    }
    return modified;
  }

  if (/^https?:\/\/acs-m\.freshippo\.com\/gw\/mtop\.wdk\./i.test(url)) {
    var hemaPath = url.toLowerCase();
    if (/querysinglepage/i.test(hemaPath) && data && Array.isArray(data.scenes)) {
      var beforeScenes = data.scenes.length;
      data.scenes = data.scenes.filter(function (scene) {
        return !scene || HEMA_SPLASH_CODES.indexOf(String(scene.bizCode || "")) < 0;
      });
      if (beforeScenes !== data.scenes.length) changed = true;
    } else if (/querytabfeedstream/i.test(hemaPath)) {
      var pageName = String(data && data.pageName || "");
      if ((pageName.indexOf("购物车") >= 0 || pageName.indexOf("我的") >= 0) &&
          data && Array.isArray(data.scenes) && data.scenes.length) clearArray(data, "scenes");
      else if (data && hemaPrune(root, 0)) changed = true;
    } else if (/querynoshopbanner/i.test(hemaPath)) {
      if (data && data.model && Array.isArray(data.model.banners)) {
        clearArray(data.model, "banners");
        setValue(data, "empty", "true");
        setValue(data, "successAndHasData", "false");
      }
    } else if (/querychannelfeedstream/i.test(hemaPath)) {
      if (data && Array.isArray(data.scenes)) clearArray(data, "scenes");
    } else if (hemaPrune(root, 0)) {
      changed = true;
    }
  }

  /* Luckin: transform only its known response endpoints; no broad body scan. */
  if (/^https?:\/\/(?:capi|capisk|ecapi)\.lkcoffee\.com\/resource\//i.test(url)) {
    var luckinData = root.content && typeof root.content === "object" ? root.content :
      (data && data.content && typeof data.content === "object" ? data.content :
      (data && typeof data === "object" ? data : root));
    function replaceLuckinData(value) {
      if (Object.prototype.hasOwnProperty.call(root, "content")) {
        if (root.content !== value) { root.content = value; changed = true; }
      } else if (data && Object.prototype.hasOwnProperty.call(data, "content")) {
        if (data.content !== value) { data.content = value; changed = true; }
      } else if (Object.prototype.hasOwnProperty.call(root, "data")) {
        if (root.data !== value) { root.data = value; changed = true; }
      } else if (root !== value) {
        Object.keys(root).forEach(function (key) { delete root[key]; });
        if (value && typeof value === "object") Object.keys(value).forEach(function (key) { root[key] = value[key]; });
        changed = true;
      }
    }
    function blankPromo(position) {
      return {
        apiabtest: [], contactPlanNo: "", contactTacticNo: "",
        experimentLocation: 0, exprimentType: 0, hitExpriment: 0,
        planCode: "", positionCode: position, tacticGlobalInfo: null, tacticList: []
      };
    }
    var LUCKIN_GATEKEEPER_CONFIG = {
      flag: true,
      moduleFlag: {
        iOS_lkblog_switch:true,iOS_ReactNative_Balance_Switch:true,iOS_LuckyTrack_Network_Switch:false,
        iOS_Menu_NetWorkCDN_Switch:true,iOS_ams_appupdate_switch:true,iOS_menu_tti_optimize_5171:true,
        iOS_ReactNative_Profile_Switch:false,ios_FMDeviceBlackbox_id:true,iOS_ReactNative_Cart_Switch:false,
        iOS_Order_DynamicIsland_Switch_5185:true,ios_scanqr_insight_id:false,
        ios_luckytrack_hmonitor_switch_id:false,iOS_ReactNative_Invoice_Switch:false,iOS_Use_DNS_Switch:false,
        iOS_Vending_Entrance_id:false,ios_insight_id:true,ios_luckytrack_switch_id:true,
        iOS_Performance_Switch_id:false,ios_api_urlcache_id:false,iOS_WebView_Resident_Switch:true,
        ios_shumeng_id:true,ios_activity_id:true,iOS_ams_hotfix_detection_switch:false
      },
      moduleStatus: {
        iOS_lkblog_switch:0,iOS_ReactNative_Balance_Switch:0,iOS_LuckyTrack_Network_Switch:0,
        iOS_Menu_NetWorkCDN_Switch:0,iOS_ams_appupdate_switch:0,iOS_menu_tti_optimize_5171:0,
        iOS_ReactNative_Profile_Switch:0,ios_FMDeviceBlackbox_id:0,iOS_ReactNative_Cart_Switch:0,
        iOS_Order_DynamicIsland_Switch_5185:0,ios_scanqr_insight_id:0,
        ios_luckytrack_hmonitor_switch_id:0,iOS_ReactNative_Invoice_Switch:0,iOS_Use_DNS_Switch:0,
        iOS_Vending_Entrance_id:0,ios_insight_id:0,ios_luckytrack_switch_id:0,
        iOS_Performance_Switch_id:0,ios_api_urlcache_id:0,iOS_WebView_Resident_Switch:0,
        ios_shumeng_id:0,ios_activity_id:0,iOS_ams_hotfix_detection_switch:0
      },
      msg: "ok",
      status: 0
    };
    if (/\/gatekeeper\/batchmodulecontrol(?:\?|$)/i.test(url)) {
      replaceLuckinData(LUCKIN_GATEKEEPER_CONFIG);
    } else if (/\/sys\/app\/adposNew(?:\?|$)/i.test(url)) {
      replaceLuckinData(null);
    } else if (/\/sys\/(?:homePage|menu)\/contactor\/modules(?:\?|$)/i.test(url)) {
      replaceLuckinData({
        contactno: "", contacttacticno: "", isPop: 0, planCode: "",
        popupLinkUrl: "", positionCode: "", tactic: null
      });
    } else if (/\/sys\/homePage\/common\/modules(?:\?|$)/i.test(url) && enabled("homePromoCards", true)) {
      replaceLuckinData(blankPromo("F101"));
    } else if (/\/sys\/common\/modules(?:\?|$)/i.test(url) && enabled("homePromoCards", true)) {
      var queryParam = (/[?&]q=([^&]+)/i.exec(url) || [])[1] || "";
      var clientType = /(?:cid=280101|AliApp|AlipayClient|alipay-eco\.com)/i.test(url + " " + JSON.stringify(req.headers || {})) ? "alipay" :
        /(?:cid=230101|MicroMessenger|servicewechat\.com)/i.test(url + " " + JSON.stringify(req.headers || {})) ? "wechat" : "app";
      var shouldBlankF104 = queryParam.length >= (clientType === "wechat" ? 260 : 130) ||
        queryParam.indexOf("wdXgj38wzzEmOJSLOFbGqthAD-__y1yVoSCRVJ_Yb6cFKWDo") === 0 ||
        (clientType === "app" && (String(req.method || "").toUpperCase() === "POST" || !/[?&]q=/.test(url)));
      if (shouldBlankF104) replaceLuckinData(blankPromo("F104"));
    } else if (/\/aigc\/showAIButton(?:\?|$)/i.test(url) && enabled("aiLuckyFloat", true)) {
      replaceLuckinData({
        bubbleData: null, bubbleScheme: null, bubbleType: 0,
        enlargeIconUrl: "", iconUrl: "", link: "", showAISearch: false, showButton: false
      });
    } else if (/\/eorder\/product\/popHomepageFeedList(?:\?|$)/i.test(url) && enabled("homeMallFeed", true)) {
      replaceLuckinData([]);
    } else if (/\/core\/v2\/menu\/recommenderScene(?:\?|$)/i.test(url) && enabled("homeRecommend", true)) {
      setValue(luckinData, "contactPlanNo", "");
      setValue(luckinData, "contactTacticNo", "");
      setValue(luckinData, "displayInfo", null);
      setValue(luckinData, "planNo", "");
      setValue(luckinData, "priceSystemType", 1);
      setValue(luckinData, "productList", []);
    } else if (/\/user\/task\/taskMenuPushBar(?:\?|$)/i.test(url)) {
      ["desc", "link", "taskPlanNo", "taskTacticGroupNo"].forEach(function (key) {
        setValue(luckinData, key, "");
      });
      setValue(luckinData, "status", 0);
    } else if (/\/sys\/app\/carousel(?:\?|$)/i.test(url)) {
      setValue(luckinData, "imgUrl", "");
      clearArray(luckinData, "notifyInfos");
    } else if (/\/activity\/newDormantUser(?:\?|$)/i.test(url)) {
      setValue(luckinData, "businessRegion", "CN");
      setValue(luckinData, "campaign", null);
    } else if (/\/seckill\/ar\/campaignBaseInfo(?:\?|$)/i.test(url)) {
      replaceLuckinData(null);
    } else if (/\/sys\/visual\/effect\/modules(?:\?|$)/i.test(url)) {
      replaceLuckinData([]);
    } else if (/\/sys\/base\/myLittleLuck(?:\?|$)/i.test(url) && enabled("mineLittleLuck", true)) {
      ["clickUrl", "column", "medalLevelName", "medalLevelPicActive", "subjectHeading", "subtitle"].forEach(function (key) {
        setValue(luckinData, key, "");
      });
      setValue(luckinData, "isShow", 0);
      clearArray(luckinData, "myPageList");
    } else if (/\/promotion\/giftCard\/topPage(?:\?|$)/i.test(url) && enabled("mineGiftCard", true)) {
      clearArray(luckinData, "cardList");
      setValue(luckinData, "column", "");
      setValue(luckinData, "jumpType", 0);
      setValue(luckinData, "placard", "");
      setValue(luckinData, "presentMsg", "");
    } else if (/\/growUp\/calendarList(?:\?|$)/i.test(url) && enabled("mineCalendar", true)) {
      setValue(luckinData, "bgPic", "");
      setValue(luckinData, "calendarLastMonthReportEnter", {
        lastMonthReportLink: "", lastMonthReportLinkContent: "", lastMonthReportOpened: false
      });
      clearArray(luckinData, "calendarList");
    } else if (/\/sys\/common\/modules(?:\?|$)/i.test(url)) {
      var position = String(luckinData.positionCode || "");
      var clearPositions = /^(?:F103|F108|F109|F110|F111|F113)$/.test(position);
      if (position === "F104" || clearPositions) {
        if (Array.isArray(luckinData.tacticList) && luckinData.tacticList.length) clearArray(luckinData, "tacticList");
      } else if (Array.isArray(luckinData.tacticList)) {
        var oldTactics = luckinData.tacticList.length;
        luckinData.tacticList = luckinData.tacticList.map(function (tactic) {
          if (!tactic || !Array.isArray(tactic.moduleInfos)) return tactic;
          var beforeModules = tactic.moduleInfos.length;
          tactic.moduleInfos = tactic.moduleInfos.filter(function (module) {
            var code = String(module && module.positionCode || "");
            if (code === "F101002" || code === "F101003") return true;
            return !/^F101(?:001|004|005|006|007|008|009|010|012|013)$/.test(code) && !/^F104/.test(code);
          });
          if (beforeModules !== tactic.moduleInfos.length) changed = true;
          return tactic;
        }).filter(function (tactic) {
          return !tactic || !Array.isArray(tactic.moduleInfos) || tactic.moduleInfos.length > 0;
        });
        if (oldTactics !== luckinData.tacticList.length) changed = true;
      }
    } else if (/\/core\/v3\/product\/menuAdditional(?:\?|$)/i.test(url)) {
      var commodityList = luckinData.commodityList;
      if (Array.isArray(commodityList)) {
        commodityList.forEach(function (commodity) {
          if (commodity && typeof commodity === "object" &&
              Object.prototype.hasOwnProperty.call(commodity, "advertisingInfo") &&
              commodity.advertisingInfo !== null) {
            commodity.advertisingInfo = null;
            changed = true;
          }
        });
      }
    } else if (/\/sys\/config\/value(?:\?|$)/i.test(url)) {
      var flashConfig = '{"flashSwitch":false}';
      [root.content, data && data.content].forEach(function (content) {
        if (content && typeof content === "object" &&
            Object.prototype.hasOwnProperty.call(content, "luckyfe.luckincoffee.ios.flash.config") &&
            content["luckyfe.luckincoffee.ios.flash.config"] !== flashConfig) {
          content["luckyfe.luckincoffee.ios.flash.config"] = flashConfig;
          changed = true;
        }
      });
    }
  }

  $done(changed ? { body: JSON.stringify(root) } : {});
})();