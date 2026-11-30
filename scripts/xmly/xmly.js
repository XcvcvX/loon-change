// loon-change: Ximalaya in-place filters and lazy response serialization v1; upstream zirawell/R-Store@5bc9c10345dd037830a26f84d60414d71b24a291
const url = typeof $request !== "undefined" && $request ? ($request.url || "") : "";
const body = typeof $response !== "undefined" && $response ? $response.body : "";

if (typeof body !== "string" || body.length === 0) {
  $done({});
} else {
  let route = 0;
  if (url.includes("/discovery-category/customCategories")) route = 1;
  else if (/\\/discovery-category\\/v\\d\\/category/.test(url)) route = 2;
  else if (url.includes("/focus-mobile/focusPic")) route = 3;
  else if (/\\/discovery-feed\\/v\\d\\/mix/.test(url)) route = 4;
  else if (/\\/mobile-user\\/v\\d\\/homePage/.test(url)) route = 5;

  if (route === 0) {
    $done({});
  } else {
    let modified = false;
    try {
      const obj = JSON.parse(body);

      switch (route) {
        case 1:
          if (obj.customCategoryList) {
            modified = compactXimalaya(obj.customCategoryList, "category") || modified;
          }
          if (obj.defaultTabList) {
            modified = compactXimalaya(obj.defaultTabList, "category") || modified;
          }
          break;

        case 2:
          if (obj.focusImages && obj.focusImages.data) {
            modified = compactXimalaya(obj.focusImages.data, "openNonAd") || modified;
          }
          break;

        case 3:
          if (obj.header && obj.header.length <= 1) {
            modified = compactXimalaya(obj.header[0].item.list[0].data, "openNonAd") || modified;
          }
          break;

        case 4:
          if (Array.isArray(obj.header) && obj.header.length === 2) {
            delete obj.header[0];
            modified = true;
          }
          modified = compactXimalaya(obj.body, "feed") || modified;
          break;

        case 5:
          if (obj.data.serviceModule.entrances) {
            modified = compactXimalaya(obj.data.serviceModule.entrances, "entrance") || modified;
          }
          break;
      }

      if (modified) {
        $done({body: JSON.stringify(obj)});
      } else {
        $done({});
      }
    } catch (error) {
      console.log("[Ximalaya] response cleanup failed; keeping original response: " + error.message);
      $done({});
    }
  }
}

// loon-change: Ximalaya callback-free specialized compaction v1
function compactXimalaya(items, mode) {
  if (!Array.isArray(items)) {
    throw new TypeError("Expected an array for Ximalaya response cleanup");
  }
  const length = items.length;
  let write = 0;

  if (mode === "category") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const type = item.itemType;
      if ((type === "recommend" || type === "template_category" || type === "single_category") &&
          item.categoryId !== 1005) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "openNonAd") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (item.realLink.indexOf("open") !== -1 && !item.isAd) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "feed") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      if (!(item.item?.adInfo || item.item?.moduleType == "mix_ad" || "bigCard" == item.displayClass)) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else if (mode === "entrance") {
    for (let read = 0; read < length; read++) {
      const item = items[read];
      const id = item.id;
      if (id === 210 || id === 213 || id === 215) {
        if (write !== read) items[write] = item;
        write++;
      }
    }
  } else {
    throw new TypeError("Unknown Ximalaya compaction mode: " + mode);
  }

  if (write === length) return false;
  items.length = write;
  return true;
}

