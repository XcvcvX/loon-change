#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract only Spotify ad-blocking rules/scripts from the pinned upstream Loon plugin."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

UPSTREAM = "devchristian1337/loon-plugins"
UPSTREAM_PLUGIN_PATH = "Plugins/Spotify.lpx"
UPSTREAM_SCRIPT_PATHS = {
    "spot-gabo.js": "Scripts/Spotify/spot-gabo.js",
    "spot-NoSearchAd.js": "Scripts/Spotify/spot-NoSearchAd.js",
    "spot-NoHomeAd.js": "Scripts/Spotify/spot-NoHomeAd.js",
    "spot-NoScrollAd.js": "Scripts/Spotify/spot-NoScrollAd.js",
}
SCRIPT_FILES = {
    "spot-gabo.js": "Spotify gabo",
    "spot-NoSearchAd.js": "Spotify search ads",
    "spot-NoHomeAd.js": "Spotify home ads",
    "spot-NoScrollAd.js": "Spotify scroll ads",
}
AD_REWRITE = re.compile(r"(?:ads|ad-logic)\\?/|ad-on-app-open")
MITM_HOSTS = ("spclient.wg.spotify.com", "*spclient.spotify.com")


def sections(text):
    result = {}
    current = None
    for line in text.splitlines():
        match = re.match(r"^\[([^\]]+)\]\s*$", line.strip())
        if match:
            current = match.group(1).lower()
            result.setdefault(current, [])
        elif current:
            result[current].append(line)
    return result


def selected_source(source):
    parsed = sections(source)
    rules = [x.strip() for x in parsed.get("rule", [])
             if x.strip() == "DOMAIN,aet.spotify.com,REJECT"]
    rewrites = [re.sub(r"\|premium-marketing\\?/upsellOffer", "", x.strip())
                for x in parsed.get("rewrite", [])
                if x.strip() and not x.lstrip().startswith("#")
                and AD_REWRITE.search(x) and re.search(r"\breject\b", x)]
    scripts = {}
    for filename, tag in SCRIPT_FILES.items():
        matches = [x.strip() for x in parsed.get("script", [])
                   if x.strip() and tag.lower() in x.lower()]
        if len(matches) != 1:
            raise ValueError(f"上游脚本规则 {tag!r} 应恰好 1 条，实际 {len(matches)}")
        scripts[filename] = matches[0]
    if not rules:
        raise ValueError("上游未找到预期的 Spotify 广告跟踪域名规则")
    if not rewrites:
        raise ValueError("上游未找到预期的 Spotify 广告投放接口规则")
    return rules, rewrites, scripts


def insert_section(plugin, section, additions):
    lines = plugin.splitlines()
    header = f"[{section}]"
    starts = [i for i, line in enumerate(lines) if line.strip().lower() == header.lower()]
    if len(starts) != 1:
        raise ValueError(f"目标插件必须且只能有一个 {header} 区段，实际 {len(starts)}")
    start = starts[0] + 1
    end = next((i for i in range(start, len(lines)) if re.match(r"^\s*\[[^\]]+\]\s*$", lines[i])), len(lines))
    current = lines[start:end]
    missing = [x for x in additions if x not in current]
    if missing:
        while current and not current[-1].strip():
            current.pop()
        current.extend(["", "# Spotify ad-block rules; generated from upstream by integrate_spotify.py"])
        current.extend(missing)
        lines[start:end] = current
    return "\n".join(lines).rstrip() + "\n"


def replace_rstore_spotify_rules(plugin, independent_entries=()):
    """Replace R-Store Spotify entries with the independent Spotify plugin's entries."""
    output = []
    section = None
    removed = 0
    independent_entries = set(independent_entries)
    has_independent_entries = any(line in independent_entries for line in plugin.splitlines())
    for line in plugin.splitlines():
        header = re.match(r"^\s*\[([^\]]+)\]\s*$", line)
        if header:
            section = header.group(1).strip().lower()
            output.append(line)
            continue
        if section in {"rule", "rewrite", "script"}:
            if (line.strip() == "# Spotify ad-block rules; generated from upstream by integrate_spotify.py"
                    and not has_independent_entries):
                continue
            if not line.lstrip().startswith("#") and line not in independent_entries:
                lower = line.lower()
                if "spotify.com" in lower or r"spotify\.com" in lower or "spotify.js" in lower:
                    removed += 1
                    continue
        if section == "mitm" and line.strip().lower().startswith("hostname"):
            prefix, values = line.split("=", 1)
            hosts = [host.strip() for host in values.split(",") if host.strip()]
            kept_hosts = [host for host in hosts if "spotify.com" not in host.lower()]
            removed += len(hosts) - len(kept_hosts)
            line = prefix + "= " + ", ".join(kept_hosts)
        output.append(line)
    return "\n".join(output).rstrip() + "\n", removed


