# Pinduoduo request-storm rule cleanup (2026-12-18)

## Device-verified changes

The following entries were reported during Pinduoduo testing as causing repeated failed requests. The cleanup is intentionally exact and is applied after source merging, so upstream refreshes cannot silently restore these entries.

- Remove `DOMAIN,meta.pinduoduo.com,REJECT`. Device testing found no observed regression after allowing the host.
- Remove the standalone `^https?:\\/\\/api\\.pinduoduo\\.com\\/search_hotquery reject-dict` Rewrite when the consolidated Pinduoduo query matcher is present. The retained combined matcher still covers **HTTPS** `/search_hotquery` and the other reviewed query endpoints. The standalone rule had also covered HTTP; HTTP-only `search_hotquery` requests are no longer blocked. This is a deliberate narrower trade-off to avoid duplicate interception.
- Remove the generic IPv4 HTTPDNS `URL-REGEX` rule for `sign_` + `d/ss/resolve` query paths. Keep the separate IPv6 HTTPDNS matcher and the narrower Pinduoduo User-Agent-specific HTTPDNS rules.
- Remove `IP-CIDR,101.35.204.35/32,REJECT,no-resolve`.
- Remove `IP-CIDR,114.110.97.97/32,REJECT,no-resolve`.

## Scope and rationale

These entries are not verified splash-screen-only rules. The two IP rules are exact-host rejects with no path restriction; the generic HTTPDNS matcher covers a family of DNS lookup URLs; and `meta.pinduoduo.com` has no confirmed splash-ad role. Device observations justify temporarily allowing them rather than continuing to reject every matching request.

A `REJECT` action does not originate traffic. A request storm can occur when the app or SDK retries a rejected service. The cleanup reduces the chance of repeated failed requests; it does not claim that the rules alone prove the root cause without request logs.

## Regression protection

- Exact removal is implemented in `tools/apply_local_overrides.py` after source merge.
- The hot-query standalone rule is removed only when the consolidated matcher is present; otherwise the transformation fails closed.
- Regression tests verify the IPv4 rule is removed while IPv6 remains, the hot-query overlap is removed without losing the consolidated HTTPS matcher, and the transform is idempotent.
- `optimization_invariants.json` protects the retained consolidated matcher and forbids the standalone duplicate.

