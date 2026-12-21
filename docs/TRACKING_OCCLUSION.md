# Tracking visibility diagnostics (8.4)

The read-only service reuses the approved reference alignment and CLEAR-style matching. Visibility fractions of 1, strictly between 0 and 1, 0, and null define visible, partial, fully occluded and unknown respectively. These are reference labels, not inferred physical causes. Absent boxes do not establish occlusion. Recall uses reference samples as denominator; empty strata return null.

Episodes group contiguous sampled reference boxes with partial/full visibility or unmatched reference boxes. Absence breaks episodes. Recovery is evaluated at the immediately following contiguous sample only; unknown visibility censors occlusion recovery. Identity preservation compares the immediately preceding matched ID to the following matched ID. No baseline or censored episodes are excluded from recovery-rate denominators. Elapsed duration is last minus first timestamp, not inferred physical duration. A matched sample after an occlusion need not imply that the track was previously lost. Missed-track episodes measure reference matching failures, not backend lifecycle LOST states. These are custom diagnostics, not official benchmark metrics. Visibility-stratified IDF1 and delayed recovery beyond the next sample are not implemented.

Run `python -m scripts.analyze_tracking_occlusion --dataset PATH --reference-id ID --run-id 1` with an aligned persisted run. No schema or dependency changes.

## Phase 8.4 Part 2 — protocol v2

The recovery window defaults to five consecutive sampled frames after an episode. For occlusion, only explicitly visible samples qualify; absence, unknown visibility, a new occlusion, or sequence end before the window expires censors the episode. For missed tracks, reference presence is required. Exhausting the window without a match is `failed_recovery`. Same/different-ID outcomes retain the original names; the recovery frame distinguishes immediate from delayed recovery. Delay is measured from the last episode sample using original timestamps, not from the first visible sample. Censored episodes are excluded from recovery rates. Baseline-free episodes are excluded from identity recovery rates.

`conditional_idf1` is a diagnostic, not standard IDF1: continuity-matched predictions are attributed to the reference visibility band, then a global class-local identity assignment is computed separately for each band. Unmatched predictions cannot be attributed to visibility and are excluded. Do not compare this directly to official IDF1. Empty bands return null. Standard full-sequence IDF1 remains unchanged.

CLI: `--recovery-window 5`. Report schema version 2. No database migration or dependency change.
