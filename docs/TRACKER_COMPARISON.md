# Tracker comparison (initial)

Phase 8.5 (initial): bounded grid search over saved detections, fixed-camera ByteTrack and BoT-SORT (GMC disabled), sequence-macro HOTA then IDF1 ranking. Development/validation only; test split rejected. No real-data winner established. Database replay integration and full regression remain to be verified. No new dependency or migration.

Plan JSON example (replace reference ID and detection run ID):
```json
{"sources":{"example-sequence":1},"grids":{"bytetrack":{"track_buffer":[15,30]},"botsort":{"track_buffer":[15,30]}}}
```
Run: `python -m scripts.compare_trackers --dataset reference.json --plan plan.json --output comparison.json`. Use reviewed references and completed detection runs. Each trial creates persistent tracking runs; failures may leave committed prefixes. Ranking is macro by sequence, not pooled benchmark HOTA. No automatic deployment. Exact split labels are checked, but independent source/site/person separation must be verified by researcher. GMC and continuity/occlusion ranking are deferred.
