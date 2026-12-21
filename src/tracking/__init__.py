"""Public model-independent tracking contracts."""

from src.tracking.models import (
    ObservationSource,
    TrackObservation,
    TrackLifecycleTransition,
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

from src.tracking.tracking_service import TrackingProgress, TrackingService

from src.tracking.bytetrack_config import ByteTrackConfig
from src.tracking.bytetrack_tracker import ByteTrackTracker

from src.tracking.botsort_config import BoTSortConfig
from src.tracking.botsort_tracker import BoTSortTracker
from src.tracking.tracker_factory import create_tracker

__all__ = [
    "BoTSortConfig",
    "BoTSortTracker",
    "create_tracker",
    "ByteTrackConfig",
    "ByteTrackTracker",
    "TrackingService",
    "TrackingProgress",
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
    "TrackLifecycleTransition",
    "TrackState",
    "TrackingInput",
    "TrackingResult",
    "VisibilityStatus",
]
