// loon-change: Meituan allocation-light response cleanup v1
// Consolidated Meituan response cleaner.
// Combines R-Store's Meituan image/mini-program handlers and the vendored
// aoomee Meituan app handlers without widening the reviewed URL inventory.
(function () {
  const url = ($request && $request.url) || "";
  const imageUrlRegex = /^https?:\/\/p\d\.meituan\.net\/linglong\//;

  // Hot-path array cleanup uses index loops: no callback or replacement-array allocation.

  // This URL/header-only branch is routed by a header-stage Script trigger.
  // Keep it separate from API routes that parse the response Body.
  if (imageUrlRegex.test(url)) {
    // loon-change: Meituan lazy helper extractAfterAt v1
    const extractAfterAt = function extractAfterAt(value) {
      const atIndex = value.lastIndexOf("@");
      return atIndex === -1 ? "-1" : value.substring(atIndex + 1);
    };
    // loon-change: Meituan lazy helper compareDimensions v1
    const compareDimensions = function compareDimensions(value) {
      const widthMatch = value.match(/(\d+)w/);
      const width = widthMatch ? parseInt(widthMatch[1], 10) : null;
      const heightMatch = value.match(/(\d+)h/);
      const height = heightMatch ? parseInt(heightMatch[1], 10) : null;
      if (width == null || height == null) return false;
      return width === height || Math.abs(width - height) === 1;
    };
    // loon-change: Meituan lazy helper cleanLinglongImage v1
    const cleanLinglongImage = function cleanLinglongImage() {
      const iconRegex1 = /\.(gif|jpg|webp|png)@(132w_96h|186w_135h|1284w|250w_0h|400w_0h|700w_0h|1200w_0h)/;
      const iconRegex2 = /%(4088h_88w|40115h_115w|4047h_189w|40157h_189w)_1e_1l\.(gif|jpg|webp|png)/;
      const urlRegex = /^https?:\/\/p\d\.meituan\.net\/linglong\/\w+\.(gif|jpg|webp|png)$/;
      let removeFlag = true;
      if (urlRegex.test(url)) {
        const headers = ($request && $request.headers) || {};
        let hasTraceKey = false;
        for (const key in headers) {
          if (Object.prototype.hasOwnProperty.call(headers, key) && /^(ai|dt|al|u)$/i.test(key)) {
            hasTraceKey = true;
            break;
          }
        }
        removeFlag = hasTraceKey;
        if (url.endsWith("@1sc")) removeFlag = false;
      } else {
        const dimStr = extractAfterAt(url);
        if (dimStr !== "-1" && compareDimensions(dimStr)) removeFlag = false;
        if (iconRegex1.test(url) || iconRegex2.test(url)) removeFlag = false;
      }
      if (removeFlag) {
        $done({ body: "", headers: "", status: "HTTP/1.1 204 No Content" });
      } else {
        $done({});
      }
    };
    cleanLinglongImage();
    return;
  }

  // loon-change: Meituan cached route dispatch v1
  const route =
    url.includes("/api/miniprogram/") ? "miniProgram" :
    url.includes("/aggroup/indexTab") ? "tabArea" :
    url.includes("/lycoris/scene/") ? "feed" :
    url.includes("/usercenter/display") ? "mine" :
    url.includes("/searchpage/defaultword") ? "defaultWord" :
    url.includes("/searchpage/hotword/city/divide/hotrecommend/") ? "hotRecommend" :
    url.includes("/assistant/getAppClientHornConfig") ? "aiSkill" :
    url.includes("/mop/entry/shoppingCartEntry") ? "shoppingCart" :
    url.includes("/entryModule/startupPicture") ? "startupPicture" : "";
  const shouldProcess = route !== "";
  if (!shouldProcess) {
    $done({});
    return;
  }

  const body = $response && $response.body;
  if (typeof body !== "string" || !body) {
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

  let changed = false;
  try {
    if (route === "miniProgram") {
      // loon-change: Meituan lazy helper cleanMiniProgram v1
      const cleanMiniProgram = function cleanMiniProgram(obj) {
        if (!obj || !obj.data) return false;
        if (Array.isArray(obj.data)) {
          const originalLength = obj.data.length;
          const items = obj.data;
          let write = 0;
          for (let read = 0; read < originalLength; read++) {
            const item = items[read];
            const name = item && item.name;
            if (name !== "首页" && name !== "神券" && name !== "我的") continue;
            if (write !== read) items[write] = item;
            write++;
          }
          if (write === originalLength) return false;
          items.length = write;
          return true;
        }
        if (obj.data.oneCentBuy) {
          delete obj.data.oneCentBuy;
          return true;
        }
        return false;
      };
      changed = cleanMiniProgram(obj);
    } else {
      // loon-change: Meituan lazy helper isObj v1
      const isObj = function isObj(value) {
        return value !== null && typeof value === "object" && !Array.isArray(value);
      };
      if (route === "tabArea") {
        // loon-change: Meituan lazy helper cleanTabArea v1
        const cleanTabArea = function cleanTabArea(obj) {
          const resource = obj && obj.data && obj.data.resource;
          if (!isObj(resource) || !Array.isArray(resource.tabArea)) return false;
          const tabs = resource.tabArea;
          const length = tabs.length;
          let write = 0;
          let hasHomepage = false;
          let hasMine = false;
          for (let read = 0; read < length; read++) {
            const tab = tabs[read];
            if (isObj(tab)) {
              if (tab.tabName === "homepage") hasHomepage = true;
              else if (tab.tabName === "mine") hasMine = true;
              if (tab.tabName === "video" || tab.tabName === "xiaotuan") continue;
            }
            if (write !== read) tabs[write] = tab;
            write++;
          }
          if (!hasHomepage || !hasMine || write === length) return false;
          tabs.length = write;
          return true;
        };
        changed = cleanTabArea(obj);
      } else if (route === "feed") {
        // loon-change: Meituan lazy helper cleanFeed v1
        const cleanFeed = function cleanFeed(obj) {
          const match = url.match(/\/lycoris\/scene\/([A-Za-z0-9_]+)/);
          if (!match || !["gwc_feed1_2265", "personalcenter_2154"].includes(match[1])) return false;
          if (!isObj(obj) || !Array.isArray(obj.data)) return false;
          obj.data = [];
          obj.bottom = true;
          if (!isObj(obj.ext)) obj.ext = {};
          obj.ext.forbidByExp = true;
          return true;
        };
        changed = cleanFeed(obj);
      } else if (route === "mine") {
        // loon-change: Meituan lazy helper cleanMine v1
        const cleanMine = function cleanMine(obj) {
          if (!isObj(obj) || !Array.isArray(obj.children)) return false;
          const children = obj.children;
          const length = children.length;
          let write = 0;
          for (let read = 0; read < length; read++) {
            const child = children[read];
            if (isObj(child) && child.name === "mine_cross_recommend") continue;
            if (write !== read) children[write] = child;
            write++;
          }
          if (write === length) return false;
          children.length = write;
          return true;
        };
        changed = cleanMine(obj);
      } else if (route === "defaultWord") {
        // loon-change: Meituan lazy helper cleanDefaultWord v1
        const cleanDefaultWord = function cleanDefaultWord(obj) {
          const response = obj && obj.searchIntroduceResponse;
          if (!isObj(response)) return false;
          let changed = false;
          const defaultWord = response.defaultWordRes;
          if (isObj(defaultWord) && Array.isArray(defaultWord.defaultWordItems) &&
              defaultWord.defaultWordItems.length) {
            defaultWord.defaultWordItems.length = 0;
            changed = true;
          }
          if (Array.isArray(response.HotWordInfos) && response.HotWordInfos.length) {
            response.HotWordInfos.length = 0;
            changed = true;
          }
          return changed;
        };
        changed = cleanDefaultWord(obj);
      } else if (route === "hotRecommend") {
        // loon-change: Meituan lazy helper cleanHotRecommend v1
        const cleanHotRecommend = function cleanHotRecommend(obj) {
          const data = obj && obj.data;
          if (!isObj(data) || !Array.isArray(data.segmentsV2)) return false;
          let changed = false;
          const segments = data.segmentsV2;
          // loon-change: Meituan hot-recommend segment length cache v1
          const segmentLength = segments.length;
          let segmentWrite = 0;
          for (let segmentRead = 0; segmentRead < segmentLength; segmentRead++) {
            const segment = segments[segmentRead];
            if (isObj(segment) && Array.isArray(segment.hotwordSegments)) {
              const hotwords = segment.hotwordSegments;
              const hotwordLength = hotwords.length;
              let hotwordWrite = 0;
              for (let hotwordRead = 0; hotwordRead < hotwordLength; hotwordRead++) {
                const hotword = hotwords[hotwordRead];
                const pageName = isObj(hotword) ? hotword.pageName : "";
                if (pageName === "EntranceHotwordsV2Hotwords" ||
                    pageName === "EntranceHotwordsV2ContentCard") continue;
                if (hotwordWrite !== hotwordRead) hotwords[hotwordWrite] = hotword;
                hotwordWrite++;
              }
              if (hotwordWrite !== hotwordLength) {
                hotwords.length = hotwordWrite;
                changed = true;
              }
              if (hotwordWrite === 0 && hotwordLength > 0) continue;
            }
            if (segmentWrite !== segmentRead) segments[segmentWrite] = segment;
            segmentWrite++;
          }
          if (segmentWrite !== segmentLength) {
            segments.length = segmentWrite;
            changed = true;
          }
          const bubble = data.aiSearchBubble;
          if (isObj(bubble) && Array.isArray(bubble.bubbleTexts) && bubble.bubbleTexts.length) {
            bubble.bubbleTexts.length = 0;
            changed = true;
          }
          return changed;
        };
        changed = cleanHotRecommend(obj);
      } else if (route === "aiSkill") {
        // loon-change: Meituan lazy helper cleanAiSkill v1
        const cleanAiSkill = function cleanAiSkill(obj) {
          if (!isObj(obj) || typeof obj.data !== "string") return false;
          const data = JSON.parse(obj.data);
          if (!isObj(data) || !isObj(data.skills)) return false;
          // loon-change: Meituan AI-skill single-hit reset v1
          const skills = data.skills;
          for (const key in skills) {
            if (!Object.prototype.hasOwnProperty.call(skills, key)) continue;
            data.skills = {};
            obj.data = JSON.stringify(data);
            return true;
          }
          return false;
        };
        changed = cleanAiSkill(obj);
      } else if (route === "shoppingCart" || route === "startupPicture") {
        // loon-change: Meituan lazy helper clearArea v1
        const clearArea = function clearArea(root, key) {
          let changed = false;
          const clearHolder = holder => {
            if (!isObj(holder)) return;
            const resourcesMap = holder.resourcesMap;
            if (isObj(resourcesMap)) {
              // loon-change: Meituan area array property single-read cache v1
              const mappedArea = resourcesMap[key];
              if (Array.isArray(mappedArea) && mappedArea.length) {
                mappedArea.length = 0;
                changed = true;
              }
            }
            const resource = holder.resource;
            if (isObj(resource)) {
              const directArea = resource[key];
              if (Array.isArray(directArea) && directArea.length) {
                directArea.length = 0;
                changed = true;
              }
            }
          };
          clearHolder(root);
          clearHolder(root && root.data);
          return changed;
        };
        changed = clearArea(obj, route === "shoppingCart" ? "topBannerArea" : "startupPicArea");
      }
    }
  } catch (_) {
    changed = false;
  }

  if (changed) $done({ body: JSON.stringify(obj) });
  else $done({});
})();
