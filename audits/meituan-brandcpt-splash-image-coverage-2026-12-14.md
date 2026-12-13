# Meituan Waimai brandCpt splash image URL coverage

Date: 2026-12-14

## Observation

Five user-captured image requests share this URL shape:

```text
https://img.meituan.net/bizad/bizad_brandCpt_<numeric-id>.jpg.webp@1284w_1l
```

The stable identifiers are the `img.meituan.net` host, `/bizad/` path, `bizad_brandCpt_` filename prefix, numeric asset ID, and `.jpg` base extension. The `.webp@1284w_1l` suffix is an image delivery/resize variant.

## Existing production coverage

The checked-in `[Rewrite]` rule was intended to match, but its regex had doubled backslash escaping and did not follow the Loon Rewrite regex-literal examples. The matcher and all other retained Meituan rules have now been normalized to single regex escapes:

```text
request if ${url} ~= /^https?:\/\/img\.meituan\.net\/bizad\/bizad_brandCpt_\d+\.jpg/i then reject_img(200)
```

It deliberately has no end anchor after `.jpg`, so the observed `.jpg.webp@1284w_1l` variants are matched without broadening the rule to all of `img.meituan.net` or all of `/bizad/`.

The `img.meituan.net` host is already included in the plugin MITM list, which is required for this path-scoped Rewrite interception.

## Change in this patch

- Correct the over-escaped regex literals in the six retained Meituan Rewrite rules.
- Change the maintenance script's normalization to preserve backslashes, so escaping differences are no longer silently ignored.
- Add regression assertions against doubled backslashes and all five captured image URLs.
- Keep MITM scope unchanged.
- Add a regression test containing all five observed URLs.
- Assert the existing brandCpt matcher remains a prefix matcher, preserving support for transformed image suffixes.

## Validation boundary

This confirms static URL-pattern coverage in the repository. It does not claim device-side verification. After the updated plugin is installed, confirm in Loon's request log that these five URLs are intercepted and rejected; if the app changes to a different host/path or bypasses MITM, capture the new request metadata before adding any broader rule.
