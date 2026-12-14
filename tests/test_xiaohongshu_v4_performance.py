import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is required for the Xiaohongshu runtime regression tests")
class XiaohongshuV4SinglePassTests(unittest.TestCase):
    def run_script(self, url, body, disable_filter=False, initial_store=None, track_feed_length=False, track_image_access=False, track_comment_arrays=False, track_video_info_parse=False, video_info_values=None, raw_response_body=None, track_video_save_lookup=False, track_image_array_lengths=False, guard_imagefeed_callbacks=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync("scripts/xiaohongshu/xiaohongshu-v4.js", "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const store = new Map(Object.entries(payload.store || {}));
const storeReadCounts = { redBookVideoFeed: 0 };
const nativeJSON = JSON;
const trackedVideoInfo = new Set(payload.videoInfoValues || []);
const videoInfoParseCounts = Object.create(null);
const responseParseStats = { count: 0 };
const responseStringifyStats = { count: 0 };
const responseObjects = new WeakSet();
const videoFeedLookupStats = { lengthReads: 0, indexReads: 0 };
let trackVideoFeedLookupReads = true;
const feedLengthStats = { reads: 0, writes: 0 };
const imageAccessStats = {
  livePhoto: 0, livePhotoFileId: 0, media: 0, stream: 0,
  h265: 0, firstStream: 0, videoId: 0, masterUrl: 0
};
const commentArrayStats = Object.create(null);
const imageArrayLengthStats = { arrays: 0, reads: 0 };
let trackImageArrayLengthReads = false;
let trackFeedLengthReads = true;
let trackImageAccessReads = true;
let trackCommentArrayReads = true;
function instrumentImageArrays(value, seen) {
  if (!value || typeof value !== "object" || seen.has(value)) return value;
  seen.add(value);
  if (Array.isArray(value)) {
    imageArrayLengthStats.arrays++;
    const length = value.length;
    for (let index = 0; index < length; index++) {
      value[index] = instrumentImageArrays(value[index], seen);
    }
    return new Proxy(value, {
      get(target, property, receiver) {
        if (trackImageArrayLengthReads && property === "length") imageArrayLengthStats.reads++;
        return Reflect.get(target, property, receiver);
      }
    });
  }
  for (const key in value) {
    if (Object.prototype.hasOwnProperty.call(value, key)) {
      value[key] = instrumentImageArrays(value[key], seen);
    }
  }
  return value;
}
function instrumentCommentArray(owner, key, label) {
  const values = owner && owner[key];
  if (!Array.isArray(values)) return values;
  const stats = commentArrayStats[label] || { lengthReads: 0, indexReads: 0 };
  commentArrayStats[label] = stats;
  owner[key] = new Proxy(values, {
    get(target, property, receiver) {
      if (trackCommentArrayReads && property === "length") stats.lengthReads++;
      else if (trackCommentArrayReads && /^(0|[1-9]\d*)$/.test(String(property))) stats.indexReads++;
      return Reflect.get(target, property, receiver);
    }
  });
  return values;
}
let doneResult;
const context = {
  // Make the bundled Env helper select Loon storage rather than writing box.dat
  // into the GitHub Actions workspace.
  $loon: {},
  $persistentStore: {
    read(key) { if (key === "redBookVideoFeed") storeReadCounts.redBookVideoFeed++; return store.has(key) ? store.get(key) : null; },
    write(value, key) { store.set(key, value); return true; }
  },
  $request: { url: payload.url },
  $response: { body: payload.rawResponseBody === undefined ? JSON.stringify(payload.body) : payload.rawResponseBody },
  $done: value => { doneResult = value; },
  console: { log() {}, warn() {}, error() {} },
  JSON: {
    parse(text) {
      if (payload.responseBodyText !== undefined && text === payload.responseBodyText) {
        responseParseStats.count++;
      }
      if (payload.trackVideoInfoParse && trackedVideoInfo.has(text)) {
        videoInfoParseCounts[text] = (videoInfoParseCounts[text] || 0) + 1;
      }
      const parsed = nativeJSON.parse(text);
      if (payload.responseBodyText !== undefined && text === payload.responseBodyText) responseObjects.add(parsed);
      if (payload.trackVideoSaveLookup && payload.url.includes("/v10/note/video/save") && Array.isArray(parsed)) {
        return new Proxy(parsed, {
          get(target, property, receiver) {
            if (trackVideoFeedLookupReads && property === "length") videoFeedLookupStats.lengthReads++;
            else if (trackVideoFeedLookupReads && typeof property === "string" && /^(0|[1-9]\d*)$/.test(property)) videoFeedLookupStats.indexReads++;
            return Reflect.get(target, property, receiver);
          }
        });
      }
      if (payload.trackCommentArrays) {
        const data = parsed?.data;
        const comments = data?.comments;
        if (Array.isArray(comments)) {
          instrumentCommentArray(data, "comments", "comments");
          for (let commentIndex = 0; commentIndex < comments.length; commentIndex++) {
            const comment = comments[commentIndex];
            if (!comment || typeof comment !== "object") continue;
            instrumentCommentArray(comment, "pictures", "topPictures");
            const subComments = instrumentCommentArray(comment, "sub_comments", "subComments");
            instrumentCommentArray(comment, "videos", "topVideos");
            if (Array.isArray(subComments)) {
              for (let subIndex = 0; subIndex < subComments.length; subIndex++) {
                const subComment = subComments[subIndex];
                if (subComment && typeof subComment === "object") {
                  instrumentCommentArray(subComment, "pictures", "subPictures");
                }
              }
            }
          }
        }
      }
      if (payload.trackImageAccess) {
        const images = parsed?.data?.[0]?.note_list?.[0]?.images_list;
        const image = Array.isArray(images) ? images[0] : null;
        const livePhoto = image?.live_photo;
        const media = livePhoto?.media;
        const stream = media?.stream;
        const h265 = stream?.h265;
        const firstStream = h265?.[0];
        if (image && livePhoto && media && stream && h265 && firstStream) {
          const livePhotoFileId = image.live_photo_file_id;
          const videoId = media.video_id;
          const masterUrl = firstStream.master_url;
          Object.defineProperty(image, "live_photo", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.livePhoto++; return livePhoto; }
          });
          Object.defineProperty(image, "live_photo_file_id", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.livePhotoFileId++; return livePhotoFileId; }
          });
          Object.defineProperty(livePhoto, "media", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.media++; return media; }
          });
          Object.defineProperty(media, "stream", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.stream++; return stream; }
          });
          Object.defineProperty(stream, "h265", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.h265++; return h265; }
          });
          Object.defineProperty(h265, "0", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.firstStream++; return firstStream; },
            set(value) { Object.defineProperty(h265, "0", { configurable: true, enumerable: true, writable: true, value }); }
          });
          Object.defineProperty(media, "video_id", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.videoId++; return videoId; }
          });
          Object.defineProperty(firstStream, "master_url", {
            configurable: true, enumerable: true,
            get() { if (trackImageAccessReads) imageAccessStats.masterUrl++; return masterUrl; }
          });
        }
      }
      if (payload.trackImageArrayLengths) {
        const images = parsed?.data?.[0]?.note_list?.[0]?.images_list;
        if (Array.isArray(images)) {
          parsed.data[0].note_list[0].images_list = instrumentImageArrays(images, new WeakSet());
          trackImageArrayLengthReads = true;
        }
      }
      if (payload.trackFeedLength && Array.isArray(parsed.data)) {
        parsed.data = new Proxy(parsed.data, {
          get(target, key, receiver) {
            if (key === "length" && trackFeedLengthReads) feedLengthStats.reads++;
            return Reflect.get(target, key, receiver);
          },
          set(target, key, value, receiver) {
            if (key === "length" && trackFeedLengthReads) feedLengthStats.writes++;
            return Reflect.set(target, key, value, receiver);
          }
        });
      }
      return parsed;
    },
    stringify(value) {
      if (responseObjects.has(value)) responseStringifyStats.count++;
      const previousLengthTracking = trackFeedLengthReads;
      const previousImageTracking = trackImageAccessReads;
      const previousCommentTracking = trackCommentArrayReads;
      const previousVideoFeedTracking = trackVideoFeedLookupReads;
      const previousImageArrayLengthTracking = trackImageArrayLengthReads;
      trackFeedLengthReads = false;
      trackImageArrayLengthReads = false;
      trackVideoFeedLookupReads = false;
      trackImageAccessReads = false;
      trackCommentArrayReads = false;
      try { return nativeJSON.stringify(value); }
      finally {
        trackFeedLengthReads = previousLengthTracking;
        trackImageAccessReads = previousImageTracking;
        trackCommentArrayReads = previousCommentTracking;
        trackVideoFeedLookupReads = previousVideoFeedTracking;
        trackImageArrayLengthReads = previousImageArrayLengthTracking;
      }
    }
  }
};
if (payload.disableFilter) {
  vm.runInNewContext("Array.prototype.filter = function() { throw new Error('Array.filter allocation remains'); };", context);
}
if (payload.guardImagefeedCallbacks) {
  vm.runInNewContext(
    "Array.prototype.forEach = function() { throw new Error('imagefeed callback forEach remains'); }; " +
    "Array.prototype.some = function() { throw new Error('imagefeed callback some remains'); };",
    context
  );
}
vm.runInNewContext(source, context, { timeout: 5000 });
const result = {
  done: Boolean(doneResult),
  body: doneResult && typeof doneResult.body === "string" ? JSON.parse(doneResult.body) : null,
  store: Object.fromEntries(store),
  storeReadCounts,
  feedLengthStats,
  imageAccessStats,
  commentArrayStats,
  videoInfoParseCounts,
  responseParseStats,
  responseStringifyStats,
  doneKeys: doneResult ? Object.keys(doneResult) : [],
  videoFeedLookupStats,
  imageArrayLengthStats
};
process.stdout.write(JSON.stringify(result));
"""
        payload = {"url": url, "body": body, "disableFilter": disable_filter, "store": initial_store or {}, "trackFeedLength": track_feed_length, "trackImageAccess": track_image_access, "trackCommentArrays": track_comment_arrays, "trackVideoInfoParse": track_video_info_parse, "videoInfoValues": video_info_values or [], "trackVideoSaveLookup": track_video_save_lookup, "trackImageArrayLengths": track_image_array_lengths, "guardImagefeedCallbacks": guard_imagefeed_callbacks}
        if raw_response_body is None:
            payload["responseBodyText"] = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        else:
            payload["rawResponseBody"] = raw_response_body
        result = subprocess.run(
            [NODE, "-e", runner],
            input=json.dumps(payload, ensure_ascii=False),
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        output_lines = [line for line in result.stdout.splitlines() if line.strip()]
        if not output_lines:
            self.fail(f"Node runtime produced no JSON output; stderr={result.stderr!r}")
        return json.loads(output_lines[-1])

    @staticmethod
    def video_item(item_id, url, include_download=False):
        return {
            "id": item_id,
            "model_type": "note",
            "media_save_config": {
                "disable_save": True,
                "disable_watermark": False,
                "disable_weibo_cover": False,
            },
            "function_switch": [
                {"type": "video_download", "enable": False, "reason": "restricted"}
            ],
            "share_info": {
                "function_entries": (
                    [{"type": "video_download"}]
                    if include_download else [{"type": "share"}]
                )
            },
            "video_info_v2": {
                "media": {
                    "stream": {
                        "h265": [{
                            "master_url": url,
                            "width": 1080,
                            "height": 1920,
                            "avg_bitrate": 3000000,
                        }],
                        "h264": [],
                    }
                }
            },
        }

    def test_unsupported_route_skips_response_json_parse_even_for_invalid_json(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/user/profile",
            {},
            raw_response_body="{invalid-json",
        )
        self.assertTrue(result["done"])
        self.assertIsNone(result["body"])
        self.assertEqual(result["responseParseStats"]["count"], 0)

    def test_supported_route_parses_response_exactly_once(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/search/banner_list",
            {"data": {"items": [{"id": "banner"}]}},
        )
        self.assertTrue(result["done"])
        self.assertEqual(result["body"]["data"], {})
        self.assertEqual(result["responseParseStats"]["count"], 1)

    def test_supported_route_gate_covers_every_existing_response_branch(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        helper_start = source.index("function isSupportedXiaohongshuV4Route(url)")
        helper_end = source.index("function compactInPlace", helper_start)
        helper = source[helper_start:helper_end]
        for route in (
            "/search/banner_list", "/search/hot_list", "/search/hint",
            "/search/trending?", "/search/notes?", "/system_service/config?",
            "/system_service/splash_config", "/note/imagefeed?", "/note/feed?",
            "/note/live_photo/save", "/note/widgets", "/v3/note/videofeed?",
            "/v4/note/videofeed", "/v10/note/video/save",
            "/user/followings/followfeed", "/v4/followfeed",
            "/recommend/user/follow_recommend", "/v6/homefeed",
            "/api/sns/v5/note/comment/list?",
            "/api/sns/v3/note/comment/sub_comments?",
            "/api/sns/v1/interaction/comment/video/download?",
        ):
            self.assertIn(f'url.includes("{route}")', helper)
        self.assertIn("!isSupportedXiaohongshuV4Route(url)", source)
        self.assertLess(source.index("!isSupportedXiaohongshuV4Route(url)"), source.index("JSON.parse(rsp_body)"))

    def test_v4_feed_filters_and_processes_retained_notes_in_one_pass(self):
        first = self.video_item("note-1", "https://video.example/note-1.mp4")
        second = self.video_item("note-2", "https://video.example/note-2.mp4", True)
        body = {
            "data": [
                first,
                {"id": "ad-1", "model_type": "note", "ad": {"ad_id": "1"}},
                {"id": "live-1", "model_type": "live_v2"},
                None,
                second,
            ]
        }

        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed",
            body,
        )

        self.assertTrue(result["done"])
        self.assertEqual(
            [item["id"] for item in result["body"]["data"]],
            ["note-1", "note-2"],
        )
        kept_first = result["body"]["data"][0]
        self.assertEqual(kept_first["media_save_config"]["disable_save"], False)
        self.assertEqual(kept_first["media_save_config"]["disable_watermark"], True)
        self.assertEqual(kept_first["media_save_config"]["disable_weibo_cover"], True)
        self.assertEqual(kept_first["function_switch"][0]["enable"], True)
        self.assertNotIn("reason", kept_first["function_switch"][0])
        self.assertEqual(
            [entry["type"] for entry in kept_first["share_info"]["function_entries"]],
            ["share", "video_download"],
        )
        self.assertEqual(
            [entry["type"] for entry in result["body"]["data"][1]["share_info"]["function_entries"]],
            ["video_download"],
        )
        self.assertEqual(
            json.loads(result["store"]["redBookVideoFeed"]),
            [
                {"id": "note-1", "url": "https://video.example/note-1.mp4"},
                {"id": "note-2", "url": "https://video.example/note-2.mp4"},
            ],
        )

    def test_v4_feed_reads_length_once_and_skips_noop_length_write(self):
        retained = [
            self.video_item("note-1", "https://video.example/note-1.mp4"),
            self.video_item("note-2", "https://video.example/note-2.mp4"),
        ]
        unchanged = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed",
            {"data": retained},
            track_feed_length=True,
        )
        self.assertEqual(unchanged["feedLengthStats"], {"reads": 1, "writes": 0})

        compacted = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed",
            {"data": [
                self.video_item("note-1", "https://video.example/note-1.mp4"),
                {"id": "ad-1", "model_type": "note", "ad": {"ad_id": "1"}},
                self.video_item("note-2", "https://video.example/note-2.mp4"),
            ]},
            track_feed_length=True,
        )
        self.assertEqual(compacted["feedLengthStats"], {"reads": 1, "writes": 1})
        self.assertEqual([item["id"] for item in compacted["body"]["data"]], ["note-1", "note-2"])
        self.assertEqual(compacted["responseStringifyStats"]["count"], 1)

    def test_v4_feed_skips_root_serialization_when_response_is_already_clean(self):
        clean = self.video_item(
            "note-clean",
            "https://video.example/note-clean.mp4",
            include_download=True,
        )
        clean["media_save_config"] = {
            "disable_save": False,
            "disable_watermark": True,
            "disable_weibo_cover": True,
        }
        clean["function_switch"] = [
            {"type": "video_download", "enable": True}
        ]
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed",
            {"data": [clean]},
        )

        self.assertTrue(result["done"])
        self.assertEqual(result["doneKeys"], [])
        self.assertIsNone(result["body"])
        self.assertEqual(result["responseStringifyStats"]["count"], 0)
        self.assertEqual(
            json.loads(result["store"]["redBookVideoFeed"]),
            [{"id": "note-clean", "url": "https://video.example/note-clean.mp4"}],
        )

    def test_empty_filtered_feed_clears_stale_video_cache(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed",
            {
                "data": [
                    {"id": "ad-1", "model_type": "note", "ad": {"ad_id": "1"}},
                    {"id": "live-1", "model_type": "live_v2"},
                ]
            },
        )
        self.assertTrue(result["done"])
        self.assertEqual(result["body"]["data"], [])
        self.assertEqual(result["store"]["redBookVideoFeed"], "[]")

    def test_imagefeed_uses_callback_free_indexed_scans_and_preserves_download_options(self):
        body = {
            "data": [{
                "note_list": [
                    {
                        "media_save_config": {
                            "disable_save": True,
                            "disable_watermark": False,
                            "disable_weibo_cover": False,
                        },
                        "function_switch": [
                            {"type": "image_download", "enable": False},
                            {"type": "video_download", "enable": False},
                        ],
                        "note_text_press_options": [
                            {"key": "share", "extra": ""},
                            {"key": "copy", "extra": "existing"},
                        ],
                        "images_list": [],
                    },
                    {
                        "function_switch": [
                            {"type": "other", "enable": False},
                            {"type": "image_download", "enable": False},
                        ],
                        "note_text_press_options": [{"key": "share", "extra": ""}],
                        "images_list": [],
                    },
                    {
                        "function_switch": [],
                        "note_text_press_options": [],
                        "images_list": [],
                    },
                ]
            }]
        }
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed?cursor=indexed-scan",
            body,
            guard_imagefeed_callbacks=True,
        )

        self.assertTrue(result["done"])
        notes = result["body"]["data"][0]["note_list"]
        self.assertEqual(
            [item["enable"] for item in notes[0]["function_switch"]],
            [True, False],
        )
        self.assertEqual(
            [item["enable"] for item in notes[1]["function_switch"]],
            [False, True],
        )
        self.assertEqual(
            [item["key"] for item in notes[0]["note_text_press_options"]],
            ["share", "copy"],
        )
        self.assertEqual(
            [item["key"] for item in notes[1]["note_text_press_options"]],
            ["share", "copy"],
        )
        self.assertEqual(
            [item["key"] for item in notes[2]["note_text_press_options"]],
            ["copy"],
        )
        self.assertEqual(notes[0]["media_save_config"], {
            "disable_save": False,
            "disable_watermark": True,
            "disable_weibo_cover": True,
        })

    def test_imagefeed_callback_free_scan_invariants_are_explicit(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        self.assertEqual(
            source.count("// loon-change: Xiaohongshu v4 imagefeed callback-free indexed scan v1;"),
            1,
        )
        self.assertIn("const functionSwitchLength = functionSwitch.length;", source)
        self.assertIn("for (let switchIndex = 0; switchIndex < functionSwitchLength; switchIndex++)", source)
        self.assertIn("const optionsLength = options.length;", source)
        self.assertIn("for (let optionIndex = 0; optionIndex < optionsLength; optionIndex++)", source)
        self.assertNotIn("item.function_switch.forEach(", source)
        self.assertNotIn("options.some(", source)

    def test_imagefeed_extracts_live_photos_during_the_image_enhancement_walk(self):
        images = [
            {
                "live_photo_file_id": "file-1",
                "live_photo": {
                    "media": {
                        "video_id": "video-1",
                        "stream": {"h265": [{"master_url": "https://video.example/live-1.mp4"}]},
                    }
                },
                "url": "https://img.example/a?imageView2/2/w/640/format",
                "nested": [{"thumb": "https://img.example/b?imageView2/2/h/480/format"}],
            },
            {
                "live_photo_file_id": "file-missing-url",
                "live_photo": {
                    "media": {
                        "video_id": "video-2",
                        "stream": {"h265": [{}]},
                    }
                },
                "url": "https://img.example/c?imageView2/2/w/320/format",
            },
            {
                "live_photo_file_id": "file-missing-id",
                "live_photo": {
                    "media": {
                        "stream": {"h265": [{"master_url": "https://video.example/no-id.mp4"}]},
                    }
                },
            },
        ]
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed?cursor=test",
            {"data": [{"note_list": [{"images_list": images}]}]},
            initial_store={"fmz200.xiaohongshu.imageQuality": "2160"},
            track_image_access=True,
        )

        enhanced = result["body"]["data"][0]["note_list"][0]["images_list"]
        self.assertEqual(enhanced[0]["url"], "https://img.example/a?imageView2/2/w/2160/format")
        self.assertEqual(
            enhanced[0]["nested"][0]["thumb"],
            "https://img.example/b?imageView2/2/h/2160/format",
        )
        self.assertEqual(enhanced[1]["url"], "https://img.example/c?imageView2/2/w/2160/format")
        self.assertEqual(
            json.loads(result["store"]["fmz200.xiaohongshu.feed.rsp"]),
            [{
                "live_photo_file_id": "file-1",
                "video_id": "video-1",
                "url": "https://video.example/live-1.mp4",
            }],
        )
        self.assertEqual(
            result["imageAccessStats"],
            {
                "livePhoto": 2,
                "livePhotoFileId": 2,
                "media": 2,
                "stream": 2,
                "h265": 2,
                "firstStream": 2,
                "videoId": 2,
                "masterUrl": 2,
            },
        )

    def test_imagefeed_array_frames_snapshot_length_once(self):
        images = [
            {
                "url": "https://img.example/a?imageView2/2/w/640/format",
                "nested": [
                    {"thumb": "https://img.example/b?imageView2/2/h/480/format"},
                    ["https://img.example/c?imageView2/2/w/320/format"],
                ],
            },
            {"url": "https://img.example/d?imageView2/2/w/800/format"},
        ]
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed?cursor=array-length",
            {"data": [{"note_list": [{"images_list": images}]}]},
            initial_store={"fmz200.xiaohongshu.imageQuality": "2160"},
            track_image_array_lengths=True,
        )
        enhanced = result["body"]["data"][0]["note_list"][0]["images_list"]
        self.assertEqual(
            enhanced[0]["url"],
            "https://img.example/a?imageView2/2/w/2160/format",
        )
        self.assertEqual(
            enhanced[0]["nested"][0]["thumb"],
            "https://img.example/b?imageView2/2/h/2160/format",
        )
        self.assertEqual(
            enhanced[0]["nested"][1][0],
            "https://img.example/c?imageView2/2/w/2160/format",
        )
        self.assertEqual(
            enhanced[1]["url"],
            "https://img.example/d?imageView2/2/w/2160/format",
        )
        # Root images, nested image group and its nested child array.
        self.assertEqual(result["imageArrayLengthStats"], {"arrays": 3, "reads": 3})

    def test_imagefeed_live_photo_and_image_quality_work_share_one_helper(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        start = source.index("function imageEnhance(images, livePhotoCache) {")
        end = source.index("function replaceUrlContent", start)
        helper = source[start:end]
        self.assertIn(
            "// loon-change: Xiaohongshu v4 imagefeed and live-photo single traversal v1",
            source,
        )
        self.assertIn("frame.rootArray && livePhotoTarget", helper)
        self.assertIn("const livePhoto = child.live_photo;", helper)
        self.assertIn("const media = livePhoto?.media;", helper)
        self.assertIn("const firstStream = streamList?.[0];", helper)
        self.assertIn("imageEnhance(images_list, livePhotoCache)", source)
        self.assertNotIn("for (const image of images_list)", source)
        self.assertNotIn("imageEnhance(images_list);", source)

    def test_v4_feed_uses_in_place_compaction_not_filter_allocation(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        start = source.index('// 信息流 视频\nif (url.includes("/v4/note/videofeed"))')
        end = source.index("// 视频保存请求", start)
        block = source[start:end]
        self.assertNotIn("obj.data = obj.data.filter", block)
        # Stable in-place compaction writes only when a retained item moves.
        self.assertIn("if (write !== read)", block)
        self.assertIn("items[write] = item", block)
        self.assertIn("write++", block)
        self.assertIn("items.length = write", block)
        self.assertIn("processVideoFeedItem(item, videoData)", block)


    def test_search_follow_and_home_feeds_compact_in_place_without_filter(self):
        cases = [
            (
                "https://edith.xiaohongshu.com/api/sns/v1/search/notes?keyword=test",
                {"data": {"items": [
                    {"id": "note-1", "model_type": "note"},
                    {"id": "ad-1", "model_type": "ads"},
                    {"id": "note-2", "model_type": "note"},
                ]}},
                ["note-1", "note-2"],
            ),
            (
                "https://edith.xiaohongshu.com/api/sns/v1/user/followings/followfeed",
                {"data": {"items": [
                    {"id": "friend-1", "recommend_reason": "friend_post"},
                    {"id": "recommend-1", "recommend_reason": "recommend_user"},
                    {"id": "friend-2", "recommend_reason": "friend_post"},
                ]}},
                ["friend-1", "friend-2"],
            ),
            (
                "https://edith.xiaohongshu.com/api/sns/v4/followfeed",
                {"data": {"items": [
                    {"id": "friend-1", "recommend_reason": "friend_post"},
                    {"id": "recommend-1", "recommend_reason": "recommend_user"},
                    {"id": "friend-2", "recommend_reason": "friend_post"},
                ]}},
                ["friend-1", "friend-2"],
            ),
        ]
        for url, body, expected in cases:
            with self.subTest(url=url):
                result = self.run_script(url, body, disable_filter=True)
                self.assertTrue(result["done"])
                self.assertEqual(
                    [item["id"] for item in result["body"]["data"]["items"]],
                    expected,
                )

        home = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v6/homefeed",
            {"data": [
                {"id": "keep-1", "related_ques": {"id": 1}},
                {"id": "live", "model_type": "live_v2"},
                {"id": "ad", "ads_info": {}},
                {"id": "goods", "note_attributes": ["goods"]},
                None,
                {"id": "keep-2"},
            ]},
            disable_filter=True,
        )
        self.assertEqual(
            [item.get("id") if item else None for item in home["body"]["data"]],
            ["keep-1", None, "keep-2"],
        )
        self.assertNotIn("related_ques", home["body"]["data"][0])

    def test_imagefeed_hash_tags_compact_in_place_without_filter(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed?cursor=test",
            {"data": [{"note_list": [{
                "images_list": [],
                "hash_tag": [
                    {"type": "normal", "id": 1},
                    {"type": "interact_vote", "id": 2},
                    {"type": "normal", "id": 3},
                ],
            }]}]},
            disable_filter=True,
        )
        tags = result["body"]["data"][0]["note_list"][0]["hash_tag"]
        self.assertEqual([item["id"] for item in tags], [1, 3])

    def test_comment_cache_dedup_appends_and_compacts_in_place(self):
        cached = {
            "noteId": "note-1",
            "livePhotos": [{"videId": "old", "videoUrl": "old-url"}],
        }
        video_info = json.dumps({"stream": {"h265": [
            {"master_url": "old-new-url", "width": 1080, "height": 1920, "avg_bitrate": 1},
        ]}})
        new_info = json.dumps({"stream": {"h265": [
            {"master_url": "new-url", "width": 1080, "height": 1920, "avg_bitrate": 2},
        ]}})
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?note_id=note-1",
            {"data": {"comments": [{
                "id": "comment-1",
                "note_id": "note-1",
                "pictures": [
                    {"video_id": "old", "video_info": video_info},
                    {"video_id": "new", "video_info": new_info},
                ],
            }]}},
            disable_filter=True,
            initial_store={"fmz200.xiaohongshu.comments.rsp": json.dumps(cached)},
        )
        stored = json.loads(result["store"]["fmz200.xiaohongshu.comments.rsp"])
        self.assertEqual([item["videId"] for item in stored["livePhotos"]], ["old", "new"])
        self.assertEqual(stored["livePhotos"][0]["videoUrl"], "old-url")
        self.assertEqual(stored["livePhotos"][1]["videoUrl"], "new-url")


    def test_comment_red_id_walk_avoids_per_object_keys_arrays(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        start = source.index("function replaceRedIdWithFmz200(obj, commentContext) {")
        end = source.index("function selectBestStream", start)
        block = source[start:end]
        self.assertNotIn("Object.keys(current)", block)
        self.assertIn("Object.prototype.hasOwnProperty.call(current, key)", block)
        self.assertIn("const childStart = stack.length", block)

        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?note_id=note-1",
            {"data": {
                "red_id": "root-id",
                "comments": [{
                    "id": "comment-1",
                    "note_id": "note-1",
                    "red_id": "comment-id",
                    "nested": {
                        "red_id": "nested-id",
                        "items": [{"red_id": "array-item-id"}],
                    },
                }],
            }},
        )
        data = result["body"]["data"]
        self.assertEqual(data["fmz200"], "root-id")
        self.assertNotIn("red_id", data)
        comment = data["comments"][0]
        self.assertEqual(comment["fmz200"], "comment-id")
        self.assertEqual(comment["nested"]["fmz200"], "nested-id")
        self.assertEqual(comment["nested"]["items"][0]["fmz200"], "array-item-id")


    def test_comment_metadata_and_red_id_are_collected_in_one_tree_walk(self):
        video_info = json.dumps({"stream": {"h265": [{
            "master_url": "https://video.example/comment.mp4",
            "width": 1440, "height": 2560, "avg_bitrate": 5200000,
            "video_bitrate": 5200000, "hdr_type": 1,
        }], "h264": []}})
        picture_info = video_info
        body = {
            "data": {
                "red_id": "root-red-id",
                "comments": [
                    {
                        "id": "comment-1", "note_id": "note-1",
                        "comment_type": 3, "media_source_type": 1, "red_id": "comment-red-id",
                        "pictures": [{"video_id": "picture-1", "video_info": picture_info, "red_id": "picture-red-id"}],
                        "sub_comments": [{
                            "id": "sub-1", "comment_type": 3, "media_source_type": 1,
                            "red_id": "sub-red-id",
                            "pictures": [{"video_id": "picture-2", "video_info": picture_info}],
                        }],
                        "videos": [{"video_id": "video-1", "video_info": video_info, "red_id": "video-red-id"}],
                    },
                    {
                        "id": "comment-2", "note_id": "note-2", "comment_type": 0, "media_source_type": 0,
                        "pictures": [], "sub_comments": [], "videos": [],
                    },
                ],
            }
        }

        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?note_id=note-1",
            body,
            track_comment_arrays=True,
            track_video_info_parse=True,
            video_info_values=[picture_info, video_info],
        )
        self.assertTrue(result["done"])
        data = result["body"]["data"]
        self.assertEqual(data["fmz200"], "root-red-id")
        self.assertNotIn("red_id", data)
        first = data["comments"][0]
        self.assertEqual(first["fmz200"], "comment-red-id")
        self.assertNotIn("red_id", first)
        self.assertEqual((first["comment_type"], first["media_source_type"]), (2, 0))
        self.assertEqual(first["pictures"][0]["fmz200"], "picture-red-id")
        self.assertEqual((first["sub_comments"][0]["comment_type"], first["sub_comments"][0]["media_source_type"]), (2, 0))
        self.assertEqual(first["sub_comments"][0]["fmz200"], "sub-red-id")
        self.assertEqual(data["comments"][1]["note_id"], "note-2")
        self.assertEqual(first["videos"][0]["fmz200"], "video-red-id")

        photo_cache = json.loads(result["store"]["fmz200.xiaohongshu.comments.rsp"])
        self.assertEqual(
            [item["videId"] for item in photo_cache["livePhotos"]],
            ["picture-1", "picture-2"],
        )
        self.assertEqual(
            [item["videoUrl"] for item in photo_cache["livePhotos"]],
            ["https://video.example/comment.mp4", "https://video.example/comment.mp4"],
        )
        video_cache = json.loads(result["store"]["fmz200.xiaohongshu.comments.videos.rsp"])
        self.assertEqual(video_cache["noteId"], "note-1")
        self.assertEqual(video_cache["videos"], [{
            "videId": "video-1",
            "videoUrl": "https://video.example/comment.mp4",
            "commentId": "comment-1",
            "noteId": "note-1",
            "width": 1440,
            "height": 2560,
            "bitrate": 5200000,
            "hdr": True,
        }])
        self.assertEqual(result["videoInfoParseCounts"], {video_info: 1})
        self.assertEqual(
            result["commentArrayStats"],
            {
                "comments": {"lengthReads": 1, "indexReads": 2},
                "topPictures": {"lengthReads": 2, "indexReads": 1},
                "subComments": {"lengthReads": 2, "indexReads": 1},
                "topVideos": {"lengthReads": 2, "indexReads": 1},
                "subPictures": {"lengthReads": 1, "indexReads": 1},
            },
        )

    def test_comment_red_id_walker_uses_the_fused_context_when_available(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        self.assertIn("// loon-change: Xiaohongshu v4 comment and red-id single traversal v1", source)
        self.assertIn("replaceRedIdWithFmz200(obj.data, commentContext)", source)
        self.assertIn("function replaceRedIdWithFmz200(obj, commentContext)", source)
        helper_start = source.index("function replaceRedIdWithFmz200(obj, commentContext)")
        helper_end = source.index("function selectBestStream", helper_start)
        helper = source[helper_start:helper_end]
        self.assertIn('pushFrame(pictures, "pictures", picturesLength)', helper)
        self.assertIn('pushFrame(subComments, "subComments", subCommentsLength)', helper)
        self.assertIn('pushFrame(videos, "videos", videosLength, current.id)', helper)
        self.assertIn("Object.prototype.hasOwnProperty.call(current, key)", helper)
        self.assertIn("const videoInfoCache = new Map();", helper)
        self.assertIn("function getCommentVideoStream(raw, optionalRoot = false)", helper)
        self.assertIn("videoInfoCache.set(raw, result)", helper)
        self.assertNotIn("JSON.parse(child.video_info)", helper)
        self.assertNotIn("JSON.parse(videoInfo)", helper)



    def test_comment_cache_merges_only_new_video_ids_without_append_then_compact(self):
        video_info = json.dumps({"stream": {"h265": [{
            "master_url": "https://video.example/new.mp4",
            "width": 1080, "height": 1920, "video_bitrate": 1000,
        }], "h264": []}})
        photo_cache = {
            "noteId": "note-1",
            "livePhotos": [
                {"videId": "duplicate-photo", "videoUrl": "old-photo-url"},
                {"videId": "duplicate-photo", "videoUrl": "stale-duplicate-photo-url"},
            ],
        }
        video_cache = {
            "noteId": "note-1",
            "videos": [
                {"videId": "duplicate-video", "videoUrl": "old-video-url"},
                {"videId": "duplicate-video", "videoUrl": "stale-duplicate-video-url"},
            ],
        }
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?note_id=note-1",
            {"data": {"comments": [{
                "id": "comment-1", "note_id": "note-1",
                "pictures": [
                    {"video_id": "duplicate-photo", "video_info": video_info},
                    {"video_id": "new-photo", "video_info": video_info},
                ],
                "videos": [
                    {"video_id": "duplicate-video", "video_info": video_info},
                    {"video_id": "new-video", "video_info": video_info},
                ],
            }]}},
            initial_store={
                "fmz200.xiaohongshu.comments.rsp": json.dumps(photo_cache),
                "fmz200.xiaohongshu.comments.videos.rsp": json.dumps(video_cache),
            },
        )
        stored_photos = json.loads(result["store"]["fmz200.xiaohongshu.comments.rsp"])["livePhotos"]
        stored_videos = json.loads(result["store"]["fmz200.xiaohongshu.comments.videos.rsp"])["videos"]
        self.assertEqual([item["videId"] for item in stored_photos], ["duplicate-photo", "new-photo"])
        self.assertEqual([item["videoUrl"] for item in stored_photos], ["old-photo-url", "https://video.example/new.mp4"])
        self.assertEqual([item["videId"] for item in stored_videos], ["duplicate-video", "new-video"])
        self.assertEqual([item["videoUrl"] for item in stored_videos], ["old-video-url", "https://video.example/new.mp4"])

    def test_comment_cache_merge_uses_single_pass_append_without_compaction_helper(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        self.assertIn("function appendUniqueByVideoId(existing, incoming)", source)
        self.assertIn("const seen = new Set();", source)
        self.assertIn("let write = 0;", source)
        self.assertIn("if (write !== read) existing[write] = item;", source)
        self.assertIn("if (write !== length) existing.length = write;", source)
        self.assertIn("appendUniqueByVideoId(commitsRsp.livePhotos, livePhotos)", source)
        self.assertIn("appendUniqueByVideoId(videosCache.videos, commentVideos)", source)
        self.assertNotIn("function deduplicateLivePhotos(", source)
        self.assertNotIn("commitsRsp.livePhotos = deduplicateLivePhotos", source)
        self.assertNotIn("videosCache.videos = deduplicateLivePhotos", source)


class XiaohongshuV4VideoSaveLazyCacheTests(unittest.TestCase):
    def test_empty_note_id_skips_persistent_video_cache_read_and_parse(self):
        result = XiaohongshuV4SinglePassTests().run_script(
            "https://edith.xiaohongshu.com/api/sns/v10/note/video/save",
            {"data": {"note_id": "", "disable": True, "msg": "restricted"}},
            initial_store={"redBookVideoFeed": "not-json"},
        )
        self.assertEqual(result["storeReadCounts"]["redBookVideoFeed"], 0)
        self.assertEqual(result["body"]["data"]["note_id"], "")
        self.assertEqual(result["body"]["data"]["status"], 2)
        self.assertNotIn("disable", result["body"]["data"])
        self.assertNotIn("msg", result["body"]["data"])
        self.assertNotIn("download_url", result["body"]["data"])

    def test_nonempty_note_id_still_reads_cache_and_adds_matching_download_url(self):
        cache = [{"id": "note-1", "url": "https://video.example/note-1.mp4"}]
        result = XiaohongshuV4SinglePassTests().run_script(
            "https://edith.xiaohongshu.com/api/sns/v10/note/video/save",
            {"data": {"note_id": "note-1", "disable": True, "msg": "restricted"}},
            initial_store={"redBookVideoFeed": json.dumps(cache)},
        )
        self.assertEqual(result["storeReadCounts"]["redBookVideoFeed"], 1)
        self.assertEqual(result["body"]["data"]["download_url"], "https://video.example/note-1.mp4")
        self.assertEqual(result["body"]["data"]["status"], 2)
        self.assertNotIn("disable", result["body"]["data"])
        self.assertNotIn("msg", result["body"]["data"])

    def test_reverse_video_save_lookup_preserves_last_duplicate_and_exits_on_first_reverse_match(self):
        cache = [
            {"id": "note-1", "url": "https://video.example/old.mp4"},
            {"id": "note-2", "url": "https://video.example/other.mp4"},
            {"id": "note-1", "url": "https://video.example/latest.mp4"},
            {"id": "note-3", "url": "https://video.example/after-latest.mp4"},
        ]
        result = XiaohongshuV4SinglePassTests().run_script(
            "https://edith.xiaohongshu.com/api/sns/v10/note/video/save",
            {"data": {"note_id": "note-1"}},
            initial_store={"redBookVideoFeed": json.dumps(cache)},
            track_video_save_lookup=True,
        )
        self.assertEqual(result["body"]["data"]["download_url"], "https://video.example/latest.mp4")
        self.assertEqual(result["videoFeedLookupStats"], {"lengthReads": 1, "indexReads": 2})

    def test_reverse_video_save_lookup_scans_each_entry_once_on_cache_miss(self):
        cache = [
            {"id": f"note-{index}", "url": f"https://video.example/{index}.mp4"}
            for index in range(256)
        ]
        result = XiaohongshuV4SinglePassTests().run_script(
            "https://edith.xiaohongshu.com/api/sns/v10/note/video/save",
            {"data": {"note_id": "missing-note"}},
            initial_store={"redBookVideoFeed": json.dumps(cache)},
            track_video_save_lookup=True,
        )
        self.assertNotIn("download_url", result["body"]["data"])
        self.assertEqual(result["videoFeedLookupStats"], {"lengthReads": 1, "indexReads": len(cache)})

    def test_video_save_lookup_uses_cached_length_and_reverse_indexed_early_exit(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        start = source.index('if (url.includes("/v10/note/video/save")) {')
        end = source.index("// 关注列表", start)
        block = source[start:end]
        marker = "// loon-change: Xiaohongshu v4 video-save reverse lookup v1"
        self.assertEqual(block.count(marker), 1)
        self.assertIn("const videoFeedLength = Array.isArray(videoFeed) ? videoFeed.length : 0;", block)
        self.assertIn("for (let read = videoFeedLength - 1; read >= 0; read--)", block)
        self.assertIn("if (item.id === noteId)", block)
        self.assertIn("saveData.download_url = item.url;\n        break;", block)
        self.assertNotIn("for (let item of videoFeed)", block)

    def test_video_save_lazy_cache_guard_is_present_and_outside_restriction_cleanup(self):
        source = (ROOT / "scripts/xiaohongshu/xiaohongshu-v4.js").read_text(encoding="utf-8")
        start = source.index('if (url.includes("/v10/note/video/save")) {')
        end = source.index("// 关注列表", start)
        block = source[start:end]
        marker = "// loon-change: Xiaohongshu v4 video-save lazy cache read v1"
        guard = 'if (noteId !== "") {'
        parse = 'const videoFeed = JSON.parse($.getdata("redBookVideoFeed"));'
        self.assertEqual(block.count(marker), 1)
        self.assertLess(block.index(guard), block.index(marker))
        self.assertLess(block.index(marker), block.index(parse))
        self.assertLess(block.index(parse), block.index("// 解除下载限制"))
        self.assertEqual(block.count("// 解除下载限制"), 1)


if __name__ == "__main__":
    unittest.main()
