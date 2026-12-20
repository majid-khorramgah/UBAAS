
class DetectionError(Exception):
    """
    Base exception for all detection-related errors.
    """
    pass


class InvalidFrameError(DetectionError):
    """
    Raised when an input frame is invalid or unsupported.
    """
    pass


class DetectionModelError(DetectionError):
    """
    Raised when a detection model cannot be loaded,
    initialized, or executed.
    """
    pass


class DetectionInferenceError(DetectionError):
    """
    Raised when inference fails during object detection.
    """
    pass


class InvalidDetectionResultError(DetectionError):
    """
    Raised when a detector produces an invalid result.
    """
    pass


class DetectorConfigurationError(DetectionError):
    """
    Raised when detector configuration is invalid.
    """
    pass
