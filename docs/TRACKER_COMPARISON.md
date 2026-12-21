# Tracker comparison (initial)

Phase 8.5 (initial): bounded grid search over saved detections, fixed-camera ByteTrack and BoT-SORT (GMC disabled), sequence-macro HOTA then IDF1 ranking. Development/validation only; test split rejected. No real-data winner established. Database replay integration and full regression remain to be verified. No new dependency or migration.

Plan JSON example (replace reference ID and detection run ID):
```json
{"sources":{"example-sequence":1},"grids":{"bytetrack":{"track_buffer":[15,30]},"botsort":{"track_buffer":[15,30]}}}
```
Run: `python -m scripts.compare_trackers --dataset reference.json --plan plan.json --output comparison.json`. Use reviewed references and completed detection runs. Each trial creates persistent tracking runs; failures may leave committed prefixes. Ranking is macro by sequence, not pooled benchmark HOTA. No automatic deployment. Exact split labels are checked, but independent source/site/person separation must be verified by researcher. GMC and continuity/occlusion ranking are deferred.


## Phase 8.5 Part 2 — Verified replay and parameter optimisation (schema 2)

### Protocol

- A completed detector run, its source video ID/hash, every approved reference
  frame (including empty observations), dimensions, strictly increasing stored
  timestamps and class taxonomy are checked in a PostgreSQL read-only snapshot
  before any new tracking run. The ordered per-frame canonical detection hashes
  are checked again during *every* candidate replay. No redetection or changes
  to the reference or research Subject IDs occur.
- One-class experiments only (class ID taken from the dataset); each sequence
  must contain at least one reference box. Other classes may be present in the
  source detections but the adapters track only the configured class.
- The same reference samples and saved detections are passed to fresh independent
  ByteTrack and BoT-SORT adapters. Shared axes: track_high_thresh, track_low_thresh,
  new_track_thresh, track_buffer, match_thresh, fuse_score. BoT-SORT alone also
  accepts gmc_method: none or sparseOptFlow. Invalid combinations fail validation;
  duplicate configurations are collapsed. Default GMC is none; Re-ID stays off.
- Maximum 128 Cartesian combinations per tracker, 256 total candidate/sequence
  runs and 1,000,000 sampled updates. Buffer and recovery window are in sampled
  updates, not original video frames or seconds. Recovery window: 1–10,000.
- For any GMC candidate, the actual source video at its database file_path must
  match the recorded SHA-256. Only nominal_fps timestamp evidence is supported
  for GMC. Original frames are decoded sequentially from zero (no approximate
  seeking), checked against stored dimensions and nominal timestamps, and
  verified before runs and again during GMC replay. Frames are not cached
  across runs. This is deliberately not PTS/VFR alignment.
- Run only on development/validation data; optional repeated --held-out-dataset
  arguments must be test manifests. Exact source hash or video-ID overlap across
  splits is rejected. This cannot prove independence of people, re-encoded clips,
  adjacent scenes, sites or recording sessions; researchers must enforce those
  boundaries. No candidate is evaluated against the held-out references here.
  Synthetic reference data are development fixtures only.
- Do not modify detection runs/video files while a comparison is executing.
  Frame hashes guard replay, but comparison is not one globally locked
  transaction. Each tracking frame is committed by the existing persistence
  service, so interrupted trials may leave previously completed runs or failed
  prefixes; there is no automatic retry or deletion of research evidence.

### Report and interpretation

Schema 2 preserves per-sequence evaluation reports and rankings from schema 1.
It adds the experiment specification/hash, source detection digests, held-out
manifest hashes (if supplied), evaluation options, best_trial_index, per-sequence
continuity and occlusion diagnostics and count-pooled trial summaries. Backend
versions/configurations are recorded in the persisted run evidence. Macro HOTA
then macro IDF1 (equal sequence weight) select the best **tested configuration**;
ties use deterministic candidate order, not additional tuning criteria. These
scores are not pooled benchmark HOTA/IDF1 or independent test performance.

Diagnostic summaries report ID switches, fragmentations, absence-only recoveries,
precision/recall, MOTA-style ratio, sample-weighted matched IoU, visibility
strata, eligible/censored/recovered episodes, same-ID recovery and recovery delay.
Visibility conditional IDF1 pools sequence-local identity assignment counts, not
raw tracker IDs across different videos, and excludes unmatched predictions
without attributable visibility. It is not official IDF1. Empty denominators
produce null, not perfect or zero performance. See TRACKING_CONTINUITY.md and
TRACKING_OCCLUSION.md for exact metric/episode semantics.

### Run

1. Prepare a reviewed tracking reference dataset and completed detections for
   its actual source video(s).
2. Copy docs/examples/tracker_comparison_plan.example.json to a new plan file.
   Replace example-sequence and 1 with actual reference and detector run IDs;
   remove sparseOptFlow if matching original source images/nominal clocks are
   unavailable. Adjust grid axes before running.
3. Run from the project root with the existing environment/database configured:

```powershell
python -m scripts.compare_trackers --dataset reference.json --plan plan.json --output comparison.json
```

Optionally add --held-out-dataset independent_test.json. Existing output files
are never overwritten and an output path is reserved before writing tracking
runs. A failing command deletes only its newly created incomplete report; it
does not roll back prior committed tracking evidence. JSON may be large because
it contains frame-level audit evidence. Performance and large-scale memory
optimisation remain Phase 8.6.

No dependencies or migration added. Software integration fixtures validate
actual ByteTrack, BoT-SORT/GMC and PostgreSQL against controlled evidence; they
do not establish any real-world winner. Independent test evaluation and
researcher review are required before configuration adoption.
