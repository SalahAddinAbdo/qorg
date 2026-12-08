# ADR-009: Versioned effective-experience cache

## Decision
Cache only the permission-filtered effective experience configuration. Operational data such as attention items, counts, recent documents, and workflow rows is never stored in this payload cache.

## Key
The key includes site, company, user, roles hash, language, device class, and the monotonic Experience config version.

## Lifetime
TTL is controlled by Experience Settings and clamped to 60-300 seconds, default 120 seconds.

## Invalidation
Saving Experience Settings or Experience Profile increments the config version after validation. Old keys become unreachable. An after-commit realtime event refreshes open supported Desk surfaces and their local action caches.

## Failure behavior
Redis read or write failure is fail-open: configuration is resolved directly and the page remains usable. No general cache clear is performed.
