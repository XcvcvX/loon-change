import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tools.optimize_bilibili import PROFILE_REGEX_MARKER, optimize_source

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "scripts" / "bilibili" / "bilibili-json.js"
NODE = shutil.which("node")


class BilibiliProfileRegexCacheTests(unittest.TestCase):
    def test_optimizer_is_idempotent_and_regexes_are_outside_item_loop(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn(PROFILE_REGEX_MARKER, source)
        self.assertEqual(optimize_source(source), source)
        dispatch = source.split("// loon-change: Bilibili hot-loop scalar membership v1", 1)[1]
        story = dispatch.split('url.includes("/account/mine?")', 1)[1].split(
            'url.includes("/account/mine/ipad")', 1
        )[0]
        self.assertNotIn("/user_center\\/feedback/g.test", story)
        self.assertNotIn("/user_center\\/setting/g.test", story)
        self.assertIn("USER_CENTER_FEEDBACK_URI_RE.test(i?.uri)", story)
        self.assertIn("USER_CENTER_SETTING_URI_RE.test(i?.uri)", story)

    @unittest.skipUnless(NODE, "Node.js is required for Bilibili runtime tests")
    def test_profile_keeps_feedback_and_settings_links_in_original_order(self):
        runner = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
let result;
const context = {
  $request: {url: input.url},
  $response: {body: JSON.stringify(input.body)},
  $done(value) { result = value; },
  console: {log() {}, warn() {}, error() {}}
};
vm.runInNewContext(source, context, {timeout: 5000});
if (!result || typeof result.body !== "string") throw new Error("expected changed response body");
process.stdout.write(result.body);
"""
        body = {"data": {"sections_v2": [{
            "style": 1,
            "title": "更多服务",
            "items": [
                {"uri": "user_center/feedback"},
                {"uri": "other/entry"},
                {"uri": "user_center/setting"},
                {"uri": "prefix/user_center/feedback/suffix"},
                {"uri": "prefix/user_center/setting/suffix"},
            ],
        }]}}
        completed = subprocess.run(
            [NODE, "-e", runner, str(SOURCE)],
            input=json.dumps({
                "url": "https://app.bilibili.com/x/v2/account/mine?build=1",
                "body": body,
            }),
            capture_output=True, text=True, check=True, timeout=10,
        )
        output = json.loads(completed.stdout)
        self.assertEqual(
            [item["uri"] for item in output["data"]["sections_v2"][0]["items"]],
            [
                "user_center/feedback",
                "user_center/setting",
                "prefix/user_center/feedback/suffix",
                "prefix/user_center/setting/suffix",
            ],
        )


if __name__ == "__main__":
    unittest.main()
