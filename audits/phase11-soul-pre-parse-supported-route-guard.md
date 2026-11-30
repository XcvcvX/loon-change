# Soul pre-parse supported-route guard

## Scope

scripts/soul/soul.js previously parsed every non-empty response body before checking whether its URL belonged to a Soul cleanup route. Unrelated traffic could therefore incur avoidable JSON parsing.

## Change

- Added a URL preflight covering existing cleanup routes: home guide cards, position content, hot rank, gift list, iOS version query, teenager config, winterfell IP lookup, official scene module, chat limit info, planet config, VIP user info, and super-VIP status.
- Return $done({}) before JSON.parse for all other URLs.
- Keep existing route-specific mutations, invalid-JSON fallback, and lazy JSON.stringify behavior unchanged.
- Updated source generator and invariant checks so later upstream regeneration cannot silently drop the guard.

## Runtime regression coverage

Node VM tests count JSON.parse and JSON.stringify calls. An unrelated non-empty JSON response must perform zero parses and zero serializations; supported-route behavior remains covered by existing Soul tests.

## Expected effect

Unrelated responses handled by this script avoid JSON decoding and object allocation. This is a code-path reduction, not a claim of measured device battery or temperature improvement.
