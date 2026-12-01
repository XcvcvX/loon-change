# Zhihu cached route dispatch

## Finding

The supported-route preflight and response handler branch chain independently evaluated the same 18 URL substrings. A supported request therefore repeated substring scans after passing preflight.

## Change

- Cache the 18 supported route checks once in named booleans.
- Reuse those booleans in both the pre-parse allowlist and response dispatch.
- Preserve branch order, route substrings, response transformations, and early-exit behavior.
- Update the generator and optimization invariants to retain the one-evaluation structure after upstream refreshes.

## Validation

- Structural regression requires each of the 18 URL substrings to appear in exactly one runtime check.
- Node VM runtime regression records route-check calls and confirms a supported route evaluates exactly 18 unique substrings, with no second dispatch scan.
- Existing Zhihu response transformation and unrelated-route no-parse tests remain in the suite.

## Expected effect

Avoids repeating the 18 substring checks on supported responses. This reduces redundant URL dispatch work but does not establish a measured battery or thermal improvement on a physical device.
