# Rewrite overlap follow-up: partial intersections, action variants, and cross-source coverage

Date: 2026-12-22  
Base: `main` at `f1ac3d1e178d0fa87a0ff312f06d2d909e0a1f6f`  
Evidence: main sync run `51001023667`, deep-audit artifact and rule-provenance artifact.

## 1. 48 partial-intersection pairs

The current main snapshot has 73 pairwise overlap decisions:

| Partial-intersection breakdown | Count |
|---|---:|
| Partial intersections | 48 |
| Same Rewrite phase | 41 |
| Different Rewrite phases | 7 |
| Same canonical action | 24 |
| Different actions | 24 |

A shared witness is only evidence that two matchers intersect. It is not evidence that either matcher is redundant. The 48 pairs include several different causes:

- protocol differences (HTTP vs HTTPS);
- case-sensitivity differences (`/i` vs case-sensitive patterns);
- host/path alternatives that cover only one branch of a broader matcher;
- a broad prefix and a narrower path that share only a portion of their language;
- request/response pairs, which must not be treated as duplicate execution.

### Cross-source partial intersections worth retaining and watching

| Pair | Source origins | Endpoint family | Why it is not a safe deletion |
|---|---|---|---|
| g7-p1 | base / Romeo general (`zmjgen`) | Taobao film queryAdvertise/queryLoadingBanner | Different reject status/body semantics; matchers only partly intersect. |
| g10-p1 | base / Romeo App (`WexinMiniPrograms_Remove_ads.lpx`) | FCBox adSearch | `reject(404)` vs `reject_dict(200)`; neither matcher contains the other. |
| g13-p1, g14-p1 | base / Romeo general | pipi.cn image-ad paths | Same request phase but `reject(404)` vs `reject_dict(200)`; preserve until intended response semantics are verified. |
| g19-p1 | base / Romeo App (`chelaile.plugin`) | Chelaile adpub | Same action, but negative exclusions and host alternatives prevent full containment. |
| g22-p1 | base / Romeo general | qinlinad.com /ad/ | Same path family, different reject action. |
| g25-p1 | base / Romeo general | Senssun banner | Same endpoint, HTTP/HTTPS and action differences; not equivalent. |
| g29-p1 | base / Romeo general | lanfanapp.com /api/vN/ads/ | Versioned path intersection, different reject action. |
| g34-p1 | base / Romeo App | cloudpnr miniapp popular | Request reject vs response JSON deletion; phase differs. |
| g45-p1 | base / Romeo general | Xiaomi Finance /adv | Similar path but trailing slash and status behavior differ. |
| g53-p1, g54-p1 | base / Romeo general | Ali CDN tfs/tps image paths | Same reject action, but the broader matcher also covers heic/tps/tfs and HTTP; partial intersection is not coverage. |
| g56-p1 | base / Romeo general | Flydigi Android ad endpoint | Different method/action and narrower path; preserve. |
| g58-p1 | base / Romeo App | FCBox clientPage | Negative-lookahead and versioned path intersection; actions differ. |
| g59-p1 | base / Amap / Romeo App | Amap value-added endpoints | Broad request reject intersects a narrower weather request reject_dict; action and scope differ. |
| g66-p1, g67-p1 | base / Romeo App (`keep.lpx`) | Keep search endpoints | Versioned endpoint overlap, but reject status/body semantics differ. |

The remaining partial pairs include additional same-source and cross-source combinations. They remain in the machine-readable artifact; no pair is upgraded to a deletion candidate merely because it has a witness.

## 2. Complete-containment pairs with different actions

The current main artifact has **25** complete-containment/equivalence pairs, all with different canonical actions. **24 are same-phase** and one is cross-phase. This is one more than the earlier 24-pair estimate because the latest main audit includes the refreshed 73-pair set.

| Pair | Lines | Relation | Broader / narrower behavior | Decision |
|---|---:|---|---|---|
| g8-p1 | 823 / 831 | left subset | Sohu image paths: reject-200 vs reject(404) | Keep both |
| g11-p1 | 771 / 998 | right subset | QQ video getvmind: reject-dict vs reject-200 | Keep both |
| g12-p1 | 1011 / 1614 | left subset | Baidu Netdisk ad path: reject-200 vs reject(404) | Keep both |
| g15-p1 | 538 / 1171 | right subset | JD API header deletion vs upgrade endpoint reject(404) | Keep both |
| g16-p1 | 538 / 1172 | right subset | JD API header deletion vs appPublishUpgrade reject(404) | Keep both |
| g17-p1 | 538 / 1173 | right subset | JD API header deletion vs selected client.action reject-200 | Keep both |
| g18-p1 | 538 / 1228 | right subset | JD API header deletion vs lite_advertising reject(404) | Keep both |
| g21-p1 | 1314 / 1315 | left subset, cross-phase | Didi owner dialog request reject vs response body replacement | Keep both |
| g26-p1 | 1582 / 2188 | left subset | Pizza Hut member path reject-200 vs CRM-wide reject-dict | Keep both |
| g27-p1 | 1583 / 2188 | left subset | Pizza Hut apphome path reject(404) vs CRM-wide reject-dict | Keep both |
| g28-p1 | 1587 / 1590 | equivalent | Baidu start_screen_ads: reject(404) vs reject-dict | Keep both; action conflict |
| g32-p1 | 2008 / 2238 | left subset | 163 Mail urlConfig: reject(404) vs reject_dict(200) | Keep both |
| g38-p1 | 538 / 2144 | right subset | JD API header deletion vs loginType=11 reject-dict | Keep both |
| g47-p1–g52-p1 | 2245 / 2246–2251 | right subset | Zepp/MiFit ad endpoints: broad reject(404) vs endpoint-specific reject_img(200) | Keep all; response body types differ |
| g60-p1 | 2434 / 2437 | right subset | Chelaile ad/home paths: broad reject(404) vs narrower reject | Keep both pending path/action intent |
| g61-p1–g64-p1 | 2435 / 2438–2461 | right subset | Chelaile adpub/home/vip image paths: broad reject(404) vs narrower reject/reject-img | Keep all; action types differ |
| g65-p1 | 2458 / 2590 | left subset | Didi v1 core response filter vs vN response filter with additional fields | Keep both; second is not behaviorally identical |
 