HOME_FAST_PATH_MARKER = "// loon-change: Spotify Home protobuf no-ad allocation fast path v1"
VARINT_MULTIPLIER_MARKER = "// loon-change: Spotify varint base-128 multiplier v1"


def optimize_spotify_varint_multiplier(source):
    start = source.find("function readVarint(buf, pos) {")
    end = source.find("\n}", start)
    if start < 0 or end < 0:
        raise ValueError("Spotify varint helper anchor changed; refusing multiplier optimization")
    end += 2
    function = source[start:end]
    if VARINT_MULTIPLIER_MARKER in function:
        if (function.count(VARINT_MULTIPLIER_MARKER) != 1
                or "let multiplier = 1;" not in function
                or "multiplier *= 128;" not in function
                or "Math.pow(2, shift)" in function
                or "let shift = 0;" in function
                or "shift += 7;" in function):
            raise ValueError("Spotify varint multiplier marker/structure drift")
        return source
    required = (
        "  let shift = 0;",
        "    value += (byte & 0x7f) * Math.pow(2, shift);",
        "    shift += 7;",
    )
    if any(function.count(token) != 1 for token in required):
        raise ValueError("Spotify varint shift-based helper drift; refusing multiplier optimization")
    function = function.replace(
        "  let shift = 0;",
        "  " + VARINT_MULTIPLIER_MARKER + "\n  let multiplier = 1;",
        1,
    )
    function = function.replace(
        "    value += (byte & 0x7f) * Math.pow(2, shift);",
        "    value += (byte & 0x7f) * multiplier;",
        1,
    )
    function = function.replace("    shift += 7;", "    multiplier *= 128;", 1)
    if "Math.pow(2, shift)" in function or "shift += 7;" in function:
        raise ValueError("Spotify varint multiplier postcondition failed")
    return source[:start] + function + source[end:]


HOME_VARINT_MARKER = "// loon-change: Spotify Home scalar varint cursor v1"

HOME_FAST_PATH = """// loon-change: Spotify Home protobuf no-ad allocation fast path v1
// Inspect section ranges directly. The common no-ad path creates no kept-array,
// per-section subarray views, or section metadata objects.
function isAdSection(body, start, end, podcastRecs) {
  let r = readVarint(body, start);
  if (r.value !== 0x0a) return false;
  r = readVarint(body, r.pos);
  const headerEnd = r.pos + r.value;
  const limit = Math.min(headerEnd, end);

  // loon-change: Spotify Home byte-level section-name classifier v1
  // Match the suffix directly in the protobuf header. Normal sections avoid
  // allocating a JavaScript string; decode only when an ad is confirmed.
  let lastPipe = -1;
  for (let i = r.pos; i < limit; i++) {
    if (body[i] === 124) lastPipe = i;
  }
  let nameIsAd = false;
  if (lastPipe !== -1) {
    const suffixStart = lastPipe + 1;
    const suffixLength = limit - suffixStart;
    const isBrandAd = suffixLength === 8 &&
      body[suffixStart] === 98 && body[suffixStart + 1] === 114 &&
      body[suffixStart + 2] === 97 && body[suffixStart + 3] === 110 &&
      body[suffixStart + 4] === 100 && body[suffixStart + 5] === 45 &&
      body[suffixStart + 6] === 97 && body[suffixStart + 7] === 100;
    const isHpto = suffixLength === 4 &&
      body[suffixStart] === 104 && body[suffixStart + 1] === 112 &&
      body[suffixStart + 2] === 116 && body[suffixStart + 3] === 111;
    let isGenericAd = suffixLength >= 3 &&
      body[limit - 3] === 45 && body[limit - 2] === 97 && body[limit - 1] === 100;
    if (isGenericAd) {
      for (let i = suffixStart; i < limit - 3; i++) {
        const byte = body[i];
        if (!((byte >= 97 && byte <= 122) ||
              (byte >= 48 && byte <= 57) || byte === 45)) {
          isGenericAd = false;
          break;
        }
      }
    }
    nameIsAd = isBrandAd || isHpto || isGenericAd;
    // Upstream hide_podcast_recs: suffix "podcast-recs" optionally followed by
    // more name characters (upstream PODCAST_RECS_NAME pattern).
    if (podcastRecs && !nameIsAd && suffixLength >= 12 &&
        body[suffixStart] === 112 && body[suffixStart + 1] === 111 &&
        body[suffixStart + 2] === 100 && body[suffixStart + 3] === 99 &&
        body[suffixStart + 4] === 97 && body[suffixStart + 5] === 115 &&
        body[suffixStart + 6] === 116 && body[suffixStart + 7] === 45 &&
        body[suffixStart + 8] === 114 && body[suffixStart + 9] === 101 &&
        body[suffixStart + 10] === 99 && body[suffixStart + 11] === 115) {
      return "\0podcast";
    }
  }

  let contentField = -1;
  if (headerEnd < end) {
    const key = readVarint(body, headerEnd);
    contentField = Math.floor(key.value / 8);
  }
  if (nameIsAd || AD_FIELDS.has(contentField)) {
    let name = "";
    for (let i = r.pos; i < limit; i++) name += String.fromCharCode(body[i]);
    return name;
  }
  return false;
}

function stripSections(body, podcastRecs) {
  let r = readVarint(body, 0);
  if (r.value !== 0x0a) return null;
  r = readVarint(body, r.pos);
  const listStart = r.pos;
  const listEnd = listStart + r.value;
  if (listEnd > body.length) return null;

  // Validate and classify once. The common no-ad path allocates no range list.
  let removedRanges = null;
  let removed = 0;
  let hidden = 0;
  let keptLength = 0;
  let pos = listStart;
  while (pos < listEnd) {
    const itemStart = pos;
    const key = readVarint(body, pos);
    if ((key.value & 7) !== 2) return null;
    const len = readVarint(body, key.pos);
    const dataStart = len.pos;
    const itemEnd = dataStart + len.value;
    if (itemEnd > listEnd) return null;
    if (key.value === 0x0a) {
      const adName = isAdSection(body, dataStart, itemEnd, podcastRecs);
      if (adName !== false) {
        if (removedRanges === null) removedRanges = [];
        removedRanges.push(itemStart, itemEnd);
        if (adName === "\0podcast") {
          hidden++;
        } else {
          removed++;
          console.log(`Spotify Home: removed section ${adName.slice(adName.indexOf("|") + 1)}`);
        }
      } else {
        keptLength += itemEnd - itemStart;
      }
    } else {
      keptLength += itemEnd - itemStart;
    }
    pos = itemEnd;
  }
  if (hidden > 0) console.log(`Spotify Home: hidden ${hidden} podcast recommendation section${hidden === 1 ? "" : "s"}`);
  if (removed === 0 && hidden === 0) return null;

  const prefix = [0x0a].concat(writeVarint(keptLength));
  const tailLength = body.length - listEnd;
  const out = new Uint8Array(prefix.length + keptLength + tailLength);
  out.set(prefix, 0);
  let off = prefix.length;

  // Copy retained ranges from recorded offsets; do not reparse or rematch sections.
  let copyStart = listStart;
  for (let i = 0; i < removedRanges.length; i += 2) {
    const removeStart = removedRanges[i];
    const removeEnd = removedRanges[i + 1];
    if (removeStart > copyStart) {
      out.set(body.subarray(copyStart, removeStart), off);
      off += removeStart - copyStart;
    }
    copyStart = removeEnd;
  }
  if (copyStart < listEnd) {
    out.set(body.subarray(copyStart, listEnd), off);
    off += listEnd - copyStart;
  }
  if (tailLength > 0) out.set(body.subarray(listEnd), off);
  return out;
}
"""


