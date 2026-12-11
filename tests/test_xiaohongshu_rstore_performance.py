import json
import shutil
import subprocess
import sys
import unittest

sys.setrecursionlimit(10000)
from pathlib import Path

from optimize_xiaohongshu_rstore import LOCAL, REMOTE, MARKER, optimize_source, rewrite_plugin, XIAOHONGSHU_V4_FUNCTION_ENTRY_MARKER, optimize_v4_function_entry_scan, VIDEO_FEED_HOTPATH_MARKER, optimize_videofeed_hotpath_references, VIDEO_SAVE_LOOKUP_MARKER, optimize_video_save_lookup, VIDEO_SAVE_LAZY_CACHE_LOAD_MARKER, optimize_video_save_lazy_cache_load, COMPACTION_MARKER, optimize_callback_free_compaction, IMAGE_ARRAY_CLASSIFICATION_MARKER, optimize_imagefeed_single_traversal, PRE_PARSE_ROUTE_GUARD_MARKER, apply_preparse_route_guard, CACHED_ROUTE_DISPATCH_MARKER, optimize_cached_route_dispatch, LIVE_PHOTO_SAVE_SINGLE_PASS_MARKER, optimize_live_photo_save_single_pass, IMAGEFEED_NOTE_LIST_CACHE_MARKER, optimize_imagefeed_note_list_cache, ENV_LAZY_INIT_MARKER, optimize_lazy_env_initialization, ALL_ROUTE_LAZY_SERIALIZATION_MARKER, DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER, optimize_duplicate_live_photo_cache_persistence, optimize_all_route_lazy_serialization

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "scripts/xiaohongshu/xiaohongshu-rstore.js"
NODE = shutil.which("node")