A containment relation only proves that one matcher accepts a subset of the other's URLs. It does not prove that the two actions are interchangeable. In particular, `reject(404)`, `reject(200)`, `reject_dict(200)`, `reject_img(200)`, request-header mutation, and response-body/JSON mutation are not interchangeable.

### Safe narrowing decision

No broad matcher was narrowed in this pass. Subtracting a narrower endpoint from a broader rule would change which action is applied to that endpoint. For the JD header-removal rules, for example, excluding upgrade/ad endpoints from the header rule does not prove that the endpoint's reject action should replace header cleanup. For Pizza Hut, MiFit, and Chelaile, the same problem exists with different reject/body types. The Didi pair also contains distinct JSON field selections. Narrowing these rules without a source-level intent or runtime fixture would be a behavior change, not a proven redundancy cleanup.

## 3. Rewrite entries outside the original overlap candidate pool and cross-plugin origins

The latest scan enumerated and parsed all 2,198 Rewrite entries (2,198 parsed, zero unparsed). The overlap pass sampled 2,195 eligible rules and 10,640 unique safe URLs, with 10,700 generated witnesses. Three nested-quantifier rules remain excluded from automaton comparison; they are not treated as empty or redundant.

The candidate pool is not the same as a whole-repository cross-plugin proof. Provenance mapping of the current 73 pair decisions identifies **24 pairs whose two sides originate from different source feeds** (base, Romeo App, Romeo general, Amap, local overrides, or Romeo Didi). Those 24 are listed in the provenance-backed audit analysis; representative cross-plugin findings are:

- Amap: base `mN.amap.com/ws/valueadded/` intersects the Amap `m5.amap.com/ws/valueadded/weather/v2?` request rule (g59-p1). The broad rule's `reject(404)` and the specific rule's `reject_dict(200)` are different.
- Didi: Romeo App and Romeo general sources both touch `conf.diditaxi.com.cn/homepage/v1/core?` (g65-p1). The narrower v1 rule filters a smaller nav-id set; the wider vN rule filters a larger set and additional navigation fields. Removing either changes the final JSON.
- Didi: the v1 `other/slow` and `other/fast` request rules intersect response-stage JSON deletions (g68-p1 and g70-p1). These are cross-phase, not duplicate Rewrite rules.
- Chelaile: base and Romeo App both cover adpub endpoints (g19-p1); the action is the same but the complete matcher languages differ.
- Romeo general overlaps base on Taobao film, pipi image ads, qinlinad, Senssun, lanfanapp, Xiaomi Finance, Ali CDN, and Flydigi paths. Most are action variants or partial intersections.

### Additional exact-matcher action conflict

The scan found one normalized exact matcher group on `mime.baidu.com/vN/start_screen_ads/list`: line 1587 uses `reject(404)`, while line 1590 uses `reject-dict` (canonical `reject_dict(200)`). Both are from the base feed. They are not duplicate actions. Keep both until the upstream source intent is reconciled; do not silently pick one.

### Rule/MITM/Rewrite cross-layer collision

The audit found one explicit three-layer collision:

- `DOMAIN,ssp.soulapp.cn,REJECT` (Rule line 174)
- `ssp.soulapp.cn` in MITM
- request Rewrite on `ssp.soulapp.cn/api/q` (Rewrite line 891), `reject-dict`

The domain-wide Rule can prevent the same host's MITM and Rewrite processing from being reached. This is a genuine cross-layer conflict candidate, but the current evidence does not establish whether the domain-wide block is intentional. Do not remove it automatically. The other four Rule/MITM intersections are DNS endpoints under `*.iqiyi.com` and `*.weibo.cn`; they have no matching Rewrite/Script trigger in this audit and are not proof of duplicated Rewrite execution.

### Previously proven-empty negative-lookahead rules

The main audit independently proves all 11 listed negative-lookahead matchers have empty positive languages over `RFC3986_ASCII_URI_SUPERSET`. Each has `status=proven_empty`, and each reports `present_in_active_rewrite=false`. The local override cleanup already removes exact occurrences of those lines. No further production deletion is required for those 11 rules. The three nested-quantifier entries remain unproven and retained.

## Decision summary

- No production Rewrite rules changed in this pass.
- No rule was deleted based solely on a partial intersection or a differing action.
- The 25 containment/equivalence pairs with differing actions remain protected from deduplication.
- The 24 cross-source pairings and one explicit Rule/MITM/Rewrite collision are recorded for future source-intent review.
- No Pinduoduo IP-CIDR/IP-CIDR6 REJECT rules were added or restored.
