# Meituan Waimai brandCpt splash image URL coverage

Date: 2026-12-14

## Confirmed device behavior

The user captured five real image requests with this shape:

```text
https://img.meituan.net/bizad/bizad_brandCpt_<numeric-id>.jpg.webp@1284w_1l
```

The user later confirmed that the precise `brandCpt` matcher using `reject(404)` blocks the Waimai splash image successfully and removes the countdown. That exact rule is retained.

## Production Rewrite policy

Only this Meituan Waimai Rewrite remains:

```text
request if ${url} ~= /^https?:\/\/img\.meituan\.net\/bizad\/bizad_brandCpt_\d+\.jpg/i then reject(404)
```

The matcher intentionally has no end anchor after `.jpg`, so observed `.jpg.webp@1284w_1l` image variants still match. It does not cover ordinary product images or the Waimai banner path.

The five legacy Waimai rules are removed from the generated plugin for a focused user trial:

- `wmapi.meituan.com/api/v7/(loadInfo|openscreen|startpicture)`: the HTTPS hostname is not in MITM, so a response/request Rewrite cannot intercept that HTTPS request in the current setup.
- `s3plus/flowplus.meituan.net/.../linglong/...`: no recent device evidence established that this broader path matcher is still needed.
- `img.meituan.net/(adunion|display|midas)/...`: no recent device evidence established that these broad image classes are needed.
- `s3plus.meituan.net/ocean-blk-index/.../blk_conf_73.json` and the Waimai ZIP matcher: legacy config/asset filters without current device verification.

The `s3plus.meituan.net` and `flowplus.meituan.net` MITM entries are removed together with their only retained rules. `img.meituan.net` stays in MITM for the verified brandCpt image and the separate Dianping response handler. Dianping scripts and its image handling are not changed.

## Validation boundary

Repository tests verify the exact retained matcher, removal of all five legacy rules, and the narrowed MITM host set. The already reported device confirmation applies to the retained brandCpt `reject(404)` rule; the removal of the other five is a controlled trial and should be checked in the Meituan and Meituan Waimai apps after installing the updated plugin.
