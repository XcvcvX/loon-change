#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gate BaiduMap embedded dependencies before target-signature scanning and cache segment offsets."""
import argparse
from pathlib import Path

MARKER = "// loon-change: Baidu protobuf target segment offset cache v1"
OLD = "  const name = messageHead.name;\n  const targetDataLength = messageHead.length;"
NEW = OLD + "\n  " + MARKER + "\n  const targetDataOffset = messageHead.offset;"


REBUILD_MARKER = "// loon-change: Baidu protobuf segment rebuild without chunks v1"
REBUILD_OLD_START = "  const chunks = [];\n  let sourceCursor = 0;\n  let outputLength = 0;"
REBUILD_OLD_END = "  const beginOffset = 4;"
REBUILD_NEW = """  // loon-change: Baidu protobuf segment rebuild without chunks v1
  let sourceCursor = 0;
  let outputLength = 0;
  const segmentsLength = segments.length;
  // First pass computes final offsets and validates replacements without allocating chunk views.
  for (let i = 0; i < segmentsLength; i++) {
    const segment = segments[i];
    if (segment.offset < sourceCursor) {
      throw new Error("BaiduMap segments overlap");
    }
    outputLength += segment.offset - sourceCursor;
    const replacement = replacements[segment.index];
    if (replacement !== undefined && replacement !== null && !(replacement instanceof Uint8Array)) {
      throw new Error("BaiduMap replacement segment must be Uint8Array");
    }
    const replacementLength = replacement === undefined || replacement === null
      ? segment.length
      : replacement.byteLength;
    segment.header.offset = outputLength;
    segment.header.length = replacementLength;
    outputLength += replacementLength;
    sourceCursor = segment.offset + segment.length;
  }
  if (sourceCursor < payloadLength) outputLength += payloadLength - sourceCursor;

  // One payload allocation; copy source ranges and replacements directly into their final positions.
  const payload = new Uint8Array(outputLength);
  sourceCursor = 0;
  let payloadWrite = 0;
  for (let i = 0; i < segmentsLength; i++) {
    const segment = segments[i];
    if (segment.offset > sourceCursor) {
      const gapLength = segment.offset - sourceCursor;
      payload.set(binaryBody.subarray(
        dataBeginOffset + sourceCursor,
        dataBeginOffset + segment.offset
      ), payloadWrite);
      payloadWrite += gapLength;
    }
    const replacement = replacements[segment.index];
    const part = replacement === undefined || replacement === null
      ? binaryBody.subarray(
          dataBeginOffset + segment.offset,
          dataBeginOffset + segment.offset + segment.length
        )
      : replacement;
    payload.set(part, payloadWrite);
    payloadWrite += part.byteLength;
    sourceCursor = segment.offset + segment.length;
  }
  if (sourceCursor < payloadLength) {
    payload.set(binaryBody.subarray(dataBeginOffset + sourceCursor), payloadWrite);
  }

"""
def optimize_segment_rebuild_without_chunks(source: str) -> str:
    start = source.find("function assembleBaiduResponseSegments(")
    if start < 0:
        return source
    end = source.index("\n}\n", start) + 2
    helper = source[start:end]
    if REBUILD_MARKER in helper:
        if helper.count(REBUILD_MARKER) != 1 or "const chunks = [];" in helper or "chunks.push(" in helper:
            raise ValueError("BaiduMap chunk-free rebuild marker/structure drift")
        for required in ("const payload = new Uint8Array(outputLength);", "payload.set(part, payloadWrite);", "const segmentsLength = segments.length;"):
            if required not in helper:
                raise ValueError("BaiduMap chunk-free rebuild structure drift")
        return source
    if helper.count(REBUILD_OLD_START) != 1 or helper.count(REBUILD_OLD_END) != 1:
        raise ValueError("BaiduMap segment rebuild anchor drift; refusing optimization")
    left = helper.index(REBUILD_OLD_START)
    right = helper.index(REBUILD_OLD_END, left)
    helper = helper[:left] + REBUILD_NEW + helper[right:]
    if "const chunks = [];" in helper or "chunks.push(" in helper:
        raise ValueError("BaiduMap chunk-free rebuild postcondition failed")
    return source[:start] + helper + source[end:]



LAZY_SCHEMA_MARKER = "// loon-change: Baidu protobuf lazy schema preflight v1"
LAZY_SCHEMA_ROOT_LINE = "baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);"
LAZY_SCHEMA_PREFIX_ANCHOR = "const prefixLength = new DataView(binaryBody.buffer, binaryBody.byteOffset, beginOffset).getInt32(0);"

