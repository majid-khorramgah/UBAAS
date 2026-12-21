"""Explicit, versioned researcher-approved detection reference data."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from src.detection.models import BoundingBox


class DetectionEvaluationError(ValueError):
    """Invalid or inconsistent evaluation data/protocol."""


def _integer(value, name, minimum=0, maximum=2**63 - 1):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise DetectionEvaluationError(f"{name} must be an integer in [{minimum}, {maximum}].")
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise DetectionEvaluationError(f"{name} must be nonempty text.")
    return value.strip()


def _fields(value, expected, name):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise DetectionEvaluationError(f"{name} requires exactly these fields: {', '.join(expected)}.")


def _array(value, name):
    if not isinstance(value, list):
        raise DetectionEvaluationError(f"{name} must be a JSON array.")
    return value


@dataclass(frozen=True)
class EvaluationClass:
    class_id: int
    class_name: str

    def __post_init__(self):
        _integer(self.class_id, "class_id", maximum=2**31 - 1)
        object.__setattr__(self, "class_name", _text(self.class_name, "class_name"))


@dataclass(frozen=True)
class ReferenceBox:
    class_id: int
    bbox: BoundingBox

    def __post_init__(self):
        _integer(self.class_id, "class_id", maximum=2**31 - 1)
        if not isinstance(self.bbox, BoundingBox):
            raise DetectionEvaluationError("Expected BoundingBox.")


@dataclass(frozen=True)
class ReferenceFrame:
    frame_index: int
    frame_width: int
    frame_height: int
    validation_status: str
    exhaustive: bool
    boxes: tuple[ReferenceBox, ...]

    def __post_init__(self):
        _integer(self.frame_index, "frame_index")
        _integer(self.frame_width, "frame_width", 1, 2**31 - 1)
        _integer(self.frame_height, "frame_height", 1, 2**31 - 1)
        if self.validation_status != "approved" or self.exhaustive is not True:
            raise DetectionEvaluationError("Every reference frame must be approved and exhaustive.")
        if not isinstance(self.boxes, (list, tuple)):
            raise DetectionEvaluationError("Reference boxes must be a list or tuple.")
        for item in self.boxes:
            if not isinstance(item, ReferenceBox):
                raise DetectionEvaluationError("Expected ReferenceBox.")
            if not item.bbox.is_within(self.frame_width, self.frame_height):
                raise DetectionEvaluationError("Reference box exceeds source frame dimensions.")
        object.__setattr__(self, "boxes", tuple(self.boxes))


@dataclass(frozen=True)
class DetectionReference:
    reference_id: str
    reference_version: str
    video_id: int
    source_sha256: str
    classes: tuple[EvaluationClass, ...]
    frames: tuple[ReferenceFrame, ...]

    def __post_init__(self):
        object.__setattr__(self, "reference_id", _text(self.reference_id, "reference_id"))
        object.__setattr__(self, "reference_version", _text(self.reference_version, "reference_version"))
        _integer(self.video_id, "video_id", 1, 2**31 - 1)
        if not isinstance(self.source_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", self.source_sha256):
            raise DetectionEvaluationError("source_sha256 must be a lowercase SHA-256 digest.")
        if not isinstance(self.classes, (list, tuple)) or not self.classes:
            raise DetectionEvaluationError("At least one evaluation class is required.")
        if not isinstance(self.frames, (list, tuple)) or not self.frames:
            raise DetectionEvaluationError("At least one approved reference frame is required.")
        if any(not isinstance(item, EvaluationClass) for item in self.classes):
            raise DetectionEvaluationError("Expected EvaluationClass.")
        if any(not isinstance(item, ReferenceFrame) for item in self.frames):
            raise DetectionEvaluationError("Expected ReferenceFrame.")
        ids = {c.class_id for c in self.classes}
        names = {c.class_name for c in self.classes}
        if len(ids) != len(self.classes) or len(names) != len(self.classes):
            raise DetectionEvaluationError("Reference class IDs and names must be unique.")
        if len({f.frame_index for f in self.frames}) != len(self.frames):
            raise DetectionEvaluationError("Reference frame indices must be unique.")
        for frame in self.frames:
            if any(box.class_id not in ids for box in frame.boxes):
                raise DetectionEvaluationError("Reference box has undeclared class ID.")
        object.__setattr__(self, "classes", tuple(sorted(self.classes, key=lambda c: c.class_id)))
        object.__setattr__(self, "frames", tuple(sorted(self.frames, key=lambda f: f.frame_index)))

    def to_dict(self):
        return {
            "schema_version": 1, "reference_id": self.reference_id,
            "reference_version": self.reference_version, "video_id": self.video_id,
            "source_sha256": self.source_sha256,
            "classes": [{"class_id": c.class_id, "class_name": c.class_name} for c in self.classes],
            "frames": [{
                "frame_index": f.frame_index, "frame_width": f.frame_width, "frame_height": f.frame_height,
                "validation_status": f.validation_status, "exhaustive": f.exhaustive,
                "boxes": [{"class_id": b.class_id, "bbox_xyxy": list(b.bbox.to_xyxy())} for b in f.boxes],
            } for f in self.frames],
        }

    @property
    def content_sha256(self):
        return canonical_sha256(self.to_dict())

    @classmethod
    def from_dict(cls, data):
        _fields(data, ("schema_version", "reference_id", "reference_version", "video_id",
                       "source_sha256", "classes", "frames"), "Reference")
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise DetectionEvaluationError("Unsupported reference schema version.")
        classes = []
        for item in _array(data["classes"], "classes"):
            _fields(item, ("class_id", "class_name"), "Class")
            classes.append(EvaluationClass(**item))
        frames = []
        for item in _array(data["frames"], "frames"):
            _fields(item, ("frame_index", "frame_width", "frame_height", "validation_status",
                           "exhaustive", "boxes"), "Reference frame")
            boxes = []
            for box in _array(item["boxes"], "boxes"):
                _fields(box, ("class_id", "bbox_xyxy"), "Reference box")
                coordinates = _array(box["bbox_xyxy"], "bbox_xyxy")
                if len(coordinates) != 4:
                    raise DetectionEvaluationError("bbox_xyxy requires four coordinates.")
                try:
                    bbox = BoundingBox(*coordinates)
                except (ValueError, TypeError, OverflowError) as exc:
                    raise DetectionEvaluationError(f"Invalid reference box: {exc}") from exc
                boxes.append(ReferenceBox(box["class_id"], bbox))
            frames.append(ReferenceFrame(**{**item, "boxes": tuple(boxes)}))
        return cls(data["reference_id"], data["reference_version"], data["video_id"],
                   data["source_sha256"], tuple(classes), tuple(frames))


def canonical_sha256(data) -> str:
    """Hash normalized UTF-8 JSON with stable key ordering and finite numbers."""
    encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def load_detection_reference(path: str | Path) -> DetectionReference:
    """Strict JSON reader: duplicate keys and nonfinite constants are rejected."""
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise DetectionEvaluationError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise DetectionEvaluationError(f"Invalid JSON constant: {value}")

    with Path(path).open("r", encoding="utf-8-sig") as handle:
        return DetectionReference.from_dict(
            json.load(handle, object_pairs_hook=object_pairs, parse_constant=invalid_constant)
        )
