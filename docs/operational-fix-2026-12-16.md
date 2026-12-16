# Operational fixes — 2026-12-16

- The race, horse and workout crawlers now resume from the next archived page number.
- The observed pager form value is treated as the previous page cursor; the collector increments it exactly once when submitting the request.
- TJK HTTP 429 handling can be configured to fail fast for live batch jobs so a throttled endpoint does not consume the entire job timeout.
- Official daily-result PDF discovery runs before the slower paginated query crawlers.
- The workflow concurrency group cancels stale runs in the same group when a newer run is pushed.
- Unit tests cover page-number increment, resume cursor boundary and fail-fast 429 handling.

The historical archive is not yet complete. The live TJK query has returned HTTP 429 and the PostgreSQL secret is not configured; collected data is currently committed as JSONL and uploaded as workflow artifacts.