class RStoreXiaohongshuOptimizerTests(unittest.TestCase):
    def test_generated_script_is_marked_and_idempotent(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        optimized = optimize_source(source)
        self.assertIn("if (!$response.body) { $done({}); } else {", optimized)
        self.assertEqual(optimize_source(optimized), optimized)
        self.assertIn("// loon-change: Xiaohongshu imagefeed single traversal live-photo extraction v1", source)
        self.assertIn("imageEnhance(imagesList, livePhotoCache, responseMutation)", source)
        self.assertNotIn("for (const image of images_list)", source)
        self.assertIn("if (!$response.body) { $done({}); } else {", optimized)
        self.assertNotIn("imageEnhance(JSON.stringify(images_list))", source)
        self.assertIn("appendUniqueLivePhotos(commitsRsp.livePhotos, livePhotos)", source)
        self.assertIn("const byFileId = new Map()", source)
        self.assertIn("function cleanCommentsAndCollectLivePhotos(data, responseMutation)", source)
        self.assertIn("Xiaohongshu flat comment stack frames v2;", source)
        self.assertIn("const commentFrameTag = {};", source)
        self.assertIn("stack.push(comment, commentFrameTag, true)", source)
        self.assertIn("stack.push(subComment, commentFrameTag, false)", source)
        self.assertNotIn("stack.push([commentFrameTag", source)
        self.assertNotIn("Array.isArray(entry) && entry[0] === commentFrameTag", source)
        self.assertNotIn("new WeakSet()", source)
        self.assertIn("const videoInfoCache = new Map()", source)
        self.assertIn("// loon-change: Xiaohongshu comment video-info cache single lookup v1", source)
        self.assertIn("let picObj = videoInfoCache.get(rawVideoInfo);", source)
        self.assertNotIn("videoInfoCache.has(rawVideoInfo)", source)
        self.assertIn("let commentPictures = null;", source)
        self.assertIn("commentPictures = current.pictures;", source)
        self.assertIn('if (isCommentFrame && key === "pictures") continue;', source)
        self.assertNotIn('const child = isCommentFrame && key === "pictures" ? commentPictures : current[key];', source)
        self.assertEqual(source.count(XIAOHONGSHU_V4_FUNCTION_ENTRY_MARKER), 1)
        self.assertIn("const functionEntryCount = functionEntries?.length || 0;", source)
        self.assertNotIn("functionEntries.some(", source)
        self.assertIn("// loon-change: Xiaohongshu parsed JSON tree traversal without visited WeakSet v1;", source)
        self.assertNotIn("const visited = new WeakSet()", source)
        self.assertNotIn("visited.has(current)", source)
        self.assertNotIn(".filter(v => !!v.master_url && !!v.height).sort(", source)
        self.assertNotIn("let newItems = []", source)
        self.assertIn(COMPACTION_MARKER, source)
        self.assertNotIn("compactInPlace(", source)
        self.assertIn('compactXhsInPlace(hashTag, "removeVoteTags", undefined, responseMutation);', source)
        self.assertIn('compactXhsInPlace(obj.data, "removeHomefeedAds", undefined, responseMutation);', source)

    def test_env_initialization_is_lazy_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(ENV_LAZY_INIT_MARKER, source)
        self.assertEqual(optimize_lazy_env_initialization(source), source)
        self.assertEqual(optimize_source(source), source)
        self.assertEqual(source.count("new Env('小红书')"), 1)
        self.assertIn("function getEnv() {", source)
        self.assertIn("if (!$) $ = new Env('小红书');", source)
        self.assertNotIn("const $ = new Env('小红书');", source)
        self.assertNotIn("$.getdata(", source)
        self.assertNotIn("$.setdata(", source)

        damaged = source.replace("if (!$) $ = new Env('小红书');", "if (!$) $ = null;", 1)
        with self.assertRaisesRegex(ValueError, "lazy Env marker/initializer structure drift"):
            optimize_lazy_env_initialization(damaged)

    def test_video_save_lazy_cache_load_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(VIDEO_SAVE_LAZY_CACHE_LOAD_MARKER), 1)
        self.assertEqual(optimize_video_save_lazy_cache_load(source), source)
        self.assertEqual(optimize_source(source), source)
        guard = 'if (noteId !== "") {'
        parse = 'const videoFeed = JSON.parse(getEnv().getdata("redBookVideoFeed"));'
        self.assertLess(source.index(guard), source.index(VIDEO_SAVE_LAZY_CACHE_LOAD_MARKER))
        self.assertLess(source.index(VIDEO_SAVE_LAZY_CACHE_LOAD_MARKER), source.index(parse))
        damaged = source.replace(guard, 'if (noteId === "") {', 1)
        with self.assertRaisesRegex(ValueError, "lazy cache load structure drift"):
            optimize_video_save_lazy_cache_load(damaged)

    def test_exactly_ten_live_rstore_triggers_are_routed_to_local_script(self):
        plugin = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
        self.assertEqual(plugin.count(REMOTE), 0)
        self.assertEqual(plugin.count(LOCAL), 10)
        routed = rewrite_plugin(plugin)
        self.assertEqual(routed.count(LOCAL), 10)
        self.assertNotIn(REMOTE, routed)
        self.assertEqual(rewrite_plugin(routed), routed)

    def test_trigger_count_drift_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "expected 10"):
            rewrite_plugin("[Script]\nhttp-response ^https://example.invalid script-path=" + REMOTE + "\n")

    def test_imagefeed_single_traversal_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_xiaohongshu_rstore import IMAGE_FEED_MARKER, optimize_imagefeed_single_traversal
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(IMAGE_FEED_MARKER, source)
        self.assertIn(IMAGE_ARRAY_CLASSIFICATION_MARKER, source)
        self.assertEqual(optimize_imagefeed_single_traversal(source), source)
        damaged = source.replace("if (frame.isArray)", "if (Array.isArray(value))", 1)
        with self.assertRaisesRegex(ValueError, "single-traversal image helper drifted"):
            optimize_imagefeed_single_traversal(damaged)
        missing_helper = source.replace("function imageEnhance(images, livePhotoCache, responseMutation)", "function imageEnhance(images)")
        with self.assertRaisesRegex(ValueError, "single-traversal image helper drifted"):
            optimize_imagefeed_single_traversal(missing_helper)

    def test_imagefeed_optimizer_upgrades_previous_array_length_frame_helper(self):
        from optimize_xiaohongshu_rstore import IMAGE_FEED_MARKER, IMAGE_ARRAY_LENGTH_MARKER
        source = SCRIPT.read_text(encoding="utf-8")
        legacy = source.replace("  " + IMAGE_ARRAY_CLASSIFICATION_MARKER + "\n", "", 1)
        legacy = legacy.replace("// loon-change: Xiaohongshu all-route response lazy serialization v1\n", "", 1)
        legacy = legacy.replace("function imageEnhance(images, livePhotoCache, responseMutation) {", "function imageEnhance(images, livePhotoCache) {", 1)
        legacy = legacy.replace(
            "  const imagesIsArray = Array.isArray(images);\n"
            "  const stack = [{value: images, index: 0, keys: null, length: imagesIsArray ? images.length : 0, root: true, isArray: imagesIsArray}];",
            "  const stack = [{value: images, index: 0, keys: null, length: Array.isArray(images) ? images.length : 0, root: true}];",
            1,
        )
        legacy = legacy.replace("if (frame.isArray)", "if (Array.isArray(value))", 1)
        old_push = (
            "        const childIsArray = Array.isArray(child);\n"
            "        stack.push({value: child, index: 0, keys: null, length: childIsArray ? child.length : 0, root: false, isArray: childIsArray});"
        )
        new_push = "        stack.push({value: child, index: 0, keys: null, length: Array.isArray(child) ? child.length : 0, root: false});"
        self.assertEqual(legacy.count(old_push), 2)
        legacy = legacy.replace(old_push, new_push)
        upgraded = optimize_imagefeed_single_traversal(legacy)
        helper_start = upgraded.index("function imageEnhance(images, livePhotoCache) {")
        helper_end = upgraded.index("function replaceUrlContent(", helper_start)
        helper = upgraded[helper_start:helper_end]
        self.assertIn(IMAGE_FEED_MARKER, upgraded)
        self.assertIn(IMAGE_ARRAY_LENGTH_MARKER, upgraded)
        self.assertIn(IMAGE_ARRAY_CLASSIFICATION_MARKER, helper)
        self.assertIn("if (frame.isArray)", helper)
        self.assertNotIn("if (Array.isArray(value))", helper)
        self.assertEqual(upgraded.count(IMAGE_FEED_MARKER), 1)
        self.assertEqual(upgraded.count(IMAGE_ARRAY_LENGTH_MARKER), 1)
        self.assertEqual(optimize_imagefeed_single_traversal(upgraded), upgraded)

    def test_imagefeed_array_classification_is_cached_per_traversal_frame(self):
        source = SCRIPT.read_text(encoding="utf-8")
        start = source.index("function imageEnhance(images, livePhotoCache, responseMutation) {")
        end = source.index("function replaceUrlContent(", start)
        helper = source[start:end]
        self.assertIn(IMAGE_ARRAY_CLASSIFICATION_MARKER, helper)
        self.assertIn("const imagesIsArray = Array.isArray(images);", helper)
        self.assertIn("if (frame.isArray)", helper)
        self.assertIn("const childIsArray = Array.isArray(child);", helper)
        self.assertEqual(helper.count("Array.isArray("), 4)
        self.assertNotIn("if (Array.isArray(value))", helper)
        self.assertNotIn("Array.isArray(child) ? child.length : 0", helper)

    def test_videofeed_hotpath_optimizer_handles_unmodified_upstream_v3_v4_routes(self):
        v3 = """    if (obj?.data?.length > 0) {
      for (let item of obj.data) {
        if (item?.media_save_config) {
          // 水印开关
          item.media_save_config.disable_save = false;
          item.media_save_config.disable_watermark = true;
          item.media_save_config.disable_weibo_cover = true;
        }
        if (item?.share_info?.function_entries?.length > 0) {
          // 下载限制
          const additem = {type: "video_download"};
          let func = item.share_info.function_entries[0];
          if (func?.type !== "video_download") {
            // 向数组开头添加对象
            item.share_info.function_entries.unshift(additem);
          }
        }
      }
    }"""
        v4 = """    let videoData = [];
    if (obj.data?.length > 0) {
        for (let item of obj.data) {
          if (item?.share_info?.function_entries?.length > 0) {
            const hasDownload = item.share_info.function_entries.some(entry => entry.type === "video_download");
            if (!hasDownload) item.share_info.function_entries.push({type: "video_download"});
          }
          const h265List = item?.video_info_v2?.media?.stream?.h265 || [];
          if (!Array.isArray(h265List) || h265List.length === 0) continue;
          const sortedList = h265List.filter(v => !!v.master_url && !!v.height).sort((a, b) => b.height - a.height);
          let selectedStream = sortedList[0];
          if (item?.id && selectedStream?.master_url) {
            const data = {id: item.id, url: selectedStream.master_url};
            videoData.push(data);
          }
        }
        $.setdata(JSON.stringify(videoData), "redBookVideoFeed");
    }"""
        upstream = (
            'const url = $request.url;\n'
            '} else if (url.includes("/note/videofeed")) {\n'
            + v3 + "\n"
            + v4 + "\n"
            + '// 视频保存请求\n} else if (url.includes("/note/video/save")) {\n'
        )
        generated = optimize_videofeed_hotpath_references(upstream)
        self.assertIn(VIDEO_FEED_HOTPATH_MARKER, generated)
        self.assertIn("const videoFeedItemsV3 = obj?.data;", generated)
        self.assertIn("const videoFeedItemsV4 = obj?.data;", generated)
        self.assertIn('let selectedStreamUrl = "";', generated)
        self.assertIn("const rawHeight = stream.height;", generated)
        self.assertNotIn(".filter(v => !!v.master_url && !!v.height).sort(", generated)
        self.assertNotIn("functionEntries.some(", generated)
        self.assertEqual(optimize_videofeed_hotpath_references(generated), generated)

    def test_videofeed_hotpath_reference_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(VIDEO_FEED_HOTPATH_MARKER, source)
        self.assertEqual(optimize_videofeed_hotpath_references(source), source)
        for token in (
            "const videoFeedItemsV3 = obj?.data;",
            "const mediaSaveConfig = item?.media_save_config;",
            "const functionEntries = shareInfo?.function_entries;",
            "const functionEntryCount = functionEntries?.length || 0;",
            "const videoFeedItemsV4 = obj?.data;",
            "const videoInfoV2 = item?.video_info_v2;",
            "const h265ListLength = Array.isArray(h265List) ? h265List.length : 0;",
            "const streamUrl = stream.master_url;",
            "const rawHeight = stream.height;",
            "const noteId = item?.id;",
        ):
            self.assertIn(token, source)
        damaged = source.replace("const streamUrl = stream.master_url;", "const streamUrl = null;", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_videofeed_hotpath_references(damaged)

    def test_v4_function_entry_scan_is_indexed_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(optimize_v4_function_entry_scan(source), source)
        self.assertEqual(source.count(XIAOHONGSHU_V4_FUNCTION_ENTRY_MARKER), 1)
        self.assertNotIn("functionEntries.some(", source)
        damaged = source.replace("const functionEntryCount = functionEntries?.length || 0;", "const functionEntryCount = 0;", 1)
        with self.assertRaisesRegex(ValueError, "function-entry scan structure drift"):
            optimize_v4_function_entry_scan(damaged)

    def test_comment_traversal_caches_hot_array_lengths(self):
        source = SCRIPT.read_text(encoding="utf-8")
        marker = "// loon-change: Xiaohongshu comment traversal cached array lengths v1"
        self.assertEqual(source.count(marker), 1)
        self.assertIn("const commentPictureCount = commentPictures?.length || 0;", source)
        self.assertIn("const currentLength = current.length;", source)
        self.assertIn("const commentCount = child.length;", source)
        self.assertIn("const subCommentCount = child.length;", source)
        self.assertNotIn("for (const picture of commentPictures)", source)
        self.assertNotRegex(source, r"for \(let index = (?:current|child)\.length - 1")
        damaged = source.replace("const commentPictureCount = commentPictures?.length || 0;", "const commentPictureCount = 0;", 1)
        with self.assertRaisesRegex(ValueError, "marked R-Store Xiaohongshu source is incomplete"):
            optimize_source(damaged)

    def test_video_save_lookup_caches_note_id_and_uses_indexed_early_exit(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(VIDEO_SAVE_LOOKUP_MARKER), 1)
        self.assertIn("const saveData = obj.data;", source)
        self.assertIn("const noteId = saveData?.note_id;", source)
        self.assertIn("const videoFeedLength = videoFeed?.length || 0;", source)
        self.assertIn("for (let read = 0; read < videoFeedLength; read++)", source)
        self.assertIn("if (item.id === noteId)", source)
        self.assertIn("saveData.download_url = item.url;\n          responseMutation.modified = true;", source)
        self.assertNotIn("obj.data.note_id", source)
        self.assertNotIn("obj.data.download_url", source)
        self.assertNotIn("for (let item of videoFeed)", source)
        self.assertEqual(optimize_video_save_lookup(source), source)
        damaged = source.replace("const noteId = saveData?.note_id;", "const noteId = null;", 1)
        with self.assertRaisesRegex(ValueError, "video-save lookup structure drift"):
            optimize_video_save_lookup(damaged)
        self.assertEqual(optimize_source(source), source)


    def test_callback_free_compaction_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count(COMPACTION_MARKER), 1)
        self.assertEqual(optimize_callback_free_compaction(source), source)
        for token in (
            "function compactXhsInPlace(items, mode, seen, responseMutation)",
            'mode === "removeVoteTags"',
            'mode === "keepFriendPosts"',
            'mode === "removeRecommendUsers"',
            'mode === "keepNotes"',
            'mode === "removeHomefeedAds"',
            'mode === "dedupeLivePhotos"',
        ):
            self.assertIn(token, source)
        self.assertNotIn("compactInPlace(", source)
        damaged = source.replace(
            'compactXhsInPlace(hashTag, "removeVoteTags", undefined, responseMutation);',
            'compactXhsInPlace(hashTag, "unknownMode");', 1
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_callback_free_compaction(damaged)

    def test_array_filters_and_video_sort_are_removed_from_hot_paths(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('compactXhsInPlace(obj.data.items, "keepFriendPosts", undefined, responseMutation);', source)
        self.assertIn('compactXhsInPlace(obj.data.items, "removeRecommendUsers", undefined, responseMutation);', source)
        self.assertIn('compactXhsInPlace(obj.data.items, "keepNotes", undefined, responseMutation);', source)
        self.assertNotIn("compactInPlace(", source)
        self.assertIn("const h265ListLength = Array.isArray(h265List) ? h265List.length : 0;", source)
        self.assertIn("for (let streamIndex = 0; streamIndex < h265ListLength; streamIndex++)", source)
        self.assertIn("const streamUrl = stream.master_url;", source)
        self.assertIn("const rawHeight = stream.height;", source)
        self.assertIn("let selectedHeight = -Infinity;", source)
        self.assertIn("const streamHeight = Number(rawHeight);", source)
        self.assertIn("if (streamHeight > selectedHeight)", source)
        self.assertNotIn("Number(selectedStream.height)", source)
        self.assertNotIn("h265List.filter(", source)
        self.assertNotIn("obj.data = newItems", source)


@unittest.skipUnless(NODE, "Node.js is required for R-Store Xiaohongshu runtime tests")
class RStoreXiaohongshuRuntimeTests(unittest.TestCase):
    def run_script(self, url, body, store=None, raw_body=None, track_video_save_lookup_reads=False):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const store = new Map(Object.entries(payload.store || {}));
let doneResult;
let storeWriteCount = 0;
let imageArrayReads = 0;
let imageArrayLengthReads = 0;
let trackImageArrayReads = true;
let weakSetConstructCount = 0;
let mapGetCount = 0;
let mapHasCount = 0;
let videoDataReads = 0;
let videoNoteIdReads = 0;
let videoFeedLengthReads = 0;
let videoFeedIndexReads = 0;
let videoFeedStoreReads = 0;
let trackVideoSaveReads = false;
const NativeMap = Map;
class CountedMap extends NativeMap {
  get(key) {
    mapGetCount++;
    return super.get(key);
  }
  has(key) {
    mapHasCount++;
    return super.has(key);
  }
}
const NativeWeakSet = WeakSet;
class CountedWeakSet extends NativeWeakSet {
  constructor(...args) {
    super(...args);
    weakSetConstructCount++;
  }
}
const NativeDate = Date;
let envDateConstructCount = 0;
class CountedDate extends NativeDate {
  constructor(...args) {
    super(...args);
    envDateConstructCount++;
  }
}
const context = {
  Date: CountedDate,
  $loon: {},
  $persistentStore: {
    read(key) { if (key === "redBookVideoFeed") videoFeedStoreReads++; return store.has(key) ? store.get(key) : null; },
    write(value, key) { storeWriteCount++; store.set(key, value); return true; }
  },
  $request: {url: payload.url},
  $response: {body: payload.rawBody === undefined ? JSON.stringify(payload.body) : payload.rawBody},
  $done(value) { doneResult = value; },
  WeakSet: CountedWeakSet,
  Map: CountedMap,
  JSON: {
    parseCount: 0,
    stringifyCount: 0,
    parse(value) {
      this.parseCount++;
      let parsed = JSON.parse(value);
      if (payload.trackVideoSaveLookupReads && parsed && !Array.isArray(parsed) && parsed.data && !trackVideoSaveReads) {
        let currentData = parsed.data;
        Object.defineProperty(parsed, "data", {
          enumerable: true, configurable: true,
          get() { if (trackVideoSaveReads) videoDataReads++; return currentData; },
          set(value) { currentData = value; }
        });
        let currentNoteId = currentData.note_id;
        Object.defineProperty(currentData, "note_id", {
          enumerable: true, configurable: true,
          get() { if (trackVideoSaveReads) videoNoteIdReads++; return currentNoteId; },
          set(value) { currentNoteId = value; }
        });
        trackVideoSaveReads = true;
      } else if (payload.trackVideoSaveLookupReads && Array.isArray(parsed) && trackVideoSaveReads) {
        const target = parsed;
        parsed = new Proxy(target, {
          get(object, key, receiver) {
            if (trackVideoSaveReads && key === "length") videoFeedLengthReads++;
            if (trackVideoSaveReads && typeof key === "string" && /^\d+$/.test(key)) videoFeedIndexReads++;
            return Reflect.get(object, key, receiver);
          }
        });
      }
      if (payload.url.includes("/note/imagefeed") || payload.url.includes("/note/feed")) {
        const images = parsed?.data?.[0]?.note_list?.[0]?.images_list;
        if (Array.isArray(images)) {
          parsed.data[0].note_list[0].images_list = new Proxy(images, {
            get(target, property, receiver) {
              if (trackImageArrayReads && property === "length") imageArrayLengthReads++;
              if (trackImageArrayReads && typeof property === "string" && /^\d+$/.test(property)) {
                imageArrayReads++;
              }
              return Reflect.get(target, property, receiver);
            }
          });
        }
      }
      return parsed;
    },
    stringify(value) {
      this.stringifyCount++;
      const previous = trackImageArrayReads;
      const previousVideoTracking = trackVideoSaveReads;
      trackImageArrayReads = false;
      trackVideoSaveReads = false;
      try { return JSON.stringify(value); }
      finally {
        trackImageArrayReads = previous;
        trackVideoSaveReads = previousVideoTracking;
      }
    }
  },
  console: {log() {}, warn() {}, error() {}}
};
vm.runInNewContext(source, context, {timeout: 5000});
process.stdout.write(JSON.stringify({
  doneResult,
  storeWriteCount,
  parseCount: context.JSON.parseCount,
  stringifyCount: context.JSON.stringifyCount,
  imageArrayReads,
  imageArrayLengthReads,
  weakSetConstructCount,
  mapGetCount,
  mapHasCount,
  videoDataReads,
  videoNoteIdReads,
  videoFeedLengthReads,
  videoFeedIndexReads,
  videoFeedStoreReads,
  envDateConstructCount,
  store: Object.fromEntries(store)
}));
"""
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({
                "url": url, "body": body, "store": store or {},
                "trackVideoSaveLookupReads": track_video_save_lookup_reads,
                **({"rawBody": raw_body} if raw_body is not None else {})
            }),
            capture_output=True, text=True, check=False, timeout=10
        )
        if completed.returncode != 0:
            raise AssertionError("Node VM failed: " + completed.stderr + completed.stdout)
        return json.loads(completed.stdout)

    def test_empty_body_finishes_before_json_parse(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor=fixture",
            None, raw_body=""
        )
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["envDateConstructCount"], 0)

    def test_imagefeed_mutates_parsed_object_without_json_round_trip(self):
        original = "https://img.example/a.jpg?imageView2/2/w/1080/format/jpg"
        body = {"data": [{"note_list": [{
            "images_list": [{
                "url": original,
                "nested": {"url": original},
                "live_photo_file_id": "live-file-1",
                "live_photo": {"media": {
                    "video_id": "video-1",
                    "stream": {"h265": [{"master_url": "https://video.example/live.mp4"}]}
                }}
            }],
            "media_save_config": {"disable_save": True},
            "share_info": {"function_entries": [{"type": "share"}]},
            "hash_tag": [{"type": "normal"}, {"type": "interact_vote"}]
        }]}]}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed?cursor=fixture", body
        )
        response = json.loads(result["doneResult"]["body"])
        item = response["data"][0]["note_list"][0]
        self.assertIn("w/2160/format", item["images_list"][0]["url"])
        self.assertIn("w/2160/format", item["images_list"][0]["nested"]["url"])
        self.assertEqual([tag["type"] for tag in item["hash_tag"]], ["normal"])
        self.assertEqual(result["imageArrayReads"], 1)
        self.assertEqual(result["imageArrayLengthReads"], 1)
        self.assertEqual(result["envDateConstructCount"], 1)
        cached = json.loads(result["store"]["redBookLivePhoto"])
        self.assertEqual(cached, [{
            "file_id": "live-file-1",
            "video_id": "video-1",
            "url": "https://video.example/live.mp4"
        }])
        self.assertNotIn("nested", cached[0])
        self.assertLess(
            len(result["store"]["redBookLivePhoto"]),
            len(json.dumps(body["data"][0]["note_list"][0]["images_list"]))
        )


    def test_imagefeed_live_photo_cache_uses_same_traversal_and_only_top_level_records(self):
        body = {"data": [{"note_list": [
            {"images_list": [
                {
                    "url": "https://img.example/a.jpg?imageView2/2/w/1080/format/jpg",
                    "live_photo_file_id": "live-file-1",
                    "live_photo": {"media": {"video_id": "video-1", "stream": {"h265": [
                        {"master_url": "https://video.example/one.mp4"}
                    ]}}},
                    "nested": {
                        "live_photo_file_id": "nested-file-must-not-cache",
                        "live_photo": {"media": {"video_id": "nested-video", "stream": {"h265": [
                            {"master_url": "https://video.example/nested.mp4"}
                        ]}}}
                    }
                },
                {
                    "url": "https://img.example/b.jpg?imageView2/2/w/1080/format/jpg",
                    "live_photo_file_id": "live-file-2",
                    "live_photo": {"media": {"video_id": "video-2", "stream": {"h265": [
                        {"master_url": "https://video.example/two.mp4"}
                    ]}}}
                }
            ]}
        ]}]}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed?cursor=single-pass",
            body
        )
        output = json.loads(result["doneResult"]["body"])
        images = output["data"][0]["note_list"][0]["images_list"]
        self.assertIn("w/2160/format", images[0]["url"])
        self.assertIn("w/2160/format", images[1]["url"])
        self.assertEqual(result["imageArrayReads"], 2)
        self.assertEqual(result["imageArrayLengthReads"], 1)
        cache = json.loads(result["store"]["redBookLivePhoto"])
        self.assertEqual(
            cache,
            [
                {"file_id": "live-file-1", "video_id": "video-1", "url": "https://video.example/one.mp4"},
                {"file_id": "live-file-2", "video_id": "video-2", "url": "https://video.example/two.mp4"}
            ]
        )

    def test_live_photo_save_consumes_compact_cache_records(self):
        compact = [{
            "file_id": "live-file-1",
            "video_id": "video-1",
            "url": "https://video.example/live.mp4"
        }]
        body = {"code": 0, "data": {"datas": [{
            "file_id": "live-file-1",
            "url": "https://placeholder.example/video.mp4"
        }]}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/live_photo/save",
            body,
            store={"redBookLivePhoto": json.dumps(compact)}
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"]["datas"][0]["url"], "https://video.example/live.mp4")
        self.assertEqual(result["envDateConstructCount"], 1)


    def test_callback_free_compaction_modes_preserve_filter_semantics(self):
        cases = [
            (
                "https://edith.xiaohongshu.com/api/sns/v6/search/notes?fixture=compact",
                {"data": {"items": [
                    {"id": "note", "model_type": "note"},
                    {"id": "user", "model_type": "user"},
                    None
                ]}},
                ["note"]
            ),
            (
                "https://edith.xiaohongshu.com/api/sns/v5/user/followings/followfeed?fixture=compact",
                {"data": {"items": [
                    {"id": "friend", "recommend_reason": "friend_post"},
                    {"id": "recommend", "recommend_reason": "recommend_user"},
                    None
                ]}},
                ["friend"]
            ),
            (
                "https://edith.xiaohongshu.com/api/sns/v6/followfeed?fixture=compact",
                {"data": {"items": [
                    {"id": "recommend", "recommend_reason": "recommend_user"},
                    {"id": "friend", "recommend_reason": "friend_post"},
                    None
                ]}},
                ["friend", None]
            ),
            (
                "https://edith.xiaohongshu.com/api/sns/v6/homefeed?fixture=compact",
                {"data": [
                    {"id": "keep1", "related_ques": {}},
                    None,
                    {"id": "ad", "ads_info": {}},
                    {"id": "live", "model_type": "live_v2"},
                    {"id": "shop", "note_attributes": ["goods"]},
                    {"id": "card", "card_icon": None},
                    {"id": "keep2"}
                ]},
                ["keep1", None, "keep2"]
            )
        ]
        for url, body, expected in cases:
            with self.subTest(url=url):
                result = self.run_script(url, body)
                output = json.loads(result["doneResult"]["body"])
                if "/homefeed" in url:
                    actual = [item.get("id") if item else None for item in output["data"]]
                    self.assertNotIn("related_ques", output["data"][0])
                else:
                    actual = [item.get("id") if item else None for item in output["data"]["items"]]
                self.assertEqual(actual, expected)

    def test_homefeed_compaction_is_stable_and_keeps_null_items(self):
        body = {"data": [
            {"id": "keep1", "related_ques": {}},
            None,
            {"id": "ad", "ads_info": {}},
            {"id": "live", "model_type": "live_v2"},
            {"id": "shop", "note_attributes": ["goods"]},
            {"id": "card", "card_icon": None},
            {"id": "keep2"}
        ]}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v6/homefeed?cursor=fixture", body
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual([item["id"] for item in output["data"] if item], ["keep1", "keep2"])
        self.assertIsNone(output["data"][1])
        self.assertNotIn("related_ques", output["data"][0])

    def test_video_save_lookup_reads_note_id_and_feed_length_once(self):
        video_feed = [
            {"id": "note-first", "url": "https://video.example/first.mp4"},
            {"id": "note-target", "url": "https://video.example/target.mp4"},
            {"id": "note-after", "url": "https://video.example/after.mp4"},
        ]
        body = {"data": {"note_id": "note-target", "disable": True, "msg": "disabled"}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/video/save?fixture=lookup-cache",
            body,
            store={"redBookVideoFeed": json.dumps(video_feed)},
            track_video_save_lookup_reads=True,
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(result["videoDataReads"], 1)
        self.assertEqual(result["videoNoteIdReads"], 1)
        self.assertEqual(result["videoFeedLengthReads"], 1)
        self.assertEqual(result["videoFeedIndexReads"], 2)
        self.assertEqual(result["videoFeedStoreReads"], 1)
        self.assertEqual(result["parseCount"], 2)
        self.assertEqual(output["data"]["download_url"], "https://video.example/target.mp4")
        self.assertEqual(output["data"]["status"], 2)
        self.assertNotIn("disable", output["data"])
        self.assertNotIn("msg", output["data"])

    def test_video_save_empty_note_id_skips_cache_read_and_json_parse(self):
        body = {"data": {"note_id": "", "disable": True, "msg": "disabled"}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/video/save?fixture=empty-note-id",
            body,
            store={"redBookVideoFeed": "not-json"},
            track_video_save_lookup_reads=True,
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(result["videoFeedStoreReads"], 0)
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["videoFeedLengthReads"], 0)
        self.assertEqual(result["videoFeedIndexReads"], 0)
        self.assertEqual(output["data"]["note_id"], "")
        self.assertEqual(output["data"]["status"], 2)
        self.assertNotIn("download_url", output["data"])
        self.assertNotIn("disable", output["data"])
        self.assertNotIn("msg", output["data"])

    def test_comment_picture_array_reference_is_read_once_per_processed_comment(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8")),store=new Map();
let doneResult,reads=0,tracking=false,pictureLengthReads=0,pictureIndexReads=0;
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const track=comment=>{
      if(!comment||typeof comment!=="object")return;
      const rawPictures=comment.pictures;
      let pictures=new Proxy(rawPictures||[],{get(target,key,receiver){
        if(tracking&&key==="length")pictureLengthReads++;
        if(tracking&&typeof key==="string"&&/^\d+$/.test(key))pictureIndexReads++;
        return Reflect.get(target,key,receiver);
      }});
      Object.defineProperty(comment,"pictures",{enumerable:true,configurable:true,
        get(){if(tracking)reads++;return pictures;},set(value){pictures=value;}});
    };
    for(const comment of parsed?.data?.comments||[]){
      track(comment);
      for(const child of comment.sub_comments||[])track(child);
    }
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={
  $loon:{},
  $persistentStore:{read(key){return store.has(key)?store.get(key):null;},write(value,key){store.set(key,value);return true;}},
  $request:{url:payload.url},
  $response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},
  JSON:trackedJSON,
  console:{log(){},warn(){},error(){}}
};
vm.createContext(context);
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,reads,pictureLengthReads,pictureIndexReads,store:Object.fromEntries(store)}));
""";
        video_info = json.dumps({"stream": {"h265": [{"master_url": "https://video.example/live.mp4"}]}})
        body = {"data": {"comments": [{
            "note_id": "note-reads",
            "pictures": [{"video_id": "video-1", "video_info": video_info}],
            "sub_comments": [{"pictures": [{"video_id": "video-2", "video_info": video_info}]}]
        }]}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor=picture-reads", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["reads"], 2)
        self.assertEqual(result["pictureLengthReads"], 2)
        self.assertEqual(result["pictureIndexReads"], 2)
        cached = json.loads(result["store"]["xiaohongshu.comments.rsp"])
        self.assertEqual([item["videId"] for item in cached["livePhotos"]], ["video-1", "video-2"])

    def test_v3_video_feed_caches_item_and_nested_references(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8")),store=new Map();
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const wrap=(target,key,label)=>{
      let current=target[key];counts[label]=0;
      Object.defineProperty(target,key,{enumerable:true,configurable:true,
        get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
    };
    const items=parsed.data;
    const proxiedItems=new Proxy(items,{get(target,key,receiver){
      if(tracking&&key==="length")counts["data.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    parsed.data=proxiedItems;
    counts["data.length"]=0;
    const item=proxiedItems[0];
    const saveConfig=item.media_save_config;
    const shareInfo=item.share_info;
    const entries=shareInfo.function_entries;
    wrap(parsed,"data","response.data");
    wrap(item,"media_save_config","item.media_save_config");
    wrap(item,"share_info","item.share_info");
    wrap(shareInfo,"function_entries","share_info.function_entries");
    const contextSaveConfig=saveConfig;
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={$loon:{},$persistentStore:{
  read(key){return store.has(key)?store.get(key):null;},
  write(value,key){store.set(key,value);return true;}
},$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},JSON:trackedJSON,console:{log(){},warn(){},error(){}}};
vm.createContext(context);
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts,store:Object.fromEntries(store)}));
""";
        body = {"data": [{
            "id": "v3-note",
            "media_save_config": {"disable_save": True, "disable_watermark": False, "disable_weibo_cover": False},
            "share_info": {"function_entries": [{"type": "share"}]}
        }]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://edith.xiaohongshu.com/api/sns/v3/note/videofeed?fixture=cache", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(
            result["counts"],
            {"data.length": 1, "response.data": 1, "item.media_save_config": 1,
             "item.share_info": 1, "share_info.function_entries": 1}
        )
        output = json.loads(result["doneResult"]["body"])
        self.assertEqual(output["data"][0]["media_save_config"], {
            "disable_save": False, "disable_watermark": True, "disable_weibo_cover": True
        })
        self.assertEqual([entry["type"] for entry in output["data"][0]["share_info"]["function_entries"]],
                         ["video_download", "share"])

    def test_v4_video_feed_caches_h265_candidate_fields_once(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8")),store=new Map();
let doneResult,tracking=false;
const counts=Object.create(null);
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const wrap=(target,key,label)=>{
  let current=target[key];counts[label]=0;
  Object.defineProperty(target,key,{enumerable:true,configurable:true,
    get(){if(tracking)counts[label]++;return current;},set(value){current=value;}});
};
const trackedJSON={
  parse(value){
    const parsed=nativeParse(value);
    const items=parsed.data;
    const list=new Proxy(items,{get(target,key,receiver){
      if(tracking&&key==="length")counts["data.length"]++;
      return Reflect.get(target,key,receiver);
    }});
    parsed.data=list;counts["data.length"]=0;
    const item=list[0],videoInfo=item.video_info_v2,media=videoInfo.media,streamInfo=media.stream;
    const h265=streamInfo.h265;
    counts["h265.length"]=0;
    counts["h265.index"]=0;
    const h265Proxy=new Proxy(h265,{get(target,key,receiver){
      if(tracking&&key==="length")counts["h265.length"]++;
      if(tracking&&typeof key==="string"&&/^\d+$/.test(key))counts["h265.index"]++;
      return Reflect.get(target,key,receiver);
    }});
    wrap(parsed,"data","response.data");
    wrap(item,"video_info_v2","item.video_info_v2");
    wrap(videoInfo,"media","videoInfoV2.media");
    wrap(media,"stream","media.stream");
    wrap(streamInfo,"h265","stream.h265");
    streamInfo.h265=h265Proxy;
    wrap(item,"id","item.id");
    const stream0=h265[0],stream1=h265[1];
    wrap(stream0,"master_url","stream0.master_url");
    wrap(stream0,"height","stream0.height");
    wrap(stream1,"master_url","stream1.master_url");
    wrap(stream1,"height","stream1.height");
    tracking=true;
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const context={$loon:{},$persistentStore:{
  read(key){return store.has(key)?store.get(key):null;},
  write(value,key){store.set(key,value);return true;}
},$request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){doneResult=value;},JSON:trackedJSON,console:{log(){},warn(){},error(){}}};
vm.createContext(context);vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(nativeStringify({doneResult,counts,store:Object.fromEntries(store)}));
""";
        body = {"data": [{
            "id": "v4-note",
            "video_info_v2": {"media": {"stream": {"h265": [
                {"master_url": "https://video.example/720.mp4", "height": "720"},
                {"master_url": "https://video.example/1080.mp4", "height": "1080"}
            ]}}}
        }]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed?fixture=field-cache", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        expected = {
            "data.length", "response.data", "item.video_info_v2", "videoInfoV2.media",
            "media.stream", "stream.h265", "item.id", "h265.length", "h265.index",
            "stream0.master_url", "stream0.height", "stream1.master_url", "stream1.height"
        }
        self.assertEqual(set(result["counts"]), expected)
        self.assertEqual(
            {key: value for key, value in result["counts"].items() if key != "h265.index"},
            {key: 1 for key in expected if key != "h265.index"}
        )
        self.assertEqual(result["counts"]["h265.index"], 2)
        cached = json.loads(result["store"]["redBookVideoFeed"])
        self.assertEqual(cached, [{"id": "v4-note", "url": "https://video.example/1080.mp4"}])

    def test_v4_video_feed_uses_indexed_function_entry_scan_without_some(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8")),store=new Map();
let doneResult;
const context={
  $loon:{},
  $persistentStore:{read(key){return store.has(key)?store.get(key):null;},write(value,key){store.set(key,value);return true;}},
  $request:{url:payload.url},
  $response:{body:JSON.stringify(payload.body)},
  $done(value){doneResult=value;},
  console:{log(){},warn(){},error(){}}
};
vm.createContext(context);
vm.runInNewContext("Array.prototype.some = function() { throw new Error('Array.some callback remains'); };",context);
vm.runInNewContext(source,context,{timeout:5000});
const output=JSON.parse(doneResult.body);
process.stdout.write(JSON.stringify(output));
""";
        body = {"data": [
            {"id": "note-existing", "share_info": {"function_entries": [
                {"type": "share"}, {"type": "video_download"}
            ]}},
            {"id": "note-missing", "share_info": {"function_entries": [
                {"type": "share"}
            ]}},
        ]}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps({"url": "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed?cursor=function-entry-scan", "body": body}),
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        entries = {item["id"]: item["share_info"]["function_entries"] for item in output["data"]}
        self.assertEqual([entry["type"] for entry in entries["note-existing"]], ["share", "video_download"])
        self.assertEqual([entry["type"] for entry in entries["note-missing"]], ["share", "video_download"])

    def test_v4_video_stream_selection_uses_single_pass_highest_height(self):
        body = {"data": [{
            "id": "note-1",
            "video_info_v2": {"media": {"stream": {"h265": [
                {"master_url": "https://video.example/720.mp4", "height": 720},
                {"master_url": "https://video.example/2160.mp4", "height": 2160},
                {"master_url": "https://video.example/1080.mp4", "height": 1080}
            ]}}}
        }]}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed?cursor=fixture", body
        )
        cache = json.loads(result["store"]["redBookVideoFeed"])
        self.assertEqual(cache[0]["url"], "https://video.example/2160.mp4")

    def test_comment_cleanup_and_media_extraction_share_one_tree_walk(self):
        video_info = json.dumps({"stream": {"h265": [{"master_url": "https://video.example/live.mp4"}]}})
        body = {"data": {"comments": [{
            "note_id": "note-1", "red_id": "remove-top", "comment_type": 3,
            "media_source_type": 1,
            "pictures": [{"video_id": "video-1", "video_info": video_info}],
            "sub_comments": [{
                "red_id": "remove-child", "comment_type": 3, "media_source_type": 1,
                "pictures": [{"video_id": "video-2", "video_info": video_info}],
                "sub_comments": [{
                    "comment_type": 3,
                    "pictures": [{"video_id": "video-deep", "video_info": video_info}]
                }]
            }]
        }]}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor=fixture", body
        )
        output = json.loads(result["doneResult"]["body"])
        top = output["data"]["comments"][0]
        child = top["sub_comments"][0]
        deep = child["sub_comments"][0]
        self.assertNotIn("red_id", top)
        self.assertNotIn("red_id", child)
        self.assertEqual(top["comment_type"], 2)
        self.assertEqual(child["comment_type"], 2)
        self.assertEqual(deep["comment_type"], 3)
        cached = json.loads(result["store"]["xiaohongshu.comments.rsp"])
        self.assertEqual([x["videId"] for x in cached["livePhotos"]], ["video-1", "video-2"])
        self.assertEqual(result["parseCount"], 2)
        self.assertEqual(result["weakSetConstructCount"], 0)
        self.assertEqual(result["mapGetCount"], 2)
        self.assertEqual(result["mapHasCount"], 0)

    def test_comment_video_info_cache_uses_one_map_lookup_per_picture(self):
        video_info = json.dumps({"stream": {"h265": [
            {"master_url": "https://video.example/shared.mp4"}
        ]}})
        body = {"data": {"comments": [{
            "note_id": "note-cache",
            "pictures": [
                {"video_id": "video-1", "video_info": video_info},
                {"video_id": "video-2", "video_info": video_info},
                {"video_id": "video-3", "video_info": video_info}
            ]
        }]}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor=cache-single-lookup",
            body
        )
        cached = json.loads(result["store"]["xiaohongshu.comments.rsp"])
        self.assertEqual(
            [item["videId"] for item in cached["livePhotos"]],
            ["video-1", "video-2", "video-3"]
        )
        self.assertEqual(result["parseCount"], 2)
        self.assertEqual(result["mapGetCount"], 3)
        self.assertEqual(result["mapHasCount"], 0)

    def test_comment_tree_cleanup_is_iterative_for_deep_objects(self):
        nested = {"red_id": "deep"}
        for index in range(400):
            nested = {"child": nested, "red_id": str(index)}
        body = {"data": {"red_id": "root", "nested": nested}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor=fixture", body
        )
        output = json.loads(result["doneResult"]["body"])
        current = output["data"]
        while "nested" in current:
            self.assertNotIn("red_id", current)
            current = current["nested"]
        self.assertNotIn("red_id", current)
        self.assertEqual(result["weakSetConstructCount"], 0)

    def test_cache_miss_save_endpoints_return_before_response_json_parse(self):
        cases = [
            "https://edith.xiaohongshu.com/api/sns/v1/note/live_photo/save",
            "https://edith.xiaohongshu.com/api/sns/v1/interaction/comment/video/download",
        ]
        raw_body = '{"code":0,"data":{"datas":[],"video":{}}}'
        for url in cases:
            with self.subTest(url=url):
                result = self.run_script(url, {}, store={}, raw_body=raw_body)
                self.assertEqual(result["parseCount"], 0)
                self.assertEqual(result["doneResult"]["body"], raw_body)


    def test_cached_route_dispatch_is_idempotent_and_removes_duplicate_path_scans(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(CACHED_ROUTE_DISPATCH_MARKER, source)
        self.assertEqual(optimize_cached_route_dispatch(source), source)
        self.assertEqual(optimize_source(source), source)
        start = source.index(CACHED_ROUTE_DISPATCH_MARKER)
        end = source.index("if (cacheMiss) {", start)
        guard = source[start:end]
        self.assertIn('const isSearchBannerRoute = url.includes("/search/banner_list");', guard)
        self.assertIn('const isVideoFeedV3Route = isVideoFeedRoute && url.includes("/v3/");', guard)
        self.assertIn('const isVideoFeedV4Route = isVideoFeedRoute && url.includes("/v4/");', guard)
        dispatch = source[source.index("if (isImageFeedRoute) {"):source.index("$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});")]
        self.assertNotIn("url.includes(", dispatch)
        self.assertIn("} else if (isOtherFollowFeedRoute) {", dispatch)
        self.assertIn("if (isVideoFeedV3Route) {", dispatch)
        self.assertIn("} else if (isVideoFeedV4Route) {", dispatch)
        damaged = source.replace('} else if (isSearchHotListRoute) {', '} else if (url.includes("/search/hot_list")) {', 1)
        with self.assertRaisesRegex(ValueError, "cached route dispatch marker/structure drift"):
            optimize_cached_route_dispatch(damaged)

    def test_preparse_supported_route_guard_is_marked_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(PRE_PARSE_ROUTE_GUARD_MARKER, source)
        self.assertEqual(apply_preparse_route_guard(source), source)
        self.assertEqual(optimize_source(source), source)
        guard = source.index("const shouldProcess = isImageFeedRoute ||")
        cache_read = source.index('const livePhotoSaveCache = isLivePhotoSaveRoute ?')
        parse = source.index("let obj = JSON.parse(rsp_body);")
        self.assertLess(guard, cache_read)
        self.assertLess(cache_read, parse)
        for route in (
            "/note/imagefeed", "/note/feed", "/note/live_photo/save",
            "/interaction/comment/video/download", "/search/banner_list",
            "/search/hot_list", "/system_service/config", "/note/widgets",
            "/user/followings/followfeed", "/note/videofeed", "/note/video/save",
            "/followfeed", "/search/hint", "/search/trending",
            "/recommend/user/follow_recommend", "/homefeed", "/search/notes",
            "/note/comment",
        ):
            self.assertIn(route, source)
        damaged = source.replace('url.includes("/search/banner_list")', 'url.includes("/search/banner_index")', 1)
        with self.assertRaisesRegex(ValueError, "pre-parse route guard marker/structure drift"):
            apply_preparse_route_guard(damaged)

    @unittest.skipUnless(NODE, "Node.js required for route preflight operation-count tests")
    def test_unrelated_response_skips_json_parse_and_serialization(self):
        body = {"data": {"items": [{"id": index} for index in range(100)]}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/user/profile",
            body
        )
        self.assertEqual(result["doneResult"]["body"], json.dumps(body, separators=(",", ":")))
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["envDateConstructCount"], 0)

    @unittest.skipUnless(NODE, "Node.js required for route preflight operation-count tests")
    def test_supported_route_keeps_existing_rewrite_and_serialization(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/search/hot_list",
            {"data": {"items": [{"word": "one"}, {"word": "two"}]}}
        )
        self.assertEqual(result["parseCount"], 1)
        self.assertEqual(result["stringifyCount"], 1)
        self.assertEqual(result["envDateConstructCount"], 0)
        self.assertEqual(json.loads(result["doneResult"]["body"]), {"data": {"items": []}})

    @unittest.skipUnless(NODE, "Node.js required for route preflight operation-count tests")
    def test_live_photo_cache_miss_still_skips_response_parse(self):
        raw_body = '{"code":0,"data":{"datas":[{"file_id":"x"}]}}'
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/live_photo/save",
            {}, store={}, raw_body=raw_body
        )
        self.assertEqual(result["parseCount"], 0)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["doneResult"]["body"], raw_body)




class XiaohongshuRStoreImagefeedNoteListCacheTests(unittest.TestCase):
    SCRIPT = ROOT / "scripts/xiaohongshu/xiaohongshu-rstore.js"

    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = self.SCRIPT.read_text(encoding="utf-8")
        self.assertIn(IMAGEFEED_NOTE_LIST_CACHE_MARKER, source)
        self.assertEqual(optimize_imagefeed_note_list_cache(source), source)
        for token in (
            "const imageFeedData = obj?.data;",
            "const imageFeedDataLength = imageFeedData?.length || 0;",
            "const firstFeedItem = imageFeedData[0];",
            "const noteList = firstFeedItem?.note_list;",
            "const noteListLength = noteList?.length || 0;",
            "for (let noteIndex = 0; noteIndex < noteListLength; noteIndex++) {",
            "const mediaSaveConfig = item?.media_save_config;",
            "const shareInfo = item?.share_info;",
            "const functionEntries = shareInfo?.function_entries;",
            "const functionEntriesLength = functionEntries?.length || 0;",
            "const hashTag = item?.hash_tag;",
        ):
            self.assertIn(token, source)
        self.assertNotIn("for (let item of obj.data[0].note_list)", source)
        damaged = source.replace("const noteListLength = noteList?.length || 0;", "const noteListLength = 0;", 1)
        with self.assertRaisesRegex(ValueError, "structure is incomplete"):
            optimize_imagefeed_note_list_cache(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for imagefeed getter-count regression tests")
    def test_imagefeed_caches_note_list_and_item_properties_without_iterator(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
let tracking=false,done;
const counts={dataLength:0,noteList:0,noteListLength:0,noteListIterator:0,mediaSaveConfig:0,shareInfo:0,functionEntries:0,functionEntriesLength:0,functionEntriesIterator:0,hashTag:0,imagesList:0};
const trackedJSON={
  parse(raw){
    const root=nativeParse(raw);
    const note=root.data[0].note_list;
    const wrappedNotes=note.map(item=>new Proxy(item,{get(target,key,receiver){
      if(tracking&&key==="media_save_config")counts.mediaSaveConfig++;
      if(tracking&&key==="share_info")counts.shareInfo++;
      if(tracking&&key==="hash_tag")counts.hashTag++;
      return Reflect.get(target,key,receiver);
    }}));
    for(const note of wrappedNotes){
      const shareInfo=new Proxy(note.share_info,{get(target,key,receiver){
        if(tracking&&key==="function_entries")counts.functionEntries++;
        return Reflect.get(target,key,receiver);
      }});
      const entries=shareInfo.function_entries;
      shareInfo.function_entries=new Proxy(entries,{get(target,key,receiver){
        if(tracking&&key==="length")counts.functionEntriesLength++;
        if(tracking&&key===Symbol.iterator)counts.functionEntriesIterator++;
        return Reflect.get(target,key,receiver);
      }});
      note.share_info=shareInfo;
    }
    const noteList=new Proxy(wrappedNotes,{get(target,key,receiver){
      if(tracking&&key==="length")counts.noteListLength++;
      if(tracking&&key===Symbol.iterator)counts.noteListIterator++;
      return Reflect.get(target,key,receiver);
    }});
    const firstNote=new Proxy(noteList[0],{get(target,key,receiver){
      if(tracking&&key==="images_list")counts.imagesList++;
      return Reflect.get(target,key,receiver);
    }});
    const first=new Proxy(root.data[0],{get(target,key,receiver){
      if(tracking&&key==="note_list")counts.noteList++;
      return key==="note_list"?noteList:Reflect.get(target,key,receiver);
    }});
    noteList[0]=firstNote;
    const data=new Proxy([first],{get(target,key,receiver){
      if(tracking&&key==="length")counts.dataLength++;
      return Reflect.get(target,key,receiver);
    }});
    root.data=data;tracking=true;return root;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const store=new Map();
const ctx={JSON:trackedJSON,$loon:{},$persistentStore:{
  read(key){return store.get(key)||null;},
  write(value,key){store.set(key,value);return true;}
},$request:{url:"https://edith.xiaohongshu.com/api/sns/web/v1/note/imagefeed"},$response:{body:nativeStringify(payload)},
$done:value=>done=value,console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,ctx,{timeout:5000});
const output=done&&done.body?nativeParse(done.body):payload;
process.stdout.write(nativeStringify({counts,output,store:Object.fromEntries(store)}));
"""
        body={"data":[{"note_list":[
            {"media_save_config":{"disable_save":True},"share_info":{"function_entries":[{"type":"share"}]},"hash_tag":[{"type":"interact_vote"},{"type":"normal"}]},
            {"media_save_config":{"disable_save":True},"share_info":{"function_entries":[{"type":"video_download"}]},"hash_tag":[{"type":"normal"}]}
        ],"images_list":[]}]}
        run=subprocess.run([NODE,"-e",runner,str(self.SCRIPT)],input=json.dumps(body),capture_output=True,text=True,check=False,timeout=10)
        self.assertEqual(run.returncode,0,run.stderr)
        result=json.loads(run.stdout)
        self.assertEqual(result["counts"],{
            "dataLength":1,"noteList":1,"noteListLength":1,"noteListIterator":0,
            "mediaSaveConfig":2,"shareInfo":2,"functionEntries":2,"functionEntriesLength":3,
            "functionEntriesIterator":0,"hashTag":2,"imagesList":1
        })
        notes=result["output"]["data"][0]["note_list"]
        self.assertEqual(notes[0]["media_save_config"],{"disable_save":False,"disable_watermark":True,"disable_weibo_cover":True})
        self.assertEqual(notes[0]["share_info"]["function_entries"][0],{"type":"video_download"})
        self.assertEqual(notes[1]["share_info"]["function_entries"],[{"type":"video_download"}])
        self.assertEqual(notes[0]["hash_tag"],[{"type":"normal"}])
        self.assertEqual(result["store"]["redBookLivePhoto"],"[]")

class XiaohongshuRStoreLivePhotoSaveSinglePassTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(LIVE_PHOTO_SAVE_SINGLE_PASS_MARKER, source)
        self.assertEqual(optimize_live_photo_save_single_pass(source), source)
        for token in (
            "const livePhotoLength = livePhoto?.length || 0;",
            "const byFileId = new Map();",
            "const fileId = item?.file_id;",
            "const videoId = item.video_id;",
            "const itemUrl = item.url;",
            "if (!byFileId.has(fileId)) byFileId.set(fileId, cacheItem);",
            "replaceUrlContent(obj.data.datas, byFileId, responseMutation);",
            "function replaceUrlContent(collectionA, byFileId, responseMutation) {",
        ):
            self.assertIn(token, source)
        start = source.index("} else if (isLivePhotoSaveRoute) {")
        end = source.index("} else if (isSearchBannerRoute) {", start)
        block = source[start:end]
        damaged = source[:start] + block.replace(
            "const livePhotoLength = livePhoto?.length || 0;",
            "const livePhotoLength = 0;",
            1,
        ) + source[end:]
        with self.assertRaisesRegex(ValueError, "marker/route structure drift"):
            optimize_live_photo_save_single_pass(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for live-photo save cache operation-count tests")
    def test_live_photo_save_builds_index_during_single_cache_pass(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
let tracking=false,done;
const counts={length:0,iterator:0,index:0,file_id:0,video_id:0,url:0,mapHas:0,mapGet:0};
const cacheRaw=payload.store.redBookLivePhoto;
class CountedMap extends Map {
  has(key){if(tracking)counts.mapHas++;return super.has(key);}
  get(key){if(tracking)counts.mapGet++;return super.get(key);}
}
const trackedJSON={
  parse(raw){
    const parsed=nativeParse(raw);
    if(raw===cacheRaw){
      const records=parsed.map(item=>new Proxy(item,{get(target,key,receiver){
        if(tracking&&Object.prototype.hasOwnProperty.call(counts,key))counts[key]++;
        return Reflect.get(target,key,receiver);
      }}));
      const wrapped=new Proxy(records,{get(target,key,receiver){
        if(tracking&&key==="length")counts.length++;
        if(tracking&&key===Symbol.iterator)counts.iterator++;
        if(tracking&&typeof key==="string"&&/^\d+$/.test(key))counts.index++;
        return Reflect.get(target,key,receiver);
      }});
      tracking=true;
      return wrapped;
    }
    return parsed;
  },
  stringify(value){tracking=false;return nativeStringify(value);}
};
const store=new Map(Object.entries(payload.store));
const context={$loon:{},Map:CountedMap,JSON:trackedJSON,
  $persistentStore:{read(key){return store.get(key)||null;},write(value,key){store.set(key,value);return true;}},
  $request:{url:payload.url},$response:{body:nativeStringify(payload.body)},
  $done(value){done=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
const output=done&&done.body?nativeParse(done.body):payload.body;
process.stdout.write(nativeStringify({counts,output}));
""";
        cache = [
            {"file_id": "file-1", "video_id": "video-1", "url": "https://cdn.example/first.mp4?token=1"},
            {"file_id": "file-1", "video_id": "video-duplicate", "url": "https://cdn.example/wrong.mp4"},
            {"file_id": "file-2", "video_id": "video-2", "url": "https://cdn.example/second.mp4"},
            {"file_id": "", "video_id": "ignored", "url": "https://cdn.example/ignored.mp4"},
        ]
        body = {"code": 0, "data": {"datas": [
            {"file_id": "file-1", "url": "https://placeholder.example/one.mp4"},
            {"file_id": "file-2", "url": ""},
        ]}}
        payload = {
            "url": "https://edith.xiaohongshu.com/api/sns/v1/note/live_photo/save",
            "body": body,
            "store": {"redBookLivePhoto": json.dumps(cache)},
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(payload), capture_output=True, text=True,
            check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"], {
            "length": 1, "iterator": 0, "index": 4,
            "file_id": 4, "video_id": 3, "url": 3,
            "mapHas": 3, "mapGet": 2,
        })
        datas = result["output"]["data"]["datas"]
        self.assertEqual(datas[0]["url"], "https://cdn.example/first.mp4")
        self.assertEqual(datas[1]["url"], "https://cdn.example/second.mp4")

    @unittest.skipUnless(NODE, "Node.js is required for live-photo fallback compatibility tests")
    def test_live_photo_save_fallback_preserves_record_order_and_duplicates(self):
        cache = [
            {"file_id": "file-1", "video_id": "video-1", "url": "https://cdn.example/first.mp4"},
            {"file_id": "file-1", "video_id": "video-duplicate", "url": "https://cdn.example/second.mp4"},
            {"file_id": "", "video_id": "ignored", "url": "https://cdn.example/ignored.mp4"},
        ]
        payload = {
            "url": "https://edith.xiaohongshu.com/api/sns/v1/note/live_photo/save",
            "body": {"code": 0, "data": {}},
            "store": {"redBookLivePhoto": json.dumps(cache)},
        }
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const payload=JSON.parse(fs.readFileSync(0,"utf8"));
const store=new Map(Object.entries(payload.store));
let done;
const context={$loon:{},$persistentStore:{read(key){return store.get(key)||null;},write(){return true;}},
$request:{url:payload.url},$response:{body:JSON.stringify(payload.body)},
$done(value){done=value;},console:{log(){},warn(){},error(){}}};
vm.runInNewContext(source,context,{timeout:5000});
process.stdout.write(JSON.stringify(JSON.parse(done.body)));
""";
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(payload), capture_output=True, text=True,
            check=False, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertEqual(output["data"]["datas"], cache[:2])



def native_parse_for_test(value):
    return json.loads(value)




class XiaohongshuVideoFeedLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        from optimize_xiaohongshu_rstore import (
            VIDEO_FEED_LAZY_SERIALIZATION_MARKER,
            optimize_videofeed_lazy_serialization,
        )
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(VIDEO_FEED_LAZY_SERIALIZATION_MARKER, source)
        self.assertEqual(optimize_videofeed_lazy_serialization(source), source)
        for token in (
            "let shouldSerializeResponse = false;",
            "let videoFeedResponseModified = false;",
            "mediaSaveConfig.disable_save !== false",
            "mediaSaveConfig.disable_watermark !== true",
            "mediaSaveConfig.disable_weibo_cover !== true",
            "shouldSerializeResponse = videoFeedResponseModified;",
            '$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});',
        ):
            self.assertIn(token, source)
        damaged = source.replace(
            "shouldSerializeResponse = videoFeedResponseModified;",
            "shouldSerializeResponse = true;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_videofeed_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Xiaohongshu video-feed lazy-serialization tests")
    def test_v3_v4_skip_only_unchanged_response_serialization(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const nativeParse=JSON.parse.bind(JSON),nativeStringify=JSON.stringify.bind(JSON);
const results=[];
for(const testCase of cases){
  let responseObject,doneResult;
  const counts={parse:0,stringify:0,responseStringify:0,cacheStringify:0};
  const store=new Map();
  const trackedJSON={
    parse(raw){counts.parse++;responseObject=nativeParse(raw);return responseObject;},
    stringify(value){
      counts.stringify++;
      if(value===responseObject)counts.responseStringify++;
      else counts.cacheStringify++;
      return nativeStringify(value);
    }
  };
  const context={
    $loon:{},
    $persistentStore:{
      read(key){return store.has(key)?store.get(key):null;},
      write(value,key){store.set(key,value);return true;}
    },
    $request:{url:testCase.url},
    $response:{body:nativeStringify(testCase.body)},
    $done(value){doneResult=value;},
    JSON:trackedJSON,
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  results.push({name:testCase.name,doneResult,counts,store:Object.fromEntries(store)});
}
process.stdout.write(nativeStringify(results));
"""
        clean_v3 = {
            "name": "clean_v3",
            "url": "https://edith.xiaohongshu.com/api/sns/v3/note/videofeed?fixture=clean",
            "body": {"data": [{
                "id": "v3-clean",
                "media_save_config": {
                    "disable_save": False,
                    "disable_watermark": True,
                    "disable_weibo_cover": True,
                },
                "share_info": {"function_entries": [{"type": "video_download"}]},
            }]},
        }
        dirty_v3 = {
            "name": "dirty_v3",
            "url": "https://edith.xiaohongshu.com/api/sns/v3/note/videofeed?fixture=dirty",
            "body": {"data": [{
                "id": "v3-dirty",
                "media_save_config": {
                    "disable_save": True,
                    "disable_watermark": False,
                    "disable_weibo_cover": False,
                },
                "share_info": {"function_entries": [{"type": "share"}]},
            }]},
        }
        clean_v4 = {
            "name": "clean_v4",
            "url": "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed?fixture=clean",
            "body": {"data": [{
                "id": "v4-clean",
                "share_info": {"function_entries": [{"type": "video_download"}]},
                "video_info_v2": {"media": {"stream": {"h265": [
                    {"master_url": "https://video.example/1080.mp4", "height": "1080"}
                ]}}},
            }]},
        }
        dirty_v4 = {
            "name": "dirty_v4",
            "url": "https://edith.xiaohongshu.com/api/sns/v4/note/videofeed?fixture=dirty",
            "body": {"data": [{
                "id": "v4-dirty",
                "share_info": {"function_entries": [{"type": "share"}]},
                "video_info_v2": {"media": {"stream": {"h265": [
                    {"master_url": "https://video.example/720.mp4", "height": "720"},
                    {"master_url": "https://video.example/1080.mp4", "height": "1080"},
                ]}}},
            }]},
        }
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps([clean_v3, dirty_v3, clean_v4, dirty_v4]),
            capture_output=True, text=True, check=False, timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = json.loads(completed.stdout)
        by_name = {result["name"]: result for result in results}

        self.assertEqual(by_name["clean_v3"]["doneResult"], {})
        self.assertEqual(by_name["clean_v3"]["counts"], {
            "parse": 1, "stringify": 0, "responseStringify": 0, "cacheStringify": 0
        })

        dirty_v3_result = by_name["dirty_v3"]
        self.assertEqual(dirty_v3_result["counts"], {
            "parse": 1, "stringify": 1, "responseStringify": 1, "cacheStringify": 0
        })
        dirty_v3_output = native_parse_for_test(dirty_v3_result["doneResult"]["body"])
        self.assertEqual(dirty_v3_output["data"][0]["media_save_config"], {
            "disable_save": False, "disable_watermark": True, "disable_weibo_cover": True
        })
        self.assertEqual(
            [entry["type"] for entry in dirty_v3_output["data"][0]["share_info"]["function_entries"]],
            ["video_download", "share"],
        )

        clean_v4_result = by_name["clean_v4"]
        self.assertEqual(clean_v4_result["doneResult"], {})
        self.assertEqual(clean_v4_result["counts"], {
            "parse": 1, "stringify": 1, "responseStringify": 0, "cacheStringify": 1
        })
        self.assertEqual(
            json.loads(clean_v4_result["store"]["redBookVideoFeed"]),
            [{"id": "v4-clean", "url": "https://video.example/1080.mp4"}],
        )

        dirty_v4_result = by_name["dirty_v4"]
        self.assertEqual(dirty_v4_result["counts"], {
            "parse": 1, "stringify": 2, "responseStringify": 1, "cacheStringify": 1
        })
        dirty_v4_output = native_parse_for_test(dirty_v4_result["doneResult"]["body"])
        self.assertEqual(
            [entry["type"] for entry in dirty_v4_output["data"][0]["share_info"]["function_entries"]],
            ["share", "video_download"],
        )
        self.assertEqual(
            json.loads(dirty_v4_result["store"]["redBookVideoFeed"]),
            [{"id": "v4-dirty", "url": "https://video.example/1080.mp4"}],
        )




class XiaohongshuAllRouteLazySerializationTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(ALL_ROUTE_LAZY_SERIALIZATION_MARKER, source)
        self.assertEqual(optimize_all_route_lazy_serialization(source), source)
        self.assertEqual(optimize_source(source), source)
        for token in (
            "let shouldSerializeResponse = false;",
            "const responseMutation = {modified: false};",
            "if (responseMutation) responseMutation.modified = true;",
            "replaceUrlContent(obj.data.datas, byFileId, responseMutation);",
            "cleanCommentsAndCollectLivePhotos(commentData, responseMutation);",
            '$done((shouldSerializeResponse || responseMutation.modified) ? {body: JSON.stringify(obj)} : {});',
        ):
            self.assertIn(token, source)
        damaged = source.replace(
            "const responseMutation = {modified: false};",
            "const responseMutation = {modified: true};",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_all_route_lazy_serialization(damaged)

    @unittest.skipUnless(NODE, "Node.js is required for Xiaohongshu all-route lazy-serialization tests")
    def test_noop_and_dirty_routes_serialize_only_when_response_changes(self):
        runner = r"""
const fs=require("fs"),vm=require("vm"),source=fs.readFileSync(process.argv[1],"utf8");
const cases=JSON.parse(fs.readFileSync(0,"utf8"));
const results=[];
for(const item of cases){
  const store=new Map(Object.entries(item.store||{}));
  const rawBody=JSON.stringify(item.body);
  let responseObject=null,doneResult;
  const counts={parse:0,stringify:0,responseStringify:0};
  const trackedJSON={
    parse(raw){counts.parse++;const value=JSON.parse(raw);if(raw===rawBody)responseObject=value;return value;},
    stringify(value){counts.stringify++;if(value===responseObject)counts.responseStringify++;return JSON.stringify(value);}
  };
  const context={
    $loon:{},
    $persistentStore:{
      read(key){return store.has(key)?store.get(key):null;},
      write(value,key){store.set(key,value);return true;}
    },
    $request:{url:item.url},$response:{body:rawBody},
    $done(value){doneResult=value;},JSON:trackedJSON,
    console:{log(){},warn(){},error(){}}
  };
  vm.runInNewContext(source,context,{timeout:5000});
  results.push({name:item.name,doneResult,counts,store:Object.fromEntries(store)});
}
process.stdout.write(JSON.stringify(results));
"""
        cases = [
            {"name":"clean_hot_list","url":"https://edith.xiaohongshu.com/api/sns/v1/search/hot_list","body":{"data":{"items":[]}}},
            {"name":"dirty_hot_list","url":"https://edith.xiaohongshu.com/api/sns/v1/search/hot_list","body":{"data":{"items":[{"word":"ad"}]}}},
            {"name":"clean_config","url":"https://edith.xiaohongshu.com/api/sns/v1/system_service/config","body":{"data":{"theme":"dark"}}},
            {"name":"dirty_config","url":"https://edith.xiaohongshu.com/api/sns/v1/system_service/config","body":{"data":{"loading_img":["ad"],"theme":"dark"}}},
            {"name":"clean_banner","url":"https://edith.xiaohongshu.com/api/sns/v1/search/banner_list","body":{"data":{}}},
            {"name":"dirty_banner","url":"https://edith.xiaohongshu.com/api/sns/v1/search/banner_list","body":{"data":{"banner":"ad"}}},
            {"name":"clean_homefeed","url":"https://edith.xiaohongshu.com/api/sns/v1/homefeed","body":{"data":[{"model_type":"note","id":"n1"}]}},
            {"name":"dirty_homefeed","url":"https://edith.xiaohongshu.com/api/sns/v1/homefeed","body":{"data":[{"model_type":"live_v2","id":"ad"},{"model_type":"note","id":"n1"}]}},
            {"name":"clean_comments","url":"https://edith.xiaohongshu.com/api/sns/v1/note/comment/list?cursor=x","body":{"data":{"comments":[{"note_id":"n1","pictures":[]}]}}},
            {"name":"dirty_comments","url":"https://edith.xiaohongshu.com/api/sns/v1/note/comment/list?cursor=x","body":{"data":{"comments":[{"note_id":"n1","red_id":"secret","comment_type":3,"media_source_type":1,"pictures":[{"red_id":"picture"}]}]}}},
            {"name":"clean_imagefeed_cache_side_effect","url":"https://edith.xiaohongshu.com/api/sns/v1/note/imagefeed","body":{"data":[{"note_list":[{"media_save_config":{"disable_save":False,"disable_watermark":True,"disable_weibo_cover":True},"share_info":{"function_entries":[{"type":"video_download"}]},"hash_tag":[],"images_list":[]}]}]}},
        ]
        completed = subprocess.run(
            [NODE, "-e", runner, str(SCRIPT)],
            input=json.dumps(cases), capture_output=True, text=True,
            check=False, timeout=20,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        results = {result["name"]: result for result in json.loads(completed.stdout)}
        for name in ("clean_hot_list","clean_config","clean_banner","clean_homefeed","clean_comments"):
            with self.subTest(name=name):
                self.assertEqual(results[name]["doneResult"], {})
                self.assertEqual(results[name]["counts"]["responseStringify"], 0)
        for name in ("dirty_hot_list","dirty_config","dirty_banner","dirty_homefeed","dirty_comments"):
            with self.subTest(name=name):
                self.assertEqual(results[name]["counts"]["responseStringify"], 1)
                self.assertIn("body", results[name]["doneResult"])
        self.assertEqual(results["dirty_hot_list"]["doneResult"]["body"], '{"data":{"items":[]}}')
        self.assertEqual(results["clean_imagefeed_cache_side_effect"]["doneResult"], {})
        self.assertEqual(results["clean_imagefeed_cache_side_effect"]["counts"]["responseStringify"], 0)
        self.assertEqual(results["clean_imagefeed_cache_side_effect"]["store"]["redBookLivePhoto"], "[]")





class XiaohongshuDuplicateLivePhotoCachePersistenceTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_fails_closed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(DUPLICATE_LIVE_PHOTO_CACHE_PERSISTENCE_MARKER, source)
        self.assertEqual(optimize_duplicate_live_photo_cache_persistence(source), source)
        self.assertEqual(optimize_source(source), source)
        damaged_helper = source.replace("return modified;", "return existing;", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_duplicate_live_photo_cache_persistence(damaged_helper)
        damaged_route = source.replace("if (shouldPersistCache) {", "if (true) {", 1)
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_duplicate_live_photo_cache_persistence(damaged_route)

    @unittest.skipUnless(NODE, "Node.js required for duplicate live-photo cache persistence tests")
    def test_repeated_page_skips_stringify_and_persistent_store_write(self):
        video_info = json.dumps({"stream": {"h265": [
            {"master_url": "https://video.example/one.mp4"}
        ]}})
        cache = {
            "noteId": "note-1",
            "livePhotos": [{"videId": "video-1", "videoUrl": "https://video.example/one.mp4"}],
        }
        body = {"data": {"comments": [{
            "note_id": "note-1",
            "pictures": [{"video_id": "video-1", "video_info": video_info}],
        }]}}
        result = RStoreXiaohongshuRuntimeTests().run_script(
            "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor=repeated",
            body,
            store={"xiaohongshu.comments.rsp": json.dumps(cache)},
        )
        self.assertEqual(result["doneResult"], {})
        self.assertEqual(result["parseCount"], 3)
        self.assertEqual(result["stringifyCount"], 0)
        self.assertEqual(result["storeWriteCount"], 0)
        self.assertEqual(
            json.loads(result["store"]["xiaohongshu.comments.rsp"]),
            cache,
        )

    @unittest.skipUnless(NODE, "Node.js required for duplicate live-photo cache persistence tests")
    def test_new_live_photo_and_legacy_duplicate_cleanup_are_persisted(self):
        video_info_one = json.dumps({"stream": {"h265": [
            {"master_url": "https://video.example/one.mp4"}
        ]}})
        video_info_two = json.dumps({"stream": {"h265": [
            {"master_url": "https://video.example/two.mp4"}
        ]}})
        base_url = "https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?cursor="
        original = {"noteId": "note-1", "livePhotos": [
            {"videId": "video-1", "videoUrl": "https://video.example/one.mp4"}
        ]}
        new_photo = RStoreXiaohongshuRuntimeTests().run_script(
            base_url + "new",
            {"data": {"comments": [{"note_id": "note-1", "pictures": [
                {"video_id": "video-2", "video_info": video_info_two}
            ]}]}},
            store={"xiaohongshu.comments.rsp": json.dumps(original)},
        )
        self.assertEqual(new_photo["doneResult"], {})
        self.assertEqual(new_photo["stringifyCount"], 1)
        self.assertEqual(new_photo["storeWriteCount"], 1)
        self.assertEqual(
            [item["videId"] for item in json.loads(new_photo["store"]["xiaohongshu.comments.rsp"])["livePhotos"]],
            ["video-1", "video-2"],
        )

        duplicate_cache = {"noteId": "note-1", "livePhotos": [
            {"videId": "video-1", "videoUrl": "https://video.example/one.mp4"},
            {"videId": "video-1", "videoUrl": "https://video.example/one.mp4"},
        ]}
        normalized = RStoreXiaohongshuRuntimeTests().run_script(
            base_url + "normalize",
            {"data": {"comments": [{"note_id": "note-1", "pictures": [
                {"video_id": "video-1", "video_info": video_info_one}
            ]}]}},
            store={"xiaohongshu.comments.rsp": json.dumps(duplicate_cache)},
        )
        self.assertEqual(normalized["doneResult"], {})
        self.assertEqual(normalized["stringifyCount"], 1)
        self.assertEqual(normalized["storeWriteCount"], 1)
        final_cache = json.loads(normalized["store"]["xiaohongshu.comments.rsp"])
        self.assertEqual([item["videId"] for item in final_cache["livePhotos"]], ["video-1"])


if __name__ == "__main__":
    unittest.main()
