"""Sequential, single-source orchestration above the shared tracker interface."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Iterable, Iterator

from src.detection.detector_service import DetectionService
from src.detection.models import DetectionResult, FrameInput
from src.tracking.exceptions import (
    InvalidTrackingInputError,
    InvalidTrackingResultError,
    TrackerClosedError,
    TrackerConfigurationError,
    TrackerResetRequiredError,
    TrackerStateError,
    TrackingSequenceError,
)
from src.tracking.interfaces import TrackerInterface, normalize_tracking_input
from src.tracking.models import TrackingInput, TrackingResult


@dataclass(frozen=True)
class TrackingProgress:
    """Immutable snapshot of successful updates, not unique tracks or subjects."""

    tracking_session_id: str
    frame_step: int
    processed_frames: int = 0
    first_frame_index: int | None = None
    last_frame_index: int | None = None
    last_timestamp: float | None = None
    frame_width: int | None = None
    frame_height: int | None = None
    detection_model_name: str | None = None
    input_detections: int = 0
    matched_detections: int = 0
    observations: int = 0
    predicted_observations: int = 0
    unobserved_observations: int = 0

    @property
    def unmatched_detections(self) -> int:
        return self.input_detections - self.matched_detections

    @property
    def next_frame_index(self) -> int | None:
        return (None if self.last_frame_index is None
                else self.last_frame_index + self.frame_step)


class TrackingService:
    """Own one tracker execution and optionally borrow a DetectionService.

    Construction resets the supplied tracker, so no previously accumulated
    backend state can leak into the first sequence. After success, transfer
    exclusive update/reset/close responsibility to this service. A supplied
    detector remains caller-owned. Use one worker and one source per session.
    The service does not collect images or results, decode video, persist
    data, or infer research identities.
    """

    def __init__(
        self, tracker: TrackerInterface, *,
        detector: DetectionService | None = None, frame_step: int = 1,
    ) -> None:
        if not isinstance(tracker, TrackerInterface):
            raise TrackerConfigurationError("Expected a TrackerInterface.")
        if (isinstance(frame_step, bool) or not isinstance(frame_step, int)
                or not 1 <= frame_step <= 2**63 - 1):
            raise TrackerConfigurationError("frame_step must be a positive integer within the frame index range.")
        if detector is not None and (not isinstance(detector, DetectionService) or detector.is_closed):
            raise TrackerConfigurationError("An open DetectionService or None is required.")
        if tracker.is_closed:
            raise TrackerClosedError("Cannot manage a closed tracker.")
        # Adopt only after successful reset. On construction failure the
        # caller still owns both resources.
        tracker.reset()
        self._tracker = tracker
        self._detector = detector
        self._frame_step = frame_step
        self._progress = TrackingProgress(tracker.tracking_session_id, frame_step)
        self._closed = False
        self._busy = False
        self._failed = False

    @property
    def frame_step(self) -> int:
        return self._frame_step

    @property
    def progress(self) -> TrackingProgress:
        return self._progress

    @property
    def tracking_session_id(self) -> str:
        return self._progress.tracking_session_id

    @property
    def is_closed(self) -> bool:
        return self._closed or self._tracker.is_closed

    @property
    def needs_reset(self) -> bool:
        return (self._failed or self._tracker.needs_reset
                or self._tracker.tracking_session_id != self.tracking_session_id)

    @contextmanager
    def _operation(self):
        # Reentrancy guard, not a concurrency lock.
        if self._busy:
            raise TrackerStateError("Tracking service operation is already in progress.")
        self._busy = True
        try:
            yield
        finally:
            self._busy = False

    def _ensure_ready(self) -> None:
        if self.is_closed:
            raise TrackerClosedError("Tracking service is closed.")
        if self.needs_reset:
            raise TrackerResetRequiredError("Reset the tracking service successfully before another update.")

    def _validate_sequence(self, index, timestamp, width, height, model_name) -> None:
        # Match the tracking domain bounds before any backend call.
        if index > 2**63 - 1 or width > 2**31 - 1 or height > 2**31 - 1:
            raise InvalidTrackingInputError("Frame metadata exceeds the tracking domain range.")
        if (not isinstance(model_name, str) or not model_name.strip()
                or model_name != model_name.strip() or len(model_name) > 255 or "\x00" in model_name):
            raise InvalidTrackingInputError("Detection model name must be canonical nonempty text (max 255 characters).")
        previous = self.progress
        if previous.processed_frames == 0:
            return
        if index != previous.next_frame_index:
            raise TrackingSequenceError(
                f"Expected frame {previous.next_frame_index} (step {self.frame_step}), got {index}."
            )
        if timestamp <= previous.last_timestamp:
            raise TrackingSequenceError("Timestamps must strictly increase within a tracking session.")
        if (width, height) != (previous.frame_width, previous.frame_height):
            raise TrackingSequenceError("Frame dimensions changed; start a new tracking session.")
        if model_name != previous.detection_model_name:
            raise TrackingSequenceError("Detection model name changed; start a new tracking session.")

    def _apply(self, normalized: TrackingInput) -> TrackingResult:
        self._ensure_ready()
        original = normalized.detection_result
        self._validate_sequence(original.frame_index, original.timestamp,
                                original.frame_width, original.frame_height, original.model_name)
        # The interface flags uncertain backend failures. Preflight errors
        # leave the backend and the last successful progress untouched.
        result = self._tracker.update(normalized)
        try:
            # Defensive session check: never count data from another run.
            if (not isinstance(result, TrackingResult)
                    or result.tracking_session_id != self.tracking_session_id
                    or self.needs_reset or self.is_closed):
                raise InvalidTrackingResultError("Tracker session changed or became invalid during update.")
            result.validate_against(original)
            previous = self.progress
            self._progress = replace(
                previous,
                processed_frames=previous.processed_frames + 1,
                first_frame_index=(result.frame_index if previous.processed_frames == 0
                                   else previous.first_frame_index),
                last_frame_index=result.frame_index,
                last_timestamp=result.timestamp,
                frame_width=result.frame_width,
                frame_height=result.frame_height,
                detection_model_name=result.detection_model_name,
                input_detections=previous.input_detections + result.input_detection_count,
                matched_detections=previous.matched_detections + result.matched_detection_count,
                observations=previous.observations + result.observation_count,
                predicted_observations=previous.predicted_observations + result.predicted_count,
                unobserved_observations=previous.unobserved_observations + result.unobserved_count,
            )
        except BaseException:
            # A tracker update succeeded but publishing/counting its result
            # failed. It cannot safely be replayed as if it never happened.
            self._failed = True
            raise
        return result

    def update(
        self, detection_result: DetectionResult | TrackingInput, *,
        frame: FrameInput | None = None,
    ) -> TrackingResult:
        """Process an existing detector result, with optional matching pixels."""
        with self._operation():
            self._ensure_ready()
            return self._apply(normalize_tracking_input(detection_result, frame=frame))

    def process_frame(self, frame: FrameInput) -> TrackingResult:
        """Detect then track a source frame using the borrowed DetectionService."""
        with self._operation():
            self._ensure_ready()
            if self._detector is None or self._detector.is_closed:
                raise TrackerConfigurationError("An open DetectionService is required to process raw frames.")
            if not isinstance(frame, FrameInput):
                raise InvalidTrackingInputError("Expected FrameInput.")
            try:
                # The caller owns a mutable NumPy buffer; recheck it now.
                FrameInput(frame.frame_index, frame.timestamp, frame.image)
            except (ValueError, TypeError, OverflowError, AttributeError, IndexError) as exc:
                raise InvalidTrackingInputError(f"Invalid frame: {exc}") from exc
            self._validate_sequence(frame.frame_index, frame.timestamp, frame.width,
                                    frame.height, self._detector.model_name)
            # Detector errors propagate unchanged: no tracker call occurred.
            detected = self._detector.detect(frame)
            return self._apply(normalize_tracking_input(detected, frame=frame))

    def iter_results(
        self, inputs: Iterable[FrameInput | DetectionResult | TrackingInput],
    ) -> Iterator[TrackingResult]:
        """Lazily process one item at a time; stop at the first failure.

        No implicit reset, retries, buffering or cleanup. Stopping iteration
        between results leaves a valid successful prefix. Reset or another
        successful update between yields invalidates the paused iterator.
        """
        self._ensure_ready()
        expected = self.progress
        source = iter(inputs)
        while True:
            self._ensure_ready()
            if self.progress is not expected:
                raise TrackerStateError("Tracking service changed while the iterator was paused.")
            try:
                item = next(source)
            except StopIteration:
                return
            # A user-supplied iterable may execute code while yielding.
            if self.progress is not expected:
                raise TrackerStateError("Tracking service changed while reading the input sequence.")
            if isinstance(item, FrameInput):
                value = self.process_frame(item)
            else:
                value = self.update(item)
            expected = self.progress
            yield value

    def reset(self) -> None:
        """Start a new independent sequence; keep old progress if reset fails."""
        with self._operation():
            if self.is_closed:
                raise TrackerClosedError("Tracking service is closed.")
            self._failed = True
            self._tracker.reset()
            self._progress = TrackingProgress(self._tracker.tracking_session_id, self.frame_step)
            self._failed = False

    def close(self) -> None:
        """Permanently close the owned tracker, never the borrowed detector."""
        with self._operation():
            if self._closed:
                return
            self._closed = True
            self._tracker.close()

    def __enter__(self) -> "TrackingService":
        self._ensure_ready()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            self.close()
        except Exception as cleanup_error:
            if exc_value is None:
                raise
            exc_value.add_note(f"Tracking service cleanup also failed ({type(cleanup_error).__name__}).")
        return False
