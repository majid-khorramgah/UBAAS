"""Ultralytics YOLO adapter for the model-independent Detection API."""

from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from src.detection.exceptions import (
    DetectionError,
    DetectionInferenceError,
    DetectionModelError,
    DetectorConfigurationError,
    InvalidDetectionResultError,
    InvalidFrameError,
)
from src.detection.interfaces import DetectorInterface
from src.detection.models import BoundingBox, Detection, DetectionResult, FrameInput
from src.detection.yolo_config import YOLODetectorConfig


def _load_yolo(path: Path) -> Any:
    """Import the optional backend only when a local checkpoint is needed."""
    from ultralytics import YOLO

    return YOLO(str(path), task="detect")


def _as_array(value: Any) -> np.ndarray:
    """Transfer tensors to CPU once; accept NumPy arrays for test doubles."""
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.asarray(value)


class YOLODetector(DetectorInterface):
    """Single-worker detector backed by a trusted local YOLO .pt checkpoint.

    Model loading is lazy and occurs once on the first valid detect call.
    OpenCV-style uint8 BGR (or grayscale/BGRA) arrays are accepted. Returned
    coordinates are in the original frame, not the resized model input.
    Instances are not thread-safe; allocate one per inference worker.
    """

    def __init__(self, config: YOLODetectorConfig | None = None) -> None:
        if config is not None and not isinstance(config, YOLODetectorConfig):
            raise DetectorConfigurationError("Expected YOLODetectorConfig.")
        self._config = config if config is not None else YOLODetectorConfig()
        if self._config.half and self._config.device == "cpu":
            raise DetectorConfigurationError("Half precision requires a supported accelerator.")
        self._model: Any | None = None
        self._closed = False
        self._model_path = self._config.model_path.expanduser().resolve()

    @property
    def config(self) -> YOLODetectorConfig:
        """Immutable configuration of this detector."""
        return self._config

    @property
    def model_name(self) -> str:
        """Checkpoint filename; not a cryptographic model-version identifier."""
        return self._model_path.name

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def is_closed(self) -> bool:
        return self._closed

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        if self._model_path.suffix.lower() != ".pt" or not self._model_path.is_file():
            raise DetectionModelError(
                f"A trusted local .pt checkpoint is required: {self._model_path}"
            )
        try:
            model = _load_yolo(self._model_path)
            if model.task != "detect":
                raise DetectionModelError("Checkpoint is not an object-detection model.")
            self._model = model
        except DetectionError:
            raise
        except ImportError as exc:
            raise DetectionModelError(
                "YOLO dependencies are unavailable. Install requirements-yolo.txt."
            ) from exc
        except Exception as exc:
            raise DetectionModelError(f"Could not load {self.model_name}.") from exc
        return self._model

    @staticmethod
    def _prepare_image(frame: FrameInput) -> np.ndarray:
        if not isinstance(frame, FrameInput):
            raise InvalidFrameError("Expected FrameInput.")
        image = frame.image
        if image.dtype != np.uint8 or image.size == 0:
            raise InvalidFrameError("YOLO requires a non-empty uint8 image.")
        if image.ndim == 2:
            image = np.repeat(image[:, :, None], 3, axis=2)
        elif image.ndim == 3 and image.shape[2] == 1:
            image = np.repeat(image, 3, axis=2)
        elif image.ndim == 3 and image.shape[2] == 4:
            image = image[:, :, :3]
        elif image.ndim != 3 or image.shape[2] != 3:
            raise InvalidFrameError("Unsupported image shape.")
        # Do not let a backend mutate the original frame.
        return np.array(image, dtype=np.uint8, order="C", copy=True)

    def detect(self, frame: FrameInput) -> DetectionResult:
        """Run single-frame inference and validate the standard output."""
        if self._closed:
            raise DetectionError("YOLO detector is closed.")
        image = self._prepare_image(frame)
        model = self._ensure_model()
        config = self.config
        started = perf_counter()
        try:
            raw = model.predict(
                source=image,
                conf=config.confidence_threshold,
                iou=config.iou_threshold,
                imgsz=config.image_size,
                device=config.device,
                classes=list(config.classes) if config.classes is not None else None,
                max_det=config.max_detections,
                half=config.half,
                stream=False,
                verbose=False,
                save=False,
                visualize=False,
            )
        except DetectionError:
            raise
        except Exception as exc:
            raise DetectionInferenceError(f"YOLO inference failed: {self.model_name}") from exc
        try:
            detections = self._convert_result(raw, frame)
            return DetectionResult(
                frame_index=frame.frame_index,
                timestamp=frame.timestamp,
                frame_width=frame.width,
                frame_height=frame.height,
                detections=detections,
                model_name=self.model_name,
                processing_time_ms=(perf_counter() - started) * 1000,
            )
        except InvalidDetectionResultError:
            raise
        except (AttributeError, TypeError, ValueError, IndexError, KeyError, OverflowError, RuntimeError) as exc:
            raise InvalidDetectionResultError("Malformed YOLO output.") from exc

    def _convert_result(self, raw: Any, frame: FrameInput) -> tuple[Detection, ...]:
        if not isinstance(raw, (list, tuple)) or len(raw) != 1:
            raise InvalidDetectionResultError("Expected one result for one input frame.")
        result = raw[0]
        if tuple(result.orig_shape) != (frame.height, frame.width):
            raise InvalidDetectionResultError("YOLO result dimensions do not match input.")
        boxes = result.boxes
        if boxes is None:
            raise InvalidDetectionResultError("YOLO detection result has no boxes field.")
        xyxy = _as_array(boxes.xyxy)
        scores = _as_array(boxes.conf)
        classes = _as_array(boxes.cls)
        if (xyxy.ndim != 2 or xyxy.shape[1] != 4
                or scores.shape != (len(xyxy),) or classes.shape != (len(xyxy),)):
            raise InvalidDetectionResultError("Inconsistent YOLO bounding box arrays.")
        detections = []
        for coords, score, cls in zip(xyxy, scores, classes, strict=True):
            confidence = float(score)
            class_number = float(cls)
            if not np.isfinite(class_number) or class_number < 0 or not class_number.is_integer():
                raise InvalidDetectionResultError("Invalid YOLO class ID.")
            class_id = int(class_number)
            bbox = BoundingBox(*map(float, coords))
            detection = Detection(bbox, class_id, result.names[class_id], confidence)
            if not bbox.is_within(frame.width, frame.height):
                raise InvalidDetectionResultError("YOLO bounding box exceeds input dimensions.")
            # Defensively enforce thresholds even for a nonstandard backend.
            if confidence < self.config.confidence_threshold:
                continue
            if self.config.classes is not None and class_id not in self.config.classes:
                continue
            detections.append(detection)
        detections.sort(key=lambda item: item.confidence, reverse=True)
        return tuple(detections[:self.config.max_detections])

    def close(self) -> None:
        """Drop the model reference and permanently close this detector."""
        self._closed = True
        self._model = None
