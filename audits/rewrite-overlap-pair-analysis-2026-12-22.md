# Rewrite matcher containment and action-equivalence review — 2026-12-22

## Scope and outcome

This is the per-pair follow-up for the 74 overlap candidate groups in the main artifact produced immediately before cleanup (PR #886 baseline). Two groups contained three rules, so the 74 groups expand to 76 pairwise decisions. Line numbers refer to that pre-cleanup generated plugin snapshot. The procedure checks both matcher-inclusion directions using a finite automaton over an RFC 3986 ASCII URI-character superset; a non-inclusion result is accepted only when its counterexample is a valid HTTP(S) URI. Unsupported constructs, invalid counterexamples, or the automaton state limit return unknown.

| Metric | Count |
|---|---:|
| Pairwise decisions | 76 |
| left_subset_right | 7 |
| right_subset_left | 17 |
| equivalent | 1 |
| overlap_without_containment | 41 |
| unknown | 10 |
| Same-phase pairs | 68 |
| Cross-phase pairs | 8 |
| Action-equivalent pairs | 27 |
| Action-different/unclassified pairs | 49 |
| Safe same-phase, fully covered, action-equivalent pairs | 2 |

## Pair-by-pair decisions

| Pair | Source lines | Phase | Complete matcher relation | Same phase | Action equivalent | Decision |
|---|---:|---|---|---|---|---|
| g1-p1 | 616 / 620 | request/request | unknown | same | yes | KEEP / unknown containment |
| g2-p1 | 616 / 2589 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g3-p1 | 617 / 2436 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g4-p1 | 618 / 2437 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g5-p1 | 621 / 2439 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g6-p1 | 622 / 2441 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g7-p1 | 757 / 2298 | request/request | unknown | same | no | KEEP / unknown containment |
| g8-p1 | 824 / 832 | request/request | left_subset_right | same | no | KEEP / actions differ |
| g9-p1 | 873 / 2679 | request/response | overlap_without_containment | different | no | KEEP / cross phase |
| g10-p1 | 958 / 2325 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g11-p1 | 772 / 999 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g12-p1 | 1012 / 1616 | request/request | left_subset_right | same | no | KEEP / actions differ |
| g13-p1 | 1123 / 2289 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g14-p1 | 1124 / 2290 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g15-p1 | 538 / 1172 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g16-p1 | 538 / 1173 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g17-p1 | 538 / 1174 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g18-p1 | 538 / 1229 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g19-p1 | 1235 / 2447 | request/request | unknown | same | yes | KEEP / unknown containment |
| g20-p1 | 1313 / 2421 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g21-p1 | 1315 / 1316 | request/response | left_subset_right | different | no | KEEP / cross phase |
| g22-p1 | 1352 / 1353 | request/request | left_subset_right | same | yes | SAFE remove 1352; keep 1353 |
| g23-p1 | 1359 / 2295 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g24-p1 | 1442 / 2658 | request/response | unknown | different | no | KEEP / unknown containment |
| g25-p1 | 1485 / 2258 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g26-p1 | 1535 / 2291 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g27-p1 | 1584 / 2190 | request/request | unknown | same | no | KEEP / unknown containment |
| g28-p1 | 1585 / 2190 | request/request | unknown | same | no | KEEP / unknown containment |
| g29-p1 | 1589 / 1592 | request/request | equivalent | same | no | KEEP / actions differ |
| g30-p1 | 1742 / 2292 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g31-p1 | 1805 / 2294 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g32-p1 | 1815 / 2579 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g33-p1 | 2010 / 2240 | request/request | left_subset_right | same | no | KEEP / actions differ |
| g34-p1 | 2101 / 2379 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g35-p1 | 2114 / 2423 | request/response | overlap_without_containment | different | no | KEEP / cross phase |
| g36-p1 | 2116 / 2415 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g37-p1 | 2117 / 2416 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g38-p1 | 2118 / 2351 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g39-p1 | 538 / 2146 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g40-p1 | 2160 / 2390 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g41-p1 | 2161 / 2392 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g42-p1 | 2161 / 2391 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g43-p1 | 2168 / 2422 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g43-p2 | 2168 / 2609 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g43-p3 | 2422 / 2609 | request/request | left_subset_right | same | yes | SAFE remove 2422; keep 2609 |
| g44-p1 | 2169 / 2365 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g45-p1 | 1501 / 2177 | request/request | unknown | same | no | KEEP / unknown containment |
| g46-p1 | 810 / 2248 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g47-p1 | 2249 / 2251 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g48-p1 | 2251 / 2252 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g49-p1 | 2251 / 2253 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g50-p1 | 2251 / 2254 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g51-p1 | 2251 / 2255 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g52-p1 | 2251 / 2256 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g53-p1 | 2251 / 2257 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g54-p1 | 1020 / 2274 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g55-p1 | 1020 / 2275 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g56-p1 | 1040 / 2279 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g57-p1 | 954 / 2293 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g58-p1 | 719 / 2299 | request/response | overlap_without_containment | different | no | KEEP / cross phase |
| g59-p1 | 2108 / 2323 | request/request | unknown | same | no | KEEP / unknown containment |
| g60-p1 | 614 / 2440 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g61-p1 | 2447 / 2450 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g62-p1 | 2448 / 2451 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g63-p1 | 2447 / 2452 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g64-p1 | 2447 / 2461 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g65-p1 | 2447 / 2466 | request/request | right_subset_left | same | no | KEEP / actions differ |
| g66-p1 | 2471 / 2603 | response/response | left_subset_right | same | no | KEEP / actions differ |
| g67-p1 | 1674 / 2514 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g68-p1 | 1673 / 2515 | request/request | overlap_without_containment | same | no | KEEP / actions differ |
| g69-p1 | 2476 / 2602 | request/response | overlap_without_containment | different | no | KEEP / cross phase |
| g70-p1 | 1320 / 2604 | request/response | unknown | different | no | KEEP / unknown containment |
| g71-p1 | 2478 / 2604 | request/response | overlap_without_containment | different | no | KEEP / cross phase |
| g72-p1 | 1314 / 2621 | request/request | unknown | same | yes | KEEP / unknown containment |
| g73-p1 | 1884 / 2625 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |
| g74-p1 | 1885 / 2626 | request/request | overlap_without_containment | same | yes | KEEP / partial intersection |

## The two safe redundancies

1. Group 22, lines 1352 / 1353. Line 1352 (media/api endpoint with getDeviceStartPage) is wholly contained in line 1353 (the broader getDeviceStartPage matcher). Both are request-stage reject(404); remove line 1352 and keep line 1353.
2. Group 43, lines 2422 / 2609. Line 2422 (the api=prado.cms.delivery.batch&apiVe prefix) is wholly contained in line 2609 (the gateway api=prado.cms.delivery.batch matcher with optional :443), under the same case-insensitive matcher semantics. Both are request-stage reject_dict(200); remove line 2422 and keep line 2609. The third matcher in group 43 remains; it is not fully contained in the other two.

## Retention policy

The remaining pairs stay in the plugin: overlap_without_containment means the observed URL is an intersection, not coverage; different phases are never deduped; differing actions/status/body types are not equivalent; and unknown is not a proof. Exact legacy aliases are normalized only for the documented reject-200, reject-img, reject-dict, reject-array, and reject-video mappings. This file records the original 74-group review; the live audit after applying the two deletions reports the reduced candidate set.
