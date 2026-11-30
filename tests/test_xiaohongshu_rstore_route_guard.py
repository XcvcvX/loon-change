import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
SCRIPT = ROOT / "scripts/xiaohongshu/xiaohongshu-rstore.js"
MARKER = "// loon-change: R-Store Xiaohongshu pre-parse supported-route guard v1"


class XiaohongshuRStorePreParseRouteGuardTests(unittest.TestCase):
    def test_supported_route_inventory_is_explicit_and_guard_precedes_parse(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(MARKER, source)
        guard = source.index("const shouldProcess =")
        parse = source.index("let obj = JSON.parse(rsp_body);")
        early_exit = source.index("if (cacheMiss) {")
        self.assertLess(guard, early_exit)
        self.assertLess(early_exit, parse)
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

    @unittest.skipUnless(NODE, "Node.js required for response parse-count tests")
    def run_script(self, url, body, store=None):
        runner = r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync("scripts/xiaohongshu/xiaohongshu-rstore.js", "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const nativeParse = JSON.parse.bind(JSON);
const nativeStringify = JSON.stringify.bind(JSON);
const counts = {parse: 0, stringify: 0, reads: []};
const trackedJSON = {
  parse(value) { counts.parse++; return nativeParse(value); },
  stringify(value) { counts.stringify++; return nativeStringify(value); }
};
const store = new Map(Object.entries(input.store || {}));
let done;
const ctx = {
  JSON: trackedJSON,
  $loon: {},
  $persistentStore: {
    read(key) { counts.reads.push(key); return store.has(key) ? store.get(key) : null; },
    write(value, key) { store.set(key, value); return true; }
  },
  $request: {url: input.url},
  $response: {body: input.body},
  $done(value) { done = value; },
  console: {log() {}, warn() {}, error() {}}
};
vm.runInNewContext(source, ctx, {timeout: 5000});
process.stdout.write(nativeStringify({done, counts}));
"""
        payload = {"url": url, "body": json.dumps(body, separators=(",", ":")), "store": store or {}}
        run = subprocess.run(
            [NODE, "-e", runner], input=json.dumps(payload), cwd=ROOT,
            capture_output=True, text=True, check=False, timeout=10
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    @unittest.skipUnless(NODE, "Node.js required for response parse-count tests")
    def test_unrelated_response_skips_json_parse_and_stringify(self):
        original = {"data": {"large": [{"id": index} for index in range(100)]}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/user/profile",
            original
        )
        self.assertEqual(result["done"], {})
        self.assertEqual(result["counts"]["parse"], 0)
        self.assertEqual(result["counts"]["stringify"], 0)
        self.assertEqual(result["counts"]["reads"], [])

    @unittest.skipUnless(NODE, "Node.js required for response parse-count tests")
    def test_supported_route_still_parses_and_applies_existing_rewrite(self):
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/search/hot_list",
            {"data": {"items": [{"word": "one"}, {"word": "two"}]}}
        )
        self.assertEqual(result["counts"]["parse"], 1)
        self.assertEqual(result["counts"]["stringify"], 1)
        self.assertEqual(json.loads(result["done"]["body"]), {"data": {"items": []}})

    @unittest.skipUnless(NODE, "Node.js required for response parse-count tests")
    def test_live_photo_cache_miss_still_returns_original_body_without_parse(self):
        original = {"code": 0, "data": {"datas": [{"file_id": "x"}]}}
        result = self.run_script(
            "https://edith.xiaohongshu.com/api/sns/v1/note/live_photo/save",
            original
        )
        self.assertEqual(result["counts"]["parse"], 0)
        self.assertEqual(result["counts"]["stringify"], 0)
        self.assertEqual(result["counts"]["reads"], ["redBookLivePhoto"])
        self.assertEqual(json.loads(result["done"]["body"]), original)


if __name__ == "__main__":
    unittest.main()