def optimize_spotify_home_varints(source):
    if HOME_VARINT_MARKER in source:
        if source.count(HOME_VARINT_MARKER) != 1 or "return { value, pos }" in source:
            raise ValueError("Spotify Home scalar varint marker/structure drift")
        return optimize_spotify_varint_multiplier(source)
    old_varint = "function readVarint(buf, pos) {\n  let value = 0;\n  let shift = 0;\n  for (;;) {\n    if (pos >= buf.length) throw new Error(\"truncated varint\");\n    const byte = buf[pos++];\n    value += (byte & 0x7f) * Math.pow(2, shift);\n    if ((byte & 0x80) === 0) return { value, pos };\n    shift += 7;\n  }\n}"
    new_varint = "// loon-change: Spotify Home scalar varint cursor v1\nfunction readVarint(buf, pos) {\n  let value = 0;\n  let shift = 0;\n  for (;;) {\n    if (pos >= buf.length) throw new Error(\"truncated varint\");\n    const byte = buf[pos++];\n    value += (byte & 0x7f) * Math.pow(2, shift);\n    if ((byte & 0x80) === 0) {\n      readVarint.pos = pos;\n      return value;\n    }\n    shift += 7;\n  }\n}"
    if source.count(old_varint) != 1:
        raise ValueError("Spotify Home varint helper changed; refusing scalar-cursor optimization")
    source = source.replace(old_varint, new_varint, 1)
    replacements = [
        ("let r = readVarint(body, start);\n  if (r.value !== 0x0a) return false;\n  r = readVarint(body, r.pos);\n  const headerEnd = r.pos + r.value;", "let value = readVarint(body, start);\n  if (value !== 0x0a) return false;\n  let pos = readVarint.pos;\n  value = readVarint(body, pos);\n  pos = readVarint.pos;\n  const headerEnd = pos + value;"),
        ("for (let i = r.pos; i < limit; i++) {", "for (let i = pos; i < limit; i++) {"),
        ("for (let i = r.pos; i < limit; i++) name += String.fromCharCode(body[i]);", "for (let i = pos; i < limit; i++) name += String.fromCharCode(body[i]);"),
        ("const key = readVarint(body, headerEnd);\n    contentField = Math.floor(key.value / 8);", "const key = readVarint(body, headerEnd);\n    contentField = Math.floor(key / 8);"),
        ("let r = readVarint(body, 0);\n  if (r.value !== 0x0a) return null;\n  r = readVarint(body, r.pos);\n  const listStart = r.pos;\n  const listEnd = listStart + r.value;", "let value = readVarint(body, 0);\n  if (value !== 0x0a) return null;\n  let pos = readVarint.pos;\n  value = readVarint(body, pos);\n  pos = readVarint.pos;\n  const listStart = pos;\n  const listEnd = listStart + value;"),
        ("  let pos = listStart;", "  pos = listStart;"),
        ("    const key = readVarint(body, pos);\n    if ((key.value & 7) !== 2) return null;\n    const len = readVarint(body, key.pos);\n    const dataStart = len.pos;\n    const itemEnd = dataStart + len.value;", "    const key = readVarint(body, pos);\n    const keyEnd = readVarint.pos;\n    if ((key & 7) !== 2) return null;\n    const len = readVarint(body, keyEnd);\n    const dataStart = readVarint.pos;\n    const itemEnd = dataStart + len;"),
        ("    if (key.value === 0x0a) {", "    if (key === 0x0a) {"),
    ]
    for old, new in replacements:
        if old not in source:
            raise ValueError("Spotify Home varint callsite changed; refusing scalar-cursor optimization")
        source = source.replace(old, new, 1)
    if re.search(r"\b(?:r\.(?:value|pos)|key\.(?:value|pos)|len\.(?:value|pos))\b", source):
        raise ValueError("Spotify Home scalar varint rewrite left object property reads")
    return optimize_spotify_varint_multiplier(source)


