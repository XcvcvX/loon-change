import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NODE = shutil.which("node")


class BaiduMapBinaryPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")

    def test_response_assembly_uses_one_payload_allocation_and_hashes_a_view(self):
        start = self.source.index("function assembleBaiduResponse(")
        end = self.source.index("\n}\n", start) + 2
        helper = self.source[start:end]

        self.assertIn('new Uint8Array(payloadOffset + payloadLength)', helper)
        self.assertIn("hash(body.subarray(payloadOffset))", helper)
        self.assertNotIn("mergeResultAndAds", helper)
        self.assertIn("// loon-change: Baidu protobuf single-encode MD5 header patch v1", helper)
        self.assertIn("const encodedHeader = repHeadType.encode(repHeadMessage).finish();", helper)
        self.assertIn("encodedHeader[digestOffset + i] = digest.charCodeAt(i);", helper)
        self.assertNotIn("encodedHeader.byteLength !== headerLength", helper)
        self.assertEqual(helper.count("repHeadType.encode(repHeadMessage).finish()"), 1)


    def test_only_ads_fields_create_binary_payload_views(self):
        marker = "// loon-change: Baidu protobuf target-only byte views v1"
        self.assertIn(marker, self.source)
        start = self.source.index("for(let i = 0; i < messageHeadLength; i++)")
        end = self.source.index("\n}\n\nif(invalidSegmentLayout || !adsFound", start)
        loop = self.source[start:end]
        self.assertEqual(loop.count("binaryBody.subarray("), 1)
        self.assertIn("if(name === 'Result'){", loop)
        self.assertIn("resultCount++;", loop)
        self.assertNotIn("resultOffset", loop)
        self.assertIn("}else if(name === 'Ads'){", loop)
        self.assertIn("const targetData = binaryBody.subarray(currentOffset, currentOffset + targetDataLength);", loop)
        self.assertNotIn("const targetData = binaryBody.subarray", loop.split("}else if(name === 'Ads'){", 1)[0])
        self.assertIn("assembleBaiduResponseSegments(", self.source)
        self.assertIn("replacementSegments", self.source)
        self.assertNotIn("newResult", loop)

    def test_rephead_message_head_collection_and_length_are_cached(self):
        marker = "// loon-change: Baidu protobuf header collection cache v1"
        self.assertIn(marker, self.source)
        start = self.source.index(marker)
        end = self.source.index("\n}\n\nif(invalidSegmentLayout || !adsFound", start)
        loop = self.source[start:end]
        self.assertIn("const messageHeadEntries = repHeadMessage.messageHead;", loop)
        self.assertIn("const messageHeadLength = messageHeadEntries.length;", loop)
        self.assertIn("for(let i = 0; i < messageHeadLength; i++)", loop)
        self.assertIn("let messageHead = messageHeadEntries[i];", loop)
        self.assertIn("// loon-change: Baidu protobuf target segment offset cache v1", loop)
        self.assertIn("const targetDataOffset = messageHead.offset;", loop)
        self.assertNotIn("messageHead.offset", loop.replace("const targetDataOffset = messageHead.offset;", ""))
        self.assertNotIn("repHeadMessage.messageHead.length", loop)
        self.assertNotIn("repHeadMessage.messageHead[i]", loop)

    def test_response_assembly_caches_header_entries(self):
        start = self.source.index("function assembleBaiduResponse(")
        end = self.source.index("\n}\n", start) + 2
        helper = self.source[start:end]
        self.assertIn("const messageHead = repHeadMessage.messageHead;", helper)
        self.assertIn("const resultHead = messageHead[0];", helper)
        self.assertIn("const adsHead = messageHead[1];", helper)
        self.assertNotIn("repHeadMessage.messageHead[0]", helper)
        self.assertNotIn("repHeadMessage.messageHead[1]", helper)


    def test_ads_content_collection_and_length_are_cached_for_target_filtering(self):
        marker = "// loon-change: BaiduMap launch-ad creative filtering v1"
        self.assertIn(marker, self.source)
        start = self.source.index(marker)
        end = self.source.index("if(invalidSegmentLayout || !adsFound", start)
        loop = self.source[start:end]
        self.assertIn("const adsContent = adsMessage.content;", loop)
        self.assertIn("const adsContentLength = adsContent.length;", loop)
        self.assertIn("for (let j = 0; j < adsContentLength; j++)", loop)
        self.assertIn("const item = adsContent[j];", loop)
        self.assertIn("const retainedAdsContent = [];", loop)
        self.assertIn("adsMessage.content = retainedAdsContent;", loop)
        self.assertNotIn("adsMessage.content.length", loop)
        self.assertNotIn("adsMessage.content[j]", loop)
        self.assertNotIn("item.start =", loop)
        self.assertNotIn("item.end =", loop)


    def test_all_ads_segments_are_collected_without_a_separate_result_copy(self):
        self.assertIn("const replacementSegments = [];", self.source)
        self.assertIn("replacementSegments[i] = adsType.encode(adsMessage).finish();", self.source)
        self.assertIn("assembleBaiduResponseSegments(", self.source)
        self.assertNotIn("newResult = binaryBody.subarray", self.source)
        self.assertNotIn("newAds = adsType.encode(adsMessage).finish();", self.source)
        self.assertIn("resultCount !== 1", self.source)
        self.assertIn("invalidSegmentLayout", self.source)

    def test_binary_input_reuses_existing_uint8array(self):
        self.assertIn("const binaryBody = responseBytes instanceof Uint8Array", self.source)
        self.assertNotIn("new Uint8Array($response.bodyBytes)", self.source)
        self.assertIn("$done({bodyBytes: body.buffer})", self.source)
        self.assertNotIn("body.buffer.slice(", self.source)
        self.assertIn("function createBaiduMd5() {", self.source)
        self.assertIn("replacementSegments, createBaiduMd5()", self.source)

    @unittest.skipUnless(NODE, "Node.js is required for binary assembly regression tests")
    def test_actual_assembly_helper_preserves_payload_and_header_metadata(self):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const crypto = require("crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("function assembleBaiduResponse(");
if (start < 0) throw new Error("assembly helper not found");
const end = source.indexOf("\n}\n", start) + 2
if (end < 2) throw new Error("assembly helper end not found");
let encodeCalls = 0;
const context = {
  Uint8Array,
  DataView,
  TextEncoder,
  md5(bytes) {
    return crypto.createHash("md5").update(Buffer.from(bytes)).digest("hex");
  },
  repHeadType: {
    encode(value) {
      encodeCalls++;
      return { finish() { return new TextEncoder().encode(JSON.stringify(value)); } };
    }
  }
};
vm.createContext(context);
vm.runInContext(source.slice(start, end) + "; globalThis.run = assembleBaiduResponse;", context);
const result = new Uint8Array([1, 2, 3, 4]);
const ads = new Uint8Array([9, 8, 7]);
const header = {
  md5: "",
  messageHead: [
    { name: "Result", offset: 0, length: 0 },
    { name: "Ads", offset: 0, length: 0 }
  ]
};
const body = context.run(header, context.repHeadType, result, ads, context.md5);
if (encodeCalls !== 1) throw new Error("RepHead must be encoded exactly once");
const headerLength = new DataView(body.buffer, body.byteOffset, 4).getInt32(0);
const decodedHeader = JSON.parse(new TextDecoder().decode(body.subarray(4, 4 + headerLength)));
const payloadOffset = 4 + headerLength;
const payload = body.subarray(payloadOffset);
const expectedPayload = Buffer.concat([Buffer.from(result), Buffer.from(ads)]);
if (!Buffer.from(payload).equals(expectedPayload)) throw new Error("payload bytes/order changed");
const expectedHash = crypto.createHash("md5").update(expectedPayload).digest("hex");
if (decodedHeader.md5 !== expectedHash) throw new Error("MD5 mismatch");
if (decodedHeader.messageHead[0].length !== result.length) throw new Error("Result length mismatch");
if (decodedHeader.messageHead[1].offset !== result.length) throw new Error("Ads offset mismatch");
if (decodedHeader.messageHead[1].length !== ads.length) throw new Error("Ads length mismatch");
process.stdout.write("ok");
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/baidumap/baidu-map-protobuf.js")],
            capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertEqual(completed.stdout, "ok")


    @unittest.skipUnless(NODE, "Node.js is required for multi-Ads reconstruction tests")
    def test_multi_ads_reconstruction_supports_zero_through_three_segments_and_fails_closed(self):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const crypto = require("crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const start = source.indexOf("function assembleBaiduResponseSegments(");
if (start < 0) throw new Error("multi-segment assembly helper not found");
const end = source.indexOf("\n}\n", start) + 2
if (end < 2) throw new Error("multi-segment helper end not found");
let encodeCalls = 0;
const context = {
  Uint8Array,
  DataView,
  TextEncoder,
  md5(bytes) { return crypto.createHash("md5").update(Buffer.from(bytes)).digest("hex"); },
  repHeadType: {
    encode(value) {
      encodeCalls++;
      return { finish() { return new TextEncoder().encode(JSON.stringify(value)); } };
    }
  }
};
vm.createContext(context);
vm.runInContext(source.slice(start, end) + "; globalThis.run = assembleBaiduResponseSegments;", context);

for (let adsCount = 0; adsCount <= 3; adsCount++) {
  const payload = [0xA0, 0xA1];
  const headers = [];
  function add(name, bytes) {
    if (payload.length % 2 === 1) payload.push(0xEE);
    const offset = payload.length;
    for (const byte of bytes) payload.push(byte);
    headers.push({name, offset, length: bytes.length});
  }
  add("Result", [1, 2, 3]);
  for (let i = 0; i < adsCount; i++) add("Ads", [10 + i, 20 + i]);
  add("Opaque", [77, 78, 79]);
  payload.push(0xAF, 0xB0);

  // Deliberately reverse messageHead order: it must not be treated as payload order.
  const messageHead = headers.slice().reverse().map(h => ({...h}));
  const replacements = [];
  for (let i = 0; i < messageHead.length; i++) {
    if (messageHead[i].name === "Ads") {
      replacements[i] = new Uint8Array([120 + i, 121 + i, 122 + i, 123 + i]);
    }
  }

  const expectedPayload = [];
  const expectedOffsets = [];
  const expectedLengths = [];
  const sorted = messageHead.map((h, index) => ({...h, index})).sort((a, b) => a.offset - b.offset);
  let sourceCursor = 0;
  for (const segment of sorted) {
    for (let p = sourceCursor; p < segment.offset; p++) expectedPayload.push(payload[p]);
    const replacement = replacements[segment.index];
    expectedOffsets[segment.index] = expectedPayload.length;
    expectedLengths[segment.index] = replacement ? replacement.length : segment.length;
    if (replacement) {
      for (const byte of replacement) expectedPayload.push(byte);
    } else {
      for (let p = segment.offset; p < segment.offset + segment.length; p++) expectedPayload.push(payload[p]);
    }
    sourceCursor = segment.offset + segment.length;
  }
  for (let p = sourceCursor; p < payload.length; p++) expectedPayload.push(payload[p]);

  const header = {md5: "", messageHead};
  const beforeEncode = encodeCalls;
  const body = context.run(header, context.repHeadType, new Uint8Array(payload), 0, replacements, context.md5);
  if (encodeCalls - beforeEncode !== 1) throw new Error("RepHead must be encoded exactly once");
  const headerLength = new DataView(body.buffer, body.byteOffset, 4).getInt32(0);
  const decodedHeader = JSON.parse(new TextDecoder().decode(body.subarray(4, 4 + headerLength)));
  const outputPayload = body.subarray(4 + headerLength);
  if (Buffer.from(outputPayload).compare(Buffer.from(expectedPayload)) !== 0) {
    throw new Error("multi-segment payload order, gaps, or trailing bytes changed for Ads count " + adsCount);
  }
  if (decodedHeader.messageHead.length !== messageHead.length) throw new Error("header entry count changed");
  for (let i = 0; i < messageHead.length; i++) {
    if (decodedHeader.messageHead[i].offset !== expectedOffsets[i]) throw new Error("segment offset mismatch");
    if (decodedHeader.messageHead[i].length !== expectedLengths[i]) throw new Error("segment length mismatch");
    if (decodedHeader.messageHead[i].name !== messageHead[i].name) throw new Error("messageHead order changed");
  }
  const digest = crypto.createHash("md5").update(Buffer.from(outputPayload)).digest("hex");
  if (decodedHeader.md5 !== digest) throw new Error("rebuilt payload MD5 mismatch");
}

function expectThrow(header, bytes, message) {
  let threw = false;
  try {
    context.run(header, context.repHeadType, new Uint8Array(bytes), 0, [], context.md5);
  } catch (error) {
    threw = true;
    if (!String(error.message).includes(message)) throw error;
  }
  if (!threw) throw new Error("expected fail-closed error: " + message);
}
expectThrow({md5: "", messageHead: [
  {name: "Result", offset: 0, length: 1},
  {name: "Result", offset: 1, length: 1}
]}, [1, 2], "exactly one Result");
expectThrow({md5: "", messageHead: [
  {name: "Result", offset: 0, length: 2},
  {name: "Ads", offset: 1, length: 1}
]}, [1, 2], "overlap");
expectThrow({md5: "", messageHead: [
  {name: "Result", offset: 0, length: 3}
]}, [1, 2], "bounds");
process.stdout.write("ok");
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/baidumap/baidu-map-protobuf.js")],
            capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertEqual(completed.stdout, "ok")

    def test_rephead_md5_placeholder_is_patched_without_reencoding(self):
        start = self.source.index("function assembleBaiduResponse(")
        end = self.source.index("\n}\n", start) + 2
        helper = self.source[start:end]
        self.assertEqual(helper.count("repHeadType.encode(repHeadMessage).finish()"), 1)
        self.assertIn("let digestOffset = -1;", helper)
        self.assertIn("encodedHeader[digestOffset + i] = digest.charCodeAt(i);", helper)
        self.assertIn('throw new Error("BaiduMap MD5 placeholder is ambiguous");', helper)

    def test_md5_placeholder_scan_uses_native_candidate_indexing(self):
        start = self.source.index("function assembleBaiduResponse(")
        end = self.source.index("\n}\n", start) + 2
        helper = self.source[start:end]
        self.assertIn("// loon-change: Baidu protobuf MD5 placeholder indexed scan v1", helper)
        self.assertIn("let candidateOffset = encodedHeader.indexOf(0x30);", helper)
        self.assertIn("encodedHeader.indexOf(0x30, candidateOffset + 1)", helper)
        self.assertNotIn("for (let i = 0; i <= encodedHeader.byteLength - 32; i++)", helper)
        self.assertIn('throw new Error("BaiduMap MD5 placeholder is ambiguous");', helper)
        self.assertIn('throw new Error("BaiduMap MD5 placeholder not found in encoded RepHead");', helper)


class ResponseScriptAuditTests(unittest.TestCase):
    def test_taobao_handler_has_one_parse_and_no_allocating_array_transform(self):
        source = (ROOT / "scripts/taobao/taobao.js").read_text(encoding="utf-8")
        self.assertEqual(source.count("JSON.parse("), 1)
        self.assertEqual(source.count("JSON.stringify("), 1)
        self.assertNotIn(".filter(", source)
        self.assertNotIn(".map(", source)

    def test_taobao_handler_skips_serialization_for_unchanged_responses(self):
        source = (ROOT / "scripts/taobao/taobao.js").read_text(encoding="utf-8")
        self.assertIn("let modified = false;", source)
        self.assertIn('$done(modified ? {body: JSON.stringify(obj)} : {});', source)
        self.assertEqual(source.count("JSON.parse("), 1)
        self.assertEqual(source.count("JSON.stringify("), 1)

    def test_didi_response_triggers_use_the_local_compacted_runtime(self):
        plugin = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        source = (ROOT / "scripts/didi/didi.js").read_text(encoding="utf-8")
        legacy_source = (ROOT / "fixtures/legacy/didi-ads.js").read_text(encoding="utf-8")
        local_target = "script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/didi/didi.js"
        remote_target = "script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/didi.js"
        self.assertEqual(plugin.count(local_target), 4)
        self.assertNotIn(remote_target, plugin)
        self.assertNotIn("scripts/didi/didi-ads.js", plugin)
        self.assertIn("function compactDidiByField(items, mode)", source)
        self.assertNotIn(".filter(", source)
        self.assertIn("function filterInPlace", legacy_source)



class TaobaoLazySerializationRuntimeTests(unittest.TestCase):
    runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
let doneResult, parseCalls = 0, stringifyCalls = 0;
const nativeJSON = JSON;
const trackedJSON = {
  parse(value) { parseCalls++; return nativeJSON.parse(value); },
  stringify(value) { stringifyCalls++; return nativeJSON.stringify(value); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: payload.url },
  $response: { body: payload.body === null ? "" : nativeJSON.stringify(payload.body) },
  $done(value) { doneResult = value; }
};
vm.runInNewContext(source, context, { timeout: 5000 });
process.stdout.write(nativeJSON.stringify({
  done: doneResult || null,
  parseCalls,
  stringifyCalls
}));
"""

    def run_script(self, url, body):
        if not NODE:
            self.skipTest("Node.js is required for Taobao runtime tests")
        completed = subprocess.run(
            [NODE, "-e", self.runner, str(ROOT / "scripts/taobao/taobao.js")],
            input=__import__("json").dumps({"url": url, "body": body}),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return __import__("json").loads(completed.stdout)

    def test_noop_video_splash_and_poplayer_responses_skip_stringify(self):
        cases = [
            (
                "https://guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query",
                {"data": {"duration": 0, "resources": [], "caches": [], "respTimeInMs": 0}},
            ),
            (
                "https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get",
                {"data": {"containers": {"splash_home_base": {"base": {"sections": [
                    {"bizData": {"normal": {"data": [{"id": "keep"}]}}}
                ]}}}}},
            ),
            (
                "https://poplayer.template.alibaba.com/example.json",
                {"res": {"images": [], "videos": []}, "enable": False, "mainRes": {"images": []}},
            ),
        ]
        for url, body in cases:
            with self.subTest(url=url):
                result = self.run_script(url, body)
                self.assertEqual(result["done"], {})
                self.assertEqual(result["parseCalls"], 1)
                self.assertEqual(result["stringifyCalls"], 0)

    def test_video_query_mutations_still_serialize_once(self):
        result = self.run_script(
            "https://guide-acs.m.taobao.com/gw/mtop.taobao.cloudvideo.video.query",
            {"data": {"duration": "12", "resources": [1], "caches": [2], "respTimeInMs": 3}},
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        body = __import__("json").loads(result["done"]["body"])
        self.assertEqual(body["data"]["duration"], "0")
        self.assertEqual(body["data"]["resources"], [])
        self.assertEqual(body["data"]["caches"], [])
        self.assertEqual(body["data"]["respTimeInMs"], "3818332800000")

    def test_splash_mutations_still_apply_to_target_creative_items(self):
        result = self.run_script(
            "https://guide-acs.m.taobao.com/gw/mtop.taobao.wireless.home.splash.awesome.get",
            {"data": {"containers": {"splash_home_base": {"base": {"sections": [
                {"bizData": {"taobao-splash": {"data": [
                    {"waitTime": "5", "imgUrl": "https://img.example/ad.jpg", "videoUrl": "https://video.example/ad.mp4"}
                ]}}}
            ]}}}}},
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        item = __import__("json").loads(result["done"]["body"])["data"]["containers"]["splash_home_base"]["base"]["sections"][0]["bizData"]["taobao-splash"]["data"][0]
        self.assertEqual(item["waitTime"], "0")
        self.assertEqual(item["times"], "0")
        self.assertEqual(item["startTime"], "3818332800000")
        self.assertEqual(item["imgUrl"], "")
        self.assertEqual(item["videoUrl"], "")

    def test_poplayer_mutations_still_clear_creatives_once(self):
        result = self.run_script(
            "https://poplayer.template.alibaba.com/example.json",
            {"res": {"images": [1], "videos": [2]}, "enable": True, "mainRes": {"images": [3]}},
        )
        self.assertEqual(result["parseCalls"], 1)
        self.assertEqual(result["stringifyCalls"], 1)
        body = __import__("json").loads(result["done"]["body"])
        self.assertEqual(body["res"]["images"], [])
        self.assertEqual(body["res"]["videos"], [])
        self.assertFalse(body["enable"])
        self.assertEqual(body["mainRes"]["images"], [])

    def test_empty_body_returns_without_json_work(self):
        result = self.run_script("https://poplayer.template.alibaba.com/example.json", None)
        self.assertEqual(result["done"], {})
        self.assertEqual(result["parseCalls"], 0)
        self.assertEqual(result["stringifyCalls"], 0)



class BaiduMapAdsPreflightTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")

    def test_signature_gate_covers_launch_placements_and_observed_creative_hosts(self):
        marker = "// loon-change: BaiduMap launch-ad signature scan v2"
        self.assertIn(marker, self.source)
        helper = self.source[self.source.index(marker):]
        for signature in (
            '"banner"', '"splash"', '"start_screen"', '"launch"', '"startup"',
            '"adkwai.com"', '"66mobi.com"', '"adukwai.com"', '"1rtb.com"',
            '"uczzd.cn"', '"360buyimg.com/tgx"',
            '"images.pinduoduo.com/marketing_api"',
        ):
            self.assertIn(signature, helper)
        self.assertIn("buffer.indexOf(firstByte, start)", helper)
        self.assertIn("buffer.indexOf(firstByte, index + 1)", helper)

    def test_launch_creatives_are_removed_without_mutating_dates_or_clearing_other_ads(self):
        marker = "// loon-change: BaiduMap launch-ad creative filtering v1"
        self.assertIn(marker, self.source)
        start = self.source.index(marker)
        end = self.source.index("if(invalidSegmentLayout || !adsFound", start)
        block = self.source[start:end]
        self.assertIn("const retainedAdsContent = [];", block)
        self.assertIn("adsMessage.content = retainedAdsContent;", block)
        self.assertIn("replacementSegments[i] = adsType.encode(adsMessage).finish();", block)
        self.assertIn("data.indexOf(\"adkwai.com\")", block)
        self.assertIn("data.indexOf(\"images.pinduoduo.com/marketing_api\")", block)
        self.assertNotIn("item.start =", block)
        self.assertNotIn("item.end =", block)

    @unittest.skipUnless(NODE, "Node.js is required for BaiduMap protobuf runtime tests")
    def test_runtime_filters_launch_and_external_creatives_preserving_unrelated_entries(self):
        runner = r"""
const fs = require("fs"), vm = require("vm"), crypto = require("crypto");
let source = fs.readFileSync(process.argv[1], "utf8").replace(
  "baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);",
  "baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson); globalThis.baiduMapRoot = baiduMapRoot;"
);
function varint(value) { const out=[]; value >>>= 0; while(value>127){out.push((value&127)|128);value>>>=7;} out.push(value);return out; }
function bytesField(id,value){return [...varint((id<<3)|2),...varint(value.length),...value];}
function stringField(id,value){return bytesField(id,Array.from(Buffer.from(value,"utf8")));}
function intField(id,value){return [...varint(id<<3),...varint(value)];}
function content(item){
  const fields=[...stringField(1,item.type)];
  if(item.data) fields.push(...stringField(2,item.data));
  if(item.start!==undefined) fields.push(...intField(4,item.start));
  if(item.end!==undefined) fields.push(...intField(5,item.end));
  return fields;
}
function fixture(items, includeAds=true){
  const result=[8,0], ads=[...bytesField(1,[...intField(1,123)])];
  for(const item of items) ads.push(...bytesField(2,content(item)));
  const payload=[...result], heads=[...stringField(1,"0123456789abcdef0123456789abcdef")];
  heads.push(...bytesField(3,[...intField(1,0),...intField(2,result.length),...stringField(3,"Result")]));
  if(includeAds){
    heads.push(...bytesField(3,[...intField(1,result.length),...intField(2,ads.length),...stringField(3,"Ads")]));
    payload.push(...ads);
  }
  const prefix=Buffer.alloc(4);prefix.writeInt32BE(heads.length,0);
  return new Uint8Array(Buffer.concat([prefix,Buffer.from(heads),Buffer.from(payload)]));
}
function run(items, includeAds=true){
  const input=fixture(items,includeAds); let doneResult;
  const context={$response:{body:input},$done(v){doneResult=v;},console:{log(){},warn(){},error(){}}};
  vm.runInNewContext(source,context,{timeout:10000});
  if(!doneResult) throw new Error("script did not complete");
  if(!doneResult.body) return {changed:false,root:!!context.baiduMapRoot};
  const bytes=new Uint8Array(doneResult.body), prefix=new DataView(bytes.buffer,bytes.byteOffset,4).getInt32(0);
  const root=context.baiduMapRoot, head=root.lookupType("RepHead").decode(bytes.subarray(4,4+prefix));
  const adsHead=head.messageHead.find(x=>x.name==="Ads");
  const adsStart=4+prefix+adsHead.offset, ads=root.lookupType("Ads").decode(bytes.subarray(adsStart,adsStart+adsHead.length));
  const digest=crypto.createHash("md5").update(Buffer.from(bytes.subarray(4+prefix))).digest("hex");
  return {changed:true,types:ads.content.map(x=>x.type),data:ads.content.map(x=>x.data||""),count:ads.content.length,optionLasttime:ads.option.lasttime,md5Valid:head.md5===digest};
}
const cases=[
  {name:"banner",items:[{type:"home_banner",start:1,end:2}],count:0},
  {name:"splash",items:[{type:"splash_screen1040"}],count:0},
  {name:"start-screen",items:[{type:"start_screen"}],count:0},
  {name:"launch",items:[{type:"launch_screen"}],count:0},
  {name:"startup",items:[{type:"startup"}],count:0},
  {name:"adkwai",items:[{type:"ordinary",data:"https://p66-ad.adkwai.com/creative.png"}],count:0},
  {name:"66mobi",items:[{type:"ordinary",data:"https://tstatic.66mobi.com/sspCreative/a.jpg"}],count:0},
  {name:"adukwai",items:[{type:"ordinary",data:"https://p4-lm.adukwai.com/creative.jpg"}],count:0},
  {name:"1rtb",items:[{type:"ordinary",data:"https://cdn.1rtb.com/s1000/taobao.jpg"}],count:0},
  {name:"uc",items:[{type:"ordinary",data:"https://image.uczzd.cn/?id=1"}],count:0},
  {name:"jd",items:[{type:"ordinary",data:"https://img2.360buyimg.com/tgx/jfs/a.jpg"}],count:0},
  {name:"pdd",items:[{type:"ordinary",data:"https://images.pinduoduo.com/marketing_api/a.jpg"}],count:0}
];
for(const c of cases){const r=run(c.items);if(!r.changed||r.count!==c.count||!r.md5Valid)throw new Error(c.name+" failed "+JSON.stringify(r));}
const mixed=run([
  {type:"home_banner",start:1,end:2},
  {type:"ordinary_creative",data:"https://cdn.1rtb.com/s1000/waimai.jpg"},
  {type:"in_map_card",data:"https://map.baidu.com/poi/card.jpg"}
]);
if(!mixed.changed||mixed.count!==1||mixed.types[0]!=="in_map_card"||mixed.data[0]!=="https://map.baidu.com/poi/card.jpg"||!mixed.md5Valid||mixed.optionLasttime!==123)
  throw new Error("mixed preservation failed "+JSON.stringify(mixed));
const clean=run([{type:"ordinary_creative",data:"https://example.com/poi.png"}]);
if(clean.changed||clean.root!==false)throw new Error("ordinary response should pass through untouched");
const noAds=run([],false);
if(noAds.changed||noAds.root!==false)throw new Error("missing Ads section should pass through untouched");
process.stdout.write("ok");
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(ROOT / "scripts/baidumap/baidu-map-protobuf.js")],
            capture_output=True, text=True, check=False, timeout=20,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertEqual(completed.stdout, "ok")

    def test_response_processing_remains_scoped_to_ads_segment(self):
        start = self.source.index("}else if(name === 'Ads'){")
        end = self.source.index("if(invalidSegmentLayout || !adsFound", start)
        block = self.source[start:end]
        self.assertIn("if (!hasBaiduTargetAds(binaryBody, currentOffset, targetDataLength)) continue;", block)
        self.assertIn("adsMessage.content = retainedAdsContent;", block)
        self.assertIn("const adsType = baiduMapRoot.lookupType(name);", block)
        self.assertNotIn("DOMAIN-SUFFIX", block)


if __name__ == "__main__":
    unittest.main()
