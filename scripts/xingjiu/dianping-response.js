(function () {
  "use strict";
  var req = $request || {};
  var res = $response || {};
  var url = String(req.url || "");
  var body = res.body;
  var args = $argument || {};
  var KEY = new Uint8Array([0x44,0x37,0x43,0x36,0x46,0x37,0x31,0x41,0x31,0x32,0x31,0x35,0x33,0x45,0x45,0x35]);
  var IV = new Uint8Array([0x35,0x35,0x43,0x39,0x33,0x30,0x44,0x38,0x32,0x37,0x42,0x44,0x41,0x42,0x46,0x44]);
  var ARG_ORDER = ["hide_tab_city","hide_tab_hottopic","hide_tab_nearby","hide_tab_follow","my_hide_wallet_row","home_hide_feed"];
  var DEFAULTS = [false,true,true,true,true,true];

  function done(v) { $done(v || {}); }

  function base64ToBytes(text) {
    var alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    var out = [], buffer = 0, bits = 0;
    for (var i = 0; i < text.length; i++) {
      var ch = text.charAt(i);
      if (ch === "=") break;
      var value = alphabet.indexOf(ch);
      if (value < 0) continue;
      buffer = (buffer << 6) | value;
      bits += 6;
      if (bits >= 8) { bits -= 8; out.push((buffer >> bits) & 255); }
    }
    return new Uint8Array(out);
  }
  var EMPTY_FEED_RESPONSE_B64 = "e7nflApdNgDjuSiEyu0/JpedI7bb9PBxbf1hlhnTAazDpq1knFijwl2VDGDlyRNKqysGu98uXeRTGvj+ac76qyWtINDTS8aq4h5lNPrzSs9Q0/fISeJjkDgHdBX9uJ58kWWhBazXiG4VLYV92BxKvZw0zk04J7gNSgq8xtYHI67mwRC8RsdwYSe8yVvfNTYwYZi1Epr3n/Tc36UhaIRqwZmkcEAN0zgXKl+o3YtUlGNk2QR9/0Pu8seJBgjQYwyIwLLzwT+EKOCnSaDBhoVb2wmMjFJVvUO0jB5xbmn2grGpSmkrDATkiAZ6ILi88mnWgtOA1nnYhD8NM1UaBeSD2rcH04IC3gP9SyZGzcXz4P6KSDldWR9yRMeNcTYKejwaG+gToRcU3Wnw9qACnibbVZqN/SFA9B/+GHnPQFgQf8GKtShOADZP0U2CLm6x3X3FPAUR/MxvRfNF0Lo9vP33GyXLZB3gUY3ZiN9aCvd6D+19FktHDkO+4e7f2bypBtmzjYLPSQI+0xzpiegjBk4GGez4ZOZekth1osF17ghDRe/kQDDoi1TxJeSaFThwlLjNCzpO3XFwosbBp//hVNEHbkegkTmPsU15cIrXJFG0DVmr6hZLCHwbjFWNvYshuN2wpnpqi1U0V8hHWBXz6xlZYyllQY94W0CrVtLBiH0gEJDyVGfUFCPe7jLj/NgX4CNIl+TgLzjjl/4wV6yRY87KRvE60RA9wFpHmO7Nmsc+k3nG1uwMgsEmP8e0P+xBpCSLYVCi/9e6OnEmFvfGKAMX+G/Kt55QxhP5kJJ398Gl/+OMCxjosV+sHe1zAjQ+0WHUaR7wipH004LimA+YSvd7iZkmRrdC/syp/A5xnSAL5iJUDMNt7UQKtFiGjP/0Y9nNk9PKeeIV5jPIKxqvaaK35KcNLZY1RJK21nfpuc3ndYs9MR1rvigaJgiqAehWZOXfZyBOgp6Dwn1bVmVlTBsKjBMEcADri+vJN7L4bpwt5rKrDLrkMZ7dXUdyEp9N8aREJ6kBxyHvk1pv/D8CoSJdrBV8PaTjpn+Dm/HTOGXuLThZ6IFboMWXRXYoUmKp2fgJX/ka6a5TJepjChb1xStcQlowN+7Va3LOGjnWlzNpZsTNFqWli41shJrJHnFguSQaT5pGErfCICb9FjPZaZRBywdS+xxp7XBjlu3CcdXYOIg/csulGNX+xnoIb4zbg9c4bn0Ra8V0QCncXNnJaGwBJy/cAPwBOXjZLSKeoZIrQ2iFvjVMZ8xJLTLEYbhne4mdYoCEx8oInhRlxli9rAbYZ1Zf9ADztD/9MyqX20k8C5eawGb/kMb//AixhBP1n3mUBlEF0B9hVS4GHV6tykoMHxqXRtu9O3lJvVRcaIGwPr0NSVNgH1HF45mt30NLRA28sYYuYfT/o+BHdBOGnDz4lRAYyri/R0eoK8uDkGmxmOx4l71gOdph/b1JWcQ/NmHasH2AWYEyOZ/k7rugeXrTjei++4QXcxJ6Ja6TUjc9Q93/4Y62jur3otGh/EbzfYt8NwNV3vqXcp7YbdErHwaRpUxO4VKyITDmtTvTsknuJ1o2/bxtwzKRU15Tr5fzS7Au4e/ldMchxZ/P+LdbMoyWvFLSEY2pgqw4KAiP83seZ0upSmD3EjSO4YTK0k/FC1/nOH9LFtNjMu7dNBX5dn6P3on8ocFNiwlSK+l685Rtgmup3/4UKrcf0x4dJPiZkbX5Yfaojd+o4LOZYvLn3eVX707tJ8bza6PpWfPxVZpWXTE=";
  function emptyFeedResponse() { return base64ToBytes(EMPTY_FEED_RESPONSE_B64); }
  function feedResponseHeaders() {
    var headers = {}, source = res.headers || {};
    Object.keys(source).forEach(function (key) {
      var lower = key.toLowerCase();
      if (lower === "zstd-v" || lower === "content-length" || lower === "content-encoding") return;
      headers[key] = source[key];
    });
    Object.keys(headers).forEach(function (key) {
      var lower = key.toLowerCase();
      if (lower === "pragma-compress" || lower === "pragma-enc" || lower === "pragma-ser") delete headers[key];
    });
    headers["pragma-compress"] = "gzip";
    headers["pragma-enc"] = "aes";
    headers["pragma-ser"] = "dpobject";
    return headers;
  }

  function enabled(name, fallback) {
    var value = fallback;
    if (Array.isArray(args)) {
      var index = ARG_ORDER.indexOf(name);
      if (index >= 0 && index < args.length) value = args[index];
    } else if (args && typeof args === "object" && Object.prototype.hasOwnProperty.call(args, name)) value = args[name];
    else if (typeof args === "string") {
      try { var parsed = JSON.parse(args); if (parsed && Object.prototype.hasOwnProperty.call(parsed,name)) value = parsed[name]; } catch (e) {}
    }
    if (value === undefined || value === null || value === "") return fallback;
    if (typeof value === "boolean") return value;
    if (typeof value === "number") return value !== 0;
    var text = String(value).toLowerCase();
    return !(text === "false" || text === "0" || text === "off" || text === "no");
  }
  function readU16(b,p) { if (p.i+2>b.length) throw new Error("dp u16 bounds"); var v=b[p.i]*256+b[p.i+1]; p.i+=2; return v; }
  function readU32(b,p) { if (p.i+4>b.length) throw new Error("dp u32 bounds"); var v=(b[p.i]*16777216+b[p.i+1]*65536+b[p.i+2]*256+b[p.i+3])>>>0; p.i+=4; return v; }
  var nodeCount = 0;
  function parseNode(bytes, state, depth) {
    if (depth > 40 || ++nodeCount > 100000) throw new Error("dp parse limit");
    if (state.i >= bytes.length) throw new Error("dp truncated type");
    var start = state.i, type = bytes[state.i++], node = { type:type, start:start };
    if (type === 0x41) {
      var count = readU16(bytes,state);
      node.children = [];
      if (count > 20000) throw new Error("dp array too large");
      for (var i=0;i<count;i++) node.children.push(parseNode(bytes,state,depth+1));
    } else if (type === 0x42) {
      var len = readU32(bytes,state);
      if (len > bytes.length || state.i+len > bytes.length) throw new Error("dp byte field overflow");
      node.dataStart=state.i; node.dataLength=len; state.i+=len;
    } else if (type === 0x44) state.i+=8;
    else if (type === 0x49) state.i+=4;
    else if (type === 0x4a) state.i+=8;
    else if (type === 0x46 || type === 0x54 || type === 0x4e) { }
    else if (type === 0x4f || type === 0x51) {
      node.schema = type === 0x4f ? readU16(bytes,state) : readU32(bytes,state);
      node.fields = [];
      while (state.i < bytes.length && bytes[state.i] !== 0x5a) {
        if (bytes[state.i++] !== 0x4d) throw new Error("dp object field marker");
        var hash=readU16(bytes,state), value=parseNode(bytes,state,depth+1);
        node.fields.push({hash:hash,value:value});
      }
      if (state.i >= bytes.length) throw new Error("dp object terminator missing");
      state.i++;
    } else throw new Error("dp unknown type "+type);
    if (state.i > bytes.length) throw new Error("dp node out of range");
    node.end=state.i; node.raw=bytes.slice(start,state.i);
    return node;
  }
  function pushU16(out,n) { out.push((n>>>8)&255,n&255); }
  function pushU32(out,n) { out.push((n>>>24)&255,(n>>>16)&255,(n>>>8)&255,n&255); }
  function serialize(node) {
    if (node.type===0x42 && node.replacement) {
      var r=Array.prototype.slice.call(node.replacement), b=[0x42]; pushU32(b,r.length);
      for(var i=0;i<r.length;i++) b.push(r[i]); return b;
    }
    if (node.type===0x41) {
      var a=[0x41]; pushU16(a,node.children.length);
      for(var j=0;j<node.children.length;j++) a=a.concat(serialize(node.children[j]));
      return a;
    }
    if (node.type===0x4f || node.type===0x51) {
      var o=[node.type]; if(node.type===0x4f) pushU16(o,node.schema); else pushU32(o,node.schema);
      for(var k=0;k<node.fields.length;k++){o.push(0x4d);pushU16(o,node.fields[k].hash);o=o.concat(serialize(node.fields[k].value));}
      o.push(0x5a);return o;
    }
    return Array.prototype.slice.call(node.raw);
  }
  function bytesToString(bytes) {
    try { return new TextDecoder("utf-8").decode(bytes); } catch (e) {
      var out=""; for(var i=0;i<bytes.length;i++) out+=String.fromCharCode(bytes[i]);
      try{return decodeURIComponent(escape(out));}catch(e2){return out;}
    }
  }
  function stringToBytes(text) { return new TextEncoder().encode(text); }
  function valueString(node, source) {
    if (!node || node.type!==0x42) return "";
    var bytes=source.subarray(node.dataStart,node.dataStart+node.dataLength);
    return bytesToString(bytes);
  }
  function fieldString(obj, hash, source) {
    if (!obj || !obj.fields) return "";
    for(var i=0;i<obj.fields.length;i++) if(obj.fields[i].hash===hash) return valueString(obj.fields[i].value,source);
    return "";
  }
  function mapJsonPayload(root, source, mode) {
    if (!root.fields) return false;
    for(var i=0;i<root.fields.length;i++) {
      var f=root.fields[i];
      if(f.hash!==0xef84 || f.value.type!==0x42) continue;
      var raw=source.subarray(f.value.dataStart,f.value.dataStart+f.value.dataLength);
      var obj=JSON.parse(bytesToString(raw)), changed=false;
      if(mode==="promote") {
        if(Array.isArray(obj.promotes)) {
          var p=obj.promotes.filter(function(x){return !x || !({mianfeishi:1,assess:1,mrfl:1,activitycenter:1})[x.promoteId];});
          if(p.length!==obj.promotes.length){obj.promotes=p;changed=true;}
        }
      } else if(mode==="mytab" || mode==="mytabnew") {
        function wallet(x){return !!(x && ({"卡券":1,"钱包":1,"免费试":1,"大众评审":1}[String(x.title||"")] || {"me.card":1,"me.wallet":1,"me.mianfeishi":1,"me.assess":1}[String(x.tagId||"")]));}
        function essential(x){return !!(x && ({"订单":1,"收藏":1,"待评价":1,"最近浏览":1}[String(x.title||"")] || {"me.order":1,"me.favour":1,"me.toreview":1,"me.history":1}[String(x.tagId||"")]));}
        ["list","simpleList"].forEach(function(key){
          if(!Array.isArray(obj[key]))return;
          var old=obj[key].length;
          obj[key]=obj[key].filter(function(x){
            if(mode==="mytab") return x && x.title!=="笔记达人中心" && (!enabled("my_hide_wallet_row",true) || !wallet(x));
            return essential(x) || (!enabled("my_hide_wallet_row",true) && wallet(x));
          });
          if(old!==obj[key].length)changed=true;
        });
        if(Array.isArray(obj.noteList)&&obj.noteList.length){obj.noteList=[];changed=true;}
        if(obj.hitCheckInRefactorExp){obj.hitCheckInRefactorExp=false;changed=true;}
      } else if(mode==="life") {
        if(obj.unveilingExtra!==null){obj.unveilingExtra=null;changed=true;}
        if(obj.levelModule!==null){obj.levelModule=null;changed=true;}
        ["benefitItems","taskItems"].forEach(function(k){if(Array.isArray(obj[k])&&obj[k].length){obj[k]=[];changed=true;}});
        if(obj.cardState!==0){obj.cardState=0;changed=true;}
      } else if(mode==="user") {
        ["checkInCount","score"].forEach(function(k){if(Object.prototype.hasOwnProperty.call(obj,k)){delete obj[k];changed=true;}});
        if(obj.userGrade!==null){obj.userGrade=null;changed=true;}
        if(obj.userLevel!==null){obj.userLevel=null;changed=true;}
      } else if(mode==="search") {
        ["hotRankList","suggestEntryList","portalList","rankListSuggests"].forEach(function(k){if(Array.isArray(obj[k])&&obj[k].length){obj[k]=[];changed=true;}});
        if(obj.searchFeature&&Array.isArray(obj.searchFeature.itemList)&&obj.searchFeature.itemList.length){obj.searchFeature.itemList=[];changed=true;}
      } else if(mode==="direct") {
        if(Array.isArray(obj.directJumpConfig)&&obj.directJumpConfig.length){obj.directJumpConfig=[];changed=true;}
      }
      if(changed){f.value.replacement=stringToBytes(JSON.stringify(obj));return true;}
      return false;
    }
    return false;
  }
  function decodeGzip(cipher) {
    var plain=$crypto.aes.decrypt(cipher,{mode:"cbc",key:KEY,iv:IV,padding:"none"});
    var lastError=null;
    for(var end=plain.length;end>=Math.max(0,plain.length-16);end--){
      try{return $utils.ungzip(plain.subarray(0,end));}catch(e){lastError=e;}
    }
    throw lastError || new Error("dp gzip stream not found");
  }
  function encryptGzip(dpBytes) {
    var zipped=$utils.gzip(dpBytes), alignedLength=Math.ceil(zipped.length/16)*16;
    var padded=new Uint8Array(alignedLength);padded.set(zipped);
    return $crypto.aes.encrypt(padded,{mode:"cbc",key:KEY,iv:IV,padding:"none"}).ciphertext;
  }
  function emptyFeed() { return encryptGzip(new Uint8Array([0x41,0,0])); }
  function modify(root, source) {
    var changed=false, path=url.toLowerCase();
    if(path.indexOf("guesslike/indexfeeds.bin")>=0 || path.indexOf("guesslike/overseafeeds.bin")>=0) {
      if(enabled("home_hide_feed",true)) return {replace:emptyFeed()};
    } else if(path.indexOf("searchindexprompt.bin")>=0) {
      if(root.fields) for(var i=0;i<root.fields.length;i++){
        var sf=root.fields[i];
        if(sf.hash===0x987a && sf.value.type===0x41 && sf.value.children.length){sf.value.children=[];changed=true;}
      }
    } else if(path.indexOf("hotsuggest.bin")>=0) changed=mapJsonPayload(root,source,"search");
    else if(path.indexOf("searchdirectsuggest.bin")>=0) changed=mapJsonPayload(root,source,"direct");
    else if(path.indexOf("homeframe.bin")>=0) {
      if(root.fields) for(var h=0;h<root.fields.length;h++){
        var hf=root.fields[h]; if(hf.hash!==0x39b6 || hf.value.type!==0x41)continue;
        var tabs=hf.value.children, kept=[], hidden={
          home:enabled("hide_tab_city",false),
          hottopic:enabled("hide_tab_hottopic",true),
          nearby_2:enabled("hide_tab_nearby",true),
          newfollow:enabled("hide_tab_follow",true)
        };
        for(var t=0;t<tabs.length;t++) { var bt=fieldString(tabs[t],0x44c3,source); if(!hidden[bt])kept.push(tabs[t]); }
        if(kept.length!==tabs.length){if(!kept.length&&tabs.length){var homeTab=tabs[0];for(var fallbackIndex=0;fallbackIndex<tabs.length;fallbackIndex++){if(fieldString(tabs[fallbackIndex],0x44c3,source)==="home"){homeTab=tabs[fallbackIndex];break;}}kept=[homeTab];}hf.value.children=kept;changed=true;}
      }
    } else if(path.indexOf("indexmodules.bin")>=0) {
      if(root.fields) for(var a=0;a<root.fields.length;a++){
        var af=root.fields[a];if(af.hash!==0x95f4||af.value.type!==0x41)continue;
        var before=af.value.children.length;
        af.value.children=af.value.children.filter(function(el){
          if(!el.fields)return true;
          for(var q=0;q<el.fields.length;q++)if(valueString(el.fields[q].value,source)==="HomeOperationIconSectionNew")return false;
          return true;
        });
        if(before!==af.value.children.length)changed=true;
      }
    } else if(path.indexOf("operationcomponents.bin")>=0) {
      if(root.fields) for(var o=0;o<root.fields.length;o++){
        var of=root.fields[o];if(of.hash!==0x430||of.value.type!==0x41)continue;
        var old=of.value.children.length;
        of.value.children=of.value.children.filter(function(el){
          if(!el.fields)return true;
          for(var q=0;q<el.fields.length;q++)if(el.fields[q].hash===0xe34a&&valueString(el.fields[q].value,source)==="HomePageSideBarSection")return false;
          return true;
        });
        if(old!==of.value.children.length)changed=true;
      }
    } else if(path.indexOf("mytabfeedpromote")>=0) changed=mapJsonPayload(root,source,"promote");
    else if(path.indexOf("getmytabelementsv2")>=0) changed=mapJsonPayload(root,source,"mytab");
    else if(path.indexOf("getmytabelements")>=0) changed=mapJsonPayload(root,source,"mytabnew");
    else if(path.indexOf("mytablifeartistcard")>=0) changed=mapJsonPayload(root,source,"life");
    else if(path.indexOf("/mapi/user.bin")>=0) changed=mapJsonPayload(root,source,"user");
    if(root.fields && !path.match(/(?:homeframe|indexmodules|operationcomponents|mytab|search|guesslike)/)) {
      var retained=root.fields.filter(function(f){
        if(f.hash!==0x5708 || (f.value.type!==0x4f && f.value.type!==0x51) || !f.value.fields)return true;
        for(var i=0;i<f.value.fields.length;i++){
          var text=valueString(f.value.fields[i].value,source);
          if(text.indexOf("pexus-seckill-benefits")>=0)return false;
        }
        return true;
      });
      if(retained.length!==root.fields.length){root.fields=retained;changed=true;}
    }
    return changed ? {replace:null} : null;
  }
  try {
    if ((url.indexOf("guesslike/indexfeeds.bin") >= 0 || url.indexOf("guesslike/overseafeeds.bin") >= 0) &&
        enabled("home_hide_feed", true)) {
      done({ status: 200, headers: feedResponseHeaders(), body: emptyFeedResponse() });
      return;
    }
    if(url.indexOf("/mapi/halo/halo.newparam")>=0) {
      var str=typeof body==="string"?body:bytesToString(body);
      var from='my_favor_history\\":{\\"val\\":\\"s_a\\"}',to='my_favor_history\\":{\\"val\\":\\"nothing\\"}';
      if(str.indexOf(from)>=0) {
        var changed=str.split(from).join(to);
        done({body:typeof body==="string"?changed:stringToBytes(changed)});
      } else done({});
      return;
    }
    if(!(body instanceof Uint8Array) || !body.length || body.length>2500000 || body.length%16!==0){done({});return;}
    if(typeof $crypto==="undefined" || !$crypto.aes || typeof $utils==="undefined" || !$utils.ungzip || !$utils.gzip){done({});return;}
    var source=decodeGzip(body);
    var state={i:0};nodeCount=0;
    var root=parseNode(source,state,0);
    if(state.i!==source.length) throw new Error("dp trailing bytes");
    var result=modify(root,source);
    if(result && result.replace) { done({body:result.replace});return; }
    if(!result) { done({});return; }
    var encoded=serialize(root);
    var bytes=new Uint8Array(encoded);
    done({body:encryptGzip(bytes)});
  } catch(error) {
    try{console.log("Dianping binary response skipped: "+String(error));}catch(e){}
    done({});
  }
})();