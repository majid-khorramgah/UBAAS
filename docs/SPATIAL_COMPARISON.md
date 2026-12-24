# Spatial segment comparisons

Phase 17.3 — Spatial Segment Comparisons: explicit sample-hash assignments, nonoverlapping observation windows, per-segment frequency/duration, zero counts, rates and unassigned events. Half-open point boundaries; no automatic assignment, geographic inference or database validation. 17 new tests; 77 combined passed locally. No dependencies or migration. Full Windows regression pending.

Use Segment(segment_id, location, Observation(...)), Assignment(sample.sample_id, segment_id), compare_segments(manifest, segments, assignments). Empty segments have statistics=None, class_counts zero, and events_per_hour=0. Rates assume supplied observation windows are valid. No aggregation by location name; no statistical inference. Explicit legacy endpoint assignments may need review.