def optimize_spotify_home_script(source):
    if HOME_FAST_PATH_MARKER in source:
        if source.count(HOME_FAST_PATH_MARKER) != 1 or "const kept = []" in source:
            raise ValueError("Spotify Home optimized marker/structure drift")
        if (("function isAdSection(body, start, end, podcastRecs)" not in source
                and "function isAdSection(body, start, end)" not in source)
                or ("function stripSections(body, podcastRecs)" not in source
                and "function stripAds(body)" not in source)
                or "// loon-change: Spotify Home byte-level section-name classifier v1" not in source
                or "const suffixLength = limit - suffixStart;" not in source
                or "if (nameIsAd || AD_FIELDS.has(contentField))" not in source
                or "let removedRanges = null;" not in source
                or "for (let i = 0; i < removedRanges.length; i += 2)" not in source
                or "if (key === 0x0a)" not in source):
            raise ValueError("Spotify Home single-classification copy path drift")
        return optimize_spotify_home_varints(source)
    start = source.find("// Reads the header name and the content field number of a section message.")
    end = source.find("\ntry {", start)
    if start < 0 or end < 0 or source.count("function stripSections(body, podcastRecs)") != 1 or "function hidePodcastRecs()" not in source:
        raise ValueError("Spotify Home protobuf parser anchors changed; refusing optimization")
    optimized = source[:start] + HOME_FAST_PATH + source[end:]
    return optimize_spotify_home_varints(optimized)


SEARCH_FAST_PATH_MARKER = "// loon-change: Spotify Search protobuf no-ad allocation preflight v1"
SCROLL_FAST_PATH_MARKER = "// loon-change: Spotify Scroll protobuf no-ad allocation preflight v1"
NESTED_REWRITE_MARKER = "// loon-change: Spotify nested protobuf allocation-light rewrite v2"


