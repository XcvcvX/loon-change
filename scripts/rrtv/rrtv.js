// loon-change: RRTV lightweight runtime and response fast paths v1; upstream zirawell/R-Store@069786488c64265db1aac0793d39b92ecb31f216
/********************************
RRTV Remove Ads - Version 1.0
Checkout Source - https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/rrtv_json.js
Please note that you may need to reinstall app for script to work.

QuantumultX rewrite link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/QuanX/Adblock/App/R/人人视频/rewrite/rrtv.conf

Surge module link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/App/R/人人视频/rrtv.sgmodule
********************************/

function createLoonRuntime(name) {
  return {
    isResponse: typeof $response !== "undefined" && $response !== null,
    request: typeof $request !== "undefined" ? $request : {},
    response: typeof $response !== "undefined" ? $response : {},
    logError(error) {
      console.log("[" + name + "] " + error);
    },
    logWarning(message) {
      console.log("[" + name + "] " + message);
    },
    done(value) {
      if (arguments.length === 0) $done();
      else $done(value);
    }
  };
}const scriptName = "RRTV";
if (!$response || !$response.body) {
  $done({});
} else {
// loon-change: RRTV pre-runtime supported-route guard v1
const requestUrl = typeof $request !== "undefined" && $request ? ($request.url || "") : "";
let route = 0;
if (requestUrl.includes("/v3plus/index/channel?pageNum=1&position=CHANNEL_INDEX")) route = 1;
else if (requestUrl.includes("/app/config/h5NativeBar")) route = 2;
else if (requestUrl.includes("/v3plus/index/channel?pageNum=1&position=CHANNEL_MY")) route = 3;
else if (requestUrl.includes("/ad/getAll")) route = 4;
else if (requestUrl.includes("/drama/detail?")) route = 5;
else if (requestUrl.includes("/watch/v4")) route = 6;
else if (requestUrl.includes("/user/personal")) route = 7;
else if (requestUrl.includes("/level/info")) route = 8;
if (route === 0) {
  $done({});
} else {
const magicJS = createLoonRuntime(scriptName);
// loon-change: RRTV single-pass route dispatch v2

let compactRrtvHomeSections;
if (route === 1) {
  // loon-change: RRTV homepage callback-free section compaction v1
  compactRrtvHomeSections = function compactRrtvHomeSections(sections) {
    let write = 0;
    const length = sections.length;
    for (let read = 0; read < length; read++) {
      const section = sections[read];
      const sectionType = section.sectionType;
      if (sectionType !== "AD" && sectionType !== "SINGLE_IMAGE" && sectionType !== "SHORT_VIDEO") {
        if (write !== read) sections[write] = section;
        write++;
      }
    }
    if (write === length) return false;
    sections.length = write;
    return true;
  };
}

let rewritePlaybackFlags;
if (route === 5 || route === 6) {
  // loon-change: RRTV playback rewrite helper route-local init v1
  const playbackFlags = /currentQuality":"\w+|canPlay":false|canShowVip":true|externalAds":true/g;
  rewritePlaybackFlags = function rewritePlaybackFlags(body) {
    const rewritten = body.replace(playbackFlags, match => {
      if (match.startsWith('currentQuality":"')) return 'currentQuality":"AI_OD';
      if (match === 'canPlay":false') return 'canPlay":true';
      if (match === 'canShowVip":true') return 'canShowVip":false';
      return 'externalAds":false';
    });
    return rewritten === body ? null : rewritten;
  };
}

if (route === 2 || route === 3 || route === 7 || route === 8) {
  // loon-change: RRTV unchanged static response field guard v1
  magicJS.sameRrtvJsonValue = function sameRrtvJsonValue(left, right, depth) {
    if (left === right) return true;
    if (depth > 32 || left === null || right === null || typeof left !== "object" || typeof right !== "object") return false;
    const leftIsArray = Array.isArray(left);
    if (leftIsArray !== Array.isArray(right)) return false;
    if (leftIsArray) {
      if (left.length !== right.length) return false;
      for (let index = 0; index < left.length; index++) {
        if (!magicJS.sameRrtvJsonValue(left[index], right[index], (depth || 0) + 1)) return false;
      }
      return true;
    }
    const leftKeys = Object.keys(left);
    const rightKeys = Object.keys(right);
    if (leftKeys.length !== rightKeys.length) return false;
    for (let index = 0; index < leftKeys.length; index++) {
      const key = leftKeys[index];
      if (!Object.prototype.hasOwnProperty.call(right, key) ||
          !magicJS.sameRrtvJsonValue(left[key], right[key], (depth || 0) + 1)) return false;
    }
    return true;
  };
}

(() => {
  let body = null;
  if (magicJS.isResponse) {
    switch (route) {
        //首页去广告
      case 1:
        try {
          let obj = JSON.parse(magicJS.response.body);
          //delete obj.data.bannerTop;
          const sectionsChanged = compactRrtvHomeSections(obj.data.sections);
          if (sectionsChanged) body = JSON.stringify(obj);
        } catch (err) {
          magicJS.logError(`首页去广告出现异常：${err}`);
        }
        break;
        //去除广场
      case 2:
        try {
          let obj = JSON.parse(magicJS.response.body);
          const nextHomeBarPage = [{
            "darkSelPag": "http://img.rr.tv/barSelpag/20210310/o_1615343956536.pag",
            "selPag": "http://img.rr.tv/barSelpag/20210310/o_1615343961034.pag",
            "pageType": 0,
            "darkUnselImg": "http://img.rr.tv/cover/20210310/o_1615343982560.png",
            "webUrl": "",
            "selImg": "http://img.rr.tv/cover/20210310/o_1615343977931.png",
            "unselImg": "http://img.rr.tv/cover/20210310/o_1615343979417.png",
            "name": "首页",
            "index": 1,
            "nativeAlias": "home",
            "darkSelImg": "http://img.rr.tv/cover/20210310/o_1615343985261.png"
          }, {
            "darkSelPag": "http://img.rr.tv/barSelpag/20210310/o_1615344101664.pag",
            "selPag": "http://img.rr.tv/barSelpag/20210310/o_1615344101761.pag",
            "pageType": 0,
            "darkUnselImg": "http://img.rr.tv/cover/20210310/o_1615344088886.png",
            "webUrl": "",
            "selImg": "http://img.rr.tv/cover/20210310/o_1615344085709.png",
            "unselImg": "http://img.rr.tv/cover/20210310/o_1615344087390.png",
            "name": "快看",
            "index": 2,
            "nativeAlias": "amwayVideo",
            "darkSelImg": "http://img.rr.tv/cover/20210310/o_1615344091229.png"
          }, {
            "darkSelPag": "http://img.rr.tv/barSelpag/20210310/o_1615344145409.pag",
            "selPag": "http://img.rr.tv/barSelpag/20210310/o_1615344143099.pag",
            "pageType": 0,
            "darkUnselImg": "http://img.rr.tv/img/img/20211013/o_ca5e3b6ce6b747e992789e55222445f2.png",
            "webUrl": "",
            "selImg": "http://img.rr.tv/img/img/20211013/o_14667f24618841a1906fbb2233b8869a.png",
            "unselImg": "http://img.rr.tv/img/img/20211013/o_963933dfc49b4c8bab6e3b36a8a2b42b.png",
            "name": "VIP",
            "index": 3,
            "nativeAlias": "vip",
            "darkSelImg": "http://img.rr.tv/img/img/20211013/o_ad54fb0336764d38910304488804f2a1.png"
          }, {
            "darkSelPag": "http://img.rr.tv/barSelpag/20210310/o_1615344154522.pag",
            "selPag": "http://img.rr.tv/barSelpag/20210310/o_1615344153652.pag",
            "pageType": 0,
            "darkUnselImg": "http://img.rr.tv/img/img/20211013/o_e35b6941e4a0429486cd5b535337544f.png",
            "webUrl": "",
            "selImg": "http://img.rr.tv/img/img/20211013/o_2e5efef7fd654e3ea8a60e3e719e6e8c.png",
            "unselImg": "http://img.rr.tv/img/img/20211013/o_7492019b1603486383733b7154e967b3.png",
            "name": "我的",
            "index": 4,
            "nativeAlias": "my",
            "darkSelImg": "http://img.rr.tv/img/img/20211013/o_f98a74489e3d4dc9bf8651eea65b949e.png"
          }];
          if (!magicJS.sameRrtvJsonValue(obj.data.homeBarPage, nextHomeBarPage)) {
            obj.data.homeBarPage = nextHomeBarPage;
            body = JSON.stringify(obj);
          }
        } catch (err) {
          magicJS.logError(`广场去广告出现异常：${err}`);
        }
        break;
        //去除商城广告
      case 3:
        try {
          let obj = JSON.parse(magicJS.response.body);
          const nextMySections = [{
            "id": 2541,
            "sectionType": "MAGIC_CUBE",
            "displayTitle": "1",
            "startTime": null,
            "position": 23,
            "display": "SCROLL",
            "moreText": "",
            "sectionContents": [{
              "feeMode": null,
              "pictureHeight": null,
              "targetId": "rrspjump://webview?url=http%3A%2F%2Fmobile.rr.tv%2FappWeb%2F%23%2FbugList",
              "id": 34,
              "pictureWidth": null,
              "title": "帮助反馈",
              "targetType": "H5",
              "sectionId": 2541,
              "orderNum": 1,
              "subTitle": null,
              "icon": "http://img.rr.tv/cover/20210201/o_1612169512400.png"
            }, {
              "feeMode": null,
              "pictureHeight": null,
              "targetId": "rrspjump://webview?url=http%3A%2F%2Fmobile.rr.tv%2Fmission%2F%23%2Fachievement%2Fcenter",
              "id": 35,
              "pictureWidth": null,
              "title": "成就中心",
              "targetType": "H5",
              "sectionId": 2541,
              "orderNum": 2,
              "subTitle": null,
              "icon": "http://img.rr.tv/cover/20210201/o_1612169790308.png"
            },],
            "endTime": null,
            "targetType": null,
            "sequence": 3,
            "name": "其他",
            "targetId": "rrspjump://empty"
          }];
          if (!magicJS.sameRrtvJsonValue(obj.data.sections, nextMySections)) {
            obj.data.sections = nextMySections;
            body = JSON.stringify(obj);
          }
        } catch (err) {
          magicJS.logError(`商城去广告出现异常：${err}`);
        }
        break;
        //rrtv_ad_getall
      case 4:
        try {
          let obj = JSON.parse(magicJS.response.body);
          // loon-change: RRTV ad-list in-place clearing v1
          const adList = obj.data.adList;
          const adListLength = adList.length;
          if (adListLength !== 0) {
            if (Array.isArray(adList)) adList.length = 0;
            else obj.data.adList = [];
            body = JSON.stringify(obj);
          }
        } catch (err) {
          magicJS.logError(`ad_getall去广告出现异常：${err}`);
        }
        break;
        //rrtv_drama
      case 5:
        try {
          body = rewritePlaybackFlags(magicJS.response.body);
        } catch (err) {
          magicJS.logError(`drama去广告出现异常：${err}`);
        }
        break;
        //rrtv_watch_4
      case 6:
        try {
          body = rewritePlaybackFlags(magicJS.response.body);
        } catch (err) {
          magicJS.logError(`watch_4去广告出现异常：${err}`);
        }
        break;
        //rrtv_pro
      case 7:
        try {
          let obj = JSON.parse(magicJS.response.body);
          const user = obj.data.user;
          let responseChanged = false;
          const nextMedalList = [{
            "name": "大魔王",
            "endTime": "2099-02-22 02:44:53",
            "imgUrl": "http://img.rr.tv/cover/20200424/o_1587720799676.png",
            "id": 1
          }];
          if (!magicJS.sameRrtvJsonValue(user.medalList, nextMedalList)) {
            user.medalList = nextMedalList;
            responseChanged = true;
          }
          const nextPrivilegeList = [{
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "video",
            "action": "play",
            "function": "originalPainting",
            "func": "originalPainting",
            "description": "解锁原画",
            "icon": "jiesuoyuanhua",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "mall",
            "action": "sale",
            "function": "mallDiscount",
            "func": "mallDiscount",
            "description": "龙醇商城九折",
            "icon": "longchunshangcheng",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "article",
            "action": "write",
            "function": "highLight",
            "func": "highLight",
            "description": "高亮发帖",
            "icon": "gaoliangfatie",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "nickName",
            "action": "show",
            "function": "nameHighLight",
            "func": "nameHighLight",
            "description": "高亮昵称",
            "icon": "gaoliangnicheng",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "comment",
            "action": "write",
            "function": "highLight",
            "func": "highLight",
            "description": "高亮评论回复",
            "icon": "huifu",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "danmu",
            "action": "send",
            "function": "superBarrageBlue",
            "func": "superBarrageBlue",
            "description": "超级弹幕",
            "icon": "chaojidanmu",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "video",
            "action": "play",
            "function": "vipVideo",
            "func": "vipVideo",
            "description": "勋章专享剧集",
            "icon": "zhuanxiangjuji",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "growth",
            "action": "play",
            "function": "0.4",
            "func": "0.4",
            "description": "看剧经验+40%",
            "icon": "jingyanzhijiacheng",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "video",
            "action": "play",
            "function": "noLimit",
            "func": "noLimit",
            "description": "看剧无限制",
            "icon": "kanjuwuxianzhi",
            "endTime": 9999987654321
          }, {
            "id": null,
            "createTimeStr": "",
            "createTime": null,
            "updateTime": null,
            "effectObject": "video",
            "action": "play",
            "function": "noAd",
            "func": "noAd",
            "description": "看剧无广告",
            "icon": "kanjuwuguanggao",
            "endTime": 9999987654321
          }];
          if (!magicJS.sameRrtvJsonValue(user.privilegeList, nextPrivilegeList)) {
            user.privilegeList = nextPrivilegeList;
            responseChanged = true;
          }
          const nextVipMedal = {
            "name": "大魔王",
            "endTime": "2099-02-22 02:44:53",
            "imgUrl": "http://img.rr.tv/cover/20200424/o_1587720799676.png",
            "id": 1,
            "isExpired": false
          };
          if (!magicJS.sameRrtvJsonValue(user.vipMedal, nextVipMedal)) {
            user.vipMedal = nextVipMedal;
            responseChanged = true;
          }
          const nextVipInfo = {"level": "1", "expiredTime": 4000000000000, "valid": true};
          if (!magicJS.sameRrtvJsonValue(user.vipInfo, nextVipInfo)) {
            user.vipInfo = nextVipInfo;
            responseChanged = true;
          }
          if (responseChanged) body = JSON.stringify(obj);
        } catch (err) {
          magicJS.logError(`pro去广告出现异常：${err}`);
        }
        break;
      case 8:
        try {
          let obj = JSON.parse(magicJS.response.body);
          const nextLevelInfo = {
            "level": "1",
            "expiredTime": 4000000000000,
            "valid": true
          };
          if (!magicJS.sameRrtvJsonValue(obj.data, nextLevelInfo)) {
            obj.data = nextLevelInfo;
            body = JSON.stringify(obj);
          }
        } catch (err) {
          magicJS.logError(`rrtv_level出现异常：${err}`);
        }
        break;
      default:
        magicJS.logWarning("触发意外的请求处理，请确认脚本或复写配置正常。");
        break;
    }
  } else {
    magicJS.logWarning("触发意外的请求处理，请确认脚本或复写配置正常。");
  }
  if (body) {
    magicJS.done({body});
  } else {
    magicJS.done();
  }
})();
}
}
