"""Public model-independent tracking contracts."""

from src.tracking.models import (
    ObservationSource,
    TrackObservation,
    TrackState,
    TrackingInput,
    TrackingResult,
    VisibilityStatus,
)

from src.tracking.exceptions import (
    TrackingError,
    InvalidTrackingInputError,
    MissingTrackingImageError,
    TrackingSequenceError,
    InvalidTrackingResultError,
    TrackerConfigurationError,
    TrackerInitializationError,
    TrackingUpdateError,
    TrackerStateError,
    TrackerClosedError,
    TrackerResetRequiredError,
    TrackerResetError,
    TrackerResourceError,
)
from src.tracking.interfaces import TrackerInterface, normalize_tracking_input

__all__ = [
    "TrackerInterface",
    "normalize_tracking_input",
    "TrackingError",
    "InvalidTrackingInputError",
    "MissingTrackingImageError",
    "TrackingSequenceError",
    "InvalidTrackingResultError",
    "TrackerConfigurationError",
    "TrackerInitializationError",
    "TrackingUpdateError",
    "TrackerStateError",
    "TrackerClosedError",
    "TrackerResetRequiredError",
    "TrackerResetError",
    "TrackerResourceError",
    "ObservationSource",
    "TrackObservation",
    "TrackState",
    "TrackingInput",
    "TrackingResult",
    "VisibilityStatus",
]
