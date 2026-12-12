// Meituan splash-only response cleanup.
// This handler is intentionally limited to the startup-picture endpoint.
(function () {
  const url = ($request && $request.url) || "";
  if (!/^https?:\/\/mop\.meituan\.com\/api\/entryModule\/startupPicture(?:\?|$)/i.test(url)) {
    $done({});
    return;
  }

  const body = $response && $response.body;
  if (typeof body !== "string" || !body) {
    $done({});
    return;
  }

  let data;
  try {
    data = JSON.parse(body);
  } catch (_) {
    $done({});
    return;
  }

  let changed = false;
  const clearStartupArea = holder => {
    if (!holder || typeof holder !== "object") return;
    for (const key of ["resource", "resourcesMap"]) {
      const area = holder[key] && holder[key].startupPicArea;
      if (Array.isArray(area) && area.length) {
        area.length = 0;
        changed = true;
      }
    }
  };

  clearStartupArea(data);
  clearStartupArea(data.data);

  $done(changed ? { body: JSON.stringify(data) } : {});
})();
