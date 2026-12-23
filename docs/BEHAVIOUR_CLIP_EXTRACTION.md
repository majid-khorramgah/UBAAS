# Phase 14.2 — Subject-centred clip and pose extraction

## Purpose and boundaries

The detector/tracker and research Track editing workflows provide versioned
geometry. This stage turns that geometry into bounded, timestamped visual
observations for the Phase 14.1 model-independent recognition interface.

The Phase 14.2 extractor is **not a trained behaviour classifier or real pose
estimator**. A pluggable pose interface can be supplied; the included synthetic
pose implementation merely exercises that interface. Phase 14.4 attaches actual
pose/temporal model backends. Phase 14.3 implements classical feature baselines.
Track IDs are not Subject IDs, and neither a crop nor a pose authorizes a
behaviour label or promotion to the approved training dataset.

## Input and revision contract

- `ClipSource`: project/video IDs, original video SHA-256, nominal FPS,
  dimensions, duration, explicit CFR confirmation. Frame timestamps are
  `frame_index / fps`. The caller must independently verify CFR; OpenCV's
  reported FPS does not prove a video is CFR. VFR timestamp mapping is not
  implemented here. The expected hash is caller-supplied (not an original
  content identity automatically registered in the database).
- `ClipRange(first, last, step=1)`: inclusive frame-index interval; the last
  sampled index may precede the requested upper bound. Non-negative integer
  indices, up to 1,000,000; at most 256 sampled frames.
- `TrackRevision(track_id, revision)`: explicit, sorted, unique list of
  at most 16 targets. `BehaviourClipService.prepare` validates project/video
  scope, active/non-consumed tracks and expected revisions, and returns
  the original media path and immutable extraction plan.
- Plan includes a complete frame-by-target matrix. Each present observation
  has research box ID, revision and original XYXY pixel coordinates. It uses
  **active researcher-managed boxes**, not raw automated tracker geometry.
  Researcher-approved visibility/identity state is replayed with recovery.
  Missing, deleted, out-of-range, fully occluded, lost, unknown-visibility,
  uncertain-identity and (by default) partially occluded observations are
  recorded as gaps. No interpolation or substitution.
- A transaction reads and locks video/track scope and checks revisions;
  locks are released before decoding. The returned plan is a historical
  snapshot, not an assurance the database will never change. Use a fresh
  plan and revisions before any downstream approval/training operation.
- Geometry must fit the supplied source dimensions and match the video clock.
  No original video mutation, database mutation or persistent pixel exports.

## Extraction

```mermaid
flowchart TD
    A[Scoped Track revisions and original video hash] --> B[Read-only immutable frame plan]
    B --> C[Verify source bytes and decode sequentially]
    C --> D[Present research bounding boxes]
    C --> E[Explicit gaps]
    D --> F[Aspect-preserving RGB crops]
    F --> G[Optional pluggable pose extractor]
    F --> H[Optional multi-track union context]
    F --> I[RecognitionWindow]
    G --> I
    H --> I
    E --> I
    I --> J[Phase 14.1 recognition contracts]
```

Source decoding reuses the existing verified sequential video reader and
validates SHA-256 before decoding and once the final requested sample is
read, nominal FPS and frame dimensions. Fractional XYXY edges are expanded
to integer coverage with floor/ceil. Crops are resized with aspect ratio
preserved, without stretching or upscaling, and converted from BGR to RGB.
The original normalized box coordinates remain separate from crop pixels.

`ClipPolicy` configures maximum crop side (default 224, maximum 1024),
minimum native crop side (default 4), context and partial-occlusion inclusion,
minimum joint confidence (default 0.25), and retained RGB byte budget
(default and hard limit 64 MiB). Each source frame may contain at most
4096*4096 pixels. This budget counts returned RGB buffers only, not the
decoder's temporary frames, Python objects or pose-backend memory.
Sequential decode may be expensive for late windows; split long requests.

Union context is optional and available only for frames with at least two
valid target crops. Other people can be present in a crop/context; no claim
of background removal, person masking or privacy anonymization is made.
An undersized crop creates an explicit `small_crop` gap. A completely
unobserved requested track is rejected by the recognition-window contract.

The `PoseExtractor` protocol exposes an immutable `PoseExtractorSpec`
(model ID/version, schema, joint count, optional weights SHA-256) and
`extract(RGBCrop) -> Pose | None`. Keypoints are normalized to the crop
coordinate system, not full-frame/world coordinates. Unobserved and
below-threshold joints remain missing; an entirely missing pose is recorded
as `pose_missing` while the RGB observation is retained. A mismatched
schema/joint count or changing backend spec fails the extraction. The spec
alone does not verify actual pose weights; that responsibility belongs to
the future backend loader.

`ClipResult` contains the plan, immutable `RecognitionWindow`, optional
pose spec, gap list and retained RGB byte count. The window hash binds
actual observations (including RGB and pose) using Phase 14.1 contracts.
The full plan retains track/box revisions even for auditable metadata-only
reports. The report is descriptive JSON, not a signed dataset artifact.

## Usage

Synthetic demonstration (temporary AVI and scripted keypoints only):

```powershell
python -m scripts.demo_behaviour_clip
```

Scoped existing researcher-managed track (replace all example IDs/revisions,
frame bounds and the path with actual choices; verify the video is CFR):

```powershell
$sha = (Get-FileHash "E:\path\to\video.mp4" -Algorithm SHA256).Hash.ToLowerInvariant()
python -m scripts.demo_behaviour_clip --project 1 --video 1 --video-sha256 $sha --track 10:3 --first 0 --last 30 --step 2 --confirm-cfr
```

Add repeated `--track ID:REVISION` arguments and `--context` for multiple
targets. Live mode performs RGB extraction only, unless a caller uses the
Python API with a trusted pose backend. The CLI writes JSON to stdout only;
no persistent image files are created. The synthetic example is recorded in
`docs/examples/behaviour_clip_synthetic.example.json`.

Python integration:

```python
from src.behaviour.clip_extraction import ClipRange, TrackRevision, ClipPolicy, extract_clip
from src.services import BehaviourClipService

path, plan = BehaviourClipService(session_factory).prepare(
    project_id, video_id, expected_sha256,
    ClipRange(0, 30, 2), (TrackRevision(track_id, current_revision),),
    confirmed_cfr=True, policy=ClipPolicy())
result = extract_clip(path, plan)
window = result.window
# Feed window into a compatible Phase 14.1 recognizer once configured.
```

No new dependency, migration, database table, GUI screen, actual model
checkpoint or model-training functionality is introduced.
