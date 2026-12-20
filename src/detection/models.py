
from dataclasses import dataclass
import math

import numpy as np


def _validate_non_negative_int(value: int, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer.")

    if value < 0:
        raise ValueError(f"{field_name} cannot be negative.")


def _validate_positive_int(value: int, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer.")

    if value <= 0:
        raise ValueError(f"{field_name} must be positive.")


def _validate_finite_number(value: float, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be numeric.")

    value = float(value)

    if not math.isfinite(value):
        raise ValueError(f"{field_name} must be finite.")

    return value


@dataclass(frozen=True)
class FrameInput:
    """
    Represents a video frame submitted to a detector.

    The image is expected to be a NumPy array.
    Frame indices start at zero.
    Timestamps are measured in seconds.
    """

    frame_index: int
    timestamp: float
    image: np.ndarray

    def __post_init__(self) -> None:
        _validate_non_negative_int(
            self.frame_index, "Frame index"
        )

        timestamp = _validate_finite_number(
            self.timestamp, "Timestamp"
        )

        if timestamp < 0:
            raise ValueError("Timestamp cannot be negative.")

        object.__setattr__(self, "timestamp", timestamp)

        if not isinstance(self.image, np.ndarray):
            raise ValueError("Image must be a NumPy array.")

        if self.image.size == 0:
            raise ValueError("Image cannot be empty.")

        if self.image.ndim not in (2, 3):
            raise ValueError(
                "Image must be grayscale or a color image."
            )

        if self.image.ndim == 3 and self.image.shape[2] not in (1, 3, 4):
            raise ValueError(
                "Image must have 1, 3, or 4 channels."
            )

    @property
    def width(self) -> int:
        return int(self.image.shape[1])

    @property
    def height(self) -> int:
        return int(self.image.shape[0])


@dataclass(frozen=True)
class BoundingBox:
    """
    Axis-aligned bounding box in XYXY pixel coordinates.

    x1, y1: top-left corner.
    x2, y2: bottom-right corner.
    """

    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        for field_name in ("x1", "y1", "x2", "y2"):
            value = _validate_finite_number(
                getattr(self, field_name), field_name
            )

            if value < 0:
                raise ValueError(
                    f"{field_name} cannot be negative."
                )

            object.__setattr__(self, field_name, value)

        if self.x2 <= self.x1:
            raise ValueError(
                "x2 must be greater than x1."
            )

        if self.y2 <= self.y1:
            raise ValueError(
                "y2 must be greater than y1."
            )

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return (
            (self.x1 + self.x2) / 2,
            (self.y1 + self.y2) / 2,
        )

    def to_xyxy(self) -> tuple[float, float, float, float]:
        return (self.x1, self.y1, self.x2, self.y2)

    def is_within(self, width: int, height: int) -> bool:
        """
        Return whether the bounding box lies inside the frame.
        """
        return (
            self.x2 <= width
            and self.y2 <= height
        )


@dataclass(frozen=True)
class Detection:
    """
    Represents one detected object in a video frame.

    This model does not contain Track ID or Subject ID.
    Those identities belong to later pipeline stages.
    """

    bbox: BoundingBox
    class_id: int
    class_name: str
    confidence: float

    def __post_init__(self) -> None:
        if not isinstance(self.bbox, BoundingBox):
            raise ValueError(
                "bbox must be a BoundingBox instance."
            )

        _validate_non_negative_int(
            self.class_id, "Class ID"
        )

        if not isinstance(self.class_name, str):
            raise ValueError("Class name must be a string.")

        if not self.class_name.strip():
            raise ValueError("Class name cannot be empty.")

        confidence = _validate_finite_number(
            self.confidence, "Confidence"
        )

        if not 0.0 <= confidence <= 1.0:
            raise ValueError(
                "Confidence must be between 0 and 1."
            )

        object.__setattr__(self, "confidence", confidence)
        object.__setattr__(
            self, "class_name", self.class_name.strip()
        )


@dataclass(frozen=True)
class DetectionResult:
    """
    Contains all detections produced for one video frame.
    """

    frame_index: int
    timestamp: float
    frame_width: int
    frame_height: int
    detections: tuple[Detection, ...]
    model_name: str
    processing_time_ms: float

    def __post_init__(self) -> None:
        _validate_non_negative_int(
            self.frame_index, "Frame index"
        )

        timestamp = _validate_finite_number(
            self.timestamp, "Timestamp"
        )

        if timestamp < 0:
            raise ValueError("Timestamp cannot be negative.")

        object.__setattr__(self, "timestamp", timestamp)

        _validate_positive_int(
            self.frame_width, "Frame width"
        )
        _validate_positive_int(
            self.frame_height, "Frame height"
        )

        if not isinstance(self.model_name, str):
            raise ValueError("Model name must be a string.")

        if not self.model_name.strip():
            raise ValueError("Model name cannot be empty.")

        object.__setattr__(
            self, "model_name", self.model_name.strip()
        )

        processing_time = _validate_finite_number(
            self.processing_time_ms, "Processing time"
        )

        if processing_time < 0:
            raise ValueError(
                "Processing time cannot be negative."
            )

        object.__setattr__(
            self, "processing_time_ms", processing_time
        )

        if not isinstance(self.detections, (tuple, list)):
            raise ValueError(
                "Detections must be a tuple or list."
            )

        detections = tuple(self.detections)

        for detection in detections:
            if not isinstance(detection, Detection):
                raise ValueError(
                    "Every item must be a Detection instance."
                )

            if not detection.bbox.is_within(
                self.frame_width, self.frame_height
            ):
                raise ValueError(
                    "Detection bounding box exceeds frame dimensions."
                )

        object.__setattr__(self, "detections", detections)

    @property
    def detection_count(self) -> int:
        return len(self.detections)

    @property
    def has_detections(self) -> bool:
        return bool(self.detections)
