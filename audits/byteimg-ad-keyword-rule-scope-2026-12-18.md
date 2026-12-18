# Byteimg generic ad-host rule scope review (2026-12-18)

## Decision

Remove only this imported rule from the generated Loon Rule section:

\`AND, ((DOMAIN-KEYWORD, -ad-), (DOMAIN-SUFFIX, byteimg.com)), REJECT\`

## Source and behavior

- Upstream source: \`ifflagged/Romeo\` compatibility feed, \`Plugin/BlockAdvertisers.lpx\`, Rule line 18.
- It combines a hostname keyword test (\`-ad-\`) with the \`byteimg.com\` suffix. It rejects all requests made to matching subdomains, regardless of URL path, asset type, or app startup state.
- Therefore it is a generic ByteDance ad-CDN hostname filter, not a splash/startup-specific rule. It may also block ad assets used during startup, but the matcher does not identify that context and cannot be relied on as a dedicated splash-ad filter.

## Scope retained

The removal does not touch the narrower \`DOMAIN-KEYWORD, -ad-sign.byteimg.com, REJECT\` rule or the explicit \`byteimg.com/ad-app-package\` and \`byteimg.com/web.business.image\` Rewrite matchers. Those target more specific ad host/path patterns.

## Expected effect

Requests previously rejected solely by the broad \`-ad-\` plus \`byteimg.com\` hostname condition may now load. This can include generic ad images and, depending on the app's delivery host, possibly some splash creatives. This is the intentional trade-off requested after confirming that the rule is not splash-specific.

## Regression guard

The merge pipeline now excludes only this exact Rule matcher from the \`zmjgen\` general-advertiser source. The regression test verifies that the broad matcher is absent while the distinct \`-ad-sign.byteimg.com\` matcher remains.
