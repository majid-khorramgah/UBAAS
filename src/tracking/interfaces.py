"""Shared tracker API and guarded per-instance lifecycle.

Concrete adapters implement only tracker_name, _update and _reset; optional
properties/hooks declare pixel requirements and release resources. There is
no tracker algorithm, video-loop service or database operation in this module.
"""

from abc import ABC, abstractmethod
from uuid import uuid4

from src.detection.models import DetectionResult, FrameInput
from src.tracking.exceptions import (
    InvalidTrackingInputError,
    InvalidTrackingResultError,
    MissingTrackingImageError,
    TrackerClosedError,
    TrackerConfigurationError,
    TrackerInitializationError,
    TrackerResetError,
    TrackerResetRequiredError,
    TrackerResourceError,
    TrackingError,
    TrackingUpdateError,
)
from src.tracking.models import TrackingInput, TrackingResult


def normalize_tracking_input(
    detection_result: DetectionResult | TrackingInput,
    *,
    frame: FrameInput | None = None,
) -> TrackingInput:
    """Convert either supported input form to a validated TrackingInput.

    Original pixel buffers are never copied. Passing a separate frame with
    an already wrapped input is ambiguous and rejected. A mutable image's
    shape is rechecked at the public boundary.
    """
    if isinstance(detection_result, TrackingInput):
        if frame is not None:
            raise InvalidTrackingInputError("Do not provide a separate frame with TrackingInput.")
        frame = detection_result.frame
        detection_result = detection_result.detection_result
    if not isinstance(detection_result, DetectionResult):
        raise InvalidTrackingInputError("Expected DetectionResult or TrackingInput.")
    try:
        if frame is not None:
            if not isinstance(frame, FrameInput):
                raise ValueError("frame must be a FrameInput or None.")
            # FrameInput's frozen fields do not freeze its NumPy pixel buffer.
            # Revalidate it without copying, then preserve the original object.
            FrameInput(frame.frame_index, frame.timestamp, frame.image)
        return TrackingInput(detection_result, frame)
    except (ValueError, TypeError, OverflowError, AttributeError, IndexError) as exc:
        raise InvalidTrackingInputError(f"Invalid tracker input: {exc}") from exc


