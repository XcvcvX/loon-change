function b64dec(s) {
  var c = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var out = [], buf = 0, bits = 0;
  for (var i = 0; i < s.length; i++) {
    var ch = s.charAt(i);
    if (ch === "=") break;
    var v = c.indexOf(ch);
    if (v < 0) continue;
    buf = (buf << 6) | v;
    bits += 6;
    if (bits >= 8) { bits -= 8; out.push((buf >> bits) & 0xff); }
  }
  return out;
}
function b64enc(bytes) {
  var c = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var out = "";
  for (var i = 0; i < bytes.length; i += 3) {
    var b0 = bytes[i];
    var b1 = i + 1 < bytes.length ? bytes[i + 1] : 0;
    var b2 = i + 2 < bytes.length ? bytes[i + 2] : 0;
    out += c.charAt(b0 >> 2);
    out += c.charAt(((b0 & 3) << 4) | (b1 >> 4));
    out += i + 1 < bytes.length ? c.charAt(((b1 & 15) << 2) | (b2 >> 6)) : "=";
    out += i + 2 < bytes.length ? c.charAt(b2 & 63) : "=";
  }
  return out;
}
function utf8dec(bytes) {
  var s = "";
  for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  try { return decodeURIComponent(escape(s)); } catch (e) { return s; }
}
function utf8enc(str) {
  var s = unescape(encodeURIComponent(str));
  var a = [];
  for (var i = 0; i < s.length; i++) a.push(s.charCodeAt(i));
  return a;
}
// loon-change: Fliggy iterative block-word scan v1
var BLOCK_WORD_RE = /飞猪榜单|演出赛事|演出·赛事|猜你喜欢|爆款直播|天天特惠|特价机票|特价酒店|品牌闪促|热门旅行攻略|跨年住好房|飞猪新人大专区|新人专区|超值福利|目的地大赏/;
var BLOCK_SCAN_STACK = [];
function hasBlockWord(value) {
  // JSON.parse creates a tree, so a reusable explicit stack avoids recursive
  // calls and a serialized copy of every candidate DSL subtree.
  var stack = BLOCK_SCAN_STACK;
  stack.length = 0;
  stack.push(value);
  while (stack.length) {
    var current = stack.pop();
    if (typeof current === "string") {
      if (BLOCK_WORD_RE.test(current)) { stack.length = 0; return true; }
      continue;
    }
    if (!current || typeof current !== "object") continue;
    if (Array.isArray(current)) {
      var length = current.length;
      for (var i = 0; i < length; i++) stack.push(current[i]);
    } else {
      for (var key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key)) continue;
        if (BLOCK_WORD_RE.test(key)) { stack.length = 0; return true; }
        stack.push(current[key]);
      }
    }
  }
  return false;
}
// loon-change: Fliggy DSL callback-free in-place pruning v1
function pruneDsl(j) {
  var data = j.data || {};
  var map = data.data;
  var removedKeys = Object.create(null);
  var removedCount = 0;
  if (map && typeof map === "object" && !Array.isArray(map)) {
    for (var mapKey in map) {
      if (!Object.prototype.hasOwnProperty.call(map, mapKey)) continue;
      if (/guess_you_like|guessyoulike|guess_item/i.test(mapKey) || hasBlockWord(map[mapKey])) {
        delete map[mapKey];
        removedKeys[mapKey] = true;
        removedCount++;
      }
    }
  }
  if (removedCount && data.hierarchy && data.hierarchy.structure) {
    var structure = data.hierarchy.structure;
    for (var structureKey in structure) {
      if (!Object.prototype.hasOwnProperty.call(structure, structureKey)) continue;
      var ids = structure[structureKey];
      if (Array.isArray(ids)) {
        var originalLength = ids.length;
        var write = 0;
        for (var read = 0; read < originalLength; read++) {
          var id = ids[read];
          // Removed DSL keys are strings; preserve strict equality for non-string IDs.
          if (typeof id === "string" && removedKeys[id] === true) continue;
          if (write !== read) ids[write] = id;
          write++;
        }
        if (write !== originalLength) ids.length = write;
      }
      if (removedKeys[structureKey] === true) delete structure[structureKey];
    }
  }
  if (removedCount && data.dataSourceResult) {
    var sourceResults = data.dataSourceResult;
    for (var resultKey in sourceResults) {
      if (!Object.prototype.hasOwnProperty.call(sourceResults, resultKey)) continue;
      if (hasBlockWord(sourceResults[resultKey])) delete sourceResults[resultKey];
    }
  }
  return removedCount > 0;
}
// loon-change: Fliggy iterative title walk and stable array compaction v1
function removeByTitle(root, target) {
  var changed = false;
  var pending = [root];
  while (pending.length) {
    var current = pending.pop();
    if (!current || typeof current !== "object") continue;
    if (Array.isArray(current)) {
      var originalLength = current.length;
      var write = 0;
      for (var read = 0; read < originalLength; read++) {
        var item = current[read];
        if (item && typeof item === "object" && item.title === target) {
          changed = true;
          continue;
        }
        if (item && typeof item === "object") pending.push(item);
        if (write !== read) current[write] = item;
        write++;
      }
      if (write !== originalLength) current.length = write;
    } else {
      for (var key in current) {
        if (!Object.prototype.hasOwnProperty.call(current, key)) continue;
        var child = current[key];
        if (child && typeof child === "object") pending.push(child);
      }
    }
  }
  return changed;
}
function bodyToString(bodyRaw) {
  if (bodyRaw === null || bodyRaw === undefined) return "";
  if (typeof bodyRaw === "string") return bodyRaw.replace(/^\s+|\s+$/g, "");
  if (typeof bodyRaw === "object") {
    if (typeof bodyRaw.length === "number") {
      var bytes = [];
      for (var i = 0; i < bodyRaw.length; i++) bytes.push(bodyRaw[i] & 0xff);
      return utf8dec(bytes).replace(/^\s+|\s+$/g, "");
    }
    try { return JSON.stringify(bodyRaw); } catch (e) { return ""; }
  }
  return String(bodyRaw);
}
var url = $request.url;
var raw = bodyToString($response.body);
var text = raw;
if (text.charAt(0) !== "{" && text.charAt(0) !== "[") {
  text = utf8dec(b64dec(text));
}
var j;
try {
  j = JSON.parse(text);
} catch (e) {
  $done({});
  throw new Error("parse");
}
var modified = false;
if (/availablesplashstrategies/.test(url)) {
  j.data = { ctx: { strategyMessages: [] } };
  j.ret = ["SUCCESS::调用成功"];
  modified = true;
}
if (/mtop\.trip\.badge\.query/.test(url)) {
  if (j.data && j.data.badgeDTOList
      && (!Array.isArray(j.data.badgeDTOList) || j.data.badgeDTOList.length > 0)) {
    j.data.badgeDTOList = [];
    modified = true;
  }
}
if (/mtop\.trip\.search\.hotword\.rax/.test(url)) {
  if (!Array.isArray(j.data) || j.data.length > 0) {
    j.data = [];
    modified = true;
  }
}
if (/thirdscreen\.get/.test(url) && j.data) {
  if (removeByTitle(j.data, "看了又看")) modified = true;
}
if (/ssif\.pattern\.home|guide\.pattern\.route/.test(url) && j.data) {
  if (pruneDsl(j)) modified = true;
}
// Avoid serializing, UTF-8 encoding and Base64 re-encoding unchanged responses.
// The original response is preserved when no target field was modified.
if (modified) {
  $done({ body: b64enc(utf8enc(JSON.stringify(j))) });
} else {
  $done({});
}
