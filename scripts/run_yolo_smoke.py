"""Run an explicit local YOLO smoke test through UBAAS (no database writes).

Run from the repository root with ``python -m scripts.run_yolo_smoke``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import sys
from typing import Any

import cv2
import numpy as np

from src.detection import DetectionError, DetectionResult, DetectionService, FrameInput
from src.detection import YOLODetector, YOLODetectorConfig
from src.video.exceptions import VideoError
from src.video.playback import VideoPlaybackEngine


def _record(result: DetectionResult) -> dict[str, Any]:
    return {
        "frame_index": result.frame_index,
        "timestamp_seconds": result.timestamp,
        "frame_width": result.frame_width,
        "frame_height": result.frame_height,
        "model_name": result.model_name,
        "processing_time_ms": result.processing_time_ms,
        "detections": [
            {"bbox_xyxy": list(d.bbox.to_xyxy()), "class_id": d.class_id,
             "class_name": d.class_name, "confidence": d.confidence}
            for d in result.detections
        ],
    }


def _annotate(image: np.ndarray, result: DetectionResult) -> np.ndarray:
    """Draw on a copy; labels refer to detections, never research identities."""
    rendered = image.copy()
    for d in result.detections:
        x1, y1, x2, y2 = (round(v) for v in d.bbox.to_xyxy())
        x2 = min(x2, result.frame_width - 1)
        y2 = min(y2, result.frame_height - 1)
        cv2.rectangle(rendered, (x1, y1), (x2, y2), (0, 220, 0), 2)
        cv2.putText(rendered, f"{d.class_name} {d.confidence:.2f}",
                    (x1, max(15, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (0, 220, 0), 1, cv2.LINE_AA)
    return rendered


def collect_observations(
    service: DetectionService,
    source: Path,
    kind: str,
    max_frames: int = 10,
    frame_step: int = 1,
) -> tuple[dict[str, Any], np.ndarray]:
    """Exercise the existing image/video and detection interfaces.

    Video times are nominal index/FPS values from the playback engine, not
    verified presentation timestamps for variable-frame-rate footage.
    Caller owns the detector service. This function always closes the video.
    """
    if kind not in {"image", "video"}:
        raise ValueError("kind must be image or video.")
    for value in (max_frames, frame_step):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError("max_frames and frame_step must be positive integers.")
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Source does not exist: {source}")
    records: list[dict[str, Any]] = []
    preview: np.ndarray | None = None

    def process(frame: FrameInput) -> None:
        nonlocal preview
        result = service.detect(frame)
        records.append(_record(result))
        if preview is None:
            preview = _annotate(frame.image, result)

    fps: float | None = None
    if kind == "image":
        # imdecode also handles Windows paths containing non-ASCII characters.
        image = cv2.imdecode(np.fromfile(source, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"Cannot decode image: {source}")
        process(FrameInput(0, 0.0, image))
    else:
        player = VideoPlaybackEngine()
        try:
            player.open(source)
            fps = player.fps
            # Sequentially decode only up to the requested sampling limit/EOF.
            expected = 0
            while len(records) < max_frames and expected < player.frame_count:
                image = player.read_frame()
                if image is None:
                    raise ValueError(f"Video decoding failed at expected frame {expected}.")
                index = player.current_frame_index
                if index != expected:
                    raise ValueError(f"Unexpected decoded frame index {index}; expected {expected}.")
                if index % frame_step == 0:
                    process(FrameInput(index, player.current_time, image))
                expected += 1
        finally:
            player.close()
    if not records or preview is None:
        raise ValueError("No frames were processed.")
    return {
        "source_name": source.name,
        "source_kind": kind,
        "source_size_bytes": source.stat().st_size,
        "fps": fps,
        "timestamp_basis": "image_zero" if kind == "image" else "nominal_frame_index_divided_by_fps",
        "frames_processed": len(records),
        "frame_step": frame_step if kind == "video" else None,
        "total_detection_observations": sum(len(r["detections"]) for r in records),
        "frames": records,
    }, preview


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def run_smoke(
    source: Path, kind: str, config: YOLODetectorConfig,
    max_frames: int = 10, frame_step: int = 1, require_person: bool = False,
) -> tuple[dict[str, Any], np.ndarray]:
    """Run the actual backend and capture checkpoint/configuration provenance."""
    weights = Path(config.model_path).expanduser().resolve()
    if not weights.is_file() or weights.suffix.lower() != ".pt":
        raise ValueError(f"A trusted local .pt checkpoint is required: {weights}")
    # Hash before loading for a reproducible asset identifier.
    digest = _sha256(weights)
    detector = YOLODetector(config)
    service = DetectionService(detector)
    try:
        report, preview = collect_observations(service, source, kind, max_frames, frame_step)
    finally:
        service.close()
    if require_person and not any(
        item["class_name"].casefold() == "person"
        for frame in report["frames"] for item in frame["detections"]
    ):
        raise ValueError("No person detection found; positive smoke check failed.")
    report["checkpoint"] = {"name": weights.name, "sha256": digest}
    report["configuration"] = {
        "device_requested": config.device,
        "confidence_threshold": config.confidence_threshold,
        "iou_threshold": config.iou_threshold,
        "image_size": config.image_size,
        "classes": config.classes,
        "max_detections": config.max_detections,
        "half": config.half,
    }
    report["environment"] = {
        "python": platform.python_version(), "platform": platform.system(),
        "ultralytics": _package_version("ultralytics"), "torch": _package_version("torch"),
        "torchvision": _package_version("torchvision"),
        "numpy": np.__version__, "opencv": cv2.__version__,
    }
    report["require_person"] = require_person
    report["note"] = "Detection observations are per-frame predictions, not unique people or approved labels."
    return report, preview


def _write_new(path: Path, data: bytes) -> None:
    """Refuse to replace an existing source, report or preview."""
    with path.open("xb") as output:
        output.write(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--kind", choices=("image", "video"), required=True)
    parser.add_argument("--device", default="cpu", help="cpu, cuda, cuda:N or mps")
    parser.add_argument("--max-frames", type=int, default=10)
    parser.add_argument("--frame-step", type=int, default=1)
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--image-size", type=int, default=640)
    parser.add_argument("--require-person", action="store_true")
    parser.add_argument("--report", type=Path, help="New JSON file (must not exist)")
    parser.add_argument("--preview", type=Path, help="New PNG file, first processed frame")
    args = parser.parse_args(argv)
    try:
        # Fail before inference when destination(s) already exist or are invalid.
        outputs = [p for p in (args.report, args.preview) if p is not None]
        if len({p.resolve() for p in outputs}) != len(outputs):
            raise ValueError("Report and preview must be different paths.")
        for output in outputs:
            if output.exists() or not output.parent.is_dir():
                raise ValueError(f"Output must have an existing parent and be a new file: {output}")
        if args.report and args.report.suffix.lower() != ".json":
            raise ValueError("Report must use .json.")
        if args.preview and args.preview.suffix.lower() != ".png":
            raise ValueError("Preview must use .png.")
        config = YOLODetectorConfig(model_path=args.weights, device=args.device,
                                   confidence_threshold=args.confidence,
                                   image_size=args.image_size, classes=(0,))
        report, preview = run_smoke(args.source, args.kind, config, args.max_frames,
                                    args.frame_step, args.require_person)
        payload = json.dumps(report, indent=2, allow_nan=False).encode("utf-8") + b"\n"
        if args.preview:
            success, encoded = cv2.imencode(".png", preview)
            if not success:
                raise ValueError("Could not encode preview.")
            _write_new(args.preview, encoded.tobytes())
        if args.report:
            _write_new(args.report, payload)
        print(payload.decode("utf-8"), end="")
        return 0
    except (DetectionError, VideoError, OSError, TypeError, ValueError, cv2.error) as exc:
        print(f"YOLO smoke test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
