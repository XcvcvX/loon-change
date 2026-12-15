# Meituan Waimai startup-ad filtering coverage

Date: 2026-12-15

## Device-verified production Rewrite rules

The user confirmed that both of the following request-stage rules are useful and should remain in the generated `allAdRewrite.plugin`.

```ini
request if ${url} ~= /^https?:\/\/img\.meituan\.net\/bizad\/bizad_brandCpt_\d+\.jpg/i then reject(404)
request if ${url} ~= /^https?:\/\/wmapi\.meituan\.com\/api\/v7\/(loadInfo|openscreen|startpicture)\?/i then reject_dict(200)
```

The first rule matches the observed `.jpg.webp@...` image variants because it intentionally has no end anchor after `.jpg`. The second is the user's repeatedly device-verified startup-ad material loader rule; it is deliberately limited to the three named API v7 paths and requires a query delimiter.

## MITM coverage

Both exact hosts are retained in the MITM hostname list:

- `img.meituan.net` for the verified brandCpt splash image and the separate Dianping response handler.
- `wmapi.meituan.com` for the user-verified HTTPS request-stage Rewrite.

The earlier audit statement that wmapi could not be intercepted is incorrect for the user's working configuration and is superseded by this on-device confirmation. The legacy API v1 matcher is not restored; the retained rule is the exact API v7 matcher above.

## Still excluded

The unverified broader CDN rules remain excluded, including the `s3plus.meituan.net` video path and `flowplus.meituan.net/.../linglong` material path. The `peisongapi.meituan.com/client/getInitiateImage` matcher is also not added because the user has not confirmed it is needed. This keeps the change limited to the two proven request paths.

## Validation boundary

Regression tests verify that the two canonical rules survive filtering exactly once, that filtering is idempotent, that both required hosts are kept in MITM, and that the wmapi matcher does not broaden to API v1, other API v7 paths, a path without a query, or a different host. The actual ad-blocking behavior of the wmapi rule is based on the user's repeated device verification.
