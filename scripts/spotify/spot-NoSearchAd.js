// Removes the sponsored block from the Spotify search/browse page (browsita/v*/browse).
// The response is a protobuf whose field 6, when larger than MIN_AD_SIZE bytes, carries
// the sponsored block (smaller field-6 messages are regular content). The field is not
// deleted but renumbered to an unknown field (1000), so the client skips it and the rest
// of the message is kept intact. The message is parsed properly (top level and nested
// messages up to depth 3), the first matching field is renamed and every enclosing
// length is recomputed. Anything unexpected passes through unchanged.

const AD_FIELD = 6;
const MIN_AD_SIZE = 12000;
const UNKNOWN_FIELD = 1000;
const MAX_DEPTH = 3;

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
      // loon-change: Spotify nested protobuf message-start preflight v1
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

try {
  const body = $response.body;
  const bytes = body instanceof Uint8Array ? body : new Uint8Array(body);
  const out = renameField(bytes, 0, 0, bytes.length, "search");
  if (out) {
    console.log("Spotify search: sponsored block hidden");
    $done({ body: out });
  } else {
    console.log("Spotify search: no sponsored block found");
    $done({});
  }
} catch (e) {
  console.log(`Spotify search: response left unchanged (${e})`);
  $done({});
}
