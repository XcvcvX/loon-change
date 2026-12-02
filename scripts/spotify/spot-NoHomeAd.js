// Removes advertising sections from the Spotify Home feed (casita/v1/home/*).
// The response is a protobuf: field 1 wraps the list of sections, each section is a
// field-1 message whose first field is a header ("spotify:section:<id>|<name>") followed
// by one content field whose number identifies the section type. Ad sections are
// identified by name (e.g. "brand-ad", the video HPTO shown under the shortcuts) or by
// their content field (20: brand ad, 21: legacy home ad). The whole section is dropped
// and the wrapper is re-encoded; anything unexpected passes through unchanged.

const AD_NAME = /\|(?:brand-ad|hpto|[a-z0-9-]*-ad)$/;
const AD_FIELDS = new Set([20, 21]);

// loon-change: Spotify Home scalar varint cursor v1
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

// loon-change: Spotify Home protobuf no-ad allocation fast path v1
// Inspect section ranges directly. The common no-ad path creates no kept-array,
// per-section subarray views, or section metadata objects.
function isAdSection(body, start, end) {
  let value = readVarint(body, start);
  if (value !== 0x0a) return false;
  let pos = readVarint.pos;
  value = readVarint(body, pos);
  pos = readVarint.pos;
  const headerEnd = pos + value;
  const limit = Math.min(headerEnd, end);

  // loon-change: Spotify Home byte-level section-name classifier v1
  // Match the suffix directly in the protobuf header. Normal sections avoid
  // allocating a JavaScript string; decode only when an ad is confirmed.
  let lastPipe = -1;
  for (let i = pos; i < limit; i++) {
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
  }

  let contentField = -1;
  if (headerEnd < end) {
    const key = readVarint(body, headerEnd);
    contentField = Math.floor(key / 8);
  }
  if (nameIsAd || AD_FIELDS.has(contentField)) {
    let name = "";
    for (let i = pos; i < limit; i++) name += String.fromCharCode(body[i]);
    return name;
  }
  return false;
}

function stripAds(body) {
  let value = readVarint(body, 0);
  if (value !== 0x0a) return null;
  let pos = readVarint.pos;
  value = readVarint(body, pos);
  pos = readVarint.pos;
  const listStart = pos;
  const listEnd = listStart + value;
  if (listEnd > body.length) return null;

  // Validate and classify once. The common no-ad path allocates no range list.
  let removedRanges = null;
  let removed = 0;
  let keptLength = 0;
  pos = listStart;
  while (pos < listEnd) {
    const itemStart = pos;
    const key = readVarint(body, pos);
    const keyEnd = readVarint.pos;
    if ((key & 7) !== 2) return null;
    const len = readVarint(body, keyEnd);
    const dataStart = readVarint.pos;
    const itemEnd = dataStart + len;
    if (itemEnd > listEnd) return null;
    if (key === 0x0a) {
      const adName = isAdSection(body, dataStart, itemEnd);
      if (adName !== false) {
        if (removedRanges === null) removedRanges = [];
        removedRanges.push(itemStart, itemEnd);
        removed++;
        console.log(`Spotify Home: removed section ${adName.slice(adName.indexOf("|") + 1)}`);
      } else {
        keptLength += itemEnd - itemStart;
      }
    } else {
      keptLength += itemEnd - itemStart;
    }
    pos = itemEnd;
  }
  if (removed === 0) return null;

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

try {
  const body = $response.body;
  const bytes = body instanceof Uint8Array ? body : new Uint8Array(body);
  const out = stripAds(bytes);
  if (out) {
    $done({ body: out });
  } else {
    console.log("Spotify Home: no ad section found");
    $done({});
  }
} catch (e) {
  console.log(`Spotify Home: response left unchanged (${e})`);
  $done({});
}
