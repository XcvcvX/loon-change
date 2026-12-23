(function () {
  "use strict";

  var req = typeof $request === "object" && $request ? $request : {};
  var res = typeof $response === "object" && $response ? $response : null;
  var url = String(req.url || "");
  var body = res && typeof res.body === "string" ? res.body : "";
  var args = typeof $argument === "object" && $argument ? $argument : {};
  var MAX_BODY = 2000000;

  function enabled(key, fallback) {
    var value = args[key];
    if (value === undefined || value === null || value === "") return fallback;
    if (value === false || value === 0) return false;
    var text = String(value).toLowerCase();
    return text !== "false" && text !== "0" && text !== "off" && text !== "no";
  }
  function parse(text) {
    try { return JSON.parse(text); } catch (e) { return null; }
  }
  function finishObject(root, changed) {
    $done(changed ? { body: JSON.stringify(root) } : {});
  }
  function clear(obj, key) {
    if (obj && Array.isArray(obj[key]) && obj[key].length) {
      obj[key] = [];
      return true;
    }
    return false;
  }
  function remove(obj, key) {
    if (obj && Object.prototype.hasOwnProperty.call(obj, key)) {
      delete obj[key];
      return true;
    }
    return false;
  }
  function walk(root, visit, maxNodes, maxDepth) {
    var stack = [{ value: root, depth: 0 }];
    var count = 0;
    while (stack.length) {
      var item = stack.pop();
      if (!item.value || typeof item.value !== "object") continue;
      if (++count > maxNodes || item.depth > maxDepth) return false;
      if (!Array.isArray(item.value)) visit(item.value);
      var values = Array.isArray(item.value) ? item.value : Object.keys(item.value).map(function (key) { return item.value[key]; });
      for (var i = 0; i < values.length; i++) {
        if (values[i] && typeof values[i] === "object") stack.push({ value: values[i], depth: item.depth + 1 });
      }
    }
    return true;
  }

  /* Foodpanda: only GraphQL home/list/search payloads; preserve category and filter rails. */
  if (/^https:\/\/[a-z]+\.fd-api\.com\/graphql(?:\?|$)/i.test(url)) {
    if (!body || body.length > MAX_BODY || !/[?&]query=(?:HomeFeed|ShopListingPage|PreSearchPage)(?:&|$)/.test(url)) { $done({}); return; }
    var fp = parse(body);
    if (!fp) { $done({}); return; }
    var fpChanged = false;
    var dropId = /past_order|new-restaurants|meal_for_one|low_delivery|lowest_delivery|top_chain|deals_multi_vendors|deals_near_you|fresh-grocery|discounts_deals|pro_deals|deals_and_new_vendors|popular_shops|sponsored_vendors|popular_restaurants|daily_essentials|featured-restaurants|popular-qc-vendor|^auto-product-|NEW_TO_QC|nested_product|pandadeal|lobang|time_?based|local_heroes|_campaign|drinks/i;
    var keepId = /^(category-|auto-restaurant-group)/;
    var dropPrefix = /^(manual-vendor|auto-|custom-|product-|central-|vendor-)/;
    var ok = walk(fp, function (node) {
      Object.keys(node).forEach(function (key) {
        var list = node[key];
        if (!Array.isArray(list) || !list.length || !list[0] || !list[0].__typename) return;
        var kept = list.filter(function (item) {
          if (!item) return true;
          var type = item.__typename;
          var id = String(item.id || "");
          if (type === "CampaignCarouselComponent" || type === "PopularSearchesComponent") return false;
          if (type === "HomePageFrontendComponent" || type === "VendorListingPageFrontendComponent") return String(item.type) === "FILTERS";
          if (type !== "SwimlaneComponent") return true;
          if (keepId.test(id)) return true;
          if (dropId.test(id)) return false;
          return !dropPrefix.test(id);
        });
        if (kept.length !== list.length) { node[key] = kept; fpChanged = true; }
      });
    }, 45000, 40);
    if (!ok) { $done({}); return; }
    finishObject(fp, fpChanged); return;
  }

  /* Poizon: narrow response route ownership for My, discovery, tabs, search and orders. */
  if (/^https?:\/\/app\.dewu\.com\//i.test(url)) {
    if (!body || body.length > MAX_BODY) { $done({}); return; }
    var dw = parse(body);
    if (!dw || !dw.data) { $done({}); return; }
    var d = dw.data, changed = false;
    if (/api\/v1\/app\/biz-aggregate\/me\/user-index/.test(url) && Array.isArray(d.modules)) {
      var before = d.modules.length;
      d.modules = d.modules.filter(function (m) { return !m || ["creatorCenter", "wallet", "merchant", "discountCoupon", "toolBox"].indexOf(m.key) < 0; });
      changed = d.modules.length !== before;
      d.modules.forEach(function (m) {
        if (!m) return;
        if (m.key === "order" && m.data && Array.isArray(m.data.cards)) { if (m.data.cards.length) changed = true; m.data.cards = []; }
        if (m.key === "leadTools" && m.data && Array.isArray(m.data.menus)) {
          m.data.menus.forEach(function (menu) {
            if (menu && menu.ext && menu.ext.carouselArea) { delete menu.ext.carouselArea; changed = true; if (!Object.keys(menu.ext).length) delete menu.ext; }
          });
        }
      });
      walk(d.modules, function (node) {
        ["smallFootmark", "recommendProductInfo", "noteDesc", "performanceCopywriting"].forEach(function (key) { if (remove(node, key)) changed = true; });
        if (node.noteHeader && remove(node, "noteHeader")) changed = true;
      }, 45000, 40);
    } else if (/identify-discovery\/v1\/discovery\/index/.test(url) && Array.isArray(d.groups)) {
      var groups = [];
      d.groups.forEach(function (group) {
        if (!group) return;
        var items = Array.isArray(group.items) ? group.items : [];
        var keep = items.filter(function (it) { return !it || [5, 6, 8, 9].indexOf(it.entryId) < 0; });
        if (keep.length !== items.length) changed = true;
        if (keep.length) { group.items = keep; groups.push(group); } else changed = true;
      });
      d.groups = groups;
    } else if (/sns-rec\/v1\/du-tab/.test(url)) {
      ["second", "secondMoreV2"].forEach(function (key) {
        if (!Array.isArray(d[key])) return;
        var old = d[key].length;
        d[key] = d[key].filter(function (tab) {
          if (!tab) return true;
          return ["tagChanllenge", "tab_video_new"].indexOf(String(tab.cId)) < 0 && tab.cType !== 2 && !/运营频道|玉龙出场/.test(String(tab.name || ""));
        });
        if (d[key].length !== old) changed = true;
      });
    } else if (/api\/v1\/app\/index\/ice\/purchase-tab\/list/.test(url) && Array.isArray(d)) {
      var oldTabs = d.length;
      dw.data = d.filter(function (tab) { return !tab || tab.tabType !== 1; });
      changed = dw.data.length !== oldTabs;
    } else if (/search\/lexicon\/v3\/background_words/.test(url)) {
      walk(d, function (node) {
        Object.keys(node).forEach(function (key) {
          var list = node[key];
          if (Array.isArray(list) && list.length && list[0] && typeof list[0] === "object" && ("word" in list[0] || "content" in list[0] || "displayQuery" in list[0])) {
            node[key] = []; changed = true;
          }
        });
      }, 20000, 30);
      if (Array.isArray(d.embedWords) && d.embedWords.length) { d.embedWords = []; changed = true; }
    } else if (/sns-rec\/v1\/search\/word-skip\/new-list/.test(url)) {
      ["list", "wantList", "llmWantList", "backgroundList"].forEach(function (key) { if (clear(d, key)) changed = true; });
      ["requestId", "backgroundRequestId"].forEach(function (key) { if (d[key] !== "") { d[key] = ""; changed = true; } });
    } else if (/sns-rec\/v1\/search\/content-tabs/.test(url)) {
      if (clear(d, "tabList")) changed = true;
    } else if (/sns-rec\/v1\/search\/hotword-list/.test(url)) {
      ["list", "videoList", "topicList"].forEach(function (key) { if (clear(d, key)) changed = true; });
    } else if (/search\/lexicon\/v1\//.test(url)) {
      walk(d, function (node) {
        Object.keys(node).forEach(function (key) {
          var list = node[key];
          if (Array.isArray(list) && list.length && list[0] && typeof list[0] === "object" && ("word" in list[0] || "content" in list[0] || "displayQuery" in list[0])) { node[key] = []; changed = true; }
        });
      }, 20000, 30);
      ["rankList", "searchHotWordList", "embedWords", "outWords"].forEach(function (key) { if (clear(d, key)) changed = true; });
      ["requestId", "request_id"].forEach(function (key) { if (d[key] !== "") { d[key] = ""; changed = true; } });
    } else if (/sns-dp\/v1\/order\/info-agg/.test(url)) {
      if (remove(d, "freeOrder")) changed = true;
    } else if (/api\/v1\/app\/biz-aggregate\/order\/buyerOrderList\/agg/.test(url) && Array.isArray(d.orderList)) {
      d.orderList.forEach(function (order) {
        if (!order) return;
        if (Array.isArray(order.commonNoteList)) {
          var oldNotes = order.commonNoteList.length;
          order.commonNoteList = order.commonNoteList.filter(function (it) {
            return !!it && !it.recommendProductInfo && it.type !== 10 && JSON.stringify(it).indexOf("为你推荐") < 0;
          });
          if (order.commonNoteList.length !== oldNotes) changed = true;
        }
      });
      walk(d.orderList, function (node) {
        ["smallFootmark", "recommendProductInfo", "noteDesc", "performanceCopywriting", "noteHeader"].forEach(function (key) { if (remove(node, key)) changed = true; });
      }, 45000, 40);
    }
    finishObject(dw, changed); return;
  }

  /* Haidilao: fixed schema responses for five app-specific promotional endpoints. */
  if (/^https:\/\/superapp(?:-public)?\.kiwa-tech\.com\//i.test(url)) {
    var empty = '{"success":true,"msg":null,"code":"ok","data":[]}';
    if (/\/app\/(?:screenAds\/v2\/queryValidAds|ads\/selectList)|\/activity\/wxapp\/(?:card\/activity\/dialog\/benefit\/v3show|member\/task\/first\/list)/.test(url)) {
      $done({ body: empty }); return;
    }
    if (/\/activity\/wxapp\/offline\/activity\/list/.test(url)) {
      $done({ body: '{"success":true,"msg":null,"code":"ok","data":{"totalCount":0,"pageSize":999,"totalPage":0,"currPage":1,"list":[]}}' }); return;
    }
  }

  /* 3HK: remove Candy Crush event banners and disable Travel AI config flags. */
  if (/^https:\/\/capps\.three\.com\.hk\/My3App\/(?:banner|appConfig)(?:\?|$)/i.test(url)) {
    if (!body || body.length > 500000) { $done({}); return; }
    var three = parse(body);
    if (!three) { $done({}); return; }
    var threeChanged = false;
    if (/\/banner(?:\?|$)/.test(url) && three.data && Array.isArray(three.data.bannerList)) {
      var oldBanner = three.data.bannerList.length;
      three.data.bannerList = three.data.bannerList.filter(function (item) {
        var text = "";
        try { text = JSON.stringify(item).toLowerCase(); } catch (e) {}
        return text.indexOf("gamifycandycrush") < 0 && text.indexOf("christmas") < 0 && text.indexOf("crush") < 0;
      });
      threeChanged = three.data.bannerList.length !== oldBanner;
    } else if (/\/appConfig(?:\?|$)/.test(url)) {
      var okThree = walk(three, function (node) {
        if (node.type === "IS_TRAVEL_AI_DISABLED" && node.value !== "Y") { node.value = "Y"; threeChanged = true; }
        if (node.type === "TRAVEL_AI_LIST" && (!Array.isArray(node.value) || node.value.length)) { node.value = []; threeChanged = true; }
      }, 10000, 30);
      if (!okThree) { $done({}); return; }
    }
    finishObject(three, threeChanged); return;
  }

  /* Starbucks: AES-256-CBC/Base64 payloads use Loon native crypto, not a JS AES loop. */
  function bytesFromAscii(value) {
    var out = new Uint8Array(value.length);
    for (var i = 0; i < value.length; i++) out[i] = value.charCodeAt(i) & 255;
    return out;
  }
  function base64Decode(value) {
    var alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    var text = String(value || "").replace(/\s/g, "").replace(/-/g, "+").replace(/_/g, "/").replace(/=+$/, "");
    if (!text || text.length > 1400000 || text.length % 4 === 1) return null;
    var out = [], buffer = 0, bits = 0;
    for (var i = 0; i < text.length; i++) {
      var n = alphabet.indexOf(text.charAt(i));
      if (n < 0) return null;
      buffer = (buffer << 6) | n; bits += 6;
      if (bits >= 8) { bits -= 8; out.push((buffer >> bits) & 255); }
    }
    return new Uint8Array(out);
  }
  function base64Encode(bytes) {
    var alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    var out = "";
    for (var i = 0; i < bytes.length; i += 3) {
      var a = bytes[i], hasB = i + 1 < bytes.length, hasC = i + 2 < bytes.length;
      var b = hasB ? bytes[i + 1] : 0, c = hasC ? bytes[i + 2] : 0;
      out += alphabet.charAt(a >> 2);
      out += alphabet.charAt(((a & 3) << 4) | (b >> 4));
      out += hasB ? alphabet.charAt(((b & 15) << 2) | (c >> 6)) : "=";
      out += hasC ? alphabet.charAt(c & 63) : "=";
    }
    return out;
  }
  function utf8Bytes(text) { return new TextEncoder().encode(text); }
  function utf8Text(bytes) { return new TextDecoder("utf-8").decode(bytes); }
  function starDecrypt(value) {
    var cipher = base64Decode(value);
    if (!cipher || !cipher.length || cipher.length % 16) return null;
    try {
      var plain = $crypto.aes.decrypt(cipher, { mode: "cbc", key: bytesFromAscii("53a8ac0c7764b962103226addd259e87"), iv: bytesFromAscii("0123456789abcdef"), padding: "pkcs7" });
      return utf8Text(plain);
    } catch (e) { return null; }
  }
  function starEncrypt(value) {
    try {
      var encrypted = $crypto.aes.encrypt(utf8Bytes(value), { mode: "cbc", key: bytesFromAscii("53a8ac0c7764b962103226addd259e87"), iv: bytesFromAscii("0123456789abcdef"), padding: "pkcs7" });
      return base64Encode(encrypted.ciphertext);
    } catch (e) { return null; }
  }
  function starClean(obj, path) {
    if (!obj || typeof obj !== "object") return false;
    var changed = false, d = obj.data;
    if (path === "app-config/full" && Array.isArray(d)) {
      d.forEach(function (item) {
        if (!item || !item.config) return;
        if (item.category === "SF_LAUNCH_PAGE" || item.category === "ADS") {
          item.config.hasUpdate = true; item.config.useDefault = false; item.config.version = "0";
          item.config.data = item.category === "ADS" && item.config.data && !Array.isArray(item.config.data) ? {} : [];
          changed = true;
        }
      });
    } else if (path.indexOf("event/promotion/distribution") >= 0 && d && Array.isArray(d.contents)) {
      var old = d.contents.length;
      d.contents = d.contents.filter(function (item) {
        if (!item) return false;
        var type = String(item.type || "").toLowerCase(), booth = String(item.boothId || "");
        return type !== "popup" && !/popup/i.test(booth) &&
          ["homeMiddleInline", "homeBottomInline", "homeBottomFloating", "meMidInline", "mopMenuAboveInline", "modMenuAboveInline", "mopMenuTopInline", "modMenuTopInline"].indexOf(booth) < 0;
      });
      changed = d.contents.length !== old;
    } else if (/bff2\/(?:api\/)?home\/v2/.test(path) && d && typeof d === "object") {
      if (d.marketAutoComponent && Array.isArray(d.marketAutoComponent.contents) && d.marketAutoComponent.contents.length) { d.marketAutoComponent.contents = []; changed = true; }
      ["newProduct", "miniNewProduct", "starNews"].forEach(function (key) { if (remove(d, key)) changed = true; });
      if (clear(d, "interestSpace")) changed = true;
    } else if (/bff2\/user\/account\/profile/.test(path) && d && typeof d === "object") {
      if (d.minePopup && clear(d.minePopup, "contents")) changed = true;
      ["benefits", "aggregatedBanner"].forEach(function (key) { if (remove(d, key)) changed = true; });
    } else if (/getRecommendStarNews/.test(path)) {
      changed = remove(obj, "data");
    } else if (/mine\/info/.test(path) && d && typeof d === "object") {
      if (clear(d, "bannerData")) changed = true;
    } else if (/bff2\/marketing\/banners/.test(path)) {
      if (Array.isArray(d) && d.length) { obj.data = []; changed = true; }
      else if (d && clear(d, "contents")) changed = true;
    }
    return changed;
  }
  if (/^https:\/\/bff\.starbucks\.com\.cn\//i.test(url)) {
    if (!body || body.length > MAX_BODY) { $done({}); return; }
    if (/bff2\/merge\/(?:mop|mod)\/store-menu/.test(url)) {
      var sseChanged = false;
      var sseOut = body.replace(/(event:\s*banners\r?\ndata:\s*)([^\r\n]+)/g, function (match, prefix, payload) {
        var inner = payload.trim(), quoted = inner.length > 1 && inner.charAt(0) === '"' && inner.charAt(inner.length - 1) === '"';
        if (quoted) inner = inner.slice(1, -1);
        var plain = /^[\[{]/.test(inner), decoded = plain ? inner : starDecrypt(inner);
        var obj = decoded && parse(decoded);
        if (!obj || !obj.data || !Array.isArray(obj.data.contents) || !obj.data.contents.length) return match;
        obj.data.contents = [];
        var encoded = plain ? JSON.stringify(obj) : starEncrypt(JSON.stringify(obj));
        if (!encoded) return match;
        sseChanged = true;
        return prefix + (quoted ? '"' + encoded + '"' : encoded);
      });
      $done(sseChanged ? { body: sseOut } : {}); return;
    }
    var path = url.split("?")[0];
    var plainBody = /^[\s]*[\[{]/.test(body);
    var decodedStar = plainBody ? body : starDecrypt(body.trim());
    var star = decodedStar && parse(decodedStar);
    if (!star) { $done({}); return; }
    var changedStar = starClean(star, path);
    if (!changedStar) { $done({}); return; }
    var outStar = JSON.stringify(star);
    if (!plainBody) {
      outStar = starEncrypt(outStar);
      if (!outStar) { $done({}); return; }
    }
    $done({ body: outStar }); return;
  }

  /* Atour: page modules and member benefits with per-feature switches. */
  if (/^https:\/\/(?:api2\.yaduo\.com|user-gateway\.yaduo\.com)\//i.test(url)) {
    if (/atourlife\/activity\/appLaunch/.test(url)) { $done({ body: '{"result":[],"retcode":0,"retmsg":"操作成功"}' }); return; }
    if (/atourlife\/material\/listMaterials/.test(url)) { $done({ body: '{"success":true,"msg":null,"code":"ok","data":[]}' }); return; }
    if (!body || body.length > MAX_BODY) { $done({}); return; }
    var at = parse(body);
    if (!at) { $done({}); return; }
    var atChanged = false, ad = at.data, ar = at.result;
    if (/home\/homeUserDataV2/.test(url) && ar && typeof ar === "object") {
      if (ar.showNewCustomerPopup !== false) { ar.showNewCustomerPopup = false; atChanged = true; }
      if (enabled("newUserGift", true)) {
        ["showNewUserRight", "newCustomerGiftDTO", "firstCustomerText"].forEach(function (key) {
          if (key === "showNewUserRight" && ar[key] !== false && Object.prototype.hasOwnProperty.call(ar, key)) { ar[key] = false; atChanged = true; }
          else if (key === "newCustomerGiftDTO" && Object.prototype.hasOwnProperty.call(ar, key) && ar[key] !== null) { ar[key] = null; atChanged = true; }
          else if (key === "firstCustomerText" && Object.prototype.hasOwnProperty.call(ar, key) && ar[key] !== "") { ar[key] = ""; atChanged = true; }
        });
      }
    } else if (/api\/hotel\/home\/resource/.test(url) && ad && typeof ad === "object") {
      if (clear(ad, "homeMarkingBanners")) atChanged = true;
      if (clear(ad, "bannerInfoList")) atChanged = true;
      if (enabled("newUserGift", true) && ad.newCustomer !== false && Object.prototype.hasOwnProperty.call(ad, "newCustomer")) { ad.newCustomer = false; atChanged = true; }
      if (enabled("homeQuickEntry", true) && clear(ad, "businessModuleDataList")) atChanged = true;
      if (enabled("homeBrand", true) && clear(ad, "atourBrandInfoList")) atChanged = true;
    } else if (/api\/hotel\/home\/recommend/.test(url) && ad && typeof ad === "object") {
      if (clear(ad, "bannerInfos")) atChanged = true;
      if (enabled("homeRecommend", true) && clear(ad, "recommendList")) atChanged = true;
      if (enabled("homeBottom", true) && clear(ad, "bottomResources")) atChanged = true;
    } else if (/api\/hotel\/search\/searchPageContent/.test(url) && ad && typeof ad === "object") {
      if (clear(ad, "bannerInfos")) atChanged = true;
      if (enabled("searchHotArea", true) && clear(ad, "hotPoiList")) atChanged = true;
    } else if (/atourlife\/member\/queryMarketingDataV2/.test(url) && ar && typeof ar === "object") {
      var keys = [];
      if (enabled("memberTask", true)) { if (clear(ar, "memberTaskList")) atChanged = true; keys.push("memberTaskList"); }
      if (enabled("memberRights", true)) {
        if (clear(ar, "memberCardList")) atChanged = true;
        if (ar.coBrandCardSwitch !== false && Object.prototype.hasOwnProperty.call(ar, "coBrandCardSwitch")) { ar.coBrandCardSwitch = false; atChanged = true; }
        if (clear(ar, "coBrandSourceDtos")) atChanged = true;
        if (clear(ar, "rightsPackageList")) atChanged = true;
        keys.push("memberCardList", "coBrandSourceDtos", "rightsPackageList");
      }
      if (enabled("memberPointHotel", true)) { if (ar.pointExchangeCard !== null && Object.prototype.hasOwnProperty.call(ar, "pointExchangeCard")) { ar.pointExchangeCard = null; atChanged = true; } keys.push("pointExchangeCard"); }
      if (enabled("memberPointMall", true)) { if (ar.pointMallCard !== null && Object.prototype.hasOwnProperty.call(ar, "pointMallCard")) { ar.pointMallCard = null; atChanged = true; } keys.push("pointMallCard"); }
      if (keys.length && Array.isArray(ar.sortMap)) {
        var oldSort = ar.sortMap.length;
        ar.sortMap = ar.sortMap.filter(function (item) { return !item || keys.indexOf(item.key) < 0; });
        if (ar.sortMap.length !== oldSort) atChanged = true;
      }
    }
    finishObject(at, atChanged); return;
  }

  /* Jin Jiang: response modules and a narrowly body-matched nearby-hotel request. */
  if (/^https:\/\/(?:hwy-gapi|booking|sensors-ma|agents)\.bestwehotel\.com\//i.test(url)) {
    if (!res) {
      if (/\/proxy\/trip-search\/search\/findHotel/.test(url) && enabled("jjDetailNearby", true)) {
        var requestBody = req.body;
        var requestObj = typeof requestBody === "string" ? parse(requestBody) : null;
        if (requestObj && requestObj.notCollectData === true && requestObj.pageSize === 5 && requestObj.sort === 12) {
          $done({ response: { status: 200, headers: { "Content-Type": "application/json;charset=UTF-8" }, body: '{"msgCode":100,"message":"请求成功","result":{"data":[]}}' } }); return;
        }
      }
      $done({}); return;
    }
    if (/\/message\/adLabel\/v2\/getAdList/.test(url)) { $done({ body: '{"code":"0","msg":null,"result":null}' }); return; }
    if (/\/message\/alert(?:\?|$)/.test(url)) { $done({ body: '{"code":"0","msg":null,"result":[]}' }); return; }
    if (/\/booking-agent\/booking\/question\/list/.test(url) && enabled("jjAiAssistant", true)) { $done({ body: '{"code":"0","message":null,"result":{"title":"","questions":[]}}' }); return; }
    if (!body || body.length > MAX_BODY) { $done({}); return; }
    var jj = parse(body);
    if (!jj) { $done({}); return; }
    var jjChanged = false, result = jj.result;
    function shouldDropForm(code) {
      if (!code || typeof code !== "string") return false;
      return code === "inSide_floating" ||
        (enabled("jjHomeTopBanner", true) && (code === "home_top_banner" || code.indexOf("home_top_banner_") === 0)) ||
        (enabled("jjAiAssistant", true) && (code === "home_bookassistant_button" || code.indexOf("home_bookassistant_button_") === 0)) ||
        (enabled("jjHomeMemberDay", true) && ["member_day_subscribe", "member_information_v5"].some(function (x) { return code === x || code.indexOf(x + "_") === 0; })) ||
        (enabled("jjHomeMemberCards", true) && (code === "home_membership_benefits" || code.indexOf("home_membership_benefits_") === 0)) ||
        (enabled("jjHomeHighlights", true) && (code === "home_highlights" || code.indexOf("home_highlights_") === 0)) ||
        (enabled("jjMinePlusCard", true) && (code === "jjh_member_plus" || code.indexOf("jjh_member_plus_") === 0));
    }
    if (/\/cli\/app\/frame\/v1\/flist/.test(url) && Array.isArray(result)) {
      var oldForms = result.length;
      jj.result = result.filter(function (item) { return !item || !shouldDropForm(item.frmCode); });
      jjChanged = jj.result.length !== oldForms;
    } else if (/\/cli\/app\/frame\/v1\/fdetail/.test(url) && result && typeof result === "object" && shouldDropForm(result.frmCode)) {
      jj.result = {}; jjChanged = true;
    } else if (/\/api\/v2\/sfo\/user_popup_configs/.test(url) && Array.isArray(jj.popup_plans)) {
      if (jj.popup_plans.length) { jj.popup_plans = []; jjChanged = true; }
    }
    finishObject(jj, jjChanged); return;
  }

  /* Hilton: current GraphQL and Braze paths; retain older wcprd splash rule as-is. */
  if (/^https:\/\/(?:digital\.hilton\.com\.cn|sdk\.iad-05\.braze\.com)\//i.test(url)) {
    if (/\/api\/v3\/template/.test(url)) { $done({ body: "{}" }); return; }
    var typeMatch = /[?&]type=([^&]+)/.exec(url);
    var type = typeMatch ? decodeURIComponent(typeMatch[1]) : "";
    if (/digital\.hilton\.com\.cn\/app-middleware\/graphql/.test(url) && (type === "splashAd" || type === "promotionSlots")) {
      $done({ body: '{"data":{"marketingActivities":[]}}' }); return;
    }
    if (!body || body.length > MAX_BODY) { $done({}); return; }
    var hi = parse(body);
    if (!hi) { $done({}); return; }
    var hiChanged = false, hd = hi.data;
    if (/\/api\/v3\/data/.test(url)) {
      if (Array.isArray(hi.triggers) && hi.triggers.length) { hi.triggers = []; hiChanged = true; }
      if (hi.triggers_checksums && hi.triggers_checksums.id && Object.keys(hi.triggers_checksums.id).length) { hi.triggers_checksums.id = {}; hiChanged = true; }
      if (hi.config && typeof hi.config === "object") {
        if (hi.config.banners && hi.config.banners.enabled !== false) { hi.config.banners.enabled = false; hiChanged = true; }
        if (hi.config.content_cards && hi.config.content_cards.enabled !== false) { hi.config.content_cards.enabled = false; hiChanged = true; }
      }
    } else if (/\/api\/v3\/content_cards\/sync/.test(url)) {
      if (Array.isArray(hi.cards) && hi.cards.length) { hi.cards = []; hiChanged = true; }
    } else if (/digital\.hilton\.com\.cn\/app-middleware\/graphql/.test(url)) {
      if (type === "homeLayoutConfig" && hd && hd.layoutConfig && hd.layoutConfig.body && Array.isArray(hd.layoutConfig.body.children)) {
        var hidden = [];
        if (enabled("hiltonHomeTopBanner", true)) hidden.push("IOS_KEY_COMMERICAL_BANNERS");
        if (enabled("hiltonHomeSelected", true)) hidden.push("IOS_HOME_UGC_INFO");
        if (enabled("hiltonHomePopularDest", true)) hidden.push("IOS_POPULAR_DESTINATIONS");
        if (enabled("hiltonHomeNewHotels", true)) hidden.push("IOS_NEW_HOTELS");
        var beforeChildren = hd.layoutConfig.body.children.length;
        hd.layoutConfig.body.children = hd.layoutConfig.body.children.filter(function (child) { return !child || hidden.indexOf(child.type) < 0; });
        hiChanged = hd.layoutConfig.body.children.length !== beforeChildren;
      } else if (type === "queryNewHotels" && enabled("hiltonHomeNewHotels", true) && hd && hd.CTAResources && hd.CTAResources.newHotels) {
        var newHotels = hd.CTAResources.newHotels;
        if (Array.isArray(newHotels.hotels) && newHotels.hotels.length) { newHotels.hotels = []; hiChanged = true; }
        if (newHotels.campaignEntry) { newHotels.campaignEntry = null; hiChanged = true; }
      } else if (type === "MemberZone" && hd && hd.CTAResources && Array.isArray(hd.CTAResources.memberZone)) {
        var keepTypes = ["promotionBanner"];
        if (enabled("hiltonAccountBenefits", true)) keepTypes.push("benefits");
        if (enabled("hiltonAccountPoints", true)) keepTypes.push("earnPoint", "burnPoint");
        var beforeZone = hd.CTAResources.memberZone.length;
        hd.CTAResources.memberZone = hd.CTAResources.memberZone.filter(function (item) { return !item || keepTypes.indexOf(item.type) < 0; });
        hiChanged = hd.CTAResources.memberZone.length !== beforeZone;
      } else if (type === "getPopularCities" && enabled("hiltonSearchHotCities", true) && hd && Array.isArray(hd.collectionsOfPoiPlaces)) {
        if (hd.collectionsOfPoiPlaces.length) { hd.collectionsOfPoiPlaces = []; hiChanged = true; }
      } else if (type === "hotel" && hd && hd.hotel && hd.hotel.extended && Array.isArray(hd.hotel.extended.promotions)) {
        if (hd.hotel.extended.promotions.length) { hd.hotel.extended.promotions = []; hiChanged = true; }
      }
    }
    finishObject(hi, hiChanged); return;
  }

  $done({});
})();
