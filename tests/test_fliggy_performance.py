import base64
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "fliggy" / "Fliggy.js"
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is required for the Fliggy runtime regression tests")
class FliggyResponseSerializationTests(unittest.TestCase):
    def run_script(self, url, body):
        harness = r"""
const fs = require("fs");
const vm = require("vm");
const input = JSON.parse(process.argv[2]);
let output;
let stringifyCalls = 0;
const jsonShim = {
  parse: JSON.parse,
  stringify(value) {
    stringifyCalls++;
    return JSON.stringify(value);
  }
};
const sandbox = {
  $request: { url: input.url },
  $response: { body: input.body },
  $done(value) { output = value; },
  JSON: jsonShim
};
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), sandbox, { timeout: 1000 });
process.stdout.write(JSON.stringify({ output: output || {}, stringifyCalls }));
"""
        payload = json.dumps({
            "url": url,
            "body": json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        }, ensure_ascii=False)
        completed = subprocess.run(
            [NODE, "-e", harness, str(SOURCE), payload],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return json.loads(completed.stdout)

    @staticmethod
    def decoded_body(result):
        encoded = result["output"].get("body")
        if not encoded:
            raise AssertionError("expected a rewritten response body")
        return json.loads(base64.b64decode(encoded).decode("utf-8"))

    def test_empty_badge_list_skips_response_serialization(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.badge.query/1.0",
            {"data": {"badgeDTOList": []}},
        )
        self.assertEqual(result["output"], {})
        self.assertEqual(result["stringifyCalls"], 0)

    def test_nonempty_badge_list_is_cleared_and_serialized_once(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.badge.query/1.0",
            {"data": {"badgeDTOList": [{"id": "badge"}]}},
        )
        self.assertEqual(self.decoded_body(result), {"data": {"badgeDTOList": []}})
        self.assertEqual(result["stringifyCalls"], 1)

    def test_empty_hotword_list_skips_response_serialization(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.search.hotword.rax/1.0",
            {"data": []},
        )
        self.assertEqual(result["output"], {})
        self.assertEqual(result["stringifyCalls"], 0)

    def test_hotword_payload_is_still_cleared(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.trip.search.hotword.rax/1.0",
            {"data": [{"word": "热门"}]},
        )
        self.assertEqual(self.decoded_body(result), {"data": []})
        self.assertEqual(result["stringifyCalls"], 1)

    def test_thirdscreen_route_reports_actual_title_removal(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.traveldetail.ultron.detail.thirdscreen.get/1.0",
            {"data": {"modules": [{"title": "看了又看"}, {"title": "酒店信息"}]}},
        )
        self.assertEqual(
            self.decoded_body(result),
            {"data": {"modules": [{"title": "酒店信息"}]}},
        )
        self.assertEqual(result["stringifyCalls"], 1)

    def test_thirdscreen_route_without_target_title_keeps_original_body(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.traveldetail.ultron.detail.thirdscreen.get/1.0",
            {"data": {"modules": [{"title": "酒店信息"}]}},
        )
        self.assertEqual(result["output"], {})
        self.assertEqual(result["stringifyCalls"], 0)

    def test_dsl_noop_skips_final_response_serialization(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.ssif.pattern.home/1.0",
            {"data": {"data": {"normal": {"title": "常规模块"}}}},
        )
        self.assertEqual(result["output"], {})
        # The candidate module is inspected once; the full response is not re-serialized.
        self.assertEqual(result["stringifyCalls"], 1)

    def test_dsl_cleanup_still_updates_modules_and_hierarchy(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.ssif.pattern.home/1.0",
            {
                "data": {
                    "data": {
                        "guess_you_like_1": {"id": "g"},
                        "ordinary": {"title": "猜你喜欢"},
                    },
                    "hierarchy": {"structure": {"home": ["guess_you_like_1", "ordinary", "keep"]}},
                    "dataSourceResult": {"source": {"title": "特价酒店"}},
                }
            },
        )
        actual = self.decoded_body(result)
        self.assertEqual(actual["data"]["data"], {})
        self.assertEqual(actual["data"]["hierarchy"]["structure"]["home"], ["keep"])
        self.assertEqual(actual["data"]["dataSourceResult"], {})

    def test_splash_strategy_payload_remains_rewritten(self):
        result = self.run_script(
            "https://acs.m.taobao.com/gw/mtop.fliggy.crm.screen.availablesplashstrategies/1.0",
            {"data": {"ctx": {"strategyMessages": [{"id": "ad"}]}}, "ret": []},
        )
        self.assertEqual(
            self.decoded_body(result),
            {"data": {"ctx": {"strategyMessages": []}}, "ret": ["SUCCESS::调用成功"]},
        )
        self.assertEqual(result["stringifyCalls"], 1)


if __name__ == "__main__":
    unittest.main()