NESTED_REWRITE_HELPER = """// loon-change: Spotify nested protobuf allocation-light rewrite v2
// Only materialize byte views when a matching ad field is found. Rebuild each
// ancestor directly into one output buffer; no per-field objects or map/reduce arrays.
function wrap(no, payload) {
  const key = writeVarint(no * 8 + 2);
  const size = writeVarint(payload.length);
  const out = new Uint8Array(key.length + size.length + payload.length);
  let offset = 0;
  for (let i = 0; i < key.length; i++) out[offset++] = key[i];
  for (let i = 0; i < size.length; i++) out[offset++] = size[i];
  out.set(payload, offset);
  return out;
}

function replaceRange(buf, start, end, fieldStart, fieldEnd, replacement) {
  const prefixLength = fieldStart - start;
  const suffixLength = end - fieldEnd;
  const out = new Uint8Array(prefixLength + replacement.length + suffixLength);
  out.set(buf.subarray(start, fieldStart), 0);
  out.set(replacement, prefixLength);
  out.set(buf.subarray(fieldEnd, end), prefixLength + replacement.length);
  return out;
}

// Return the first depth-first matching field with all parent lengths rebuilt.
function renameField(buf, depth, start, end, kind) {
  let pos = start;
  while (pos < end) {
    const fieldStart = pos;
    const key = readVarint(buf, pos);
    const no = Math.floor(key.value / 8);
    const wire = key.value % 8;
    pos = key.pos;
    let payloadStart = -1;
    let payloadEnd = -1;

    if (wire === 0) pos = readVarint(buf, pos).pos;
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else if (wire === 2) {
      const len = readVarint(buf, pos);
      payloadStart = len.pos;
      payloadEnd = len.pos + len.value;
      pos = payloadEnd;
    } else throw new Error("unsupported wire type " + wire);

    if (pos > end) throw new Error("truncated field");
    if (wire !== 2) continue;

    const isTarget = no === AD_FIELD &&
      (kind === "scroll" || payloadEnd - payloadStart > MIN_AD_SIZE);
    if (isTarget) {
      const replacement = wrap(UNKNOWN_FIELD, buf.subarray(payloadStart, payloadEnd));
      return replaceRange(buf, start, end, fieldStart, pos, replacement);
    }

    if (depth < MAX_DEPTH && payloadStart < payloadEnd) {
      // loon-change: Spotify nested protobuf start-tag guard v1
      // Valid protobuf messages cannot start with field number 0 or group wire types.
      // Skip obvious non-message payloads before the recursive scanner can throw.
      const firstByte = buf[payloadStart];
      const firstWire = firstByte & 7;
      if (firstByte !== 0 && firstWire !== 3 && firstWire !== 4 && firstWire !== 6 && firstWire !== 7) {
        let inner = null;
        try {
          inner = renameField(buf, depth + 1, payloadStart, payloadEnd, kind);
        } catch (e) {
          // Non-message strings/bytes are expected; preserve the original payload.
        }
        if (inner) {
          return replaceRange(buf, start, end, fieldStart, pos, wrap(no, inner));
        }
      }
    }
  }
  return null;
}
"""



SEARCH_SECTION_MARKER = "// loon-change: Spotify Search sponsored-section range drop v1"

SEARCH_SECTION_HELPER = """// loon-change: Spotify Search sponsored-section range drop v1
// Range-scan equivalent of upstream dropSponsoredSections: sections carrying
// ad tracking URLs are dropped without parseFields/concat allocations.
function containsRange(buf, start, end, needle) {
  const last = end - needle.length;
  for (let i = start; i <= last; i++) {
    let j = 0;
    while (j < needle.length && buf[i + j] === needle[j]) j++;
    if (j === needle.length) return true;
  }
  return false;
}

function dropSponsoredSections(buf) {
  let pos = 0;
  let listStart = -1;
  let listEnd = -1;
  let listFieldStart = -1;
  let listFieldEnd = -1;
  while (pos < buf.length) {
    const fieldStart = pos;
    const key = readVarint(buf, pos);
    const no = Math.floor(key.value / 8);
    const wire = key.value % 8;
    pos = key.pos;
    let payloadStart = -1;
    let payloadEnd = -1;
    if (wire === 0) pos = readVarint(buf, pos).pos;
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else if (wire === 2) {
      const len = readVarint(buf, pos);
      payloadStart = len.pos;
      payloadEnd = len.pos + len.value;
      pos = payloadEnd;
    } else throw new Error("unsupported wire type " + wire);
    if (pos > buf.length) throw new Error("truncated field");
    if (listStart < 0 && no === 1 && wire === 2) {
      listStart = payloadStart;
      listEnd = payloadEnd;
      listFieldStart = fieldStart;
      listFieldEnd = pos;
    }
  }
  if (listStart < 0) return null;

  let removedRanges = null;
  let removed = 0;
  let keptLength = 0;
  pos = listStart;
  while (pos < listEnd) {
    const itemStart = pos;
    const key = readVarint(buf, pos);
    const no = Math.floor(key.value / 8);
    const wire = key.value % 8;
    pos = key.pos;
    let payloadEnd = -1;
    if (wire === 0) pos = readVarint(buf, pos).pos;
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else if (wire === 2) {
      const len = readVarint(buf, pos);
      payloadEnd = len.pos + len.value;
      pos = payloadEnd;
    } else throw new Error("unsupported wire type " + wire);
    if (pos > listEnd) throw new Error("truncated field");
    if (no === 1 && wire === 2 && containsRange(buf, itemStart, pos, AD_TRACKING_HOST)) {
      if (removedRanges === null) removedRanges = [];
      removedRanges.push(itemStart, pos);
      removed++;
    } else {
      keptLength += pos - itemStart;
    }
  }
  if (removed === 0) return null;

  const kept = new Uint8Array(keptLength);
  let off = 0;
  let copyStart = listStart;
  for (let i = 0; i < removedRanges.length; i += 2) {
    const removeStart = removedRanges[i];
    const removeEnd = removedRanges[i + 1];
    if (removeStart > copyStart) {
      kept.set(buf.subarray(copyStart, removeStart), off);
      off += removeStart - copyStart;
    }
    copyStart = removeEnd;
  }
  if (copyStart < listEnd) {
    kept.set(buf.subarray(copyStart, listEnd), off);
  }
  const rebuilt = wrap(1, kept);
  return { body: replaceRange(buf, 0, buf.length, listFieldStart, listFieldEnd, rebuilt), removed };
}
"""

