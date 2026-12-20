# Phase 6.2.3 — YOLO Integration Testing

## Purpose

Verify the real YOLO backend through the existing `DetectionService` and
`VideoPlaybackEngine`, while retaining the generic detection contract.
This stage adds a bounded diagnostic CLI, automatic integration tests and
recorded CPU verification. No GUI, database migration, tracking or automatic
research identity assignment is introduced.

## Windows setup (repository root)

Activate the existing virtual environment. For a first CPU-only test, install
compatible PyTorch and TorchVision builds if they are not installed yet. Use
the official PyTorch installation selector for an existing accelerator setup;
do not replace a working GPU installation just to test on CPU.

```powershell
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-yolo.txt
python -m pip check
```

Use a trusted local object-detection checkpoint. The default configuration
path remains unchanged; this example explicitly supplies the project's
`models/detection` path. The following official YOLO11n release and upstream
example image were used in the review workspace. Download only if absent:

```powershell
New-Item -ItemType Directory -Force models/detection, data/cache, data/exports | Out-Null
if (-not (Test-Path models/detection/yolo11n.pt)) {
    Invoke-WebRequest -Uri 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt' -OutFile 'models/detection/yolo11n.pt'
}
if (-not (Test-Path data/cache/bus.jpg)) {
    Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg' -OutFile 'data/cache/bus.jpg'
}
Get-FileHash models/detection/yolo11n.pt -Algorithm SHA256
```

The SHA-256 observed for the official release downloaded in this review is
`0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`.
This is an observed reproducibility identifier, not an independently published
signature. Check provenance and applicable asset licensing before use or redistribution.
Weights and source images are not included in the stage update.

## Run the integration tests

Normal tests (no automatic downloads or model loading):

```powershell
python -m pytest tests/test_yolo_integration.py -v
```

The test file has 11 deterministic tests and 2 opt-in real-model tests.
Without `UBAAS_YOLO_WEIGHTS`, the real tests are explicitly skipped. When the
variable is set, missing/invalid checkpoints or backend failures cause failure,
not a skip. The optional positive image must actually contain a visible person.

```powershell
$env:UBAAS_YOLO_WEIGHTS = (Resolve-Path models/detection/yolo11n.pt).Path
$env:UBAAS_YOLO_SAMPLE_IMAGE = (Resolve-Path data/cache/bus.jpg).Path
$env:UBAAS_YOLO_DEVICE = 'cpu'
python -m pytest tests/test_yolo_integration.py -v
python -m pytest tests/ -q
```

Remove those environment variables when you want ordinary offline test runs.
If the 221-test user-reported baseline and 29 stage-6.2.2 tests are unchanged,
expect 261 passed and 2 skipped without opt-in or 263 passed with opt-in.
Actual local test output takes precedence over these arithmetic estimates.

## Perform a genuine smoke test

Run from the root (not directly from inside `scripts/`):

```powershell
python -m scripts.run_yolo_smoke --weights models/detection/yolo11n.pt --source data/cache/bus.jpg --kind image --device cpu --require-person --report data/exports/yolo_image_smoke.json --preview data/exports/yolo_image_preview.png
```

The optional `--require-person` checks that the chosen model returns at least
one prediction labelled person; it is not an accuracy or ground-truth check.
The CLI intentionally selects COCO class ID 0, so use a COCO-compatible model
or adapt the class mapping for a custom checkpoint. Preview labels are not identities.

For video, use an ethically sourced original recording:

```powershell
python -m scripts.run_yolo_smoke --weights models/detection/yolo11n.pt --source 'E:/path/to/your_video.mp4' --kind video --device cpu --max-frames 10 --frame-step 5 --report data/exports/yolo_video_smoke.json --preview data/exports/yolo_video_preview.png
```

`--max-frames` limits the number of inference frames, not the number of frames
decoded. `--frame-step 5` samples source indices 0, 5, 10, etc., until the
limit or known EOF. The original source is not modified and output files
must not exist; choose new filenames for another run. Output parents must
exist. The optional preview is only the first sampled frame. The report file
is authoritative JSON; backend logs may also be printed in the console.

The video script uses the current playback engine's nominal `frame_index / FPS`
timestamps. These are valid for the constant-frame-rate test fixture, but are
not independently verified presentation timestamps for variable-frame-rate
video. Do not treat them as exact VFR research timestamps. Add PTS-aware
validation before scientific analysis of such videos. The tool rejects
unexpected decoded frame indices and reports decoding failures.

Each JSON result records the checkpoint hash, requested device, package
versions, model settings, frame index, nominal timestamp, original image size,
XYXY boxes, classes, confidence and measured adapter processing time. It does
not assign Track or Subject IDs or count unique persons across frames. No
output is automatically deemed approved ground truth. For a full scientific
experiment also retain source/annotation versions and appropriate permissions.
Do not commit private research previews, media or raw reports in Git; keep them
in ignored `data/exports/`. The versioned reports under `docs/verification/`
refer only to the publicly available upstream demonstration image and
repeated-frame test video, not private research recordings.

## Verification record (review workspace, 2026-12-20)

- Python 3.12.16; Linux CPU; NumPy 2.3.5; OpenCV 4.14.0; pytest 9.2.0.
- Ultralytics 8.4.250; torch 2.16.0+cpu; torchvision 0.29.2+cpu.
- Official YOLO11n local checkpoint, SHA-256 above.
- New tests without weights: 11 passed, 2 skipped.
- With weights and upstream example image: all 13 new tests passed; the
  combined Detection + YOLO subset passed 182 tests in 3.07 s.
- Combined Detection + YOLO + independent video processing, storage, metadata,
  playback, extraction and timestamp navigation tests: 239 passed in 3.67 s.
- CLI real original-size image: 4 person detections.
- CLI real video: generated a 5-frame, 10 FPS MJPG video from the demonstration
  image resized to 640×480; ran genuine YOLO on indices 0, 2 and 4 (nominal times
  0.0, 0.2 and 0.4 seconds), with 4 detections per frame (12 observations).
  These are repeated-frame observations, not 12 different people or a tracking test.
- Actual structured output: `verification/phase_6_2_3_cpu_image.json` and
  `verification/phase_6_2_3_cpu_video.json`.

GPU/CUDA, full PostgreSQL-dependent regression suite, Windows installation,
actual urban video diversity and scientific detector accuracy were not verified
in this review environment. Ultralytics 8.4.250 emitted a deprecation warning
for the adapter's existing `half` parameter; inference succeeded. Future backend
upgrades must preserve the tested contract and re-run real-model tests rather
than assuming API compatibility.

## Upstream references

- https://docs.ultralytics.com/models/yolo11/
- https://docs.ultralytics.com/modes/predict/
- https://pytorch.org/get-started/locally/
