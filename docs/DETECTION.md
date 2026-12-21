# UBAAS Detection Backend

## Scope and status

Engineering phase 6.2.2 implements the `YOLODetector` adapter. It implements
`DetectorInterface` and can be used through the existing `DetectionService`.
The model-independent frame, bounding box, detection and result contracts are
unchanged. No database migration or GUI change is required in this phase.

## Installation and trusted model assets

From the repository root in the Windows development environment:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip freeze
```

The backend is loaded lazily at runtime: importing `src.detection` and running
mock-backed unit tests does not import Ultralytics or PyTorch. The unified
`requirements.txt` now lists all project dependencies, including YOLO. Its
version ranges are intended compatibility ranges, not a fully tested lockfile. Record the exact resolved package versions before model experiments.

Use a trusted local object-detection `.pt` checkpoint. Do not load checkpoints
from untrusted sources; Python-based checkpoint formats may execute code. The
adapter requires a local file and does not request automatic weight downloads.
Review the model and dependency licensing before distribution.

The configuration's existing default is `models/yolo/yolo11n.pt`; it is
preserved for backward compatibility. The repository's intended model folder
is `models/detection/`, so the examples use an explicit checkpoint path there.
Weights are not included in the repository or the phase update. Obtain a
compatible checkpoint from a trusted source and verify it before use.

## Single-frame API example

```python
import cv2

from src.detection import (
    DetectionService, FrameInput, YOLODetector, YOLODetectorConfig,
)

image = cv2.imread("sample.jpg")
if image is None:
    raise FileNotFoundError("sample.jpg")

config = YOLODetectorConfig(
    model_path="models/detection/yolo11n.pt",
    device="cpu",
    confidence_threshold=0.25,
    iou_threshold=0.45,
    classes=(0,),
)
service = DetectionService(YOLODetector(config))
try:
    result = service.detect(FrameInput(0, 0.0, image))
    for observation in result.detections:
        print(observation.class_name, observation.confidence,
              observation.bbox.to_xyxy())
finally:
    service.close()
