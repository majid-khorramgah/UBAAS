# Phase 17.3 verification

Phase 17.3 — Spatial Segment Comparisons: explicit sample-hash assignments, nonoverlapping observation windows, per-segment frequency/duration, zero counts, rates and unassigned events. Half-open point boundaries; no automatic assignment, geographic inference or database validation. 17 new tests; 77 combined passed locally. No dependencies or migration. Full Windows regression pending.

Run python -m pytest tests/test_spatial_comparison.py -q -rs. Expected full regression 4193.
