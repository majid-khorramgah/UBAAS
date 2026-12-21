"""Model-independent, per-frame tracking contracts.

Algorithm IDs are local to a tracking session, not UBAAS Track/Subject IDs.
No database, tracker implementation, tensor type or identity assignment is
introduced by these data models.
"""

from dataclasses import dataclass
from enum import StrEnum
import math

from src.detection.models import BoundingBox, Detection, DetectionResult, FrameInput


_MAX_INT = 2**31 - 1
_MAX_BIGINT = 2**63 - 1


def _integer(value, name, minimum=0, maximum=_MAX_BIGINT):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer in [{minimum}, {maximum}].")
    return value


def _number(value, name, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number.")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite.") from exc
    if not math.isfinite(value) or value < 0 or (maximum is not None and value > maximum):
        raise ValueError(f"{name} is outside the permitted range.")
    return value


def _text(value, name, maximum):
    if (not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum
            or "\x00" in value):
        raise ValueError(f"{name} must be nonempty text of at most {maximum} characters.")
    return value.strip()


def _enum(enum_type, value, name):
    try:
        return enum_type(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{name} is not a valid {enum_type.__name__}.") from exc


class TrackState(StrEnum):
    """Proposed algorithm lifecycle, not researcher-approved track status."""

    TENTATIVE = "tentative"
    TRACKED = "tracked"
    LOST = "lost"
    REMOVED = "removed"


class VisibilityStatus(StrEnum):
    """Proposed visibility; absence of a detection does not prove occlusion."""

    VISIBLE = "visible"
    OCCLUDED = "occluded"
    LOST = "lost"
    UNKNOWN = "unknown"


class ObservationSource(StrEnum):
    """Whether a per-frame observation has direct detector evidence."""

    DETECTION = "detection"
    PREDICTED = "predicted"
    UNOBSERVED = "unobserved"


@dataclass(frozen=True)
class TrackingInput:
    """One processed DetectionResult and optional matching original FrameInput.

    The image is optional for detection-only backends and may be required by
    motion/appearance backends later. The caller owns its mutable pixel array;
    this wrapper does not copy, persist or alter it.
    """

    detection_result: DetectionResult
    frame: FrameInput | None = None

    def __post_init__(self):
        if not isinstance(self.detection_result, DetectionResult):
            raise ValueError("detection_result must be a DetectionResult.")
        if self.frame is not None:
            if not isinstance(self.frame, FrameInput):
                raise ValueError("frame must be a FrameInput or None.")
            result = self.detection_result
            if (self.frame.frame_index != result.frame_index or self.frame.timestamp != result.timestamp
                    or self.frame.width != result.frame_width or self.frame.height != result.frame_height):
                raise ValueError("Original frame metadata must match the DetectionResult.")

    @property
    def frame_index(self) -> int:
        return self.detection_result.frame_index

    @property
    def timestamp(self) -> float:
        return self.detection_result.timestamp

    @property
    def frame_width(self) -> int:
        return self.detection_result.frame_width

    @property
    def frame_height(self) -> int:
        return self.detection_result.frame_height

    @property
    def detection_count(self) -> int:
        return self.detection_result.detection_count

    @property
    def has_image(self) -> bool:
        return self.frame is not None


@dataclass(frozen=True)
class TrackObservation:
    """One algorithm track proposal in one source frame.

    Its frame metadata and session scope come from the parent TrackingResult.
    An associated detection_index is the original zero-based ordinal in the
    input DetectionResult (not a database DetectionRecord ID). A detector
    score is never silently reused as an independent tracking score.
    """

    tracker_id: int
    class_id: int
    class_name: str
    bbox: BoundingBox | None
    source: ObservationSource
    state: TrackState
    visibility: VisibilityStatus = VisibilityStatus.UNKNOWN
    detection_index: int | None = None
    detection_confidence: float | None = None
    tracking_confidence: float | None = None

    def __post_init__(self):
        _integer(self.tracker_id, "Tracker ID")
        _integer(self.class_id, "Class ID", maximum=_MAX_INT)
        object.__setattr__(self, "class_name", _text(self.class_name, "Class name", 150))
        object.__setattr__(self, "source", _enum(ObservationSource, self.source, "Observation source"))
        object.__setattr__(self, "state", _enum(TrackState, self.state, "Track state"))
        object.__setattr__(self, "visibility", _enum(VisibilityStatus, self.visibility, "Visibility"))
        if self.bbox is not None and not isinstance(self.bbox, BoundingBox):
            raise ValueError("bbox must be a BoundingBox or None.")
        if self.detection_index is not None:
            _integer(self.detection_index, "Detection index", maximum=_MAX_INT)
        for name in ("detection_confidence", "tracking_confidence"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _number(value, name, 1.0))

        if self.source == ObservationSource.DETECTION:
            if self.bbox is None or self.detection_index is None or self.detection_confidence is None:
                raise ValueError("Detection-associated observations require bbox, detection index and detection confidence.")
            if self.state not in (TrackState.TENTATIVE, TrackState.TRACKED):
                raise ValueError("A detection-associated observation cannot be lost or removed.")
            if self.visibility == VisibilityStatus.LOST:
                raise ValueError("A detection-associated observation cannot have lost visibility.")
        else:
            if self.detection_index is not None or self.detection_confidence is not None:
                raise ValueError("Predicted/unobserved tracks have no current detection association or score.")
            if self.visibility == VisibilityStatus.VISIBLE:
                raise ValueError("Tracks without direct detector evidence cannot claim visible status.")
            if self.source == ObservationSource.PREDICTED:
                if self.bbox is None or self.state == TrackState.REMOVED:
                    raise ValueError("Predicted observations require bbox and cannot be removed.")
            elif self.bbox is not None or self.state not in (TrackState.LOST, TrackState.REMOVED):
                raise ValueError("Unobserved tracks have no bbox and must be lost or removed.")

    @classmethod
    def from_detection(
        cls, tracker_id: int, detection: Detection, detection_index: int, *,
        bbox: BoundingBox | None = None, state: TrackState = TrackState.TRACKED,
        visibility: VisibilityStatus = VisibilityStatus.UNKNOWN,
        tracking_confidence: float | None = None,
    ) -> "TrackObservation":
        """Preserve the detector class/score/ordinal; allow a track-estimated box."""
        if not isinstance(detection, Detection):
            raise ValueError("Expected Detection.")
        return cls(
            tracker_id=tracker_id, class_id=detection.class_id, class_name=detection.class_name,
            bbox=detection.bbox if bbox is None else bbox, source=ObservationSource.DETECTION,
            state=state, visibility=visibility, detection_index=detection_index,
            detection_confidence=detection.confidence, tracking_confidence=tracking_confidence,
        )

    @property
    def is_detection_associated(self) -> bool:
        return self.source == ObservationSource.DETECTION

    @property
    def is_predicted(self) -> bool:
        return self.source == ObservationSource.PREDICTED

    @property
    def center(self) -> tuple[float, float] | None:
        return self.bbox.center if self.bbox is not None else None

    @property
    def bottom_center(self) -> tuple[float, float] | None:
        """Image-space proxy near the feet, not calibrated spatial position."""
        if self.bbox is None:
            return None
        return ((self.bbox.x1 + self.bbox.x2) / 2, self.bbox.y2)


@dataclass(frozen=True)
class TrackLifecycleTransition:
    """One algorithm-state change scoped by a TrackingResult."""

    tracker_id: int
    previous_state: TrackState | None
    state: TrackState

    def __post_init__(self):
        _integer(self.tracker_id, "Tracker ID")

        if self.previous_state is not None:
            object.__setattr__(
                self, "previous_state",
                _enum(TrackState, self.previous_state, "Previous state"),
            )

        object.__setattr__(
            self, "state",
            _enum(TrackState, self.state, "Current state"),
        )

        allowed = {
            None: (TrackState.TENTATIVE, TrackState.TRACKED),
            TrackState.TENTATIVE: (
                TrackState.TRACKED, TrackState.REMOVED,
            ),
            TrackState.TRACKED: (
                TrackState.LOST, TrackState.REMOVED,
            ),
            TrackState.LOST: (
                TrackState.TRACKED, TrackState.REMOVED,
            ),
            TrackState.REMOVED: (),
        }

        if self.state not in allowed[self.previous_state]:
            raise ValueError("Invalid lifecycle state transition.")

    @property
    def is_reactivation(self) -> bool:
        return (
            self.previous_state == TrackState.LOST
            and self.state == TrackState.TRACKED
        )


@dataclass(frozen=True)
class TrackingResult:
    """Immutable output for one processed source frame.

    tracker_id values are scoped by tracking_session_id for one tracker
    execution. The caller/service must keep this token stable within a
    session and create a fresh one for a new/reset execution.
    """

    frame_index: int
    timestamp: float
    frame_width: int
    frame_height: int
    detection_model_name: str
    input_detection_count: int
    tracker_name: str
    tracking_session_id: str
    observations: tuple[TrackObservation, ...]
    processing_time_ms: float
    lifecycle_transitions: tuple[TrackLifecycleTransition, ...] | None = None

    def __post_init__(self):
        _integer(self.frame_index, "Frame index")
        _integer(self.frame_width, "Frame width", 1, _MAX_INT)
        _integer(self.frame_height, "Frame height", 1, _MAX_INT)
        _integer(self.input_detection_count, "Input detection count", maximum=_MAX_INT)
        object.__setattr__(self, "timestamp", _number(self.timestamp, "Timestamp"))
        object.__setattr__(self, "processing_time_ms", _number(self.processing_time_ms, "Processing time"))
        for name, maximum in (("detection_model_name", 255), ("tracker_name", 100), ("tracking_session_id", 128)):
            object.__setattr__(self, name, _text(getattr(self, name), name, maximum))
        if not isinstance(self.observations, (list, tuple)):
            raise ValueError("Observations must be a tuple or list.")
        seen_ids = set()
        seen_detections = set()
        for item in self.observations:
            if not isinstance(item, TrackObservation):
                raise ValueError("Every observation must be a TrackObservation.")
            if item.tracker_id in seen_ids:
                raise ValueError(f"Duplicate tracker ID {item.tracker_id} in a frame.")
            seen_ids.add(item.tracker_id)
            if item.bbox is not None and not item.bbox.is_within(self.frame_width, self.frame_height):
                raise ValueError("Track bounding box exceeds original frame dimensions.")
            if item.detection_index is not None:
                if item.detection_index >= self.input_detection_count:
                    raise ValueError("Detection index exceeds the input detection count.")
                if item.detection_index in seen_detections:
                    raise ValueError("One input detection cannot be assigned to multiple tracks.")
                seen_detections.add(item.detection_index)
        object.__setattr__(self, "observations", tuple(sorted(self.observations, key=lambda x: x.tracker_id)))

        if self.lifecycle_transitions is not None:
            if not isinstance(self.lifecycle_transitions, (tuple, list)):
                raise ValueError("Invalid lifecycle transition collection.")

            states = {
                item.tracker_id: item.state
                for item in self.observations
            }
            seen = set()

            for transition in self.lifecycle_transitions:
                if not isinstance(transition, TrackLifecycleTransition):
                    raise ValueError("Expected TrackLifecycleTransition.")

                if (
                    transition.tracker_id in seen
                    or states.get(transition.tracker_id) != transition.state
                ):
                    raise ValueError(
                        "Transition must match a unique current observation."
                    )

                seen.add(transition.tracker_id)

            if any(
                item.state == TrackState.REMOVED
                and item.tracker_id not in seen
                for item in self.observations
            ):
                raise ValueError("Removed observations require a transition.")

            object.__setattr__(
                self, "lifecycle_transitions",
                tuple(sorted(
                    self.lifecycle_transitions,
                    key=lambda item: item.tracker_id,
                )),
            )


    @classmethod
    def from_detection_result(
        cls, detection_result: DetectionResult, *,
        tracker_name: str, tracking_session_id: str,
        observations: tuple[TrackObservation, ...] | list[TrackObservation],
        processing_time_ms: float,
        lifecycle_transitions: tuple[TrackLifecycleTransition, ...] | None = None,
    ) -> "TrackingResult":
        """Construct output with exact inherited frame metadata and check associations."""
        if not isinstance(detection_result, DetectionResult):
            raise ValueError("Expected DetectionResult.")
        result = cls(
            frame_index=detection_result.frame_index, timestamp=detection_result.timestamp,
            frame_width=detection_result.frame_width, frame_height=detection_result.frame_height,
            detection_model_name=detection_result.model_name, input_detection_count=detection_result.detection_count,
            tracker_name=tracker_name, tracking_session_id=tracking_session_id,
            observations=observations, processing_time_ms=processing_time_ms,
            lifecycle_transitions=lifecycle_transitions,
        )
        result.validate_against(detection_result)
        return result

    def validate_against(self, detection_result: DetectionResult) -> None:
        """Check exact frame metadata and original input detection evidence.

        Track geometry may be motion-filtered; associated class/name/score
        must still come from the actual original input detection. No sequence
        lifecycle/monotonicity enforcement belongs to this single-frame model.
        """
        if not isinstance(detection_result, DetectionResult):
            raise ValueError("Expected DetectionResult.")
        checks = (
            (self.frame_index, detection_result.frame_index, "frame index"),
            (self.timestamp, detection_result.timestamp, "timestamp"),
            (self.frame_width, detection_result.frame_width, "frame width"),
            (self.frame_height, detection_result.frame_height, "frame height"),
            (self.detection_model_name, detection_result.model_name, "detection model name"),
            (self.input_detection_count, detection_result.detection_count, "input detection count"),
        )
        for actual, expected, label in checks:
            if actual != expected:
                raise ValueError(f"Tracking result {label} does not match the input detection result.")
        for item in self.observations:
            if item.detection_index is None:
                continue
            original = detection_result.detections[item.detection_index]
            if (item.class_id, item.class_name, item.detection_confidence) != (
                    original.class_id, original.class_name, original.confidence):
                raise ValueError("Track association class or detection confidence differs from the original detection.")

    @property
    def observation_count(self) -> int:
        return len(self.observations)

    @property
    def has_observations(self) -> bool:
        return bool(self.observations)

    @property
    def matched_detection_count(self) -> int:
        return sum(item.is_detection_associated for item in self.observations)

    @property
    def unmatched_detection_count(self) -> int:
        return self.input_detection_count - self.matched_detection_count

    @property
    def predicted_count(self) -> int:
        return sum(item.is_predicted for item in self.observations)

    @property
    def unobserved_count(self) -> int:
        return sum(item.source == ObservationSource.UNOBSERVED for item in self.observations)

    @property
    def unmatched_detection_indices(self) -> tuple[int, ...]:
        matched = {item.detection_index for item in self.observations if item.detection_index is not None}
        return tuple(i for i in range(self.input_detection_count) if i not in matched)

    def get_observation(self, tracker_id: int) -> TrackObservation | None:
        _integer(tracker_id, "Tracker ID")
        return next((item for item in self.observations if item.tracker_id == tracker_id), None)
