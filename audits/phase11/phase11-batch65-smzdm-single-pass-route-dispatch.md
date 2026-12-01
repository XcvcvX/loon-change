# Phase 11 batch 65 — SMZDM single-pass cached route dispatch

## Finding

The SMZDM response script already exited before JSON parsing for unsupported requests, but supported requests performed URL substring checks twice: first in the pre-parse allowlist and then again in the response-dispatch chain. The homepage API route also had a separate early cleanup check and a repeated dispatch check.

## Change

- Classify the primary route once before JSON parsing and reuse the same route value for both the fail-closed gate and the response dispatch.
- Keep the homepage API cleanup as an independent flag because it runs before the primary route handler; preserve the original `/home/list` precedence when a URL also carries the homepage API marker.
- Preserve the nested VIP sub-route checks, since they distinguish creator-center and bottom-card behavior inside the VIP handler.
- Add a Node VM URL matcher counter, route-overlap regression fixtures, generator idempotence/fail-closed tests, and runtime invariants.

## Validation boundary

The optimization removes the second top-level route-dispatch scan for matched requests. For the covered fixtures, `util/loading` route selection uses four substring calls, `homepage-api` uses six, and the VIP creator-center fixture uses three; the prior implementation repeated the allowlist checks again during dispatch. Tests also confirm unsupported requests still skip JSON parsing, and both homepage and `/home/list` cleanup paths remain active when their URL markers overlap.

This is a source-level reduction in redundant matcher work. No device-side CPU, battery, latency, memory, or thermal benchmark is claimed.
