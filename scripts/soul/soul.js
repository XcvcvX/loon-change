// loon-change: Soul core-card single-pass cleanup v3; upstream zirawell/R-Store@069786488c64265db1aac0793d39b92ecb31f216
(function () {
  const request = typeof $request !== "undefined" && $request ? $request : {};
  const response = typeof $response !== "undefined" && $response ? $response : {};
  const req_url = request.url || "";
  const rsp_body = response.body;
    // loon-change: Soul pre-parse supported-route guard v1
  // loon-change: Soul cached route dispatch v1
  let route = 0;
  if (req_url.includes("/post/homepage/guide/card")) route = 1;
  else if (req_url.includes("/furion/position/content")) route = 2;
  else if (req_url.includes("/hot/soul/rank")) route = 3;
  else if (req_url.includes("/post/gift/list")) route = 4;
  else if (req_url.includes("/mobile/app/version/queryIos")) route = 5;
  else if (req_url.includes("/teenager/config")) route = 6;
  else if (req_url.includes("/winterfell/v2/getIpByDomain")) route = 7;
  else if (req_url.includes("/official/scene/module")) route = 8;
  else if (req_url.includes("/chat/limitInfo")) route = 9;
  else if (req_url.includes("/v6/planet/config")) route = 10;
  else if (req_url.includes("/vip/meet/userInfo")) route = 11;
  else if (req_url.includes("/privilege/supervip/status")) route = 12;

  // Skip JSON parsing entirely for responses outside Soul's supported endpoints.
  if (route === 0) {
    $done({});
    return;
  }

  if (typeof rsp_body !== "string" || rsp_body.length === 0) {
    $done({});
    return;
  }

  let mod_rsp;
  try {
    mod_rsp = JSON.parse(rsp_body);
  } catch (error) {
    console.log("[Soul] invalid JSON; keeping original response: " + error.message);
    $done({});
    return;
  }

  let modified = false;
  let coreCardsStylesNormalized = false;
  try {
    const shouldDeleteData = route >= 1 && route <= 8;

    const shouldModifyLimitInfo =
      route === 9 &&
      mod_rsp && mod_rsp.data &&
      mod_rsp.data.limit !== undefined;

    if (mod_rsp && mod_rsp.data && shouldDeleteData) {
      delete mod_rsp.data;
      modified = true;
    }

    if (shouldModifyLimitInfo) {
      const limitData = mod_rsp.data;
      if ("subMsg" in limitData) { delete limitData.subMsg; modified = true; }
      if ("extMsg" in limitData) { delete limitData.extMsg; modified = true; }
      if ("abValue" in limitData) { delete limitData.abValue; modified = true; }
      if ("freeEquityStatus" in limitData) { delete limitData.freeEquityStatus; modified = true; }
      if ("msg" in limitData) { delete limitData.msg; modified = true; }
      if ("remainFreeCount" in limitData) { delete limitData.remainFreeCount; modified = true; }
      if ("type" in limitData) { delete limitData.type; modified = true; }
      if (limitData.limit !== false) {
        limitData.limit = false;
        modified = true;
      }
    }

    if (route === 10 && mod_rsp && mod_rsp.data) {
        // loon-change: Soul planet-config helper lazy scope v1
        const isSoulGameTitleToRemove = function isSoulGameTitleToRemove(title) {
          return title === "异世界回响" || title === "狼人魅影" ||
            title === "梦想海岛王" || title === "幻想星球" ||
            title === "爆弹喵" || title === "星球实验室" ||
            title === "兴趣群组" || title === "群聊派对";
        };

        const compactSoulGameCards = function compactSoulGameCards(items, normalizeCoreCardStyle, compactNestedSecondCards) {
          const length = items.length;
          let write = 0;
          let modified = false;
          for (let read = 0; read < length; read++) {
            const item = items[read];
            if (!isSoulGameTitleToRemove(item.title)) {
              if (normalizeCoreCardStyle && item.style === 2) {
                item.style = 1;
                modified = true;
              }
              if (compactNestedSecondCards) {
                const secondCards = item.secondCards;
                if (Array.isArray(secondCards)) {
                  modified = compactSoulGameCards(secondCards) || modified;
                }
              }
              if (write !== read) items[write] = item;
              write++;
            }
          }
          if (write !== length) {
            items.length = write;
            modified = true;
          }
          return modified;
        };
      const data = mod_rsp.data;
      if (data.gameInfo && Array.isArray(data.gameInfo.gameCards)) {
        modified = compactSoulGameCards(data.gameInfo.gameCards) || modified;
      }

      const coreCards = data.coreCards;
      if (Array.isArray(coreCards)) {
        modified = compactSoulGameCards(coreCards, true, true) || modified;
        coreCardsStylesNormalized = true;
      }
    }

    if (!coreCardsStylesNormalized && mod_rsp && mod_rsp.data && Array.isArray(mod_rsp.data.coreCards)) {
      const cards = mod_rsp.data.coreCards;
      for (let i = 0; i < cards.length; i++) {
        if (cards[i].style === 2) {
          cards[i].style = 1;
          modified = true;
        }
      }
    }
  } catch (error) {
    console.log("[Soul] response cleanup failed; keeping original response: " + error.message);
    $done({});
    return;
  }

  if (modified) {
    $done({body: JSON.stringify(mod_rsp)});
  } else {
    $done({});
  }
})();