def optimize_lazy_schema_preflight(source: str) -> str:
    if LAZY_SCHEMA_MARKER in source:
        if (source.count(LAZY_SCHEMA_MARKER) != 1
                or source.count(LAZY_SCHEMA_ROOT_LINE) != 1
                or source.count("let baiduMapRoot;") != 1
                or source.index("if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength))")
                   > source.index(LAZY_SCHEMA_ROOT_LINE)
                or source.index(LAZY_SCHEMA_ROOT_LINE) > source.index(LAZY_SCHEMA_PREFIX_ANCHOR)
                or source.index(LAZY_SCHEMA_ROOT_LINE) < source.index("const binaryBody = responseBytes instanceof Uint8Array")
                or not source.rstrip().endswith("}")):
            raise ValueError("BaiduMap lazy schema preflight marker/structure drift")
        return source
    old_root = "const baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);"
    if source.count(old_root) != 1 or source.count(LAZY_SCHEMA_PREFIX_ANCHOR) != 1:
        raise ValueError("BaiduMap schema initialization anchors changed; refusing lazy initialization")
    source = source.replace(old_root, "let baiduMapRoot;", 1)
    preflight = """// loon-change: Baidu protobuf lazy schema preflight v1
if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength)) {
  $done({});
} else {
  baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);
"""
    source = source.replace(LAZY_SCHEMA_PREFIX_ANCHOR, preflight + LAZY_SCHEMA_PREFIX_ANCHOR, 1)
    return source.rstrip() + "\n}\n"



EARLY_BINARY_GATE_MARKER = "// loon-change: Baidu protobuf dependency early binary signature gate v1"
RESPONSE_BYTES_BLOCK = """const isQuanX = typeof $task != "undefined";
const responseBytes = isQuanX ? $response.bodyBytes : $response.body;
const binaryBody = responseBytes instanceof Uint8Array
  ? responseBytes
  : new Uint8Array(responseBytes);

"""
SCHEMA_ROOT_MARKER = "// loon-change: Baidu protobuf lazy schema preflight v1"
SCHEMA_PREFIX_ANCHOR = "const prefixLength = new DataView(binaryBody.buffer, binaryBody.byteOffset, beginOffset).getInt32(0);"


