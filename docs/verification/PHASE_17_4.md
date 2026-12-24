

### Phase 17.4 — Temporal Distributions

Implemented `src/analysis/temporal_distribution.py` with explicit video-relative bin edges, half-open observation windows, union exposure, onset and active-event counts, clipped event durations, distinct subjects, versioned classes, concurrent video duration and tied peak onset bins. Reports are immutable, canonical JSON with SHA256; never training authorization.

Rates use observed video-seconds, not person-time. Missing exposure yields null rates. Events must be fully covered; terminal point events are rejected. Multiple videos are pooled by elapsed time, not synchronized clock time. Zero counts refer only to manifest contents. Duration sums may overlap. Observation and approval freshness are not independently verified. No wall-clock mapping, inference, GUI, database changes or dependencies. Work and report size are bounded at one million bin contributions/cells respectively; large datasets require further benchmarking.

Verification: 22 new tests; 99 combined tests passed with FutureWarning treated as error. Full Windows regression expected 4215, not executed here.

Usage: `analyze_temporal(manifest, edges=(0, 60, 120), observations=(observation,))`. All observation windows must lie within edges. `peak_onsets(category_id, definition_version)` returns all positive tied maxima, not exposure-adjusted peaks.

Test: `python -m pytest tests/test_temporal_distribution.py -q -rs`