NESTED_VARINT_MARKER = "// loon-change: Spotify nested protobuf scalar varint cursor v1"


def optimize_spotify_nested_varints(source):
    if NESTED_VARINT_MARKER in source:
        if (source.count(NESTED_VARINT_MARKER) != 1
                or "return { value, pos }" in source
                or "key.value" in source or "key.pos" in source
                or "len.value" in source or "len.pos" in source):
            raise ValueError("Spotify nested scalar varint marker/structure drift")
        return optimize_spotify_varint_multiplier(source)
    old_varint = """function readVarint(buf, pos) {
  let value = 0;
  let shift = 0;
  for (;;) {
    if (pos >= buf.length) throw new Error("truncated varint");
    const byte = buf[pos++];
    value += (byte & 0x7f) * Math.pow(2, shift);
    if ((byte & 0x80) === 0) return { value, pos };
    shift += 7;
  }
}"""
    new_varint = """// loon-change: Spotify nested protobuf scalar varint cursor v1
function readVarint(buf, pos) {
  let value = 0;
  let shift = 0;
  for (;;) {
    if (pos >= buf.length) throw new Error("truncated varint");
    const byte = buf[pos++];
    value += (byte & 0x7f) * Math.pow(2, shift);
    if ((byte & 0x80) === 0) {
      readVarint.pos = pos;
      return value;
    }
    shift += 7;
  }
}"""
    if source.count(old_varint) != 1:
        raise ValueError("Spotify nested varint helper changed; refusing scalar-cursor optimization")
    source = source.replace(old_varint, new_varint, 1)
    replacements = [
        ("    const key = readVarint(buf, pos);\n    const no = Math.floor(key.value / 8);\n    const wire = key.value % 8;\n    pos = key.pos;",
         "    const key = readVarint(buf, pos);\n    pos = readVarint.pos;\n    const no = Math.floor(key / 8);\n    const wire = key % 8;"),
        ("    if (wire === 0) pos = readVarint(buf, pos).pos;",
         "    if (wire === 0) {\n      readVarint(buf, pos);\n      pos = readVarint.pos;\n    }"),
        ("      const len = readVarint(buf, pos);\n      payloadStart = len.pos;\n      payloadEnd = len.pos + len.value;",
         "      const len = readVarint(buf, pos);\n      payloadStart = readVarint.pos;\n      payloadEnd = payloadStart + len;"),
        ("      const len = readVarint(buf, pos);\n      payloadEnd = len.pos + len.value;",
         "      const len = readVarint(buf, pos);\n      payloadEnd = readVarint.pos + len;"),
    ]
    # The last pattern is optional (only the Search section-drop loop uses it);
    # every other callsite must be present.
    optional = {len(replacements) - 1}
    for index, (old, new) in enumerate(replacements):
        if old not in source:
            if index in optional:
                continue
            raise ValueError("Spotify nested varint callsite changed; refusing scalar-cursor optimization")
        source = source.replace(old, new)
    if any(token in source for token in ("key.value", "key.pos", "len.value", "len.pos", "return { value, pos }")):
        raise ValueError("Spotify nested scalar varint rewrite left object-property reads")
    return optimize_spotify_varint_multiplier(source)


def _spotify_nested_call(kind):
    if kind == "search":
        return 'const out = renameField(bytes, 0, 0, bytes.length, "search");'
    if kind == "scroll":
        return 'const out = renameField(bytes, 0, 0, bytes.length, "scroll");'
    raise ValueError("unknown Spotify nested protobuf optimizer")