class TrackerInterface(ABC):
    """Single-worker, model-independent tracker adapter contract.

    Public update/reset/close methods are common guards; concrete subclasses
    call super().__init__() and implement protected backend hooks instead of
    replacing these methods. A fresh opaque session token is created on
    construction and each successful reset. Instances are not thread-safe.

    The tracking service (Phase 7.3) will enforce cross-frame sequencing and
    coordinate higher-level orchestration. This interface checks per-frame
    metadata/evidence and protects a potentially advanced backend after errors.
    """

    def __init__(self) -> None:
        self._tracking_session_id = uuid4().hex
        self._needs_reset = False
        self._closed = False

    @property
    @abstractmethod
    def tracker_name(self) -> str:
        """Stable, canonical backend name; nonempty, at most 100 characters."""
        raise NotImplementedError

    @property
    def requires_image(self) -> bool:
        """Override to True for backends requiring the matching source frame."""
        return False

    def _ensure_initialized(self) -> None:
        if not hasattr(self, "_tracking_session_id"):
            raise TrackerInitializationError("Tracker subclass must call super().__init__().")

    @property
    def tracking_session_id(self) -> str:
        """Opaque session namespace, not a UBAAS research/database ID."""
        self._ensure_initialized()
        return self._tracking_session_id

    @property
    def is_closed(self) -> bool:
        self._ensure_initialized()
        return self._closed

    @property
    def needs_reset(self) -> bool:
        """True if a previous backend call may have left uncertain state."""
        self._ensure_initialized()
        return self._needs_reset

    def _ensure_open(self) -> None:
        if self.is_closed:
            raise TrackerClosedError("Tracker is closed.")

    def _validated_name(self) -> str:
        name = self.tracker_name
        if (not isinstance(name, str) or not name.strip() or name != name.strip()
                or len(name) > 100 or "\x00" in name):
            raise TrackerConfigurationError("tracker_name must be canonical nonempty text (max 100 characters).")
        return name

    def update(
        self,
        detection_result: DetectionResult | TrackingInput,
        *,
        frame: FrameInput | None = None,
    ) -> TrackingResult:
        """Process one actual detector result (including zero detections).

        Preflight errors do not enter the backend. A backend exception,
        interruption or invalid output flags the session as needing reset,
        since the backend may already have changed its internal state.
        """
        self._ensure_open()
        if self.needs_reset:
            raise TrackerResetRequiredError("Reset the tracker successfully before another update.")
        normalized = normalize_tracking_input(detection_result, frame=frame)
        try:
            name = self._validated_name()
            requires_image = self.requires_image
            if type(requires_image) is not bool:
                raise TrackerConfigurationError("requires_image must be a boolean.")
        except TrackingError:
            raise
        except Exception as exc:
            raise TrackerConfigurationError("Unable to read tracker capabilities.") from exc
        if requires_image and not normalized.has_image:
            raise MissingTrackingImageError(f"Tracker '{name}' requires the matching original image.")
        session_id = self.tracking_session_id

        # Do not silently retry a stateful update after a partial failure.
        try:
            result = self._update(normalized)
        except TrackingError:
            self._needs_reset = True
            raise
        except Exception as exc:
            self._needs_reset = True
            raise TrackingUpdateError(f"Tracker '{name}' update failed.") from exc
        except BaseException:
            self._needs_reset = True
            raise

        try:
            if not isinstance(result, TrackingResult):
                raise InvalidTrackingResultError("Backend must return a TrackingResult.")
            if result.tracker_name != name:
                raise InvalidTrackingResultError("Result tracker name differs from the active tracker.")
            if result.tracking_session_id != session_id:
                raise InvalidTrackingResultError("Result tracking session differs from the active session.")
            result.validate_against(normalized.detection_result)
        except InvalidTrackingResultError:
            self._needs_reset = True
            raise
        except Exception as exc:
            self._needs_reset = True
            raise InvalidTrackingResultError(f"Invalid tracking result: {exc}") from exc
        except BaseException:
            self._needs_reset = True
            raise
        return result

    @abstractmethod
    def _update(self, tracking_input: TrackingInput) -> TrackingResult:
        """Implement one backend update, including empty detection results."""
        raise NotImplementedError

    def reset(self) -> None:
        """Clear backend tracking state and rotate session token after success.

        Can recover a session flagged as needing reset. A failure retains the
        prior token and leaves updates blocked. A closed instance cannot reset.
        """
        self._ensure_open()
        next_session = uuid4().hex
        self._needs_reset = True
        try:
            self._reset()
        except TrackingError:
            raise
        except Exception as exc:
            raise TrackerResetError("Tracker reset failed.") from exc
        self._tracking_session_id = next_session
        self._needs_reset = False

    @abstractmethod
    def _reset(self) -> None:
        """Clear all backend state so a new independent execution can begin."""
        raise NotImplementedError

    def close(self) -> None:
        """Release owned resources once; a closed instance is never reusable."""
        if self.is_closed:
            return
        self._closed = True
        try:
            self._close()
        except TrackingError:
            raise
        except Exception as exc:
            raise TrackerResourceError("Tracker resource cleanup failed.") from exc

    def _close(self) -> None:
        """Override when the backend owns resources that must be released."""

    def __enter__(self) -> "TrackerInterface":
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            self.close()
        except Exception as cleanup_error:
            if exc_value is None:
                raise
            # Keep the originating failure; cleanup errors remain noticeable.
            exc_value.add_note(f"Tracker cleanup also failed ({type(cleanup_error).__name__}).")
        return False
