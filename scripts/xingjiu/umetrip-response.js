(function () {
  "use strict";
  var req = $request || {};
  var res = $response || {};
  var body = res.body;
  var url = String(req.url || "");
  var headers = req.headers || {};
  var MAX_BYTES = 300000;
  var HOME_KEEP = [10277,10691,111358,111411,111352,111406,111407,111365,111448];
  var HOME_SIGNATURE = [10277,10691,111358,111352,111411,111406,111407];
  var TARGET_GROUPS = [111353,111435,111357,111442,10673];
  var MY_GROUPS = [111402,111403,111404];
  var EMPTY_RPIDS = ["1000019","1420002","1370286","1430064"];
  var TARGET_NAMES = /无行程机票直销卡片|发现目的地|本地服务标题|新人券包/;
  var decoder;
  try { decoder = new TextDecoder("utf-8"); } catch (e) { decoder = null; }

  function done(value) { $done(value || {}); }
  function decode(bytes) {
    if (decoder) return decoder.decode(bytes);
    var text = "";
    for (var i = 0; i < bytes.length; i++) text += String.fromCharCode(bytes[i]);
    try { return decodeURIComponent(escape(text)); } catch (e) { return text; }
  }
  function concat(parts) {
    var length = 0;
    for (var i = 0; i < parts.length; i++) length += parts[i].length;
    var out = new Uint8Array(length), offset = 0;
    for (var j = 0; j < parts.length; j++) { out.set(parts[j], offset); offset += parts[j].length; }
    return out;
  }
  function readVarint(bytes, state) {
    var value = 0, shift = 0;
    while (state.pos < bytes.length && shift < 53) {
      var b = bytes[state.pos++];
      value += (b & 127) * Math.pow(2, shift);
      if ((b & 128) === 0) return value;
      shift += 7;
    }
    throw new Error("invalid protobuf varint");
  }
  function writeVarint(value) {
    var out = [];
    while (value > 127) { out.push((value & 127) | 128); value = Math.floor(value / 128); }
    out.push(value);
    return new Uint8Array(out);
  }
  function wrapLengthField(number, payload) {
    return concat([writeVarint(number * 8 + 2), writeVarint(payload.length), payload]);
  }
  function parseFields(bytes) {
    var state = { pos: 0 }, list = [];
    while (state.pos < bytes.length) {
      var start = state.pos;
      var tag = readVarint(bytes, state);
      var number = Math.floor(tag / 8), wire = tag & 7, value = 0, payloadStart = -1, payloadEnd = -1;
      if (number < 1) throw new Error("invalid protobuf field number");
      if (wire === 0) value = readVarint(bytes, state);
      else if (wire === 1) state.pos += 8;
      else if (wire === 2) {
        var length = readVarint(bytes, state);
        if (length > bytes.length || state.pos + length > bytes.length) throw new Error("protobuf length overflow");
        payloadStart = state.pos; payloadEnd = state.pos + length; state.pos = payloadEnd;
      } else if (wire === 5) state.pos += 4;
      else throw new Error("unsupported protobuf wire type");
      if (state.pos > bytes.length) throw new Error("truncated protobuf field");
      list.push({ number:number, wire:wire, value:value, start:start, end:state.pos, payloadStart:payloadStart, payloadEnd:payloadEnd });
      if (list.length > 20000) throw new Error("protobuf field limit exceeded");
    }
    return list;
  }
  function payload(bytes, field) { return bytes.subarray(field.payloadStart, field.payloadEnd); }
  function filterMessage(bytes, shouldDrop) {
    var fields = parseFields(bytes), kept = [], changed = false;
    for (var i = 0; i < fields.length; i++) {
      var field = fields[i];
      if (shouldDrop(field, bytes)) changed = true;
      else kept.push(bytes.subarray(field.start, field.end));
    }
    return { bytes: changed ? concat(kept) : bytes, changed: changed };
  }
  function parseSection(bytes) {
    var fields;
    try { fields = parseFields(bytes); } catch (e) { return null; }
    var group = -1, hasCard = false, advert = false;
    for (var i = 0; i < fields.length; i++) {
      var f = fields[i];
      if (f.number === 2 && f.wire === 0) group = f.value;
      if ((f.number === 8 || f.number === 32) && f.wire === 2) hasCard = true;
      if (f.number === 37 && f.wire === 2 && decode(payload(bytes, f)).trim() === "ADVERT") advert = true;
    }
    if (!hasCard) return null;
    return { group:group, advert:advert, text:decode(bytes) };
  }
  function cleanSectionList(bytes) {
    var fields = parseFields(bytes), items = [], signature = 0;
    for (var i = 0; i < fields.length; i++) {
      var f = fields[i], section = (f.number === 5 && f.wire === 2) ? payload(bytes, f) : null;
      var info = section ? parseSection(section) : null;
      if (info && HOME_SIGNATURE.indexOf(info.group) >= 0) signature++;
      items.push({ field:f, info:info });
    }
    var home = signature >= 2, kept = [], changed = false, removed = 0;
    for (var j = 0; j < items.length; j++) {
      var item = items[j], info = item.info;
      var drop = false;
      if (info) {
        if (home) drop = HOME_KEEP.indexOf(info.group) < 0 || info.advert;
        else drop = TARGET_GROUPS.indexOf(info.group) >= 0 || info.advert || TARGET_NAMES.test(info.text);
      }
      if (drop) { changed = true; removed++; }
      else kept.push(bytes.subarray(item.field.start, item.field.end));
    }
    return { bytes:changed ? concat(kept) : bytes, changed:changed, removed:removed };
  }
  function cleanHomeOuter(bytes) {
    var outer = parseFields(bytes), out1 = [], changed = false, removed = 0;
    for (var i = 0; i < outer.length; i++) {
      var f = outer[i];
      if (f.number !== 1 || f.wire !== 2) { out1.push(bytes.subarray(f.start, f.end)); continue; }
      var page = payload(bytes, f), pageFields = parseFields(page), out2 = [], pageChanged = false;
      for (var j = 0; j < pageFields.length; j++) {
        var pf = pageFields[j];
        if (pf.number !== 2 || pf.wire !== 2) { out2.push(page.subarray(pf.start, pf.end)); continue; }
        var list = cleanSectionList(payload(page, pf));
        if (list.changed) { out2.push(wrapLengthField(2, list.bytes)); pageChanged = true; removed += list.removed; }
        else out2.push(page.subarray(pf.start, pf.end));
      }
      if (pageChanged) { out1.push(wrapLengthField(1, concat(out2))); changed = true; }
      else out1.push(bytes.subarray(f.start, f.end));
    }
    return { bytes:changed ? concat(out1) : bytes, changed:changed, removed:removed };
  }
  function cleanMyPageOuter(bytes) {
    var outer = parseFields(bytes), out1 = [], changed = false, removed = 0;
    for (var i = 0; i < outer.length; i++) {
      var f = outer[i];
      if (f.number !== 1 || f.wire !== 2) { out1.push(bytes.subarray(f.start, f.end)); continue; }
      var inner = payload(bytes, f), innerFields = parseFields(inner), out2 = [], innerChanged = false;
      for (var j = 0; j < innerFields.length; j++) {
        var lf = innerFields[j];
        if (lf.number !== 11 || lf.wire !== 2) { out2.push(inner.subarray(lf.start, lf.end)); continue; }
        var listBytes = payload(inner, lf), listFields = parseFields(listBytes), out3 = [], listChanged = false;
        for (var k = 0; k < listFields.length; k++) {
          var rf = listFields[k];
          var text = rf.number === 5 && rf.wire === 2 ? decode(payload(listBytes, rf)) : "";
          var remove = false;
          if (text) {
            for (var g = 0; g < MY_GROUPS.length; g++) {
              if (text.indexOf('"groupId":' + MY_GROUPS[g]) >= 0 || text.indexOf('"groupId": ' + MY_GROUPS[g]) >= 0) remove = true;
            }
            if (text.indexOf("会员卡片") >= 0 || (text.indexOf("我的页") >= 0 && text.indexOf("腰部") >= 0)) remove = true;
          }
          if (remove) { listChanged = true; removed++; }
          else out3.push(listBytes.subarray(rf.start, rf.end));
        }
        if (listChanged) { out2.push(wrapLengthField(11, concat(out3))); innerChanged = true; }
        else out2.push(inner.subarray(lf.start, lf.end));
      }
      if (innerChanged) { out1.push(wrapLengthField(1, concat(out2))); changed = true; }
      else out1.push(bytes.subarray(f.start, f.end));
    }
    return { bytes:changed ? concat(out1) : bytes, changed:changed, removed:removed };
  }
  function emptyPage() {
    return concat([wrapLengthField(1, new Uint8Array(0)), new Uint8Array([0x10,0x00,0x20,0x00])]);
  }
  function emptyPayload(bytes) {
    var fields = parseFields(bytes), page = emptyPage(), parts = [], changed = false;
    for (var i = 0; i < fields.length; i++) {
      var f = fields[i];
      if (f.number === 7 && f.wire === 2) { parts.push(wrapLengthField(7, page)); changed = true; }
      else parts.push(bytes.subarray(f.start, f.end));
    }
    return { bytes:changed ? concat(parts) : bytes, changed:changed };
  }
  function getRpid() {
    var h = headers.rpid || headers.Rpid || headers.RPID || "";
    if (h) return String(h).trim();
    var match = /[?&]rpid=([^&]+)/i.exec(url);
    if (!match) return "";
    try { return decodeURIComponent(match[1]); } catch (e) { return match[1]; }
  }
  try {
    if (!(body instanceof Uint8Array) || !body.length || body.length > MAX_BYTES) { done({}); return; }
    var rpid = getRpid();
    var result = { bytes:body, changed:false };
    if (EMPTY_RPIDS.indexOf(rpid) >= 0) {
      result = emptyPayload(body);
    } else {
      var fields = parseFields(body), out = [], changed = false, removed = 0;
      var myPage = rpid === "1100001";
      for (var i = 0; i < fields.length; i++) {
        var f = fields[i];
        if (f.number !== 7 || f.wire !== 2) { out.push(body.subarray(f.start, f.end)); continue; }
        var inner = payload(body, f);
        var cleaned = myPage ? cleanMyPageOuter(inner) : cleanHomeOuter(inner);
        if (cleaned.changed) {
          out.push(wrapLengthField(7, cleaned.bytes)); changed = true; removed += cleaned.removed;
        } else out.push(body.subarray(f.start, f.end));
      }
      if (changed) result = { bytes:concat(out), changed:true, removed:removed };
    }
    if (result.changed) done({ body:result.bytes });
    else done({});
  } catch (error) {
    try { console.log("Umetrip binary response skipped: " + String(error)); } catch (e) {}
    done({});
  }
})();