```

The class filter `(0,)` assumes a COCO-compatible checkpoint where class zero
is person. Verify the class mapping of any replacement model. `classes=None`
allows all classes. For published experiments, supply the actual source frame
index and timestamp rather than the example's values. Relative checkpoint
paths are resolved from the working directory when the detector is constructed.

## Architecture and data contracts

- `FrameInput` carries zero-based frame index, seconds and original image.
- `YOLODetector` lazily loads its backend on the first valid frame and retains
  the model until `close()`. Instantiate one detector per inference worker;
  concurrent calls on a shared detector are not supported.
- Images must be uint8 OpenCV-style BGR, grayscale or BGRA; grayscale is
  expanded and BGRA's alpha channel discarded. RGB input must be converted
  before calling the adapter. A contiguous copy protects the caller's image.
- `YOLO.predict` receives all configured inference parameters. The backend
  performs preprocessing and NMS; the adapter applies class and confidence
  limits defensively, then sorts by confidence and enforces the maximum count.
- Output tensors are transferred to CPU and converted to standard Python
  values. Bounding boxes are absolute XYXY coordinates on the original frame;
  output shape, box geometry, confidence and class IDs are checked. Malformed
  results raise an exception rather than becoming false empty observations.
- A valid result with zero boxes is returned as `DetectionResult(detections=())`.
- Stage 6.2.2 uses elapsed wall time from just before `predict()` through result
  conversion; image preparation and lazy model loading are excluded. The
  first call can include backend warmup. This is not a GPU-only inference time.
- `model_name` is the checkpoint filename, not a complete provenance identifier.
  The module does not assign Track IDs, Subject IDs or real-world identities.

## Failure handling

| Condition | Exception |
|---|---|
| Invalid configuration, explicit CPU + half precision | `DetectorConfigurationError` |
| Invalid input type or image representation | `InvalidFrameError` |
| Missing/unloadable checkpoint, unavailable backend, wrong model task | `DetectionModelError` |
| Backend prediction failure | `DetectionInferenceError` |
| Malformed result or incorrect original frame shape | `InvalidDetectionResultError` |
| Detector closed | `DetectionError` |

`close()` discards the adapter's model reference, is idempotent and prevents
further use. It does not guarantee immediate release of all allocator caches.

## Testing and scientific acceptance

```powershell
python -m pytest tests/test_yolo_detector.py -v
python -m pytest tests/test_detection_*.py tests/test_yolo_config.py tests/test_yolo_detector.py -q
python -m pytest tests/ -q
```

On Windows PowerShell, if the wildcard is not expanded, use this equivalent:

```powershell
python -m pytest tests/ -k "detection or yolo" -q
```

Stage 6.2.2 mock-backed verification covers lazy loading, configuration
forwarding, original frame metadata, filtering, empty output, image handling,
error translation, tensor-like conversion and lifecycle management. The full
Windows/PostgreSQL suite remains an additional acceptance gate. Real-checkpoint
CPU/GPU inference, performance and quality validation belong to the subsequent
integration/evaluation stages. Simulated tests do not establish detector accuracy.

For research runs, capture at least the checkpoint SHA-256, full path or asset
identifier, resolved dependency versions, hardware/device, configuration,
video/segment IDs, timestamp convention and reference annotation version.
Use approved, ethically sourced video and retain only necessary research data.

## Upstream API reference

- https://docs.ultralytics.com/modes/predict/
- https://docs.ultralytics.com/usage/cfg/
- https://docs.ultralytics.com/tasks/detect/

## Phase 6.2.3 verification update

Real CPU inference is now verified in the Linux review workspace using the
official YOLO11n checkpoint and an upstream sample image, including a generated
CFR video. See [YOLO integration testing](YOLO_INTEGRATION_TESTING.md) for
exact commands, reports, additional acceptance gates and the timestamp caveat.
The generic adapter and database schema are unchanged.

## Phase 6.3.3 — Persistence integration update

Raw detector results can now be committed through DetectionPersistenceService.
The service manages run status, transactions, bounded result batches and
progress summaries. The YOLO provenance helper records local source/checkpoint
hashes and configuration before inference. A genuine YOLO11n CPU result has
been persisted and reconstructed in a disposable PostgreSQL test. See
[Detection persistence service](DETECTION_PERSISTENCE_SERVICE.md) for API,
commands, verification and the remaining video-pipeline/PTS limitations.

## Phase 6.3.4 — Video pipeline integration

The new VideoDetectionPipeline connects sequential video decoding, original
frame index/nominal timestamp, DetectionService and committed batches. It
provides source provenance, selection options, progress and cancellation,
plus an explicit database-writing YOLO CLI for a registered video. Genuine
sampled-video CPU inference and PostgreSQL persistence were verified. See
[Video detection pipeline](VIDEO_DETECTION_PIPELINE.md) for use, acceptance
and limits; exact VFR PTS and research evaluation remain separate tasks.

## Phase 6.3.5 — Research evaluation update

The detection evaluation module and read-only completed-run service now
compute class-aware IoU matching, operating counts, precision/recall/F1,
101-point AP and mAP under the explicit UBAAS protocol. Approved exhaustive
reference frames and matching source hash are required; unreviewed frames
are not ground truth. Reports include scope, provenance and deterministic
fingerprints. See [Detection evaluation](DETECTION_EVALUATION.md) for
schema, metrics, usage and limitations. Real research accuracy remains
unmeasured.

## Phase 7.4 — Detection to ByteTrack

ByteTrack consumes the exact existing DetectionResult, with original
frame number/timestamp and detector evidence. To make the second low-score
association stage meaningful, set YOLODetectorConfig(confidence_threshold=0.1)
for the default ByteTrack low threshold of 0.1, or select a suitable pair
of thresholds for the dataset. This is an explicit run setting; the
existing YOLO default is not changed. Record the chosen configurations
for reproducible research. See [ByteTrack integration](BYTETRACK.md).