def optimize_spotify_nested_script(source, kind):
    if kind == "search":
        marker = SEARCH_FAST_PATH_MARKER
        predicate = "no === AD_FIELD && payloadEnd - payloadStart > MIN_AD_SIZE"
        old_calls = (
            "const out = renameField(bytes, 0, (f, payload) => f.no === AD_FIELD && payload.length > MIN_AD_SIZE);",
            "const out = hasTargetField(bytes, 0) ? renameField(bytes, 0, (f, payload) => f.no === AD_FIELD && payload.length > MIN_AD_SIZE) : null;",
        )
    elif kind == "scroll":
        marker = SCROLL_FAST_PATH_MARKER
        predicate = "no === AD_FIELD"
        old_calls = (
            "const out = renameField(bytes, 0, (f) => f.no === AD_FIELD);",
            "const out = hasTargetField(bytes, 0) ? renameField(bytes, 0, (f) => f.no === AD_FIELD) : null;",
        )
    else:
        raise ValueError("unknown Spotify nested protobuf optimizer")

    if NESTED_REWRITE_MARKER in source:
        if source.count(NESTED_REWRITE_MARKER) != 1:
            raise ValueError("Spotify nested protobuf allocation-light rewrite drift")
        # Migrate the previous two-pass preflight to one lazy rewrite traversal.
        preflight_start = source.find(marker)
        if preflight_start >= 0:
            preflight_end = source.find(NESTED_REWRITE_MARKER, preflight_start)
            if preflight_end < 0:
                raise ValueError("Spotify nested protobuf preflight boundary changed")
            source = source[:preflight_start] + source[preflight_end:]
        old_preflight_call = 'const out = hasTargetField(bytes, 0) ? renameField(bytes, 0, 0, bytes.length, "' + kind + '") : null;'
        if old_preflight_call in source:
            source = source.replace(old_preflight_call, _spotify_nested_call(kind), 1)
        if (source.count(NESTED_REWRITE_MARKER) != 1
                or (_spotify_nested_call(kind) not in source
                    and 'const legacy = renameField(bytes, 0, 0, bytes.length, "search");' not in source)
                or "function hasTargetField(buf, depth, start, end)" in source
                or "preflight v1" in source
                or "function renameField(buf, depth, start, end, kind)" not in source
                or "// loon-change: Spotify nested protobuf start-tag guard v1" not in source
                or "function replaceRange(buf, start, end, fieldStart, fieldEnd, replacement)" not in source
                or "function parseFields(" in source
                or "function concat(parts)" in source
                or "fields.map(" in source
                or "parts.reduce(" in source):
            raise ValueError("Spotify nested protobuf single-pass rewrite drift")
        return optimize_spotify_nested_varints(source)

    if kind == "search" and "function dropSponsoredSections(buf)" in source:
        # Upstream added sponsored-section dropping (ad tracking URLs) ahead of
        # the legacy field-6 rename. Keep that purification, range-scanned.
        if (source.count("function dropSponsoredSections(buf)") != 1
                or source.count("concat(") != 5
                or "const AD_TRACKING_HOST" not in source
                or "function contains(buf, needle)" not in source):
            raise ValueError("Spotify Search sponsored-section structure changed; refusing optimization")
        legacy_call = "const legacy = renameField(bytes, 0, (f, payload) => f.no === AD_FIELD && payload.length > MIN_AD_SIZE);"
        if source.count(legacy_call) != 1:
            raise ValueError("Spotify Search legacy rename call changed; refusing optimization")
        source = source.replace(
            legacy_call,
            'const legacy = renameField(bytes, 0, 0, bytes.length, "search");', 1)
        concat_start = source.find("function concat(parts) {")
        concat_end = source.find("\n}\n", concat_start)
        if concat_start < 0 or concat_end < 0:
            raise ValueError("Spotify nested protobuf concat helper changed; refusing optimization")
        source = source[:concat_start] + source[concat_end + 3:]
        start = source.find("// Parses one protobuf message into its fields")
        end = source.find("\ntry {", start)
        if start < 0 or end < 0 or source.count("function renameField(buf, depth") != 1:
            raise ValueError("Spotify nested protobuf rewrite block changed; refusing optimization")
        optimized = (source[:start] + NESTED_REWRITE_HELPER + "\n"
                     + SEARCH_SECTION_HELPER + source[end:])
        if any(token in optimized for token in ("function parseFields(", "function concat(parts)", "fields.map(", "parts.reduce(")):
            raise ValueError("Spotify nested protobuf rewrite retained allocation-heavy helpers")
        return optimize_spotify_nested_varints(optimized)

    # Remove the concat helper used only by the previous field-array rewrite.
    concat_start = source.find("function concat(parts) {")
    concat_end = source.find("\n}\n", concat_start)
    if concat_start < 0 or concat_end < 0 or source.count("function concat(parts)") != 1:
        raise ValueError("Spotify nested protobuf concat helper changed; refusing optimization")
    concat_end += 3
    if source.count("concat(") != 3:
        raise ValueError("Spotify nested protobuf concat usage changed; refusing optimization")
    source = source[:concat_start] + source[concat_end:]

    # The rewrite scanner itself is the preflight: it allocates only after a hit.
    call_count = sum(source.count(call) for call in old_calls)
    if call_count != 1:
        raise ValueError("Spotify nested protobuf rewrite call changed; refusing optimization")
    for call in old_calls:
        if call in source:
            source = source.replace(call, _spotify_nested_call(kind), 1)
            break

    start = source.find("// Parses one protobuf message into its fields")
    end = source.find("\ntry {", start)
    if start < 0 or end < 0 or source.count("function renameField(buf, depth") != 1:
        raise ValueError("Spotify nested protobuf rewrite block changed; refusing optimization")
    optimized = source[:start] + NESTED_REWRITE_HELPER + source[end:]
    if any(token in optimized for token in ("function parseFields(", "function concat(parts)", "fields.map(", "parts.reduce(")):
        raise ValueError("Spotify nested protobuf rewrite retained allocation-heavy helpers")
    return optimize_spotify_nested_varints(optimized)


