"""Ultralytics ByteTrack adapter: consume UBAAS evidence, never run detection."""

from importlib.metadata import version
from time import perf_counter

from src.tracking._ultralytics_mot import create_backend, encode_detections, result_observations
from src.tracking.bytetrack_config import ByteTrackConfig
from src.tracking.exceptions import TrackerConfigurationError
from src.tracking.interfaces import TrackerInterface
from src.tracking.models import TrackingInput, TrackingResult


def _create_backend(config: ByteTrackConfig):
    return create_backend(config, tracker_type="bytetrack", lap_version=version)


class ByteTrackTracker(TrackerInterface):
    """CPU MOT adapter over an actual Ultralytics BYTETracker instance.

    ByteTrack uses geometry/detector confidence, not image appearance.
    Emits confirmed, detection-associated observations only. The backend
    still ages, loses and reactivates tracks on true empty frames; explicit
    lost/removed lifecycle output is reserved for Phase 7.6.
    """

    def __init__(self, config: ByteTrackConfig | None = None):
        if config is None:
            config = ByteTrackConfig()
        if not isinstance(config, ByteTrackConfig):
            raise TrackerConfigurationError("Expected ByteTrackConfig.")
        super().__init__()
        self._config = config
        self._backend, self._boxes_type, self._backend_version = _create_backend(config)

    @property
    def config(self) -> ByteTrackConfig:
        return self._config

    @property
    def tracker_name(self) -> str:
        return "bytetrack"

    @property
    def backend_version(self) -> str:
        return self._backend_version

    def _update(self, tracking_input: TrackingInput) -> TrackingResult:
        start = perf_counter()
        original = tracking_input.detection_result
        data, ordinals = encode_detections(original, self.config.class_id, backend_name="ByteTrack")
        boxes = self._boxes_type(data, orig_shape=(original.frame_height, original.frame_width))
        # Call even for zero candidates. No re-inference, features or pixels.
        rows = self._backend.update(boxes)
        observations = result_observations(rows, original, ordinals, backend_name="ByteTrack")
        return TrackingResult.from_detection_result(
            original,
            tracker_name=self.tracker_name,
            tracking_session_id=self.tracking_session_id,
            observations=observations,
            processing_time_ms=(perf_counter() - start) * 1000,
        )

    def _reset(self) -> None:
        self._backend.reset()

    def _close(self) -> None:
        self._backend = None
