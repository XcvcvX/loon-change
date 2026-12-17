import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from optimize_baidumap import (
    EARLY_BINARY_GATE_MARKER, MARKER, REBUILD_MARKER,
    optimize_early_binary_gate, optimize_segment_rebuild_without_chunks, optimize_source,
)


class BaiduMapOffsetOptimizerTests(unittest.TestCase):
    def test_checked_in_runtime_is_idempotent(self):
        source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")
        self.assertEqual(optimize_source(source), source)

    def test_early_binary_gate_moves_signature_scan_before_dependencies(self):
        legacy = """// loon-change: Baidu protobuf raw-signature Ads preflight v3
// loon-change: BaiduMap launch-ad signature scan v2
function hasBaiduTargetAds(buffer, start, length) { return false; }

function assembleBaiduResponse() {}
let protobuf;
const isQuanX = typeof $task != "undefined";
const responseBytes = isQuanX ? $response.bodyBytes : $response.body;
const binaryBody = responseBytes instanceof Uint8Array
  ? responseBytes
  : new Uint8Array(responseBytes);

const beginOffset = 4;
// loon-change: Baidu protobuf lazy schema preflight v1
let baiduMapRoot;
if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength)) {
  $done({});
} else {
  baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);
const prefixLength = new DataView(binaryBody.buffer, binaryBody.byteOffset, beginOffset).getInt32(0);
if (invalidSegmentLayout) $done({});
}
}"""
        result = optimize_early_binary_gate(legacy)
        dependency = result.index("let protobuf;")
        self.assertLess(result.index("function hasBaiduTargetAds("), dependency)
        self.assertLess(result.index("const binaryBody = responseBytes instanceof Uint8Array"), dependency)
        self.assertLess(result.index("if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength))"), dependency)
        self.assertIn(EARLY_BINARY_GATE_MARKER, result)
        self.assertEqual(result.count("const responseBytes = isQuanX ? $response.bodyBytes : $response.body;"), 1)
        self.assertEqual(optimize_early_binary_gate(result), result)

    def test_early_binary_gate_fails_closed_when_dependency_order_drifts(self):
        source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")
        self.assertEqual(optimize_early_binary_gate(source), source)
        damaged = source.replace(
            "const binaryBody = responseBytes instanceof Uint8Array",
            "const binaryBody = responseBytes",
            1,
        )
        with self.assertRaisesRegex(ValueError, "early binary signature gate marker/structure drift"):
            optimize_early_binary_gate(damaged)

    def test_legacy_header_scan_is_rewritten_once(self):
        source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")
        start = source.index("// loon-change: Baidu protobuf target-only byte views v1")
        guard = source.index("if(invalidSegmentLayout || !adsFound", start)
        end = source.rfind("\n}", start, guard)
        self.assertGreaterEqual(end, start)
        loop = source[start:end]
        loop = loop.replace(
            "  // loon-change: Baidu protobuf target segment offset cache v1\n"
            "  const targetDataOffset = messageHead.offset;\n",
            "",
            1,
        )
        loop = loop.replace("targetDataOffset", "messageHead.offset")
        source = source[:start] + loop + source[end:]
        result = optimize_source(source)
        self.assertEqual(result.count(MARKER), 1)
        self.assertEqual(result.count("const targetDataOffset = messageHead.offset;"), 1)
        self.assertNotIn("messageHead.offset", result.replace("const targetDataOffset = messageHead.offset;", ""))
        self.assertEqual(optimize_source(result), result)

    def test_segment_rebuild_optimizer_is_idempotent_and_fails_closed(self):
        source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")
        self.assertIn(REBUILD_MARKER, source)
        self.assertEqual(optimize_segment_rebuild_without_chunks(source), source)
        damaged = source.replace("const payload = new Uint8Array(outputLength);", "const payload = new Uint8Array(0);", 1)
        with self.assertRaisesRegex(ValueError, "structure drift"):
            optimize_segment_rebuild_without_chunks(damaged)

    def test_drifted_cache_fails_closed(self):
        source = (ROOT / "scripts/baidumap/baidu-map-protobuf.js").read_text(encoding="utf-8")
        damaged = source.replace(
            "const targetDataOffset = messageHead.offset;",
            "const targetDataOffset = messageHead.other_offset;",
            1,
        )
        with self.assertRaisesRegex(ValueError, "marker/structure drift"):
            optimize_source(damaged)


if __name__ == "__main__":
    unittest.main()
