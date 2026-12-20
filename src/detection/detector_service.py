
from src.detection.exceptions import (
    DetectionError,
    DetectionInferenceError,
    InvalidDetectionResultError,
    InvalidFrameError,
)
from src.detection.interfaces import DetectorInterface
from src.detection.models import FrameInput, DetectionResult


class DetectionService:
    """
    Coordinates frame detection through a detector backend.

    This service is independent of the underlying detection model.
    """

    def __init__(self, detector: DetectorInterface) -> None:
        if not isinstance(detector, DetectorInterface):
            raise ValueError(
                "Detector must implement DetectorInterface."
            )

        self._detector = detector
        self._closed = False

    @property
    def detector(self) -> DetectorInterface:
        """Return the configured detector."""
        return self._detector

    @property
    def model_name(self) -> str:
        """Return the active detector model name."""
        return self._detector.model_name

    @property
    def is_closed(self) -> bool:
        """Return whether the service has been closed."""
        return self._closed

    def detect(self, frame: FrameInput) -> DetectionResult:
        """
        Run object detection on a single video frame.

        Args:
            frame: Validated video frame input.

        Returns:
            Standardized DetectionResult.

        Raises:
            InvalidFrameError: If the input frame is invalid.
            DetectionInferenceError: If detector execution fails.
            InvalidDetectionResultError: If detector output is invalid.
            DetectionError: If a detector-specific error occurs.
        """
        if self._closed:
            raise DetectionError(
                "Detection service is closed."
            )

        if not isinstance(frame, FrameInput):
            raise InvalidFrameError(
                "Input must be a FrameInput instance."
            )

        try:
            result = self._detector.detect(frame)

        except DetectionError:
            raise

        except Exception as exc:
            raise DetectionInferenceError(
                f"Detection failed using "
                f"'{self.model_name}': {exc}"
            ) from exc

        self._validate_result(frame, result)

        return result

    def _validate_result(
        self,
        frame: FrameInput,
        result: DetectionResult,
    ) -> None:
        """
        Validate detector output against the input frame.
        """
        if not isinstance(result, DetectionResult):
            raise InvalidDetectionResultError(
                "Detector must return a DetectionResult instance."
            )

        if result.frame_index != frame.frame_index:
            raise InvalidDetectionResultError(
                "Detection result frame index does not match input."
            )

        if result.timestamp != frame.timestamp:
            raise InvalidDetectionResultError(
                "Detection result timestamp does not match input."
            )

        if result.frame_width != frame.width:
            raise InvalidDetectionResultError(
                "Detection result frame width does not match input."
            )

        if result.frame_height != frame.height:
            raise InvalidDetectionResultError(
                "Detection result frame height does not match input."
            )

        if result.model_name != self.model_name:
            raise InvalidDetectionResultError(
                "Detection result model name does not match "
                "the configured detector."
            )

    def close(self) -> None:
        """
        Release detector resources and close the service.

        Calling close more than once is safe.
        """
        if self._closed:
            return

        try:
            self._detector.close()
        finally:
            self._closed = True
