"""Ultralytics ByteTrack adapter: consume UBAAS evidence, never run detection."""

from importlib.metadata import version
from inspect import signature
from time import perf_counter
from types import SimpleNamespace

import numpy as np

from src.detection.models import BoundingBox, DetectionResult
from src.tracking.bytetrack_config import ByteTrackConfig, MAX_EXACT_BACKEND_ID
from src.tracking.exceptions import (
    InvalidTrackingInputError,
    InvalidTrackingResultError,
    TrackerConfigurationError,
    TrackerInitializationError,
)
from src.tracking.interfaces import TrackerInterface
from src.tracking.models import TrackObservation, TrackingInput, TrackingResult


def _create_backend(config: ByteTrackConfig):
    """Lazy imports and session-local ID allocation on both backend APIs.

    Do not run Ultralytics' optional dependency installer: lap is declared
    in the single project requirements file. No model or image is loaded.
    """
    try:
        # Fail before importing trackers (older releases try to install lap).
        from lap import lapjv  # noqa: F401
        from packaging.version import Version
        if not Version("0.5.12") <= Version(version("lap")) < Version("1"):
            raise ImportError("lap must satisfy >=0.5.12,<1.")
        from ultralytics import __version__ as backend_version
        from ultralytics.engine.results import Boxes
        from ultralytics.trackers.byte_tracker import BYTETracker

        class IndexedBoxes(Boxes):
            # Some 8.3 releases filter Boxes before assigning local indices.
            # Keep the original filtered-input ordinal through every slice.
            def __init__(self, data, orig_shape, input_ordinals=None):
                super().__init__(data, orig_shape)
                self.input_ordinals = (np.arange(len(self.data), dtype=np.int64)
                                       if input_ordinals is None else np.atleast_1d(input_ordinals))

            def __getitem__(self, index):
                return type(self)(self.data[index], self.orig_shape, self.input_ordinals[index])

        class SessionByteTracker(BYTETracker):
            # Older releases call a process-global BaseTrack counter.
            # Give candidate tracks a local ID allocator; newer releases
            # already use this instance's _ids iterator in update().
            def reset_id(self):
                self._ids = iter(range(1, MAX_EXACT_BACKEND_ID + 1))

            def init_track(self, *args, **kwargs):
                tracks = super().init_track(*args, **kwargs)
                for track in tracks:
                    track.next_id = self._ids.__next__
                candidates = args[0] if args else kwargs.get("results")
                if isinstance(candidates, IndexedBoxes):
                    if len(tracks) != len(candidates.input_ordinals):
                        raise InvalidTrackingResultError("Backend changed candidate count during initialization.")
                    for track, ordinal in zip(tracks, candidates.input_ordinals):
                        track.idx = int(ordinal)
                # The older array-based API already appends full input
                # ordinals before filtering. The newest API sets them again
                # using its own full-frame masks after init_track.
                return tracks

        args = SimpleNamespace(
            tracker_type="bytetrack",
            track_high_thresh=config.track_high_thresh,
            track_low_thresh=config.track_low_thresh,
            new_track_thresh=config.new_track_thresh,
            track_buffer=config.track_buffer,
            match_thresh=config.match_thresh,
            fuse_score=config.fuse_score,
        )
        kwargs = {"frame_rate": 30} if "frame_rate" in signature(BYTETracker).parameters else {}
        return SessionByteTracker(args, **kwargs), IndexedBoxes, str(backend_version)
    except Exception as exc:
        raise TrackerInitializationError(
            "Cannot initialize Ultralytics ByteTrack. Install the project requirements "
            "(including lap) and verify Ultralytics compatibility."
        ) from exc


def _encode_detections(result: DetectionResult, class_id: int):
    """Build copied N x 6 XYXY/score/class array and explicit ordinal map."""
    ordinals = tuple(i for i, d in enumerate(result.detections) if d.class_id == class_id)
    if len(ordinals) > MAX_EXACT_BACKEND_ID:
        raise InvalidTrackingInputError("Too many detections for exact float32 backend indices.")
    data = np.empty((len(ordinals), 6), dtype=np.float32)
    for index, ordinal in enumerate(ordinals):
        d = result.detections[ordinal]
        data[index, :4] = d.bbox.to_xyxy()
        data[index, 4:] = (d.confidence, d.class_id)
    if len(data) and (not np.isfinite(data).all()
                      or np.any(data[:, 2] <= data[:, 0])
                      or np.any(data[:, 3] <= data[:, 1])):
        raise InvalidTrackingInputError("Detection geometry cannot be represented safely by ByteTrack.")
    return data, ordinals


def _result_observations(rows, result: DetectionResult, ordinals: tuple[int, ...]):
    """Translate only returned confirmed rows with exact original evidence.

    Backend output is XYXY, local ID, detector score, class, local ordinal.
    A coordinate estimate can extend beyond the image; clip, but do not
    fabricate a positive box if the estimate is degenerate or wholly outside.
    """
    if not isinstance(rows, np.ndarray) or rows.dtype.kind not in "iuf":
        raise InvalidTrackingResultError("ByteTrack must return a numeric NumPy array.")
    # Current and older upstream return either (0,) or (0, 8).
    if rows.shape in ((0,), (0, 8)):
        return ()
    if rows.ndim != 2 or rows.shape[1] != 8 or not np.isfinite(rows).all():
        raise InvalidTrackingResultError("Expected finite axis-aligned ByteTrack rows of shape (N, 8).")
    observations = []
    used_ids = set()
    used_ordinals = set()
    for x1, y1, x2, y2, raw_id, score, raw_class, raw_index in rows:
        track_id, local_index = int(raw_id), int(raw_index)
        if (raw_id != track_id or not 1 <= track_id <= MAX_EXACT_BACKEND_ID
                or raw_index != local_index or not 0 <= local_index < len(ordinals)):
            raise InvalidTrackingResultError("Invalid ByteTrack track ID or detection index.")
        original_index = ordinals[local_index]
        detection = result.detections[original_index]
        if (raw_class != detection.class_id
                or not 0 <= score <= 1
                or not np.isclose(score, np.float32(detection.confidence), rtol=0, atol=1e-7)):
            raise InvalidTrackingResultError("ByteTrack row class/score differs from its referenced detection.")
        if track_id in used_ids or original_index in used_ordinals:
            raise InvalidTrackingResultError("Duplicate ByteTrack ID or original detection association.")
        used_ids.add(track_id)
        used_ordinals.add(original_index)
        width, height = result.frame_width, result.frame_height
        try:
            bbox = BoundingBox(
                max(0.0, min(float(x1), width)),
                max(0.0, min(float(y1), height)),
                max(0.0, min(float(x2), width)),
                max(0.0, min(float(y2), height)),
            )
        except ValueError as exc:
            raise InvalidTrackingResultError("ByteTrack returned a degenerate or out-of-frame track estimate.") from exc
        observations.append(TrackObservation.from_detection(
            track_id, detection, original_index, bbox=bbox,
        ))
    return tuple(observations)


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
        data, ordinals = _encode_detections(original, self.config.class_id)
        boxes = self._boxes_type(data, orig_shape=(original.frame_height, original.frame_width))
        # Call even for zero candidates. No re-inference, features or pixels.
        rows = self._backend.update(boxes)
        observations = _result_observations(rows, original, ordinals)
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
