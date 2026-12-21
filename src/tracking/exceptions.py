"""Public, backend-independent tracking error hierarchy."""


class TrackingError(Exception):
    """Base exception for tracking contract and execution failures."""


class InvalidTrackingInputError(TrackingError):
    """An input is invalid, ambiguous or unsupported by the tracker."""


class MissingTrackingImageError(InvalidTrackingInputError):
    """A tracker that requires original pixels was not given the image."""


class TrackingSequenceError(InvalidTrackingInputError):
    """The sequential tracking service has rejected frame order or source metadata."""


class InvalidTrackingResultError(TrackingError):
    """A backend output violates the tracking domain or frame contract."""


class TrackerConfigurationError(TrackingError):
    """Configuration or a declared backend capability is invalid."""


class TrackerInitializationError(TrackingError):
    """The tracker has not been initialized or its backend is unavailable."""


class TrackingUpdateError(TrackingError):
    """The backend failed while updating its tracking state."""


class TrackerStateError(TrackingError):
    """The tracker session is not in a state that allows the operation."""


class TrackerClosedError(TrackerStateError):
    """The tracker has been permanently closed."""


class TrackerResetRequiredError(TrackerStateError):
    """A failed update/reset requires a successful reset before further updates."""


class TrackerResetError(TrackingError):
    """The backend failed to clear its tracking state."""


class TrackerResourceError(TrackingError):
    """The backend failed while releasing owned resources."""
