// TelegramFusion candidate: My3 / 3HK
// Upstream author: 杏九
// Upstream: https://github.com/xingjiu29/3HK
// Upstream plugin commit: 9a093098ef521f056c5faa04b5b3086143d10c3d
// Local changes: iterative config traversal and changed-only serialization.

var url = ($request && $request.url) || "";
if (!$response || typeof $response.body !== "string" || !$response.body) {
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
    if (url.indexOf("/My3App/banner") >= 0) {
      var list = j.data && j.data.bannerList;
      if (Array.isArray(list) && list.length) {
        var next = [];
        for (var i = 0; i < list.length; i++) {
          var blocked = false;
          try {
            var itemText = JSON.stringify(list[i]).toLowerCase();
            blocked = itemText.indexOf("gamifycandycrush") >= 0
              || itemText.indexOf("christmas") >= 0
              || itemText.indexOf("crush") >= 0;
          } catch (e) {}
          if (blocked) changed = true;
          else next.push(list[i]);
        }
        if (changed) j.data.bannerList = next;
      }
    } else if (url.indexOf("/My3App/appConfig") >= 0) {
      var pending = [j];
      while (pending.length) {
        var current = pending.pop();
        if (!current || typeof current !== "object") continue;
        if (Array.isArray(current)) {
          for (var a = 0; a < current.length; a++) {
            if (current[a] && typeof current[a] === "object") pending.push(current[a]);
          }
          continue;
        }
        if (current.type === "IS_TRAVEL_AI_DISABLED" && current.value !== "Y") {
          current.value = "Y";
          changed = true;
        } else if (current.type === "TRAVEL_AI_LIST"
            && (!Array.isArray(current.value) || current.value.length !== 0)) {
          current.value = [];
          changed = true;
        }
        for (var key in current) {
          if (!Object.prototype.hasOwnProperty.call(current, key)) continue;
          var child = current[key];
          if (child && typeof child === "object") pending.push(child);
        }
      }
    }
    $done(changed ? { body: JSON.stringify(j) } : {});
  } else {
    $done({});
  }
}
