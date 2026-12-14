// TelegramFusion candidate: Meruki (挖煤姬)
// Upstream author: 杏九
// Upstream: https://github.com/xingjiu29/Meruki
// Upstream plugin commit: 65a6e184648328840b8fb89085c2cdcd3b3230b6
// Local changes: exact RPC allowlist, no-op fast paths, changed-only serialization,
// and removal of per-request diagnostic logging. Ad-removal behavior is retained.

var A = (typeof $argument === "object" && $argument) ? $argument : {};
function enabled(key) {
  var v = A[key];
  if (v === undefined || v === null || v === "") return true;
  return !(v === false || v === "false" || v === 0 || v === "0");
}
var OPT = {
  guides: enabled("guides"),
  exp: enabled("experiences"),
  zone: enabled("zones"),
  goods: enabled("goods"),
  coupon: enabled("coupon"),
  hot: enabled("hotsearch")
};

var url = ($request && $request.url) || "";
var m = url.match(/[?&]n=([A-Za-z0-9_.]+)/);
var name = m ? m[1] : "";
var TARGETS = {
  "Sig.Front.SubSite.AppMercari.GetHomeInfoV2": 1,
  "Sig.Front.SubSite.AppMercari.GetHomeGoods": 1,
  "Sig.Front.User.AppUser.GetNoticeMC": 1,
  "Sig.Front.AppFront.GetCoupons": 1,
  "Sig.Front.SubSite.App.GetHotSearchV1": 1,
  "Sig.Front.AppFront.GetOpenAd": 1
};
if (!TARGETS[name] || !$response || !$response.body) {
  $done({});
} else {
  var j;
  try {
    j = JSON.parse($response.body);
  } catch (e) {
    $done({});
  }
  if (j && typeof j === "object") {
    var changed = false;
    var d = j.data;

    if (name === "Sig.Front.SubSite.AppMercari.GetHomeInfoV2" && d && typeof d === "object") {
      var removeKeys = ["ads", "banners0", "banners1", "banners2", "banners3", "coupons", "newbie"];
      if (OPT.guides) removeKeys.push("guides");
      if (OPT.exp) removeKeys.push("experiences");
      for (var i = 0; i < removeKeys.length; i++) {
        var k = removeKeys[i];
        if (Object.prototype.hasOwnProperty.call(d, k)) {
          delete d[k];
          changed = true;
        }
      }
      if (OPT.zone) {
        if (Object.prototype.hasOwnProperty.call(d, "category_zones")) {
          delete d.category_zones;
          changed = true;
        }
        if (!Array.isArray(d.searchCat) || d.searchCat.length !== 0) {
          d.searchCat = [];
          changed = true;
        }
      }
    }

    if (name === "Sig.Front.SubSite.AppMercari.GetHomeGoods" && OPT.goods) {
      if (Array.isArray(d)) {
        if (d.length) { j.data = []; changed = true; }
      } else if (d && typeof d === "object") {
        for (var key in d) {
          if (!Object.prototype.hasOwnProperty.call(d, key)) continue;
          if (Array.isArray(d[key]) && d[key].length) {
            d[key] = [];
            changed = true;
          }
        }
        var boolKeys = ["hasMore", "hasNext", "has_next"];
        for (var b = 0; b < boolKeys.length; b++) {
          var bk = boolKeys[b];
          if (bk in d && d[bk] !== false) { d[bk] = false; changed = true; }
        }
        var countKeys = ["total", "count", "totalCount"];
        for (var c = 0; c < countKeys.length; c++) {
          var ck = countKeys[c];
          if (ck in d && d[ck] !== 0) { d[ck] = 0; changed = true; }
        }
      } else if (d !== undefined && d !== null) {
        j.data = [];
        changed = true;
      }
    }

    if (name === "Sig.Front.User.AppUser.GetNoticeMC" && d && typeof d === "object"
        && Object.prototype.hasOwnProperty.call(d, "activity")) {
      delete d.activity;
      changed = true;
    }

    if (name === "Sig.Front.AppFront.GetCoupons") {
      if (!Array.isArray(j.data) || j.data.length !== 0) {
        j.data = [];
        changed = true;
      }
      if (j.couponNum !== 0) { j.couponNum = 0; changed = true; }
    }

    if (name === "Sig.Front.SubSite.App.GetHotSearchV1") {
      if (!Array.isArray(j.data) || j.data.length !== 0) {
        j.data = [];
        changed = true;
      }
    }

    if (name === "Sig.Front.AppFront.GetOpenAd" && j.data !== null) {
      j.data = null;
      changed = true;
    }

    $done(changed ? { body: JSON.stringify(j) } : {});
  } else {
    $done({});
  }
}
