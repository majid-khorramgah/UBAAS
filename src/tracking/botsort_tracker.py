"""Concrete Ultralytics BoT-SORT adapter with optional camera compensation."""
from importlib.metadata import version
from time import perf_counter

import numpy as np

from src.tracking._mot_lifecycle import MOTLifecycle
from src.tracking._ultralytics_mot import create_backend, encode_detections, result_observations
from src.tracking.botsort_config import BoTSortConfig
from src.tracking.exceptions import InvalidTrackingInputError, TrackerConfigurationError
from src.tracking.interfaces import TrackerInterface
from src.tracking.models import TrackingInput, TrackingResult


def _create_backend(config: BoTSortConfig):
    return create_backend(config, tracker_type="botsort", lap_version=version)


def _gmc_image(image: np.ndarray) -> np.ndarray:
    """Produce a private contiguous uint8 BGR buffer from matching pixels.

    Grayscale and BGRA inputs are accepted; alpha is not used. No pixel
    conversion from arbitrary float/integer ranges, no resizing of evidence.
    """
    import cv2

    if image.dtype != np.uint8 or min(image.shape[:2]) < 2:
        raise InvalidTrackingInputError("BoT-SORT GMC requires uint8 pixels and dimensions of at least 2 x 2.")
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    channels = image.shape[2]
    if channels == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)
    if channels == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    if channels == 3:
        return np.array(image, copy=True, order="C")
    raise InvalidTrackingInputError("Unsupported channel layout for BoT-SORT GMC.")


class BoTSortTracker(TrackerInterface):
    """Actual BoT-SORT on existing detection evidence and optional GMC pixels.

    Uses the upstream XYWH Kalman filter and association implementation.
    No appearance encoder, extra inference, new identity or model download.
    Confirmed observations by default; optional lifecycle output.
    """

    def __init__(self, config: BoTSortConfig | None = None):
        if config is None:
            config = BoTSortConfig()
        if not isinstance(config, BoTSortConfig):
            raise TrackerConfigurationError("Expected BoTSortConfig.")
        super().__init__()
        self._config = config
        self._lifecycle = MOTLifecycle() if config.emit_lifecycle else None
        self._backend, self._boxes_type, self._backend_version = _create_backend(config)

    @property
    def config(self) -> BoTSortConfig:
        return self._config

    @property
    def tracker_name(self) -> str:
        return "botsort"

    @property
    def backend_version(self) -> str:
        return self._backend_version

    @property
    def requires_image(self) -> bool:
        return self.config.gmc_method != "none"

    def _update(self, tracking_input: TrackingInput) -> TrackingResult:
        start = perf_counter()
        original = tracking_input.detection_result
        data, ordinals = encode_detections(original, self.config.class_id, backend_name="BoT-SORT")
        boxes = self._boxes_type(data, orig_shape=(original.frame_height, original.frame_width))
        image = _gmc_image(tracking_input.frame.image) if self.requires_image else None
        # Always advance the tracker/GMC on actual frames, including empty detections.
        # Passing None when disabled ensures unused source pixels never enter the backend.
        rows = self._backend.update(boxes, img=image)
        observations = result_observations(rows, original, ordinals, backend_name="BoT-SORT")
        transitions = None
        if self._lifecycle is not None:
            observations, transitions = self._lifecycle.project(
                self._backend, observations, original, ordinals, backend_name="BoT-SORT",
            )
        return TrackingResult.from_detection_result(
            original,
            tracker_name=self.tracker_name,
            tracking_session_id=self.tracking_session_id,
            observations=observations,
            lifecycle_transitions=transitions,
            processing_time_ms=(perf_counter() - start) * 1000,
        )

    def _reset(self) -> None:
        # BOTSORT.reset also clears GMC frame/keypoint history.
        self._backend.reset()
        if self._lifecycle is not None:
            self._lifecycle.reset()

    def _close(self) -> None:
        self._backend = None
        if self._lifecycle is not None:
            self._lifecycle.reset()