def optimize_early_binary_gate(source: str) -> str:
    """Run the cheap raw-signature gate before evaluating embedded protobuf/MD5 modules."""
    dependency_anchor = "let protobuf;"
    scanner_marker = "// loon-change: Baidu protobuf raw-signature Ads preflight v2"
    scanner_function = "function hasBaiduTargetAds("
    preflight = "if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength))"
    root_line = "baiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);"

    def validate(result: str) -> str:
        dep = result.find(dependency_anchor)
        scan = result.find(scanner_function)
        body = result.find("const binaryBody = responseBytes instanceof Uint8Array")
        gate = result.find(preflight)
        root = result.find(root_line)
        required = (
            EARLY_BINARY_GATE_MARKER,
            SCHEMA_ROOT_MARKER,
            scanner_marker,
            "const responseBytes = isQuanX ? $response.bodyBytes : $response.body;",
            "if (!responseBytes) {",
            "const binaryBody = responseBytes instanceof Uint8Array",
            "if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength))",
            "let baiduMapRoot;",
            root_line,
        )
        if (result.count(EARLY_BINARY_GATE_MARKER) != 1 or
                any(token not in result for token in required) or
                scan < 0 or dep < 0 or body < 0 or gate < 0 or root < 0 or
                not (scan < body < gate < dep < root) or
                result.count("const responseBytes = isQuanX ? $response.bodyBytes : $response.body;") != 1 or
                result.count("function hasBaiduTargetAds(") != 1 or
                not result.endswith("\\n}\\n}\\n}\\n")):
            raise ValueError("BaiduMap early binary signature gate marker/structure drift")
        if result.find(SCHEMA_ROOT_MARKER) > gate:
            raise ValueError("BaiduMap schema marker is no longer on the pre-dependency gate")
        return result

    if EARLY_BINARY_GATE_MARKER in source:
        return validate(source)

    scan_start = source.find(scanner_marker)
    scan_end = source.find("\\n\\nfunction assembleBaiduResponse(", scan_start)
    if scan_start < 0 or scan_end < 0 or source.count(scanner_marker) != 1:
        raise ValueError("BaiduMap raw signature helper anchor drift; refusing early gate")
    scanner = source[scan_start:scan_end]
    source = source[:scan_start] + source[scan_end + 2:]

    if source.count(RESPONSE_BYTES_BLOCK) != 1:
        raise ValueError("BaiduMap response byte declaration anchor drift")
    response_pos = source.index(RESPONSE_BYTES_BLOCK)
    source = source[:response_pos] + source[response_pos + len(RESPONSE_BYTES_BLOCK):]

    if source.count(dependency_anchor) != 1:
        raise ValueError("BaiduMap embedded dependency anchor drift")
    top_gate = (
        scanner + "\\n\\n"
        + "const isQuanX = typeof $task != \\"undefined\\";\\n"
        + "const responseBytes = isQuanX ? $response.bodyBytes : $response.body;\\n"
        + "if (!responseBytes) {\\n  $done({});\\n} else {\\n"
        + "  const binaryBody = responseBytes instanceof Uint8Array\\n"
        + "    ? responseBytes\\n    : new Uint8Array(responseBytes);\\n"
        + "  " + EARLY_BINARY_GATE_MARKER + "\\n"
        + "  " + SCHEMA_ROOT_MARKER + "\\n"
        + "  if (!hasBaiduTargetAds(binaryBody, 0, binaryBody.byteLength)) {\\n"
        + "    $done({});\\n  } else {\\n"
    )
    source = source.replace(dependency_anchor, top_gate + dependency_anchor, 1)

    root_pos = source.find("let baiduMapRoot;")
    marker_pos = source.rfind(SCHEMA_ROOT_MARKER, 0, root_pos)
    prefix_pos = source.find(SCHEMA_PREFIX_ANCHOR, root_pos)
    if root_pos < 0 or marker_pos < 0 or prefix_pos < 0:
        raise ValueError("BaiduMap lazy schema preflight block drift")
    legacy_gate = source[marker_pos:prefix_pos]
    if preflight not in legacy_gate or root_line not in legacy_gate:
        raise ValueError("BaiduMap lazy schema preflight structure drift")
    source = (
        source[:marker_pos]
        + "let baiduMapRoot;\\nbaiduMapRoot = protobuf.Root.fromJSON(baiduMapJson);\\n"
        + source[prefix_pos:]
    )

    source = source.rstrip()
    if not source.endswith("\\n}\\n}"):
        raise ValueError("BaiduMap response gate closing brace anchor drift")
    source = source[:-1] + "}\\n}\\n"
    return validate(source)

def optimize_source(source: str) -> str:
    source = optimize_lazy_schema_preflight(source)
    source = optimize_early_binary_gate(source)
    if MARKER in source:
        if source.count(MARKER) != 1 or source.count("const targetDataOffset = messageHead.offset;") != 1:
            raise ValueError("BaiduMap target segment offset cache marker/structure drift")
        start = source.index("// loon-change: Baidu protobuf target-only byte views v1")
        end = source.index("\n}\n\nif(invalidSegmentLayout || !adsFound", start)
        loop = source[start:end]
        if "messageHead.offset" in loop.replace("const targetDataOffset = messageHead.offset;", ""):
            raise ValueError("BaiduMap repeated target segment offset reads remain")
        if "targetDataOffset > binaryBody.byteLength - dataBeginOffset" not in loop:
            raise ValueError("BaiduMap cached target segment offset is not used for bounds checks")
        return optimize_segment_rebuild_without_chunks(source)
    if source.count(OLD) != 1:
        raise ValueError("BaiduMap header scan anchor drift; refusing optimization")
    source = source.replace(OLD, NEW, 1)
    start = source.index("// loon-change: Baidu protobuf target-only byte views v1")
    end = source.index("\n}\n\nif(invalidSegmentLayout || !adsFound", start)
    loop = source[start:end].replace("messageHead.offset", "targetDataOffset")
    loop = loop.replace("const targetDataOffset = targetDataOffset;", "const targetDataOffset = messageHead.offset;", 1)
    source = source[:start] + loop + source[end:]
    return optimize_source(source)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    path = Path(args.source)
    path.write_text(optimize_source(path.read_text(encoding="utf-8")), encoding="utf-8")
    print("BaiduMap early signature gate and target segment offset cache applied")


if __name__ == "__main__":
    main()
