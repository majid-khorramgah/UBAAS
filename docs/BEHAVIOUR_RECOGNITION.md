# Phase 14.1 — Model-independent behaviour recognition

## Purpose and boundary

Recognition backends generate candidates, not approved behavioural events.
The underlying track identifiers are research track references, not identified
people or automatic subject assignments. This module never writes to the
database, creates a human annotation, or assigns an identity. Existing phase
12/13 evidence, ethogram and researcher approval rules remain authoritative.
A score is a backend-defined bounded score, not a calibrated probability.

## Architecture

```text
Verified source video + track observations
  -> RecognitionWindow (immutable samples, source scope and hash)
  -> BehaviourRecognizer (selected project / model ID / version)
  -> contract checks (modalities, target, time, vocabulary)
  -> raw ModelCandidate records (multi-label)
  -> configurable ThresholdPolicy -> suggestions
  -> future researcher review / corrections / approvals
  -> future dataset quality and eligibility checks
```

All contracts are independent of torch, YOLO, Qt and SQLAlchemy. Only Python
standard library and existing annotation domain definitions are imported.
Backends can later implement feature-based/pose models, video transformers,
or rules. Neither trained models nor extraction are implemented in 14.1.

## Input and observation semantics

- Project/video IDs, source video SHA-256, ordered unique target track IDs,
  window start/end (seconds), and strictly increasing source frame indexes
  (zero based) and timestamps. The caller must obtain these from verified
  source/track data: this API checks their shape, not database existence,
  actual video duration, source bytes or tracking identity correctness.
- TrackSample: normalized source-image xyxy (non-zero area), optional immutable
  packed RGB uint8 crop, optional indexed keypoints normalized to the crop.
  Pose schema identifies the producer-defined ordering; missing joints are
  explicit None. The schema name does not itself verify joint count or quality.
- FrameSample may explicitly have no observations. No synthetic boxes, poses,
  interpolated points or forward fill are generated here. Context RGB is
  optional, intended for a relevant interaction region rather than unrelated
  people; the extractor is responsible for scope/data minimization.
- Model modality requirements are a subset of BOX, RGB, POSE, CONTEXT_RGB.
  A usable sample contains ALL requested tracks and required modalities
  (including matching declared pose schema). At least min_frames usable
  samples are required to run inference. The backend receives the complete
  ordered window, including gaps, and must handle missing data; the engine
  does not hide those gaps or resample. The backend is responsible for
  preprocessing, window size, stride and temporal continuity.
- Immutable payload bytes and metadata contribute to a canonical JSON-based
  input fingerprint (pixel buffers represented by shape and SHA-256). No
  raw images or pose arrays are copied to the resulting report.

## Model / labels / registry

ModelSpec records the project, model ID, version, backend, vocabulary,
modality requirements, minimum usable samples and optional claimed artifact
SHA-256. The SHA-256 is validated syntactically; the loader must compute and
verify the actual artifact hash when a trained backend is introduced.
Use a new model version whenever model settings/weights/preprocessing change.
Registry is process-local, explicitly keyed by (project ID, model ID, version).
Registering a duplicate is rejected; removing a catalogue entry does not
delete a model file or an earlier prediction. No automatic download or loading.

Each BehaviourLabel records the project-scoped category ID, stable ethogram
code, definition version, allowed event kinds and expected target cardinality.
Use verify_label_catalogue(spec, active_categories) with the current
ManualEventService.categories(context) output before future live inference.
The helper rejects missing, stale or mismapped definitions; it relies on the
caller supplying the right project's active catalogue. It is not a DB lock and
is not automatically performed by the storage-independent recognize function.
SOCIAL and GROUP require their existing distinct operational profiles and
multiple tracks, with GROUP requiring positive duration. This does not prove
interaction, group membership, or the required human-observed evidence.

## Results and thresholds

Every candidate has category ID, start/end timestamps and a finite independent
score in [0,1]. Event kind derives from start/end equality. The candidate must
belong to the declared vocabulary, allowed kind, requested target cardinality,
window and include at least one usable sampled observation. Duplicate
(category,start,end) candidates are rejected. Repeated and overlapping
behaviours remain separate; no softmax, winner-takes-all, exclusivity enforcement
or merging is performed. Even conflicting predicted behaviours remain proposals
for review. A result refers to the same fixed track target tuple for all its
candidates; call a separate window for each individual or candidate group.

ThresholdPolicy takes a default and optional per-category overrides. Equality
passes; below-threshold raw candidates remain in the result. No threshold
implies approval. Empty output is a valid result, not a failed inference;
backend failures propagate. The contract does not distinguish unreported
labels from negative labels and must not manufacture negatives for training.
Use recognize / RecognizerRegistry.predict for checked result construction.
Results include source/video/window/model/label/threshold provenance in memory;
durable provenance, model loading, calibrated confidence, temporal aggregation,
metrics and human-review queue integration are later milestones.

## Run

```powershell
python -m scripts.demo_behaviour_recognition
python -m pytest tests/test_behaviour_recognition.py -q
```

The example is intentionally scripted and synthetic. It emits two simultaneous
suggestions (WALK and PHONE) and keeps a low-score LOOK candidate. It is a test
of the interface, not actual recognition performance or a pretrained model.

No migration, network access, model weights, media, or new requirement is needed
for the new tests or example. Next: 14.2 — Subject-centred clip and pose extraction.
