# Phase 8.4 verification

Windows baseline supplied by researcher: 1432 passed in 116.15 s; 84 focused tests passed. New focused synthetic tests: 11 passed in 0.67 s. Full regression and real database integration remain pending. No real-world performance claims.


## Phase 8.4 Part 2 — Recovery window and conditional identity diagnostics

Adds configurable delayed recovery, censoring, timestamp-based mean recovery delay and conditional visibility identity scores (not official IDF1). See docs/TRACKING_OCCLUSION.md. Baseline: 1443 tests confirmed on Windows. Local targeted regression: 168 passed. Two PostgreSQL integration tests added but not executed locally; full-suite verification pending.