def integrate(plugin_path, source_path, scripts_source, scripts_dest, upstream_commit, metadata_path):
    source = Path(source_path).read_text(encoding="utf-8")
    rules, rewrites, script_rules = selected_source(source)
    src_dir, dst_dir = Path(scripts_source), Path(scripts_dest)
    dst_dir.mkdir(parents=True, exist_ok=True)
    rewritten_script_rules = []
    script_hashes = {}
    for filename, line in script_rules.items():
        src = src_dir / filename
        if not src.is_file() or src.stat().st_size < 100:
            raise ValueError(f"上游脚本缺失或异常: {src}")
        data = src.read_bytes()
        script_hashes[filename] = hashlib.sha256(data).hexdigest()
        decoded = data.decode("utf-8")
        if filename == "spot-NoHomeAd.js":
            optimized = optimize_spotify_home_script(decoded)
        elif filename == "spot-NoSearchAd.js":
            optimized = optimize_spotify_nested_script(decoded, "search")
        elif filename == "spot-NoScrollAd.js":
            optimized = optimize_spotify_nested_script(decoded, "scroll")
        else:
            optimized = decoded
        (dst_dir / filename).write_text(optimized, encoding="utf-8")
        line = re.sub(
            r"script-path=https://raw\.githubusercontent\.com/devchristian1337/loon-plugins/refs/heads/main/Scripts/Spotify/[^,\s]+",
            f"script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/spotify/{filename}",
            line,
        )
        line = re.sub(r", argument=\[\{hide_podcast_recs\}\]", "", line)
        if "script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/spotify/" not in line:
            raise ValueError(f"无法安全转换上游脚本地址: {line}")
        rewritten_script_rules.append(line)

    plugin = Path(plugin_path).read_text(encoding="utf-8")
    plugin, removed_rstore_script = replace_rstore_spotify_rules(
        plugin, [*rules, *rewrites, *rewritten_script_rules]
    )
    if removed_rstore_script:
        print("Replaced %d R-Store Spotify rule/script/MITM entries with the independent Spotify source" % removed_rstore_script)
    plugin = insert_section(plugin, "Rule", rules)
    plugin = insert_section(plugin, "Rewrite", rewrites)
    plugin = insert_section(plugin, "Script", rewritten_script_rules)

    lines = plugin.splitlines()
    mitm_index = next((i for i, x in enumerate(lines) if x.strip().lower() == "[mitm]"), None)
    if mitm_index is None:
        raise ValueError("目标插件缺少 [MITM] 区段")
    hostname_index = next((i for i in range(mitm_index + 1, len(lines))
                           if lines[i].strip().lower().startswith("hostname =")), None)
    if hostname_index is None:
        raise ValueError("[MITM] 区段缺少 hostname")
    hosts_line = lines[hostname_index]
    prefix, values = hosts_line.split("=", 1)
    hosts = [x.strip() for x in values.split(",") if x.strip()]
    for host in MITM_HOSTS:
        if host not in hosts:
            hosts.append(host)
    lines[hostname_index] = prefix + "= " + ", ".join(hosts)
    Path(plugin_path).write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    metadata = {
        "schema_version": 1,
        "upstream_repository": UPSTREAM,
        "upstream_commit": upstream_commit,
        "upstream_plugin_path": UPSTREAM_PLUGIN_PATH,
        "upstream_plugin_sha256": hashlib.sha256(Path(source_path).read_bytes()).hexdigest(),
        "upstream_script_paths": UPSTREAM_SCRIPT_PATHS,
        "scripts_sha256": script_hashes,
        "extracted": {
            "rules": rules,
            "rewrite_rules": rewrites,
            "script_tags": list(SCRIPT_FILES.values()),
            "mitm_hosts": list(MITM_HOSTS),
        },
    }
    Path(metadata_path).parent.mkdir(parents=True, exist_ok=True)
    Path(metadata_path).write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--source-plugin", required=True)
    parser.add_argument("--scripts-source", required=True)
    parser.add_argument("--scripts-dest", required=True)
    parser.add_argument("--upstream-commit", required=True)
    parser.add_argument("--metadata", required=True)
    args = parser.parse_args()
    metadata = integrate(args.plugin, args.source_plugin, args.scripts_source,
                         args.scripts_dest, args.upstream_commit, args.metadata)
    print(f"Spotify ad rules integrated from {metadata['upstream_repository']}@{metadata['upstream_commit']}")
    print(f"rules={len(metadata['extracted']['rules'])}, rewrite={len(metadata['extracted']['rewrite_rules'])}, scripts={len(metadata['scripts_sha256'])}")


if __name__ == "__main__":
    main()
