# Phase 12 · Batch 6 · Youku comment lazy serialization

- Date: 2026-12-10
- Baseline branch: main
- Baseline commit: 3ac72f3a7c5d2845d77885896d9bb7614d436536
- Scope: scripts/cntv/cntv.js, tools/optimize_cntv.py, tests/test_cntv_performance.py. No Script matcher, trigger count, Body flag, Rewrite, Rule, or MITM change.

## Evidence

The CNTV response script is shared by 26 response triggers. Its Youku comment branch is selected by columbus.ycp.query. The branch reads the parent comment-section array but only removes targeted children from sections 23242 and 23243:

- In section 23242, remove children whose typeName is COMPONENT_YCP_NOTICE or whose id is 113941.
- In section 23243, remove children whose id is -1000.

The parent comment-section array is intentionally retained in its original order. Before this batch, the child array was already compacted in place, but the script always reached the final $done({body: JSON.stringify(obj)}), even when neither child array was shortened.

## Change

- Initialize modified = true after parsing so every non-target CNTV route retains its existing final-body behavior.
- Reset modified = false only after entering the Youku columbus.ycp.query branch.
- Set modified = true only when childWrite !== childLength, at the same point where the child array length is truncated.
- Return $done({}) for clean comment payloads; serialize and replace the response body exactly once when the branch actually removes target child nodes.
- Preserve the existing parent-array read-only behavior, filtering predicates, order, and in-place compaction.
- Extend the generator with an idempotent migration transform for the previous optimized snapshot, and fail closed on partial or structurally changed input.

All other 25 CNTV response branches continue to use the original response serialization behavior. The 26 trigger patterns and all requires-body settings are unchanged.

## Regression coverage

Node VM coverage verifies:

| Payload | Parse | Stringify | Result |
|---|---:|---:|---|
| No targeted notice/ad children | 1 | 0 | $done({}), no body replacement |
| Target notice and ad children present | 1 | 1 | Both targeted child types removed, retained children and parent sections preserved |

Existing Youku array-compaction tests still validate the dirty path and parent array immutability.

## Cost impact and limits

For clean columbus.ycp.query responses, this skips one full-response JSON.stringify and avoids replacing the original Body. Parsing is still required once to inspect the nested comment structure. Dirty responses still serialize once. No numerical device CPU, memory, battery, or temperature gain is claimed; those need controlled on-device Loon measurements.
