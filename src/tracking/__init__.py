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

from src.tracking.evaluation_reference import (
    TrackingReferenceError, ReferenceTrackBox, TrackingReferenceFrame,
    TrackingReference, TrackingReferenceDataset, load_tracking_reference,
    load_tracking_reference_dataset, validate_disjoint_tracking_datasets,
)
from src.tracking.mot_reference import import_curated_mot_reference

from src.tracking.evaluation import (
    TrackingEvaluationOptions, TrackingEvaluationMetrics, TrackingMetricScores,
    IdentityMetrics, HotaMetrics, HotaThresholdMetrics, PredictionCoverage,
    ClassTrackingMetrics, HOTA_THRESHOLDS, METRIC_PROTOCOL, evaluate_tracking,
)

from src.tracking.continuity import (
    CONTINUITY_PROTOCOL, ContinuityMatch, ContinuityFrame, IdentitySwitch, TrackingRecovery,
    ReferenceContinuity, ContinuityCounts, ClassContinuity, TrackingContinuityAnalysis,
    analyze_tracking_continuity,
)

__all__ = [
    "CONTINUITY_PROTOCOL",
    "ContinuityMatch",
    "ContinuityFrame",
    "IdentitySwitch",
    "TrackingRecovery",
    "ReferenceContinuity",
    "ContinuityCounts",
    "ClassContinuity",
    "TrackingContinuityAnalysis",
    "analyze_tracking_continuity",
    "TrackingEvaluationOptions",
    "TrackingEvaluationMetrics",
    "TrackingMetricScores",
    "IdentityMetrics",
    "HotaMetrics",
    "HotaThresholdMetrics",
    "PredictionCoverage",
    "ClassTrackingMetrics",
    "HOTA_THRESHOLDS",
    "METRIC_PROTOCOL",
    "evaluate_tracking",
    "TrackingReferenceError",
    "ReferenceTrackBox",
    "TrackingReferenceFrame",
    "TrackingReference",
    "TrackingReferenceDataset",
    "load_tracking_reference",
    "load_tracking_reference_dataset",
    "validate_disjoint_tracking_datasets",
    "import_curated_mot_reference",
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
