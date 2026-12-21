"""Independent, versioned reference identities for temporal MOT evaluation.

References contain no algorithm IDs, biometric data or research Subject IDs.
"""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re

from src.detection.evaluation_reference import EvaluationClass, canonical_sha256
from src.detection.models import BoundingBox


class TrackingReferenceError(ValueError):
    """Invalid tracking reference, dataset or alignment protocol."""


def _integer(value, name, minimum=0, maximum=2**63 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise TrackingReferenceError(f"{name} must be an integer in [{minimum}, {maximum}].")
    return value


def _text(value, name, maximum=1000):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum or "\x00" in value:
        raise TrackingReferenceError(f"{name} must be nonempty text of at most {maximum} characters.")
    return value.strip()


def _digest(value, name, *, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise TrackingReferenceError(f"{name} must be a lowercase SHA-256 digest.")
    return value


def _fields(value, expected, name):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise TrackingReferenceError(f"{name} requires exactly these fields: {', '.join(expected)}.")


def _array(value, name):
    if not isinstance(value, list):
        raise TrackingReferenceError(f"{name} must be a JSON array.")
    return value


def _sequence(value, item_type, name, *, nonempty=False):
    if not isinstance(value, (list, tuple)) or (nonempty and not value) or any(
        not isinstance(item, item_type) for item in value
    ):
        raise TrackingReferenceError(f"{name} must be a {'nonempty ' if nonempty else ''}sequence of {item_type.__name__}.")
    return tuple(value)


def _fraction(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TrackingReferenceError("visibility_fraction must be numeric or null.")
    try:
        number = float(value)
    except OverflowError as exc:
        raise TrackingReferenceError("Invalid visibility_fraction.") from exc
    if not math.isfinite(number) or not 0 <= number <= 1:
        raise TrackingReferenceError("visibility_fraction must be in [0, 1].")
    return number


@dataclass(frozen=True)
class ReferenceTrackBox:
    reference_track_id: int
    class_id: int
    bbox: BoundingBox
    visibility_fraction: float | None = None

    def __post_init__(self):
        _integer(self.reference_track_id, "reference_track_id", 1)
        _integer(self.class_id, "class_id", maximum=2**31 - 1)
        if not isinstance(self.bbox, BoundingBox):
            raise TrackingReferenceError("Expected BoundingBox.")
        object.__setattr__(self, "visibility_fraction", _fraction(self.visibility_fraction))


@dataclass(frozen=True)
class TrackingReferenceFrame:
    frame_index: int
    frame_width: int
    frame_height: int
    validation_status: str
    exhaustive: bool
    boxes: tuple[ReferenceTrackBox, ...]

    def __post_init__(self):
        _integer(self.frame_index, "frame_index")
        _integer(self.frame_width, "frame_width", 1, 2**31 - 1)
        _integer(self.frame_height, "frame_height", 1, 2**31 - 1)
        if self.validation_status != "approved" or self.exhaustive is not True:
            raise TrackingReferenceError("All frames in a reference sequence must be approved and exhaustive.")
        boxes = _sequence(self.boxes, ReferenceTrackBox, "boxes")
        ids = {box.reference_track_id for box in boxes}
        if len(ids) != len(boxes):
            raise TrackingReferenceError("A reference identity can occur only once per frame.")
        if any(not box.bbox.is_within(self.frame_width, self.frame_height) for box in boxes):
            raise TrackingReferenceError("Reference box exceeds frame dimensions.")
        object.__setattr__(self, "boxes", tuple(sorted(boxes, key=lambda box: box.reference_track_id)))


@dataclass(frozen=True)
class TrackingReference:
    """One explicitly reviewed, regularly sampled interval of one source video."""
    reference_id: str
    reference_version: str
    video_id: int
    source_sha256: str
    frame_step: int
    origin: str
    annotation_provenance: str
    classes: tuple[EvaluationClass, ...]
    frames: tuple[TrackingReferenceFrame, ...]
    annotation_sha256: str | None = None
    metadata_sha256: str | None = None

    def __post_init__(self):
        for name, maximum in (("reference_id", 200), ("reference_version", 100), ("annotation_provenance", 1000)):
            object.__setattr__(self, name, _text(getattr(self, name), name, maximum))
        _integer(self.video_id, "video_id", 1, 2**31 - 1)
        _digest(self.source_sha256, "source_sha256")
        _integer(self.frame_step, "frame_step", 1)
        if self.origin not in ("reviewed", "synthetic", "motchallenge_curated"):
            raise TrackingReferenceError("Unknown tracking reference origin.")
        _digest(self.annotation_sha256, "annotation_sha256", optional=True)
        _digest(self.metadata_sha256, "metadata_sha256", optional=True)
        if self.origin == "motchallenge_curated" and (self.annotation_sha256 is None or self.metadata_sha256 is None):
            raise TrackingReferenceError("Curated MOT imports require annotation and metadata hashes.")

        classes = _sequence(self.classes, EvaluationClass, "classes", nonempty=True)
        frames = tuple(sorted(_sequence(self.frames, TrackingReferenceFrame, "frames", nonempty=True),
                              key=lambda frame: frame.frame_index))
        for item in classes:
            _text(item.class_name, 'class_name', 150)
        class_ids = {item.class_id for item in classes}
        if len(class_ids) != len(classes) or len({item.class_name for item in classes}) != len(classes):
            raise TrackingReferenceError("Reference class IDs and names must be unique.")
        identities = {}
        first = frames[0]
        for offset, frame in enumerate(frames):
            if frame.frame_index != first.frame_index + offset * self.frame_step:
                raise TrackingReferenceError("Reference frame indices must be unique and contiguous at frame_step.")
            if (frame.frame_width, frame.frame_height) != (first.frame_width, first.frame_height):
                raise TrackingReferenceError("Reference dimensions must remain constant within a sequence.")
            for box in frame.boxes:
                if box.class_id not in class_ids:
                    raise TrackingReferenceError("Reference class ID is undeclared.")
                if identities.setdefault(box.reference_track_id, box.class_id) != box.class_id:
                    raise TrackingReferenceError("Reference identity changed class within the sequence.")
        object.__setattr__(self, "classes", tuple(sorted(classes, key=lambda c: c.class_id)))
        object.__setattr__(self, "frames", frames)

    @property
    def track_count(self):
        return len({box.reference_track_id for frame in self.frames for box in frame.boxes})

    @property
    def box_count(self):
        return sum(len(frame.boxes) for frame in self.frames)

    @property
    def empty_frame_count(self):
        return sum(not frame.boxes for frame in self.frames)

    def to_dict(self):
        return {
            "schema_version": 1, "reference_id": self.reference_id,
            "reference_version": self.reference_version, "video_id": self.video_id,
            "source_sha256": self.source_sha256, "frame_step": self.frame_step,
            "origin": self.origin, "annotation_provenance": self.annotation_provenance,
            "annotation_sha256": self.annotation_sha256, "metadata_sha256": self.metadata_sha256,
            "classes": [{"class_id": c.class_id, "class_name": c.class_name} for c in self.classes],
            "frames": [{
                "frame_index": f.frame_index, "frame_width": f.frame_width, "frame_height": f.frame_height,
                "validation_status": f.validation_status, "exhaustive": f.exhaustive,
                "boxes": [{
                    "reference_track_id": b.reference_track_id, "class_id": b.class_id,
                    "bbox_xyxy": list(b.bbox.to_xyxy()), "visibility_fraction": b.visibility_fraction,
                } for b in f.boxes],
            } for f in self.frames],
        }

    @property
    def content_sha256(self):
        return canonical_sha256(self.to_dict())

    @classmethod
    def from_dict(cls, data):
        _fields(data, ("schema_version", "reference_id", "reference_version", "video_id",
                        "source_sha256", "frame_step", "origin", "annotation_provenance",
                        "annotation_sha256", "metadata_sha256", "classes", "frames"), "Tracking reference")
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise TrackingReferenceError("Unsupported tracking reference schema.")
        classes = []
        for item in _array(data["classes"], "classes"):
            _fields(item, ("class_id", "class_name"), "Class")
            try:
                classes.append(EvaluationClass(**item))
            except ValueError as exc:
                raise TrackingReferenceError("Invalid evaluation class.") from exc
        frames = []
        for item in _array(data["frames"], "frames"):
            _fields(item, ("frame_index", "frame_width", "frame_height", "validation_status", "exhaustive", "boxes"),
                    "Reference frame")
            boxes = []
            for box in _array(item["boxes"], "boxes"):
                _fields(box, ("reference_track_id", "class_id", "bbox_xyxy", "visibility_fraction"), "Track box")
                coords = _array(box["bbox_xyxy"], "bbox_xyxy")
                if len(coords) != 4:
                    raise TrackingReferenceError("bbox_xyxy requires exactly four coordinates.")
                try:
                    bbox = BoundingBox(*coords)
                except (ValueError, TypeError, OverflowError) as exc:
                    raise TrackingReferenceError("Invalid reference bounding box.") from exc
                boxes.append(ReferenceTrackBox(box["reference_track_id"], box["class_id"], bbox,
                                               box["visibility_fraction"]))
            frames.append(TrackingReferenceFrame(**{**item, "boxes": tuple(boxes)}))
        return cls(**{k: v for k, v in data.items() if k not in ("schema_version", "classes", "frames")},
                   classes=tuple(classes), frames=tuple(frames))


@dataclass(frozen=True)
class TrackingReferenceDataset:
    dataset_id: str
    dataset_version: str
    split: str
    sequences: tuple[TrackingReference, ...]

    def __post_init__(self):
        object.__setattr__(self, "dataset_id", _text(self.dataset_id, "dataset_id", 200))
        object.__setattr__(self, "dataset_version", _text(self.dataset_version, "dataset_version", 100))
        if self.split not in ("development", "validation", "test"):
            raise TrackingReferenceError("Invalid dataset split.")
        sequences = _sequence(self.sequences, TrackingReference, "sequences", nonempty=True)
        for field in ("reference_id", "video_id", "source_sha256"):
            if len({getattr(item, field) for item in sequences}) != len(sequences):
                raise TrackingReferenceError(f"Dataset repeats {field}; one sequence per source is required.")
        if any(ref.classes != sequences[0].classes for ref in sequences):
            raise TrackingReferenceError("Dataset sequences must share one class taxonomy.")
        if self.split != "development" and any(item.origin == "synthetic" for item in sequences):
            raise TrackingReferenceError("Synthetic examples are restricted to development datasets.")
        object.__setattr__(self, "sequences", tuple(sorted(sequences, key=lambda ref: ref.reference_id)))

    def to_dict(self):
        return {"schema_version": 1, "dataset_id": self.dataset_id, "dataset_version": self.dataset_version,
                "split": self.split, "sequences": [item.to_dict() for item in self.sequences]}

    @property
    def content_sha256(self):
        return canonical_sha256(self.to_dict())

    @classmethod
    def from_dict(cls, data):
        _fields(data, ("schema_version", "dataset_id", "dataset_version", "split", "sequences"), "Tracking dataset")
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise TrackingReferenceError("Unsupported tracking dataset schema.")
        return cls(data["dataset_id"], data["dataset_version"], data["split"],
                   tuple(TrackingReference.from_dict(item) for item in _array(data["sequences"], "sequences")))


def validate_disjoint_tracking_datasets(*datasets):
    """Detect exact reused video IDs or hashes across different split roles.

    Does not detect re-encoded clips, related scenes, shared identities or sites.
    All video IDs must refer to the same UBAAS database namespace.
    """
    sources, videos = {}, {}
    for dataset in datasets:
        if not isinstance(dataset, TrackingReferenceDataset):
            raise TrackingReferenceError("Expected TrackingReferenceDataset.")
        for ref in dataset.sequences:
            if (sources.setdefault(ref.source_sha256, dataset.split) != dataset.split
                    or videos.setdefault(ref.video_id, dataset.split) != dataset.split):
                raise TrackingReferenceError("Source overlap between different dataset splits.")


def _load_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise TrackingReferenceError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid(value):
        raise TrackingReferenceError(f"Invalid JSON constant: {value}")

    try:
        with Path(path).open("r", encoding="utf-8-sig") as handle:
            return json.load(handle, object_pairs_hook=pairs, parse_constant=invalid)
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, TrackingReferenceError):
            raise
        raise TrackingReferenceError("Invalid reference JSON.") from exc


def load_tracking_reference(path):
    return TrackingReference.from_dict(_load_json(path))


def load_tracking_reference_dataset(path):
    return TrackingReferenceDataset.from_dict(_load_json(path))
