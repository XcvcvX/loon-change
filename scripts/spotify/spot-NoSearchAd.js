// Removes the sponsored content from the Spotify search/browse page (browsita/v*/browse).
// The response is a protobuf: field 1 wraps the list of sections, each section is a field-1
// message made of a header ("spotify:section:<id>") and one content field. Two formats are
// handled:
//   - sponsored sections (e.g. "Sponsored recommendation", content field 7): they are the
//     only ones carrying the ad event tracking URLs of aet.spotify.com. The whole section
//     is dropped and the wrapper is re-encoded.
//   - the legacy sponsored block: a field 6 larger than MIN_AD_SIZE bytes (smaller field-6
//     messages are regular content). The field is not deleted but renumbered to an unknown
//     field (1000), so the client skips it; the message is parsed properly (top level and
//     nested messages up to depth 3) and every enclosing length is recomputed.
// Anything unexpected passes through unchanged.

const AD_FIELD = 6;
const MIN_AD_SIZE = 12000;
const UNKNOWN_FIELD = 1000;
const MAX_DEPTH = 3;
// "aet.spotify.com": host of the ad event tracking URLs (viewed, clicked, quartiles...).
const AD_TRACKING_HOST = [97, 101, 116, 46, 115, 112, 111, 116, 105, 102, 121, 46, 99, 111, 109];

// loon-change: Spotify nested protobuf scalar varint cursor v1
function readVarint(buf, pos) {
  let value = 0;
  // loon-change: Spotify varint base-128 multiplier v1
  let multiplier = 1;
  for (;;) {
    if (pos >= buf.length) throw new Error("truncated varint");
    const byte = buf[pos++];
    value += (byte & 0x7f) * multiplier;
    if ((byte & 0x80) === 0) {
      readVarint.pos = pos;
      return value;
    }
    multiplier *= 128;
  }
}

function writeVarint(value) {
  const out = [];
  while (value >= 0x80) {
    out.push((value % 0x80) | 0x80);
    value = Math.floor(value / 0x80);
  }
  out.push(value);
  return out;
}


// loon-change: Spotify nested protobuf allocation-light rewrite v2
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
    pos = readVarint.pos;
    const no = Math.floor(key / 8);
    const wire = key % 8;
    let payloadStart = -1;
    let payloadEnd = -1;

    if (wire === 0) {
      readVarint(buf, pos);
      pos = readVarint.pos;
    }
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else if (wire === 2) {
      const len = readVarint(buf, pos);
      payloadStart = readVarint.pos;
      payloadEnd = payloadStart + len;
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

// loon-change: Spotify Search sponsored-section range drop v1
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
    pos = readVarint.pos;
    const no = Math.floor(key / 8);
    const wire = key % 8;
    let payloadStart = -1;
    let payloadEnd = -1;
    if (wire === 0) {
      readVarint(buf, pos);
      pos = readVarint.pos;
    }
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else if (wire === 2) {
      const len = readVarint(buf, pos);
      payloadStart = readVarint.pos;
      payloadEnd = payloadStart + len;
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
    pos = readVarint.pos;
    const no = Math.floor(key / 8);
    const wire = key % 8;
    let payloadEnd = -1;
    if (wire === 0) {
      readVarint(buf, pos);
      pos = readVarint.pos;
    }
    else if (wire === 1) pos += 8;
    else if (wire === 5) pos += 4;
    else if (wire === 2) {
      const len = readVarint(buf, pos);
      payloadEnd = readVarint.pos + len;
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

try {
  const body = $response.body;
  let bytes = body instanceof Uint8Array ? body : new Uint8Array(body);
  const notes = [];
  let sections = null;
  try {
    sections = dropSponsoredSections(bytes);
  } catch (e) {
    sections = null; // not the section layout: only the legacy rule applies
  }
  if (sections) {
    bytes = sections.body;
    notes.push(`${sections.removed} sponsored section${sections.removed === 1 ? "" : "s"} removed`);
  }
  const legacy = renameField(bytes, 0, 0, bytes.length, "search");
  if (legacy) {
    bytes = legacy;
    notes.push("sponsored block hidden");
  }
  if (notes.length) {
    console.log(`Spotify search: ${notes.join(", ")}`);
    $done({ body: bytes });
  } else {
    console.log("Spotify search: no sponsored content found");
    $done({});
  }
} catch (e) {
  console.log(`Spotify search: response left unchanged (${e})`);
  $done({});
}
